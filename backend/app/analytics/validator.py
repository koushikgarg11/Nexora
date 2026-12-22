"""Secure file validation, encoding handling, zip-bomb defense, and DataFrame parsing."""
import hashlib
import io
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import pandas as pd

from app.core.errors import AppError

ALLOWED_EXTENSIONS = {".csv", ".xlsx"}
XLSX_MAGIC_BYTES = b"PK\x03\x04"
MAX_XLSX_UNCOMPRESSED_BYTES = 150 * 1024 * 1024  # 150 MB
MAX_XLSX_COMPRESSION_RATIO = 100.0
NULL_TOKENS = ["", "NA", "N/A", "na", "n/a", "NULL", "null", "None", "none", "-", "--"]


@dataclass(frozen=True)
class ValidatedUpload:
    safe_filename: str
    file_format: Literal["csv", "xlsx"]
    checksum_sha256: str
    size_bytes: int
    dataframe: pd.DataFrame


def sanitize_filename(filename: str) -> str:
    base = Path(filename or "dataset.csv").name
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._")
    return cleaned[:200] or "dataset"


def _deduplicate_columns(columns: list[object]) -> list[str]:
    seen: dict[str, int] = {}
    result: list[str] = []
    for idx, col in enumerate(columns):
        name = str(col).strip() if col is not None and str(col).strip() != "" else f"column_{idx + 1}"
        if name.startswith("Unnamed:"):
            name = f"column_{idx + 1}"
        count = seen.get(name, 0)
        seen[name] = count + 1
        result.append(name if count == 0 else f"{name}_{count + 1}")
    return result


def _validate_xlsx_zip(raw_bytes: bytes) -> None:
    if not raw_bytes.startswith(XLSX_MAGIC_BYTES):
        raise AppError(
            status_code=400,
            code="INVALID_FILE_SIGNATURE",
            message="File does not match the XLSX (ZIP) signature.",
        )
    try:
        with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as zf:
            total_uncompressed = 0
            total_compressed = 0
            for info in zf.infolist():
                total_uncompressed += max(0, info.file_size)
                total_compressed += max(0, info.compress_size)
            if total_uncompressed > MAX_XLSX_UNCOMPRESSED_BYTES:
                raise AppError(
                    status_code=413,
                    code="ZIP_BOMB_DETECTED",
                    message="XLSX uncompressed size exceeds safety limits.",
                )
            if total_compressed > 0 and (total_uncompressed / total_compressed) > MAX_XLSX_COMPRESSION_RATIO:
                raise AppError(
                    status_code=400,
                    code="ZIP_BOMB_DETECTED",
                    message="XLSX compression ratio exceeds safety limits.",
                )
    except zipfile.BadZipFile as exc:
        raise AppError(status_code=400, code="CORRUPT_XLSX", message="Uploaded XLSX archive is corrupted.") from exc


def _parse_csv(raw_bytes: bytes, *, max_rows: int) -> pd.DataFrame:
    last_error: Exception | None = None
    for encoding in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            text = raw_bytes.decode(encoding)
            # Chunked read avoids runaway memory while checking row limits strictly.
            chunks: list[pd.DataFrame] = []
            total_rows = 0
            reader = pd.read_csv(
                io.StringIO(text),
                na_values=NULL_TOKENS,
                keep_default_na=True,
                chunksize=25_000,
                low_memory=False,
            )
            for chunk in reader:
                total_rows += len(chunk)
                if total_rows > max_rows:
                    raise AppError(
                        status_code=413,
                        code="ROW_LIMIT_EXCEEDED",
                        message=f"Dataset exceeds the maximum allowed {max_rows:,} rows.",
                    )
                chunks.append(chunk)
            if not chunks:
                # Header-only CSV yields 0 chunks -> preserve headers and return empty DF.
                header_df = pd.read_csv(io.StringIO(text), nrows=0)
                return header_df
            return pd.concat(chunks, ignore_index=True)
        except AppError:
            raise
        except UnicodeDecodeError as exc:
            last_error = exc
            continue
        except pd.errors.EmptyDataError as exc:
            raise AppError(status_code=400, code="EMPTY_DATASET", message="Uploaded CSV contains no data or headers.") from exc
        except pd.errors.ParserError as exc:
            raise AppError(status_code=400, code="CSV_PARSE_ERROR", message=f"Malformed CSV file: {exc}") from exc

    raise AppError(
        status_code=400,
        code="ENCODING_ERROR",
        message="Unable to decode CSV file using UTF-8 or Latin-1.",
        details={"detail": str(last_error) if last_error else ""},
    )


def _parse_xlsx(raw_bytes: bytes, *, max_rows: int) -> pd.DataFrame:
    _validate_xlsx_zip(raw_bytes)
    try:
        df = pd.read_excel(
            io.BytesIO(raw_bytes),
            sheet_name=0,
            engine="openpyxl",
            na_values=NULL_TOKENS,
            keep_default_na=True,
        )
    except Exception as exc:
        raise AppError(status_code=400, code="XLSX_PARSE_ERROR", message=f"Unable to parse XLSX workbook: {exc}") from exc

    if len(df) > max_rows:
        raise AppError(
            status_code=413,
            code="ROW_LIMIT_EXCEEDED",
            message=f"Dataset exceeds the maximum allowed {max_rows:,} rows.",
        )
    return df


def validate_and_parse_upload(
    *,
    filename: str,
    raw_bytes: bytes,
    max_size_mb: int = 25,
    max_rows: int = 250_000,
    max_columns: int = 200,
) -> ValidatedUpload:
    if not raw_bytes:
        raise AppError(status_code=400, code="EMPTY_FILE", message="Uploaded file is empty (0 bytes).")

    max_bytes = max_size_mb * 1024 * 1024
    if len(raw_bytes) > max_bytes:
        raise AppError(
            status_code=413,
            code="FILE_TOO_LARGE",
            message=f"File exceeds the maximum allowed size of {max_size_mb} MB.",
        )

    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise AppError(
            status_code=400,
            code="UNSUPPORTED_FILE_TYPE",
            message="Only .csv and .xlsx files are supported.",
            details={"extension": ext or "none"},
        )

    file_format: Literal["csv", "xlsx"] = "xlsx" if ext == ".xlsx" else "csv"
    df = _parse_xlsx(raw_bytes, max_rows=max_rows) if file_format == "xlsx" else _parse_csv(raw_bytes, max_rows=max_rows)

    if len(df.columns) == 0:
        raise AppError(status_code=400, code="EMPTY_DATASET", message="Uploaded dataset has no columns.")
    if len(df.columns) > max_columns:
        raise AppError(
            status_code=413,
            code="COLUMN_LIMIT_EXCEEDED",
            message=f"Dataset exceeds the maximum allowed {max_columns} columns.",
        )
    if len(df) == 0:
        raise AppError(status_code=400, code="EMPTY_DATASET", message="Uploaded dataset contains headers only (0 rows).")

    df.columns = _deduplicate_columns(list(df.columns))
    checksum = hashlib.sha256(raw_bytes).hexdigest()
    return ValidatedUpload(
        safe_filename=sanitize_filename(filename),
        file_format=file_format,
        checksum_sha256=checksum,
        size_bytes=len(raw_bytes),
        dataframe=df,
    )
