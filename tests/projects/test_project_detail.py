"""Project Detail Test Suite (/app/projects/<id>) — PDET-01 through PDET-04 (inline project rename)."""

import uuid
from typing import Any, Callable

import pytest

from config.config import UserCredentials
from pages.components.sidebar_component import SidebarComponent
from pages.projects.project_detail_page import ProjectDetailPage


def _open_new_project(
    managed_project: Callable[[str, str | None], dict[str, Any]],
    sidebar: SidebarComponent,
    project_detail_page: ProjectDetailPage,
    prefix: str,
) -> dict[str, Any]:
    sidebar.wait_for_sidebar_ready()
    created = managed_project(f"{prefix} {uuid.uuid4().hex[:6]}", "Automated verification project for project rename")
    project_detail_page.navigate_to(f"/app/projects/{created['id']}")
    project_detail_page.wait_until_loaded(expected_project_name=created["name"])
    return created


@pytest.mark.regression
@pytest.mark.projects
@pytest.mark.ui
@pytest.mark.tc("PDET-01")
@pytest.mark.parametrize("users", ["valid_user"], indirect=True)
def test_rename_project_saves_new_name(
    authenticated_user: UserCredentials,
    sidebar: SidebarComponent,
    project_detail_page: ProjectDetailPage,
    managed_project: Callable[[str, str | None], dict[str, Any]],
    fetch_project: Callable[[str], dict[str, Any]],
) -> None:
    """PDET-01: Saving a new name updates the heading, the sidebar and the backend, and survives a reload."""
    created = _open_new_project(managed_project, sidebar, project_detail_page, "QA Rename")
    original_name = created["name"]
    new_name = f"{original_name} Renamed"

    project_detail_page.start_rename()
    assert project_detail_page.get_rename_input_value() == original_name

    project_detail_page.enter_new_project_name(new_name)
    project_detail_page.save_rename(expected_name=new_name)

    assert project_detail_page.get_heading_text() == new_name
    assert sidebar.is_project_listed(new_name, timeout_ms=5000)
    assert not sidebar.is_project_listed(original_name, timeout_ms=1000)
    assert fetch_project(created["id"])["name"] == new_name

    project_detail_page.reload_page()
    project_detail_page.wait_until_loaded(expected_project_name=new_name)
    assert project_detail_page.get_heading_text() == new_name


@pytest.mark.regression
@pytest.mark.projects
@pytest.mark.ui
@pytest.mark.tc("PDET-02")
@pytest.mark.parametrize("users", ["valid_user"], indirect=True)
def test_cancel_rename_keeps_original_name(
    authenticated_user: UserCredentials,
    sidebar: SidebarComponent,
    project_detail_page: ProjectDetailPage,
    managed_project: Callable[[str, str | None], dict[str, Any]],
    fetch_project: Callable[[str], dict[str, Any]],
) -> None:
    """PDET-02: Cancel button and Escape key both discard an edited name."""
    created = _open_new_project(managed_project, sidebar, project_detail_page, "QA Rename Cancel")
    original_name = created["name"]

    project_detail_page.start_rename()
    project_detail_page.enter_new_project_name(f"{original_name} Discarded")
    project_detail_page.cancel_rename()
    assert not project_detail_page.is_rename_input_visible()
    assert project_detail_page.get_heading_text() == original_name

    project_detail_page.start_rename()
    project_detail_page.enter_new_project_name(f"{original_name} Escaped")
    project_detail_page.cancel_rename_with_escape()
    assert project_detail_page.get_heading_text() == original_name

    assert fetch_project(created["id"])["name"] == original_name


@pytest.mark.regression
@pytest.mark.projects
@pytest.mark.ui
@pytest.mark.tc("PDET-03")
@pytest.mark.parametrize("users", ["valid_user"], indirect=True)
def test_rename_with_empty_name_shows_validation_error(
    authenticated_user: UserCredentials,
    sidebar: SidebarComponent,
    project_detail_page: ProjectDetailPage,
    managed_project: Callable[[str, str | None], dict[str, Any]],
    fetch_project: Callable[[str], dict[str, Any]],
) -> None:
    """PDET-03: Saving an empty name shows 'Enter a project name.' and keeps the original name."""
    created = _open_new_project(managed_project, sidebar, project_detail_page, "QA Rename Empty")
    original_name = created["name"]

    project_detail_page.start_rename()
    project_detail_page.enter_new_project_name("")
    project_detail_page.click_rename_save()

    assert project_detail_page.is_rename_error_visible()
    assert project_detail_page.is_rename_input_visible()
    assert fetch_project(created["id"])["name"] == original_name

    project_detail_page.cancel_rename()
    assert project_detail_page.get_heading_text() == original_name


@pytest.mark.regression
@pytest.mark.projects
@pytest.mark.ui
@pytest.mark.tc("PDET-04")
@pytest.mark.parametrize("users", ["valid_user"], indirect=True)
def test_rename_input_limits_name_to_200_characters(
    authenticated_user: UserCredentials,
    sidebar: SidebarComponent,
    project_detail_page: ProjectDetailPage,
    managed_project: Callable[[str, str | None], dict[str, Any]],
) -> None:
    """PDET-04: The project name input caps text at 200 characters."""
    _open_new_project(managed_project, sidebar, project_detail_page, "QA Rename Max")

    project_detail_page.start_rename()
    assert project_detail_page.get_rename_input_max_length() == 200

    project_detail_page.enter_new_project_name("A" * 250)
    assert len(project_detail_page.get_rename_input_value()) == 200
    project_detail_page.cancel_rename()
