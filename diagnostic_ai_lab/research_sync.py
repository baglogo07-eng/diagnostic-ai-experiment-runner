"""Approval-bound, owner-scoped Supabase export of completed research results."""
import base64
import json
from datetime import datetime, timezone
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request

from .dashboard_data import summarize_usage
from .grading import fingerprint
from .storage import SQLiteStore
from .supabase import SupabaseError, SupabaseSink

TABLE = "diagnostic_lab_results"
CONTRACT = "diagnostic-lab-sync-v1"
CHECKS = {"authenticated_user", "rls_forced", "no_bypass", "owner_policies", "access_grants",
          "unique_key", "no_custom_triggers"}


def fields(row: dict[str, Any], *allowed: str) -> dict[str, Any]:
    return {key: row[key] for key in allowed if key in row and type(row[key]) in
            (str, int, float, bool, type(None))}


def usage_fields(usage: dict[str, Any]) -> dict[str, Any]:
    return fields(usage, "prompt_tokens", "completion_tokens", "total_tokens", "input_tokens", "output_tokens",
                  "cache_creation_input_tokens", "cache_read_input_tokens", "promptTokenCount",
                  "candidatesTokenCount", "thoughtsTokenCount", "cachedContentTokenCount", "totalTokenCount",
                  "service_tier", "serviceTier")


def interview_payload(row: dict[str, Any]) -> dict[str, Any]:
    payload = fields(row, "experiment_id", "case_id", "complexity", "started_at", "finished_at", "status", "turns")
    payload["model"] = fields(row["model"], "provider", "model", "max_tokens", "temperature")
    prediction = row.get("prediction")
    payload["prediction"] = fields(prediction, "diagnosis", "reasoning", "differential", "testing", "safety") if prediction else None
    transcript = []
    for entry in row["transcript"]:
        item = {"timestamp": entry["timestamp"], "message": fields(entry["message"], "role", "content")}
        if (reply := entry.get("reply")) is not None:
            item["reply"] = {**fields(reply, "reported_model", "request_id"), "usage": usage_fields(reply.get("usage") or {})}
        if (response := entry.get("patient_response")) is not None:
            item["patient_response"] = {"delivered": response["delivered"], "match": fields(
                response["match"], "requested_topic", "canonical_topic", "response", "available", "status"
            )}
        transcript.append(item)
    payload["transcript"] = transcript
    payload["usage_and_estimate"] = summarize_usage(row)
    return payload


def grade_payload(row: dict[str, Any], run_id: str) -> dict[str, Any]:
    payload = fields(row, "case_id", "provider", "version", "scorer_revision", "status", "total", "diagnosis_status",
                     "transcript_sha256", "anchor_sha256", "confidence")
    payload["experiment_id"] = run_id
    payload["categories"] = fields(row["categories"], "diagnosis", "history", "differential", "testing", "reasoning_safety")
    if row.get("evaluator"):
        evaluator = row["evaluator"]
        payload["evaluator"] = {**fields(evaluator, "provider", "requested_model", "reported_model", "request_id"),
                                "usage": usage_fields(evaluator.get("usage") or {})}
    payload["review_items"] = {
        name: {**fields(item, "met", "confidence"), "transcript_entries": [
            index for index in item.get("transcript_entries", []) if type(index) is int
        ]}
        for name, item in row.get("review_items", {}).items()
        if name in {"alternative", "priority", "discriminator", "selection", "timing", "interpretation",
                    "integration", "uncertainty", "safety"}
    }
    return payload


def projected_records(store: SQLiteStore, run_id: str) -> list[dict[str, Any]]:
    if store.manifest(run_id).get("protocol_version") != 3:
        raise ValueError("Research sync requires a research-protocol run")
    records = []
    def append(kind: str, identity: tuple, payload: dict[str, Any]) -> None:
        records.append({"record_id": f"{kind}:{fingerprint(identity)}", "record_type": kind,
                        "content_sha256": fingerprint(payload), "payload": payload})
    for row in store.results(run_id):
        append("interview", (run_id, row["case_id"], row["model"]["provider"]), interview_payload(row))
    if records:
        with store.connection() as db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'grades'").fetchone():
                for (result,) in db.execute("SELECT result FROM grades WHERE experiment_id = ? ORDER BY rowid", (run_id,)):
                    row = json.loads(result)
                    payload = grade_payload(row, run_id)
                    append("grade", (run_id, row["case_id"], row["provider"], fingerprint(payload)), payload)
    return sorted({row["record_id"]: row for row in records}.values(), key=lambda row: (row["record_type"] != "interview", row["record_id"]))


def package_export(store: SQLiteStore, run_id: str) -> dict[str, Any]:
    records = projected_records(store, run_id)
    return {"contract": CONTRACT, "experiment_id": run_id,
            "export_sha256": fingerprint(records), "records": records}


class ResearchSink(SupabaseSink):
    def __init__(self, url: str, key: str, access_token: str):
        if not key.startswith("sb_publishable_"):
            try:
                _, claims, _ = key.split(".")
                decoded = json.loads(base64.urlsafe_b64decode(claims + "=" * (-len(claims) % 4)))
                if decoded.get("role") != "anon":
                    raise ValueError
            except (ValueError, TypeError, AttributeError):
                raise ValueError("Use a Supabase publishable or legacy anon key for research sync") from None
        super().__init__(url, key, access_token)

    def verify(self) -> dict[str, Any]:
        user = self._read(f"{self._origin}/auth/v1/user", "authentication")
        if not isinstance(user, dict) or user.get("id") != self._user_id:
            raise SupabaseError("Supabase authentication did not return the expected user")
        report = self._read(f"{self._origin}/rest/v1/rpc/diagnostic_lab_sync_readiness", "research readiness")
        if (not isinstance(report, dict) or report.get("contract") != CONTRACT
                or any(report.get(check) is not True for check in CHECKS)):
            failed = sorted(check for check in CHECKS if not isinstance(report, dict) or report.get(check) is not True)
            raise SupabaseError("Research sync access checks failed" + (f" ({', '.join(failed)})" if failed else ""))
        url = f"{self._origin}/rest/v1/{TABLE}"
        query = urlencode({"select": "record_id", "user_id": f"neq.{self._user_id}", "limit": 1})
        if self._read(f"{url}?{query}", "cross-owner access check") != []:
            raise SupabaseError("Research sync stopped because another owner's record was visible")
        own = urlencode({"select": "record_id", "user_id": f"eq.{self._user_id}", "limit": 1})
        rows = self._read(f"{url}?{own}", "owned table read")
        if not isinstance(rows, list):
            raise SupabaseError("Research table returned an unexpected response")
        return {"contract": CONTRACT, **dict.fromkeys(sorted(CHECKS), True), "cross_owner_read_blocked": True}

    def upload(self, store: SQLiteStore, run_id: str, approved_digest: str) -> dict[str, Any]:
        package = package_export(store, run_id)
        records = package["records"]
        if not records or package["export_sha256"] != approved_digest:
            raise ValueError("Review a nonempty export preview and provide its exact SHA-256 before syncing")
        self.verify()
        endpoint = f"{self._origin}/rest/v1/{TABLE}"
        inserted = 0
        for offset in range(0, len(records), 20):
            batch = records[offset:offset + 20]
            query = urlencode({"on_conflict": "user_id,record_id", "select": "record_id"})
            request = Request(f"{endpoint}?{query}", method="POST", headers=self._headers,
                              data=json.dumps([{**record, "user_id": self._user_id} for record in batch]).encode())
            try:
                with self._opener.open(request, timeout=30) as response:
                    accepted = json.load(response)
            except HTTPError as error:
                status = error.code
                error.close()
                raise SupabaseError(f"Research sync POST returned HTTP {status}") from None
            except (URLError, OSError, ValueError):
                raise SupabaseError("Research sync could not confirm the response; retry with the same approved digest") from None
            expected = {r["record_id"]: r["content_sha256"] for r in batch}
            if (not isinstance(accepted, list) or any(not isinstance(r, dict) or r.get("record_id") not in expected
                                                      for r in accepted)
                    or len({r["record_id"] for r in accepted}) != len(accepted)):
                raise SupabaseError("Research sync returned unexpected inserted IDs")
            check = urlencode({"select": "record_id,content_sha256,payload", "user_id": f"eq.{self._user_id}",
                               "record_id": "in.(" + ",".join(expected) + ")", "limit": len(batch)})
            echoed = self._read(f"{endpoint}?{check}", "sync verification")
            if (not isinstance(echoed, list) or len(echoed) != len(batch)
                    or any(not isinstance(r, dict) or r.get("record_id") not in expected for r in echoed)
                    or {r["record_id"]: r.get("content_sha256") for r in echoed} != expected
                    or any(fingerprint(r.get("payload")) != expected[r["record_id"]] for r in echoed)):
                raise SupabaseError("Remote rows did not match the approved payload fingerprints")
            self._record_receipts(store, run_id, batch)
            inserted += len(accepted)
        return {"inserted": inserted, "already_present": len(records) - inserted, "verified": len(records)}

    def _record_receipts(self, store: SQLiteStore, run_id: str, batch: list[dict[str, Any]]) -> None:
        with store.connection() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS research_sync_receipts (
                    origin TEXT NOT NULL, owner TEXT NOT NULL, record_id TEXT NOT NULL,
                    experiment_id TEXT NOT NULL, case_id TEXT NOT NULL, provider TEXT NOT NULL,
                    record_type TEXT NOT NULL, content_sha256 TEXT NOT NULL, confirmed_at TEXT NOT NULL,
                    PRIMARY KEY (origin, owner, record_id)
                )
            """)
            for row in batch:
                payload = row["payload"]
                provider = payload["model"]["provider"] if row["record_type"] == "interview" else payload["provider"]
                db.execute("""
                    INSERT INTO research_sync_receipts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(origin, owner, record_id) DO UPDATE SET confirmed_at = excluded.confirmed_at
                    WHERE research_sync_receipts.content_sha256 = excluded.content_sha256
                """, (self._origin, self._user_id, row["record_id"], run_id, payload["case_id"], provider,
                            row["record_type"], row["content_sha256"], datetime.now(timezone.utc).isoformat()))
