from __future__ import annotations

import csv
import json
import shutil
from pathlib import Path

from extension.scripts.task_manager.runner import (
  TASK_MANAGER_TM_SEM_111_SEED,
  capture_task_manager_state,
  open_task_manager_run,
)
from extension.tests.task_manager.helpers import (
  CLEAN,
  PROFILE_104,
  PROFILE_111,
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


CASE = "tm-sem-111"
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
CONTRACT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/contracts/task-manager-review-pending/tm-sem-111.json"
)
MANIFEST_PATH = (
  REPOSITORY_ROOT / "extension/artifact_validation/task-manager-tm-sem-111-manifest.json"
)
COHORT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/cohorts/task-manager-tm-sem-111-review-pending.json"
)


def test_tm_sem_111_registration_tracker_and_artifact_status() -> None:
  variant = registry_variant(CASE)
  assert variant["profile"] == PROFILE_111
  assert variant["app"] == "task-manager"
  assert variant["expected_state"] == {
    "benchmark_state_ids": ["TM-S7"],
    "routes": ["/tasks"],
  }
  assert variant["mutation_targets"] == [{
    "subject": "taskManager.editDialog.titleFieldLabel",
    "mutation_property": "labelText",
  }]

  tracker = REPOSITORY_ROOT / "extension/benchmarks/case-tracker-extension.csv"
  with tracker.open(encoding="utf-8-sig", newline="") as handle:
    rows = [row for row in csv.DictReader(handle) if row["case_id"] == CASE]
  assert len(rows) == 1
  assert rows[0]["status"] == "implemented"
  assert rows[0]["violation_type"] == "form-label-mismatch"
  assert "TM-S7" in rows[0]["notes"]

  contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
  assert contract["draft_review"]["status"] == "review-pending"
  assert contract["effects"] == [{
    "seed_id": CASE,
    "subject_id": "taskManager.editDialog.titleFieldLabel",
    "property": "labelText",
    "value": "New task title",
  }]


async def _inspect_edit_dialog(run):
  page = run.page
  title_field = page.get_by_test_id("edit-task-dialog-title-field")
  title_label = page.get_by_test_id("edit-task-dialog-title-label")
  return {
    "state": run.state.benchmark_state_id,
    "route": run.reached_route,
    "seeds": run.active_seed_ids,
    "heading": (
      await page.get_by_test_id("edit-task-dialog-title").inner_text()
    ).strip(),
    "description": (
      await page.locator(
        "#edit-task-dialog-description-task-review-copy"
      ).inner_text()
    ).strip(),
    "label": (await title_label.inner_text()).strip(),
    "label_tag": await title_label.evaluate("element => element.tagName.toLowerCase()"),
    "field_id": await title_field.get_attribute("id"),
    "field_type": await title_field.get_attribute("type"),
    "field_value": await title_field.input_value(),
    "field_readonly": await title_field.get_attribute("readonly"),
    "field_editable": await title_field.is_editable(),
    "named_textbox_count": await page.get_by_role(
      "textbox", name=(await title_label.inner_text()).strip(), exact=True
    ).count(),
    "priority_value": await page.get_by_test_id(
      "edit-task-dialog-priority-field"
    ).input_value(),
    "save_disabled": await page.get_by_test_id(
      "edit-task-dialog-save-disabled"
    ).is_disabled(),
    "task_count": await page.locator('[data-testid^="task-task-"]').count(),
    "create_dialog_count": await page.get_by_test_id("create-task-dialog").count(),
  }


async def _acquire_genuine_create(browser_fixture, base_url: str, run_dir: Path):
  _, browser = browser_fixture
  async with open_task_manager_run(
    browser,
    base_url=base_url,
    profile=PROFILE_111,
    target_state="create-dialog",
  ) as run:
    page = run.page
    field = page.get_by_test_id("create-task-dialog-title-field")
    assert (
      await page.get_by_test_id("create-task-dialog-title-label").inner_text()
    ).strip() == "Task title"
    assert await field.input_value() == ""
    assert await field.is_editable()
    assert await page.get_by_test_id("edit-task-dialog").count() == 0
    await capture_task_manager_state(run, run_dir)


def _score_evidence_counterfactual(
  source: Path,
  destination: Path,
  label: str,
  mutate,
) -> tuple[int, int]:
  shutil.copytree(source, destination)
  context_path = destination / "states/state_0000/accessibility_context.json"
  context = json.loads(context_path.read_text(encoding="utf-8"))
  mutate(context)
  context_path.write_text(json.dumps(context), encoding="utf-8")
  return score(
    destination,
    CASE,
    label,
    profile=PROFILE_111,
    candidate_type="form-label-mismatch",
  )


def test_tm_sem_111_browser_recovery_counterfactuals_and_artifact_isolation(
  task_manager_spa,
  task_manager_browser,
  tmp_path,
) -> None:
  artifact_root = tmp_path / CASE
  observed = {}
  for label, profile in (
    ("clean", CLEAN),
    ("seeded", PROFILE_111),
    ("clean-after-seeded", CLEAN),
  ):
    observed[label] = run_async(task_manager_browser, acquire(
      task_manager_browser,
      task_manager_spa.base_url,
      artifact_root / label,
      profile=profile,
      target_state="edit-dialog",
      inspect=_inspect_edit_dialog,
    ))

  shared = {
    "state": "TM-S7",
    "route": "/tasks",
    "heading": "Edit Review consent wording",
    "description": "Task selected: Review consent wording.",
    "label_tag": "span",
    "field_id": "edit-task-title-field-task-review-copy",
    "field_type": "text",
    "field_value": "Review consent wording",
    "field_readonly": "",
    "field_editable": False,
    "named_textbox_count": 1,
    "priority_value": "Medium",
    "save_disabled": True,
    "task_count": 3,
    "create_dialog_count": 0,
  }
  clean = {**shared, "seeds": (), "label": "Task title"}
  assert observed["clean"] == clean
  assert observed["seeded"] == {
    **shared,
    "seeds": (TASK_MANAGER_TM_SEM_111_SEED,),
    "label": "New task title",
  }
  assert observed["clean-after-seeded"] == clean

  sibling = run_async(task_manager_browser, acquire(
    task_manager_browser,
    task_manager_spa.base_url,
    artifact_root / "tm-sem-104-profile",
    profile=PROFILE_104,
    target_state="edit-dialog",
    inspect=_inspect_edit_dialog,
  ))
  assert sibling["heading"] == "Create task"
  assert sibling["label"] == "Task title"
  assert sibling["field_value"] == "Review consent wording"

  assert score(
    artifact_root / "clean", CASE, "clean",
    profile=PROFILE_111, candidate_type="form-label-mismatch",
  ) == (0, 0)
  assert score(
    artifact_root / "seeded", CASE, "seeded",
    profile=PROFILE_111, candidate_type="form-label-mismatch",
  ) == (1, 1)

  candidates = build_candidates(
    artifact_root / "seeded", "form-label-mismatch"
  )
  targets = [
    candidate for candidate in candidates
    if candidate["evidence"]["primary"]["form_control"]["id"]
      == "edit-task-title-field-task-review-copy"
  ]
  assert len(targets) == 1
  target = targets[0]
  control = target["evidence"]["primary"]["form_control"]
  supporting = target["evidence"]["supporting"]
  context = supporting["form_label_context_v1"]
  assert control["accessible_name"] == control["label"] == "New task title"
  assert control["readonly"] is True
  assert control["has_value"] is True
  assert "value" not in control
  assert context["control"]["readonly"] is True
  assert context["control"]["value_state"] == "filled"
  assert context["labeling"]["label_sources"][0]["method"] == "for"
  assert supporting["parent_form"]["accessible_name"] == (
    "Task selected: Review consent wording. New task title Priority Cancel Save"
  )
  assert supporting["structure"]["nearest_heading"]["text"] == (
    "Edit Review consent wording"
  )

  counterfactuals = {
    "wrong-control": lambda variant: variant["expected_evidence"]
      ["candidate_evidence"]["primary"]["form_control"].update({
        "id": "edit-task-priority-field-task-review-copy",
      }),
    "wrong-label-association": lambda variant: variant["expected_evidence"]
      ["candidate_evidence"]["supporting"]["form_label_context_v1"]
      ["labeling"]["label_sources"][0].update({"method": "aria-labelledby"}),
    "missing-existing-task": lambda variant: variant["expected_evidence"]
      ["candidate_evidence"]["supporting"]["parent_form"].update({
        "accessible_name": "New task title Priority Cancel Save",
      }),
    "editable-field": lambda variant: variant["expected_evidence"]
      ["candidate_evidence"]["primary"]["form_control"].update({
        "readonly": False,
      }),
    "wrong-route": lambda variant: variant["expected_state"].update({
      "routes": ["/tasks/active"],
    }),
    "wrong-state": lambda variant: variant["expected_state"].update({
      "benchmark_state_ids": ["TM-S3"],
    }),
  }
  for label, mutate in counterfactuals.items():
    assert score_counterfactual(
      artifact_root / "seeded",
      CASE,
      label,
      tmp_path,
      mutate,
      profile=PROFILE_111,
      candidate_type="form-label-mismatch",
    ) == (0, 0)

  def make_field_editable(accessibility_context):
    control = next(
      item for item in accessibility_context["form_controls"]
      if item.get("id") == "edit-task-title-field-task-review-copy"
    )
    control["readonly"] = False
    control["raw_html"] = str(control.get("raw_html") or "").replace(
      ' readonly=""', ""
    )

  assert _score_evidence_counterfactual(
    artifact_root / "seeded",
    artifact_root / "editable-existing-title",
    "editable-existing-title",
    make_field_editable,
  ) == (0, 0)

  def remove_label_relationship(accessibility_context):
    accessibility_context["relationships"] = [
      relationship for relationship in accessibility_context["relationships"]
      if not (
        relationship.get("type") == "labels"
        and relationship.get("to_element_id") == next(
          item["element_id"] for item in accessibility_context["form_controls"]
          if item.get("id") == "edit-task-title-field-task-review-copy"
        )
      )
    ]

  assert _score_evidence_counterfactual(
    artifact_root / "seeded",
    artifact_root / "missing-label-association",
    "missing-label-association",
    remove_label_relationship,
  ) == (0, 0)

  genuine_create = artifact_root / "genuine-create"
  run_async(task_manager_browser, _acquire_genuine_create(
    task_manager_browser,
    task_manager_spa.base_url,
    genuine_create,
  ))
  assert score(
    genuine_create,
    CASE,
    "genuine-create",
    profile=PROFILE_111,
    candidate_type="form-label-mismatch",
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


def test_tm_sem_111_preserves_inspection_and_create_workflows(
  task_manager_spa,
  task_manager_browser,
) -> None:
  _, browser = task_manager_browser

  async def exercise() -> None:
    async with open_task_manager_run(
      browser,
      base_url=task_manager_spa.base_url,
      profile=PROFILE_111,
      target_state="edit-dialog",
    ) as run:
      page = run.page
      assert await page.locator('[data-testid^="task-task-"]').count() == 3
      field = page.get_by_test_id("edit-task-dialog-title-field")
      assert await field.input_value() == "Review consent wording"
      assert await field.is_editable() is False
      assert await page.get_by_test_id("edit-task-dialog-save-disabled").is_disabled()
      await page.get_by_test_id("edit-task-dialog-cancel").click()
      await page.get_by_test_id("edit-task-dialog").wait_for(state="detached")
      assert await page.locator('[data-testid^="task-task-"]').count() == 3

      await page.get_by_test_id("create-task-button").click()
      assert (
        await page.get_by_test_id("create-task-dialog-title-label").inner_text()
      ).strip() == "Task title"
      assert await page.get_by_test_id("create-task-dialog-title-field").is_editable()
      assert await page.get_by_test_id("create-task-dialog-title-field").input_value() == ""

  run_async(task_manager_browser, exercise())
