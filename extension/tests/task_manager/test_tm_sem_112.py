from __future__ import annotations

import csv
import json
from pathlib import Path

from extension.scripts.task_manager.runner import (
  CANONICAL_CREATED_TASK_TITLE,
  TASK_MANAGER_TM_SEM_112_SEED,
  open_task_manager_run,
)
from extension.tests.task_manager.helpers import (
  CLEAN,
  PROFILE_112,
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


CASE = "tm-sem-112"
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
CONTRACT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/contracts/task-manager-review-pending/tm-sem-112.json"
)
MANIFEST_PATH = (
  REPOSITORY_ROOT / "extension/artifact_validation/task-manager-tm-sem-112-manifest.json"
)
COHORT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/cohorts/task-manager-tm-sem-112-review-pending.json"
)


def test_tm_sem_112_registration_and_tracker_contract() -> None:
  variant = registry_variant(CASE)
  assert variant["profile"] == PROFILE_112
  assert variant["app"] == "task-manager"
  assert variant["expected_state"] == {
    "benchmark_state_ids": ["TM-S4"],
    "routes": ["/tasks"],
  }
  expected = variant["expected_evidence"]["candidate_evidence"]
  assert expected["primary"]["form_control"] == {
    "tag": "input",
    "type": "text",
    "id": "create-task-title-field-create",
    "accessible_name": "Task title",
    "aria_invalid": "true",
    "aria_describedby": "create-task-title-error",
    "required": True,
    "invalid": True,
    "has_value": False,
  }
  assert expected["supporting"]["context"]["section_heading"] == "Create task"

  tracker = REPOSITORY_ROOT / "extension/benchmarks/case-tracker-extension.csv"
  with tracker.open(encoding="utf-8-sig", newline="") as handle:
    rows = [row for row in csv.DictReader(handle) if row["case_id"] == CASE]
  assert len(rows) == 1
  assert rows[0]["status"] == "implemented"
  assert rows[0]["violation_type"] == "error-message-mismatch"
  assert "bs-sem-146" in rows[0]["notes"]


async def _inspect(run):
  page = run.page
  field = page.get_by_test_id("create-task-dialog-title-field")
  error = page.get_by_test_id("create-task-dialog-title-error")
  return {
    "state": run.state.benchmark_state_id,
    "route": run.reached_route,
    "seeds": run.active_seed_ids,
    "dialog": (await page.get_by_test_id("create-task-dialog-title").inner_text()).strip(),
    "field_id": await field.get_attribute("id"),
    "field_type": await field.get_attribute("type"),
    "field_value": await field.input_value(),
    "field_name": await field.evaluate(
      "element => element.labels[0]?.innerText.trim() || ''"
    ),
    "aria_required": await field.get_attribute("aria-required"),
    "aria_invalid": await field.get_attribute("aria-invalid"),
    "aria_describedby": await field.get_attribute("aria-describedby"),
    "aria_errormessage": await field.get_attribute("aria-errormessage"),
    "error_id": await error.get_attribute("id"),
    "error": (await error.inner_text()).strip(),
    "focused": await field.evaluate("element => element === document.activeElement"),
    "save_text": (
      await page.get_by_test_id("create-task-dialog-save").inner_text()
    ).strip(),
    "priority": await page.get_by_test_id("create-task-dialog-priority-field").input_value(),
  }


def test_tm_sem_112_browser_recovery_counterfactuals_and_artifact_isolation(
  task_manager_spa,
  task_manager_browser,
  tmp_path,
) -> None:
  artifact_root = tmp_path / CASE
  observed = {}
  for label, profile in (
    ("clean", CLEAN),
    ("seeded", PROFILE_112),
    ("clean-after-seeded", CLEAN),
  ):
    observed[label] = run_async(task_manager_browser, acquire(
      task_manager_browser,
      task_manager_spa.base_url,
      artifact_root / label,
      profile=profile,
      inspect=_inspect,
    ))

  shared = {
    "state": "TM-S4",
    "route": "/tasks",
    "dialog": "Create task",
    "field_id": "create-task-title-field-create",
    "field_type": "text",
    "field_value": "",
    "field_name": "Task title",
    "aria_required": "true",
    "aria_invalid": "true",
    "aria_describedby": "create-task-title-error",
    "aria_errormessage": "create-task-title-error",
    "error_id": "create-task-title-error",
    "focused": True,
    "save_text": "Save",
    "priority": "Medium",
  }
  assert observed["clean"] == {
    **shared,
    "seeds": (),
    "error": "Enter a task title.",
  }
  assert observed["seeded"] == {
    **shared,
    "seeds": (TASK_MANAGER_TM_SEM_112_SEED,),
    "error": "Enter a valid email address.",
  }
  assert observed["clean-after-seeded"] == observed["clean"]

  assert score(
    artifact_root / "clean",
    CASE,
    "clean",
    profile=PROFILE_112,
    candidate_type="error-message-mismatch",
  ) == (0, 0)
  assert score(
    artifact_root / "seeded",
    CASE,
    "seeded",
    profile=PROFILE_112,
    candidate_type="error-message-mismatch",
  ) == (1, 1)

  candidates = build_candidates(
    artifact_root / "seeded",
    candidate_type="error-message-mismatch",
  )
  target = [
    item for item in candidates
    if item["evidence"]["primary"]["form_control"]["id"]
      == "create-task-title-field-create"
  ]
  assert len(target) == 1
  evidence = target[0]["evidence"]
  assert evidence["primary"]["error_message"] == {
    "element_id": evidence["primary"]["error_message"]["element_id"],
    "selector": "p#create-task-title-error",
    "text": "Enter a valid email address.",
    "relationship_type": "describes",
    "method": "aria-describedby",
  }
  context = evidence["supporting"]["error_message_context_v1"]
  assert context["control"]["value_state"] == "empty"
  assert context["control"]["invalid"] is True
  assert evidence["supporting"]["context"]["section_heading"] == "Create task"

  counterfactuals = {
    "wrong-field": lambda variant: variant["expected_evidence"]["candidate_evidence"]
      ["primary"]["form_control"].update({"id": "create-task-priority-field"}),
    "legitimate-message": lambda variant: variant["expected_evidence"]
      ["candidate_evidence"]["primary"]["error_message"]
      .update({"text": "Enter a task title."}),
    "unassociated-error": lambda variant: variant["expected_evidence"]
      ["candidate_evidence"]["supporting"]["error_message_context_v1"]
      ["associated_error_messages"][0].update({"selector": "p#unrelated-error"}),
    "wrong-dialog": lambda variant: variant["expected_evidence"]["candidate_evidence"]
      ["supporting"]["context"].update({"section_heading": "Edit task"}),
    "wrong-route": lambda variant: variant["expected_state"]
      .update({"routes": ["/tasks/active"]}),
    "wrong-state": lambda variant: variant["expected_state"]
      .update({"benchmark_state_ids": ["TM-S3"]}),
  }
  for label, mutate in counterfactuals.items():
    assert score_counterfactual(
      artifact_root / "seeded",
      CASE,
      label,
      tmp_path,
      mutate,
      profile=PROFILE_112,
      candidate_type="error-message-mismatch",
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

  substituted = validate_case(artifact_root / "clean", artifact_root / "clean", contract)
  assert substituted["overall_status"] == "FAIL"


def test_tm_sem_112_seeded_dialog_still_creates_a_task(
  task_manager_spa,
  task_manager_browser,
) -> None:
  _, browser = task_manager_browser

  async def exercise() -> None:
    async with open_task_manager_run(
      browser,
      base_url=task_manager_spa.base_url,
      profile=PROFILE_112,
      target_state="create-validation",
    ) as run:
      page = run.page
      field = page.get_by_test_id("create-task-dialog-title-field")
      await field.fill(CANONICAL_CREATED_TASK_TITLE)
      assert await page.get_by_test_id("create-task-dialog-title-error").count() == 0
      assert await field.get_attribute("aria-invalid") is None
      assert await field.get_attribute("aria-describedby") is None
      assert await field.get_attribute("aria-errormessage") is None
      await page.get_by_test_id("create-task-dialog-save").click()
      await page.get_by_test_id("create-task-dialog").wait_for(state="detached")
      assert await page.get_by_test_id("task-task-created-1").count() == 1
      status = (await page.get_by_test_id("status-region").inner_text()).strip()
      assert status == f"{CANONICAL_CREATED_TASK_TITLE} created."

  run_async(task_manager_browser, exercise())
