from app.core.errors import AppError


class S3StorageBackend:
    """S3-compatible (Cloudflare R2 / AWS S3) backend for Render production."""

    def __init__(
        self,
        *,
        bucket: str,
        access_key_id: str,
        secret_access_key: str,
        endpoint_url: str = "",
        region: str = "auto",
    ) -> None:
        if not bucket or not access_key_id or not secret_access_key:
            raise RuntimeError("S3 storage credentials are incomplete.")
        try:
            import boto3  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError("Install boto3 to enable STORAGE_BACKEND=s3.") from exc

        kwargs = {
            "aws_access_key_id": access_key_id,
            "aws_secret_access_key": secret_access_key,
            "region_name": region or "auto",
        }
        if endpoint_url:
            kwargs["endpoint_url"] = endpoint_url
        self._bucket = bucket
        self._client = boto3.client("s3", **kwargs)

    def put(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> None:
        self._client.put_object(Bucket=self._bucket, Key=key, Body=data, ContentType=content_type)

    def get(self, key: str) -> bytes:
        try:
            resp = self._client.get_object(Bucket=self._bucket, Key=key)
            return resp["Body"].read()
        except Exception as exc:
            raise AppError(status_code=404, code="STORAGE_OBJECT_NOT_FOUND", message="Stored object not found.") from exc

    def delete(self, key: str) -> None:
        if not key:
            return
        self._client.delete_object(Bucket=self._bucket, Key=key)

    def exists(self, key: str) -> bool:
        try:
            self._client.head_object(Bucket=self._bucket, Key=key)
            return True
        except Exception:
            return False
