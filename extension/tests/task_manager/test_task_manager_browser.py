from __future__ import annotations

import json
from pathlib import Path

from extension.scripts.task_manager.runner import (
  CANONICAL_CREATED_TASK_TITLE,
  capture_task_manager_state,
  capture_task_manager_transition,
  open_task_manager_run,
)


def _run(task_manager_browser, coroutine):
  loop, _ = task_manager_browser
  return loop.run_until_complete(coroutine)


async def _text(page, test_id: str) -> str:
  return (await page.locator(f'[data-testid="{test_id}"]').inner_text()).strip()


def test_clean_routes_filters_and_profile_isolation(task_manager_spa, task_manager_browser) -> None:
  _, browser = task_manager_browser

  async def exercise() -> None:
    async with open_task_manager_run(browser, base_url=task_manager_spa.base_url, target_state="all") as run:
      assert run.active_seed_ids == ()
      assert await _text(run.page, "summary-total") == "3"
      assert await _text(run.page, "visible-task-count") == "3 total tasks visible"
      descriptor = await run.page.evaluate(
        """() => Object.getOwnPropertyDescriptor(
          window, '__ACCESSGRAPH_SEMANTIC_PROFILE__')"""
      )
      assert descriptor["value"] is None
      assert descriptor["writable"] is False
      assert descriptor["configurable"] is False

    async with open_task_manager_run(browser, base_url=task_manager_spa.base_url, target_state="active") as run:
      assert run.state.benchmark_state_id == "TM-S1"
      assert await run.page.locator('[data-testid^="task-task-"]').count() == 2

    async with open_task_manager_run(browser, base_url=task_manager_spa.base_url, target_state="completed") as run:
      assert run.state.benchmark_state_id == "TM-S2"
      assert await run.page.locator('[data-testid^="task-task-"]').count() == 1

  _run(task_manager_browser, exercise())


def test_clean_create_completion_delete_and_fresh_contexts(task_manager_spa, task_manager_browser) -> None:
  _, browser = task_manager_browser

  async def exercise() -> None:
    async with open_task_manager_run(
      browser, base_url=task_manager_spa.base_url, target_state="create-validation"
    ) as run:
      assert run.state.benchmark_state_id == "TM-S4"
      assert await _text(run.page, "create-task-dialog-title-error") == "Enter a task title."

    async with open_task_manager_run(
      browser, base_url=task_manager_spa.base_url, target_state="create-success"
    ) as run:
      assert run.state.benchmark_state_id == "TM-S6"
      assert await _text(run.page, "task-title-task-created-1") == CANONICAL_CREATED_TASK_TITLE

    async with open_task_manager_run(
      browser, base_url=task_manager_spa.base_url, target_state="completion-all"
    ) as run:
      assert run.state.benchmark_state_id == "TM-S9"
      assert await _text(run.page, "summary-completed") == "2"

    async with open_task_manager_run(
      browser, base_url=task_manager_spa.base_url, target_state="active-after-completion"
    ) as run:
      assert run.state.benchmark_state_id == "TM-S10"
      assert await _text(run.page, "visible-task-count") == "1 active task visible"

    async with open_task_manager_run(
      browser, base_url=task_manager_spa.base_url, target_state="delete-dialog"
    ) as run:
      await run.page.locator('[data-testid="delete-task-dialog-cancel"]').click()
      await run.page.locator('[data-testid="delete-task-dialog"]').wait_for(state="detached")
      assert await run.page.locator('[data-testid="task-task-archive-notes"]').count() == 1
      await run.page.wait_for_function(
        "selector => document.activeElement === document.querySelector(selector)",
        arg='[data-testid="task-delete-task-archive-notes"]',
      )

    async with open_task_manager_run(
      browser, base_url=task_manager_spa.base_url, target_state="completed-empty"
    ) as run:
      assert run.state.benchmark_state_id == "TM-S13"
      assert await _text(run.page, "empty-state-heading") == "No completed tasks"

    async with open_task_manager_run(browser, base_url=task_manager_spa.base_url, target_state="all") as run:
      assert await _text(run.page, "summary-total") == "3"
      assert await run.page.locator('[data-testid="task-task-created-1"]').count() == 0

  _run(task_manager_browser, exercise())


def test_dialog_focus_escape_cancel_and_edit_read_only(task_manager_spa, task_manager_browser) -> None:
  _, browser = task_manager_browser

  async def exercise() -> None:
    async with open_task_manager_run(
      browser, base_url=task_manager_spa.base_url, target_state="create-dialog"
    ) as run:
      page = run.page
      title = page.locator('[data-testid="create-task-dialog-title-field"]')
      save = page.locator('[data-testid="create-task-dialog-save"]')
      assert await title.evaluate("element => element === document.activeElement")
      await title.press("Shift+Tab")
      assert await save.evaluate("element => element === document.activeElement")
      await save.press("Tab")
      assert await title.evaluate("element => element === document.activeElement")
      await title.press("Escape")
      await page.locator('[data-testid="create-task-dialog"]').wait_for(state="detached")
      await page.wait_for_function(
        "selector => document.activeElement === document.querySelector(selector)",
        arg='[data-testid="create-task-button"]',
      )

    async with open_task_manager_run(
      browser, base_url=task_manager_spa.base_url, target_state="edit-dialog-evaluation"
    ) as run:
      assert run.state.benchmark_state_id == "TM-S15"
      title = run.page.locator('[data-testid="edit-task-dialog-title-field"]')
      assert await title.input_value() == "Review consent wording"
      assert not await title.is_editable()
      assert await run.page.locator('[data-testid="edit-task-dialog-save-disabled"]').is_disabled()
      await title.press("Escape")
      await run.page.locator('[data-testid="edit-task-dialog"]').wait_for(state="detached")
      await run.page.wait_for_function(
        "selector => document.activeElement === document.querySelector(selector)",
        arg='[data-testid="task-edit-task-review-copy"]',
      )

  _run(task_manager_browser, exercise())


def test_remaining_historical_state_identities(task_manager_spa, task_manager_browser) -> None:
  _, browser = task_manager_browser

  async def exercise() -> None:
    expected = (
      ("edit-dialog", "TM-S7", "/tasks"),
      ("active-before-completion", "TM-S10-PRE", "/tasks/active"),
      ("cancel-return", "TM-S14", "/tasks"),
    )
    for target_state, state_id, route in expected:
      async with open_task_manager_run(
        browser, base_url=task_manager_spa.base_url, target_state=target_state
      ) as run:
        assert run.state.benchmark_state_id == state_id
        assert run.reached_route == route

  _run(task_manager_browser, exercise())


def test_neutral_state_and_transition_artifacts(
  task_manager_spa,
  task_manager_browser,
  tmp_path: Path,
) -> None:
  _, browser = task_manager_browser

  async def exercise() -> None:
    transition_dir = tmp_path / "create-transition"
    async with open_task_manager_run(
      browser, base_url=task_manager_spa.base_url, target_state="create-validation"
    ) as run:
      manifest = await capture_task_manager_transition(
        run, transition_dir, destination_state="create-success"
      )
    assert manifest["state_count"] == 2
    assert manifest["transition_count"] == 1
    for state_name in ("state_0000", "state_0001"):
      state_dir = transition_dir / "states" / state_name
      for artifact in (
        "dom.html",
        "aria_snapshot.json",
        "accessibility_context.json",
        "metadata.json",
        "screenshot.png",
      ):
        assert (state_dir / artifact).is_file(), artifact

    phase_a = json.loads((transition_dir / "task_manager_phase_a.json").read_text(encoding="utf-8"))
    assert phase_a["clean_launch"]["profile_value"] is None
    assert phase_a["clean_launch"]["active_seed_ids"] == []
    assert [state["benchmark_state_id"] for state in phase_a["captured_states"]] == [
      "TM-S4",
      "TM-S6",
    ]
    transitions = json.loads((transition_dir / "transitions.json").read_text(encoding="utf-8"))
    assert len(transitions) == 1
    assert transitions[0]["from"] == "state_0000"
    assert transitions[0]["to"] == "state_0001"

    state_dir = tmp_path / "tm-s15"
    async with open_task_manager_run(
      browser, base_url=task_manager_spa.base_url, target_state="edit-dialog-evaluation"
    ) as run:
      manifest = await capture_task_manager_state(run, state_dir)
    assert manifest["state_count"] == 1
    metadata = json.loads(
      (state_dir / "states" / "state_0000" / "metadata.json").read_text(encoding="utf-8")
    )
    assert metadata["focused_acquisition"]["benchmark_state_id"] == "TM-S15"
    assert metadata["route"] == "/tasks"

  _run(task_manager_browser, exercise())
