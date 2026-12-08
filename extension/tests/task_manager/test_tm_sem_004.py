from __future__ import annotations

import csv
import hashlib
import json
import shutil
from pathlib import Path

from extension.scripts.task_manager.runner import TASK_MANAGER_TM_SEM_004_SEED
from extension.tests.task_manager.helpers import (
  CLEAN,
  PROFILE_004,
  PROFILE_107,
  acquire,
  acquire_create_success_transition,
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


CASE = "tm-sem-004"
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
CONTRACT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/contracts/task-manager-review-pending/tm-sem-004.json"
)
MANIFEST_PATH = (
  REPOSITORY_ROOT / "extension/artifact_validation/task-manager-tm-sem-004-manifest.json"
)
COHORT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/cohorts/task-manager-tm-sem-004-review-pending.json"
)


def test_tm_sem_004_registration_tracker_and_artifact_status() -> None:
  variant = registry_variant(CASE)
  assert variant["profile"] == PROFILE_004
  assert variant["app"] == "task-manager"
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {
    "benchmark_state_ids": ["TM-S6"],
    "routes": ["/tasks"],
  }
  assert variant["mutation_targets"] == [{
    "subject": "taskManager.createSuccessPage",
    "mutation_property": "documentTitle",
  }]

  tracker = REPOSITORY_ROOT / "extension/benchmarks/case-tracker-extension.csv"
  with tracker.open(encoding="utf-8-sig", newline="") as handle:
    rows = [row for row in csv.DictReader(handle) if row["case_id"] == CASE]
  assert len(rows) == 1
  assert rows[0]["status"] == "implemented"
  assert rows[0]["violation_type"] == "page-title-not-descriptive"
  assert "TM-S6" in rows[0]["notes"]

  contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
  assert contract["draft_review"]["status"] == "review-pending"
  assert contract["effects"] == [{
    "seed_id": CASE,
    "subject_id": "taskManager.createSuccessPage",
    "property": "documentTitle",
    "value": "Completed tasks | Task Manager Benchmark",
  }]


async def _inspect(run):
  page = run.page
  created = page.get_by_test_id("task-title-task-created-1")
  return {
    "state": "TM-S6",
    "route": run.reached_route,
    "seeds": run.active_seed_ids,
    "title": await page.title(),
    "heading": (await page.locator("#task-view-heading").inner_text()).strip(),
    "created_task": (await created.inner_text()).strip()
      if await created.count() else None,
    "status": (await page.get_by_test_id("status-region").inner_text()).strip(),
    "total": (await page.get_by_test_id("summary-total").inner_text()).strip(),
    "active": (await page.get_by_test_id("summary-active").inner_text()).strip(),
    "current_filter": await page.locator(
      '[data-testid^="filter-"][aria-current="page"]'
    ).get_attribute("data-testid"),
    "dialog_count": await page.get_by_role("dialog").count(),
  }


def _sha256(path: Path) -> str:
  return hashlib.sha256(path.read_bytes()).hexdigest()


def _remove_heading(source: Path, destination: Path, text: str) -> None:
  shutil.copytree(source, destination)
  shutil.rmtree(destination / "candidates", ignore_errors=True)
  shutil.rmtree(destination / "scores", ignore_errors=True)
  context_path = destination / "states/state_0001/accessibility_context.json"
  context = json.loads(context_path.read_text(encoding="utf-8"))
  context["headings"] = [
    item for item in context.get("headings", []) if item.get("text") != text
  ]
  context_path.write_text(json.dumps(context), encoding="utf-8")


def test_tm_sem_004_browser_recovery_counterfactuals_and_artifact_isolation(
  task_manager_spa,
  task_manager_browser,
  tmp_path,
) -> None:
  artifact_root = tmp_path / CASE
  observed = {}
  for label, profile in (
    ("clean", CLEAN),
    ("seeded", PROFILE_004),
    ("clean-after-seeded", CLEAN),
  ):
    observed[label] = run_async(task_manager_browser, acquire_create_success_transition(
      task_manager_browser,
      task_manager_spa.base_url,
      artifact_root / label,
      profile=profile,
      inspect=_inspect,
    ))

  shared = {
    "state": "TM-S6",
    "route": "/tasks",
    "heading": "All tasks",
    "created_task": "Draft benchmark note",
    "status": "Draft benchmark note created.",
    "total": "4",
    "active": "3",
    "current_filter": "filter-all",
    "dialog_count": 0,
  }
  clean = {
    **shared,
    "seeds": (),
    "title": "All tasks | Task Manager Benchmark",
  }
  assert observed["clean"] == clean
  assert observed["seeded"] == {
    **shared,
    "seeds": (TASK_MANAGER_TM_SEM_004_SEED,),
    "title": "Completed tasks | Task Manager Benchmark",
  }
  assert observed["clean-after-seeded"] == clean

  sibling = run_async(task_manager_browser, acquire_create_success_transition(
    task_manager_browser,
    task_manager_spa.base_url,
    artifact_root / "tm-sem-107-profile",
    profile=PROFILE_107,
    inspect=_inspect,
  ))
  assert sibling["title"] == "All tasks | Task Manager Benchmark"
  assert sibling["created_task"] == "Draft benchmark note"

  direct_all = run_async(task_manager_browser, acquire(
    task_manager_browser,
    task_manager_spa.base_url,
    artifact_root / "direct-all",
    profile=PROFILE_004,
    target_state="all",
    inspect=lambda run: run.page.title(),
  ))
  assert direct_all == "All tasks | Task Manager Benchmark"

  genuine_completed = run_async(task_manager_browser, acquire(
    task_manager_browser,
    task_manager_spa.base_url,
    artifact_root / "genuine-completed",
    profile=CLEAN,
    target_state="completed",
    inspect=lambda run: run.page.title(),
  ))
  assert genuine_completed == "Completed tasks | Task Manager Benchmark"

  for label, expected in (("clean", (0, 0)), ("seeded", (1, 1))):
    assert score(
      artifact_root / label, CASE, label,
      profile=PROFILE_004, candidate_type="page-title-not-descriptive",
    ) == expected
  for label in ("direct-all", "genuine-completed"):
    assert score(
      artifact_root / label, CASE, label,
      profile=PROFILE_004, candidate_type="page-title-not-descriptive",
    ) == (0, 0)

  candidates = build_candidates(
    artifact_root / "seeded", "page-title-not-descriptive"
  )
  target = [item for item in candidates if item["state_id"] == "state_0001"]
  assert len(target) == 1
  assert target[0]["evidence"]["primary"]["page"] == {
    "url": f"{task_manager_spa.base_url}/tasks",
    "title": "Completed tasks | Task Manager Benchmark",
    "document_lang": "en",
    "html_lang": "en",
  }
  supporting = target[0]["evidence"]["supporting"]
  assert supporting["route"] == "/tasks"
  assert {item["text"] for item in supporting["headings"]} >= {
    "Task Manager", "All tasks", "Draft benchmark note",
  }
  assert any(
    item["text"] == "Create task" and item["accessible_name"] == "Create task"
    for item in supporting["buttons"]
  )

  counterfactuals = {
    "wrong-title": lambda variant: variant["expected_evidence"]["attributes"]
      .update({"title": "All tasks | Task Manager Benchmark"}),
    "wrong-route": lambda variant: variant["expected_state"]
      .update({"routes": ["/tasks/completed"]}),
    "wrong-state": lambda variant: variant["expected_state"]
      .update({"benchmark_state_ids": ["TM-S2"]}),
    "wrong-heading": lambda variant: variant["expected_evidence"]
      ["candidate_evidence"]["supporting"].update({
        "headings": [{"level": 2, "text": "Completed tasks"}],
      }),
    "wrong-created-task": lambda variant: variant["expected_evidence"]
      ["candidate_evidence"]["supporting"].update({
        "headings": [{"level": 3, "text": "Missing benchmark task"}],
      }),
  }
  for label, mutate in counterfactuals.items():
    assert score_counterfactual(
      artifact_root / "seeded", CASE, label, tmp_path, mutate,
      profile=PROFILE_004, candidate_type="page-title-not-descriptive",
    ) == (0, 0)

  for label, heading in (
    ("missing-all-heading", "All tasks"),
    ("missing-created-task", "Draft benchmark note"),
  ):
    counterfactual = artifact_root / label
    _remove_heading(artifact_root / "seeded", counterfactual, heading)
    assert score(
      counterfactual, CASE, label,
      profile=PROFILE_004, candidate_type="page-title-not-descriptive",
    ) == (0, 0)

  contract = contract_from_dict(json.loads(CONTRACT_PATH.read_text(encoding="utf-8")))
  report = validate_case(artifact_root / "clean", artifact_root / "seeded", contract)
  assert report["overall_status"] == "PASS"
  assert report["capture_identity"]["status"] == "PASS"
  assert report["dom_isolation_result"]["status"] == "PASS"
  assert report["ax_isolation_result"]["status"] == "PASS"
  assert report["unexpected_differences"] == []
  assert _sha256(
    artifact_root / "clean/states/state_0001/screenshot.png"
  ) == _sha256(artifact_root / "seeded/states/state_0001/screenshot.png")

  expected = load_expected_case_ids(COHORT_PATH)
  batch = validate_manifest(MANIFEST_PATH, tmp_path, expected)
  assert batch["case_count"] == 1
  assert batch["cases"] == {CASE: "PASS"}
  assert validate_case(
    artifact_root / "clean", artifact_root / "clean", contract
  )["overall_status"] == "FAIL"


def test_tm_sem_004_is_state_local_and_preserves_navigation(
  task_manager_spa,
  task_manager_browser,
) -> None:
  _, browser = task_manager_browser

  async def exercise() -> None:
    from extension.scripts.task_manager.runner import open_task_manager_run

    async with open_task_manager_run(
      browser,
      base_url=task_manager_spa.base_url,
      profile=PROFILE_004,
      target_state="create-success",
    ) as run:
      page = run.page
      assert await page.title() == "Completed tasks | Task Manager Benchmark"
      await page.get_by_test_id("filter-active").click()
      await page.wait_for_url("**/tasks/active")
      assert await page.title() == "Active tasks | Task Manager Benchmark"
      await page.get_by_test_id("filter-completed").click()
      await page.wait_for_url("**/tasks/completed")
      assert await page.title() == "Completed tasks | Task Manager Benchmark"
      await page.get_by_test_id("filter-all").click()
      await page.wait_for_url("**/tasks")
      assert await page.title() == "Completed tasks | Task Manager Benchmark"
      assert await page.get_by_test_id("task-task-created-1").count() == 1

  run_async(task_manager_browser, exercise())
