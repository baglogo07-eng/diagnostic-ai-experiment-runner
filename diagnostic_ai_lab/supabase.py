"""Read-only Supabase checks and explicit export of completed SQLite results."""
import base64
import hashlib
import json
import os
from typing import Any, Sequence
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener
from uuid import UUID

from .providers import NoRedirect

RECORD_TYPE = "diagnostic_ai_lab.interview.v1"
RECORD_KEY = "user_id,record_type,record_id"
BATCH_SIZE = 25


class SupabaseError(RuntimeError):
    pass


def token_user_id(access_token: str) -> str:
    """Use the JWT subject for row ownership. Supabase verifies the token on request."""
    try:
        _, claims, _ = access_token.split(".")
        decoded = json.loads(base64.urlsafe_b64decode(claims + "=" * (-len(claims) % 4)))
        if decoded["role"] == "authenticated":
            return str(UUID(decoded["sub"]))
    except (ValueError, TypeError, KeyError, AttributeError):
        pass
    raise ValueError("SUPABASE_ACCESS_TOKEN must be a Supabase Auth user access token")


def research_record(user_id: str, result: dict[str, Any]) -> dict[str, Any]:
    identity = (result["experiment_id"], result["case_id"], result["model"]["provider"])
    digest = hashlib.sha256(json.dumps(identity, separators=(",", ":")).encode()).hexdigest()
    return {
        "user_id": user_id,
        "record_type": RECORD_TYPE,
        "record_id": f"diagnostic-ai-lab:interview:v1:{digest}",
        "payload": result,
        "updated_at": result["finished_at"],
    }


class SupabaseSink:
    def __init__(self, url: str, key: str, access_token: str):
        parts = urlsplit(url)
        if (parts.scheme != "https" or not parts.hostname or parts.username is not None
                or parts.path not in {"", "/"} or parts.query or parts.fragment):
            raise ValueError("SUPABASE_URL must be the HTTPS project origin")
        if not key or key.startswith("sb_secret_"):
            raise ValueError("SUPABASE_KEY must be a publishable or legacy anon key")
        self._user_id = token_user_id(access_token)
        query = urlencode({"on_conflict": RECORD_KEY, "select": "record_id"})
        self._origin = url.rstrip("/")
        self._table_url = f"{self._origin}/rest/v1/research_records"
        self._sync_url = f"{self._table_url}?{query}"
        self._headers = {
            "apikey": key,
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
            "Prefer": "resolution=ignore-duplicates,return=representation",
        }
        self._opener = build_opener(NoRedirect())

    @classmethod
    def from_environment(cls) -> "SupabaseSink":
        return cls(os.getenv("SUPABASE_URL", "").strip(), os.getenv("SUPABASE_KEY", "").strip(),
                   os.getenv("SUPABASE_ACCESS_TOKEN", "").strip())

    def _read(self, url: str, stage: str) -> Any:
        headers = {name: self._headers[name] for name in ("apikey", "Authorization")}
        request = Request(url, headers=headers, method="GET")
        try:
            with self._opener.open(request, timeout=30) as response:
                return json.load(response)
        except HTTPError as error:
            status = error.code
            error.close()
            if status == 401 or (stage == "authentication" and status == 403):
                hint = "Check the project URL and key, and use a fresh user access token from that project."
            elif status == 403:
                hint = "Review authenticated schema USAGE, column SELECT grants and owner-scoped RLS policies."
            elif status == 404 and stage == "table read":
                hint = "Confirm public.research_records is available through this project's Data API."
            else:
                hint = "Check the project endpoint and service status."
            raise SupabaseError(f"Supabase {stage} failed (HTTP {status}). {hint}") from None
        except (URLError, OSError):
            raise SupabaseError(f"Supabase {stage} failed due to a network error or timeout.") from None
        except ValueError:
            raise SupabaseError(f"Supabase {stage} returned invalid JSON.") from None

    def check_connection(self) -> dict[str, bool]:
        user = self._read(f"{self._origin}/auth/v1/user", "authentication")
        if not isinstance(user, dict) or user.get("id") != self._user_id:
            raise SupabaseError("Supabase authentication did not return the expected user.")
        query = urlencode({"select": RECORD_KEY, "user_id": f"eq.{self._user_id}", "limit": 1})
        rows = self._read(f"{self._table_url}?{query}", "table read")
        if not isinstance(rows, list) or len(rows) > 1 or any(
            not isinstance(row, dict) or row.get("user_id") != self._user_id
            or not {"record_type", "record_id"} <= row.keys() for row in rows
        ):
            raise SupabaseError("Supabase table read returned an unexpected result.")
        return {"authenticated": True, "table_read_succeeded": True, "owned_row_visible": bool(rows)}

    def sync(self, results: Sequence[dict[str, Any]]) -> dict[str, int]:
        inserted = 0
        for offset in range(0, len(results), BATCH_SIZE):
            batch = [research_record(self._user_id, result)
                     for result in results[offset:offset + BATCH_SIZE]]
            request = Request(self._sync_url, data=json.dumps(batch).encode(),
                              headers=self._headers, method="POST")
            try:
                with self._opener.open(request, timeout=30) as response:
                    payload = json.load(response)
            except HTTPError as error:
                status = error.code
                error.close()
                raise SupabaseError(
                    f"Supabase returned HTTP {status}. Check authentication, RLS and the research_records unique key."
                ) from None
            except (URLError, OSError):
                raise SupabaseError("Supabase request failed or timed out. Sync can be rerun safely.") from None
            except ValueError:
                raise SupabaseError("Supabase returned an invalid response. Sync can be rerun safely.") from None
            if not isinstance(payload, list) or len(payload) > len(batch):
                raise SupabaseError("Supabase returned an unexpected result. Sync can be rerun safely.")
            inserted += len(payload)
        return {"inserted": inserted, "already_present": len(results) - inserted}
