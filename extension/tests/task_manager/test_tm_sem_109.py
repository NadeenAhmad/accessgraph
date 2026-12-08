from __future__ import annotations

import csv
import json
import shutil
from pathlib import Path

from extension.scripts.task_manager.runner import (
  TASK_MANAGER_TM_SEM_109_SEED,
  open_task_manager_run,
)
from extension.tests.task_manager.helpers import (
  CLEAN,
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


CASE = "tm-sem-109"
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
CONTRACT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/contracts/task-manager-review-pending/tm-sem-109.json"
)
MANIFEST_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/task-manager-tm-sem-109-manifest.json"
)
COHORT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/cohorts/task-manager-tm-sem-109-review-pending.json"
)


def test_tm_sem_109_registration_and_tracker_contract() -> None:
  variant = registry_variant(CASE)
  assert variant["profile"] == PROFILE_109
  assert variant["app"] == "task-manager"
  assert variant["expected_state"] == {
    "benchmark_state_ids": ["TM-S10-PRE"],
    "routes": ["/tasks/active"],
  }
  assert variant["mutation_targets"] == [{
    "subject": "taskManager.tasks.activePanel",
    "mutation_property": "accessibleName",
  }]

  tracker = REPOSITORY_ROOT / "extension/benchmarks/case-tracker-extension.csv"
  with tracker.open(encoding="utf-8-sig", newline="") as handle:
    rows = [row for row in csv.DictReader(handle) if row["case_id"] == CASE]
  assert len(rows) == 1
  assert rows[0]["status"] == "implemented"
  assert rows[0]["violation_type"] == "landmark-purpose-mismatch"


async def _inspect(run):
  page = run.page
  panel = page.get_by_test_id("task-view-active")
  heading = (await page.locator("#task-view-heading").inner_text()).strip()
  aria_label = await panel.get_attribute("aria-label")
  aria_labelledby = await panel.get_attribute("aria-labelledby")
  computed_name = aria_label or heading
  task_titles = await panel.locator('[data-testid^="task-title-"]').all_inner_texts()
  return {
    "state": run.state.benchmark_state_id,
    "route": run.reached_route,
    "seeds": run.active_seed_ids,
    "tag": await panel.evaluate("element => element.tagName.toLowerCase()"),
    "aria_label": aria_label,
    "aria_labelledby": aria_labelledby,
    "heading": heading,
    "count": (await page.get_by_test_id("visible-task-count").inner_text()).strip(),
    "task_titles": tuple(title.strip() for title in task_titles),
    "active_current": await page.get_by_test_id("filter-active").get_attribute("aria-current"),
    "region_count": await page.get_by_role(
      "region", name=computed_name, exact=True
    ).count(),
  }


def test_tm_sem_109_browser_semantics_recovery_and_artifact_isolation(
  task_manager_spa,
  task_manager_browser,
  tmp_path,
) -> None:
  observed = {}
  artifact_root = tmp_path / CASE
  for label, profile in (
    ("clean", CLEAN),
    ("seeded", PROFILE_109),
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

  shared = {
    "state": "TM-S10-PRE",
    "route": "/tasks/active",
    "tag": "section",
    "heading": "Active tasks",
    "count": "2 active tasks visible",
    "task_titles": ("Prepare slide outline", "Review consent wording"),
    "active_current": "page",
    "region_count": 1,
  }
  clean = {
    **shared,
    "seeds": (),
    "aria_label": None,
    "aria_labelledby": "task-view-heading",
  }
  assert observed["clean"] == clean
  assert observed["seeded"] == {
    **shared,
    "seeds": (TASK_MANAGER_TM_SEM_109_SEED,),
    "aria_label": "Completed tasks",
    "aria_labelledby": None,
  }
  assert observed["clean-after-seeded"] == clean

  assert score(
    artifact_root / "clean",
    CASE,
    "clean",
    profile=PROFILE_109,
    candidate_type="landmark-purpose-mismatch",
  ) == (0, 0)
  assert score(
    artifact_root / "seeded",
    CASE,
    "seeded",
    profile=PROFILE_109,
    candidate_type="landmark-purpose-mismatch",
  ) == (1, 1)

  candidates = build_candidates(
    artifact_root / "seeded", "landmark-purpose-mismatch"
  )
  targets = [
    candidate for candidate in candidates
    if candidate["evidence"]["primary"]["landmark"]["tag"] == "section"
    and candidate["evidence"]["primary"]["landmark"]["accessible_name"]
      == "Completed tasks"
  ]
  assert len(targets) == 1
  target = targets[0]
  identity = target["evidence"]["supporting"]["landmark_identity_v1"]
  scoped = target["evidence"]["supporting"]["landmark_scoped_content_v1"]
  navigation = target["evidence"]["supporting"]["state_current_navigation_v1"]
  assert identity == {
    "schema_version": "landmark_identity_v1",
    "tag": "section",
    "explicit_role": None,
    "possible_exposed_role": "region",
    "accessible_name": "Completed tasks",
    "label_source": "aria-label",
    "aria_label": "Completed tasks",
    "aria_labelledby": "",
    "labelledby_text": "",
    "exposure_reason": "named section/region evidence",
  }
  assert any(item["text"] == "Active tasks" for item in scoped["contained_headings"])
  assert "2 active tasks visible" in scoped["contained_content_excerpt"]
  assert "Review consent wording" in scoped["contained_content_excerpt"]
  assert navigation == {
    "schema_version": "state_current_navigation_v1",
    "source_bucket": "links",
    "items": [
      {
        "kind": "link",
        "element_id": navigation["items"][0]["element_id"],
        "tag": "a",
        "role": None,
        "selector": "a:nth-of-type(1)",
        "text": "Active",
        "accessible_name": "Active",
        "href": "/tasks/active",
        "aria_current": "page",
        "visible": True,
        "navigation_landmark": {
          "element_id": navigation["items"][0]["navigation_landmark"]["element_id"],
          "tag": "nav",
          "role": "",
          "accessible_name": "Task filters",
          "selector": "nav:nth-of-type(1)",
        },
      }
    ],
    "truncated": False,
  }

  def score_navigation_counterfactual(label, mutate):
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
      profile=PROFILE_109,
      candidate_type="landmark-purpose-mismatch",
    )

  def active_link(context):
    return next(
      link for link in context["links"]
      if link.get("href") == "/tasks/active"
      and link.get("structure", {}).get("nearest_landmark", {}).get(
        "accessible_name"
      ) == "Task filters"
    )

  assert score_navigation_counterfactual(
    "active-not-current",
    lambda context: active_link(context).update({"aria_current": ""}),
  ) == (0, 0)
  assert score_navigation_counterfactual(
    "active-link-missing",
    lambda context: context.update({
      "links": [
        link for link in context["links"]
        if link.get("href") != "/tasks/active"
      ]
    }),
  ) == (0, 0)

  def mark_completed_current(context):
    active_link(context)["aria_current"] = ""
    next(
      link for link in context["links"]
      if link.get("href") == "/tasks/completed"
    )["aria_current"] = "page"

  assert score_navigation_counterfactual(
    "wrong-filter-current", mark_completed_current
  ) == (0, 0)

  def mark_unrelated_active_link_current(context):
    active_link(context)["aria_current"] = ""
    unrelated = json.loads(json.dumps(active_link(context)))
    unrelated.update({
      "element_id": "unrelated-active-link",
      "selector": '[data-testid="unrelated-active-link"]',
      "aria_current": "page",
    })
    unrelated["structure"]["nearest_landmark"].update({
      "element_id": "unrelated-navigation",
      "accessible_name": "Account navigation",
      "selector": '[data-testid="account-navigation"]',
    })
    context["links"].append(unrelated)

  assert score_navigation_counterfactual(
    "unrelated-navigation-current", mark_unrelated_active_link_current
  ) == (0, 0)

  counterfactuals = {
    "correct-name": lambda variant: variant["expected_evidence"]["attributes"].update(
      {"accessible_name": "Active tasks", "aria_label": "Active tasks"}
    ),
    "wrong-landmark": lambda variant: variant["expected_evidence"].update(
      {"selector_hint": '[data-testid="task-view-completed"]'}
    ),
    "wrong-role": lambda variant: variant["expected_evidence"]["candidate_evidence"]
      ["supporting"]["landmark_identity_v1"].update(
        {"possible_exposed_role": "search"}
      ),
    "wrong-route": lambda variant: variant["expected_state"].update(
      {"routes": ["/tasks/completed"]}
    ),
    "wrong-state": lambda variant: variant["expected_state"].update(
      {"benchmark_state_ids": ["TM-S10"]}
    ),
    "missing-active-heading": lambda variant: variant["expected_evidence"]
      ["candidate_evidence"]["supporting"]["landmark_scoped_content_v1"].update(
        {"contained_headings": [{"kind": "heading", "text": "Unknown tasks"}]}
      ),
    "missing-active-content": lambda variant: variant["expected_evidence"]
      ["attribute_contains"].update({"text": "No active tasks"}),
    "completed-context": lambda variant: variant["expected_evidence"]
      ["attribute_contains"].update({"text": "Archive crawl notes Completed"}),
    "missing-region-evidence": lambda variant: variant["expected_evidence"]
      ["candidate_evidence"]["supporting"]["landmark_identity_v1"].update(
        {"exposure_reason": "structural landmark evidence"}
      ),
  }
  for label, mutate in counterfactuals.items():
    assert score_counterfactual(
      artifact_root / "seeded",
      CASE,
      label,
      tmp_path,
      mutate,
      profile=PROFILE_109,
      candidate_type="landmark-purpose-mismatch",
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

  wrong_target_data = json.loads(json.dumps(contract_data))
  wrong_target_data["mutation_targets"] = ["filter-active"]
  wrong_target = contract_from_dict(wrong_target_data)
  assert validate_case(
    artifact_root / "clean", artifact_root / "seeded", wrong_target
  )["overall_status"] == "FAIL"

  tampered = artifact_root / "tampered-seeded"
  shutil.copytree(artifact_root / "seeded", tampered)
  dom_path = tampered / "states/state_0000/dom.html"
  dom = dom_path.read_text(encoding="utf-8")
  dom_path.write_text(
    dom.replace("Review consent wording", "Altered task content", 1),
    encoding="utf-8",
  )
  assert validate_case(
    artifact_root / "clean", tampered, contract
  )["overall_status"] == "FAIL"

  ax_tampered = artifact_root / "ax-tampered-seeded"
  shutil.copytree(artifact_root / "seeded", ax_tampered)
  ax_path = ax_tampered / "states/state_0000/aria_snapshot.json"
  ax = ax_path.read_text(encoding="utf-8")
  ax_path.write_text(
    ax.replace("Review consent wording", "Altered task content", 1),
    encoding="utf-8",
  )
  ax_report = validate_case(artifact_root / "clean", ax_tampered, contract)
  assert ax_report["overall_status"] == "FAIL"
  assert ax_report["ax_isolation_result"]["status"] == "FAIL"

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


def test_tm_sem_109_historical_profile_uses_the_generic_effect(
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
      panel = page.get_by_test_id("task-view-active")
      assert await panel.get_attribute("aria-label") == "Completed tasks"
      assert await panel.get_attribute("aria-labelledby") is None
      assert (await page.locator("#task-view-heading").inner_text()).strip() == "Active tasks"
      assert await page.get_by_role(
        "region", name="Completed tasks", exact=True
      ).count() == 1
      active = await page.evaluate("window.__ACCESSGRAPH_ACTIVE_SEMANTIC_SEEDS__")
      assert len(active) == 9
      assert "tm-sem-109-active-panel-name-completed-tasks" in active
    finally:
      await context.close()

  run_async(task_manager_browser, exercise())
