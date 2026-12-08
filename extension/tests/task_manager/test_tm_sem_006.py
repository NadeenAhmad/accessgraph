from __future__ import annotations

import csv
import hashlib
import json
import shutil
from pathlib import Path

from extension.scripts.task_manager.runner import (
  TASK_MANAGER_TM_SEM_006_SEED,
  open_task_manager_run,
)
from extension.tests.task_manager.helpers import (
  CLEAN,
  PROFILE_004,
  PROFILE_005,
  PROFILE_006,
  acquire,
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


CASE = "tm-sem-006"
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
CONTRACT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/contracts/task-manager-review-pending/tm-sem-006.json"
)
MANIFEST_PATH = (
  REPOSITORY_ROOT / "extension/artifact_validation/task-manager-tm-sem-006-manifest.json"
)
COHORT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/cohorts/task-manager-tm-sem-006-review-pending.json"
)
SEEDED_TITLE = "Delete Archive crawl notes | Task Manager Benchmark"
CLEAN_TITLE = "Completed tasks | Task Manager Benchmark"


def test_tm_sem_006_registration_tracker_and_artifact_status() -> None:
  variant = registry_variant(CASE)
  assert variant["profile"] == PROFILE_006
  assert variant["app"] == "task-manager"
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {
    "benchmark_state_ids": ["TM-S13"],
    "routes": ["/tasks/completed"],
  }
  assert variant["mutation_targets"] == [{
    "subject": "taskManager.completed.emptyPage",
    "mutation_property": "documentTitle",
  }]

  tracker = REPOSITORY_ROOT / "extension/benchmarks/case-tracker-extension.csv"
  with tracker.open(encoding="utf-8-sig", newline="") as handle:
    rows = [row for row in csv.DictReader(handle) if row["case_id"] == CASE]
  assert len(rows) == 1
  assert rows[0]["status"] == "implemented"
  assert rows[0]["violation_type"] == "page-title-not-descriptive"
  assert "TM-S13" in rows[0]["notes"]

  contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
  assert contract["draft_review"]["status"] == "review-pending"
  assert contract["effects"] == [{
    "seed_id": CASE,
    "subject_id": "taskManager.completed.emptyPage",
    "property": "documentTitle",
    "value": SEEDED_TITLE,
  }]


async def _inspect_completed_empty(run):
  page = run.page
  return {
    "state": "TM-S13",
    "route": await page.evaluate("location.pathname"),
    "seeds": run.active_seed_ids,
    "title": await page.title(),
    "view_heading": (
      await page.locator("#task-view-heading").inner_text()
    ).strip(),
    "empty_heading": (
      await page.get_by_test_id("empty-state-heading").inner_text()
    ).strip(),
    "empty_description": (
      await page.get_by_test_id("empty-state").locator("p").inner_text()
    ).strip(),
    "status": (await page.get_by_test_id("status-region").inner_text()).strip(),
    "total": (await page.get_by_test_id("summary-total").inner_text()).strip(),
    "active": (await page.get_by_test_id("summary-active").inner_text()).strip(),
    "completed": (
      await page.get_by_test_id("summary-completed").inner_text()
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


def _sha256(path: Path) -> str:
  return hashlib.sha256(path.read_bytes()).hexdigest()


def _copy_without_heading(source: Path, destination: Path, text: str) -> None:
  shutil.copytree(source, destination)
  shutil.rmtree(destination / "candidates", ignore_errors=True)
  shutil.rmtree(destination / "scores", ignore_errors=True)
  context_path = destination / "states/state_0001/accessibility_context.json"
  context = json.loads(context_path.read_text(encoding="utf-8"))
  context["headings"] = [
    item for item in context.get("headings", []) if item.get("text") != text
  ]
  context_path.write_text(json.dumps(context), encoding="utf-8")


def _copy_without_completed_landmark(source: Path, destination: Path) -> None:
  shutil.copytree(source, destination)
  shutil.rmtree(destination / "candidates", ignore_errors=True)
  shutil.rmtree(destination / "scores", ignore_errors=True)
  context_path = destination / "states/state_0001/accessibility_context.json"
  context = json.loads(context_path.read_text(encoding="utf-8"))
  context["landmarks"] = [
    item for item in context.get("landmarks", [])
    if not (
      item.get("tag") == "section"
      and item.get("accessible_name") == "Completed tasks"
    )
  ]
  context_path.write_text(json.dumps(context), encoding="utf-8")


def _copy_with_superficial_title(source: Path, destination: Path) -> None:
  shutil.copytree(source, destination)
  shutil.rmtree(destination / "candidates", ignore_errors=True)
  shutil.rmtree(destination / "scores", ignore_errors=True)
  context_path = destination / "states/state_0000/accessibility_context.json"
  context = json.loads(context_path.read_text(encoding="utf-8"))
  context["page"]["title"] = SEEDED_TITLE
  context_path.write_text(json.dumps(context), encoding="utf-8")


def test_tm_sem_006_browser_recovery_counterfactuals_and_artifact_isolation(
  task_manager_spa,
  task_manager_browser,
  tmp_path,
) -> None:
  artifact_root = tmp_path / CASE
  observed = {}
  for label, profile in (
    ("clean", CLEAN),
    ("seeded", PROFILE_006),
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
    "state": "TM-S13",
    "route": "/tasks/completed",
    "view_heading": "Completed tasks",
    "empty_heading": "No completed tasks",
    "empty_description": (
      "Completed tasks will appear here after they are marked done."
    ),
    "status": "Archive crawl notes deleted.",
    "total": "2",
    "active": "2",
    "completed": "0",
    "visible_count": "0 completed tasks visible",
    "completed_current": "page",
    "active_current": None,
    "task_count": 0,
    "dialog_count": 0,
  }
  clean = {**shared, "seeds": (), "title": CLEAN_TITLE}
  assert observed["clean"] == clean
  assert observed["seeded"] == {
    **shared,
    "seeds": (TASK_MANAGER_TM_SEM_006_SEED,),
    "title": SEEDED_TITLE,
  }
  assert observed["clean-after-seeded"] == clean

  sibling_004 = run_async(
    task_manager_browser,
    acquire_completed_empty_transition(
      task_manager_browser,
      task_manager_spa.base_url,
      artifact_root / "tm-sem-004-profile",
      profile=PROFILE_004,
      inspect=_inspect_completed_empty,
    ),
  )
  sibling_005 = run_async(
    task_manager_browser,
    acquire_completed_empty_transition(
      task_manager_browser,
      task_manager_spa.base_url,
      artifact_root / "tm-sem-005-profile",
      profile=PROFILE_005,
      inspect=_inspect_completed_empty,
    ),
  )
  assert sibling_004["title"] == CLEAN_TITLE
  assert sibling_005["title"] == CLEAN_TITLE

  delete_dialog = run_async(task_manager_browser, acquire(
    task_manager_browser,
    task_manager_spa.base_url,
    artifact_root / "delete-dialog",
    profile=PROFILE_006,
    target_state="delete-dialog",
    inspect=lambda run: run.page.title(),
  ))
  assert delete_dialog == CLEAN_TITLE

  completed_with_task = run_async(task_manager_browser, acquire(
    task_manager_browser,
    task_manager_spa.base_url,
    artifact_root / "completed-with-task",
    profile=PROFILE_006,
    target_state="completed",
    inspect=lambda run: run.page.title(),
  ))
  assert completed_with_task == CLEAN_TITLE

  for label, expected in (("clean", (0, 0)), ("seeded", (1, 1))):
    assert score(
      artifact_root / label,
      CASE,
      label,
      profile=PROFILE_006,
      candidate_type="page-title-not-descriptive",
    ) == expected
  for label in ("delete-dialog", "completed-with-task"):
    assert score(
      artifact_root / label,
      CASE,
      label,
      profile=PROFILE_006,
      candidate_type="page-title-not-descriptive",
    ) == (0, 0)

  candidates = build_candidates(
    artifact_root / "seeded", "page-title-not-descriptive"
  )
  target = [item for item in candidates if item["state_id"] == "state_0001"]
  assert len(target) == 1
  assert target[0]["evidence"]["primary"]["page"] == {
    "url": f"{task_manager_spa.base_url}/tasks/completed",
    "title": SEEDED_TITLE,
    "document_lang": "en",
    "html_lang": "en",
  }
  supporting = target[0]["evidence"]["supporting"]
  assert supporting["route"] == "/tasks/completed"
  assert {item["text"] for item in supporting["headings"]} >= {
    "Task Manager", "Completed tasks", "No completed tasks",
  }
  assert any(
    item["tag"] == "section"
    and item["accessible_name"] == "Completed tasks"
    and "Completed tasks will appear here" in item["text_sample"]
    for item in supporting["landmarks"]
  )
  source = next(item for item in candidates if item["state_id"] == "state_0000")
  assert source["evidence"]["primary"]["page"]["title"] == CLEAN_TITLE
  assert any(
    item["text"] == "Delete Archive crawl notes?"
    for item in source["evidence"]["supporting"]["headings"]
  )

  counterfactuals = {
    "wrong-title": lambda variant: variant["expected_evidence"]["attributes"]
      .update({"title": CLEAN_TITLE}),
    "wrong-route": lambda variant: (
      variant["expected_state"].update({"routes": ["/tasks"]}),
      variant["expected_evidence"]["candidate_evidence"]["supporting"].update({
        "route": "/tasks",
      }),
    ),
    "wrong-state": lambda variant: variant["expected_state"]
      .update({"benchmark_state_ids": ["TM-S2"]}),
    "wrong-heading": lambda variant: variant["expected_evidence"]
      ["candidate_evidence"]["supporting"].update({
        "headings": [{"level": 2, "text": "Active tasks"}],
      }),
    "wrong-empty-state": lambda variant: variant["expected_evidence"]
      ["candidate_evidence"]["supporting"].update({
        "headings": [{"level": 3, "text": "No active tasks"}],
      }),
  }
  for label, mutate in counterfactuals.items():
    result = score_counterfactual(
      artifact_root / "seeded",
      CASE,
      label,
      tmp_path,
      mutate,
      profile=PROFILE_006,
      candidate_type="page-title-not-descriptive",
    )
    assert result == (0, 0), label

  for label, heading in (
    ("missing-completed-heading", "Completed tasks"),
    ("missing-empty-heading", "No completed tasks"),
  ):
    counterfactual = artifact_root / label
    _copy_without_heading(artifact_root / "seeded", counterfactual, heading)
    assert score(
      counterfactual,
      CASE,
      label,
      profile=PROFILE_006,
      candidate_type="page-title-not-descriptive",
    ) == (0, 0)

  no_landmark = artifact_root / "missing-completed-landmark"
  _copy_without_completed_landmark(artifact_root / "seeded", no_landmark)
  assert score(
    no_landmark,
    CASE,
    "missing-completed-landmark",
    profile=PROFILE_006,
    candidate_type="page-title-not-descriptive",
  ) == (0, 0)

  superficial = artifact_root / "superficial-delete-title"
  _copy_with_superficial_title(artifact_root / "completed-with-task", superficial)
  assert score(
    superficial,
    CASE,
    "superficial-delete-title",
    profile=PROFILE_006,
    candidate_type="page-title-not-descriptive",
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


def test_tm_sem_006_is_state_local_and_preserves_navigation(
  task_manager_spa,
  task_manager_browser,
) -> None:
  _, browser = task_manager_browser

  async def exercise() -> None:
    async with open_task_manager_run(
      browser,
      base_url=task_manager_spa.base_url,
      profile=PROFILE_006,
      target_state="completed-empty",
    ) as run:
      page = run.page
      assert await page.title() == SEEDED_TITLE
      assert await page.get_by_role("dialog").count() == 0
      await page.get_by_test_id("filter-all").click()
      await page.wait_for_url("**/tasks")
      assert await page.title() == "All tasks | Task Manager Benchmark"
      await page.get_by_test_id("filter-completed").click()
      await page.wait_for_url("**/tasks/completed")
      assert await page.title() == SEEDED_TITLE
      assert await page.get_by_test_id("empty-state-heading").inner_text() == (
        "No completed tasks"
      )

  run_async(task_manager_browser, exercise())
