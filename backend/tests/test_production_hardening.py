"""Production hardening tests: URL normalization, security headers, rate limit, S3 storage, and prod config guards."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core.config import normalize_database_url, settings
from app.main import _validate_production_configuration, app
from app.services import storage_service


def test_normalize_database_url_converts_postgres_schemes():
    assert normalize_database_url("postgres://u:p@host/db") == "postgresql+psycopg://u:p@host/db"
    assert normalize_database_url("postgresql://u:p@host/db") == "postgresql+psycopg://u:p@host/db"
    assert normalize_database_url("postgresql+psycopg2://u:p@host/db") == "postgresql+psycopg://u:p@host/db"
    assert normalize_database_url("postgresql+psycopg://u:p@host/db") == "postgresql+psycopg://u:p@host/db"
    assert normalize_database_url("sqlite:///:memory:") == "sqlite:///:memory:"


def test_security_headers_are_applied_to_responses():
    client = TestClient(app)
    response = client.get("/health/live")
    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"


def test_production_validation_rejects_unsafe_defaults(monkeypatch):
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "auto_create_tables", True)
    with pytest.raises(RuntimeError, match="AUTO_CREATE_TABLES"):
        _validate_production_configuration()

    monkeypatch.setattr(settings, "auto_create_tables", False)
    monkeypatch.setattr(settings, "auth_secret_key", "short")
    with pytest.raises(Exception, match="AUTH_SECRET_KEY"):
        _validate_production_configuration()

    monkeypatch.setattr(settings, "auth_secret_key", "x" * 40)
    monkeypatch.setattr(settings, "cors_origins", "*")
    with pytest.raises(RuntimeError, match="CORS_ORIGINS"):
        _validate_production_configuration()

    monkeypatch.setattr(settings, "cors_origins", "https://reliefops.example.com")
    monkeypatch.setattr(settings, "media_storage_backend", "local")
    _validate_production_configuration()


def test_rate_limiter_blocks_excess_login_attempts(monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "auth_rate_limit_per_minute", 2)
    client = TestClient(app)
    # 1st and 2nd hit pass rate limiter (422 validation error since body is empty)
    assert client.post("/api/v1/auth/login", headers={"x-forwarded-for": "198.51.100.77"}).status_code == 422
    assert client.post("/api/v1/auth/login", headers={"x-forwarded-for": "198.51.100.77"}).status_code == 422
    # 3rd hit is rate limited
    limited = client.post("/api/v1/auth/login", headers={"x-forwarded-for": "198.51.100.77"})
    assert limited.status_code == 429
    assert "Retry-After" in limited.headers


def test_s3_storage_put_get_delete_with_mock_client(monkeypatch):
    objects: dict[tuple[str, str], bytes] = {}

    class FakeBody:
        def __init__(self, data: bytes):
            self._data = data

        def read(self) -> bytes:
            return self._data

    class FakeS3Client:
        def put_object(self, *, Bucket: str, Key: str, Body: bytes, ContentType: str):
            objects[(Bucket, Key)] = Body

        def get_object(self, *, Bucket: str, Key: str):
            if (Bucket, Key) not in objects:
                raise KeyError(Key)
            return {"Body": FakeBody(objects[(Bucket, Key)])}

        def delete_object(self, *, Bucket: str, Key: str):
            objects.pop((Bucket, Key), None)

        def head_bucket(self, *, Bucket: str):
            return {"ResponseMetadata": {"HTTPStatusCode": 200}}

    fake_client = FakeS3Client()
    monkeypatch.setattr(settings, "media_storage_backend", "s3")
    monkeypatch.setattr(storage_service, "_s3_client", lambda: (fake_client, "reliefops-media"))

    storage_service.put_bytes("image/sample.png", b"png-bytes", content_type="image/png")
    assert storage_service.get_bytes("image/sample.png") == b"png-bytes"
    storage_service.check_storage_ready()
    storage_service.delete_object("image/sample.png")
    assert ("reliefops-media", "image/sample.png") not in objects

