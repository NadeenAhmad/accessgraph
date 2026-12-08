from __future__ import annotations

import csv
import json
import shutil
from pathlib import Path

from extension.scripts.task_manager.runner import (
  TASK_MANAGER_TM_SEM_113_SEED,
  open_task_manager_run,
)
from extension.tests.task_manager.helpers import (
  CLEAN,
  PROFILE_113,
  acquire,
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


CASE = "tm-sem-113"
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
CONTRACT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/contracts/task-manager-review-pending/tm-sem-113.json"
)
MANIFEST_PATH = (
  REPOSITORY_ROOT / "extension/artifact_validation/task-manager-tm-sem-113-manifest.json"
)
COHORT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/cohorts/task-manager-tm-sem-113-review-pending.json"
)
TARGET_TEST_ID = "task-complete-task-outline-slides"


def test_tm_sem_113_registration_and_tracker_contract() -> None:
  variant = registry_variant(CASE)
  assert variant["profile"] == PROFILE_113
  assert variant["app"] == "task-manager"
  assert variant["expected_state"] == {
    "benchmark_state_ids": ["TM-S0"],
    "routes": ["/tasks"],
  }
  assert variant["mutation_targets"] == [{
    "subject": "taskManager.tasks.outlineSlidesCompletionCheckbox",
    "mutation_property": "accessibleName",
  }]

  tracker = REPOSITORY_ROOT / "extension/benchmarks/case-tracker-extension.csv"
  with tracker.open(encoding="utf-8-sig", newline="") as handle:
    rows = list(csv.DictReader(handle))
  target = [row for row in rows if row["case_id"] == CASE]
  historical = [row for row in rows if row["case_id"] == "fp-sem-009"]
  assert len(target) == len(historical) == 1
  assert target[0]["status"] == "implemented"
  assert target[0]["violation_type"] == "widget-label-purpose-mismatch"
  assert "fp-sem-009" in target[0]["notes"]
  assert historical[0]["status"] == "planned"
  assert CASE in historical[0]["notes"]


async def _inspect(run):
  page = run.page
  target = page.get_by_test_id(TARGET_TEST_ID)
  sibling = page.get_by_test_id("task-complete-task-review-copy")
  completed = page.get_by_test_id("task-complete-task-archive-notes")
  delete_button = page.get_by_test_id("task-delete-task-outline-slides")
  return {
    "state": run.state.benchmark_state_id,
    "route": run.reached_route,
    "seeds": run.active_seed_ids,
    "tag": await target.evaluate("element => element.tagName.toLowerCase()"),
    "type": await target.get_attribute("type"),
    "role": await target.get_attribute("role"),
    "name": await target.get_attribute("aria-label"),
    "checked": await target.is_checked(),
    "disabled": await target.is_disabled(),
    "sibling_name": await sibling.get_attribute("aria-label"),
    "completed_name": await completed.get_attribute("aria-label"),
    "delete_name": await delete_button.get_attribute("aria-label"),
    "task_title": (
      await page.get_by_test_id("task-title-task-outline-slides").inner_text()
    ).strip(),
    "task_count": await page.locator('[data-testid^="task-task-"]').count(),
  }


def test_tm_sem_113_browser_recovery_counterfactuals_and_artifact_isolation(
  task_manager_spa,
  task_manager_browser,
  tmp_path,
) -> None:
  artifact_root = tmp_path / CASE
  observed = {}
  for label, profile in (
    ("clean", CLEAN),
    ("seeded", PROFILE_113),
    ("clean-after-seeded", CLEAN),
  ):
    observed[label] = run_async(task_manager_browser, acquire(
      task_manager_browser,
      task_manager_spa.base_url,
      artifact_root / label,
      profile=profile,
      target_state="all",
      inspect=_inspect,
    ))

  shared = {
    "state": "TM-S0",
    "route": "/tasks",
    "tag": "input",
    "type": "checkbox",
    "role": None,
    "checked": False,
    "disabled": False,
    "sibling_name": "Mark Review consent wording complete",
    "completed_name": "Mark Archive crawl notes active",
    "delete_name": "Delete Prepare slide outline",
    "task_title": "Prepare slide outline",
    "task_count": 3,
  }
  clean = {
    **shared,
    "seeds": (),
    "name": "Mark Prepare slide outline complete",
  }
  assert observed["clean"] == clean
  assert observed["seeded"] == {
    **shared,
    "seeds": (TASK_MANAGER_TM_SEM_113_SEED,),
    "name": "Delete Prepare slide outline",
  }
  assert observed["clean-after-seeded"] == clean

  assert score(
    artifact_root / "clean",
    CASE,
    "clean",
    profile=PROFILE_113,
    candidate_type="widget-label-purpose-mismatch",
  ) == (0, 0)
  assert score(
    artifact_root / "seeded",
    CASE,
    "seeded",
    profile=PROFILE_113,
    candidate_type="widget-label-purpose-mismatch",
  ) == (1, 1)

  candidates = build_candidates(
    artifact_root / "seeded", "widget-label-purpose-mismatch"
  )
  widgets = [candidate["evidence"]["primary"]["widget"] for candidate in candidates]
  assert len(widgets) == 3
  target = [
    widget for widget in widgets
    if widget["accessible_name"] == "Delete Prepare slide outline"
  ]
  assert len(target) == 1
  assert target[0]["bucket"] == "form_controls"
  assert target[0]["tag"] == "input"
  assert target[0]["type"] == "checkbox"
  assert target[0]["role"] == "checkbox"
  assert target[0]["checked"] is False
  assert not any(
    widget["tag"] == "button"
    and widget["accessible_name"] == "Delete Prepare slide outline"
    for widget in widgets
  )

  counterfactuals = {
    "wrong-checkbox": lambda variant: variant["expected_evidence"].update(
      {"selector_hint": '[data-testid="task-complete-task-review-copy"]'}
    ),
    "wrong-type": lambda variant: variant["expected_evidence"]["attributes"]
      .update({"type": "radio"}),
    "wrong-role": lambda variant: variant["expected_evidence"]
      ["candidate_evidence"]["primary"]["widget"].update({"role": "button"}),
    "checked": lambda variant: variant["expected_evidence"]["attributes"]
      .update({"checked": True}),
    "wrong-name-source": lambda variant: variant["expected_evidence"]
      ["candidate_evidence"]["supporting"]["widget_label_purpose_context_v1"]
      ["labeling"].update({"aria_label": ""}),
    "wrong-task-context": lambda variant: variant["expected_evidence"]
      ["candidate_evidence"]["supporting"]["widget_label_purpose_context_v1"]
      ["local_context"].update({"section_heading": "Account settings"}),
    "genuine-delete-button": lambda variant: variant["expected_evidence"]
      ["candidate_evidence"]["primary"]["widget"].update({"tag": "button"}),
    "wrong-route": lambda variant: variant["expected_state"]
      .update({"routes": ["/tasks/completed"]}),
    "wrong-state": lambda variant: variant["expected_state"]
      .update({"benchmark_state_ids": ["TM-S2"]}),
  }
  for label, mutate in counterfactuals.items():
    assert score_counterfactual(
      artifact_root / "seeded",
      CASE,
      label,
      tmp_path,
      mutate,
      profile=PROFILE_113,
      candidate_type="widget-label-purpose-mismatch",
    ) == (0, 0)

  missing_context = artifact_root / "missing-task-context"
  shutil.copytree(artifact_root / "seeded", missing_context)
  context_path = missing_context / "states/state_0000/accessibility_context.json"
  context = json.loads(context_path.read_text(encoding="utf-8"))
  for bucket in ("form_controls", "focusables"):
    for item in context[bucket]:
      if TARGET_TEST_ID not in str(item.get("raw_html") or ""):
        continue
      item["context"]["section_heading"] = "Account settings"
      item["structure"]["nearest_landmark"]["accessible_name"] = "Account settings"
      item["structure"]["nearest_heading"]["text"] = "Account settings"
  context_path.write_text(json.dumps(context), encoding="utf-8")
  assert score(
    missing_context,
    CASE,
    "missing-task-context",
    profile=PROFILE_113,
    candidate_type="widget-label-purpose-mismatch",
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
  assert validate_case(
    artifact_root / "clean", artifact_root / "clean", contract
  )["overall_status"] == "FAIL"


def test_tm_sem_113_seeded_checkbox_completes_and_delete_button_stays_functional(
  task_manager_spa,
  task_manager_browser,
) -> None:
  _, browser = task_manager_browser

  async def exercise() -> None:
    async with open_task_manager_run(
      browser,
      base_url=task_manager_spa.base_url,
      profile=PROFILE_113,
      target_state="all",
    ) as run:
      page = run.page
      checkbox = page.get_by_test_id(TARGET_TEST_ID)
      assert not await checkbox.is_checked()
      await checkbox.check()
      assert await checkbox.is_checked()
      assert await checkbox.get_attribute("aria-label") == "Delete Prepare slide outline"
      assert await page.get_by_test_id("task-task-outline-slides").count() == 1
      assert (
        await page.get_by_test_id("status-region").inner_text()
      ).strip() == "Prepare slide outline marked complete."
      assert (await page.get_by_test_id("summary-active").inner_text()).strip() == "1"
      assert (await page.get_by_test_id("summary-completed").inner_text()).strip() == "2"

      delete_button = page.get_by_test_id("task-delete-task-outline-slides")
      assert await delete_button.get_attribute("aria-label") == "Delete Prepare slide outline"
      await delete_button.click()
      dialog = page.get_by_test_id("delete-task-dialog")
      await dialog.wait_for(state="visible")
      assert (
        await page.get_by_test_id("delete-task-dialog-title").inner_text()
      ).strip() == "Delete Prepare slide outline?"
      await page.get_by_test_id("delete-task-dialog-cancel").click()
      await dialog.wait_for(state="detached")
      assert await page.get_by_test_id("task-task-outline-slides").count() == 1

  run_async(task_manager_browser, exercise())
