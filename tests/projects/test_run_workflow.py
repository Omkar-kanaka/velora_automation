"""End-to-End Run Workflow Lifecycle Test Suite — RUN-01 through RUN-11.

Covers:
- Step 1 & 2: Hello World Web Application Prompt (no FRD document) + Timeline configuration.
- Stage 1 Kickoff: 'Getting it ready' checklist settlement ➔ 'Start answering' card.
- Stage 2 (Pick my Brain): Dynamic Q&A loop using suggested chips until completion.
- Stage 3 (Specs In-Progress): 'Writing the specs...' state, disabled delivery, restricted 'Spec changes' drawer.
- Stage 3 (Specs Ready): 'Ready for your review', exhaustive 10-file verification, download, request changes.
- Stage 4 (Delivery): Transition via 'Continue to Delivery'.
"""

import re
import time
import zipfile
from pathlib import Path
from typing import Any

import pytest

from config.config import UserCredentials
from core.api.project_service import ProjectService
from core.factories.driver_factory import BrowserSession
from pages.projects.new_project_page import NewProjectPage
from pages.projects.run_questions_page import RunQuestionsPage
from pages.projects.run_specs_page import RunSpecsPage
from utils.logger import get_logger

logger = get_logger(__name__)


@pytest.mark.smoke
@pytest.mark.projects
@pytest.mark.workflow
@pytest.mark.ui
@pytest.mark.tc("RUN-E2E")
@pytest.mark.parametrize("users", ["valid_user"], indirect=True)
def test_complete_hms_run_workflow_lifecycle_e2e(
    authenticated_user: UserCredentials,
    new_project_page: NewProjectPage,
    run_questions_page: RunQuestionsPage,
    run_specs_page: RunSpecsPage,
    project_test_data: dict[str, Any],
    track_and_cleanup_project: Any,
    downloads_dir: Path,
    project_service: ProjectService,
    browser_session: BrowserSession,
) -> None:
    """RUN-01 through RUN-11 (incl. RUN-10B): Full End-to-End Hello World Run Lifecycle without FRD attachment."""
    workflow_data = project_test_data.get("hello_world_workflow") or project_test_data["hms_workflow"]

    # ------------------------------------------------------------------
    # RUN-01: Setup & Kickoff Checklist Settle (Prompt only, no FRD)
    # ------------------------------------------------------------------
    new_project_page.open()
    new_project_page.enter_prompt(workflow_data["prompt"])
    assert new_project_page.is_start_button_enabled()

    new_project_page.click_start()
    new_project_page.wait_for_step_two_loaded()

    unique_project_name = f"{workflow_data['project_name_prefix']} {int(time.time())}"
    new_project_page.enter_project_name(unique_project_name)
    new_project_page.select_end_date()
    assert new_project_page.is_start_run_button_enabled()

    new_project_page.click_start_the_run()
    new_project_page.wait_for_getting_it_ready_settled(timeout_ms=60000)
    assert new_project_page.is_start_answering_visible()
    track_and_cleanup_project(new_project_page.get_created_project_id())

    # Transition into Stage 2
    new_project_page.click_start_answering()
    run_questions_page.wait_until_loaded(timeout_ms=15000)

    # ------------------------------------------------------------------
    # RUN-02: Stage 2 Stepper & Active Question Verification
    # ------------------------------------------------------------------
    assert run_questions_page.has_unanswered_question()
    initial_question = run_questions_page.get_current_question_text()
    assert len(initial_question) > 5

    # ------------------------------------------------------------------
    # RUN-03 & RUN-04: Dynamic Q&A Loop using Suggested Chips to Completion
    # ------------------------------------------------------------------
    run_questions_page.answer_all_questions_dynamically(max_rounds=35)
    assert run_questions_page.is_completion_card_visible(timeout_ms=20000)

    # ------------------------------------------------------------------
    # RUN-05: 'Answered so far' Accordion Toggle
    # ------------------------------------------------------------------
    run_questions_page.toggle_answered_accordion()

    # ------------------------------------------------------------------
    # RUN-06: Transition to Specs & In-Progress Verification
    # ------------------------------------------------------------------
    run_questions_page.click_continue_to_specs()
    run_specs_page.wait_until_loaded(timeout_ms=20000)

    # Check in-progress constraints if generation is still underway
    if run_specs_page.is_writing_specs(timeout_ms=5000):
        assert run_specs_page.is_continue_to_delivery_disabled()
        assert run_specs_page.is_request_changes_button_disabled(), (
            "Expected 'Request changes' button to be disabled while specs are actively generating"
        )

    # ------------------------------------------------------------------
    # RUN-07: Wait for Specs Generation to Settle (Ready for your review)
    # ------------------------------------------------------------------
    run_specs_page.wait_for_specs_ready(timeout_ms=6000000)
    assert run_specs_page.is_ready_for_review()
    assert run_specs_page.is_continue_to_delivery_enabled()

    # ------------------------------------------------------------------
    # RUN-08: Exhaustive 10-File Specification Opening & Content Check
    # ------------------------------------------------------------------
    expected_tabs = workflow_data["expected_specs_tabs"]
    assert len(expected_tabs) == 10

    for tab_name in expected_tabs:
        assert run_specs_page.is_tab_visible(tab_name), f"Tab '{tab_name}' not visible in specs bar."
        run_specs_page.select_tab(tab_name)

        preview_text = run_specs_page.get_document_preview_text()
        assert len(preview_text) > 50, f"Specification document '{tab_name}' preview is unexpectedly empty."

        # Check for domain presence in specifications
        has_domain_term = any(
            kw.lower() in preview_text.lower() for kw in workflow_data["domain_verification_keywords"]
        )
        assert has_domain_term, f"Domain keywords missing in document '{tab_name}'"

    # ------------------------------------------------------------------
    # RUN-09: Download Flow (menu -> full zip -> every single file)
    # Files are kept under artifacts/downloads/<test name>/
    # ------------------------------------------------------------------
    run_specs_page.open_download_menu()
    menu_items = run_specs_page.get_download_menu_items()
    run_specs_page.close_download_menu()
    assert len(menu_items) == len(expected_tabs) + 1, f"Unexpected Download menu items: {menu_items}"
    assert menu_items[0]["label"] == "Download all specs"
    assert re.search(rf"-run-1-specs\.zip · {len(expected_tabs)} files$", menu_items[0]["detail"])
    file_menu = {item["label"]: item["detail"] for item in menu_items[1:]}
    assert sorted(file_menu) == sorted(expected_tabs)
    assert all(re.fullmatch(r"v\d+", detail) for detail in file_menu.values()), f"Bad version labels: {file_menu}"

    zip_path = run_specs_page.download_all_specs(downloads_dir / "all")
    assert re.match(r"^.+-run-1-specs\.zip$", zip_path.name), f"Unexpected zip file name: {zip_path.name}"
    with zipfile.ZipFile(zip_path) as archive:
        zip_contents = {name: archive.read(name).decode("utf-8") for name in archive.namelist()}
    assert sorted(zip_contents) == sorted(expected_tabs)
    assert all(len(text.strip()) > 50 for text in zip_contents.values()), "A spec file inside the zip is empty"

    for file_name in expected_tabs:
        single_path = run_specs_page.download_spec_file(file_name, downloads_dir / "files")
        assert single_path.name == file_name
        assert single_path.read_text(encoding="utf-8") == zip_contents[file_name], (
            f"Downloaded {file_name} differs from its copy in the zip"
        )

    # ------------------------------------------------------------------
    # RUN-10: Request Changes Flow (Completed / Ready State)
    # ------------------------------------------------------------------
    assert run_specs_page.is_request_changes_button_enabled(), (
        "Expected 'Request changes' button to become enabled after specs generation completed"
    )
    run_specs_page.open_request_changes_drawer()
    assert run_specs_page.is_request_changes_drawer_open()
    assert not run_specs_page.is_drawer_textarea_disabled()

    run_specs_page.enter_request_changes_feedback(workflow_data["request_changes"]["sample_feedback"])
    assert not run_specs_page.is_drawer_send_button_disabled()
    run_specs_page.close_request_changes_drawer()
    assert not run_specs_page.is_request_changes_drawer_open()

    # ------------------------------------------------------------------
    # RUN-10B: Send a change request -> specs regenerate -> versions go up
    # ------------------------------------------------------------------
    change_data = workflow_data["request_changes"]
    run_id = run_specs_page.get_run_id_from_url()
    versions_before = run_specs_page.get_spec_versions()
    assert sorted(versions_before) == sorted(expected_tabs)

    run_specs_page.open_request_changes_drawer()
    updated_count_before = run_specs_page.count_specs_updated_messages()
    run_specs_page.send_change_request(change_data["sample_feedback"])
    assert change_data["sample_feedback"] in run_specs_page.get_drawer_text(), "Feedback not shown in the drawer"

    # The agent always confirms first: "... Regenerate the documents now?" [Yes, regenerate] [No]
    if run_specs_page.wait_for_regenerate_confirmation(timeout_ms=180000):
        assert not run_specs_page.is_continue_to_delivery_enabled(timeout_ms=1000), (
            "Continue to Delivery should be disabled while the change request is pending"
        )
        run_specs_page.confirm_regenerate()
    else:
        # Free-text clarifying question instead of the yes/no check
        run_specs_page.answer_drawer_question(change_data["fallback_question_answer"])
        assert run_specs_page.wait_for_regenerate_confirmation(timeout_ms=180000), (
            f"No regenerate confirmation from the agent. Drawer:\n{run_specs_page.get_drawer_text()[-800:]}"
        )
        run_specs_page.confirm_regenerate()

    assert run_specs_page.wait_for_regeneration_started(timeout_ms=60000), "Spec regeneration did not start"
    assert run_specs_page.is_drawer_textarea_disabled(), "Drawer input should be locked while specs regenerate"
    assert run_specs_page.is_continue_to_delivery_disabled()

    run_specs_page.wait_for_change_applied(previous_updated_count=updated_count_before, timeout_ms=900000)
    assert run_specs_page.is_continue_to_delivery_enabled(), "Continue to Delivery should be enabled again"
    assert not run_specs_page.is_drawer_textarea_disabled(), "Drawer input should accept a new change again"
    run_specs_page.close_request_changes_drawer()

    versions_after = run_specs_page.get_spec_versions()
    logger.info("Spec versions before -> after change: %s", {f: f"v{versions_before[f]} -> v{versions_after.get(f)}" for f in versions_before})
    assert sorted(versions_after) == sorted(expected_tabs), "A spec file disappeared after the change"
    assert all(versions_after[f] >= versions_before[f] for f in versions_before), "A spec version went down"
    bumped = sorted(f for f in versions_before if versions_after[f] == versions_before[f] + 1)
    assert bumped, f"No spec version was incremented: {versions_after}"

    api_versions = {
        d["file_name"]: d["latest_version"]
        for d in project_service.list_run_documents(run_id, bearer_token=browser_session.bearer_token)
    }
    assert api_versions == versions_after, f"Download menu {versions_after} != API {api_versions}"

    changed_file = "specification.md" if "specification.md" in bumped else bumped[0]
    after_path = run_specs_page.download_spec_file(changed_file, downloads_dir / "after_change")
    after_text = after_path.read_text(encoding="utf-8")
    assert after_text != (downloads_dir / "files" / changed_file).read_text(encoding="utf-8"), (
        f"{changed_file} is unchanged after regeneration"
    )
    keywords = change_data["expected_change_keywords"]
    if not any(k.lower() in after_text.lower() for k in keywords):
        logger.warning("None of %s found in regenerated %s (LLM wording varies)", keywords, changed_file)

    # ------------------------------------------------------------------
    # RUN-11: Advance to Stage 4 (Delivery)
    # ------------------------------------------------------------------
    run_specs_page.click_continue_to_delivery()
    assert "delivery" in run_specs_page.page.url.lower() or run_specs_page.is_locator_visible(
        run_specs_page.page.locator("text='Delivery'").first, timeout_ms=5000
    )
