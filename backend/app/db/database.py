"""MongoDB async database manager with graceful in-memory fallback and indexing."""

from __future__ import annotations

import copy
import logging
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import ASCENDING, DESCENDING

from app.core.config import get_settings

logger = logging.getLogger("recallguard.db")

REQUIRED_COLLECTIONS = [
    "users",
    "cases",
    "evidence",
    "interviews",
    "transcripts",
    "transcript_segments",
    "interview_analyses",
    "memory_findings",
    "speaker_segments",
    "court_readiness_assessments",
    "investigation_recommendations",
    "reports",
    "audit_logs",
    "legal_references",
]


class DatabaseUnavailableError(RuntimeError):
    """Raised when MongoDB cannot be reached and fallback is disabled."""


class InsertOneResult:
    def __init__(self, inserted_id: Any):
        self.inserted_id = inserted_id


class UpdateResult:
    def __init__(self, matched_count: int, modified_count: int):
        self.matched_count = matched_count
        self.modified_count = modified_count


class DeleteResult:
    def __init__(self, deleted_count: int):
        self.deleted_count = deleted_count


def _match_filter(doc: Dict[str, Any], filt: Optional[Dict[str, Any]]) -> bool:
    if not filt:
        return True
    for key, expected in filt.items():
        if key == "$or":
            if not any(_match_filter(doc, sub) for sub in expected):
                return False
            continue
        if key == "$and":
            if not all(_match_filter(doc, sub) for sub in expected):
                return False
            continue
        actual = doc.get(key)
        if isinstance(expected, dict):
            for op, val in expected.items():
                if op == "$in":
                    if actual not in val:
                        return False
                elif op == "$ne":
                    if actual == val:
                        return False
                elif op == "$gt":
                    if actual is None or not (actual > val):
                        return False
                elif op == "$gte":
                    if actual is None or not (actual >= val):
                        return False
                elif op == "$lt":
                    if actual is None or not (actual < val):
                        return False
                elif op == "$lte":
                    if actual is None or not (actual <= val):
                        return False
                elif op == "$regex":
                    flags = re.IGNORECASE if "i" in expected.get("$options", "") else 0
                    if actual is None or not re.search(val, str(actual), flags):
                        return False
        else:
            if actual != expected:
                return False
    return True


def _apply_update(doc: Dict[str, Any], update: Dict[str, Any]) -> bool:
    changed = False
    if "$set" in update:
        for k, v in update["$set"].items():
            doc[k] = copy.deepcopy(v)
            changed = True
    if "$push" in update:
        for k, v in update["$push"].items():
            arr = doc.setdefault(k, [])
            if isinstance(arr, list):
                arr.append(copy.deepcopy(v))
                changed = True
    if "$inc" in update:
        for k, v in update["$inc"].items():
            doc[k] = doc.get(k, 0) + v
            changed = True
    return changed


class InMemoryCursor:
    """Async cursor mimicking Motor's cursor interface."""

    def __init__(self, docs: List[Dict[str, Any]], projection: Optional[Dict[str, int]] = None):
        self._docs = docs
        self._projection = projection
        self._sort_spec: List[Tuple[str, int]] = []
        self._skip = 0
        self._limit: Optional[int] = None

    def sort(self, key_or_list: Any, direction: int = ASCENDING) -> "InMemoryCursor":
        if isinstance(key_or_list, list):
            self._sort_spec = list(key_or_list)
        else:
            self._sort_spec = [(key_or_list, direction)]
        return self

    def skip(self, count: int) -> "InMemoryCursor":
        self._skip = count
        return self

    def limit(self, count: int) -> "InMemoryCursor":
        self._limit = count
        return self

    async def to_list(self, length: Optional[int] = None) -> List[Dict[str, Any]]:
        results = [copy.deepcopy(d) for d in self._docs]
        for field, direction in reversed(self._sort_spec):
            results.sort(
                key=lambda d: (d.get(field) is None, str(d.get(field, ""))),
                reverse=(direction == DESCENDING),
            )
        if self._skip:
            results = results[self._skip:]
        cap = self._limit if self._limit is not None else length
        if cap is not None and cap > 0:
            results = results[:cap]
        if self._projection:
            exclude_id = self._projection.get("_id") == 0
            include_fields = {k for k, v in self._projection.items() if v == 1}
            projected = []
            for d in results:
                if include_fields:
                    item = {k: d[k] for k in include_fields if k in d}
                    if not exclude_id and "_id" in d:
                        item["_id"] = d["_id"]
                else:
                    item = d
                    if exclude_id:
                        item.pop("_id", None)
                projected.append(item)
            return projected
        return results


class InMemoryCollection:
    """Async in-memory collection matching Motor's core API."""

    def __init__(self, name: str):
        self.name = name
        self._docs: List[Dict[str, Any]] = []

    async def create_index(self, *args: Any, **kwargs: Any) -> str:
        return f"mem_idx_{self.name}"

    async def find_one(
        self,
        filt: Optional[Dict[str, Any]] = None,
        projection: Optional[Dict[str, int]] = None,
    ) -> Optional[Dict[str, Any]]:
        for doc in self._docs:
            if _match_filter(doc, filt):
                item = copy.deepcopy(doc)
                if projection and projection.get("_id") == 0:
                    item.pop("_id", None)
                return item
        return None

    def find(
        self,
        filt: Optional[Dict[str, Any]] = None,
        projection: Optional[Dict[str, int]] = None,
    ) -> InMemoryCursor:
        matched = [d for d in self._docs if _match_filter(d, filt)]
        return InMemoryCursor(matched, projection)

    async def insert_one(self, document: Dict[str, Any]) -> InsertOneResult:
        doc = copy.deepcopy(document)
        doc.setdefault("_id", doc.get("id") or f"{self.name}_{len(self._docs) + 1}")
        self._docs.append(doc)
        return InsertOneResult(doc["_id"])

    async def insert_many(self, documents: List[Dict[str, Any]]) -> None:
        for d in documents:
            await self.insert_one(d)

    async def update_one(
        self,
        filt: Dict[str, Any],
        update: Dict[str, Any],
        upsert: bool = False,
    ) -> UpdateResult:
        for doc in self._docs:
            if _match_filter(doc, filt):
                modified = _apply_update(doc, update)
                return UpdateResult(1, 1 if modified else 0)
        if upsert:
            new_doc = copy.deepcopy(filt)
            _apply_update(new_doc, update)
            await self.insert_one(new_doc)
            return UpdateResult(0, 1)
        return UpdateResult(0, 0)

    async def delete_one(self, filt: Dict[str, Any]) -> DeleteResult:
        for idx, doc in enumerate(self._docs):
            if _match_filter(doc, filt):
                self._docs.pop(idx)
                return DeleteResult(1)
        return DeleteResult(0)

    async def delete_many(self, filt: Dict[str, Any]) -> DeleteResult:
        before = len(self._docs)
        self._docs = [d for d in self._docs if not _match_filter(d, filt)]
        return DeleteResult(before - len(self._docs))

    async def count_documents(self, filt: Optional[Dict[str, Any]] = None) -> int:
        if not filt:
            return len(self._docs)
        return sum(1 for d in self._docs if _match_filter(d, filt))


class InMemoryDatabase:
    """Collection container mimicking Motor's AsyncIOMotorDatabase."""

    def __init__(self, name: str):
        self.name = name
        self._collections: Dict[str, InMemoryCollection] = {
            c: InMemoryCollection(c) for c in REQUIRED_COLLECTIONS
        }

    def __getitem__(self, name: str) -> InMemoryCollection:
        if name not in self._collections:
            self._collections[name] = InMemoryCollection(name)
        return self._collections[name]

    def __getattr__(self, name: str) -> InMemoryCollection:
        if name.startswith("_"):
            raise AttributeError(name)
        return self[name]

    def clear(self) -> None:
        for col in self._collections.values():
            col._docs.clear()


@dataclass
class DatabaseState:
    client: Optional[AsyncIOMotorClient] = None
    db: Any = None
    mongodb_connected: bool = False
    mode: str = "uninitialized"  # mongodb | in_memory_fallback | unavailable
    last_error: Optional[str] = None


db_state = DatabaseState()
_memory_db = InMemoryDatabase("recallguard_fallback")


async def ensure_indexes(db: Any) -> None:
    """Create indexes across all 14 forensic collections."""
    await db["users"].create_index([("username", ASCENDING)], unique=True)
    await db["cases"].create_index([("case_id", ASCENDING)], unique=True)
    await db["cases"].create_index([("case_ref", ASCENDING)])
    await db["cases"].create_index([("status", ASCENDING)])
    await db["evidence"].create_index([("evidence_id", ASCENDING)], unique=True)
    await db["evidence"].create_index([("case_id", ASCENDING)])
    await db["evidence"].create_index([("sha256", ASCENDING)])
    await db["interviews"].create_index([("interview_id", ASCENDING)], unique=True)
    await db["interviews"].create_index([("case_id", ASCENDING)])
    await db["transcripts"].create_index([("transcript_id", ASCENDING)], unique=True)
    await db["transcripts"].create_index([("interview_id", ASCENDING)])
    await db["transcript_segments"].create_index([("transcript_id", ASCENDING), ("start_time", ASCENDING)])
    await db["interview_analyses"].create_index([("interview_id", ASCENDING)])
    await db["memory_findings"].create_index([("case_id", ASCENDING)])
    await db["speaker_segments"].create_index([("evidence_id", ASCENDING)])
    await db["speaker_segments"].create_index([("case_id", ASCENDING)])
    await db["court_readiness_assessments"].create_index([("assessment_id", ASCENDING)], unique=True)
    await db["court_readiness_assessments"].create_index([("case_id", ASCENDING)])
    await db["investigation_recommendations"].create_index([("case_id", ASCENDING)])
    await db["reports"].create_index([("report_id", ASCENDING)], unique=True)
    await db["reports"].create_index([("case_id", ASCENDING)])
    await db["audit_logs"].create_index([("timestamp", DESCENDING)])
    await db["audit_logs"].create_index([("resource_id", ASCENDING)])
    await db["legal_references"].create_index([("ref_id", ASCENDING)], unique=True)


async def init_db(force_memory: bool = False) -> DatabaseState:
    """Initialize MongoDB connection or activate clearly labelled fallback if allowed."""
    settings = get_settings()

    if force_memory:
        db_state.client = None
        db_state.db = _memory_db
        db_state.mongodb_connected = False
        db_state.mode = "in_memory_fallback"
        db_state.last_error = "Configured to run in explicit in-memory mode."
        await ensure_indexes(db_state.db)
        return db_state

    try:
        client = AsyncIOMotorClient(
            settings.MONGODB_URI,
            serverSelectionTimeoutMS=2500,
            connectTimeoutMS=2500,
        )
        await client.admin.command("ping")
        db = client[settings.MONGODB_DB_NAME]
        await ensure_indexes(db)
        db_state.client = client
        db_state.db = db
        db_state.mongodb_connected = True
        db_state.mode = "mongodb"
        db_state.last_error = None
        logger.info("Connected to MongoDB database '%s'.", settings.MONGODB_DB_NAME)
        return db_state
    except Exception as exc:
        db_state.client = None
        db_state.mongodb_connected = False
        db_state.last_error = str(exc)
        if settings.ALLOW_IN_MEMORY_FALLBACK:
            db_state.db = _memory_db
            db_state.mode = "in_memory_fallback"
            await ensure_indexes(db_state.db)
            logger.warning(
                "MongoDB unreachable (%s). Running in volatile in-memory fallback mode.",
                exc,
            )
            return db_state
        db_state.db = None
        db_state.mode = "unavailable"
        logger.error("MongoDB unreachable and fallback disabled: %s", exc)
        return db_state


async def close_db() -> None:
    if db_state.client is not None:
        db_state.client.close()
    db_state.client = None


def get_db() -> Any:
    """Dependency providing the active database handle or raising 503 if unavailable."""
    if db_state.db is None:
        raise DatabaseUnavailableError(
            db_state.last_error or "MongoDB connection is unavailable."
        )
    return db_state.db
