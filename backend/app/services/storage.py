"""Modular storage layer separating immutable evidence files from derived artifacts and reports."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional

from app.core.config import get_settings
from app.core.security import sanitize_filename


class StorageBackend(ABC):
    """Abstract storage interface so local storage can be swapped for object storage."""

    @abstractmethod
    def save_original_evidence(self, case_id: str, evidence_id: str, filename: str, data: bytes) -> str:
        """Persist immutable original evidence bytes and return relative storage key."""

    @abstractmethod
    def resolve_path(self, storage_key: str) -> Path:
        """Resolve a storage key safely to a readable local file path."""

    @abstractmethod
    def exists(self, storage_key: str) -> bool:
        """Check whether stored object exists."""

    @abstractmethod
    def save_derived(self, subdir: str, filename: str, data: bytes) -> str:
        """Persist derived artifacts (converted WAV, waveforms, reports) separately."""


class LocalStorageBackend(StorageBackend):
    """Local filesystem storage keeping original evidence strictly separate from derived files."""

    def __init__(self, root: Optional[Path] = None):
        settings = get_settings()
        self.root = (root or Path(settings.STORAGE_ROOT)).resolve()
        self.evidence_dir = self.root / "evidence"
        self.derived_dir = self.root / "derived"
        self.reports_dir = self.root / "reports"
        for d in (self.evidence_dir, self.derived_dir, self.reports_dir):
            d.mkdir(parents=True, exist_ok=True)

    def _safe_join(self, base: Path, *parts: str) -> Path:
        candidate = base.joinpath(*parts).resolve()
        if not str(candidate).startswith(str(self.root)):
            raise ValueError("Attempted path traversal outside storage root.")
        return candidate

    def save_original_evidence(self, case_id: str, evidence_id: str, filename: str, data: bytes) -> str:
        safe_case = sanitize_filename(case_id)
        safe_name = sanitize_filename(filename)
        target_dir = self._safe_join(self.evidence_dir, safe_case)
        target_dir.mkdir(parents=True, exist_ok=True)
        target_file = self._safe_join(target_dir, f"{evidence_id}_{safe_name}")
        if target_file.exists():
            raise FileExistsError(f"Original evidence file already exists: {target_file.name}")
        with open(target_file, "wb") as handle:
            handle.write(data)
        return str(target_file.relative_to(self.root)).replace("\\", "/")

    def resolve_path(self, storage_key: str) -> Path:
        if not storage_key:
            raise FileNotFoundError("Empty storage key.")
        path = self._safe_join(self.root, storage_key)
        return path

    def exists(self, storage_key: str) -> bool:
        try:
            return self.resolve_path(storage_key).is_file()
        except Exception:
            return False

    def save_derived(self, subdir: str, filename: str, data: bytes) -> str:
        safe_sub = sanitize_filename(subdir)
        safe_name = sanitize_filename(filename)
        base = self.reports_dir if safe_sub == "reports" else self._safe_join(self.derived_dir, safe_sub)
        base.mkdir(parents=True, exist_ok=True)
        target = self._safe_join(base, safe_name)
        with open(target, "wb") as handle:
            handle.write(data)
        return str(target.relative_to(self.root)).replace("\\", "/")


_storage_instance: Optional[LocalStorageBackend] = None


def get_storage() -> LocalStorageBackend:
    global _storage_instance
    if _storage_instance is None:
        _storage_instance = LocalStorageBackend()
    return _storage_instance
