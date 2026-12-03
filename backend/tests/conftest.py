"""Test isolation defaults so local .env overrides do not leak into unit/integration tests."""
import pytest

from app.core.config import settings


@pytest.fixture(autouse=True)
def _isolate_runtime_settings(monkeypatch):
    monkeypatch.setattr(settings, "media_storage_backend", "local")
    monkeypatch.setattr(settings, "rate_limit_enabled", False)

