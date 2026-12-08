from __future__ import annotations

import csv
import hashlib
import json
import shutil
from pathlib import Path

from extension.scripts.task_manager.runner import (
  TASK_MANAGER_TM_SEM_110_SEED,
  open_task_manager_run,
)
from extension.tests.task_manager.helpers import (
  CLEAN,
  PROFILE_014,
  PROFILE_110,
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


CASE = "tm-sem-110"
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
CONTRACT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/contracts/task-manager-review-pending/tm-sem-110.json"
)
MANIFEST_PATH = (
  REPOSITORY_ROOT / "extension/artifact_validation/task-manager-tm-sem-110-manifest.json"
)
COHORT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/cohorts/task-manager-tm-sem-110-review-pending.json"
)


def test_tm_sem_110_registration_tracker_and_artifact_status() -> None:
  variant = registry_variant(CASE)
  assert variant["profile"] == PROFILE_110
  assert variant["app"] == "task-manager"
  assert variant["expected_state"] == {
    "benchmark_state_ids": ["TM-S1"],
    "routes": ["/tasks/active"],
  }
  assert variant["mutation_targets"] == [{
    "subject": "taskManager.filters.currentPageIndicator",
    "mutation_property": "ariaCurrentFilterId",
  }]

  tracker = REPOSITORY_ROOT / "extension/benchmarks/case-tracker-extension.csv"
  with tracker.open(encoding="utf-8-sig", newline="") as handle:
    rows = [row for row in csv.DictReader(handle) if row["case_id"] == CASE]
  assert len(rows) == 1
  assert rows[0]["status"] == "implemented"
  assert rows[0]["violation_type"] == "aria-state-mismatch"
  assert "TM-S1" in rows[0]["notes"]

  contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
  assert contract["draft_review"]["status"] == "review-pending"
  assert contract["effects"] == [{
    "seed_id": CASE,
    "subject_id": "taskManager.filters.currentPageIndicator",
    "property": "ariaCurrentFilterId",
    "value": "completed",
  }]


async def _inspect(run):
  page = run.page
  links = {}
  for filter_id in ("all", "active", "completed"):
    link = page.get_by_test_id(f"filter-{filter_id}")
    links[filter_id] = {
      "text": (await link.inner_text()).strip(),
      "href": await link.get_attribute("href"),
      "aria_current": await link.get_attribute("aria-current"),
      "class": await link.get_attribute("class"),
    }
  tasks = tuple(
    await page.locator('[data-testid^="task-title-"]').all_inner_texts()
  )
  return {
    "state": run.state.benchmark_state_id,
    "route": run.reached_route,
    "seeds": run.active_seed_ids,
    "links": links,
    "heading": (await page.locator("#task-view-heading").inner_text()).strip(),
    "visible_count": (
      await page.get_by_test_id("visible-task-count").inner_text()
    ).strip(),
    "tasks": tasks,
  }


def _sha256(path: Path) -> str:
  return hashlib.sha256(path.read_bytes()).hexdigest()


def test_tm_sem_110_browser_recovery_counterfactuals_and_artifact_isolation(
  task_manager_spa,
  task_manager_browser,
  tmp_path,
) -> None:
  artifact_root = tmp_path / CASE
  observed = {}
  for label, profile in (
    ("clean", CLEAN),
    ("seeded", PROFILE_110),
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
    "heading": "Active tasks",
    "visible_count": "2 active tasks visible",
    "tasks": ("Prepare slide outline", "Review consent wording"),
  }
  clean_links = {
    "all": {
      "text": "All", "href": "/tasks", "aria_current": None,
      "class": "filter-link",
    },
    "active": {
      "text": "Active", "href": "/tasks/active", "aria_current": "page",
      "class": "filter-link active",
    },
    "completed": {
      "text": "Completed", "href": "/tasks/completed", "aria_current": None,
      "class": "filter-link",
    },
  }
  seeded_links = {
    **clean_links,
    "active": {**clean_links["active"], "aria_current": None},
    "completed": {**clean_links["completed"], "aria_current": "page"},
  }
  clean = {**shared, "seeds": (), "links": clean_links}
  assert observed["clean"] == clean
  assert observed["seeded"] == {
    **shared,
    "seeds": (TASK_MANAGER_TM_SEM_110_SEED,),
    "links": seeded_links,
  }
  assert observed["clean-after-seeded"] == clean

  sibling = run_async(task_manager_browser, acquire(
    task_manager_browser,
    task_manager_spa.base_url,
    artifact_root / "tm-sem-014-profile",
    profile=PROFILE_014,
    target_state="active",
    inspect=_inspect,
  ))
  assert sibling["links"] == clean_links

  genuine_completed = run_async(task_manager_browser, acquire(
    task_manager_browser,
    task_manager_spa.base_url,
    artifact_root / "genuine-completed",
    profile=CLEAN,
    target_state="completed",
    inspect=_inspect,
  ))
  assert genuine_completed["links"]["completed"]["aria_current"] == "page"
  assert genuine_completed["links"]["completed"]["class"] == "filter-link active"

  assert score(
    artifact_root / "clean", CASE, "clean",
    profile=PROFILE_110, candidate_type="aria-state-mismatch",
  ) == (0, 0)
  assert score(
    artifact_root / "seeded", CASE, "seeded",
    profile=PROFILE_110, candidate_type="aria-state-mismatch",
  ) == (1, 1)
  assert score(
    artifact_root / "genuine-completed", CASE, "genuine-completed",
    profile=PROFILE_110, candidate_type="aria-state-mismatch",
  ) == (0, 0)

  candidates = build_candidates(artifact_root / "seeded", "aria-state-mismatch")
  targets = [
    candidate for candidate in candidates
    if candidate["evidence"]["primary"]["aria_state"]["href"]
      == "/tasks/completed"
    and candidate["evidence"]["primary"]["aria_state"]["text"] == "Completed"
  ]
  assert len(targets) == 1
  context = targets[0]["evidence"]["supporting"]["aria_state_context_v1"]
  assert context["current_item_context"]["current_item"]["state_attributes"] == {
    "aria_current": "page",
  }
  active_peer = next(
    item for item in context["current_item_context"]["peer_items"]
    if item["href"] == "/tasks/active"
  )
  assert active_peer["state_attributes"] == {}
  assert context["current_item_context"]["page"]["title"] == (
    "Active tasks | Task Manager Benchmark"
  )

  counterfactuals = {
    "wrong-link-identity": lambda variant: variant["expected_evidence"]
      .update({"selector_hint": '[data-testid="filter-all"]'}),
    "wrong-active-peer": lambda variant: variant["expected_evidence"]["peer_state"]
      .update({"selector_hint": '[data-testid="filter-all"]'}),
    "active-peer-also-current": lambda variant: variant["expected_evidence"]
      ["peer_state"].update({
        "state_attributes": {"aria_current": "page"},
        "absent_state_attributes": [],
      }),
    "wrong-heading": lambda variant: variant["expected_evidence"]
      ["candidate_evidence"]["supporting"]["aria_state_context_v1"]
      ["current_item_context"].update({
        "headings": [{"tag": "h2", "text": "Completed tasks"}],
      }),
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
      profile=PROFILE_110,
      candidate_type="aria-state-mismatch",
    ) == (0, 0)

  def score_evidence_counterfactual(label, mutate):
    counterfactual = artifact_root / label
    shutil.copytree(artifact_root / "seeded", counterfactual)
    context_path = counterfactual / "states/state_0000/accessibility_context.json"
    accessibility_context = json.loads(context_path.read_text(encoding="utf-8"))
    mutate(accessibility_context)
    context_path.write_text(json.dumps(accessibility_context), encoding="utf-8")
    return score(
      counterfactual,
      CASE,
      label,
      profile=PROFILE_110,
      candidate_type="aria-state-mismatch",
    )

  def mark_active_current(accessibility_context):
    for bucket in ("links", "focusables", "visual_cues"):
      for item in accessibility_context.get(bucket, []):
        if item.get("href") == "/tasks/active":
          item["aria_current"] = "page"

  assert score_evidence_counterfactual(
    "both-links-current", mark_active_current
  ) == (0, 0)

  def remove_active_peer(accessibility_context):
    for bucket in ("links", "focusables", "visual_cues"):
      accessibility_context[bucket] = [
        item for item in accessibility_context.get(bucket, [])
        if item.get("href") != "/tasks/active"
      ]

  assert score_evidence_counterfactual(
    "missing-active-peer", remove_active_peer
  ) == (0, 0)

  def remove_active_styling(accessibility_context):
    for bucket in ("links", "focusables", "visual_cues"):
      for item in accessibility_context.get(bucket, []):
        if item.get("href") == "/tasks/active":
          item["raw_html"] = str(item.get("raw_html") or "").replace(
            "filter-link active", "filter-link"
          )

  assert score_evidence_counterfactual(
    "active-not-visually-selected", remove_active_styling
  ) == (0, 0)

  def remove_task_heading(accessibility_context):
    accessibility_context["headings"] = [
      item for item in accessibility_context.get("headings", [])
      if item.get("text") != "Prepare slide outline"
    ]

  assert score_evidence_counterfactual(
    "missing-active-task-context", remove_task_heading
  ) == (0, 0)

  contract_data = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
  contract = contract_from_dict(contract_data)
  report = validate_case(artifact_root / "clean", artifact_root / "seeded", contract)
  assert report["overall_status"] == "PASS"
  assert report["capture_identity"]["status"] == "PASS"
  assert report["dom_isolation_result"]["status"] == "PASS"
  assert report["ax_isolation_result"]["status"] == "PASS"
  assert report["unexpected_differences"] == []
  assert _sha256(
    artifact_root / "clean/states/state_0000/screenshot.png"
  ) == _sha256(artifact_root / "seeded/states/state_0000/screenshot.png")

  expected = load_expected_case_ids(COHORT_PATH)
  batch = validate_manifest(MANIFEST_PATH, tmp_path, expected)
  assert batch["case_count"] == 1
  assert batch["cases"] == {CASE: "PASS"}
  assert validate_case(
    artifact_root / "clean", artifact_root / "clean", contract
  )["overall_status"] == "FAIL"


def test_tm_sem_110_preserves_filter_navigation_behavior(
  task_manager_spa,
  task_manager_browser,
) -> None:
  _, browser = task_manager_browser

  async def exercise() -> None:
    async with open_task_manager_run(
      browser,
      base_url=task_manager_spa.base_url,
      profile=PROFILE_110,
      target_state="active",
    ) as run:
      page = run.page
      await page.get_by_test_id("filter-completed").click()
      await page.wait_for_url("**/tasks/completed")
      assert (await page.locator("#task-view-heading").inner_text()).strip() == (
        "Completed tasks"
      )
      assert await page.get_by_test_id("filter-completed").get_attribute(
        "class"
      ) == "filter-link active"

      await page.get_by_test_id("filter-active").click()
      await page.wait_for_url("**/tasks/active")
      assert (await page.locator("#task-view-heading").inner_text()).strip() == (
        "Active tasks"
      )
      assert await page.get_by_test_id("filter-active").get_attribute(
        "class"
      ) == "filter-link active"
      assert await page.get_by_test_id("filter-active").get_attribute(
        "aria-current"
      ) is None
      assert await page.get_by_test_id("filter-completed").get_attribute(
        "aria-current"
      ) == "page"

  run_async(task_manager_browser, exercise())
