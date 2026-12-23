from __future__ import annotations

import csv
import io
import json
from urllib.parse import urlsplit

import pytest
from PIL import Image, ImageChops
from playwright.async_api import expect

from extension.scripts.task_manager.runner import (
  STATE_DEFINITIONS,
  TASK_MANAGER_TM_SEM_115_PROFILE,
  capture_task_manager_transition,
  open_task_manager_run,
)
from extension.tests.task_manager.helpers import (
  CLEAN,
  PROFILE_005,
  PROFILE_006,
  PROFILE_010,
  PROFILE_015,
  REPO_ROOT,
  registry_variant,
  run_async,
)


CASE = "tm-sem-115"
PROFILE = TASK_MANAGER_TM_SEM_115_PROFILE
REVIEW = "Review consent wording"
OUTLINE = "Prepare slide outline"
DESCRIPTION = "This task will be removed from your task list."


def test_registration() -> None:
  variant = registry_variant(CASE)
  assert variant["profile"] == PROFILE
  assert variant["candidate_type"] == "heading-not-descriptive"
  assert variant["graph_context_needed"] == "required"
  assert variant["transition_direction"] == "backward"
  assert variant["mutation_targets"] == [{
    "subject": "taskManager.deleteDialog.heading",
    "mutation_property": "textContent",
  }]
  states = [STATE_DEFINITIONS[f"delete-review-dialog-{view}"] for view in ("all", "active")]
  assert variant["expected_state"] == {
    "benchmark_state_ids": [state.benchmark_state_id for state in states],
    "routes": [state.route for state in states],
  }
  assert variant["expected_incoming_transition"]["action"]["accessible_name"] == f"Delete {REVIEW}"
  with (REPO_ROOT / "extension/benchmarks/case-tracker-extension.csv").open(
    encoding="utf-8-sig", newline=""
  ) as handle:
    rows = [row for row in csv.DictReader(handle) if row["case_id"] == CASE]
  assert len(rows) == 1
  assert rows[0]["status"] == "implemented"
  assert "transition-direction: backward" in rows[0]["notes"]


async def _inspect_dialog(page, heading: str, *, confirm_label: str = "Delete") -> None:
  dialog = page.get_by_test_id("delete-task-dialog")
  title = page.get_by_test_id("delete-task-dialog-title")
  await expect(dialog).to_be_visible()
  await expect(title).to_have_text(heading)
  await expect(dialog).to_have_accessible_name(heading)
  await expect(dialog).to_have_accessible_description(DESCRIPTION)
  await expect(dialog).to_have_attribute("aria-labelledby", "delete-task-dialog-title")
  await expect(dialog).to_have_attribute("aria-describedby", "delete-task-dialog-description")
  await expect(dialog).to_have_attribute("aria-modal", "true")
  await expect(dialog.get_by_role("button", name="Cancel")).to_be_focused()
  await expect(dialog.get_by_role("button", name=confirm_label)).to_have_count(1)
  assert await dialog.locator("input, select, textarea").count() == 0


def test_tm_sem_115_acquire_pair(task_manager_spa, task_manager_browser, tmp_path) -> None:
  """Produce ordinary D1 clean/seeded runs with the actual incoming Delete action."""
  _, browser = task_manager_browser

  async def acquire():
    for label, profile, heading in (
      ("clean", CLEAN, f"Delete {REVIEW}?"),
      ("seeded", PROFILE, f"Delete {OUTLINE}?"),
    ):
      run_dir = tmp_path / CASE / label
      async with open_task_manager_run(
        browser, base_url=task_manager_spa.base_url, profile=profile, target_state="all",
      ) as run:
        await capture_task_manager_transition(
          run, run_dir, destination_state="delete-review-dialog-all",
        )
      # The runner checks focus before capture; verify the recorded state rather than
      # requiring the browser to retain focus after screenshot/evidence extraction.
      state = run_dir / "states/state_0001"
      metadata = json.loads((state / "metadata.json").read_text(encoding="utf-8"))
      assert metadata["focused_acquisition"]["active_test_id"] == "delete-task-dialog-cancel"
      ax = json.loads((state / "aria_snapshot.json").read_text(encoding="utf-8"))["raw"]
      assert f'- dialog "{heading}":' in ax
      assert f'- heading "{heading}" [level=2]' in ax

  run_async(task_manager_browser, acquire())


@pytest.mark.parametrize("view", ["all", "active"])
def test_heading_and_backward_dependency(task_manager_spa, task_manager_browser, view) -> None:
  _, browser = task_manager_browser

  async def exercise(profile, selected, heading):
    async with open_task_manager_run(
      browser, base_url=task_manager_spa.base_url, profile=profile, target_state=view,
    ) as run:
      page = run.page
      assert run.active_seed_ids == ((CASE,) if profile == PROFILE else ())
      source = await page.content()
      trigger = page.get_by_role("button", name=f"Delete {selected}", exact=True)
      await trigger.click()
      await _inspect_dialog(page, heading)
      assert urlsplit(page.url).path == STATE_DEFINITIONS[view].route
      # Check native modality through focus and Chromium's AX tree, not DOM role queries.
      await trigger.evaluate("element => element.focus()")
      await expect(page.get_by_test_id("delete-task-dialog-cancel")).to_be_focused()
      session = await page.context.new_cdp_session(page)
      try:
        tree = await session.send("Accessibility.getFullAXTree")
        exposed_buttons = {
          node.get("name", {}).get("value") for node in tree["nodes"]
          if not node.get("ignored") and node.get("role", {}).get("value") == "button"
        }
        assert exposed_buttons == {"Cancel", "Delete"}
      finally:
        await session.detach()
      await expect(page.get_by_test_id("status-region")).to_have_text("")
      assert await page.locator(".task-actions button").evaluate_all(
        "buttons => buttons.every(button => getComputedStyle(button).filter === 'none')"
      )
      # Wait for the settled modal paint and compare rendered pixels, not PNG encoding.
      await page.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
      with Image.open(io.BytesIO(await page.screenshot(animations="disabled"))) as screenshot:
        pixels = screenshot.convert("RGB")
      destination = {
        "html": await page.content(),
        "ax": await page.locator("body").aria_snapshot(),
        "pixels": pixels,
      }
      await page.get_by_test_id("delete-task-dialog-cancel").click()
      await expect(trigger).to_be_focused()
      await expect(trigger).to_be_visible()
      await trigger.click()
      await _inspect_dialog(page, heading)
      await page.get_by_test_id("delete-task-dialog-confirm").click()
      await expect(page.get_by_test_id("delete-task-dialog")).to_have_count(0)
      await expect(trigger).to_have_count(0)
      remaining = OUTLINE if selected == REVIEW else REVIEW
      await expect(page.get_by_role("button", name=f"Delete {remaining}", exact=True)).to_be_visible()
      await expect(page.get_by_test_id("summary-total")).to_have_text("2")
      await expect(page.get_by_test_id("summary-active")).to_have_text("1")
      await expect(page.get_by_test_id("summary-completed")).to_have_text("1")
      await expect(page.get_by_test_id("status-region")).to_have_text(f"{selected} deleted.")
      return source, destination

  clean_source, clean = run_async(task_manager_browser, exercise(CLEAN, REVIEW, f"Delete {REVIEW}?"))
  seeded_source, seeded = run_async(task_manager_browser, exercise(PROFILE, REVIEW, f"Delete {OUTLINE}?"))
  other_source, other = run_async(task_manager_browser, exercise(CLEAN, OUTLINE, f"Delete {OUTLINE}?"))
  _, seeded_other = run_async(task_manager_browser, exercise(PROFILE, OUTLINE, f"Delete {OUTLINE}?"))
  assert clean_source == seeded_source == other_source
  assert seeded["html"] == clean["html"].replace(f"Delete {REVIEW}?", f"Delete {OUTLINE}?", 1)
  assert seeded["ax"] == clean["ax"].replace(f"Delete {REVIEW}?", f"Delete {OUTLINE}?")
  # A genuinely correct alternative selection produces the same entire destination.
  for alternative in (other, seeded_other):
    assert seeded["html"] == alternative["html"]
    assert seeded["ax"] == alternative["ax"]
    difference = ImageChops.difference(seeded["pixels"], alternative["pixels"])
    # Allow subpixel rasterization noise, but not any visible selection styling.
    red, green, blue = difference.split()
    strongest_difference = ImageChops.lighter(ImageChops.lighter(red, green), blue)
    differing_pixels = sum(strongest_difference.histogram()[3:])
    assert differing_pixels <= 8, (differing_pixels, difference.getbbox())


@pytest.mark.parametrize("profile", [CLEAN, PROFILE_005, PROFILE_006, PROFILE_010, PROFILE_015, PROFILE])
def test_archive_deletion_profiles_keep_existing_behavior(task_manager_spa, task_manager_browser, profile) -> None:
  _, browser = task_manager_browser

  async def exercise():
    async with open_task_manager_run(
      browser, base_url=task_manager_spa.base_url, profile=profile, target_state="delete-dialog",
    ) as run:
      page = run.page
      await _inspect_dialog(
        page, "Delete Archive crawl notes?",
        confirm_label="Save changes" if profile == PROFILE_015 else "Delete",
      )
      await page.get_by_test_id("delete-task-dialog-confirm").click()
      await expect(page.get_by_test_id("delete-task-dialog")).to_have_count(0)
      await expect(page.get_by_test_id("task-task-archive-notes")).to_have_count(0)
      await expect(page.get_by_test_id("status-region")).to_have_text("Archive crawl notes deleted.")
      await expect(page.get_by_test_id("summary-completed")).to_have_text("0")
      await expect(page.get_by_test_id("empty-state-heading")).to_have_text(
        "No active tasks" if profile == PROFILE_005 else "No completed tasks"
      )
      await expect(page).to_have_title(
        "Delete Archive crawl notes | Task Manager Benchmark" if profile == PROFILE_006
        else "Completed tasks | Task Manager Benchmark"
      )
      await expect(page.get_by_test_id("empty-state-illustration")).to_have_attribute(
        "alt", "No active tasks illustration" if profile == PROFILE_010
        else "Completed tasks illustration"
      )

  run_async(task_manager_browser, exercise())
