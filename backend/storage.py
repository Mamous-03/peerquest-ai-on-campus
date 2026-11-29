"""Single-table DynamoDB and S3 persistence store for PeerQuest (team11)."""

from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal
import json
import logging
from pathlib import Path
from typing import Any, Literal, Optional
import uuid

import boto3
from boto3.dynamodb.conditions import Key
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from dotenv import dotenv_values

from backend.schemas import (
    DreamHistoryItemSchema,
    NoteUploadResponse,
    StepLogEntry,
)

logger = logging.getLogger("peerquest.storage")

ENV_PATH = Path(__file__).resolve().parent / ".env"

ALLOWED_REGION = "eu-central-1"
DEFAULT_DYNAMODB_TABLE = "team11-peerquest-memory"
DEFAULT_S3_BUCKET = "team11-peerquest-notes"


def utc_now_iso(include_microseconds: bool = False) -> str:
    """Return current UTC ISO-8601 timestamp ending in Z."""
    now = datetime.now(timezone.utc)
    if not include_microseconds:
        now = now.replace(microsecond=0)
    return now.isoformat().replace("+00:00", "Z")


def _resolve_team11_name(raw_name: Optional[str], default_name: str) -> str:
    """Enforce team11- resource naming prefix."""
    candidate = (raw_name or "").strip()
    if candidate.startswith("team11-"):
        return candidate
    return default_name


def _to_ddb(value: Any) -> Any:
    """Recursively convert floats to Decimal for DynamoDB compatibility."""
    if isinstance(value, bool):
        return value
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, list):
        return [_to_ddb(item) for item in value]
    if isinstance(value, dict):
        return {str(k): _to_ddb(v) for k, v in value.items()}
    return value


def _from_ddb(value: Any) -> Any:
    """Recursively convert DynamoDB Decimal values back to native int or float."""
    if isinstance(value, Decimal):
        return int(value) if value % 1 == 0 else float(value)
    if isinstance(value, list):
        return [_from_ddb(item) for item in value]
    if isinstance(value, dict):
        return {k: _from_ddb(v) for k, v in value.items()}
    return value


def _strip_keys(item: dict[str, Any]) -> dict[str, Any]:
    """Strip single-table pk/sk attributes and normalize Decimal values."""
    cleaned = {k: v for k, v in item.items() if k not in ("pk", "sk")}
    return _from_ddb(cleaned)


class PeerQuestStore:
    """DynamoDB + S3 persistence store with clean automatic in-memory fallback."""

    def __init__(
        self,
        env_path: Optional[Path] = None,
        use_memory: bool = False,
        dynamodb_table: Optional[Any] = None,
        s3_client: Optional[Any] = None,
    ) -> None:
        resolved_env = env_path or ENV_PATH
        values = dotenv_values(resolved_env) if resolved_env.exists() else {}

        self.region = ALLOWED_REGION
        self.dynamodb_table = _resolve_team11_name(
            values.get("DYNAMODB_TABLE_NAME"), DEFAULT_DYNAMODB_TABLE
        )
        self.s3_bucket = _resolve_team11_name(
            values.get("S3_BUCKET_NAME"), DEFAULT_S3_BUCKET
        )

        self._mem_sessions: dict[str, dict[str, Any]] = {}
        self._mem_logs: dict[str, list[dict[str, Any]]] = {}
        self._mem_profiles: dict[str, dict[str, Any]] = {}
        self._mem_dreams: dict[str, list[dict[str, Any]]] = {}
        self._mem_notes: dict[str, list[dict[str, Any]]] = {}
        self._mem_generated_chapters: dict[str, list[dict[str, Any]]] = {}
        self._mem_traces: dict[str, list[dict[str, Any]]] = {}

        self._table: Optional[Any] = None
        self._s3: Optional[Any] = None
        self.storage_mode: Literal["dynamodb", "memory"] = "memory"
        self.s3_ready: bool = False

        if use_memory:
            return

        if dynamodb_table is not None:
            self._table = dynamodb_table
            self.storage_mode = "dynamodb"

        if s3_client is not None:
            self._s3 = s3_client
            self.s3_ready = True

        if dynamodb_table is not None and s3_client is not None:
            return

        access_key = (values.get("AWS_ACCESS_KEY_ID") or "").strip()
        secret_key = (values.get("AWS_SECRET_ACCESS_KEY") or "").strip()
        if not access_key or not secret_key:
            return

        # Explicit Session credentials avoid ~/.aws fallback.
        session = boto3.Session(
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name=self.region,
        )
        boto_cfg = Config(connect_timeout=4, read_timeout=8, retries={"max_attempts": 1})

        if self._table is None:
            try:
                ddb_client = session.client(
                    "dynamodb", region_name=self.region, config=boto_cfg
                )
                desc = ddb_client.describe_table(TableName=self.dynamodb_table)
                if desc.get("Table", {}).get("TableStatus") == "ACTIVE":
                    self._table = session.resource(
                        "dynamodb", region_name=self.region, config=boto_cfg
                    ).Table(self.dynamodb_table)
                    self.storage_mode = "dynamodb"
                else:
                    logger.warning(
                        "DynamoDB table %s is not ACTIVE; using memory fallback.",
                        self.dynamodb_table,
                    )
            except (BotoCoreError, ClientError) as exc:
                logger.warning(
                    "DynamoDB unavailable (%s); using memory fallback.",
                    exc.__class__.__name__,
                )

        if self._s3 is None:
            try:
                s3 = session.client("s3", region_name=self.region, config=boto_cfg)
                s3.head_bucket(Bucket=self.s3_bucket)
                self._s3 = s3
                self.s3_ready = True
            except (BotoCoreError, ClientError) as exc:
                logger.warning(
                    "S3 bucket unavailable (%s); using memory fallback.",
                    exc.__class__.__name__,
                )

    def _fallback_ddb_to_memory(self, action: str, exc: Exception) -> None:
        """Downgrade cleanly to memory mode when a runtime DynamoDB error occurs."""
        logger.warning(
            "DynamoDB %s failed (%s); falling back to memory.",
            action,
            exc.__class__.__name__,
        )
        self._table = None
        self.storage_mode = "memory"

    def _fallback_s3_to_memory(self, action: str, exc: Exception) -> None:
        """Downgrade cleanly to memory mode when a runtime S3 error occurs."""
        logger.warning(
            "S3 %s failed (%s); falling back to memory.",
            action,
            exc.__class__.__name__,
        )
        self._s3 = None
        self.s3_ready = False

    @staticmethod
    def default_learner_profile(
        learner_id: str, initial_mastery: dict[str, int]
    ) -> dict[str, Any]:
        """Build a fresh persisted learner profile matching initial quest pack values."""
        return {
            "learner_id": learner_id,
            "mastery": dict(initial_mastery),
            "unlocked_chapters": ["chapter_1_binary_search"],
            "completed_chapters": [],
            "active_blind_spots": [],
            "sessions_completed": 0,
            "total_false_positives": 0,
            "total_hints_used": 0,
            "pushback_outcomes": {
                "hold_firm": 0,
                "fold_to_peer": 0,
                "surface_guess": 0,
            },
            "monster_distance": 65,
            "monster_caught": False,
            "escape_challenge": None,
            "escape_attempts": 0,
            "unlocked_missions": ["mission_1_trace"],
            "completed_missions": [],
            "mission_mistakes": [],
            "mission_mistake_counts": {},
            "week_auto_solved": {},
            "escaped_vault": False,
            "boss_chapter_id": None,
            "week_progress": {},
            "unlocked_weeks": ["week_6"],
            "weakness_logs": [],
            "week_adaptations": {},
            "updated_at_utc": utc_now_iso(),
        }

    # ------------------------------------------------------------------
    # Session State (pk="SESSION#<session_id>", sk="STATE")
    # ------------------------------------------------------------------

    def save_session(self, session_data: dict[str, Any]) -> None:
        """Persist session snapshot in memory and DynamoDB when active."""
        payload = deepcopy(session_data)
        payload.setdefault("updated_at_utc", utc_now_iso())
        session_id = str(payload["session_id"])
        self._mem_sessions[session_id] = deepcopy(payload)

        if self.storage_mode == "dynamodb" and self._table is not None:
            try:
                item = {
                    "pk": f"SESSION#{session_id}",
                    "sk": "STATE",
                    **payload,
                }
                self._table.put_item(Item=_to_ddb(item))
            except (BotoCoreError, ClientError) as exc:
                self._fallback_ddb_to_memory("save_session", exc)

    def load_session(self, session_id: str) -> Optional[dict[str, Any]]:
        """Load session snapshot from DynamoDB or memory."""
        if self.storage_mode == "dynamodb" and self._table is not None:
            try:
                resp = self._table.get_item(
                    Key={"pk": f"SESSION#{session_id}", "sk": "STATE"}
                )
                item = resp.get("Item")
                if item is not None:
                    cleaned = _strip_keys(item)
                    self._mem_sessions[session_id] = deepcopy(cleaned)
                    return cleaned
                return None
            except (BotoCoreError, ClientError) as exc:
                self._fallback_ddb_to_memory("load_session", exc)

        cached = self._mem_sessions.get(session_id)
        return deepcopy(cached) if cached is not None else None

    # ------------------------------------------------------------------
    # Step Logs (pk="SESSION#<session_id>", sk="LOG#<log_id>")
    # ------------------------------------------------------------------

    def append_step_log(self, entry: StepLogEntry) -> None:
        """Persist one StepLogEntry in memory and DynamoDB when active."""
        raw = entry.model_dump()
        logs = self._mem_logs.setdefault(entry.session_id, [])
        if all(existing["log_id"] != entry.log_id for existing in logs):
            logs.append(deepcopy(raw))

        if self.storage_mode == "dynamodb" and self._table is not None:
            try:
                item = {
                    "pk": f"SESSION#{entry.session_id}",
                    "sk": f"LOG#{entry.log_id}",
                    **raw,
                }
                self._table.put_item(Item=_to_ddb(item))
            except (BotoCoreError, ClientError) as exc:
                self._fallback_ddb_to_memory("append_step_log", exc)

    def load_step_logs(self, session_id: str) -> list[StepLogEntry]:
        """Load ordered StepLogEntry audit trail for a session."""
        if self.storage_mode == "dynamodb" and self._table is not None:
            try:
                items: list[dict[str, Any]] = []
                query_kwargs: dict[str, Any] = {
                    "KeyConditionExpression": Key("pk").eq(f"SESSION#{session_id}")
                    & Key("sk").begins_with("LOG#"),
                    "ScanIndexForward": True,
                }
                while True:
                    resp = self._table.query(**query_kwargs)
                    items.extend(_strip_keys(item) for item in resp.get("Items", []))
                    last_key = resp.get("LastEvaluatedKey")
                    if not last_key:
                        break
                    query_kwargs["ExclusiveStartKey"] = last_key
                self._mem_logs[session_id] = deepcopy(items)
                return [StepLogEntry.model_validate(item) for item in items]
            except (BotoCoreError, ClientError) as exc:
                self._fallback_ddb_to_memory("load_step_logs", exc)

        mem_items = sorted(
            self._mem_logs.get(session_id, []), key=lambda item: item["log_id"]
        )
        return [StepLogEntry.model_validate(item) for item in mem_items]

    # ------------------------------------------------------------------
    # Learner Profile (pk="LEARNER#<learner_id>", sk="PROFILE")
    # ------------------------------------------------------------------

    def get_learner_profile(self, learner_id: str) -> Optional[dict[str, Any]]:
        """Load persisted learner profile or return None when absent."""
        if self.storage_mode == "dynamodb" and self._table is not None:
            try:
                resp = self._table.get_item(
                    Key={"pk": f"LEARNER#{learner_id}", "sk": "PROFILE"}
                )
                item = resp.get("Item")
                if item is not None:
                    cleaned = _strip_keys(item)
                    self._mem_profiles[learner_id] = deepcopy(cleaned)
                    return cleaned
                return None
            except (BotoCoreError, ClientError) as exc:
                self._fallback_ddb_to_memory("get_learner_profile", exc)

        cached = self._mem_profiles.get(learner_id)
        return deepcopy(cached) if cached is not None else None

    def save_learner_profile(self, profile_data: dict[str, Any]) -> dict[str, Any]:
        """Persist updated learner profile and refresh updated_at_utc."""
        payload = deepcopy(profile_data)
        payload["updated_at_utc"] = utc_now_iso()
        learner_id = str(payload["learner_id"])
        self._mem_profiles[learner_id] = deepcopy(payload)

        if self.storage_mode == "dynamodb" and self._table is not None:
            try:
                item = {
                    "pk": f"LEARNER#{learner_id}",
                    "sk": "PROFILE",
                    **payload,
                }
                self._table.put_item(Item=_to_ddb(item))
            except (BotoCoreError, ClientError) as exc:
                self._fallback_ddb_to_memory("save_learner_profile", exc)

        return deepcopy(payload)

    # ------------------------------------------------------------------
    # Dreamer History (pk="LEARNER#<learner_id>", sk="DREAM#<timestamp_iso>")
    # ------------------------------------------------------------------

    def save_dream_history(self, item: DreamHistoryItemSchema) -> None:
        """Persist one Dreamer blueprint record for cross-session progress."""
        raw = item.model_dump()
        dreams = self._mem_dreams.setdefault(item.learner_id, [])
        dreams.append(deepcopy(raw))

        if self.storage_mode == "dynamodb" and self._table is not None:
            try:
                ddb_item = {
                    "pk": f"LEARNER#{item.learner_id}",
                    "sk": f"DREAM#{item.timestamp_utc}",
                    **raw,
                }
                self._table.put_item(Item=_to_ddb(ddb_item))
            except (BotoCoreError, ClientError) as exc:
                self._fallback_ddb_to_memory("save_dream_history", exc)

    def list_dream_history(
        self, learner_id: str, limit: int = 10
    ) -> list[DreamHistoryItemSchema]:
        """List recent Dreamer blueprints newest-first for a learner."""
        if self.storage_mode == "dynamodb" and self._table is not None:
            try:
                resp = self._table.query(
                    KeyConditionExpression=Key("pk").eq(f"LEARNER#{learner_id}")
                    & Key("sk").begins_with("DREAM#"),
                    ScanIndexForward=False,
                    Limit=limit,
                )
                items = [_strip_keys(item) for item in resp.get("Items", [])]
                return [DreamHistoryItemSchema.model_validate(item) for item in items]
            except (BotoCoreError, ClientError) as exc:
                self._fallback_ddb_to_memory("list_dream_history", exc)

        mem_items = sorted(
            self._mem_dreams.get(learner_id, []),
            key=lambda item: item["timestamp_utc"],
            reverse=True,
        )[:limit]
        return [DreamHistoryItemSchema.model_validate(item) for item in mem_items]

    # ------------------------------------------------------------------
    # Generated Storyline Chapters (pk="LEARNER#<learner_id>", sk="GENCHAPTER#<iso>#<id>")
    # ------------------------------------------------------------------

    def save_generated_chapter(
        self, learner_id: str, record: dict[str, Any]
    ) -> None:
        """Persist one slide-generated storyline chapter in DynamoDB or memory."""
        payload = deepcopy(record)
        chapters = self._mem_generated_chapters.setdefault(learner_id, [])
        chapters.append(deepcopy(payload))

        if self.storage_mode == "dynamodb" and self._table is not None:
            try:
                ddb_item = {
                    "pk": f"LEARNER#{learner_id}",
                    "sk": f"GENCHAPTER#{payload['created_at_utc']}#{payload['chapter_id']}",
                    **payload,
                }
                self._table.put_item(Item=_to_ddb(ddb_item))
            except (BotoCoreError, ClientError) as exc:
                self._fallback_ddb_to_memory("save_generated_chapter", exc)

    def list_generated_chapters(
        self, learner_id: str, limit: int = 10
    ) -> list[dict[str, Any]]:
        """List slide-generated storyline chapters newest-first for a learner."""
        if self.storage_mode == "dynamodb" and self._table is not None:
            try:
                resp = self._table.query(
                    KeyConditionExpression=Key("pk").eq(f"LEARNER#{learner_id}")
                    & Key("sk").begins_with("GENCHAPTER#"),
                    ScanIndexForward=False,
                    Limit=limit,
                )
                return [_strip_keys(item) for item in resp.get("Items", [])]
            except (BotoCoreError, ClientError) as exc:
                self._fallback_ddb_to_memory("list_generated_chapters", exc)

        mem_items = sorted(
            self._mem_generated_chapters.get(learner_id, []),
            key=lambda item: item["created_at_utc"],
            reverse=True,
        )[:limit]
        return deepcopy(mem_items)

    # ------------------------------------------------------------------
    # Agent Traces (pk="LEARNER#<learner_id>", sk="TRACE#<iso>#<id>")
    # ------------------------------------------------------------------

    def append_agent_trace(self, learner_id: str, trace_data: dict[str, Any]) -> None:
        """Persist one Reply Agent Orchestrator trace entry in memory and DynamoDB."""
        payload = deepcopy(trace_data)
        traces = self._mem_traces.setdefault(learner_id, [])
        traces.append(deepcopy(payload))
        if len(traces) > 50:
            self._mem_traces[learner_id] = traces[-50:]

        if self.storage_mode == "dynamodb" and self._table is not None:
            try:
                ddb_item = {
                    "pk": f"LEARNER#{learner_id}",
                    "sk": f"TRACE#{payload['timestamp_utc']}#{payload['trace_id']}",
                    **payload,
                }
                self._table.put_item(Item=_to_ddb(ddb_item))
            except (BotoCoreError, ClientError) as exc:
                self._fallback_ddb_to_memory("append_agent_trace", exc)

    def list_agent_traces(
        self, learner_id: str, limit: int = 25
    ) -> list[dict[str, Any]]:
        """List recent Reply Agent Orchestrator traces newest-first for a learner."""
        if self.storage_mode == "dynamodb" and self._table is not None:
            try:
                resp = self._table.query(
                    KeyConditionExpression=Key("pk").eq(f"LEARNER#{learner_id}")
                    & Key("sk").begins_with("TRACE#"),
                    ScanIndexForward=False,
                    Limit=limit,
                )
                return [_strip_keys(item) for item in resp.get("Items", [])]
            except (BotoCoreError, ClientError) as exc:
                self._fallback_ddb_to_memory("list_agent_traces", exc)

        mem_items = sorted(
            self._mem_traces.get(learner_id, []),
            key=lambda item: item["timestamp_utc"],
            reverse=True,
        )[:limit]
        return deepcopy(mem_items)

    # ------------------------------------------------------------------
    # Demo Reset
    # ------------------------------------------------------------------

    def reset_learner_profile(
        self, learner_id: str, initial_mastery: dict[str, int]
    ) -> tuple[dict[str, Any], int, int]:
        """Restore initial learner profile and clear Dreamer history, generated chapters, traces, and sessions."""
        cleared_mem_dreams = len(self._mem_dreams.pop(learner_id, []))
        self._mem_generated_chapters.pop(learner_id, None)
        self._mem_traces.pop(learner_id, None)
        cleared_ddb_dreams = 0

        if self.storage_mode == "dynamodb" and self._table is not None:
            try:
                for sk_prefix in ("DREAM#", "GENCHAPTER#", "TRACE#"):
                    query_kwargs: dict[str, Any] = {
                        "KeyConditionExpression": Key("pk").eq(f"LEARNER#{learner_id}")
                        & Key("sk").begins_with(sk_prefix),
                    }
                    while True:
                        resp = self._table.query(**query_kwargs)
                        for item in resp.get("Items", []):
                            self._table.delete_item(
                                Key={"pk": item["pk"], "sk": item["sk"]}
                            )
                            if sk_prefix == "DREAM#":
                                cleared_ddb_dreams += 1
                        last_key = resp.get("LastEvaluatedKey")
                        if not last_key:
                            break
                        query_kwargs["ExclusiveStartKey"] = last_key
            except (BotoCoreError, ClientError) as exc:
                self._fallback_ddb_to_memory("reset_learner_profile", exc)

        session_ids_to_drop = [
            sid
            for sid, sess in self._mem_sessions.items()
            if sess.get("learner_id") == learner_id
        ]
        for sid in session_ids_to_drop:
            self._mem_sessions.pop(sid, None)
            self._mem_logs.pop(sid, None)

        fresh_profile = self.default_learner_profile(learner_id, initial_mastery)
        saved_profile = self.save_learner_profile(fresh_profile)
        cleared_dreams = max(cleared_ddb_dreams, cleared_mem_dreams)
        return saved_profile, cleared_dreams, len(session_ids_to_drop)

    # ------------------------------------------------------------------
    # S3 Lecture Notes (notes/<learner_id>/<note_id>.json)
    # ------------------------------------------------------------------

    def save_lecture_note(
        self,
        learner_id: str,
        title: str,
        content: str,
        topic: Optional[str] = None,
    ) -> NoteUploadResponse:
        """Save a pasted GAD lecture note to S3 or in-memory fallback."""
        now_dt = datetime.now(timezone.utc)
        note_id = f"note-{now_dt.strftime('%Y%m%dT%H%M%S')}-{uuid.uuid4().hex[:6]}"
        s3_key = f"notes/{learner_id}/{note_id}.json"
        created_at = now_dt.replace(microsecond=0).isoformat().replace("+00:00", "Z")

        payload: dict[str, Any] = {
            "note_id": note_id,
            "learner_id": learner_id,
            "title": title,
            "topic": topic,
            "content": content,
            "char_count": len(content),
            "s3_bucket": self.s3_bucket,
            "s3_key": s3_key,
            "storage_backend": "s3" if (self.s3_ready and self._s3 is not None) else "memory",
            "created_at_utc": created_at,
        }

        if self.s3_ready and self._s3 is not None:
            try:
                self._s3.put_object(
                    Bucket=self.s3_bucket,
                    Key=s3_key,
                    Body=json.dumps(payload).encode("utf-8"),
                    ContentType="application/json",
                )
            except (BotoCoreError, ClientError) as exc:
                self._fallback_s3_to_memory("save_lecture_note", exc)
                payload["storage_backend"] = "memory"

        if payload["storage_backend"] == "memory":
            self._mem_notes.setdefault(learner_id, []).append(deepcopy(payload))

        return NoteUploadResponse.model_validate(payload)

    def list_lecture_notes(
        self, learner_id: str, limit: int = 20
    ) -> list[NoteUploadResponse]:
        """List saved GAD lecture notes newest-first from S3 or memory."""
        prefix = f"notes/{learner_id}/"

        if self.s3_ready and self._s3 is not None:
            try:
                objects: list[dict[str, Any]] = []
                list_kwargs: dict[str, Any] = {
                    "Bucket": self.s3_bucket,
                    "Prefix": prefix,
                }
                while True:
                    resp = self._s3.list_objects_v2(**list_kwargs)
                    objects.extend(resp.get("Contents", []))
                    if not resp.get("IsTruncated"):
                        break
                    token = resp.get("NextContinuationToken")
                    if not token:
                        break
                    list_kwargs["ContinuationToken"] = token

                objects.sort(key=lambda obj: str(obj["Key"]), reverse=True)
                notes: list[NoteUploadResponse] = []
                for obj in objects[:limit]:
                    body_resp = self._s3.get_object(
                        Bucket=self.s3_bucket, Key=obj["Key"]
                    )
                    raw_bytes = body_resp["Body"].read()
                    parsed = json.loads(raw_bytes.decode("utf-8"))
                    notes.append(NoteUploadResponse.model_validate(parsed))
                return notes
            except (BotoCoreError, ClientError, KeyError, json.JSONDecodeError) as exc:
                self._fallback_s3_to_memory("list_lecture_notes", exc)

        mem_notes = sorted(
            self._mem_notes.get(learner_id, []),
            key=lambda item: (item["created_at_utc"], item["note_id"]),
            reverse=True,
        )[:limit]
        return [NoteUploadResponse.model_validate(item) for item in mem_notes]

    def delete_lecture_note(self, learner_id: str, note_id: str) -> bool:
        """Delete a stored lecture note from S3 and/or memory (used in test cleanup)."""
        s3_key = f"notes/{learner_id}/{note_id}.json"
        removed = False

        if self.s3_ready and self._s3 is not None:
            try:
                self._s3.delete_object(Bucket=self.s3_bucket, Key=s3_key)
                removed = True
            except (BotoCoreError, ClientError) as exc:
                self._fallback_s3_to_memory("delete_lecture_note", exc)

        existing = self._mem_notes.get(learner_id, [])
        filtered = [item for item in existing if item.get("note_id") != note_id]
        if len(filtered) != len(existing):
            self._mem_notes[learner_id] = filtered
            removed = True

        return removed
