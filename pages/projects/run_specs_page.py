"""Page Object for Velora Stage 3: Specs (/specs) Review & Verification."""

import re
import time
from pathlib import Path
from typing import Any

from playwright.sync_api import Download, Locator, TimeoutError as PlaywrightTimeoutError

from pages.base_page import BasePage


class RunSpecsPage(BasePage):
    """Encapsulates locators and actions for Stage 3 specs generation, 10-file tabs, download, and drawer."""

    # Stepper and status locators (Rule 7)
    stepper_step_setup = "text='Setup'"
    stepper_step_pick_my_brain = "text='Pick my Brain'"
    stepper_step_specs = "text='Specs'"
    stepper_step_delivery = "text='Delivery'"

    specs_heading = "h1:has-text('Specs')"
    writing_specs_indicator = "text=/Writing the specs/i"
    ready_for_review_indicator = "text=/Ready for (your )?review/i"

    # Action buttons
    download_trigger_button = 'button:has-text("Download"), a:has-text("Download"), [data-slot="dropdown-menu-trigger"]:has-text("Download"), [data-slot="button"]:has-text("Download")'
    download_menu_item = '[role="menu"] [role="menuitem"]'
    download_all_menu_item_text = "Download all specs"
    selected_tab = "[role='tab'][aria-selected='true']"
    request_changes_trigger_button = 'button:has-text("Request changes"), a:has-text("Request changes"), [data-slot="button"]:has-text("Request changes")'
    continue_to_delivery_button = 'button:has-text("Continue to Delivery"), a:has-text("Continue to Delivery"), [data-slot="button"]:has-text("Continue to Delivery")'

    # Request changes drawer ("Spec changes")
    drawer_container = "aside[aria-label='Spec changes'], [aria-label='Spec changes']"
    drawer_textarea = "aside[aria-label='Spec changes'] textarea, textarea[placeholder*='Updating the specs'], textarea[placeholder*='Describe a change']"
    drawer_send_button = "aside[aria-label='Spec changes'] button:has-text('Send')"
    drawer_close_button = "aside[aria-label='Spec changes'] button[aria-label='Close'], aside[aria-label='Spec changes'] button:has(svg.lucide-x)"
    drawer_regenerate_confirm_button_name = "Yes, regenerate"
    drawer_question_text = "Regenerate the documents now?"
    drawer_updating_text = "Updating the specs"
    drawer_specs_updated_text = "Specs updated"

    # Tab selector & markdown container
    tab_button = "button[role='tab'], div.flex button:has-text('.md')"
    markdown_body = "article.prose, div.prose, div.markdown-body, main article, main div:has(h1)"

    def open(self, project_id: str, run_id: str, file_key: str | None = None) -> "RunSpecsPage":
        """Navigate directly to a run's specs page (optionally deep-linking a file via ?file=)."""
        path = f"/app/projects/{project_id}/runs/{run_id}/specs"
        if file_key:
            path += f"?file={file_key}"
        self.navigate_to(path)
        self.wait_until_loaded()
        self.wait_for_visible(self.page.locator(self.tab_button).first)
        return self

    def wait_until_loaded(self, timeout_ms: int = 20000) -> None:
        """Wait for /specs URL and main layout to load."""
        self.wait_for_loading_settled(timeout_ms=timeout_ms)
        self.page.wait_for_url("**/specs*", timeout=timeout_ms)
        self.logger.info("Specs page loaded: %s", self.page.url)

    def is_writing_specs(self, timeout_ms: int = 3000) -> bool:
        """Check if specs are currently being generated ('Writing the specs...')."""
        indicator = self.page.locator(self.writing_specs_indicator).first
        return self.is_locator_visible(indicator, timeout_ms=timeout_ms)

    def is_ready_for_review(self, timeout_ms: int = 3000) -> bool:
        """Check if specs generation has completed ('Ready for your review')."""
        ready_indicator = self.page.locator(self.ready_for_review_indicator).first
        if self.is_locator_visible(ready_indicator, timeout_ms=timeout_ms):
            return True
        # Fallback check: Continue to Delivery is enabled and writing indicator is gone
        btn = self.page.locator(self.continue_to_delivery_button).first
        writing = self.page.locator(self.writing_specs_indicator).first
        return self.is_locator_visible(btn, timeout_ms=1000) and not btn.is_disabled() and not writing.is_visible()

    def wait_for_specs_ready(self, timeout_ms: int = 600000) -> "RunSpecsPage":
        """Wait dynamically for specs generation to settle and become ready for review."""
        self.logger.info("Waiting for specs generation to complete (timeout=%d ms)...", timeout_ms)
        start_time = time.time()
        timeout_sec = timeout_ms / 1000.0

        ready_locator = self.page.locator(self.ready_for_review_indicator).first
        continue_btn = self.page.locator(self.continue_to_delivery_button).first
        writing_locator = self.page.locator(self.writing_specs_indicator).first

        while time.time() - start_time < timeout_sec:
            # Check if ready indicator is visible
            if ready_locator.is_visible():
                self.logger.info("Specs generation completed: 'Ready for your review' detected!")
                self.wait_for_loading_settled()
                return self

            # Check if continue button is enabled AND writing indicator is gone
            if continue_btn.is_visible() and not continue_btn.is_disabled():
                if not writing_locator.is_visible():
                    self.logger.info(
                        "Specs generation completed: 'Continue to Delivery' is enabled and writing indicator gone!"
                    )
                    self.wait_for_loading_settled()
                    return self

            # Log progress: count visible tabs
            tab_count = self.page.locator("button[role='tab'], [data-slot='tabs-trigger']").count()
            elapsed = int(time.time() - start_time)
            self.logger.info(
                "Specs generation in progress (%ds elapsed) — %d tabs visible so far...", elapsed, tab_count
            )
            self.page.wait_for_timeout(5000)

        # Final check with wait_for_visible so Playwright raises standard TimeoutError with details if timed out
        self.wait_for_visible(ready_locator, timeout_ms=5000)
        return self

    def is_continue_to_delivery_enabled(self, timeout_ms: int = 3000) -> bool:
        """Check if the 'Continue to Delivery' button is enabled and clickable."""
        btn = self.page.locator(self.continue_to_delivery_button).first
        if not self.is_locator_visible(btn, timeout_ms=timeout_ms):
            return False
        is_disabled = btn.is_disabled() or (btn.get_attribute("aria-disabled") == "true")
        return not is_disabled

    def is_continue_to_delivery_disabled(self, timeout_ms: int = 3000) -> bool:
        """Check if the 'Continue to Delivery' button is disabled."""
        btn = self.page.locator(self.continue_to_delivery_button).first
        if not self.is_locator_visible(btn, timeout_ms=timeout_ms):
            return True
        return btn.is_disabled() or (btn.get_attribute("aria-disabled") == "true")

    def is_request_changes_button_disabled(self, timeout_ms: int = 3000) -> bool:
        """Check if the 'Request changes' button is disabled (e.g. while specs are generating)."""
        btn = self.page.locator(self.request_changes_trigger_button).first
        if not self.is_locator_visible(btn, timeout_ms=timeout_ms):
            return True
        return btn.is_disabled() or (btn.get_attribute("aria-disabled") == "true")

    def is_request_changes_button_enabled(self, timeout_ms: int = 3000) -> bool:
        """Check if the 'Request changes' button is visible and enabled."""
        btn = self.page.locator(self.request_changes_trigger_button).first
        if not self.is_locator_visible(btn, timeout_ms=timeout_ms):
            return False
        return not (btn.is_disabled() or (btn.get_attribute("aria-disabled") == "true"))

    # ------------------------------------------------------------------
    # Spec Changes Side Drawer
    # ------------------------------------------------------------------
    def open_request_changes_drawer(self) -> "RunSpecsPage":
        """Click 'Request changes' button to open the side drawer."""
        btn = self.page.locator(self.request_changes_trigger_button).first
        self.click_locator(btn, "Request changes button")
        drawer = self.page.locator(self.drawer_container).first
        self.wait_for_visible(drawer, timeout_ms=5000)
        return self

    def is_request_changes_drawer_open(self, timeout_ms: int = 2000) -> bool:
        """Check if the 'Spec changes' drawer is currently visible."""
        drawer = self.page.locator(self.drawer_container).first
        if drawer.count() == 0:
            return False
        return self.is_locator_visible(drawer, timeout_ms=timeout_ms)

    def is_drawer_textarea_disabled(self) -> bool:
        """Check if the drawer textarea is disabled (e.g., during specs generation)."""
        textarea = self.page.locator(self.drawer_textarea).first
        if not textarea.is_visible():
            return False
        placeholder = textarea.get_attribute("placeholder") or ""
        return textarea.is_disabled() or "Updating the specs" in placeholder

    def is_drawer_send_button_disabled(self) -> bool:
        """Check if the drawer 'Send' button is disabled."""
        send_btn = self.page.locator(self.drawer_send_button).first
        if not send_btn.is_visible():
            return True
        return send_btn.is_disabled() or (send_btn.get_attribute("aria-disabled") == "true")

    def enter_request_changes_feedback(self, feedback: str) -> "RunSpecsPage":
        """Fill change feedback into the drawer textarea."""
        textarea = self.page.locator(self.drawer_textarea).first
        self.fill_locator(textarea, feedback, "Spec changes textarea")
        return self

    def submit_request_changes(self) -> "RunSpecsPage":
        """Click 'Send' in the Spec changes drawer."""
        send_btn = self.page.locator(self.drawer_send_button).first
        self.click_locator(send_btn, "Drawer Send button")
        self.wait_for_loading_settled()
        return self

    def send_change_request(self, feedback: str) -> "RunSpecsPage":
        """Type feedback into the open Spec changes drawer and click Send."""
        self.enter_request_changes_feedback(feedback)
        self.submit_request_changes()
        return self

    def get_drawer_text(self) -> str:
        """Full visible text of the Spec changes drawer (change history, agent replies, buttons)."""
        drawer = self.page.locator(self.drawer_container).first
        self.wait_for_visible(drawer, timeout_ms=5000)
        return drawer.inner_text()

    def wait_for_regenerate_confirmation(self, timeout_ms: int = 120000) -> bool:
        """Wait for the agent's 'Regenerate the documents now?' check (with a 'Yes, regenerate' button)."""
        button = self.page.locator(self.drawer_container).first.get_by_role(
            "button", name=self.drawer_regenerate_confirm_button_name
        ).last
        return self.is_locator_visible(button, timeout_ms=timeout_ms)

    def confirm_regenerate(self) -> "RunSpecsPage":
        """Click 'Yes, regenerate' on the agent's confirmation question."""
        button = self.page.locator(self.drawer_container).first.get_by_role(
            "button", name=self.drawer_regenerate_confirm_button_name
        ).last
        self.click_locator(button, "Yes, regenerate button")
        return self

    def count_specs_updated_messages(self) -> int:
        """Number of 'Specs updated' completion messages currently in the drawer history."""
        drawer = self.page.locator(self.drawer_container).first
        return drawer.get_by_text(self.drawer_specs_updated_text, exact=True).count()

    def wait_for_regeneration_started(self, timeout_ms: int = 60000) -> bool:
        """Wait for 'Updating the specs…' in the drawer or the 'Writing the specs…' stepper state."""
        updating = self.page.locator(self.drawer_container).first.get_by_text(self.drawer_updating_text)
        writing = self.page.locator(self.writing_specs_indicator).first
        deadline = time.time() + timeout_ms / 1000.0
        while time.time() < deadline:
            if (updating.count() and updating.first.is_visible()) or writing.is_visible():
                return True
            self.page.wait_for_timeout(500)
        return False

    def wait_for_change_applied(self, previous_updated_count: int, timeout_ms: int = 900000) -> "RunSpecsPage":
        """Wait until the drawer posts a new 'Specs updated' message and the specs are ready again."""
        self.logger.info("Waiting for spec regeneration to finish (timeout=%d ms)...", timeout_ms)
        start = time.time()
        while time.time() - start < timeout_ms / 1000.0:
            if self.count_specs_updated_messages() > previous_updated_count:
                self.logger.info("Spec change applied after %ds: 'Specs updated' posted.", int(time.time() - start))
                self.wait_for_specs_ready(timeout_ms=60000)
                return self
            self.page.wait_for_timeout(5000)
        raise PlaywrightTimeoutError(f"'Specs updated' did not appear within {timeout_ms} ms")

    def answer_drawer_question(self, answer: str) -> "RunSpecsPage":
        """Fallback for a free-text agent question: type the answer in the drawer and Send."""
        self.enter_request_changes_feedback(answer)
        self.submit_request_changes()
        return self

    def get_spec_versions(self) -> dict[str, int]:
        """Read {file_name: version} from the Download menu (e.g. {'pm.md': 2})."""
        self.open_download_menu()
        items = self.get_download_menu_items()
        self.close_download_menu()
        versions: dict[str, int] = {}
        for item in items[1:]:
            match = re.fullmatch(r"v(\d+)", item["detail"])
            if match:
                versions[item["label"]] = int(match.group(1))
        return versions

    def get_run_id_from_url(self) -> str:
        match = re.search(r"/runs/([0-9a-f-]{36})", self.page.url)
        if not match:
            raise RuntimeError(f"No run id in URL: {self.page.url}")
        return match.group(1)

    def close_request_changes_drawer(self) -> "RunSpecsPage":
        """Close the Spec changes drawer using the close 'X' button or Escape."""
        close_btn = self.page.locator(self.drawer_close_button).first
        drawer = self.page.locator(self.drawer_container).first
        if self.is_locator_visible(close_btn, timeout_ms=3000):
            self.click_locator(close_btn, "Spec changes close button")
        else:
            self.page.keyboard.press("Escape")

        # Wait for drawer element to be hidden/detached
        try:
            drawer.wait_for(state="hidden", timeout=4000)
        except Exception:
            self.logger.warning("Drawer not hidden after close click, pressing Escape...")
            self.page.keyboard.press("Escape")
            try:
                drawer.wait_for(state="hidden", timeout=3000)
            except Exception:
                pass

        self.wait_ms(500, reason="Wait for drawer animation to close")
        return self

    # ------------------------------------------------------------------
    # 10-File Tabs & Content Verification
    # ------------------------------------------------------------------
    def get_tab_locator(self, tab_name: str) -> Locator:
        """Get locator for a specific specification tab button."""
        return self.page.locator(
            f'button:has-text("{tab_name}"), a:has-text("{tab_name}"), [role="tab"]:has-text("{tab_name}")'
        ).first

    def is_tab_visible(self, tab_name: str, timeout_ms: int = 3000) -> bool:
        """Check if a specification tab button is visible."""
        return self.is_locator_visible(self.get_tab_locator(tab_name), timeout_ms=timeout_ms)

    def select_tab(self, tab_name: str) -> "RunSpecsPage":
        """Click a specification tab to switch documents."""
        tab = self.get_tab_locator(tab_name)
        self.click_locator(tab, f"Specification tab '{tab_name}'")
        self.wait_for_loading_settled()
        return self

    def is_tab_selected(self, tab_name: str, timeout_ms: int = 5000) -> bool:
        """Wait up to timeout_ms for the given spec tab to become the selected (aria-selected) tab."""
        tab = self.page.locator(self.selected_tab).filter(has_text=tab_name).first
        return self.is_locator_visible(tab, timeout_ms=timeout_ms)

    def get_selected_tab_name(self) -> str:
        """Return the label of the currently selected (aria-selected) spec tab."""
        tab = self.page.locator(self.selected_tab).first
        self.wait_for_visible(tab, timeout_ms=5000)
        return tab.inner_text().strip()

    def get_document_preview_text(self) -> str:
        """Extract the full rendered markdown text of the currently open specification document."""
        container = self.page.locator(self.markdown_body).first
        self.wait_for_visible(container, timeout_ms=5000)
        return container.inner_text().strip()

    # ------------------------------------------------------------------
    # Download Flow
    # ------------------------------------------------------------------
    def trigger_download(self, timeout_ms: int = 15000) -> Download:
        """Trigger the download flow and return the captured Playwright Download object."""
        self.logger.info("Triggering specification download flow...")
        with self.page.expect_download(timeout=timeout_ms) as download_info:
            download_btn = self.page.locator(self.download_trigger_button).first
            self.click_locator(download_btn, "Download button")

            # Check if a menu opened with a specific download option
            menu_item = self.page.locator(self.download_menu_item).first
            if self.is_locator_visible(menu_item, timeout_ms=3000):
                self.click_locator(menu_item, "Download menu item")

        download = download_info.value
        self.logger.info("Download captured successfully: filename='%s'", download.suggested_filename)
        return download

    def open_download_menu(self) -> "RunSpecsPage":
        """Open the Download dropdown menu and wait for its items."""
        self.click_locator(self.page.locator(self.download_trigger_button).first, "Download button")
        self.wait_for_visible(self.page.locator(self.download_menu_item).first, timeout_ms=5000)
        return self

    def close_download_menu(self) -> "RunSpecsPage":
        """Dismiss the Download dropdown menu."""
        self.page.keyboard.press("Escape")
        self.wait_for_hidden(self.page.locator(self.download_menu_item).first, timeout_ms=5000)
        return self

    def get_download_menu_items(self) -> list[dict[str, str]]:
        """Parse menu items into {'label', 'detail'}; e.g. {'label': 'pm.md', 'detail': 'v2'}.

        Assumes the menu is open (see open_download_menu).
        """
        items: list[dict[str, str]] = []
        for item in self.page.locator(self.download_menu_item).all():
            lines = [line.strip() for line in item.inner_text().splitlines() if line.strip()]
            items.append({"label": lines[0] if lines else "", "detail": " ".join(lines[1:])})
        return items

    def _download_menu_entry(self, menu_text: str, save_dir: Path) -> Path:
        self.open_download_menu()
        item = self.page.locator(self.download_menu_item).filter(
            has=self.page.get_by_text(menu_text, exact=True)
        ).first
        return BasePage.trigger_download(self, item, save_dir)

    def download_all_specs(self, save_dir: Path) -> Path:
        """Download the 'Download all specs' zip archive into save_dir and return its path."""
        return self._download_menu_entry(self.download_all_menu_item_text, save_dir)

    def download_spec_file(self, file_name: str, save_dir: Path) -> Path:
        """Download a single spec file (e.g. 'pm.md') from the Download menu into save_dir."""
        return self._download_menu_entry(file_name, save_dir)

    # ------------------------------------------------------------------
    # Stage 4 Delivery Transition
    # ------------------------------------------------------------------
    def click_continue_to_delivery(self) -> None:
        """Click 'Continue to Delivery' and advance to Stage 4."""
        btn = self.page.locator(self.continue_to_delivery_button).first
        self.click_locator(btn, "Continue to Delivery button")
        self.wait_for_loading_settled()
