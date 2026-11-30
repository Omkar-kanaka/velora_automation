"""Specs Download Test Suite (/specs) — SPEC-01 through SPEC-04.

Read-only: runs against an existing run whose specs are ready (see the ``ready_specs_run`` fixture),
so no LLM generation is triggered. Downloads are kept under artifacts/downloads/<test name>/ for inspection.
"""

import re
import zipfile
from pathlib import Path
from typing import Any

import pytest

from config.config import UserCredentials
from pages.projects.run_specs_page import RunSpecsPage

SPEC_ZIP_NAME_PATTERN = re.compile(r"^.+-run-(\d+)-specs\.zip$")


def _expected_files(project_test_data: dict[str, Any]) -> list[str]:
    return project_test_data["hello_world_workflow"]["expected_specs_tabs"]


def _read_zip(zip_path: Path) -> dict[str, str]:
    with zipfile.ZipFile(zip_path) as archive:
        return {name: archive.read(name).decode("utf-8") for name in archive.namelist()}


@pytest.mark.regression
@pytest.mark.projects
@pytest.mark.workflow
@pytest.mark.ui
@pytest.mark.tc("SPEC-01")
@pytest.mark.parametrize("users", ["valid_user"], indirect=True)
def test_download_menu_lists_all_specs_and_each_file_with_version(
    authenticated_user: UserCredentials,
    run_specs_page: RunSpecsPage,
    ready_specs_run: dict[str, Any],
    project_test_data: dict[str, Any],
) -> None:
    """SPEC-01: Download menu offers the full zip plus every spec file labelled with its latest version."""
    expected_files = _expected_files(project_test_data)
    run_specs_page.open(ready_specs_run["project_id"], ready_specs_run["run_id"])

    run_specs_page.open_download_menu()
    items = run_specs_page.get_download_menu_items()
    run_specs_page.close_download_menu()

    assert len(items) == len(expected_files) + 1, f"Unexpected Download menu items: {items}"
    all_specs = items[0]
    assert all_specs["label"] == "Download all specs"
    assert re.search(
        rf"-run-{ready_specs_run['run_number']}-specs\.zip · {len(expected_files)} files$", all_specs["detail"]
    ), f"Unexpected 'Download all specs' detail: {all_specs['detail']!r}"

    file_items = {item["label"]: item["detail"] for item in items[1:]}
    assert sorted(file_items) == sorted(expected_files)

    api_versions = {doc["file_name"]: doc["latest_version"] for doc in ready_specs_run["documents"]}
    for file_name, detail in file_items.items():
        assert detail == f"v{api_versions[file_name]}", (
            f"Menu shows {detail!r} for {file_name}, backend latest_version is {api_versions[file_name]}"
        )


@pytest.mark.regression
@pytest.mark.projects
@pytest.mark.workflow
@pytest.mark.ui
@pytest.mark.tc("SPEC-02")
@pytest.mark.parametrize("users", ["valid_user"], indirect=True)
def test_download_all_specs_zip_contains_all_nonempty_markdown_files(
    authenticated_user: UserCredentials,
    run_specs_page: RunSpecsPage,
    ready_specs_run: dict[str, Any],
    project_test_data: dict[str, Any],
    downloads_dir: Path,
) -> None:
    """SPEC-02: 'Download all specs' saves <slug>-run-<n>-specs.zip holding every spec as non-empty markdown."""
    run_specs_page.open(ready_specs_run["project_id"], ready_specs_run["run_id"])

    zip_path = run_specs_page.download_all_specs(downloads_dir)

    name_match = SPEC_ZIP_NAME_PATTERN.match(zip_path.name)
    assert name_match, f"Unexpected zip file name: {zip_path.name}"
    assert int(name_match.group(1)) == ready_specs_run["run_number"]
    assert zipfile.is_zipfile(zip_path)

    contents = _read_zip(zip_path)
    assert sorted(contents) == sorted(_expected_files(project_test_data))
    for name, text in contents.items():
        assert len(text.strip()) > 50, f"{name} inside the zip is unexpectedly empty"


@pytest.mark.regression
@pytest.mark.projects
@pytest.mark.workflow
@pytest.mark.ui
@pytest.mark.tc("SPEC-03")
@pytest.mark.parametrize("file_name", ["specification.md", "hld.md", "pm.md"])
@pytest.mark.parametrize("users", ["valid_user"], indirect=True)
def test_download_single_spec_file_matches_zip_copy(
    authenticated_user: UserCredentials,
    run_specs_page: RunSpecsPage,
    ready_specs_run: dict[str, Any],
    downloads_dir: Path,
    file_name: str,
) -> None:
    """SPEC-03: Downloading one file from the menu saves that markdown file, identical to its copy in the zip."""
    run_specs_page.open(ready_specs_run["project_id"], ready_specs_run["run_id"])

    single_path = run_specs_page.download_spec_file(file_name, downloads_dir / "single")
    assert single_path.name == file_name
    single_text = single_path.read_text(encoding="utf-8")
    assert len(single_text.strip()) > 50, f"Downloaded {file_name} is unexpectedly empty"

    zip_contents = _read_zip(run_specs_page.download_all_specs(downloads_dir / "zip"))
    assert single_text == zip_contents[file_name], f"{file_name} differs from its copy in the zip"


@pytest.mark.regression
@pytest.mark.projects
@pytest.mark.workflow
@pytest.mark.ui
@pytest.mark.tc("SPEC-04")
@pytest.mark.parametrize("users", ["valid_user"], indirect=True)
def test_spec_tab_selection_syncs_with_file_query_param(
    authenticated_user: UserCredentials,
    run_specs_page: RunSpecsPage,
    ready_specs_run: dict[str, Any],
) -> None:
    """SPEC-04: Selecting a tab sets ?file=<key>, and opening that URL directly selects the same tab."""
    run_specs_page.open(ready_specs_run["project_id"], ready_specs_run["run_id"])

    run_specs_page.select_tab("hld.md")
    run_specs_page.wait_for_url(re.compile(r".*/specs\?file=hld$"))
    assert run_specs_page.is_tab_selected("hld.md"), (
        f"Expected hld.md selected, got {run_specs_page.get_selected_tab_name()!r}"
    )

    run_specs_page.open(ready_specs_run["project_id"], ready_specs_run["run_id"], file_key="lld")
    assert run_specs_page.is_tab_selected("lld.md"), (
        f"Expected lld.md selected, got {run_specs_page.get_selected_tab_name()!r}"
    )
    assert len(run_specs_page.get_document_preview_text()) > 50
