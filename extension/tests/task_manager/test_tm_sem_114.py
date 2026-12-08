from __future__ import annotations

import csv
import hashlib
import json
import shutil
from pathlib import Path

from extension.scripts.task_manager.runner import (
  TASK_MANAGER_TM_SEM_114_SEED,
  reach_create_success,
)
from extension.tests.task_manager.helpers import (
  CLEAN,
  PROFILE_004,
  PROFILE_114,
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


CASE = "tm-sem-114"
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
CONTRACT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/contracts/task-manager-review-pending/tm-sem-114.json"
)
MANIFEST_PATH = (
  REPOSITORY_ROOT / "extension/artifact_validation/task-manager-tm-sem-114-manifest.json"
)
COHORT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/cohorts/task-manager-tm-sem-114-review-pending.json"
)


def test_tm_sem_114_registration_tracker_and_historical_boundary() -> None:
  variant = registry_variant(CASE)
  assert variant["profile"] == PROFILE_114
  assert variant["app"] == "task-manager"
  assert variant["expected_state"] == {
    "benchmark_state_ids": ["TM-S6"],
    "routes": ["/tasks"],
  }
  assert variant["mutation_targets"] == [{
    "subject": "taskManager.tasks.allPanel",
    "mutation_property": "role",
  }]
  assert "negative predicate" in variant["expected_evidence"]["context"][
    "purpose_evidence"
  ]

  tracker = REPOSITORY_ROOT / "extension/benchmarks/case-tracker-extension.csv"
  with tracker.open(encoding="utf-8-sig", newline="") as handle:
    rows = list(csv.DictReader(handle))
  matches = [row for row in rows if row["case_id"] == CASE]
  assert len(matches) == 1
  assert matches[0]["status"] == "implemented"
  assert matches[0]["violation_type"] == "landmark-purpose-mismatch"
  assert "tm-sem-105-summary-role-search" in matches[0]["notes"]
  assert not any(row["case_id"] == "tm-sem-105" for row in rows)

  contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
  assert contract["draft_review"]["status"] == "review-pending"
  assert contract["effects"] == [{
    "seed_id": CASE,
    "subject_id": "taskManager.tasks.allPanel",
    "property": "role",
    "value": "search",
  }]


async def _chromium_ax_role_and_name(page, selector: str) -> tuple[str, str]:
  session = await page.context.new_cdp_session(page)
  try:
    evaluated = await session.send("Runtime.evaluate", {
      "expression": f"document.querySelector({json.dumps(selector)})",
      "returnByValue": False,
    })
    object_id = evaluated["result"]["objectId"]
    result = await session.send("Accessibility.getPartialAXTree", {
      "objectId": object_id,
      "fetchRelatives": False,
    })
    node = next(item for item in result["nodes"] if not item.get("ignored"))
    return node["role"]["value"], node["name"]["value"]
  finally:
    await session.detach()


async def _inspect(run):
  page = run.page
  panel = page.get_by_test_id("task-view-all")
  heading = (await page.locator("#task-view-heading").inner_text()).strip()
  task_titles = tuple(
    item.strip()
    for item in await panel.locator('[data-testid^="task-title-"]').all_inner_texts()
  )
  role = await panel.get_attribute("role")
  exposed_role = "search" if role == "search" else "region"
  return {
    "state": "TM-S6",
    "route": run.reached_route,
    "seeds": run.active_seed_ids,
    "tag": await panel.evaluate("element => element.tagName.toLowerCase()"),
    "role": role,
    "aria_label": await panel.get_attribute("aria-label"),
    "aria_labelledby": await panel.get_attribute("aria-labelledby"),
    "heading": heading,
    "count": (await page.get_by_test_id("visible-task-count").inner_text()).strip(),
    "task_titles": task_titles,
    "create_name": await page.get_by_test_id("create-task-button").inner_text(),
    "current_filter": await page.locator(
      '[data-testid^="filter-"][aria-current="page"]'
    ).get_attribute("data-testid"),
    "summary": (
      (await page.get_by_test_id("summary-total").inner_text()).strip(),
      (await page.get_by_test_id("summary-active").inner_text()).strip(),
      (await page.get_by_test_id("summary-completed").inner_text()).strip(),
    ),
    "dialog_count": await page.get_by_role("dialog").count(),
    "search_ui_count": await page.locator(
      'input[type="search"], [role="searchbox"], search'
    ).count(),
    "playwright_role_count": await page.get_by_role(
      exposed_role, name="All tasks", exact=True
    ).count(),
    "ax": await _chromium_ax_role_and_name(page, '[data-testid="task-view-all"]'),
  }


def _sha256(path: Path) -> str:
  return hashlib.sha256(path.read_bytes()).hexdigest()


def _make_search_context_counterfactual(source: Path, destination: Path) -> None:
  shutil.copytree(source, destination)
  shutil.rmtree(destination / "candidates", ignore_errors=True)
  shutil.rmtree(destination / "scores", ignore_errors=True)
  context_path = destination / "states/state_0001/accessibility_context.json"
  context = json.loads(context_path.read_text(encoding="utf-8"))
  target = next(
    item for item in context["landmarks"]
    if 'data-testid="task-view-all"' in item.get("raw_html", "")
  )
  target.update({
    "accessible_name": "Search tasks",
    "aria_labelledby": "task-view-heading",
    "text": "Search tasks Search by title Search",
    "text_sample": "Search tasks Search by title Search",
  })
  target["context"]["section_heading"] = "Search tasks"
  for heading in context["headings"]:
    if heading.get("id") == "task-view-heading" or heading.get("text") == "All tasks":
      heading["text"] = "Search tasks"
  for button in context["buttons"]:
    if button.get("text") == "Create task":
      button["text"] = "Search"
      button["accessible_name"] = "Search"
  context_path.write_text(json.dumps(context), encoding="utf-8")


def test_tm_sem_114_browser_recovery_counterfactuals_and_artifact_isolation(
  task_manager_spa,
  task_manager_browser,
  tmp_path,
) -> None:
  artifact_root = tmp_path / CASE
  observed = {}
  for label, profile in (
    ("clean", CLEAN),
    ("seeded", PROFILE_114),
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
    "tag": "section",
    "aria_label": None,
    "aria_labelledby": "task-view-heading",
    "heading": "All tasks",
    "count": "4 total tasks visible",
    "task_titles": (
      "Prepare slide outline",
      "Review consent wording",
      "Archive crawl notes",
      "Draft benchmark note",
    ),
    "create_name": "Create task",
    "current_filter": "filter-all",
    "summary": ("4", "3", "1"),
    "dialog_count": 0,
    "search_ui_count": 0,
    "playwright_role_count": 1,
  }
  clean = {
    **shared,
    "seeds": (),
    "role": None,
    "ax": ("region", "All tasks"),
  }
  assert observed["clean"] == clean
  assert observed["seeded"] == {
    **shared,
    "seeds": (TASK_MANAGER_TM_SEM_114_SEED,),
    "role": "search",
    "ax": ("search", "All tasks"),
  }
  assert observed["clean-after-seeded"] == clean

  sibling = run_async(task_manager_browser, acquire_create_success_transition(
    task_manager_browser,
    task_manager_spa.base_url,
    artifact_root / "sibling-profile",
    profile=PROFILE_004,
    inspect=_inspect,
  ))
  assert sibling["role"] is None
  assert sibling["ax"] == ("region", "All tasks")

  assert score(
    artifact_root / "clean", CASE, "clean",
    profile=PROFILE_114, candidate_type="landmark-purpose-mismatch",
  ) == (0, 0)
  assert score(
    artifact_root / "seeded", CASE, "seeded",
    profile=PROFILE_114, candidate_type="landmark-purpose-mismatch",
  ) == (1, 1)

  candidates = build_candidates(
    artifact_root / "seeded", "landmark-purpose-mismatch"
  )
  targets = [
    item for item in candidates
    if item["evidence"]["primary"]["landmark"].get("role") == "search"
    and item["evidence"]["primary"]["landmark"].get("accessible_name") == "All tasks"
  ]
  assert len(targets) == 1
  target = targets[0]
  identity = target["evidence"]["supporting"]["landmark_identity_v1"]
  scoped = target["evidence"]["supporting"]["landmark_scoped_content_v1"]
  assert identity == {
    "schema_version": "landmark_identity_v1",
    "tag": "section",
    "explicit_role": "search",
    "possible_exposed_role": "search",
    "accessible_name": "All tasks",
    "label_source": "aria-labelledby",
    "aria_label": "",
    "aria_labelledby": "task-view-heading",
    "labelledby_text": "All tasks",
    "exposure_reason": "explicit role evidence",
  }
  assert any(item["text"] == "All tasks" for item in scoped["contained_headings"])
  assert any(item["text"] == "Create task" for item in scoped["contained_controls"])
  assert "4 total tasks visible" in scoped["contained_content_excerpt"]
  assert "Draft benchmark note" in scoped["contained_content_excerpt"]

  genuine_search = artifact_root / "genuine-search-context"
  _make_search_context_counterfactual(artifact_root / "seeded", genuine_search)
  assert score(
    genuine_search, CASE, "genuine-search-context",
    profile=PROFILE_114, candidate_type="landmark-purpose-mismatch",
  ) == (0, 0)

  counterfactuals = {
    "wrong-section": lambda variant: variant["expected_evidence"].update(
      {"selector_hint": '[data-testid="task-view-active"]'}
    ),
    "wrong-role": lambda variant: variant["expected_evidence"]["attributes"].update(
      {"role": "navigation"}
    ),
    "missing-name": lambda variant: variant["expected_evidence"]["attributes"].update(
      {"accessible_name": ""}
    ),
    "contradictory-heading": lambda variant: variant["expected_evidence"]
      ["candidate_evidence"]["supporting"]["landmark_scoped_content_v1"].update(
        {"contained_headings": [{"kind": "heading", "text": "Search tasks"}]}
      ),
    "missing-task-context": lambda variant: variant["expected_evidence"]
      ["attribute_contains"].update({"text": "No task records"}),
    "missing-create-action": lambda variant: variant["expected_evidence"]
      ["candidate_evidence"]["supporting"]["landmark_scoped_content_v1"].update(
        {"contained_controls": [{"kind": "button", "tag": "button", "text": "Search"}]}
      ),
    "wrong-route": lambda variant: variant["expected_state"].update(
      {"routes": ["/tasks/active"]}
    ),
    "wrong-state": lambda variant: variant["expected_state"].update(
      {"benchmark_state_ids": ["TM-S0"]}
    ),
    "incomplete-identity": lambda variant: variant["expected_evidence"]
      ["candidate_evidence"]["supporting"]["landmark_identity_v1"].update(
        {"labelledby_text": ""}
      ),
  }
  for label, mutate in counterfactuals.items():
    assert score_counterfactual(
      artifact_root / "seeded",
      CASE,
      label,
      tmp_path,
      mutate,
      profile=PROFILE_114,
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


def test_tm_sem_114_preserves_frozen_historical_profile(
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
      await reach_create_success(page, task_manager_spa.base_url)
      active = await page.evaluate("window.__ACCESSGRAPH_ACTIVE_SEMANTIC_SEEDS__")
      assert len(active) == 9
      assert "tm-sem-105-summary-role-search" in active
      assert CASE not in active
      assert await page.locator('.summary-counts[role="search"]').count() == 1
      assert await page.locator('[data-testid="task-view-all"][role]').count() == 0
    finally:
      await context.close()

  run_async(task_manager_browser, exercise())
