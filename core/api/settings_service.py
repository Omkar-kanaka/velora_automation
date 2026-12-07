"""Interface-driven SettingsService wrapping /v1/settings via IApiClient (Rule 1.3)."""

from typing import Any

from core.api.abstract_service import AbstractService


class SettingsService(AbstractService):
    """Reads backend settings so tests can adapt to server-managed vs UI-editable configuration."""

    SETTINGS_ENDPOINT: str = "/v1/settings"

    def get_settings(self, bearer_token: str) -> dict[str, Any]:
        builder = (
            self._builder(endpoint=self.SETTINGS_ENDPOINT, method="GET")
            .bearer_token(bearer_token)
        )
        response = self._execute(builder)
        if not response.ok or not isinstance(response.json_body, dict):
            raise RuntimeError(
                f"Failed to read settings via API ({response.status_code}): {response.text[:300]}"
            )
        return response.json_body

    def get_ai_model_settings(self, bearer_token: str) -> dict[str, Any]:
        """Return the 'model' block (managed_by_config, configured, provider, model, ...)."""
        return self.get_settings(bearer_token).get("model", {})

    def get_database_settings(self, bearer_token: str) -> dict[str, Any]:
        """Return the 'database' block (kind, host, port, database, username, managed_by_config)."""
        return self.get_settings(bearer_token).get("database", {})

    def get_storage_settings(self, bearer_token: str) -> dict[str, Any]:
        """Return the 'storage' block (type, is_default, managed_by_config, ...)."""
        return self.get_settings(bearer_token).get("storage", {})
