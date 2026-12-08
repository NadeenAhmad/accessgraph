from __future__ import annotations

import csv
import json
import shutil
from pathlib import Path

from extension.scripts.task_manager.runner import (
  TASK_MANAGER_TM_SEM_104_SEED,
  capture_task_manager_state,
  open_task_manager_run,
)
from extension.tests.task_manager.helpers import (
  CLEAN,
  PROFILE_005,
  PROFILE_104,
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


CASE = "tm-sem-104"
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
CONTRACT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/contracts/task-manager-review-pending/tm-sem-104.json"
)
MANIFEST_PATH = (
  REPOSITORY_ROOT / "extension/artifact_validation/task-manager-tm-sem-104-manifest.json"
)
COHORT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/cohorts/task-manager-tm-sem-104-review-pending.json"
)


def test_tm_sem_104_registration_and_historical_provenance() -> None:
  variant = registry_variant(CASE)
  assert variant["profile"] == PROFILE_104
  assert variant["app"] == "task-manager"
  assert variant["candidate_type"] == "heading-not-descriptive"
  assert variant["expected_state"] == {
    "benchmark_state_ids": ["TM-S7"],
    "routes": ["/tasks"],
  }
  assert variant["mutation_targets"] == [{
    "subject": "taskManager.editDialog.heading",
    "mutation_property": "textContent",
  }]

  tracker = REPOSITORY_ROOT / "extension/benchmarks/case-tracker-extension.csv"
  with tracker.open(encoding="utf-8-sig", newline="") as handle:
    rows = [row for row in csv.DictReader(handle) if row["case_id"] == CASE]
  assert len(rows) == 1
  assert rows[0]["status"] == "implemented"
  assert rows[0]["violation_type"] == "heading-not-descriptive"
  assert "tm-sem-104-edit-dialog-heading-create-task" in rows[0]["notes"]


async def _inspect_edit_dialog(run):
  page = run.page
  dialog = page.get_by_test_id("edit-task-dialog")
  heading = page.get_by_test_id("edit-task-dialog-title")
  title_field = page.get_by_test_id("edit-task-dialog-title-field")
  priority_field = page.get_by_test_id("edit-task-dialog-priority-field")
  return {
    "state": run.state.benchmark_state_id,
    "route": run.reached_route,
    "seeds": run.active_seed_ids,
    "document_title": await page.title(),
    "heading": (await heading.inner_text()).strip(),
    "heading_tag": await heading.evaluate("element => element.tagName.toLowerCase()"),
    "heading_id": await heading.get_attribute("id"),
    "dialog_labelledby": await dialog.get_attribute("aria-labelledby"),
    "dialog_describedby": await dialog.get_attribute("aria-describedby"),
    "description": (
      await page.locator("#edit-task-dialog-description-task-review-copy").inner_text()
    ).strip(),
    "title_value": await title_field.input_value(),
    "title_read_only": await title_field.get_attribute("readonly"),
    "priority_value": await priority_field.input_value(),
    "priority_read_only": await priority_field.get_attribute("readonly"),
    "save_disabled": await page.get_by_test_id(
      "edit-task-dialog-save-disabled"
    ).is_disabled(),
    "dialog_name_count": await page.get_by_role(
      "dialog", name=(await heading.inner_text()).strip(), exact=True
    ).count(),
    "task_count": await page.locator('[data-testid^="task-task-"]').count(),
    "create_dialog_count": await page.get_by_test_id("create-task-dialog").count(),
  }


async def _acquire_genuine_create(browser_fixture, base_url: str, run_dir: Path):
  _, browser = browser_fixture
  async with open_task_manager_run(
    browser,
    base_url=base_url,
    profile=PROFILE_104,
    target_state="create-dialog",
  ) as run:
    page = run.page
    assert (
      await page.get_by_test_id("create-task-dialog-title").inner_text()
    ).strip() == "Create task"
    assert await page.get_by_test_id("create-task-dialog-title-field").input_value() == ""
    assert await page.get_by_test_id("edit-task-dialog").count() == 0
    await capture_task_manager_state(run, run_dir)


def _score_missing_evidence(
  source: Path,
  destination: Path,
  label: str,
  mutate,
) -> tuple[int, int]:
  shutil.copytree(source, destination)
  context_path = destination / "states/state_0000/accessibility_context.json"
  context = json.loads(context_path.read_text(encoding="utf-8"))
  heading = next(
    item for item in context["headings"]
    if item.get("selector") == "h2#edit-task-dialog-title-task-review-copy"
  )
  mutate(heading["heading_scope"])
  context_path.write_text(json.dumps(context), encoding="utf-8")
  return score(
    destination,
    CASE,
    label,
    profile=PROFILE_104,
    candidate_type="heading-not-descriptive",
  )


def test_tm_sem_104_browser_recovery_counterfactuals_and_artifact_isolation(
  task_manager_spa,
  task_manager_browser,
  tmp_path,
) -> None:
  artifact_root = tmp_path / CASE
  observed = {}
  for label, profile in (
    ("clean", CLEAN),
    ("seeded", PROFILE_104),
    ("clean-after-seeded", CLEAN),
  ):
    observed[label] = run_async(
      task_manager_browser,
      acquire(
        task_manager_browser,
        task_manager_spa.base_url,
        artifact_root / label,
        profile=profile,
        target_state="edit-dialog",
        inspect=_inspect_edit_dialog,
      ),
    )

  shared = {
    "state": "TM-S7",
    "route": "/tasks",
    "document_title": "All tasks | Task Manager Benchmark",
    "heading_tag": "h2",
    "heading_id": "edit-task-dialog-title-task-review-copy",
    "dialog_labelledby": "edit-task-dialog-title-task-review-copy",
    "dialog_describedby": "edit-task-dialog-description-task-review-copy",
    "description": "Task selected: Review consent wording.",
    "title_value": "Review consent wording",
    "title_read_only": "",
    "priority_value": "Medium",
    "priority_read_only": "",
    "save_disabled": True,
    "dialog_name_count": 1,
    "task_count": 3,
    "create_dialog_count": 0,
  }
  clean = {**shared, "seeds": (), "heading": "Edit Review consent wording"}
  assert observed["clean"] == clean
  assert observed["seeded"] == {
    **shared,
    "seeds": (TASK_MANAGER_TM_SEM_104_SEED,),
    "heading": "Create task",
  }
  assert observed["clean-after-seeded"] == clean

  sibling = run_async(
    task_manager_browser,
    acquire(
      task_manager_browser,
      task_manager_spa.base_url,
      artifact_root / "tm-sem-005-profile",
      profile=PROFILE_005,
      target_state="edit-dialog",
      inspect=_inspect_edit_dialog,
    ),
  )
  assert sibling["heading"] == "Edit Review consent wording"
  assert sibling["description"] == shared["description"]

  assert score(
    artifact_root / "clean",
    CASE,
    "clean",
    profile=PROFILE_104,
    candidate_type="heading-not-descriptive",
  ) == (0, 0)
  assert score(
    artifact_root / "seeded",
    CASE,
    "seeded",
    profile=PROFILE_104,
    candidate_type="heading-not-descriptive",
  ) == (1, 1)

  candidates = build_candidates(
    artifact_root / "seeded", "heading-not-descriptive"
  )
  targets = [
    candidate for candidate in candidates
    if candidate["evidence"]["primary"]["heading"]["selector"]
      == "h2#edit-task-dialog-title-task-review-copy"
  ]
  assert len(targets) == 1
  target = targets[0]
  heading = target["evidence"]["primary"]["heading"]
  supporting = target["evidence"]["supporting"]
  assert target["state_id"] == "state_0000"
  assert heading["text"] == heading["accessible_name"] == "Create task"
  assert heading["tag"] == "h2"
  assert heading["level"] == 2
  assert supporting["heading_scope"]["text_excerpt"] == (
    "Task selected: Review consent wording. Task title Task title text "
    "Priority Priority text Cancel Save"
  )
  assert supporting["heading_scope"]["content_counts"] == {
    "paragraphs": 1,
    "list_items": 0,
    "buttons": 2,
    "links": 0,
    "form_controls": 2,
    "labels": 2,
    "legends": 0,
    "figcaptions": 0,
    "blockquotes": 0,
    "cards": 0,
    "other_text_blocks": 0,
    "sampled_items": 7,
    "omitted_items": 0,
  }
  current = supporting["state_current_navigation_v1"]["items"]
  assert len(current) == 1
  assert current[0]["text"] == "All"
  assert current[0]["href"] == "/tasks"
  assert current[0]["aria_current"] == "page"

  counterfactuals = {
    "wrong-heading-identity": lambda variant: variant["expected_evidence"].update(
      {"selector_hint": "h2#create-task-dialog-title-create"}
    ),
    "wrong-level": lambda variant: variant["expected_evidence"]["attributes"].update(
      {"level": 1}
    ),
    "wrong-description": lambda variant: variant["expected_evidence"]
      ["candidate_evidence"]["supporting"]["heading_scope"].update({
        "text_excerpt": (
          "Task details for a new active item. Task title Task title text "
          "Priority Priority text Cancel Save"
        )
      }),
    "empty-create-field": lambda variant: variant["expected_evidence"]
      ["candidate_evidence"]["supporting"]["heading_scope"]["sampled_items"][2].update(
        {"selector": "input#create-task-title-field-create"}
      ),
    "missing-save-action": lambda variant: variant["expected_evidence"]
      ["candidate_evidence"]["supporting"]["heading_scope"]["content_counts"].update(
        {"buttons": 1}
      ),
    "wrong-route": lambda variant: variant["expected_state"].update(
      {"routes": ["/tasks/active"]}
    ),
    "wrong-state": lambda variant: variant["expected_state"].update(
      {"benchmark_state_ids": ["TM-S3"]}
    ),
  }
  for label, mutate in counterfactuals.items():
    assert score_counterfactual(
      artifact_root / "seeded",
      CASE,
      label,
      tmp_path,
      mutate,
      profile=PROFILE_104,
      candidate_type="heading-not-descriptive",
    ) == (0, 0)

  def remove_existing_task_description(scope):
    scope["sampled_items"] = [
      item for item in scope["sampled_items"]
      if item.get("kind") != "paragraph"
    ]
    scope["text_excerpt"] = "Task title Task title text Priority Priority text Cancel Save"
    scope["content_counts"]["paragraphs"] = 0
    scope["content_counts"]["sampled_items"] = 6

  assert _score_missing_evidence(
    artifact_root / "seeded",
    artifact_root / "missing-existing-task-context",
    "missing-existing-task-context",
    remove_existing_task_description,
  ) == (0, 0)

  genuine_create = artifact_root / "genuine-create"
  run_async(
    task_manager_browser,
    _acquire_genuine_create(
      task_manager_browser,
      task_manager_spa.base_url,
      genuine_create,
    ),
  )
  assert score(
    genuine_create,
    CASE,
    "genuine-create",
    profile=PROFILE_104,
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


def test_tm_sem_104_edit_and_create_workflows_remain_separate(
  task_manager_spa,
  task_manager_browser,
) -> None:
  _, browser = task_manager_browser

  async def exercise() -> None:
    async with open_task_manager_run(
      browser,
      base_url=task_manager_spa.base_url,
      profile=PROFILE_104,
      target_state="edit-dialog",
    ) as run:
      page = run.page
      assert await page.locator('[data-testid^="task-task-"]').count() == 3
      assert await page.get_by_test_id("edit-task-dialog-title-field").input_value() == (
        "Review consent wording"
      )
      assert await page.get_by_test_id("edit-task-dialog-title-field").is_editable() is False
      assert await page.get_by_test_id("edit-task-dialog-save-disabled").is_disabled()
      await page.get_by_test_id("edit-task-dialog-cancel").click()
      await page.get_by_test_id("edit-task-dialog").wait_for(state="detached")
      assert await page.locator('[data-testid^="task-task-"]').count() == 3
      assert await page.get_by_test_id("task-task-review-copy").count() == 1

      await page.get_by_test_id("create-task-button").click()
      assert (
        await page.get_by_test_id("create-task-dialog-title").inner_text()
      ).strip() == "Create task"
      assert await page.get_by_test_id("create-task-dialog-title-field").is_editable()

  run_async(task_manager_browser, exercise())
