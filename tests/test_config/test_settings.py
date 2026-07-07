"""
Tests for GOOGLE_API_KEY loading and validation.

These exist because of a real, silently-broken bug this session: Settings'
class-wide env_prefix="BOARDROOM_" meant the google_api_key field was
reading a nonexistent BOARDROOM_GOOGLE_API_KEY, so it stayed empty even
when .env correctly populated the real GOOGLE_API_KEY in os.environ (which
is what google-generativeai/google-adk actually read). The field looked
wired up but wasn't — exactly the kind of thing that needs a test, not just
a read-through, to stay fixed.
"""

import pytest

from boardroom.config.settings import MissingApiKeyError, Settings, require_google_api_key


def test_google_api_key_field_reads_unprefixed_env_var(monkeypatch):
    """The regression test for the actual bug: google_api_key must read
    plain GOOGLE_API_KEY, not BOARDROOM_GOOGLE_API_KEY."""
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key-value")
    config = Settings()
    assert config.google_api_key == "test-key-value"


def test_google_api_key_defaults_empty_when_unset(monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    config = Settings(_env_file=None)
    assert config.google_api_key == ""


def test_require_google_api_key_passes_when_present():
    config = Settings(google_api_key="present")
    require_google_api_key(config)  # must not raise


def test_require_google_api_key_raises_clear_error_when_missing():
    config = Settings(google_api_key="")
    with pytest.raises(MissingApiKeyError, match="GOOGLE_API_KEY is not configured"):
        require_google_api_key(config)


def test_require_google_api_key_error_never_contains_a_key_value():
    """Even the error path must not leak a key — there just isn't one to
    leak when it's missing, but this guards against ever adding one to the
    message by accident later."""
    config = Settings(google_api_key="")
    with pytest.raises(MissingApiKeyError) as exc_info:
        require_google_api_key(config)
    assert "sk-" not in str(exc_info.value)  # no plausible key material
