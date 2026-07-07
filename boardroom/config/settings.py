from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Exports .env into the real process environment. Needed because
# google-generativeai / google-adk read GOOGLE_API_KEY directly from
# os.environ — they have no knowledge of this Settings class or its own
# env_file loading below, which only populates *this* object's typed fields.
load_dotenv()


class Settings(BaseSettings):
    # populate_by_name=True: google_api_key below sets validation_alias, and
    # by default that makes the alias (GOOGLE_API_KEY) the *only* accepted
    # constructor kwarg — this lets Settings(google_api_key=...) also work,
    # which tests (and any other direct-construction caller) reasonably
    # expect to just work with the Python attribute name.
    model_config = SettingsConfigDict(
        env_file=".env", env_prefix="BOARDROOM_", populate_by_name=True, extra="ignore"
    )

    # Gemini. GOOGLE_API_KEY deliberately has no BOARDROOM_ prefix: it's
    # Gemini's own conventional env var name, not one of this app's own
    # settings, so it must read that literal name via validation_alias
    # rather than falling under env_prefix below — otherwise this field
    # would silently always read empty from a BOARDROOM_GOOGLE_API_KEY that
    # nothing ever sets (confirmed as a real, silent bug: a correctly
    # populated .env made os.environ["GOOGLE_API_KEY"] non-empty, but this
    # field stayed "" because of the mismatched prefix).
    google_api_key: str = Field(default="", validation_alias="GOOGLE_API_KEY")
    model: str = "gemini-2.0-flash"

    # Supabase
    supabase_url: str = ""
    supabase_anon_key: str = ""
    persistence_enabled: bool = False

    # Pipeline
    timeout_seconds: int = 120


settings = Settings()


class MissingApiKeyError(RuntimeError):
    """Raised when a Gemini call is attempted without GOOGLE_API_KEY
    configured — meant to be raised early (see require_google_api_key),
    before any LlmAgent is constructed, rather than surfacing as whatever
    generic error the underlying SDK raises once a real call is attempted."""


def require_google_api_key(config: Settings | None = None) -> None:
    """
    Fail fast with a clear, specific message if GOOGLE_API_KEY isn't
    configured. Call this before constructing any Gemini-backed agent.

    `config` defaults to this module's singleton; accepting it as a
    parameter is what makes this testable without mutating global state.
    """
    config = config or settings
    if not config.google_api_key:
        raise MissingApiKeyError(
            "GOOGLE_API_KEY is not configured. Create a .env file in the project "
            "root with the line GOOGLE_API_KEY=your_key_here (see .env.example), "
            "or set it as a real environment variable, then restart the app. "
            "Get a key at https://ai.google.dev/gemini-api/docs/api-key"
        )


def _print_startup_diagnostic() -> None:
    """Runs once at import time. Reports whether the key was found — never
    the key's value, only its presence — so anyone starting the app (via
    `streamlit run`, the `boardroom` console script, or a plain Python
    shell) sees this in their terminal immediately, before submitting an
    idea and waiting for a failure deep in the pipeline.

    flush=True matters here specifically because streamlit is a
    long-running server process: Python fully block-buffers stdout when
    it isn't attached to a terminal (e.g. `streamlit run ... > log.txt`,
    or any process manager that captures output via a pipe), so a couple
    of short print() calls can sit unflushed indefinitely in a process
    that never exits on its own — confirmed directly against a real
    `streamlit run` process before adding this.
    """
    if settings.google_api_key:
        print("[Boardroom AI] GOOGLE_API_KEY detected — Gemini calls are enabled.", flush=True)
    else:
        print(
            "[Boardroom AI] WARNING: GOOGLE_API_KEY was not found.\n"
            "  Gemini calls will fail until it's set. To fix this:\n"
            "    1. Create a .env file in the project root (see .env.example).\n"
            "    2. Add the line: GOOGLE_API_KEY=your_key_here\n"
            "    3. Restart the app.\n"
            "  Get a key at https://ai.google.dev/gemini-api/docs/api-key",
            flush=True,
        )


_print_startup_diagnostic()
