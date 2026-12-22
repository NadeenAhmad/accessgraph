"""Clean focused-acquisition runner for the imported Task Manager SPA.

The runner supports the mutation-free launch contract and explicitly registered
single-seed development profiles. Historical profiles remain in the imported
application for provenance but are rejected by this development runner.
"""
from __future__ import annotations

import json
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import AsyncIterator, Awaitable, Callable
from urllib.parse import urlsplit

from playwright.async_api import Browser, BrowserContext, Page

from src.crawler.state.focused_run import (
  FocusedRunRecorder,
  FocusedStateRecord,
  FocusedStateSpec,
  capture_focused_transition_trigger,
)


TASK_MANAGER_PROFILE_GLOBAL = "__ACCESSGRAPH_SEMANTIC_PROFILE__"
TASK_MANAGER_ACTIVE_SEEDS_GLOBAL = "__ACCESSGRAPH_ACTIVE_SEMANTIC_SEEDS__"
TASK_MANAGER_CLEAN_PROFILE = None
TASK_MANAGER_TM_SEM_101_PROFILE = "task-manager-tm-sem-101"
TASK_MANAGER_TM_SEM_101_SEED = "tm-sem-101"
TASK_MANAGER_TM_SEM_102_PROFILE = "task-manager-tm-sem-102"
TASK_MANAGER_TM_SEM_102_SEED = "tm-sem-102"
TASK_MANAGER_TM_SEM_010_PROFILE = "task-manager-tm-sem-010"
TASK_MANAGER_TM_SEM_010_SEED = "tm-sem-010"
TASK_MANAGER_TM_SEM_107_PROFILE = "task-manager-tm-sem-107"
TASK_MANAGER_TM_SEM_107_SEED = "tm-sem-107"
TASK_MANAGER_TM_SEM_109_PROFILE = "task-manager-tm-sem-109"
TASK_MANAGER_TM_SEM_109_SEED = "tm-sem-109"
TASK_MANAGER_TM_SEM_103_PROFILE = "task-manager-tm-sem-103"
TASK_MANAGER_TM_SEM_103_SEED = "tm-sem-103"
TASK_MANAGER_TM_SEM_112_PROFILE = "task-manager-tm-sem-112"
TASK_MANAGER_TM_SEM_112_SEED = "tm-sem-112"
TASK_MANAGER_TM_SEM_014_PROFILE = "task-manager-tm-sem-014"
TASK_MANAGER_TM_SEM_014_SEED = "tm-sem-014"
TASK_MANAGER_TM_SEM_113_PROFILE = "task-manager-tm-sem-113"
TASK_MANAGER_TM_SEM_113_SEED = "tm-sem-113"
TASK_MANAGER_TM_SEM_005_PROFILE = "task-manager-tm-sem-005"
TASK_MANAGER_TM_SEM_005_SEED = "tm-sem-005"
TASK_MANAGER_TM_SEM_104_PROFILE = "task-manager-tm-sem-104"
TASK_MANAGER_TM_SEM_104_SEED = "tm-sem-104"
TASK_MANAGER_TM_SEM_110_PROFILE = "task-manager-tm-sem-110"
TASK_MANAGER_TM_SEM_110_SEED = "tm-sem-110"
TASK_MANAGER_TM_SEM_111_PROFILE = "task-manager-tm-sem-111"
TASK_MANAGER_TM_SEM_111_SEED = "tm-sem-111"
TASK_MANAGER_TM_SEM_004_PROFILE = "task-manager-tm-sem-004"
TASK_MANAGER_TM_SEM_004_SEED = "tm-sem-004"
TASK_MANAGER_TM_SEM_006_PROFILE = "task-manager-tm-sem-006"
TASK_MANAGER_TM_SEM_006_SEED = "tm-sem-006"
TASK_MANAGER_TM_SEM_114_PROFILE = "task-manager-tm-sem-114"
TASK_MANAGER_TM_SEM_114_SEED = "tm-sem-114"
TASK_MANAGER_TM_SEM_015_PROFILE = "task-manager-tm-sem-015"
TASK_MANAGER_TM_SEM_015_SEED = "tm-sem-015"
TASK_MANAGER_TM_SEM_115_PROFILE = "task-manager-tm-sem-115"
TASK_MANAGER_TM_SEM_115_SEED = "tm-sem-115"
TASK_MANAGER_DEVELOPMENT_PROFILES = {
  TASK_MANAGER_TM_SEM_101_PROFILE: (TASK_MANAGER_TM_SEM_101_SEED,),
  TASK_MANAGER_TM_SEM_102_PROFILE: (TASK_MANAGER_TM_SEM_102_SEED,),
  TASK_MANAGER_TM_SEM_010_PROFILE: (TASK_MANAGER_TM_SEM_010_SEED,),
  TASK_MANAGER_TM_SEM_107_PROFILE: (TASK_MANAGER_TM_SEM_107_SEED,),
  TASK_MANAGER_TM_SEM_109_PROFILE: (TASK_MANAGER_TM_SEM_109_SEED,),
  TASK_MANAGER_TM_SEM_103_PROFILE: (TASK_MANAGER_TM_SEM_103_SEED,),
  TASK_MANAGER_TM_SEM_112_PROFILE: (TASK_MANAGER_TM_SEM_112_SEED,),
  TASK_MANAGER_TM_SEM_014_PROFILE: (TASK_MANAGER_TM_SEM_014_SEED,),
  TASK_MANAGER_TM_SEM_113_PROFILE: (TASK_MANAGER_TM_SEM_113_SEED,),
  TASK_MANAGER_TM_SEM_005_PROFILE: (TASK_MANAGER_TM_SEM_005_SEED,),
  TASK_MANAGER_TM_SEM_104_PROFILE: (TASK_MANAGER_TM_SEM_104_SEED,),
  TASK_MANAGER_TM_SEM_110_PROFILE: (TASK_MANAGER_TM_SEM_110_SEED,),
  TASK_MANAGER_TM_SEM_111_PROFILE: (TASK_MANAGER_TM_SEM_111_SEED,),
  TASK_MANAGER_TM_SEM_004_PROFILE: (TASK_MANAGER_TM_SEM_004_SEED,),
  TASK_MANAGER_TM_SEM_006_PROFILE: (TASK_MANAGER_TM_SEM_006_SEED,),
  TASK_MANAGER_TM_SEM_114_PROFILE: (TASK_MANAGER_TM_SEM_114_SEED,),
  TASK_MANAGER_TM_SEM_015_PROFILE: (TASK_MANAGER_TM_SEM_015_SEED,),
  TASK_MANAGER_TM_SEM_115_PROFILE: (TASK_MANAGER_TM_SEM_115_SEED,),
}
ACTION_TIMEOUT_MS = 10_000
VIEWPORT = {"width": 1280, "height": 900}
CANONICAL_CREATED_TASK_TITLE = "Draft benchmark note"

SOURCE_REPOSITORY = "D:/Thesis/master-thesis-andre-khoi-nguyen-do"
SOURCE_BRANCH = "feature/expanded-benchmark-production-setup"
SOURCE_REVISION = "fe901cc26586563bbd33ccbb2a7891144cb14675"
SOURCE_SUBTREE = "8b343c6e6efd0c7088372784598061ef840225f8"

DEFERRED_BENCHMARK_STATE_IDS = frozenset({"TM-S5", "TM-S8", "TM-S12"})


class TaskManagerRunnerError(RuntimeError):
  """Raised when the clean runner cannot establish a requested state."""


@dataclass(frozen=True)
class TaskManagerState:
  benchmark_state_id: str
  route: str
  focused_state_name: str
  action_path: tuple[str, ...]
  key_validated_selectors: tuple[str, ...]


@dataclass(frozen=True)
class TaskManagerRunSession:
  page: Page
  context: BrowserContext
  base_url: str
  profile: str | None
  requested_state: str
  state: TaskManagerState
  reached_route: str
  active_seed_ids: tuple[str, ...]


STATE_DEFINITIONS = {
  "all": TaskManagerState(
    "TM-S0", "/tasks", "tm_s0_all_tasks", ("reset to /tasks",),
    ('[data-testid="task-view-all"]', '[data-testid="task-list"]'),
  ),
  "active": TaskManagerState(
    "TM-S1", "/tasks/active", "tm_s1_active_filter",
    ("open /tasks", "activate Active filter"),
    ('[data-testid="task-view-active"]', '[data-testid="filter-active"]'),
  ),
  "completed": TaskManagerState(
    "TM-S2", "/tasks/completed", "tm_s2_completed_filter",
    ("open /tasks", "activate Completed filter"),
    ('[data-testid="task-view-completed"]', '[data-testid="filter-completed"]'),
  ),
  "create-dialog": TaskManagerState(
    "TM-S3", "/tasks", "tm_s3_create_dialog_open",
    ("open /tasks", "activate Create task"),
    ('[data-testid="create-task-dialog"]', '[data-testid="create-task-dialog-title-field"]'),
  ),
  "create-validation": TaskManagerState(
    "TM-S4", "/tasks", "tm_s4_create_validation",
    ("open Create task", "submit empty required title"),
    ('[data-testid="create-task-dialog"]', '[data-testid="create-task-dialog-title-error"]'),
  ),
  "create-success": TaskManagerState(
    "TM-S6", "/tasks", "tm_s6_create_success",
    ("open Create task", f"enter {CANONICAL_CREATED_TASK_TITLE}", "activate Save"),
    ('[data-testid="task-task-created-1"]', '[data-testid="status-region"]'),
  ),
  "edit-dialog": TaskManagerState(
    "TM-S7", "/tasks", "tm_s7_edit_dialog_open",
    ("open /tasks", "activate Edit for Review consent wording"),
    ('[data-testid="edit-task-dialog"]', '[data-testid="edit-task-dialog-save-disabled"]'),
  ),
  "completion-all": TaskManagerState(
    "TM-S9", "/tasks", "tm_s9_completion_all",
    ("open /tasks", "mark Prepare slide outline complete"),
    ('[data-testid="task-task-outline-slides"]', '[data-testid="status-region"]'),
  ),
  "active-before-completion": TaskManagerState(
    "TM-S10-PRE", "/tasks/active", "tm_s10_active_before_completion",
    ("open /tasks", "activate Active filter"),
    ('[data-testid="task-complete-task-outline-slides"]', '[data-testid="task-view-active"]'),
  ),
  "active-after-completion": TaskManagerState(
    "TM-S10", "/tasks/active", "tm_s10_active_completion_status",
    ("open Active tasks", "mark Prepare slide outline complete"),
    ('[data-testid="task-view-active"]', '[data-testid="status-region"]'),
  ),
  "delete-dialog": TaskManagerState(
    "TM-S11", "/tasks/completed", "tm_s11_delete_confirmation_open",
    ("open Completed tasks", "activate Delete for Archive crawl notes"),
    ('[data-testid="delete-task-dialog"]', '[data-testid="delete-task-dialog-confirm"]'),
  ),
  "completed-empty": TaskManagerState(
    "TM-S13", "/tasks/completed", "tm_s13_completed_empty_after_delete",
    ("open Completed tasks", "delete Archive crawl notes", "confirm delete"),
    ('[data-testid="empty-state"]', '[data-testid="empty-state-heading"]'),
  ),
  "cancel-return": TaskManagerState(
    "TM-S14", "/tasks", "tm_s14_create_cancel_return",
    ("open Create task", "activate Cancel"),
    ('[data-testid="task-view-all"]', '[data-testid="create-task-button"]'),
  ),
  "edit-dialog-evaluation": TaskManagerState(
    "TM-S15", "/tasks", "tm_s15_edit_dialog_open",
    ("open /tasks", "activate Edit for Review consent wording"),
    ('[data-testid="edit-task-dialog"]', '[data-testid="edit-task-dialog-title-field"]'),
  ),
  "delete-review-dialog-all": TaskManagerState(
    "TM-S16", "/tasks", "tm_s16_delete_review_dialog_all",
    ("open All tasks", "activate Delete for Review consent wording"),
    ('[data-testid="delete-task-dialog"]', '[data-testid="delete-task-dialog-title"]'),
  ),
  "delete-review-dialog-active": TaskManagerState(
    "TM-S17", "/tasks/active", "tm_s17_delete_review_dialog_active",
    ("open Active tasks", "activate Delete for Review consent wording"),
    ('[data-testid="delete-task-dialog"]', '[data-testid="delete-task-dialog-title"]'),
  ),
}
SUPPORTED_FUNCTIONAL_STATES = tuple(STATE_DEFINITIONS)


async def _expect_route(page: Page, route: str) -> None:
  actual = urlsplit(page.url).path
  if actual != route:
    raise AssertionError(f"Expected Task Manager route {route!r}, got {actual!r}")


async def _expect_text(page: Page, selector: str, expected: str) -> None:
  actual = (await page.locator(selector).inner_text()).strip()
  if actual != expected:
    raise AssertionError(f"Expected {selector} text {expected!r}, got {actual!r}")


async def _expect_count(page: Page, name: str, expected: int) -> None:
  await _expect_text(page, f'[data-testid="summary-{name}"]', str(expected))


async def _expect_focused(page: Page, selector: str) -> None:
  locator = page.locator(selector)
  await locator.wait_for(state="visible")
  await page.wait_for_function(
    "selector => document.activeElement === document.querySelector(selector)",
    arg=selector,
  )


async def _open_all(page: Page, base_url: str) -> None:
  await page.goto(f"{base_url.rstrip('/')}/tasks", wait_until="domcontentloaded")
  await page.locator('[data-testid="task-manager-app"]').wait_for(state="visible")
  await _expect_route(page, "/tasks")
  await _expect_text(page, "h1", "Task Manager")
  await _expect_text(page, "#task-view-heading", "All tasks")
  await _expect_count(page, "total", 3)
  await _expect_count(page, "active", 2)
  await _expect_count(page, "completed", 1)


async def reach_all(page: Page, base_url: str) -> None:
  await _open_all(page, base_url)


async def reach_active(page: Page, base_url: str) -> None:
  await _open_all(page, base_url)
  await page.locator('[data-testid="filter-active"]').click()
  await page.wait_for_url("**/tasks/active")
  await _expect_text(page, "#task-view-heading", "Active tasks")
  await _expect_text(page, '[data-testid="visible-task-count"]', "2 active tasks visible")


async def reach_completed(page: Page, base_url: str) -> None:
  await _open_all(page, base_url)
  await page.locator('[data-testid="filter-completed"]').click()
  await page.wait_for_url("**/tasks/completed")
  await _expect_text(page, "#task-view-heading", "Completed tasks")
  await _expect_text(page, '[data-testid="visible-task-count"]', "1 completed task visible")


async def reach_create_dialog(page: Page, base_url: str) -> None:
  await _open_all(page, base_url)
  await page.locator('[data-testid="create-task-button"]').click()
  await page.locator('[data-testid="create-task-dialog"]').wait_for(state="visible")
  await _expect_text(page, '[data-testid="create-task-dialog-title"]', "Create task")
  await _expect_focused(page, '[data-testid="create-task-dialog-title-field"]')


async def reach_create_validation(page: Page, base_url: str) -> None:
  await reach_create_dialog(page, base_url)
  await page.locator('[data-testid="create-task-dialog-save"]').click()
  error = page.locator('[data-testid="create-task-dialog-title-error"]')
  await error.wait_for(state="visible")
  if not (await error.inner_text()).strip():
    raise AssertionError("Expected the Create task title error to contain text")
  field_selector = '[data-testid="create-task-dialog-title-field"]'
  field = page.locator(field_selector)
  if await field.input_value() != "":
    raise AssertionError("Expected the invalid Create task title to remain empty")
  for attribute in ("aria-describedby", "aria-errormessage"):
    if await field.get_attribute(attribute) != "create-task-title-error":
      raise AssertionError(
        f"Expected the Create task title {attribute} association to remain intact"
      )
  if await field.get_attribute("aria-invalid") != "true":
    raise AssertionError("Expected the Create task title to be marked invalid")
  await _expect_focused(page, field_selector)


async def _assert_create_success(page: Page) -> None:
  await page.locator('[data-testid="create-task-dialog"]').wait_for(state="detached")
  await _expect_text(
    page,
    '[data-testid="task-title-task-created-1"]',
    CANONICAL_CREATED_TASK_TITLE,
  )
  await _expect_text(
    page,
    '[data-testid="status-region"]',
    f"{CANONICAL_CREATED_TASK_TITLE} created.",
  )
  await _expect_count(page, "total", 4)
  await _expect_count(page, "active", 3)


async def reach_create_success(page: Page, base_url: str) -> None:
  await reach_create_dialog(page, base_url)
  await page.locator('[data-testid="create-task-dialog-title-field"]').fill(
    CANONICAL_CREATED_TASK_TITLE
  )
  await page.locator('[data-testid="create-task-dialog-save"]').click()
  await _assert_create_success(page)


async def _assert_edit_dialog(page: Page) -> None:
  await page.locator('[data-testid="edit-task-dialog"]').wait_for(state="visible")
  title = page.locator('[data-testid="edit-task-dialog-title-field"]')
  if await title.input_value() != "Review consent wording":
    raise AssertionError("Edit dialog did not preserve the selected task title")
  if await title.is_editable():
    raise AssertionError("Edit dialog title field must remain read-only")
  if not await page.locator('[data-testid="edit-task-dialog-save-disabled"]').is_disabled():
    raise AssertionError("Edit dialog Save control must remain disabled")


async def reach_edit_dialog(page: Page, base_url: str) -> None:
  await _open_all(page, base_url)
  await page.locator('[data-testid="task-edit-task-review-copy"]').click()
  await _assert_edit_dialog(page)


async def reach_completion_all(page: Page, base_url: str) -> None:
  await _open_all(page, base_url)
  checkbox = page.locator('[data-testid="task-complete-task-outline-slides"]')
  await checkbox.check()
  if not await checkbox.is_checked():
    raise AssertionError("Prepare slide outline was not marked complete")
  await _expect_count(page, "active", 1)
  await _expect_count(page, "completed", 2)
  await _expect_text(page, '[data-testid="status-region"]', "Prepare slide outline marked complete.")


async def reach_active_before_completion(page: Page, base_url: str) -> None:
  await reach_active(page, base_url)


async def _assert_active_after_completion(page: Page) -> None:
  await page.locator('[data-testid="task-task-outline-slides"]').wait_for(state="detached")
  await _expect_text(page, '[data-testid="visible-task-count"]', "1 active task visible")
  await _expect_text(page, '[data-testid="status-region"]', "Prepare slide outline marked complete.")


async def reach_active_after_completion(page: Page, base_url: str) -> None:
  await reach_active(page, base_url)
  await page.locator('[data-testid="task-complete-task-outline-slides"]').click()
  await _assert_active_after_completion(page)


async def reach_delete_dialog(page: Page, base_url: str) -> None:
  await reach_completed(page, base_url)
  await page.locator('[data-testid="task-delete-task-archive-notes"]').click()
  await page.locator('[data-testid="delete-task-dialog"]').wait_for(state="visible")
  await _expect_text(
    page,
    '[data-testid="delete-task-dialog-title"]',
    "Delete Archive crawl notes?",
  )
  await _expect_focused(page, '[data-testid="delete-task-dialog-cancel"]')


async def _assert_delete_review_dialog(page: Page) -> None:
  seeds = await page.evaluate(f"window.{TASK_MANAGER_ACTIVE_SEEDS_GLOBAL} || []")
  expected_heading = (
    "Delete Prepare slide outline?" if TASK_MANAGER_TM_SEM_115_SEED in seeds
    else "Delete Review consent wording?"
  )
  await _expect_text(page, '[data-testid="delete-task-dialog-title"]', expected_heading)
  await _expect_text(page, '#delete-task-dialog-description', "This task will be removed from your task list.")
  await _expect_focused(page, '[data-testid="delete-task-dialog-cancel"]')


async def _open_delete_review_dialog(page: Page) -> None:
  await page.get_by_test_id("task-delete-task-review-copy").click()
  await _assert_delete_review_dialog(page)


async def reach_delete_review_dialog_all(page: Page, base_url: str) -> None:
  await reach_all(page, base_url)
  await _open_delete_review_dialog(page)


async def reach_delete_review_dialog_active(page: Page, base_url: str) -> None:
  await reach_active(page, base_url)
  await _open_delete_review_dialog(page)


async def _assert_completed_empty(page: Page) -> None:
  await page.locator('[data-testid="delete-task-dialog"]').wait_for(state="detached")
  active_seed_ids = tuple(await page.evaluate(
    f"window.{TASK_MANAGER_ACTIVE_SEEDS_GLOBAL} || []"
  ))
  expected_heading = (
    "No active tasks"
    if TASK_MANAGER_TM_SEM_005_SEED in active_seed_ids
    else "No completed tasks"
  )
  await _expect_text(page, '[data-testid="empty-state-heading"]', expected_heading)
  await _expect_text(page, '[data-testid="visible-task-count"]', "0 completed tasks visible")
  await _expect_text(page, '[data-testid="status-region"]', "Archive crawl notes deleted.")


async def reach_completed_empty(page: Page, base_url: str) -> None:
  await reach_delete_dialog(page, base_url)
  await page.locator('[data-testid="delete-task-dialog-confirm"]').click()
  await _assert_completed_empty(page)


async def reach_cancel_return(page: Page, base_url: str) -> None:
  await reach_create_dialog(page, base_url)
  await page.locator('[data-testid="create-task-dialog-cancel"]').click()
  await page.locator('[data-testid="create-task-dialog"]').wait_for(state="detached")
  await _expect_focused(page, '[data-testid="create-task-button"]')
  await _expect_count(page, "total", 3)


StateSetup = Callable[[Page, str], Awaitable[None]]
STATE_SETUP: dict[str, StateSetup] = {
  "all": reach_all,
  "active": reach_active,
  "completed": reach_completed,
  "create-dialog": reach_create_dialog,
  "create-validation": reach_create_validation,
  "create-success": reach_create_success,
  "edit-dialog": reach_edit_dialog,
  "completion-all": reach_completion_all,
  "active-before-completion": reach_active_before_completion,
  "active-after-completion": reach_active_after_completion,
  "delete-dialog": reach_delete_dialog,
  "completed-empty": reach_completed_empty,
  "cancel-return": reach_cancel_return,
  "edit-dialog-evaluation": reach_edit_dialog,
  "delete-review-dialog-all": reach_delete_review_dialog_all,
  "delete-review-dialog-active": reach_delete_review_dialog_active,
}


def _validate_state_inventory() -> None:
  if STATE_DEFINITIONS.keys() != STATE_SETUP.keys():
    raise TaskManagerRunnerError(
      "Task Manager state definitions and setup functions must define the same states"
    )
  for name, state in STATE_DEFINITIONS.items():
    if not state.benchmark_state_id or not state.route:
      raise TaskManagerRunnerError(f"Task Manager state {name!r} has incomplete identity")
    if state.benchmark_state_id in DEFERRED_BENCHMARK_STATE_IDS:
      raise TaskManagerRunnerError(f"Deferred state {state.benchmark_state_id} cannot be runnable")


_validate_state_inventory()


async def _assert_launch_contract(
  page: Page,
  profile: str | None,
  expected_seed_ids: tuple[str, ...],
) -> tuple[str, ...]:
  launch_contract = await page.evaluate(
    """(profileGlobal) => {
      const descriptor = Object.getOwnPropertyDescriptor(window, profileGlobal);
      return {
        value: window[profileGlobal] ?? null,
        locked: !!descriptor && descriptor.writable === false && descriptor.configurable === false,
      };
    }""",
    TASK_MANAGER_PROFILE_GLOBAL,
  )
  if launch_contract != {"value": profile, "locked": True}:
    raise AssertionError(f"Task Manager profile contract changed: {launch_contract!r}")

  active_seed_ids = tuple(await page.evaluate(
    "seedGlobal => [...(window[seedGlobal] ?? [])]",
    TASK_MANAGER_ACTIVE_SEEDS_GLOBAL,
  ))
  if active_seed_ids != expected_seed_ids:
    raise AssertionError(
      f"Task Manager profile {profile!r} activated {active_seed_ids!r}; "
      f"expected {expected_seed_ids!r}"
    )

  seeded_root_language = (
    TASK_MANAGER_TM_SEM_107_SEED in expected_seed_ids
    and urlsplit(page.url).path == "/tasks"
    and await page.get_by_role("dialog").count() == 0
  )
  expected_language = "fr" if seeded_root_language else "en"
  if await page.locator(f'html[lang="{expected_language}"]').count() != 1:
    raise AssertionError(
      f"Task Manager document language must be {expected_language!r} in this state"
    )
  priority_icons = page.locator('[data-testid^="task-priority-icon-"]')
  if TASK_MANAGER_TM_SEM_103_SEED in expected_seed_ids:
    expected_icon = page.locator(
      '[data-testid="task-priority-icon-task-outline-slides"]'
      '[alt="Shopping cart illustration"]'
    )
    if await priority_icons.count() != 1 or await expected_icon.count() != 1:
      raise AssertionError(
        "Task Manager priority-icon seed must render only the approved outline task image"
      )
  elif await priority_icons.count():
    raise AssertionError("Clean Task Manager unexpectedly rendered a seeded priority icon")
  if await page.locator('[data-testid="create-task-dialog-help"]').count():
    raise AssertionError("Clean Task Manager unexpectedly rendered seeded Spanish help")
  if await page.locator('[tabindex="1"]').count():
    raise AssertionError("Clean Task Manager unexpectedly rendered a positive tabindex")
  if await page.locator('.summary-counts[role]').count():
    raise AssertionError("Clean Task Manager summary unexpectedly has a seeded role")
  seeded_active_panel_name = (
    TASK_MANAGER_TM_SEM_109_SEED in expected_seed_ids
    and urlsplit(page.url).path == "/tasks/active"
    and await page.get_by_role("dialog").count() == 0
  )
  named_panels = page.locator('[data-testid^="task-view-"][aria-label]')
  if seeded_active_panel_name:
    if await named_panels.count() != 1 or await page.locator(
      '[data-testid="task-view-active"][aria-label="Completed tasks"]'
    ).count() != 1:
      raise AssertionError(
        "Task Manager active-panel seed must name only the Active tasks panel Completed tasks"
      )
  elif await named_panels.count():
    raise AssertionError("Clean Task Manager panel unexpectedly has a seeded aria-label")
  created_task = page.locator('[data-testid="task-task-created-1"]')
  seeded_all_panel_search = (
    TASK_MANAGER_TM_SEM_114_SEED in expected_seed_ids
    and urlsplit(page.url).path == "/tasks"
    and await page.get_by_role("dialog").count() == 0
    and await created_task.count() == 1
  )
  explicit_role_panels = page.locator('[data-testid^="task-view-"][role]')
  if seeded_all_panel_search:
    if await explicit_role_panels.count() != 1 or await page.locator(
      '[data-testid="task-view-all"][role="search"]'
    ).count() != 1:
      raise AssertionError(
        "Task Manager tm-sem-114 must expose only the created All tasks panel as search"
      )
  elif await explicit_role_panels.count():
    raise AssertionError("Task Manager panel unexpectedly has a seeded explicit role")
  expected_current_test_id = (
    "filter-completed"
    if TASK_MANAGER_TM_SEM_110_SEED in expected_seed_ids
    else {
      "/tasks": "filter-all",
      "/tasks/active": "filter-active",
      "/tasks/completed": "filter-completed",
    }.get(urlsplit(page.url).path)
  )
  if expected_current_test_id:
    current_links = page.locator('[data-testid^="filter-"][aria-current="page"]')
    if await current_links.count() != 1 or await current_links.first.get_attribute(
      "data-testid"
    ) != expected_current_test_id:
      raise AssertionError(
        "Task Manager filter navigation must expose exactly the expected current page"
      )
  edit_title_label = page.locator('[data-testid="edit-task-dialog-title-label"]')
  if await edit_title_label.count():
    expected_label = (
      "New task title"
      if TASK_MANAGER_TM_SEM_111_SEED in expected_seed_ids
      else "Task title"
    )
    if (await edit_title_label.inner_text()).strip() != expected_label:
      raise AssertionError(
        f"Task Manager Edit title label must be {expected_label!r} in this profile"
      )
  delete_confirm = page.locator('[data-testid="delete-task-dialog-confirm"]')
  if await delete_confirm.count():
    expected_delete_label = (
      "Save changes"
      if TASK_MANAGER_TM_SEM_015_SEED in expected_seed_ids
      else "Delete"
    )
    if (await delete_confirm.inner_text()).strip() != expected_delete_label:
      raise AssertionError(
        f"Task Manager Delete confirmation label must be {expected_delete_label!r}"
      )
    if TASK_MANAGER_TM_SEM_015_SEED in expected_seed_ids and await delete_confirm.get_attribute(
      "aria-label"
    ) is not None:
      raise AssertionError(
        "Task Manager tm-sem-015 must derive its accessible name from visible text"
      )
  seeded_create_success_title = (
    TASK_MANAGER_TM_SEM_004_SEED in expected_seed_ids
    and urlsplit(page.url).path == "/tasks"
    and await page.get_by_role("dialog").count() == 0
    and await created_task.count() == 1
  )
  if seeded_create_success_title and await page.title() != (
    "Completed tasks | Task Manager Benchmark"
  ):
    raise AssertionError(
      "Task Manager tm-sem-004 must change only the create-success document title"
    )
  seeded_completed_empty_title = (
    TASK_MANAGER_TM_SEM_006_SEED in expected_seed_ids
    and urlsplit(page.url).path == "/tasks/completed"
    and await page.get_by_role("dialog").count() == 0
    and await page.get_by_test_id("empty-state").count() == 1
    and await page.get_by_test_id("task-task-archive-notes").count() == 0
  )
  if seeded_completed_empty_title and await page.title() != (
    "Delete Archive crawl notes | Task Manager Benchmark"
  ):
    raise AssertionError(
      "Task Manager tm-sem-006 must change only the completed-empty document title"
    )
  return active_seed_ids


@asynccontextmanager
async def open_task_manager_run(
  browser: Browser,
  *,
  base_url: str,
  profile: str | None = TASK_MANAGER_CLEAN_PROFILE,
  target_state: str = "all",
) -> AsyncIterator[TaskManagerRunSession]:
  if profile is TASK_MANAGER_CLEAN_PROFILE:
    expected_seed_ids: tuple[str, ...] = ()
  elif isinstance(profile, str) and profile in TASK_MANAGER_DEVELOPMENT_PROFILES:
    expected_seed_ids = TASK_MANAGER_DEVELOPMENT_PROFILES[profile]
  else:
    raise TaskManagerRunnerError(
      f"Unsupported Task Manager development profile {profile!r}; expected null or "
      f"one of {', '.join(sorted(TASK_MANAGER_DEVELOPMENT_PROFILES))}"
    )
  if target_state not in STATE_SETUP:
    raise TaskManagerRunnerError(
      f"Unsupported Task Manager state {target_state!r}; expected one of "
      f"{', '.join(SUPPORTED_FUNCTIONAL_STATES)}"
    )

  context = await browser.new_context(viewport=VIEWPORT)
  try:
    await context.add_init_script(
      script=(
        "Object.defineProperty(window, "
        + json.dumps(TASK_MANAGER_PROFILE_GLOBAL)
        + f", {{value: {json.dumps(profile)}, writable: false, "
        "configurable: false, enumerable: true});"
      )
    )
    page = await context.new_page()
    page.set_default_timeout(ACTION_TIMEOUT_MS)
    page.set_default_navigation_timeout(ACTION_TIMEOUT_MS)
    page_errors: list[str] = []
    page.on("pageerror", lambda error: page_errors.append(str(error)))
    try:
      await STATE_SETUP[target_state](page, base_url)
      state = STATE_DEFINITIONS[target_state]
      await _expect_route(page, state.route)
      active_seed_ids = await _assert_launch_contract(page, profile, expected_seed_ids)
      if page_errors:
        raise AssertionError("; ".join(page_errors))
    except Exception as exc:
      raise TaskManagerRunnerError(
        f"Task Manager runner failed (profile={profile!r}, state={target_state!r}, "
        f"server_url={base_url!r}): {'; '.join(page_errors) or exc}"
      ) from exc
    yield TaskManagerRunSession(
      page=page,
      context=context,
      base_url=base_url.rstrip("/"),
      profile=profile,
      requested_state=target_state,
      state=state,
      reached_route=urlsplit(page.url).path,
      active_seed_ids=active_seed_ids,
    )
  finally:
    await context.close()


async def _active_test_id(page: Page) -> str | None:
  return await page.evaluate(
    """() => document.activeElement?.closest('[data-testid]')?.dataset.testid ?? null"""
  )


def _recorder(run_dir: Path, profile: str | None) -> FocusedRunRecorder:
  if profile is TASK_MANAGER_CLEAN_PROFILE:
    benchmark_name = "Task Manager Phase A clean acquisition"
    source_script = "extension/scripts/task_manager/capture_clean.py"
  else:
    benchmark_name = "Task Manager focused acquisition"
    source_script = "extension/scripts/task_manager/runner.py"
  return FocusedRunRecorder(
    run_dir=run_dir,
    app_name="task-manager",
    benchmark_name=benchmark_name,
    source_script=source_script,
  )


def _state_spec(
  state: TaskManagerState,
  *,
  active_test_id: str | None,
  parent: TaskManagerState | None = None,
  transition_text: str | None = None,
  transition_trigger: dict[str, object] | None = None,
  preceding_operations: list[dict[str, object]] | None = None,
) -> FocusedStateSpec:
  return FocusedStateSpec(
    benchmark_state_id=state.benchmark_state_id,
    focused_state_name=state.focused_state_name,
    action_path=list(state.action_path),
    key_validated_selectors=list(state.key_validated_selectors),
    active_test_id=active_test_id,
    parent_focused_state_name=parent.focused_state_name if parent else None,
    transition_text=transition_text,
    transition_trigger=transition_trigger or {},
    preceding_operations=preceding_operations or [],
  )


def _write_phase_a_metadata(
  run_dir: Path,
  *,
  requested_states: list[str],
  records: list[FocusedStateRecord],
  source_provenance: dict[str, object] | None = None,
) -> None:
  payload = {
    "schema_version": "1",
    "generated_at_utc": datetime.now(timezone.utc).isoformat(),
    "phase": "task-manager-phase-a-clean-acquisition",
    "source": source_provenance or {"status": "unbound-development-capture"},
    "historical_import": {
      "repository": SOURCE_REPOSITORY,
      "branch": SOURCE_BRANCH,
      "revision": SOURCE_REVISION,
      "subtree": SOURCE_SUBTREE,
    },
    "clean_launch": {
      "profile_global": TASK_MANAGER_PROFILE_GLOBAL,
      "profile_value": None,
      "profile_locked_before_application_initialization": True,
      "active_seed_ids": [],
    },
    "requested_states": requested_states,
    "captured_states": [record.as_dict() for record in records],
    "semantic_judgments_included": False,
  }
  (run_dir / "task_manager_phase_a.json").write_text(
    json.dumps(payload, ensure_ascii=False, indent=2),
    encoding="utf-8",
  )


def _write_acquisition_metadata(
  run_dir: Path,
  session: TaskManagerRunSession,
  *,
  requested_states: list[str],
  records: list[FocusedStateRecord],
  source_provenance: dict[str, object] | None = None,
) -> None:
  payload = {
    "schema_version": "1",
    "generated_at_utc": datetime.now(timezone.utc).isoformat(),
    "phase": "task-manager-development-benchmark-acquisition",
    "source": source_provenance or {"status": "unbound-development-capture"},
    "historical_import": {
      "repository": SOURCE_REPOSITORY,
      "branch": SOURCE_BRANCH,
      "revision": SOURCE_REVISION,
      "subtree": SOURCE_SUBTREE,
    },
    "launch": {
      "profile_global": TASK_MANAGER_PROFILE_GLOBAL,
      "profile_value": session.profile,
      "profile_locked_before_application_initialization": True,
      "active_seed_ids": list(session.active_seed_ids),
    },
    "requested_states": requested_states,
    "captured_states": [record.as_dict() for record in records],
    "semantic_judgments_included": False,
  }
  (run_dir / "task_manager_acquisition.json").write_text(
    json.dumps(payload, ensure_ascii=False, indent=2),
    encoding="utf-8",
  )
  if session.profile is TASK_MANAGER_CLEAN_PROFILE:
    _write_phase_a_metadata(
      run_dir,
      requested_states=requested_states,
      records=records,
      source_provenance=source_provenance,
    )


async def capture_task_manager_state(
  session: TaskManagerRunSession,
  run_dir: Path,
) -> dict[str, object]:
  recorder = _recorder(run_dir, session.profile)
  record = await recorder.capture_page_state(
    session.page,
    _state_spec(
      session.state,
      active_test_id=await _active_test_id(session.page),
    ),
  )
  manifest = recorder.write_run_artifacts()
  _write_acquisition_metadata(
    run_dir,
    session,
    requested_states=[session.requested_state],
    records=[record],
  )
  return manifest


async def capture_task_manager_transition(
  session: TaskManagerRunSession,
  run_dir: Path,
  *,
  destination_state: str,
  source_provenance: dict[str, object] | None = None,
) -> dict[str, object]:
  transition_key = (session.requested_state, destination_state)
  allowed = {
    ("create-validation", "create-success"),
    ("active-before-completion", "active-after-completion"),
    ("delete-dialog", "completed-empty"),
    ("all", "delete-review-dialog-all"),
    ("active", "delete-review-dialog-active"),
  }
  if transition_key not in allowed:
    raise TaskManagerRunnerError(
      f"Unsupported Task Manager transition {transition_key!r}; expected one of {sorted(allowed)!r}"
    )

  page = session.page
  incoming_review_delete = destination_state in {
    "delete-review-dialog-all", "delete-review-dialog-active",
  }
  if incoming_review_delete:
    # Both potential targets must still be active and present before the action.
    await _expect_count(page, "total", 3)
    await _expect_count(page, "active", 2)
    await _expect_count(page, "completed", 1)
    if await page.get_by_role("dialog").count():
      raise TaskManagerRunnerError("Incoming deletion capture requires a closed dialog")
    for task_id in ("task-review-copy", "task-outline-slides"):
      await page.get_by_test_id(f"task-delete-{task_id}").wait_for(state="visible")
      if await page.get_by_test_id(f"task-complete-{task_id}").is_checked():
        raise TaskManagerRunnerError("Both candidate tasks must be active before deletion")
  recorder = _recorder(run_dir, session.profile)
  source = await recorder.capture_page_state(
    session.page,
    _state_spec(
      session.state,
      active_test_id=await _active_test_id(session.page),
    ),
  )
  preceding_operations: list[dict[str, object]] = []
  if transition_key == ("create-validation", "create-success"):
    field_selector = '[data-testid="create-task-dialog-title-field"]'
    await page.locator(field_selector).fill(CANONICAL_CREATED_TASK_TITLE)
    preceding_operations.append({
      "type": "fill",
      "selector": field_selector,
      "data_testid": "create-task-dialog-title-field",
      "input_type": "text",
    })
    trigger_selector = '[data-testid="create-task-dialog-save"]'
    transition_text = f"enter {CANONICAL_CREATED_TASK_TITLE} and activate Save"
    destination_assertion = _assert_create_success
  elif transition_key == ("active-before-completion", "active-after-completion"):
    trigger_selector = '[data-testid="task-complete-task-outline-slides"]'
    transition_text = "mark Prepare slide outline complete"
    destination_assertion = _assert_active_after_completion
  elif incoming_review_delete:
    trigger_selector = '[data-testid="task-delete-task-review-copy"]'
    transition_text = "activate Delete for Review consent wording"
    destination_assertion = _assert_delete_review_dialog
  else:
    trigger_selector = '[data-testid="delete-task-dialog-confirm"]'
    transition_text = "confirm deletion of Archive crawl notes"
    destination_assertion = _assert_completed_empty

  trigger_target = page.locator(trigger_selector)
  trigger = await capture_focused_transition_trigger(
    trigger_target,
    action_type="click",
    selector=trigger_selector,
  )
  await trigger_target.click()
  await destination_assertion(page)
  destination = STATE_DEFINITIONS[destination_state]
  await _expect_route(page, destination.route)
  await _assert_launch_contract(page, session.profile, session.active_seed_ids)
  destination_record = await recorder.capture_page_state(
    page,
    _state_spec(
      destination,
      active_test_id=await _active_test_id(page),
      parent=session.state,
      transition_text=transition_text,
      transition_trigger=trigger,
      preceding_operations=preceding_operations,
    ),
  )
  manifest = recorder.write_run_artifacts()
  _write_acquisition_metadata(
    run_dir,
    session,
    requested_states=[session.requested_state, destination_state],
    records=[source, destination_record],
    source_provenance=source_provenance,
  )
  return manifest
