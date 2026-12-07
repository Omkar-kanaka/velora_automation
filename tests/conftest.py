"""Suite-level ordering and the primary Settings baseline.

1. Run order: tests under tests/settings/ always run first, then auth, navigation, and
   projects/workflow, so the app is configured before any other page is exercised.
2. Primary baseline (the ONLY settings the suite ever saves), applied once per session through
   the Settings UI before the first settings/projects/workflow test:
     - Database : PostgreSQL profile
     - AI model : Gemini profile (only when the server does not manage the model)
     - Storage  : Local folder
   Every other database / AI provider / storage type is exercised with Test connection only.

Set VELORA_SKIP_ENV_BOOTSTRAP=1 to skip the baseline (debugging only).
"""

import os
from typing import Any

import pytest

from config.config import get_llm_api_key
from utils.logger import get_logger

logger = get_logger(__name__)

# Lower rank runs first; anything not listed keeps its place after these groups.
_DIRECTORY_RANK = {"settings": 0, "auth": 1, "navigation": 2, "projects": 3}
_BASELINE_MARKERS = {"settings", "projects", "projects_list", "workflow"}
_BASELINE_STATE: dict[str, Any] = {"done": False, "error": None, "summary": ""}
_LOCAL_STORAGE_TYPE = "local"


def pytest_collection_modifyitems(session: pytest.Session, config: pytest.Config, items: list[pytest.Item]) -> None:
    """Stable-sort collected tests so Settings runs before every other page."""
    def rank(item: pytest.Item) -> int:
        parts = item.path.parts
        if "tests" in parts:
            idx = parts.index("tests")
            if idx + 1 < len(parts):
                return _DIRECTORY_RANK.get(parts[idx + 1], len(_DIRECTORY_RANK))
        return len(_DIRECTORY_RANK)

    items.sort(key=rank)


def _persona(request: pytest.FixtureRequest) -> str:
    callspec = getattr(request.node, "callspec", None)
    return callspec.params.get("users", "valid_user") if callspec else "valid_user"


def _database_matches(saved: dict[str, Any], profile: dict[str, Any]) -> bool:
    return (
        str(saved.get("kind", "")).lower() == profile["kind"]
        and saved.get("host") == profile["host"]
        and str(saved.get("port")) == str(profile["port"])
        and saved.get("database") == profile["database"]
        and saved.get("username") == profile["username"]
    )


def _apply_primary_baseline(request: pytest.FixtureRequest) -> str:
    request.getfixturevalue("authenticated_user")
    browser_session = request.getfixturevalue("browser_session")
    settings_service = request.getfixturevalue("settings_service")
    settings_page = request.getfixturevalue("settings_page")
    data = request.getfixturevalue("settings_test_data")
    baseline = data["primary_baseline"]

    if not browser_session.bearer_token:
        browser_session.page.wait_for_timeout(1000)
    token = browser_session.bearer_token
    if not token:
        raise RuntimeError("No bearer token captured; cannot read /v1/settings for the primary baseline.")

    current = settings_service.get_settings(token)
    actions: list[str] = []

    # 1. Database -> PostgreSQL
    db_profile = next(p for p in data["database_profiles"] if p["name"] == baseline["database"])
    saved_db = current.get("database", {})
    if saved_db.get("managed_by_config"):
        actions.append("database: managed by server config")
    elif _database_matches(saved_db, db_profile):
        actions.append(f"database: {baseline['database']} already saved")
    else:
        settings_page.open()
        settings_page.open_database_edit_form()
        settings_page.fill_database_form(db_profile)
        _, payload, feedback = settings_page.test_database_connection()
        if not payload.get("ok"):
            settings_page.cancel_database_edit_form()
            raise RuntimeError(f"Baseline database ({baseline['database']}) Test connection failed: {feedback}")
        status, _ = settings_page.save_database_config()
        if status >= 400:
            raise RuntimeError(f"Saving baseline database failed (HTTP {status})")
        actions.append(f"database: saved {baseline['database']}")
        # On a fresh install, model/storage report only {needs_database: true} until a DB is saved.
        current = settings_service.get_settings(token)

    # 2. AI model -> Gemini (only when not server-managed)
    saved_model = current.get("model", {})
    ai_profile = next(p for p in data["ai_model"]["profiles"] if p["name"] == baseline["ai_model"])
    if saved_model.get("managed_by_config"):
        actions.append("AI model: managed by server config (left as is)")
    elif saved_model.get("configured") and saved_model.get("model") == ai_profile["model"]:
        actions.append(f"AI model: {baseline['ai_model']} already saved")
    else:
        api_key = get_llm_api_key(ai_profile["env_key"])
        if not api_key:
            raise RuntimeError(
                f"Baseline AI model needs {ai_profile['env_key']} in .env (AI model is not managed by the server)."
            )
        settings_page.open()
        settings_page.open_ai_model_edit_form()
        settings_page.fill_ai_model_form(ai_profile, api_key=api_key)
        _, payload, feedback = settings_page.test_ai_model_connection()
        if not payload.get("ok"):
            settings_page.cancel_ai_model_form()
            raise RuntimeError(f"Baseline AI model ({baseline['ai_model']}) Test connection failed: {feedback}")
        status, _ = settings_page.save_ai_model_config()
        if status >= 400:
            raise RuntimeError(f"Saving baseline AI model failed (HTTP {status})")
        actions.append(f"AI model: saved {baseline['ai_model']} ({ai_profile['model']})")

    # 3. Storage -> Local folder
    saved_storage = current.get("storage", {})
    if saved_storage.get("managed_by_config"):
        actions.append("storage: managed by server config")
    elif saved_storage.get("type") == _LOCAL_STORAGE_TYPE:
        actions.append("storage: Local folder already saved")
    else:
        settings_page.open()
        settings_page.open_storage_edit_form()
        settings_page.select_storage_type(baseline["storage"])
        status, _ = settings_page.save_storage_config()
        if status >= 400:
            raise RuntimeError(f"Saving baseline storage (Local folder) failed (HTTP {status})")
        if settings_service.get_storage_settings(token).get("type") != _LOCAL_STORAGE_TYPE:
            raise RuntimeError("Storage is still not 'local' after saving the Local folder baseline.")
        actions.append(f"storage: saved {baseline['storage']} (was {saved_storage.get('type')})")

    if any("saved " in a for a in actions):
        settings_page.navigate_to("/app")
    return "; ".join(actions)


@pytest.fixture(autouse=True)
def primary_settings_baseline(request: pytest.FixtureRequest) -> None:
    """Apply the primary Settings baseline once per session before settings/projects/workflow tests."""
    if os.getenv("VELORA_SKIP_ENV_BOOTSTRAP") == "1":
        return
    markers = {m.name for m in request.node.iter_markers()}
    if not markers & _BASELINE_MARKERS or _persona(request) != "valid_user":
        return
    if _BASELINE_STATE["error"]:
        pytest.fail(f"Primary settings baseline unavailable: {_BASELINE_STATE['error']}", pytrace=False)
    if _BASELINE_STATE["done"]:
        return
    try:
        summary = _apply_primary_baseline(request)
    except Exception as exc:
        _BASELINE_STATE["error"] = str(exc)
        logger.error("Primary settings baseline failed: %s", exc)
        pytest.fail(f"Primary settings baseline failed: {exc}", pytrace=False)
    _BASELINE_STATE.update(done=True, summary=summary)
    logger.info("Primary settings baseline ready -> %s", summary)


@pytest.fixture(scope="function")
def primary_baseline_summary() -> str:
    """What the baseline bootstrap found/saved this session (for SET-00 reporting)."""
    return _BASELINE_STATE["summary"]
