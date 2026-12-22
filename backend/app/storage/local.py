from pathlib import Path

from app.core.errors import AppError


class LocalStorageBackend:
    """Dev-only local filesystem storage with strict path-traversal protection."""

    def __init__(self, root_dir: str) -> None:
        self.root = Path(root_dir).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve_safe(self, key: str) -> Path:
        if not key or key.startswith(("/", "\\")) or ".." in Path(key).parts:
            raise AppError(status_code=400, code="INVALID_STORAGE_KEY", message="Invalid storage key.")
        target = (self.root / key).resolve()
        if target != self.root and self.root not in target.parents:
            raise AppError(status_code=400, code="INVALID_STORAGE_KEY", message="Storage path escape blocked.")
        return target

    def put(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> None:  # noqa: ARG002
        target = self._resolve_safe(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    def get(self, key: str) -> bytes:
        target = self._resolve_safe(key)
        if not target.is_file():
            raise AppError(status_code=404, code="STORAGE_OBJECT_NOT_FOUND", message="Stored object not found.")
        return target.read_bytes()

    def delete(self, key: str) -> None:
        if not key:
            return
        target = self._resolve_safe(key)
        if target.is_file():
            target.unlink()

    def exists(self, key: str) -> bool:
        target = self._resolve_safe(key)
        return target.is_file()
