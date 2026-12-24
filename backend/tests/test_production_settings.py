import pytest

from app import config


def _with(monkeypatch, **values):
    for k, v in values.items():
        monkeypatch.setattr(config.settings, k, v)


def test_production_refuses_the_dev_secret(monkeypatch):
    _with(monkeypatch, environment="production", jwt_secret="dev-only-secret-change-me-in-production-0123456789", gemini_api_key="k")
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        config.check_production_settings()


def test_production_needs_a_gemini_key(monkeypatch):
    _with(monkeypatch, environment="production", jwt_secret="x" * 48, gemini_api_key="")
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        config.check_production_settings()


def test_production_with_real_settings_boots_and_development_never_blocks(monkeypatch):
    _with(monkeypatch, environment="production", jwt_secret="x" * 48, gemini_api_key="k")
    config.check_production_settings()
    _with(monkeypatch, environment="development", jwt_secret="dev-only-x", gemini_api_key="")
    config.check_production_settings()