"""Settings Configuration & Connectivity Test Suite (/app/settings) — SET-00 through SET-15.

Only the primary baseline (tests/conftest.py) is ever saved; every other provider uses Test connection only.
"""

from typing import Any

import pytest

from config.config import UserCredentials, get_env_secret, get_llm_api_key
from pages.settings_page import SettingsPage


@pytest.mark.smoke
@pytest.mark.settings
@pytest.mark.tc("SET-00")
@pytest.mark.parametrize("users", ["valid_user"], indirect=True)
def test_primary_settings_baseline_is_saved(
    authenticated_user: UserCredentials,
    browser_session: Any,
    settings_page: SettingsPage,
    settings_service: Any,
    settings_test_data: dict[str, Any],
    primary_baseline_summary: str,
) -> None:
    """SET-00: Primary baseline (runs first) — PostgreSQL, Gemini (unless server-managed) and Local folder are saved."""
    baseline = settings_test_data["primary_baseline"]
    db_profile = next(p for p in settings_test_data["database_profiles"] if p["name"] == baseline["database"])
    ai_profile = next(p for p in settings_test_data["ai_model"]["profiles"] if p["name"] == baseline["ai_model"])
    saved = settings_service.get_settings(browser_session.bearer_token)

    assert saved["database"].get("kind") == db_profile["kind"], f"Database baseline not saved: {saved['database']}"
    assert saved["database"].get("database") == db_profile["database"]
    if not saved["model"].get("managed_by_config"):
        assert saved["model"].get("configured") is True, f"AI model baseline not saved: {saved['model']}"
        assert saved["model"].get("model") == ai_profile["model"]
    assert saved["storage"].get("type") == "local", f"Storage baseline not saved: {saved['storage']}"

    settings_page.open()
    assert db_profile["option_text"] in settings_page.get_database_header_summary()
    if not saved["model"].get("managed_by_config"):
        assert ai_profile["model"] in settings_page.get_ai_model_header_summary()
    assert settings_page.get_storage_header_summary() == settings_test_data["storage"]["default_header_text"]


@pytest.mark.smoke
@pytest.mark.settings
@pytest.mark.ui
@pytest.mark.tc("SET-01")
@pytest.mark.parametrize("users", ["valid_user"], indirect=True)
def test_settings_displays_database_ai_model_and_storage_sections(
    authenticated_user: UserCredentials,
    settings_page: SettingsPage,
    settings_test_data: dict[str, Any],
    ai_model_settings: dict[str, Any],
) -> None:
    """SET-01: Settings page renders all 3 sections; AI model card matches backend managed_by_config mode."""
    settings_page.open()

    assert settings_page.get_heading_text() == "Settings"
    assert settings_page.is_database_section_visible()
    assert settings_page.is_ai_model_section_visible()
    assert settings_page.is_storage_section_visible()

    managed_text = settings_test_data["ai_model"]["managed_by_config_text"]
    ai_section_text = settings_page.get_ai_model_section_text()

    if ai_model_settings.get("managed_by_config"):
        # Server-managed mode: read-only notice, no Edit control
        assert managed_text in ai_section_text, (
            f"Backend reports managed_by_config=true but card text was: '{ai_section_text}'"
        )
        assert not settings_page.is_ai_model_edit_button_visible(timeout_ms=1000), (
            "Edit button must be hidden when the AI model is managed by server config"
        )
    elif not ai_model_settings.get("configured"):
        # Not configured: 'Not set' badge and the provider form is shown inline (no Edit control)
        assert managed_text not in ai_section_text
        assert settings_page.is_ai_model_not_set(), (
            f"Backend reports configured=false but card has no 'Not set' badge: '{ai_section_text}'"
        )
        assert settings_page.is_ai_model_inline_form_visible(), "Provider form should be open when no model is set"
        assert not settings_page.is_ai_model_edit_button_visible(timeout_ms=1000)
    else:
        # UI-editable mode: '<provider> · <model>' summary with an Edit control
        assert managed_text not in ai_section_text, (
            f"Backend reports managed_by_config=false but card still shows '{managed_text}'"
        )
        assert not settings_page.is_ai_model_not_set(timeout_ms=1000)
        assert settings_page.is_ai_model_edit_button_visible(), (
            "Edit button must be visible when the AI model is editable"
        )
        configured_model = ai_model_settings.get("model")
        if ai_model_settings.get("configured") and configured_model:
            summary = settings_page.get_ai_model_header_summary()
            assert configured_model in summary, (
                f"Expected configured model '{configured_model}' in AI model summary, got '{summary}'"
            )


@pytest.mark.regression
@pytest.mark.settings
@pytest.mark.ui
@pytest.mark.tc("SET-02")
@pytest.mark.parametrize("users", ["valid_user"], indirect=True)
def test_database_edit_form_expands_and_cancel_restores_summary(
    authenticated_user: UserCredentials,
    settings_page: SettingsPage,
    settings_test_data: dict[str, Any],
) -> None:
    """SET-02: Expanding Database Edit form, modifying Port, and clicking Cancel keeps saved config intact."""
    settings_page.open()
    original_summary = settings_page.get_database_section_text()

    settings_page.open_database_edit_form()
    assert settings_page.is_database_edit_form_open()

    settings_page.enter_database_port(settings_test_data["database"]["temp_edit_port"])
    settings_page.cancel_database_edit_form()

    assert not settings_page.is_database_edit_form_open()
    assert settings_page.get_database_section_text() == original_summary


@pytest.mark.regression
@pytest.mark.settings
@pytest.mark.tc("SET-03")
@pytest.mark.parametrize("users", ["valid_user"], indirect=True)
def test_database_test_connection_returns_status_feedback(
    authenticated_user: UserCredentials,
    settings_page: SettingsPage,
    settings_test_data: dict[str, Any],
) -> None:
    """SET-03: Database Test connection must strictly assert green 'Connection works.' feedback."""
    postgres_profile = next(
        p for p in settings_test_data["database_profiles"] if p["name"] == "PostgreSQL"
    )
    settings_page.open()
    settings_page.open_database_edit_form()

    try:
        settings_page.enter_database_password(postgres_profile["password"])
        status_code, payload, feedback_text = settings_page.test_database_connection()

        # Primary assertion: Strictly assert visible UI feedback text on the screen
        assert feedback_text == settings_test_data["database"]["expected_success_text"], (
            f"Test connection failed on UI! Expected '{settings_test_data['database']['expected_success_text']}', "
            f"but UI displayed: '{feedback_text}'"
        )
        assert status_code == 200, f"Expected HTTP 200 but received {status_code}"
        assert payload.get("ok") is True, f"Connection failed with payload error: {payload.get('error')}"
    finally:
        settings_page.cancel_database_edit_form()


@pytest.mark.regression
@pytest.mark.settings
@pytest.mark.tc("SET-04")
@pytest.mark.parametrize("users", ["valid_user"], indirect=True)
def test_database_test_connection_fails_with_invalid_port_and_cancel_preserves_config(
    authenticated_user: UserCredentials,
    settings_page: SettingsPage,
    settings_test_data: dict[str, Any],
) -> None:
    """SET-04: Unreachable DB port reports connection error and Cancel preserves original DB config."""
    db_data = settings_test_data["database"]
    settings_page.open()
    original_summary = settings_page.get_database_section_text()

    settings_page.open_database_edit_form()
    settings_page.enter_database_port(db_data["invalid_port"])
    status_code, payload, feedback_text = settings_page.test_database_connection()

    assert status_code == 200
    assert payload.get("ok") is False
    assert db_data["expected_unreachable_text"] in feedback_text
    assert db_data["invalid_port"] in feedback_text

    settings_page.cancel_database_edit_form()
    assert settings_page.get_database_section_text() == original_summary


def _storage_profile(storage_data: dict[str, Any], name: str) -> dict[str, Any]:
    return next(p for p in storage_data["connection_profiles"] if p["name"] == name)


def _storage_values(profile: dict[str, Any], overrides: dict[str, str] | None = None) -> dict[str, str]:
    """Profile field values plus secrets from .env (with documented emulator defaults)."""
    values = dict(profile.get("fields", {}))
    for field, source in profile.get("env_fields", {}).items():
        values[field] = get_env_secret(source["env"]) or source.get("default", "")
    values.update(overrides or {})
    return values


def _assert_storage_still_local(settings_service: Any, browser_session: Any) -> None:
    saved = settings_service.get_storage_settings(browser_session.bearer_token)
    assert saved.get("type") == "local", f"Storage must stay on the Local folder baseline, but API shows: {saved}"


@pytest.mark.regression
@pytest.mark.settings
@pytest.mark.ui
@pytest.mark.tc("SET-05")
@pytest.mark.parametrize("users", ["valid_user"], indirect=True)
def test_storage_type_dropdown_lists_all_providers_and_fields(
    authenticated_user: UserCredentials,
    settings_page: SettingsPage,
    settings_test_data: dict[str, Any],
) -> None:
    """SET-05: Storage Type lists all 5 providers; each type shows its own fields; secrets masked; Cancel restores."""
    storage_data = settings_test_data["storage"]
    settings_page.open()
    original_summary = settings_page.get_storage_header_summary()
    assert original_summary == storage_data["default_header_text"]

    settings_page.open_storage_edit_form()
    try:
        assert settings_page.get_selected_storage_type() == "Local folder"
        assert settings_page.get_storage_type_options() == storage_data["storage_types"]

        for type_label, expected_fields in storage_data["type_fields"].items():
            settings_page.select_storage_type(type_label)
            assert settings_page.get_visible_storage_field_ids() == expected_fields, (
                f"Unexpected fields for storage type '{type_label}'"
            )
            for secret in set(expected_fields) & set(storage_data["secret_fields"]):
                assert settings_page.is_storage_secret_masked(secret), f"'{secret}' must be masked for '{type_label}'"
    finally:
        settings_page.cancel_storage_edit_form()

    assert not settings_page.is_storage_edit_form_open()
    assert settings_page.get_storage_header_summary() == original_summary


@pytest.mark.regression
@pytest.mark.settings
@pytest.mark.tc("SET-06")
@pytest.mark.parametrize("users", ["valid_user"], indirect=True)
def test_storage_local_folder_test_connection_succeeds(
    authenticated_user: UserCredentials,
    settings_page: SettingsPage,
    settings_test_data: dict[str, Any],
) -> None:
    """SET-06: Local folder (baseline) Test connection shows 'Connection works.'."""
    expected = settings_test_data["storage"]["expected_success_text"]
    settings_page.open()
    settings_page.open_storage_edit_form()
    try:
        settings_page.select_storage_type("Local folder")
        status_code, payload, feedback_text = settings_page.test_storage_connection()
        assert feedback_text == expected, f"Expected '{expected}', UI displayed: '{feedback_text}'"
        assert status_code == 200
        assert payload.get("ok") is True, f"Storage test failed: {payload.get('error')}"
    finally:
        settings_page.cancel_storage_edit_form()


@pytest.mark.regression
@pytest.mark.settings
@pytest.mark.tc("SET-06b")
@pytest.mark.parametrize("profile_name", ["S3-compatible (Floci)", "Azure Blob (Azurite)"])
@pytest.mark.parametrize("users", ["valid_user"], indirect=True)
def test_storage_emulator_test_connection_succeeds_without_saving(
    authenticated_user: UserCredentials,
    browser_session: Any,
    settings_page: SettingsPage,
    settings_service: Any,
    settings_test_data: dict[str, Any],
    profile_name: str,
) -> None:
    """SET-06b/SET-06c: S3-compatible (Floci) and Azure Blob (Azurite) Test connection succeed; nothing is saved."""
    storage_data = settings_test_data["storage"]
    profile = _storage_profile(storage_data, profile_name)
    values = _storage_values(profile)
    missing = [f for f, v in values.items() if not v]
    if missing:
        pytest.skip(f"Skipping '{profile_name}': set {missing} in .env (see .env.example)")

    settings_page.open()
    settings_page.open_storage_edit_form()
    try:
        settings_page.fill_storage_form(profile["type"], values)
        status_code, payload, feedback_text = settings_page.test_storage_connection()
        assert feedback_text == storage_data["expected_success_text"], (
            f"'{profile_name}' Test connection failed on UI: '{feedback_text}' "
            "(is the emulator running and the backend started with velora-floci.override.yml?)"
        )
        assert status_code == 200
        assert payload.get("ok") is True, f"Storage test failed: {payload.get('error')}"
    finally:
        settings_page.cancel_storage_edit_form()

    assert settings_page.get_storage_header_summary() == storage_data["default_header_text"]
    _assert_storage_still_local(settings_service, browser_session)


@pytest.mark.regression
@pytest.mark.settings
@pytest.mark.tc("SET-07")
@pytest.mark.parametrize("negative_name", ["S3 missing bucket", "S3 unreachable endpoint"])
@pytest.mark.parametrize("users", ["valid_user"], indirect=True)
def test_storage_s3_test_connection_fails_for_bad_bucket_or_endpoint(
    authenticated_user: UserCredentials,
    browser_session: Any,
    settings_page: SettingsPage,
    settings_service: Any,
    settings_test_data: dict[str, Any],
    negative_name: str,
) -> None:
    """SET-07: S3 Test connection with a missing bucket / unreachable endpoint fails; Cancel keeps the baseline."""
    storage_data = settings_test_data["storage"]
    negative = next(n for n in storage_data["negative_profiles"] if n["name"] == negative_name)
    base = _storage_profile(storage_data, negative["base"])

    settings_page.open()
    settings_page.open_storage_edit_form()
    try:
        settings_page.fill_storage_form(base["type"], _storage_values(base, negative["fields"]))
        status_code, payload, feedback_text = settings_page.test_storage_connection()
        assert status_code == 200
        assert payload.get("ok") is False, f"Expected failure for '{negative_name}', got {payload}"
        assert storage_data["expected_failure_text"] in feedback_text, f"Unexpected feedback: '{feedback_text}'"
    finally:
        settings_page.cancel_storage_edit_form()

    assert settings_page.get_storage_header_summary() == storage_data["default_header_text"]
    _assert_storage_still_local(settings_service, browser_session)


@pytest.mark.regression
@pytest.mark.settings
@pytest.mark.ui
@pytest.mark.tc("SET-07b")
@pytest.mark.parametrize("users", ["valid_user"], indirect=True)
def test_storage_url_validation_rejects_missing_scheme(
    authenticated_user: UserCredentials,
    settings_page: SettingsPage,
    settings_test_data: dict[str, Any],
) -> None:
    """SET-07b: An S3 Storage URL without 's3://' is flagged inline ('Start with s3://.') before any request."""
    storage_data = settings_test_data["storage"]
    malformed = storage_data["malformed_url"]
    base = _storage_profile(storage_data, malformed["base"])

    settings_page.open()
    settings_page.open_storage_edit_form()
    try:
        settings_page.fill_storage_form(base["type"], _storage_values(base, malformed["fields"]))
        settings_page.click_storage_test_connection_button()
        assert settings_page.has_storage_validation_text(malformed["expected_error_text"]), (
            f"Expected inline error '{malformed['expected_error_text']}'"
        )
        assert settings_page.is_storage_field_invalid(malformed["expected_field"])
    finally:
        settings_page.cancel_storage_edit_form()


@pytest.mark.regression
@pytest.mark.settings
@pytest.mark.tc("SET-08")
@pytest.mark.parametrize(
    "profile_name",
    ["PostgreSQL", "MySQL", "SQL Server", "Oracle"],
)
@pytest.mark.parametrize("users", ["valid_user"], indirect=True)
def test_settings_database_connectivity_across_profiles(
    authenticated_user: UserCredentials,
    settings_page: SettingsPage,
    settings_test_data: dict[str, Any],
    profile_name: str,
) -> None:
    """SET-08: Database connectivity testing across Docker profiles (PostgreSQL, MySQL, SQL Server, Oracle)."""
    profile = next(
        p for p in settings_test_data["database_profiles"] if p["name"] == profile_name
    )
    settings_page.open()
    settings_page.open_database_edit_form()
    try:
        settings_page.fill_database_form(profile)
        status_code, payload, feedback_text = settings_page.test_database_connection()

        # Primary assertion: Strictly assert the UI text visible to the user on the screen
        assert feedback_text == profile["expected_feedback"], (
            f"Database '{profile_name}' test connection failed on UI! "
            f"Expected '{profile['expected_feedback']}', but UI displayed: '{feedback_text}'"
        )

        # Secondary API assertion
        assert status_code == 200, f"Expected HTTP 200 but received {status_code}"
        assert payload.get("ok") is True, (
            f"API returned error for '{profile_name}': {payload.get('error')}"
        )
    finally:
        settings_page.cancel_database_edit_form()


@pytest.mark.regression
@pytest.mark.settings
@pytest.mark.ui
@pytest.mark.tc("SET-09")
@pytest.mark.parametrize("users", ["valid_user"], indirect=True)
def test_database_configuration_cancel_preserves_baseline_config(
    authenticated_user: UserCredentials,
    settings_page: SettingsPage,
    settings_test_data: dict[str, Any],
) -> None:
    """SET-09: Modifying database configuration and clicking Cancel discards edits and preserves baseline PostgreSQL."""
    mysql_profile = next(
        p for p in settings_test_data["database_profiles"] if p["name"] == "MySQL"
    )
    settings_page.open()
    baseline_summary = settings_page.get_database_header_summary()
    assert "PostgreSQL" in baseline_summary

    settings_page.open_database_edit_form()
    baseline_port = settings_page.get_database_port_value()
    assert baseline_port == "5432"

    try:
        settings_page.fill_database_form(mysql_profile)
        assert settings_page.get_database_port_value() == "3306"
        settings_page.cancel_database_edit_form()

        assert not settings_page.is_database_edit_form_open()
        assert settings_page.get_database_header_summary() == baseline_summary

        # Reopen to verify values were reset and not persisted in memory/form
        settings_page.open_database_edit_form()
        assert settings_page.get_database_port_value() == baseline_port
    finally:
        settings_page.cancel_database_edit_form()


@pytest.mark.regression
@pytest.mark.settings
@pytest.mark.tc("SET-10")
@pytest.mark.parametrize("users", ["valid_user"], indirect=True)
def test_database_test_connection_rejects_invalid_credentials(
    authenticated_user: UserCredentials,
    settings_page: SettingsPage,
    settings_test_data: dict[str, Any],
) -> None:
    """SET-10: Database test connection with incorrect password reports credential rejection error."""
    postgres_profile = next(
        p for p in settings_test_data["database_profiles"] if p["name"] == "PostgreSQL"
    )
    invalid_cred_profile = dict(postgres_profile)
    invalid_cred_profile["password"] = "Invalid_Pass_999!"

    settings_page.open()
    settings_page.open_database_edit_form()
    try:
        settings_page.fill_database_form(invalid_cred_profile)
        status_code, payload, feedback_text = settings_page.test_database_connection()

        assert status_code == 200
        assert payload.get("ok") is False
        assert (
            settings_test_data["database"]["expected_rejected_credentials_text"] in feedback_text
            or "rejected" in feedback_text.lower()
            or "password" in feedback_text.lower()
        )
    finally:
        settings_page.cancel_database_edit_form()


@pytest.mark.regression
@pytest.mark.settings
@pytest.mark.ui
@pytest.mark.tc("SET-11")
@pytest.mark.parametrize("users", ["valid_user"], indirect=True)
def test_ai_model_edit_form_expands_and_cancel_restores_summary(
    authenticated_user: UserCredentials,
    settings_page: SettingsPage,
    settings_test_data: dict[str, Any],
    configured_ai_model: dict[str, Any],
) -> None:
    """SET-11: Expanding AI Model Edit form, verifying masked API key, and clicking Cancel preserves saved config.

    Requires a configured model (skipped in 'Not set' mode, where there is no Edit/Cancel).
    """
    settings_page.open()
    original_summary = settings_page.get_ai_model_header_summary()

    settings_page.open_ai_model_edit_form()
    assert settings_page.is_ai_model_edit_form_open(), "AI Model edit form did not open"
    assert settings_page.is_ai_api_key_masked(), "AI API key field must be masked (type='password')"

    settings_page.cancel_ai_model_form()
    assert not settings_page.is_ai_model_edit_form_open(), "AI Model edit form did not close after Cancel"
    assert settings_page.get_ai_model_header_summary() == original_summary


@pytest.mark.regression
@pytest.mark.settings
@pytest.mark.ui
@pytest.mark.tc("SET-12")
@pytest.mark.parametrize("users", ["valid_user"], indirect=True)
def test_ai_model_dropdown_options_match_expected_providers(
    authenticated_user: UserCredentials,
    settings_page: SettingsPage,
    settings_test_data: dict[str, Any],
    editable_ai_model: dict[str, Any],
) -> None:
    """SET-12: AI Model provider dropdown contains all supported providers."""
    expected_providers = settings_test_data["ai_model"]["all_provider_options"]
    settings_page.open()
    settings_page.open_ai_model_edit_form()

    try:
        available_options = settings_page.get_ai_provider_options()
        for expected in expected_providers:
            assert any(expected.lower() in opt.lower() for opt in available_options), (
                f"Expected provider '{expected}' not found in available options: {available_options}"
            )
    finally:
        settings_page.cancel_ai_model_form()


@pytest.mark.regression
@pytest.mark.settings
@pytest.mark.tc("SET-13")
@pytest.mark.parametrize("users", ["valid_user"], indirect=True)
def test_ai_model_test_connection_fails_with_invalid_api_key(
    authenticated_user: UserCredentials,
    settings_page: SettingsPage,
    settings_test_data: dict[str, Any],
    editable_ai_model: dict[str, Any],
) -> None:
    """SET-13: AI Model Test connection with an invalid API key displays an error feedback message."""
    ai_data = settings_test_data["ai_model"]
    settings_page.open()
    settings_page.open_ai_model_edit_form()

    try:
        if not settings_page.get_ai_model_value().strip():
            # 'Not set' mode: Model starts empty and client-side validation ("Model is required.")
            # would block the request, so pick a provider + model to isolate the invalid-key check.
            gemini = next(p for p in ai_data["profiles"] if p["name"] == "Gemini")
            settings_page.select_ai_provider(gemini["provider_option"])
            settings_page.enter_ai_model(gemini["model"])
        settings_page.enter_ai_api_key(ai_data["invalid_api_key"])
        status_code, payload, feedback_text = settings_page.test_ai_model_connection()

        # The backend should report failure for invalid key
        assert feedback_text != ai_data["expected_success_feedback"], (
            f"Expected error feedback for invalid API key, but received success: '{feedback_text}'"
        )
        assert len(feedback_text) > 0, "Expected non-empty failure feedback message on UI"
    finally:
        settings_page.cancel_ai_model_form()


@pytest.mark.regression
@pytest.mark.settings
@pytest.mark.tc("SET-14")
@pytest.mark.parametrize(
    "profile_name",
    ["Other (LiteLLM)", "Gemini", "OpenAI", "OpenRouter"],
)
@pytest.mark.parametrize("users", ["valid_user"], indirect=True)
def test_ai_model_connectivity_across_configured_providers(
    authenticated_user: UserCredentials,
    settings_page: SettingsPage,
    settings_test_data: dict[str, Any],
    profile_name: str,
    editable_ai_model: dict[str, Any],
) -> None:
    """SET-14: Test connection for configured AI model providers using API keys from .env."""
    ai_data = settings_test_data["ai_model"]
    profile = next((p for p in ai_data["profiles"] if p["name"] == profile_name), None)
    if not profile:
        pytest.skip(f"No profile defined for '{profile_name}'")

    api_key = get_llm_api_key(profile["env_key"])

    if not api_key:
        pytest.skip(
            f"Skipping '{profile_name}': No API key configured in .env for '{profile['env_key']}'"
        )

    settings_page.open()
    settings_page.open_ai_model_edit_form()
    try:
        settings_page.fill_ai_model_form(profile, api_key=api_key)
        status_code, payload, feedback_text = settings_page.test_ai_model_connection()

        # Primary assertion: Strictly assert the UI text visible to the user on the screen
        assert feedback_text == ai_data["expected_success_feedback"], (
            f"AI Model '{profile_name}' test connection failed on UI! "
            f"Expected '{ai_data['expected_success_feedback']}', but UI displayed: '{feedback_text}'"
        )
        assert status_code == 200, f"Expected HTTP 200 but received {status_code}"
        assert payload.get("ok") is True, f"API returned error: {payload.get('error')}"
    finally:
        settings_page.cancel_ai_model_form()


@pytest.mark.regression
@pytest.mark.settings
@pytest.mark.ui
@pytest.mark.tc("SET-15")
@pytest.mark.parametrize("users", ["valid_user"], indirect=True)
def test_ai_model_cancel_preserves_baseline_config(
    authenticated_user: UserCredentials,
    settings_page: SettingsPage,
    settings_test_data: dict[str, Any],
    configured_ai_model: dict[str, Any],
) -> None:
    """SET-15: Modifying AI model form fields and clicking Cancel discards changes and preserves baseline summary.

    Requires a configured model (skipped in 'Not set' mode, where there is no Cancel).
    """
    settings_page.open()
    baseline_summary = settings_page.get_ai_model_header_summary()

    settings_page.open_ai_model_edit_form()
    try:
        settings_page.select_ai_provider("Gemini (API key)")
        settings_page.enter_ai_model("gemini-1.5-pro")
        settings_page.cancel_ai_model_form()

        assert not settings_page.is_ai_model_edit_form_open()
        assert settings_page.get_ai_model_header_summary() == baseline_summary
    finally:
        if settings_page.is_ai_model_edit_form_open():
            settings_page.cancel_ai_model_form()

