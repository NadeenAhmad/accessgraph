from __future__ import annotations

import csv
import json
import shutil
from pathlib import Path

from extension.scripts.task_manager.runner import (
  TASK_MANAGER_TM_SEM_010_SEED,
  open_task_manager_run,
)
from extension.tests.task_manager.helpers import (
  CLEAN,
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


CASE = "tm-sem-010"
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
CONTRACT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/contracts/task-manager-review-pending/tm-sem-010.json"
)
MANIFEST_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/task-manager-tm-sem-010-manifest.json"
)
COHORT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/cohorts/task-manager-tm-sem-010-review-pending.json"
)
ILLUSTRATION_SRC_PREFIX = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg'"


def test_tm_sem_010_registration_and_tracker_contract() -> None:
  variant = registry_variant(CASE)
  assert variant["profile"] == PROFILE_010
  assert variant["app"] == "task-manager"
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {
    "benchmark_state_ids": ["TM-S13"],
    "routes": ["/tasks/completed"],
  }
  tracker = REPOSITORY_ROOT / "extension/benchmarks/case-tracker-extension.csv"
  with tracker.open(encoding="utf-8-sig", newline="") as handle:
    rows = [row for row in csv.DictReader(handle) if row["case_id"] == CASE]
  assert len(rows) == 1
  assert rows[0]["status"] == "implemented"
  assert rows[0]["violation_type"] == "image-alt-not-descriptive"
  assert "alt-calendar" in rows[0]["notes"]
  assert "No active tasks illustration" in rows[0]["notes"]


async def _inspect_completed_empty(run):
  page = run.page
  image = page.get_by_test_id("empty-state-illustration")
  alt = await image.get_attribute("alt")
  return {
    "route": await page.evaluate("location.pathname"),
    "seeds": run.active_seed_ids,
    "title": await page.title(),
    "heading": (await page.locator("#task-view-heading").inner_text()).strip(),
    "empty_heading": (await page.get_by_test_id("empty-state-heading").inner_text()).strip(),
    "empty_text": (await page.get_by_test_id("empty-state").inner_text()).strip(),
    "count": (await page.get_by_test_id("visible-task-count").inner_text()).strip(),
    "alt": alt,
    "src": await image.get_attribute("src"),
    "image_count": await page.get_by_test_id("empty-state-illustration").count(),
    "named_image_count": await page.get_by_role("img", name=alt, exact=True).count(),
    "dialog_count": await page.get_by_role("dialog").count(),
    "deleted_task_count": await page.get_by_text("Archive crawl notes", exact=True).count(),
    "completed_current": await page.get_by_test_id("filter-completed").get_attribute(
      "aria-current"
    ),
  }


def _assert_delete_transition(run_dir: Path) -> None:
  transitions = json.loads((run_dir / "transitions.json").read_text(encoding="utf-8"))
  assert transitions == [{
    "from": "state_0000",
    "to": "state_0001",
    "action": {
      "type": "focused_script_step",
      "text": "confirm deletion of Archive crawl notes",
      "primary_trigger": {
        "type": "click",
        "selector": '[data-testid="delete-task-dialog-confirm"]',
        "data_testid": "delete-task-dialog-confirm",
        "dom_path": "div#root>div>dialog>div:nth-of-type(3)>button:nth-of-type(2)",
        "text": "Delete",
        "accessible_name": "Delete",
        "button_type": "button",
        "tag_name": "button",
      },
    },
  }]
  source = json.loads(
    (run_dir / "states/state_0000/metadata.json").read_text(encoding="utf-8")
  )
  destination = json.loads(
    (run_dir / "states/state_0001/metadata.json").read_text(encoding="utf-8")
  )
  assert source["focused_acquisition"]["benchmark_state_id"] == "TM-S11"
  assert source["route"] == "/tasks/completed"
  assert destination["focused_acquisition"]["benchmark_state_id"] == "TM-S13"
  assert destination["route"] == "/tasks/completed"
  assert destination["parent_state"] == "state_0000"


def test_tm_sem_010_browser_semantics_recovery_and_artifact_isolation(
  task_manager_spa,
  task_manager_browser,
  tmp_path,
) -> None:
  observed = {}
  artifact_root = tmp_path / CASE
  for label, profile in (
    ("clean", CLEAN),
    ("seeded", PROFILE_010),
    ("clean-after-seeded", CLEAN),
  ):
    observed[label] = run_async(task_manager_browser, acquire_completed_empty_transition(
      task_manager_browser,
      task_manager_spa.base_url,
      artifact_root / label,
      profile=profile,
      inspect=_inspect_completed_empty,
    ))

  shared = {
    "route": "/tasks/completed",
    "title": "Completed tasks | Task Manager Benchmark",
    "heading": "Completed tasks",
    "empty_heading": "No completed tasks",
    "empty_text": (
      "No completed tasks\n\nCompleted tasks will appear here after they are marked done."
    ),
    "count": "0 completed tasks visible",
    "image_count": 1,
    "named_image_count": 1,
    "dialog_count": 0,
    "deleted_task_count": 0,
    "completed_current": "page",
  }
  clean = {
    **shared,
    "seeds": (),
    "alt": "Completed tasks illustration",
    "src": observed["clean"]["src"],
  }
  assert observed["clean"]["src"].startswith(ILLUSTRATION_SRC_PREFIX)
  assert observed["clean"] == clean
  assert observed["seeded"] == {
    **shared,
    "seeds": (TASK_MANAGER_TM_SEM_010_SEED,),
    "alt": "No active tasks illustration",
    "src": clean["src"],
  }
  assert observed["clean-after-seeded"] == clean

  for label in ("clean", "seeded", "clean-after-seeded"):
    _assert_delete_transition(artifact_root / label)

  assert score(
    artifact_root / "clean",
    CASE,
    "clean",
    profile=PROFILE_010,
    candidate_type="image-alt-not-descriptive",
  ) == (0, 0)
  assert score(
    artifact_root / "seeded",
    CASE,
    "seeded",
    profile=PROFILE_010,
    candidate_type="image-alt-not-descriptive",
  ) == (1, 1)
  candidates = build_candidates(
    artifact_root / "seeded", "image-alt-not-descriptive"
  )
  target = [
    item for item in candidates
    if item["evidence"]["primary"]["image"]["alt"]
    == "No active tasks illustration"
  ]
  assert len(target) == 1
  image = target[0]["evidence"]["primary"]["image"]
  assert image["data_testid"] == "empty-state-illustration"
  assert image["accessible_name"] == "No active tasks illustration"
  assert image["src"] == clean["src"]
  assert target[0]["state_id"] == "state_0001"

  counterfactuals = {
    "wrong-alt": lambda variant: variant["expected_evidence"]["attributes"].update(
      {"alt": "Completed tasks illustration"}
    ),
    "wrong-name": lambda variant: variant["expected_evidence"]["candidate_evidence"]
      ["primary"]["image"].update({"accessible_name": "Completed tasks illustration"}),
    "wrong-identity": lambda variant: variant["expected_evidence"]["attributes"].update(
      {"data_testid": "other-illustration"}
    ),
    "wrong-source": lambda variant: variant["expected_evidence"]
      ["attribute_contains"].update({"src": "different-illustration"}),
    "wrong-empty-context": lambda variant: variant["expected_evidence"]
      ["candidate_evidence"]["supporting"]["context"].update(
        {"nearby_text": "No active tasks"}
      ),
    "missing-completed-context": lambda variant: variant["expected_evidence"]
      ["candidate_evidence"]["supporting"]["context"].update(
        {"parent_text": ""}
      ),
    "wrong-heading": lambda variant: variant["expected_evidence"]["candidate_evidence"]
      ["supporting"]["structure"].update(
        {"nearest_heading": {"tag": "h2", "text": "Active tasks"}}
      ),
    "wrong-route": lambda variant: variant["expected_state"].update(
      {"routes": ["/tasks/active"]}
    ),
    "wrong-state": lambda variant: variant["expected_state"].update(
      {"benchmark_state_ids": ["TM-S10"]}
    ),
  }
  for label, mutate in counterfactuals.items():
    assert score_counterfactual(
      artifact_root / "seeded",
      CASE,
      label,
      tmp_path,
      mutate,
      profile=PROFILE_010,
      candidate_type="image-alt-not-descriptive",
    ) == (0, 0)

  serialized_independent = artifact_root / "serialized-identity-removed"
  shutil.copytree(artifact_root / "seeded", serialized_independent)
  shutil.rmtree(serialized_independent / "candidates", ignore_errors=True)
  shutil.rmtree(serialized_independent / "evaluation", ignore_errors=True)
  context_path = serialized_independent / "states/state_0001/accessibility_context.json"
  context = json.loads(context_path.read_text(encoding="utf-8"))
  structured_image = next(
    item for item in context["images"]
    if item.get("data_testid") == "empty-state-illustration"
  )
  structured_image["raw_html"] = ""
  context_path.write_text(json.dumps(context), encoding="utf-8")
  assert score(
    serialized_independent,
    CASE,
    "serialized-identity-removed",
    profile=PROFILE_010,
    candidate_type="image-alt-not-descriptive",
  ) == (1, 1)

  wrong_structured_identity = artifact_root / "wrong-structured-identity"
  shutil.copytree(artifact_root / "seeded", wrong_structured_identity)
  shutil.rmtree(wrong_structured_identity / "candidates", ignore_errors=True)
  shutil.rmtree(wrong_structured_identity / "evaluation", ignore_errors=True)
  context_path = wrong_structured_identity / "states/state_0001/accessibility_context.json"
  context = json.loads(context_path.read_text(encoding="utf-8"))
  structured_image = next(
    item for item in context["images"]
    if item.get("data_testid") == "empty-state-illustration"
  )
  structured_image["data_testid"] = "other-illustration"
  context_path.write_text(json.dumps(context), encoding="utf-8")
  assert score(
    wrong_structured_identity,
    CASE,
    "wrong-structured-identity",
    profile=PROFILE_010,
    candidate_type="image-alt-not-descriptive",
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

  tampered = artifact_root / "tampered-seeded"
  shutil.copytree(artifact_root / "seeded", tampered)
  dom_path = tampered / "states/state_0001/dom.html"
  dom_path.write_text(
    dom_path.read_text(encoding="utf-8").replace(
      "Completed tasks will appear here", "Active tasks will appear here", 1
    ),
    encoding="utf-8",
  )
  assert validate_case(artifact_root / "clean", tampered, contract)[
    "overall_status"
  ] == "FAIL"

  ax_tampered = artifact_root / "ax-tampered-seeded"
  shutil.copytree(artifact_root / "seeded", ax_tampered)
  ax_path = ax_tampered / "states/state_0001/aria_snapshot.json"
  ax_data = json.loads(ax_path.read_text(encoding="utf-8"))
  ax_data["raw"] = ax_data["raw"].replace(
    'img "No active tasks illustration"', 'img "Different illustration"', 1
  )
  ax_path.write_text(json.dumps(ax_data, indent=2), encoding="utf-8")
  ax_report = validate_case(artifact_root / "clean", ax_tampered, contract)
  assert ax_report["overall_status"] == "FAIL"
  assert ax_report["ax_isolation_result"]["status"] == "FAIL"


def test_tm_sem_010_historical_profile_uses_the_generic_effect(
  task_manager_spa,
  task_manager_browser,
) -> None:
  _, browser = task_manager_browser

  async def exercise() -> None:
    context = await browser.new_context()
    try:
      await context.add_init_script(
        """Object.defineProperty(
          window,
          '__ACCESSGRAPH_SEMANTIC_PROFILE__',
          {
            value: 'task-manager-evaluation-v1',
            writable: false,
            configurable: false
          }
        )""",
      )
      page = await context.new_page()
      await page.goto(f"{task_manager_spa.base_url}/tasks/completed")
      await page.get_by_test_id("task-delete-task-archive-notes").click()
      await page.get_by_test_id("delete-task-dialog-confirm").click()
      image = page.get_by_test_id("empty-state-illustration")
      assert await image.get_attribute("alt") == "No active tasks illustration"
      active = await page.evaluate("window.__ACCESSGRAPH_ACTIVE_SEMANTIC_SEEDS__")
      assert len(active) == 9
      assert "tm-sem-010-completed-empty-illustration-alt-calendar" in active
    finally:
      await context.close()

  run_async(task_manager_browser, exercise())
