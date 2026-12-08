from __future__ import annotations

import csv
import json
import shutil
from pathlib import Path

from extension.scripts.task_manager.runner import (
  TASK_MANAGER_TM_SEM_102_SEED,
  open_task_manager_run,
)
from extension.tests.task_manager.helpers import (
  CLEAN,
  PROFILE_102,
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


CASE = "tm-sem-102"
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
CONTRACT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/contracts/task-manager-review-pending/tm-sem-102.json"
)
MANIFEST_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/task-manager-tm-sem-102-manifest.json"
)
COHORT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/cohorts/task-manager-tm-sem-102-review-pending.json"
)


def test_tm_sem_102_registration_and_tracker_contract() -> None:
  variant = registry_variant(CASE)
  assert variant["profile"] == PROFILE_102
  assert variant["app"] == "task-manager"
  assert variant["expected_state"] == {
    "benchmark_state_ids": ["TM-S10-PRE"],
    "routes": ["/tasks/active"],
  }
  tracker = REPOSITORY_ROOT / "extension/benchmarks/case-tracker-extension.csv"
  with tracker.open(encoding="utf-8-sig", newline="") as handle:
    rows = [row for row in csv.DictReader(handle) if row["case_id"] == CASE]
  assert len(rows) == 1
  assert rows[0]["status"] == "implemented"
  assert rows[0]["violation_type"] == "link-text-mismatch"


async def _inspect(run):
  page = run.page
  links = {}
  for filter_id in ("all", "active", "completed"):
    link = page.get_by_test_id(f"filter-{filter_id}")
    name = await link.get_attribute("aria-label") or (await link.inner_text()).strip()
    links[filter_id] = {
      "text": (await link.inner_text()).strip(),
      "name": name,
      "href": await link.get_attribute("href"),
      "current": await link.get_attribute("aria-current"),
      "link_role_count": await page.get_by_role("link", name=name, exact=True).count(),
    }
  return {
    "state": run.state.benchmark_state_id,
    "route": run.reached_route,
    "seeds": run.active_seed_ids,
    "heading": (await page.locator("#task-view-heading").inner_text()).strip(),
    "count": (await page.get_by_test_id("visible-task-count").inner_text()).strip(),
    "nav_name": await page.get_by_test_id("filter-nav").get_attribute("aria-label"),
    "links": links,
  }


def test_tm_sem_102_browser_semantics_recovery_and_artifact_isolation(
  task_manager_spa,
  task_manager_browser,
  tmp_path,
) -> None:
  observed = {}
  artifact_root = tmp_path / CASE
  for label, profile in (
    ("clean", CLEAN),
    ("seeded", PROFILE_102),
    ("clean-after-seeded", CLEAN),
  ):
    observed[label] = run_async(task_manager_browser, acquire(
      task_manager_browser,
      task_manager_spa.base_url,
      artifact_root / label,
      profile=profile,
      target_state="active-before-completion",
      inspect=_inspect,
    ))

  clean_links = {
    "all": {
      "text": "All",
      "name": "All",
      "href": "/tasks",
      "current": None,
      "link_role_count": 1,
    },
    "active": {
      "text": "Active",
      "name": "Active",
      "href": "/tasks/active",
      "current": "page",
      "link_role_count": 1,
    },
    "completed": {
      "text": "Completed",
      "name": "Completed",
      "href": "/tasks/completed",
      "current": None,
      "link_role_count": 1,
    },
  }
  shared = {
    "state": "TM-S10-PRE",
    "route": "/tasks/active",
    "heading": "Active tasks",
    "count": "2 active tasks visible",
    "nav_name": "Task filters",
  }
  assert observed["clean"] == {**shared, "seeds": (), "links": clean_links}
  seeded_links = {key: dict(value) for key, value in clean_links.items()}
  seeded_links["active"]["name"] = "Completed tasks"
  assert observed["seeded"] == {
    **shared,
    "seeds": (TASK_MANAGER_TM_SEM_102_SEED,),
    "links": seeded_links,
  }
  assert observed["clean-after-seeded"] == observed["clean"]

  assert score(
    artifact_root / "clean",
    CASE,
    "clean",
    profile=PROFILE_102,
    candidate_type="link-text-mismatch",
  ) == (0, 0)
  assert score(
    artifact_root / "seeded",
    CASE,
    "seeded",
    profile=PROFILE_102,
    candidate_type="link-text-mismatch",
  ) == (1, 1)
  candidates = build_candidates(artifact_root / "seeded", "link-text-mismatch")
  target = [
    item for item in candidates
    if item["evidence"]["primary"]["link"]["text"] == "Active"
    and item["evidence"]["primary"]["link"]["href"] == "/tasks/active"
  ]
  assert len(target) == 1
  assert target[0]["evidence"]["primary"]["link"]["accessible_name"] == "Completed tasks"

  counterfactuals = {
    "wrong-name": lambda variant: variant["expected_evidence"]["candidate_evidence"]
      ["primary"]["link"].update({"accessible_name": "Archive tasks"}),
    "wrong-target": lambda variant: variant["expected_evidence"]["candidate_evidence"]
      ["primary"]["link"].update({"text": "Completed"}),
    "wrong-destination": lambda variant: variant["expected_evidence"]["candidate_evidence"]
      ["supporting"]["link_destination_context_v1"].update(
        {"resolved_path": "/tasks/completed"}
      ),
    "wrong-route": lambda variant: variant["expected_state"].update(
      {"routes": ["/tasks/completed"]}
    ),
    "wrong-state": lambda variant: variant["expected_state"].update(
      {"benchmark_state_ids": ["TM-S10"]}
    ),
    "missing-navigation-context": lambda variant: variant["expected_evidence"]
      ["candidate_evidence"]["supporting"]["structure"].update(
        {"nearest_landmark": {"accessible_name": "Task actions"}}
      ),
  }
  for label, mutate in counterfactuals.items():
    assert score_counterfactual(
      artifact_root / "seeded",
      CASE,
      label,
      tmp_path,
      mutate,
      profile=PROFILE_102,
      candidate_type="link-text-mismatch",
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

  tampered_seeded = artifact_root / "tampered-seeded"
  shutil.copytree(artifact_root / "seeded", tampered_seeded)
  dom_path = tampered_seeded / "states/state_0000/dom.html"
  dom = dom_path.read_text(encoding="utf-8")
  dom_path.write_text(dom.replace("Task Manager", "Altered Task Manager", 1), encoding="utf-8")
  assert validate_case(
    artifact_root / "clean", tampered_seeded, contract
  )["overall_status"] == "FAIL"

  ax_tampered_seeded = artifact_root / "ax-tampered-seeded"
  shutil.copytree(artifact_root / "seeded", ax_tampered_seeded)
  ax_path = ax_tampered_seeded / "states/state_0000/aria_snapshot.json"
  ax = ax_path.read_text(encoding="utf-8")
  ax_path.write_text(ax.replace("Task Manager", "Altered Task Manager", 1), encoding="utf-8")
  ax_report = validate_case(artifact_root / "clean", ax_tampered_seeded, contract)
  assert ax_report["overall_status"] == "FAIL"
  assert ax_report["ax_isolation_result"]["status"] == "FAIL"

  identity_tampered = artifact_root / "identity-tampered-seeded"
  shutil.copytree(artifact_root / "seeded", identity_tampered)
  acquisition_path = identity_tampered / "task_manager_acquisition.json"
  acquisition = json.loads(acquisition_path.read_text(encoding="utf-8"))
  acquisition["launch"]["profile_value"] = None
  acquisition_path.write_text(json.dumps(acquisition), encoding="utf-8")
  identity_report = validate_case(artifact_root / "clean", identity_tampered, contract)
  assert identity_report["overall_status"] == "FAIL"
  assert identity_report["capture_identity"]["status"] == "FAIL"


def test_tm_sem_102_seeded_link_still_navigates_to_active_tasks(
  task_manager_spa,
  task_manager_browser,
) -> None:
  _, browser = task_manager_browser

  async def exercise() -> None:
    async with open_task_manager_run(
      browser,
      base_url=task_manager_spa.base_url,
      profile=PROFILE_102,
      target_state="all",
    ) as run:
      page = run.page
      active = page.get_by_test_id("filter-active")
      assert await active.get_attribute("href") == "/tasks/active"
      assert (await active.inner_text()).strip() == "Active"
      await active.click()
      await page.wait_for_url("**/tasks/active")
      assert (await page.locator("#task-view-heading").inner_text()).strip() == "Active tasks"
      assert await active.get_attribute("aria-current") == "page"
      assert await active.get_attribute("aria-label") == "Completed tasks"
      assert (await page.get_by_test_id("visible-task-count").inner_text()).strip() == (
        "2 active tasks visible"
      )

  run_async(task_manager_browser, exercise())


def test_tm_sem_102_historical_profile_uses_the_generic_effect(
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
      await page.get_by_test_id("filter-active").click()
      await page.wait_for_url("**/tasks/active")
      link = page.get_by_test_id("filter-active")
      assert (await link.inner_text()).strip() == "Active"
      assert await link.get_attribute("aria-label") == "Completed tasks"
      assert await link.get_attribute("href") == "/tasks/active"
      active = await page.evaluate("window.__ACCESSGRAPH_ACTIVE_SEMANTIC_SEEDS__")
      assert len(active) == 9
      assert "tm-sem-102-active-filter-name-completed" in active
    finally:
      await context.close()

  run_async(task_manager_browser, exercise())
