from __future__ import annotations

import csv
import json
import shutil
from pathlib import Path

from extension.scripts.task_manager.runner import TASK_MANAGER_TM_SEM_014_SEED
from extension.tests.task_manager.helpers import (
  CLEAN,
  PROFILE_014,
  PROFILE_109,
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


CASE = "tm-sem-014"
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
CONTRACT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/contracts/task-manager-review-pending/tm-sem-014.json"
)
MANIFEST_PATH = (
  REPOSITORY_ROOT / "extension/artifact_validation/task-manager-tm-sem-014-manifest.json"
)
COHORT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/cohorts/task-manager-tm-sem-014-review-pending.json"
)


def test_tm_sem_014_registration_and_tracker_contract() -> None:
  variant = registry_variant(CASE)
  assert variant["profile"] == PROFILE_014
  assert variant["app"] == "task-manager"
  assert variant["expected_state"] == {
    "benchmark_state_ids": ["TM-S1"],
    "routes": ["/tasks/active"],
  }
  assert variant["mutation_targets"] == [{
    "subject": "taskManager.filters.navigation",
    "mutation_property": "accessibleName",
  }]

  tracker = REPOSITORY_ROOT / "extension/benchmarks/case-tracker-extension.csv"
  with tracker.open(encoding="utf-8-sig", newline="") as handle:
    rows = [row for row in csv.DictReader(handle) if row["case_id"] == CASE]
  assert len(rows) == 1
  assert rows[0]["status"] == "implemented"
  assert rows[0]["violation_type"] == "landmark-purpose-mismatch"
  assert "cp-sem-030" in rows[0]["notes"]


async def _inspect(run):
  page = run.page
  navigation = page.get_by_test_id("filter-nav")
  links = navigation.locator("a")
  link_evidence = []
  for index in range(await links.count()):
    link = links.nth(index)
    link_evidence.append((
      (await link.inner_text()).strip(),
      await link.get_attribute("href"),
      await link.get_attribute("aria-current"),
      await link.get_attribute("aria-label") or (await link.inner_text()).strip(),
    ))
  panel = page.get_by_test_id("task-view-active")
  panel_name = await panel.get_attribute("aria-label") or (
    await page.locator("#task-view-heading").inner_text()
  ).strip()
  return {
    "state": run.state.benchmark_state_id,
    "route": run.reached_route,
    "seeds": run.active_seed_ids,
    "tag": await navigation.evaluate("element => element.tagName.toLowerCase()"),
    "role": await navigation.get_attribute("role"),
    "name": await navigation.get_attribute("aria-label"),
    "links": tuple(link_evidence),
    "navigation_count": await page.get_by_role(
      "navigation",
      name=await navigation.get_attribute("aria-label"),
      exact=True,
    ).count(),
    "active_heading": (
      await page.locator("#task-view-heading").inner_text()
    ).strip(),
    "active_panel_name": panel_name,
  }


def test_tm_sem_014_browser_recovery_counterfactuals_and_artifact_isolation(
  task_manager_spa,
  task_manager_browser,
  tmp_path,
) -> None:
  artifact_root = tmp_path / CASE
  observed = {}
  for label, profile in (
    ("clean", CLEAN),
    ("seeded", PROFILE_014),
    ("clean-after-seeded", CLEAN),
  ):
    observed[label] = run_async(task_manager_browser, acquire(
      task_manager_browser,
      task_manager_spa.base_url,
      artifact_root / label,
      profile=profile,
      target_state="active",
      inspect=_inspect,
    ))

  shared = {
    "state": "TM-S1",
    "route": "/tasks/active",
    "tag": "nav",
    "role": None,
    "links": (
      ("All", "/tasks", None, "All"),
      ("Active", "/tasks/active", "page", "Active"),
      ("Completed", "/tasks/completed", None, "Completed"),
    ),
    "navigation_count": 1,
    "active_heading": "Active tasks",
    "active_panel_name": "Active tasks",
  }
  clean = {**shared, "seeds": (), "name": "Task filters"}
  assert observed["clean"] == clean
  assert observed["seeded"] == {
    **shared,
    "seeds": (TASK_MANAGER_TM_SEM_014_SEED,),
    "name": "Completed tasks",
  }
  assert observed["clean-after-seeded"] == clean

  sibling = run_async(task_manager_browser, acquire(
    task_manager_browser,
    task_manager_spa.base_url,
    artifact_root / "tm-sem-109-profile",
    profile=PROFILE_109,
    target_state="active",
    inspect=_inspect,
  ))
  assert sibling["name"] == "Task filters"
  assert sibling["active_panel_name"] == "Completed tasks"

  assert score(
    artifact_root / "clean",
    CASE,
    "clean",
    profile=PROFILE_014,
    candidate_type="landmark-purpose-mismatch",
  ) == (0, 0)
  assert score(
    artifact_root / "seeded",
    CASE,
    "seeded",
    profile=PROFILE_014,
    candidate_type="landmark-purpose-mismatch",
  ) == (1, 1)

  candidates = build_candidates(
    artifact_root / "seeded", "landmark-purpose-mismatch"
  )
  targets = [
    candidate for candidate in candidates
    if candidate["evidence"]["primary"]["landmark"]["tag"] == "nav"
    and candidate["evidence"]["primary"]["landmark"]["accessible_name"]
      == "Completed tasks"
  ]
  assert len(targets) == 1
  evidence = targets[0]["evidence"]
  identity = evidence["supporting"]["landmark_identity_v1"]
  scoped = evidence["supporting"]["landmark_scoped_content_v1"]
  current = evidence["supporting"]["state_current_navigation_v1"]
  assert identity["possible_exposed_role"] == "navigation"
  assert identity["label_source"] == "aria-label"
  assert [item["text"] for item in scoped["contained_links"]] == [
    "All", "Active", "Completed",
  ]
  assert current["items"][0]["text"] == "Active"
  assert current["items"][0]["aria_current"] == "page"
  assert current["items"][0]["navigation_landmark"]["accessible_name"] == (
    "Completed tasks"
  )

  counterfactuals = {
    "wrong-navigation": lambda variant: variant["expected_evidence"]
      .update({"selector_hint": '[data-testid="account-navigation"]'}),
    "wrong-role": lambda variant: variant["expected_evidence"]["candidate_evidence"]
      ["supporting"]["landmark_identity_v1"]
      .update({"possible_exposed_role": "complementary"}),
    "wrong-name-source": lambda variant: variant["expected_evidence"]
      ["candidate_evidence"]["supporting"]["landmark_identity_v1"]
      .update({"label_source": "title"}),
    "genuine-completed-link": lambda variant: variant["expected_evidence"]
      ["candidate_evidence"]["primary"]["landmark"].update({"tag": "a"}),
    "wrong-context": lambda variant: variant["expected_evidence"]
      ["candidate_evidence"]["supporting"]["context"]
      .update({"section_heading": "Account settings"}),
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
      profile=PROFILE_014,
      candidate_type="landmark-purpose-mismatch",
    ) == (0, 0)

  def score_evidence_counterfactual(label, mutate):
    counterfactual = artifact_root / label
    shutil.copytree(artifact_root / "seeded", counterfactual)
    context_path = counterfactual / "states/state_0000/accessibility_context.json"
    context = json.loads(context_path.read_text(encoding="utf-8"))
    mutate(context)
    context_path.write_text(json.dumps(context), encoding="utf-8")
    return score(
      counterfactual,
      CASE,
      label,
      profile=PROFILE_014,
      candidate_type="landmark-purpose-mismatch",
    )

  assert score_evidence_counterfactual(
    "missing-completed-filter",
    lambda context: context.update({
      "links": [
        link for link in context["links"]
        if link.get("href") != "/tasks/completed"
      ]
    }),
  ) == (0, 0)

  def clear_active_current(context):
    next(
      link for link in context["links"]
      if link.get("href") == "/tasks/active"
    )["aria_current"] = ""

  assert score_evidence_counterfactual(
    "active-not-current", clear_active_current
  ) == (0, 0)

  contract_data = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
  contract = contract_from_dict(contract_data)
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


def test_tm_sem_014_historical_profile_uses_the_generic_effect(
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
            value: 'task-manager-semantic-eval-v4',
            writable: false,
            configurable: false
          }
        )""",
      )
      page = await context.new_page()
      await page.goto(f"{task_manager_spa.base_url}/tasks")
      await page.get_by_test_id("filter-active").click()
      await page.wait_for_url("**/tasks/active")
      navigation = page.get_by_test_id("filter-nav")
      assert await navigation.get_attribute("aria-label") == "Completed tasks"
      assert await page.get_by_test_id("filter-active").get_attribute(
        "aria-current"
      ) == "page"
      active = await page.evaluate("window.__ACCESSGRAPH_ACTIVE_SEMANTIC_SEEDS__")
      assert "tm-sem-014-filter-nav-landmark-name-completed-tasks" in active
    finally:
      await context.close()

  run_async(task_manager_browser, exercise())
