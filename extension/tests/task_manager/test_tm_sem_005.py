from __future__ import annotations

import csv
import json
from pathlib import Path

from extension.scripts.task_manager.runner import (
  TASK_MANAGER_TM_SEM_005_SEED,
  capture_task_manager_state,
  open_task_manager_run,
)
from extension.tests.task_manager.helpers import (
  CLEAN,
  PROFILE_005,
  PROFILE_010,
  acquire_completed_empty_transition,
  build_candidates,
  registry_variant,
  run_async,
  score,
  score_counterfactual,
)
from extension.tools.artifact_isolation import contract_from_dict, validate_case
from extension.tools.validate_artifact_contracts import (
  load_expected_case_ids,
  validate_manifest,
)


CASE = "tm-sem-005"
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
CONTRACT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/contracts/task-manager-review-pending/tm-sem-005.json"
)
MANIFEST_PATH = (
  REPOSITORY_ROOT / "extension/artifact_validation/task-manager-tm-sem-005-manifest.json"
)
COHORT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/cohorts/task-manager-tm-sem-005-review-pending.json"
)


def test_tm_sem_005_registration_and_historical_provenance() -> None:
  variant = registry_variant(CASE)
  assert variant["profile"] == PROFILE_005
  assert variant["app"] == "task-manager"
  assert variant["candidate_type"] == "heading-not-descriptive"
  assert variant["expected_state"] == {
    "benchmark_state_ids": ["TM-S13"],
    "routes": ["/tasks/completed"],
  }
  assert variant["mutation_targets"] == [{
    "subject": "taskManager.completed.emptyHeading",
    "mutation_property": "textContent",
  }]

  tracker = REPOSITORY_ROOT / "extension/benchmarks/case-tracker-extension.csv"
  with tracker.open(encoding="utf-8-sig", newline="") as handle:
    rows = [row for row in csv.DictReader(handle) if row["case_id"] == CASE]
  assert len(rows) == 1
  assert rows[0]["status"] == "implemented"
  assert rows[0]["violation_type"] == "heading-not-descriptive"
  assert "ambiguous-heading" in rows[0]["notes"]
  assert "tm-sem-005-completed-empty-heading-active-tasks" in rows[0]["notes"]


async def _inspect_completed_empty(run):
  page = run.page
  return {
    "route": await page.evaluate("location.pathname"),
    "seeds": run.active_seed_ids,
    "title": await page.title(),
    "view_heading": (
      await page.locator("#task-view-heading").inner_text()
    ).strip(),
    "empty_heading": (
      await page.get_by_test_id("empty-state-heading").inner_text()
    ).strip(),
    "empty_heading_tag": await page.get_by_test_id(
      "empty-state-heading"
    ).evaluate("element => element.tagName.toLowerCase()"),
    "empty_description": (
      await page.get_by_test_id("empty-state").locator("p").inner_text()
    ).strip(),
    "visible_count": (
      await page.get_by_test_id("visible-task-count").inner_text()
    ).strip(),
    "completed_current": await page.get_by_test_id(
      "filter-completed"
    ).get_attribute("aria-current"),
    "active_current": await page.get_by_test_id("filter-active").get_attribute(
      "aria-current"
    ),
    "task_count": await page.locator('[data-testid^="task-task-"]').count(),
    "dialog_count": await page.get_by_role("dialog").count(),
  }


def _assert_delete_transition(run_dir: Path) -> None:
  transitions = json.loads((run_dir / "transitions.json").read_text(encoding="utf-8"))
  assert len(transitions) == 1
  assert transitions[0]["from"] == "state_0000"
  assert transitions[0]["to"] == "state_0001"
  assert transitions[0]["action"]["primary_trigger"]["data_testid"] == (
    "delete-task-dialog-confirm"
  )
  source = json.loads(
    (run_dir / "states/state_0000/metadata.json").read_text(encoding="utf-8")
  )
  destination = json.loads(
    (run_dir / "states/state_0001/metadata.json").read_text(encoding="utf-8")
  )
  assert source["focused_acquisition"]["benchmark_state_id"] == "TM-S11"
  assert destination["focused_acquisition"]["benchmark_state_id"] == "TM-S13"
  assert source["route"] == destination["route"] == "/tasks/completed"


async def _acquire_genuine_active_empty(browser_fixture, base_url: str, run_dir: Path):
  _, browser = browser_fixture
  async with open_task_manager_run(
    browser,
    base_url=base_url,
    profile=PROFILE_005,
    target_state="active",
  ) as run:
    page = run.page
    for task_id in ("task-outline-slides", "task-review-copy"):
      checkbox = page.get_by_test_id(f"task-complete-{task_id}")
      await checkbox.click()
      await page.get_by_test_id(f"task-{task_id}").wait_for(state="detached")
    assert (
      await page.get_by_test_id("empty-state-heading").inner_text()
    ).strip() == "No active tasks"
    assert await page.get_by_test_id("filter-active").get_attribute(
      "aria-current"
    ) == "page"
    await capture_task_manager_state(run, run_dir)


def test_tm_sem_005_browser_recovery_counterfactuals_and_artifact_isolation(
  task_manager_spa,
  task_manager_browser,
  tmp_path,
) -> None:
  artifact_root = tmp_path / CASE
  observed = {}
  for label, profile in (
    ("clean", CLEAN),
    ("seeded", PROFILE_005),
    ("clean-after-seeded", CLEAN),
  ):
    observed[label] = run_async(
      task_manager_browser,
      acquire_completed_empty_transition(
        task_manager_browser,
        task_manager_spa.base_url,
        artifact_root / label,
        profile=profile,
        inspect=_inspect_completed_empty,
      ),
    )

  shared = {
    "route": "/tasks/completed",
    "title": "Completed tasks | Task Manager Benchmark",
    "view_heading": "Completed tasks",
    "empty_heading_tag": "h3",
    "empty_description": (
      "Completed tasks will appear here after they are marked done."
    ),
    "visible_count": "0 completed tasks visible",
    "completed_current": "page",
    "active_current": None,
    "task_count": 0,
    "dialog_count": 0,
  }
  clean = {**shared, "seeds": (), "empty_heading": "No completed tasks"}
  assert observed["clean"] == clean
  assert observed["seeded"] == {
    **shared,
    "seeds": (TASK_MANAGER_TM_SEM_005_SEED,),
    "empty_heading": "No active tasks",
  }
  assert observed["clean-after-seeded"] == clean
  for label in ("clean", "seeded", "clean-after-seeded"):
    _assert_delete_transition(artifact_root / label)

  sibling = run_async(
    task_manager_browser,
    acquire_completed_empty_transition(
      task_manager_browser,
      task_manager_spa.base_url,
      artifact_root / "tm-sem-010-profile",
      profile=PROFILE_010,
      inspect=_inspect_completed_empty,
    ),
  )
  assert sibling["empty_heading"] == "No completed tasks"

  assert score(
    artifact_root / "clean",
    CASE,
    "clean",
    profile=PROFILE_005,
    candidate_type="heading-not-descriptive",
  ) == (0, 0)
  assert score(
    artifact_root / "seeded",
    CASE,
    "seeded",
    profile=PROFILE_005,
    candidate_type="heading-not-descriptive",
  ) == (1, 1)

  candidates = build_candidates(
    artifact_root / "seeded", "heading-not-descriptive"
  )
  targets = [
    candidate for candidate in candidates
    if candidate["evidence"]["primary"]["heading"]["text"] == "No active tasks"
  ]
  assert len(targets) == 1
  target = targets[0]
  heading = target["evidence"]["primary"]["heading"]
  supporting = target["evidence"]["supporting"]
  assert target["state_id"] == "state_0001"
  assert heading["tag"] == "h3"
  assert heading["level"] == 3
  assert supporting["context"]["section_heading"] == "Completed tasks"
  assert supporting["structure"]["nearest_landmark"]["accessible_name"] == (
    "Completed tasks"
  )
  current = supporting["state_current_navigation_v1"]["items"]
  assert len(current) == 1
  assert current[0]["text"] == "Completed"
  assert current[0]["href"] == "/tasks/completed"
  assert current[0]["aria_current"] == "page"
  assert current[0]["navigation_landmark"]["accessible_name"] == "Task filters"
  assert supporting["heading_scoped_content"]["text_excerpt"] == (
    "Completed tasks 0 completed tasks visible Create task No active tasks "
    "Completed tasks will appear here after they are marked done."
  )

  counterfactuals = {
    "wrong-heading-identity": lambda variant: variant["expected_evidence"].update(
      {"selector_hint": '[data-testid="dialog-heading"]'}
    ),
    "wrong-level": lambda variant: variant["expected_evidence"]["attributes"].update(
      {"level": 2}
    ),
    "wrong-filter-context": lambda variant: variant["expected_evidence"]
      ["candidate_evidence"]["supporting"]["context"].update(
        {"section_heading": "Active tasks"}
      ),
    "completed-not-current": lambda variant: variant["expected_evidence"]
      ["candidate_evidence"]["supporting"]["state_current_navigation_v1"]
      ["items"][0].update({"aria_current": ""}),
    "completed-list-not-empty": lambda variant: variant["expected_evidence"]
      ["candidate_evidence"]["supporting"]["heading_scoped_content"].update({
        "text_excerpt": (
          "Completed tasks 1 completed task visible Create task No active tasks "
          "Archive crawl notes Completed"
        )
      }),
    "missing-empty-description": lambda variant: variant["expected_evidence"]
      ["candidate_evidence"]["supporting"]["heading_scoped_content"].update(
        {"text_excerpt": "Completed tasks 0 completed tasks visible No active tasks"}
      ),
    "wrong-route": lambda variant: variant["expected_state"].update(
      {"routes": ["/tasks/active"]}
    ),
    "wrong-state": lambda variant: variant["expected_state"].update(
      {"benchmark_state_ids": ["TM-S1"]}
    ),
  }
  for label, mutate in counterfactuals.items():
    assert score_counterfactual(
      artifact_root / "seeded",
      CASE,
      label,
      tmp_path,
      mutate,
      profile=PROFILE_005,
      candidate_type="heading-not-descriptive",
    ) == (0, 0)

  active_empty = artifact_root / "genuine-active-empty"
  run_async(
    task_manager_browser,
    _acquire_genuine_active_empty(
      task_manager_browser,
      task_manager_spa.base_url,
      active_empty,
    ),
  )
  assert score(
    active_empty,
    CASE,
    "genuine-active-empty",
    profile=PROFILE_005,
    candidate_type="heading-not-descriptive",
  ) == (0, 0)

  contract = contract_from_dict(json.loads(CONTRACT_PATH.read_text(encoding="utf-8")))
  report = validate_case(artifact_root / "clean", artifact_root / "seeded", contract)
  assert report["overall_status"] == "PASS"
  assert report["capture_identity"]["status"] == "PASS"
  assert report["dom_isolation_result"]["status"] == "PASS"
  assert report["ax_isolation_result"]["status"] == "PASS"
  assert report["unexpected_differences"] == []

  expected = load_expected_case_ids(COHORT_PATH)
  batch = validate_manifest(MANIFEST_PATH, tmp_path, expected)
  assert batch["case_count"] == 1
  assert batch["cases"] == {CASE: "PASS"}


def test_tm_sem_005_seeded_workflow_and_historical_profile_use_generic_effect(
  task_manager_spa,
  task_manager_browser,
) -> None:
  _, browser = task_manager_browser

  async def exercise_development_profile() -> None:
    async with open_task_manager_run(
      browser,
      base_url=task_manager_spa.base_url,
      profile=PROFILE_005,
      target_state="delete-dialog",
    ) as run:
      page = run.page
      await page.get_by_test_id("delete-task-dialog-confirm").click()
      assert (
        await page.get_by_test_id("empty-state-heading").inner_text()
      ).strip() == "No active tasks"
      await page.get_by_test_id("filter-all").click()
      await page.wait_for_url("**/tasks")
      checkbox = page.get_by_test_id("task-complete-task-outline-slides")
      await checkbox.check()
      assert await checkbox.is_checked()
      assert (
        await page.get_by_test_id("status-region").inner_text()
      ).strip() == "Prepare slide outline marked complete."

  async def exercise_historical_profile() -> None:
    context = await browser.new_context()
    try:
      await context.add_init_script(
        """Object.defineProperty(
          window,
          '__ACCESSGRAPH_SEMANTIC_PROFILE__',
          {
            value: 'task-manager-semantic-eval-v1',
            writable: false,
            configurable: false
          }
        )""",
      )
      page = await context.new_page()
      await page.goto(f"{task_manager_spa.base_url}/tasks/completed")
      await page.get_by_test_id("task-delete-task-archive-notes").click()
      await page.get_by_test_id("delete-task-dialog-confirm").click()
      assert (
        await page.get_by_test_id("empty-state-heading").inner_text()
      ).strip() == "No active tasks"
      active = await page.evaluate("window.__ACCESSGRAPH_ACTIVE_SEMANTIC_SEEDS__")
      assert "tm-sem-005-completed-empty-heading-active-tasks" in active
    finally:
      await context.close()

  run_async(task_manager_browser, exercise_development_profile())
  run_async(task_manager_browser, exercise_historical_profile())
