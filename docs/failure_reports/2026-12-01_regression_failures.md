# Failure Analysis: Regression Run of 2026-12-01

- **Source:** `artifacts/logs/test_run.log`, failure screenshots in `artifacts/screenshots/`.
- **Scope:** the 10 settings failures from the 12:34–12:38 run, plus the RUN-E2E failure at 10:43.
- **Branch with fixes:** `fix/settings-ai-model-not-set-mode`

## Summary

| # | Test (ID) | Where it failed | Root cause | Category | Status |
|---|---|---|---|---|---|
| 1 | SET-01 `test_settings_displays_database_ai_model_and_storage_sections` | `assert is_ai_model_edit_button_visible()` | AI model card is in a third mode, **Not set**, which the test did not know about. | Test gap | **Fixed**: passes |
| 2 | SET-11 `test_ai_model_edit_form_expands_and_cancel_restores_summary` | `open_ai_model_edit_form()`: Edit button not found (timeout) | In Not set mode there is no Edit or Cancel; the form is already open. | Test gap | **Fixed**: skipped with a reason (needs a saved model) |
| 3 | SET-12 `test_ai_model_dropdown_options_match_expected_providers` | Same as #2 | Same as #2 | Test gap | **Fixed**: passes |
| 4 | SET-13 `test_ai_model_test_connection_fails_with_invalid_api_key` | Same as #2. After that fix: `expect_response` timeout | Form check "Model is required." blocks the request when Model is empty. | Test gap | **Fixed**: passes |
| 5–8 | SET-14 `test_ai_model_connectivity_across_configured_providers` (LiteLLM, Gemini, OpenAI, OpenRouter) | Same as #2 | Same as #2 | Test gap | **Fixed**: 4 pass |
| 9 | SET-15 `test_ai_model_cancel_preserves_baseline_config` | Same as #2 | Same as #2 | Test gap | **Fixed**: skipped with a reason (needs a saved model) |
| 10 | SET-08 `test_settings_database_connectivity_across_profiles[Oracle]` | UI shows `Couldn't reach localhost:1521…`; expected `Connection works.` | The backend cannot connect to Oracle even though the database is healthy (see details). | **App / backend defect** | **Open**: still failing, needs a bug ticket |
| 11 | RUN-E2E `test_complete_hms_run_workflow_lifecycle_e2e` (10:43) | Stuck after the first suggested-answer click; 8-minute gap; blank screenshot | `net::ERR_NETWORK_IO_SUSPENDED`: the machine went to sleep during the run. | Environment | No code change; re-run with sleep disabled |

**Result after fixes:** `tests/settings/test_settings.py` has 21 passing, 2 skipped (SET-11, SET-15, which need a saved model), and 1 failing (SET-08 Oracle, an app defect).

---

## Details

### 1–9. AI model card: new "Not set" mode

**What happened.** `GET /v1/settings` now returns `model.managed_by_config=false, configured=false, provider=null`. In this state the AI model card shows a **Not set** badge with the provider form (Provider, Model, API key, Test connection, Save) already open, and there is **no Edit and no Cancel**. The tests only knew two modes:
- server-managed;
- configured with Edit.

So every test that clicked **Edit** timed out.

**Fix.**
- `pages/settings_page.py`:
  - Added `is_ai_model_not_set()` (checks for the "Not set" badge) and `is_ai_model_inline_form_visible()`.
  - `open_ai_model_edit_form()` no longer clicks Edit when the form is already open (Not set mode).
- `conftest.py`: added a `configured_ai_model` fixture that skips with a clear message when no model is saved. SET-11 and SET-15 use it, because they check that **Cancel** restores a saved summary, and Not set mode has neither.
- `tests/settings/test_settings.py`:
  - SET-01 now asserts all three modes: server-managed, Not set and configured.
  - SET-13 fills in a provider and model when the Model field is empty, so the request is sent and the invalid-key error can be checked.
- `docs/test_cases/platform_and_settings_test_cases.md`: documents the three modes and which tests run in each.

### 10. SET-08 Oracle: backend cannot connect to Oracle (open defect)

What was checked:
- The `velora-oracle` container has been **up for 26 hours**, and the listener shows the `freepdb1` service **READY**.
- Logging in as `velora / Velora@123Strong` at `//localhost:1521/FREEPDB1` with `sqlplus` inside the container **works** (`LOGIN_OK`).
- Calling the backend directly at `POST /v1/settings/database/test` (a connection test only; nothing is saved):

| Host sent | Result |
|---|---|
| `localhost` | `Couldn't reach localhost:1521…` (about 2 s) |
| `127.0.0.1` | `Couldn't reach 127.0.0.1:1521…` (about 2 s) |
| `host.docker.internal` | `Couldn't reach host.docker.internal:1521…` (about 2 s) |
| MySQL on `localhost:3306` (comparison) | Reached the database (`rejected the username or password`, as expected with a dummy password) |

**Conclusion.** The database and network are fine, and other database types connect. The failure is specific to the backend's Oracle connection: for example, a missing or misconfigured Oracle driver, or a different error reported as the generic "Couldn't reach". The test is correct and should keep failing until this is fixed.

**Suggested action.**
- Raise a bug for the backend team, attaching the request and response above.
- Once it has an ID, link it on the test with `@pytest.mark.bug("VEL-xxx")`.
- Ask the backend team to log the underlying Oracle error rather than only "Couldn't reach".

### 11. RUN-E2E at 10:43: machine went to sleep

The log shows `ERR_NETWORK_IO_SUSPENDED`, then **8 minutes with no log lines** (10:35:17 → 10:43:24), and the failure screenshot is blank. Windows suspended the network while the PC slept. This is not a test or app defect. Before long LLM runs, turn off sleep (`powercfg /change standby-timeout-ac 0`) or keep the session active. The previous RUN-E2E run on 2026-11-30 passed.

---

## Second run (14:14), branch `fix/list01-e2e-download-failures`

| # | Test (ID) | Where it failed | Root cause | Category | Fix |
|---|---|---|---|---|---|
| 12 | LIST-01 `test_projects_empty_state_and_start_cta_for_new_account` | `get_sidebar_project_count()`: `[data-slot="sidebar-menu-badge"]` never visible (10 s timeout) | The app **hides** the "All projects" count badge when an account has 0 projects. | Test gap | `ProjectsPage.get_sidebar_project_count()` returns 0 when the badge is absent (after the link renders). **Passes.** |
| 13 | RUN-E2E `test_complete_hms_run_workflow_lifecycle_e2e` | `submit_answer()`: no "Submit answer" after clicking the "Keep it" chip | "Keep it" submits on click. The agent then showed "Reading your answer…" for more than 10 s, so the helper fell back to clicking Submit. | Test gap | The helper treats "Reading your answer…" as already submitted; the loop waits up to 90 s (was 35 s) for the next question. |
| 14–19 | SPEC-02, SPEC-03 ×3 (and SPEC-01, SPEC-04 at risk) | `expect_download` timeout; console `404`; specs page stuck on a loading skeleton | Every spec-ready run's documents return **404 "This document was saved in a storage you no longer use."** Storage moved to the default `C:\QA\Accelerators\Accelerators\backend\data` (previously `C:\QA\Notes`), so earlier specs are unreadable. | Environment (+ UX defect) | The `ready_specs_run` fixture now uses a run only if its documents return 200; otherwise SPEC-* **skip** with the reason. To run them: generate a new run (RUN-E2E), or restore the old storage path. |

**App / UX defect to report.** When documents are unreadable, the specs page shows an endless loading skeleton and the **Download** menu does nothing. Neither shows the backend's "saved in a storage you no longer use" message. Also, the run still reports `spec_ready`.

**Also note:** the AI model is currently **Not set**. RUN-E2E and the other LLM-driven tests need a working model, so configure one in Settings before running them.
