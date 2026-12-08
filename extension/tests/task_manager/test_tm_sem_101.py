from __future__ import annotations

import csv
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from extension.scripts.task_manager.runner import (
  CANONICAL_CREATED_TASK_TITLE,
  TASK_MANAGER_TM_SEM_101_SEED,
  open_task_manager_run,
)
from extension.scripts.process_tree import process_group_popen_options, stop_process_tree
from extension.scripts.task_manager import spa_process
from extension.tests.task_manager.helpers import (
  CLEAN,
  PROFILE,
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


CASE = "tm-sem-101"
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
CONTRACT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/contracts/task-manager-review-pending/tm-sem-101.json"
)
MANIFEST_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/task-manager-tm-sem-101-manifest.json"
)
COHORT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/cohorts/task-manager-tm-sem-101-review-pending.json"
)


def test_tm_sem_101_registration_and_tracker_contract() -> None:
  variant = registry_variant(CASE)
  assert variant["profile"] == PROFILE
  assert variant["app"] == "task-manager"
  assert variant["expected_state"] == {
    "benchmark_state_ids": ["TM-S4"],
    "routes": ["/tasks"],
  }
  tracker = (
    Path(__file__).resolve().parents[3]
    / "extension" / "benchmarks" / "case-tracker-extension.csv"
  )
  with tracker.open(encoding="utf-8-sig", newline="") as handle:
    rows = [row for row in csv.DictReader(handle) if row["case_id"] == CASE]
  assert len(rows) == 1
  assert rows[0]["status"] == "implemented"
  assert rows[0]["violation_type"] == "button-label-mismatch"


async def _inspect(run):
  page = run.page
  button = page.get_by_test_id("create-task-dialog-save")
  return {
    "state": run.state.benchmark_state_id,
    "route": run.reached_route,
    "seeds": run.active_seed_ids,
    "text": (await button.inner_text()).strip(),
    "name": await button.get_attribute("aria-label") or (await button.inner_text()).strip(),
    "type": await button.get_attribute("type"),
    "error": (await page.get_by_test_id("create-task-dialog-title-error").inner_text()).strip(),
    "dialog": (await page.get_by_test_id("create-task-dialog-title").inner_text()).strip(),
    "focused": await page.get_by_test_id("create-task-dialog-title-field").evaluate(
      "element => element === document.activeElement"
    ),
  }


def test_tm_sem_101_browser_semantics_recovery_and_counterfactuals(
  task_manager_spa,
  task_manager_browser,
  tmp_path,
) -> None:
  observed = {}
  artifact_root = tmp_path / CASE
  for label, profile in (
    ("clean", CLEAN),
    ("seeded", PROFILE),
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
    "text": "Save",
    "type": "submit",
    "error": "Enter a task title.",
    "dialog": "Create task",
    "focused": True,
  }
  assert observed["clean"] == {**shared, "seeds": (), "name": "Save"}
  assert observed["seeded"] == {
    **shared,
    "seeds": (TASK_MANAGER_TM_SEM_101_SEED,),
    "name": "Delete task",
  }
  assert observed["clean-after-seeded"] == observed["clean"]

  clean_metadata = json.loads(
    (artifact_root / "clean/run_metadata.json").read_text(encoding="utf-8")
  )
  seeded_metadata = json.loads(
    (artifact_root / "seeded/run_metadata.json").read_text(encoding="utf-8")
  )
  assert clean_metadata["benchmark_name"] == "Task Manager Phase A clean acquisition"
  assert clean_metadata["source_script"] == (
    "extension/scripts/task_manager/capture_clean.py"
  )
  assert seeded_metadata["benchmark_name"] == "Task Manager focused acquisition"
  assert seeded_metadata["source_script"] == "extension/scripts/task_manager/runner.py"

  assert score(artifact_root / "clean", CASE, "clean") == (0, 0)
  assert score(artifact_root / "seeded", CASE, "seeded") == (1, 1)
  candidates = build_candidates(artifact_root / "seeded")
  target = [
    item for item in candidates
    if item["evidence"]["supporting"]["button_action_context_v1"]
    ["action_evidence"]["data_testid"] == "create-task-dialog-save"
  ]
  assert len(target) == 1

  counterfactuals = {
    "wrong-name": lambda variant: variant["expected_evidence"]["candidate_evidence"]
      ["primary"]["button"].update({"accessible_name": "Archive task"}),
    "wrong-target": lambda variant: variant["expected_evidence"]["candidate_evidence"]
      ["supporting"]["button_action_context_v1"]["action_evidence"]
      .update({"data_testid": "delete-task-dialog-confirm"}),
    "wrong-route": lambda variant: variant["expected_state"].update({"routes": ["/tasks/active"]}),
    "wrong-state": lambda variant: variant["expected_state"].update({"benchmark_state_ids": ["TM-S3"]}),
    "missing-dialog-context": lambda variant: variant["expected_evidence"]["candidate_evidence"]
      ["supporting"]["button_action_context_v1"]["action_evidence"]["dialog_context"]
      ["heading"].update({"text": "Delete task"}),
  }
  for label, mutate in counterfactuals.items():
    assert score_counterfactual(
      artifact_root / "seeded", CASE, label, tmp_path, mutate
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

  tampered_seeded = artifact_root / "tampered-seeded"
  shutil.copytree(artifact_root / "seeded", tampered_seeded)
  dom_path = tampered_seeded / "states/state_0000/dom.html"
  dom = dom_path.read_text(encoding="utf-8")
  assert "Task Manager" in dom
  dom_path.write_text(dom.replace("Task Manager", "Altered Task Manager", 1), encoding="utf-8")
  tampered = validate_case(artifact_root / "clean", tampered_seeded, contract)
  assert tampered["overall_status"] == "FAIL"
  assert tampered["unexpected_differences"]

  identity_tampered = artifact_root / "identity-tampered-seeded"
  shutil.copytree(artifact_root / "seeded", identity_tampered)
  acquisition_path = identity_tampered / "task_manager_acquisition.json"
  acquisition = json.loads(acquisition_path.read_text(encoding="utf-8"))
  acquisition["launch"]["profile_value"] = None
  acquisition_path.write_text(json.dumps(acquisition), encoding="utf-8")
  identity_report = validate_case(
    artifact_root / "clean", identity_tampered, contract
  )
  assert identity_report["overall_status"] == "FAIL"
  assert identity_report["capture_identity"]["status"] == "FAIL"


def test_tm_sem_101_seeded_submit_still_creates_a_task(
  task_manager_spa,
  task_manager_browser,
) -> None:
  _, browser = task_manager_browser

  async def exercise() -> None:
    async with open_task_manager_run(
      browser,
      base_url=task_manager_spa.base_url,
      profile=PROFILE,
      target_state="create-validation",
    ) as run:
      page = run.page
      await page.get_by_test_id("create-task-dialog-title-field").fill(
        CANONICAL_CREATED_TASK_TITLE
      )
      await page.get_by_test_id("create-task-dialog-save").click()
      await page.get_by_test_id("create-task-dialog").wait_for(state="detached")
      assert await page.get_by_test_id("task-task-created-1").count() == 1
      assert await page.get_by_test_id("task-task-archive-notes").count() == 1
      status = (await page.get_by_test_id("status-region").inner_text()).strip()
      assert status == f"{CANONICAL_CREATED_TASK_TITLE} created."

  run_async(task_manager_browser, exercise())


def test_tm_sem_101_historical_profile_uses_the_generic_effect(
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
      await page.goto(f"{task_manager_spa.base_url}/tasks")
      await page.get_by_test_id("create-task-button").click()
      button = page.get_by_test_id("create-task-dialog-save")
      assert (await button.inner_text()).strip() == "Save"
      assert await button.get_attribute("aria-label") == "Delete task"
      active = await page.evaluate("window.__ACCESSGRAPH_ACTIVE_SEMANTIC_SEEDS__")
      assert len(active) == 9
      assert "tm-sem-101-create-dialog-save-name-delete" in active
    finally:
      await context.close()

  run_async(task_manager_browser, exercise())


def test_tm_sem_101_renders_under_real_vite_development_strict_mode(
  task_manager_browser,
) -> None:
  _, browser = task_manager_browser
  port = spa_process.find_free_port()
  base_url = f"http://{spa_process.TASK_MANAGER_HOST}:{port}"
  with tempfile.TemporaryFile(mode="w+", encoding="utf-8") as log_file:
    process = subprocess.Popen(
      [
        spa_process.npm_executable(),
        "run",
        "dev",
        "--",
        "--port",
        str(port),
        "--strictPort",
      ],
      cwd=spa_process.TASK_MANAGER_DIR,
      text=True,
      stdout=log_file,
      stderr=subprocess.STDOUT,
      **process_group_popen_options(),
    )
    try:
      spa_process.wait_for_preview(process, f"{base_url}/tasks", log_file)

      async def exercise() -> None:
        context = await browser.new_context()
        errors: list[str] = []
        try:
          await context.add_init_script(
            """Object.defineProperty(
              window,
              '__ACCESSGRAPH_SEMANTIC_PROFILE__',
              {
                value: 'task-manager-tm-sem-101',
                writable: false,
                configurable: false
              }
            )""",
          )
          page = await context.new_page()
          page.on("pageerror", lambda error: errors.append(str(error)))
          await page.goto(f"{base_url}/tasks")
          await page.get_by_test_id("task-manager-app").wait_for()
          await page.get_by_test_id("create-task-button").click()
          button = page.get_by_test_id("create-task-dialog-save")
          assert (await button.inner_text()).strip() == "Save"
          assert await button.get_attribute("aria-label") == "Delete task"
          assert errors == []
        finally:
          await context.close()

      run_async(task_manager_browser, exercise())
    finally:
      stop_process_tree(process)
