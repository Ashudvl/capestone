"""Pluggable media storage service supporting local disk and S3-compatible object storage."""
from __future__ import annotations

from pathlib import Path, PurePosixPath
from typing import Any

from app.core.config import settings


class StorageError(RuntimeError):
    pass


class StorageNotFoundError(StorageError):
    pass


def _backend() -> str:
    mode = (settings.media_storage_backend or "local").strip().lower()
    if mode not in {"local", "s3"}:
        raise StorageError(f"Unsupported MEDIA_STORAGE_BACKEND: {mode}")
    return mode


def is_s3_backend() -> bool:
    return _backend() == "s3"


def validate_storage_key(storage_key: str) -> str:
    key = (storage_key or "").strip().lstrip("/")
    pure = PurePosixPath(key)
    if not key or ".." in pure.parts:
        raise StorageError("Invalid storage key")
    return key


def local_media_root() -> Path:
    root = Path(settings.media_storage_dir).expanduser()
    if not root.is_absolute():
        root = Path.cwd() / root
    root.mkdir(parents=True, exist_ok=True)
    return root.resolve()


def resolve_local_path(storage_key: str) -> Path:
    key = validate_storage_key(storage_key)
    root = local_media_root()
    target = (root / key).resolve()
    if root not in target.parents:
        raise StorageError("Stored media path failed the storage-root safety check")
    return target


def _s3_client() -> tuple[Any, str]:
    bucket = (settings.s3_bucket or "").strip()
    access_key = (settings.s3_access_key_id or "").strip()
    secret_key = (settings.s3_secret_access_key or "").strip()
    if not bucket or not access_key or not secret_key:
        raise StorageError("S3 storage credentials and S3_BUCKET must be configured when MEDIA_STORAGE_BACKEND=s3")

    import boto3
    from botocore.config import Config

    addressing_style = "path" if settings.s3_force_path_style else "auto"
    client_kwargs: dict[str, Any] = {
        "region_name": (settings.s3_region or "us-east-2").strip(),
        "aws_access_key_id": access_key,
        "aws_secret_access_key": secret_key,
        "config": Config(signature_version="s3v4", s3={"addressing_style": addressing_style}),
    }
    endpoint = (settings.s3_endpoint_url or "").strip()
    if endpoint:
        client_kwargs["endpoint_url"] = endpoint
    return boto3.client("s3", **client_kwargs), bucket


def put_bytes(storage_key: str, data: bytes, *, content_type: str) -> None:
    key = validate_storage_key(storage_key)
    if not is_s3_backend():
        destination = resolve_local_path(key)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
        return

    client, bucket = _s3_client()
    try:
        client.put_object(
            Bucket=bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
        )
    except Exception as exc:
        raise StorageError(f"Failed to upload object to storage: {type(exc).__name__}") from exc


def get_bytes(storage_key: str) -> bytes:
    key = validate_storage_key(storage_key)
    if not is_s3_backend():
        target = resolve_local_path(key)
        if not target.is_file():
            raise StorageNotFoundError("Stored media file is missing")
        return target.read_bytes()

    from botocore.exceptions import ClientError

    client, bucket = _s3_client()
    try:
        response = client.get_object(Bucket=bucket, Key=key)
        return response["Body"].read()
    except ClientError as exc:
        code = str(exc.response.get("Error", {}).get("Code", ""))
        if code in {"NoSuchKey", "404", "NotFound"}:
            raise StorageNotFoundError("Stored media object is missing") from exc
        raise StorageError(f"Failed to read object from storage: {code or type(exc).__name__}") from exc
    except Exception as exc:
        raise StorageError(f"Failed to read object from storage: {type(exc).__name__}") from exc


def delete_object(storage_key: str) -> None:
    key = validate_storage_key(storage_key)
    if not is_s3_backend():
        try:
            resolve_local_path(key).unlink(missing_ok=True)
        except Exception:
            pass
        return

    try:
        client, bucket = _s3_client()
        client.delete_object(Bucket=bucket, Key=key)
    except Exception:
        pass


def check_storage_ready() -> None:
    if not is_s3_backend():
        local_media_root()
        return
    client, bucket = _s3_client()
    client.head_bucket(Bucket=bucket)

