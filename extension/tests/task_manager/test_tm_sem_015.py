from __future__ import annotations

import csv
import json
from pathlib import Path

from extension.scripts.task_manager.runner import (
  TASK_MANAGER_TM_SEM_015_SEED,
  capture_task_manager_state,
  capture_task_manager_transition,
  open_task_manager_run,
)
from extension.tests.task_manager.helpers import (
  CLEAN,
  PROFILE_015,
  PROFILE_104,
  PROFILE_114,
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


CASE = "tm-sem-015"
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
CONTRACT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/contracts/task-manager-review-pending/tm-sem-015.json"
)
MANIFEST_PATH = (
  REPOSITORY_ROOT / "extension/artifact_validation/task-manager-tm-sem-015-manifest.json"
)
COHORT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/cohorts/task-manager-tm-sem-015-review-pending.json"
)


def test_tm_sem_015_registration_tracker_and_historical_identity() -> None:
  variant = registry_variant(CASE)
  assert variant["profile"] == PROFILE_015
  assert variant["app"] == "task-manager"
  assert variant["expected_state"] == {
    "benchmark_state_ids": ["TM-S11"],
    "routes": ["/tasks/completed"],
  }
  assert variant["mutation_targets"] == [{
    "subject": "taskManager.deleteDialog.confirmButton",
    "mutation_property": "labelText",
  }]
  assert variant["graph_context_needed"] == "required"

  tracker = REPOSITORY_ROOT / "extension/benchmarks/case-tracker-extension.csv"
  with tracker.open(encoding="utf-8-sig", newline="") as handle:
    rows = list(csv.DictReader(handle))
  matches = [row for row in rows if row["case_id"] == CASE]
  assert len(matches) == 1
  assert matches[0]["status"] == "implemented"
  assert matches[0]["violation_type"] == "button-label-mismatch"
  assert "tm-sem-015-delete-dialog-confirm-label-save-changes" in matches[0]["notes"]

  contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
  assert contract["draft_review"]["status"] == "review-pending"
  assert contract["effects"] == [{
    "seed_id": CASE,
    "subject_id": "taskManager.deleteDialog.confirmButton",
    "property": "labelText",
    "value": "Save changes",
  }]


async def _chromium_ax_name(page, selector: str) -> str:
  session = await page.context.new_cdp_session(page)
  try:
    evaluated = await session.send("Runtime.evaluate", {
      "expression": f"document.querySelector({json.dumps(selector)})",
      "returnByValue": False,
    })
    result = await session.send("Accessibility.getPartialAXTree", {
      "objectId": evaluated["result"]["objectId"],
      "fetchRelatives": False,
    })
    node = next(item for item in result["nodes"] if not item.get("ignored"))
    assert node["role"]["value"] == "button"
    return node["name"]["value"]
  finally:
    await session.detach()


async def _inspect_source(run) -> dict[str, object]:
  page = run.page
  confirm = page.get_by_test_id("delete-task-dialog-confirm")
  return {
    "state": run.state.benchmark_state_id,
    "route": run.reached_route,
    "seeds": run.active_seed_ids,
    "heading": (await page.get_by_test_id("delete-task-dialog-title").inner_text()).strip(),
    "description": (await page.locator("#delete-task-dialog-description-task-archive-notes").inner_text()).strip(),
    "text": (await confirm.inner_text()).strip(),
    "aria_label": await confirm.get_attribute("aria-label"),
    "ax_name": await _chromium_ax_name(page, '[data-testid="delete-task-dialog-confirm"]'),
    "type": await confirm.get_attribute("type"),
    "cancel": (await page.get_by_test_id("delete-task-dialog-cancel").inner_text()).strip(),
    "task_count": await page.get_by_test_id("task-task-archive-notes").count(),
    "current_filter": await page.locator(
      '[data-testid^="filter-"][aria-current="page"]'
    ).get_attribute("data-testid"),
  }


async def _inspect_destination(run) -> dict[str, object]:
  page = run.page
  return {
    "route": page.url.split(run.base_url.rstrip("/"), 1)[-1],
    "dialog_count": await page.get_by_test_id("delete-task-dialog").count(),
    "task_count": await page.get_by_test_id("task-task-archive-notes").count(),
    "heading": (await page.get_by_test_id("empty-state-heading").inner_text()).strip(),
    "status": (await page.get_by_test_id("status-region").inner_text()).strip(),
    "current_filter": await page.locator(
      '[data-testid^="filter-"][aria-current="page"]'
    ).get_attribute("data-testid"),
  }


async def _acquire_transition(browser_fixture, base_url, run_dir, *, profile):
  _, browser = browser_fixture
  async with open_task_manager_run(
    browser,
    base_url=base_url,
    profile=profile,
    target_state="delete-dialog",
  ) as run:
    source = await _inspect_source(run)
    await capture_task_manager_transition(run, run_dir, destination_state="completed-empty")
    destination = await _inspect_destination(run)
  return {"source": source, "destination": destination}


async def _acquire_labeled_counterfactual(
  browser_fixture,
  base_url: str,
  run_dir: Path,
  *,
  target_state: str,
  selector: str,
) -> None:
  _, browser = browser_fixture
  async with open_task_manager_run(
    browser,
    base_url=base_url,
    profile=PROFILE_015,
    target_state=target_state,
  ) as run:
    control = run.page.locator(selector)
    await control.evaluate("element => { element.textContent = 'Save changes'; element.disabled = false; }")
    await capture_task_manager_state(run, run_dir)


def test_tm_sem_015_browser_recovery_counterfactuals_and_artifact_isolation(
  task_manager_spa,
  task_manager_browser,
  tmp_path,
) -> None:
  artifact_root = tmp_path / CASE
  observed = {}
  for label, profile in (
    ("clean", CLEAN),
    ("seeded", PROFILE_015),
    ("clean-after-seeded", CLEAN),
  ):
    observed[label] = run_async(task_manager_browser, _acquire_transition(
      task_manager_browser,
      task_manager_spa.base_url,
      artifact_root / label,
      profile=profile,
    ))

  shared_source = {
    "state": "TM-S11",
    "route": "/tasks/completed",
    "heading": "Delete Archive crawl notes?",
    "description": "Task selected: Archive crawl notes.",
    "aria_label": None,
    "type": "button",
    "cancel": "Cancel",
    "task_count": 1,
    "current_filter": "filter-completed",
  }
  destination = {
    "route": "/tasks/completed",
    "dialog_count": 0,
    "task_count": 0,
    "heading": "No completed tasks",
    "status": "Archive crawl notes deleted.",
    "current_filter": "filter-completed",
  }
  clean = {
    "source": {**shared_source, "seeds": (), "text": "Delete", "ax_name": "Delete"},
    "destination": destination,
  }
  assert observed["clean"] == clean
  assert observed["seeded"] == {
    "source": {
      **shared_source,
      "seeds": (TASK_MANAGER_TM_SEM_015_SEED,),
      "text": "Save changes",
      "ax_name": "Save changes",
    },
    "destination": destination,
  }
  assert observed["clean-after-seeded"] == clean

  assert score(
    artifact_root / "clean", CASE, "clean", profile=PROFILE_015
  ) == (0, 0)
  assert score(
    artifact_root / "seeded", CASE, "seeded", profile=PROFILE_015
  ) == (1, 1)

  candidates = build_candidates(artifact_root / "seeded")
  targets = [
    item for item in candidates
    if item["evidence"]["supporting"]["button_action_context_v1"]
    ["action_evidence"]["data_testid"] == "delete-task-dialog-confirm"
  ]
  assert len(targets) == 1
  target = targets[0]
  assert target["evidence"]["primary"]["button"] == {
    "element_id": target["evidence"]["primary"]["button"]["element_id"],
    "tag": "button",
    "role": None,
    "selector": "button:nth-of-type(2)",
    "text": "Save changes",
    "accessible_name": "Save changes",
    "aria_label": None,
    "aria_labelledby": None,
    "aria_describedby": None,
    "title": None,
    "type": "button",
    "disabled": False,
  }
  action = target["evidence"]["supporting"]["button_action_context_v1"]["action_evidence"]
  local_context = target["evidence"]["supporting"]["button_action_context_v1"][
    "local_context"
  ]
  assert local_context["nearby_text"] == "Cancel"
  assert local_context["section_heading"] == "Delete Archive crawl notes?"
  assert action["dialog_context"]["heading"]["text"] == "Delete Archive crawl notes?"
  assert action["matched_outgoing_transition"] == {
    "from_state": "state_0000",
    "to_state": "state_0001",
    "match_basis": ["data_testid"],
    "trigger": action["matched_outgoing_transition"]["trigger"],
  }
  assert action["matched_outgoing_transition"]["trigger"]["data_testid"] == (
    "delete-task-dialog-confirm"
  )
  assert action["result_state_context"]["route"] == "/tasks/completed"
  assert "No completed tasks" in action["result_state_context"]["headings"]
  assert action["result_state_context"]["status_texts"] == [
    "Archive crawl notes deleted."
  ]

  source_only = artifact_root / "source-only"
  run_async(task_manager_browser, acquire(
    task_manager_browser,
    task_manager_spa.base_url,
    source_only,
    profile=PROFILE_015,
    target_state="delete-dialog",
  ))
  assert score(source_only, CASE, "source-only", profile=PROFILE_015) == (0, 0)

  edit_save = artifact_root / "edit-save-context"
  run_async(task_manager_browser, _acquire_labeled_counterfactual(
    task_manager_browser,
    task_manager_spa.base_url,
    edit_save,
    target_state="edit-dialog",
    selector='[data-testid="edit-task-dialog-save-disabled"]',
  ))
  assert score(edit_save, CASE, "edit-save-context", profile=PROFILE_015) == (0, 0)

  outside_dialog = artifact_root / "outside-dialog"
  run_async(task_manager_browser, _acquire_labeled_counterfactual(
    task_manager_browser,
    task_manager_spa.base_url,
    outside_dialog,
    target_state="all",
    selector='[data-testid="create-task-button"]',
  ))
  assert score(outside_dialog, CASE, "outside-dialog", profile=PROFILE_015) == (0, 0)

  counterfactuals = {
    "wrong-name": lambda variant: variant["expected_evidence"]["attributes"].update(
      {"text": "Save", "accessible_name": "Save"}
    ),
    "wrong-button": lambda variant: variant["expected_evidence"]["candidate_evidence"]
      ["supporting"]["button_action_context_v1"]["action_evidence"].update(
        {"data_testid": "edit-task-dialog-save-disabled"}
      ),
    "wrong-dialog": lambda variant: variant["expected_evidence"]["candidate_evidence"]
      ["supporting"]["button_action_context_v1"]["action_evidence"]
      ["dialog_context"]["heading"].update({"text": "Edit task"}),
    "wrong-task": lambda variant: variant["expected_evidence"]["candidate_evidence"]
      ["supporting"]["button_action_context_v1"]["action_evidence"]
      ["dialog_context"]["heading"].update({"text": "Delete Review consent wording?"}),
    "missing-cancel-context": lambda variant: variant["expected_evidence"]
      ["candidate_evidence"]["supporting"]["button_action_context_v1"]
      ["local_context"].update({"nearby_text": "Close"}),
    "wrong-route": lambda variant: variant["expected_state"].update(
      {"routes": ["/tasks/active"]}
    ),
    "wrong-state": lambda variant: variant["expected_state"].update(
      {"benchmark_state_ids": ["TM-S7"]}
    ),
    "wrong-trigger": lambda variant: variant["expected_evidence"]["candidate_evidence"]
      ["supporting"]["button_action_context_v1"]["action_evidence"]
      ["matched_outgoing_transition"]["trigger"].update(
        {"data_testid": "delete-task-dialog-cancel"}
      ),
    "wrong-result": lambda variant: variant["expected_evidence"]["candidate_evidence"]
      ["supporting"]["button_action_context_v1"]["action_evidence"]
      ["result_state_context"].update({"headings": ["Active tasks"]}),
  }
  for label, mutate in counterfactuals.items():
    assert score_counterfactual(
      artifact_root / "seeded",
      CASE,
      label,
      tmp_path,
      mutate,
      profile=PROFILE_015,
    ) == (0, 0)

  contract = contract_from_dict(json.loads(CONTRACT_PATH.read_text(encoding="utf-8")))
  report = validate_case(artifact_root / "clean", artifact_root / "seeded", contract)
  assert report["overall_status"] == "PASS"
  assert report["capture_identity"]["status"] == "PASS"
  assert report["dom_isolation_result"]["status"] == "PASS"
  assert report["ax_isolation_result"]["status"] == "PASS"
  assert report["unexpected_differences"] == []
  assert validate_case(
    artifact_root / "clean", artifact_root / "clean", contract
  )["overall_status"] == "FAIL"

  expected = load_expected_case_ids(COHORT_PATH)
  batch = validate_manifest(MANIFEST_PATH, tmp_path, expected)
  assert batch["case_count"] == 1
  assert batch["cases"] == {CASE: "PASS"}


def test_tm_sem_015_delete_and_cancel_behavior_and_profile_isolation(
  task_manager_spa,
  task_manager_browser,
) -> None:
  _, browser = task_manager_browser

  async def exercise(profile: str, *, expected_label: str) -> None:
    async with open_task_manager_run(
      browser,
      base_url=task_manager_spa.base_url,
      profile=profile,
      target_state="delete-dialog",
    ) as run:
      page = run.page
      confirm = page.get_by_test_id("delete-task-dialog-confirm")
      assert (await confirm.inner_text()).strip() == expected_label
      await page.get_by_test_id("delete-task-dialog-cancel").click()
      await page.get_by_test_id("delete-task-dialog").wait_for(state="detached")
      assert await page.get_by_test_id("task-task-archive-notes").count() == 1
      assert await page.get_by_test_id("filter-completed").get_attribute("aria-current") == "page"

      await page.get_by_test_id("task-delete-task-archive-notes").click()
      await page.get_by_test_id("delete-task-dialog-confirm").click()
      await page.get_by_test_id("delete-task-dialog").wait_for(state="detached")
      assert await page.get_by_test_id("task-task-archive-notes").count() == 0
      assert (await page.get_by_test_id("empty-state-heading").inner_text()).strip() == (
        "No completed tasks"
      )
      assert (await page.get_by_test_id("status-region").inner_text()).strip() == (
        "Archive crawl notes deleted."
      )

  run_async(task_manager_browser, exercise(PROFILE_015, expected_label="Save changes"))
  run_async(task_manager_browser, exercise(PROFILE_104, expected_label="Delete"))
  run_async(task_manager_browser, exercise(PROFILE_114, expected_label="Delete"))


def test_tm_sem_015_historical_profile_keeps_original_labeling_behavior(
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
            value: 'task-manager-button-label-purpose-v1',
            writable: false,
            configurable: false
          }
        )""",
      )
      page = await context.new_page()
      await page.goto(f"{task_manager_spa.base_url}/tasks/completed")
      await page.get_by_test_id("task-delete-task-archive-notes").click()
      button = page.get_by_test_id("delete-task-dialog-confirm")
      assert (await button.inner_text()).strip() == "Save changes"
      assert await button.get_attribute("aria-label") == "Save changes"
      active = await page.evaluate("window.__ACCESSGRAPH_ACTIVE_SEMANTIC_SEEDS__")
      assert active == ["tm-sem-015-delete-dialog-confirm-label-save-changes"]
    finally:
      await context.close()

  run_async(task_manager_browser, exercise())
