# Failure Report — 2026-12-07 (after the Velora rebuild)

**Run:** full suite, persona `admin03@example.com` · **Result:** 8 failed, 54 passed, 23 skipped (11 min 30 s)
**Evidence:** backend log (`docker logs accelerators-backend-1`), failure screenshots in `artifacts/screenshots/`.

## Summary

| # | Test | Where it fails | Root cause | Owner | Category |
|---|------|----------------|------------|-------|----------|
| 1 | SET-06b `test_storage_emulator_..._without_saving[S3-compatible (Floci)]` | Storage → Test connection: "The storage test failed (ref b3a90d40)" | Backend runs **without the emulator override**. `AWS_ALLOW_HTTP` / `AZURE_ALLOW_HTTP` / `AZURE_ENDPOINT` are missing, so it rejects `http://` endpoints (`reqwest BadScheme`). | Env / DevOps | Environment |
| 2 | SET-06c `...[Azure Blob (Azurite)]` | Storage → Test connection: "Azure Blob Storage rejected the credentials, or they can't write to velora-test" | Same as #1. Without `AZURE_ENDPOINT` the backend targets real Azure, not Azurite at `localhost:10000`. | Env / DevOps | Environment |
| 3 | SET-08 `..._across_profiles[Oracle]` | Database → Test connection: "Couldn't reach localhost:1521" | Known backend defect: it can't reach Oracle although `velora-oracle` is up (same as the previous report). | Backend | Product bug |
| 4 | NEWPROJ `test_add_public_repository_full_workflow_to_start_answering` | Project page: "This run failed. Start a new run." at *Preparing your first question* (60 s timeout) | Backend AI workflow crashes: `DefaultCredentialsError: File C:\Users\Kanaka\Accelerators\accelerator-be\service-account.json was not found`. The container's Google credentials point to a **Windows host path** that is not mounted in the container. | Env / Backend | Environment |
| 5 | RUN-E2E `test_complete_hms_run_workflow_lifecycle_e2e` | Project page: "Could not start your project. Please try again." | Same as #4 (`failed_step=qna`, `service-account.json` not found). | Env / Backend | Environment |
| 6 | NEWPROJ `test_repository_private_valid_token_full_workflow_to_start_answering` | Repository read step (60 s timeout) | `git clone` returns 128: "Invalid username or token". The **GitHub token in `.env` is invalid or expired**. Even with a valid token it would then hit #4. | QA (token) | Test data |
| 7 | PDET `test_rename_project_saves_new_name` | `wait_for_url` timeout: the browser was on **/sign-in** | The rebuilt backend now **rotates refresh tokens and revokes reuse** (`auth.refresh_reused` at 09:38:48, 11 s before the failure). The suite reuses one cached auth state (`artifacts/auth`) in every new browser context, so the second context replays an already-used refresh token and gets logged out. | Automation | Framework |
| 8 | NEWRUN `test_new_run_prompt_entry_enables_start_run_button` | Locator timeout: the browser was on **/sign-in** | Same as #7 (`auth.refresh_reused` at 09:39:35, 11 s before the failure). | Automation | Framework |

## Fixes

**Environment (team / DevOps):**
1. **Storage emulators (#1, #2):** restart the backend with the override:
   `docker compose -f docker-compose.yml -f velora-floci.override.yml up -d backend`
   Verify with `docker exec accelerators-backend-1 printenv | findstr "AWS_ALLOW_HTTP AZURE_"`.
2. **AI credentials (#4, #5):** mount the service-account file into the backend container, and point `GOOGLE_APPLICATION_CREDENTIALS` at the **container** path (for example `/secrets/service-account.json`), not at `C:\Users\...`. Alternatively, rely on the Gemini API key saved in Settings, if the backend supports that for runs.
3. **GitHub token (#6):** generate a new PAT with read access to the private test repository and update it in `.env`.

**Backend bug (#3):** raise or update the Oracle connectivity ticket. The test keeps failing until it is fixed.

**Automation (#7, #8). We fix this ourselves:** the shared session cache conflicts with the new single-use refresh tokens. Options:
- (a) after each test, write the refreshed auth state back to the cache, so the next context starts with the newest refresh token; or
- (b) when a context lands on `/sign-in`, sign in again through the login page and refresh the cache (most robust).

Recommendation: (b), plus (a) to keep logins rare.

## Update: rerun at 17:55 (after the auth fix and the backend restart)

**Result:** 62 passed, 4 failed, 2 errors, 17 skipped. The storage emulator tests (#1, #2), the AI-credential failures (#4, #5) and the mid-run logouts (#7, #8) are **fixed**.

| Test | Where it fails | Root cause | Owner |
|------|----------------|------------|-------|
| SET-08 Oracle | Database → Test connection | Unchanged known backend defect (#3). | Backend |
| NEWPROJ private repository | Repository read (60 s timeout) | Unchanged (#6): `git clone` → "Invalid username or token". The GitHub PAT in `.env` still needs replacing. | QA (token) |
| SPEC-01 download-all zip, SPEC-02 `hld.md` | `expect_download` timeout (10 s) | **New backend bug: the DB connection pool runs dry under concurrent document reads.** | Backend |
| SPEC-02 `specification.md`, `pm.md` (setup errors) | Fixture `APIRequestContext.fetch` timeout (10 s) | Same pool bug: the fixture's API calls queued behind the frozen backend. | Backend |

### New bug: concurrent document reads freeze the backend for 30 s
- **Backend log, 12:23:51 UTC:** the specs page requested 6 documents in parallel. The **entire backend** then stalled for 30 s: even `/v1/settings` and `/v1/projects` took about 19 s. Four document requests ended in HTTP 500 with
  `QueuePool limit of size 2 overflow 3 reached, connection timed out, timeout 30.00`.
  Seconds earlier, the same 10 documents fetched one at a time took about 35 ms each. No request was left hanging, so this is not a leak.
- **Reproduced directly against the API** (`GET /v1/runs/{id}/documents/{doc}`):

  | Mode | Result |
  |------|--------|
  | sequential (6 docs) | all 200 |
  | 2 or 3 concurrent | all 200 |
  | **6 concurrent** | **about 32 s wall time; 2× 200, 4× 500** |

- **Likely cause:** the pool holds only 5 connections (size 2 + overflow 3), and each document request appears to need **two** connections at once, probably a nested session (for example, the new per-user settings or storage lookup plus the document query). With six concurrent requests, each holds one connection and waits for a second, so they deadlock until the 30 s pool timeout.
- **User impact:** real users hit this too. Opening a run's specs page (which loads the tabs in parallel) can freeze the app for 30 s and leave documents unloaded.
- **Suggested backend fix:** do not open a second session inside a request (reuse the request's session), and/or raise `pool_size`/`max_overflow` to a sensible value (for example 10/20).
- **Automation:** no test change. The tests correctly expose a product bug, so log it as a ticket and link it with `@pytest.mark.bug(...)` on SPEC-01/02.

## Not regressions from the storage branch
None of the 8 failures comes from the storage/settings-first changes. The 54 passing tests include SET-00 (baseline), SET-05/06/07/07b and the project-list and spec suites.
