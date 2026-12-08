from __future__ import annotations

import copy
import csv
import json
import re
import shutil
from pathlib import Path

from extension.scripts.task_manager.runner import (
  TASK_MANAGER_TM_SEM_103_SEED,
)
from extension.tests.task_manager.helpers import (
  CLEAN,
  PROFILE_103,
  acquire_create_success_transition,
  build_candidates,
  registry_variant,
  run_async,
  score,
  score_counterfactual,
  score_existing_candidates,
)
from extension.tools.artifact_isolation import contract_from_dict, validate_case
from extension.tools.validate_artifact_contracts import (
  load_expected_case_ids,
  validate_manifest,
)


CASE = "tm-sem-103"
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
CONTRACT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/contracts/task-manager-review-pending/tm-sem-103.json"
)
MANIFEST_PATH = (
  REPOSITORY_ROOT / "extension/artifact_validation/task-manager-tm-sem-103-manifest.json"
)
COHORT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/cohorts/task-manager-tm-sem-103-review-pending.json"
)
ICON_TEST_ID = "task-priority-icon-task-outline-slides"
ICON_ALT = "Shopping cart illustration"
ICON_SOURCE_MARKER = "M10 17h12M16 9v14"


def test_tm_sem_103_registration_and_tracker_contract() -> None:
  variant = registry_variant(CASE)
  assert variant["profile"] == PROFILE_103
  assert variant["app"] == "task-manager"
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {
    "benchmark_state_ids": ["TM-S6"],
    "routes": ["/tasks"],
  }
  assert variant["mutation_targets"] == [{
    "subject": "taskManager.tasks.outlineSlidesPriorityIcon",
    "mutation_property": "alt",
  }]

  tracker = REPOSITORY_ROOT / "extension/benchmarks/case-tracker-extension.csv"
  with tracker.open(encoding="utf-8-sig", newline="") as handle:
    rows = [row for row in csv.DictReader(handle) if row["case_id"] == CASE]
  assert len(rows) == 1
  assert rows[0]["status"] == "implemented"
  assert rows[0]["violation_type"] == "image-alt-not-descriptive"


async def _inspect(run):
  page = run.page
  card = page.get_by_test_id("task-task-outline-slides")
  image = page.get_by_test_id(ICON_TEST_ID)
  image_count = await image.count()
  task_titles = await page.locator('[data-testid^="task-title-"]').all_inner_texts()
  return {
    "source_state": run.state.benchmark_state_id,
    "route": run.reached_route,
    "seeds": run.active_seed_ids,
    "title": (await page.get_by_test_id("task-title-task-outline-slides").inner_text()).strip(),
    "metadata": (await card.locator(".task-copy p").inner_text()).splitlines(),
    "image_count": image_count,
    "all_priority_images": await page.locator(
      '[data-testid^="task-priority-icon-"]'
    ).count(),
    "alt": await image.get_attribute("alt") if image_count else None,
    "src": await image.get_attribute("src") if image_count else None,
    "width": await image.get_attribute("width") if image_count else None,
    "height": await image.get_attribute("height") if image_count else None,
    "named_image_count": await page.get_by_role(
      "img", name=ICON_ALT, exact=True
    ).count(),
    "created_task_count": await page.get_by_test_id("task-task-created-1").count(),
    "task_titles": tuple(title.strip() for title in task_titles),
    "card_text": " ".join((await card.inner_text()).split()),
  }


def _assert_create_transition(run_dir: Path) -> None:
  transitions = json.loads((run_dir / "transitions.json").read_text(encoding="utf-8"))
  assert len(transitions) == 1
  assert transitions[0]["from"] == "state_0000"
  assert transitions[0]["to"] == "state_0001"
  action = transitions[0]["action"]
  assert action["text"] == "enter Draft benchmark note and activate Save"
  assert action["primary_trigger"]["data_testid"] == "create-task-dialog-save"
  assert action["preceding_operations"] == [{
    "type": "fill",
    "selector": '[data-testid="create-task-dialog-title-field"]',
    "data_testid": "create-task-dialog-title-field",
    "input_type": "text",
  }]
  source = json.loads(
    (run_dir / "states/state_0000/metadata.json").read_text(encoding="utf-8")
  )
  destination = json.loads(
    (run_dir / "states/state_0001/metadata.json").read_text(encoding="utf-8")
  )
  assert source["focused_acquisition"]["benchmark_state_id"] == "TM-S4"
  assert destination["focused_acquisition"]["benchmark_state_id"] == "TM-S6"
  assert destination["route"] == "/tasks"
  assert destination["parent_state"] == "state_0000"


def _copy_run(source: Path, destination: Path) -> Path:
  shutil.copytree(source, destination)
  shutil.rmtree(destination / "candidates", ignore_errors=True)
  shutil.rmtree(destination / "scores", ignore_errors=True)
  return destination


def _replace_once(path: Path, old: str, new: str) -> None:
  content = path.read_text(encoding="utf-8")
  assert old in content
  path.write_text(content.replace(old, new, 1), encoding="utf-8")


def _mutate_seeded_image_evidence(
  source: Path,
  destination: Path,
  mutate,
) -> Path:
  run_dir = _copy_run(source, destination)
  context_path = run_dir / "states/state_0001/accessibility_context.json"
  context = json.loads(context_path.read_text(encoding="utf-8"))
  matches = [
    image for image in context["images"]
    if ICON_SOURCE_MARKER in str(image.get("src") or "")
  ]
  assert len(matches) == 1
  mutate(run_dir, context, matches[0])
  context_path.write_text(json.dumps(context), encoding="utf-8")
  return run_dir


def _remove_target_dom_snippets(run_dir: Path) -> None:
  candidates_path = run_dir / "candidates/candidates.jsonl"
  candidates = [
    json.loads(line)
    for line in candidates_path.read_text(encoding="utf-8").splitlines()
    if line
  ]
  targets = [
    candidate for candidate in candidates
    if candidate["state_id"] == "state_0001"
    and candidate["evidence"]["primary"]["image"].get("data_testid") == ICON_TEST_ID
  ]
  assert len(targets) == 1
  targets[0]["evidence"]["dom_snippets"] = []
  candidates_path.write_text(
    "".join(f"{json.dumps(candidate)}\n" for candidate in candidates),
    encoding="utf-8",
  )


def test_tm_sem_103_browser_recovery_and_structural_isolation(
  task_manager_spa,
  task_manager_browser,
  tmp_path,
) -> None:
  observed = {}
  artifact_root = tmp_path / CASE
  for label, profile in (
    ("clean", CLEAN),
    ("seeded", PROFILE_103),
    ("clean-after-seeded", CLEAN),
  ):
    observed[label] = run_async(
      task_manager_browser,
      acquire_create_success_transition(
        task_manager_browser,
        task_manager_spa.base_url,
        artifact_root / label,
        profile=profile,
        inspect=_inspect,
      ),
    )

  shared = {
    "source_state": "TM-S4",
    "route": "/tasks",
    "title": "Prepare slide outline",
    "metadata": ["Active", "Priority: High", "Due: 2026-06-03"],
    "created_task_count": 1,
    "task_titles": (
      "Prepare slide outline",
      "Review consent wording",
      "Archive crawl notes",
      "Draft benchmark note",
    ),
    "card_text": (
      "Prepare slide outline Active Priority: High Due: 2026-06-03 "
      "Edit Delete"
    ),
  }
  clean = {
    **shared,
    "seeds": (),
    "image_count": 0,
    "all_priority_images": 0,
    "alt": None,
    "src": None,
    "width": None,
    "height": None,
    "named_image_count": 0,
  }
  assert observed["clean"] == clean
  assert observed["clean-after-seeded"] == clean
  seeded = observed["seeded"]
  assert seeded == {
    **shared,
    "seeds": (TASK_MANAGER_TM_SEM_103_SEED,),
    "image_count": 1,
    "all_priority_images": 1,
    "alt": ICON_ALT,
    "src": seeded["src"],
    "width": "24",
    "height": "24",
    "named_image_count": 1,
  }
  assert ICON_SOURCE_MARKER in seeded["src"]

  for label in ("clean", "seeded", "clean-after-seeded"):
    _assert_create_transition(artifact_root / label)

  assert score(
    artifact_root / "clean",
    CASE,
    "clean",
    profile=PROFILE_103,
    candidate_type="image-alt-not-descriptive",
  ) == (0, 0)
  assert score(
    artifact_root / "seeded",
    CASE,
    "seeded",
    profile=PROFILE_103,
    candidate_type="image-alt-not-descriptive",
  ) == (1, 1)

  candidates = build_candidates(
    artifact_root / "seeded", "image-alt-not-descriptive"
  )
  target = [
    item for item in candidates
    if item["state_id"] == "state_0001"
    and item["evidence"]["primary"]["image"]["alt"] == ICON_ALT
  ]
  assert len(target) == 1
  evidence = target[0]["evidence"]
  assert evidence["primary"]["image"]["data_testid"] == ICON_TEST_ID
  assert evidence["primary"]["image"]["accessible_name"] == ICON_ALT
  assert ICON_SOURCE_MARKER in evidence["primary"]["image"]["src"]
  assert evidence["supporting"]["context"] == {
    "nearby_text": "Active Priority: High",
    "parent_text": "ActivePriority: HighDue: 2026-06-03",
    "section_heading": "All tasks",
  }
  assert evidence["supporting"]["structure"]["nearest_heading"]["text"] == (
    "Prepare slide outline"
  )
  assert (
    evidence["supporting"]["image_alt_context_v1"]["target_image"]["data_testid"]
    == ICON_TEST_ID
  )

  counterfactuals = {
    "wrong-alt": lambda variant: variant["expected_evidence"]["attributes"].update(
      {"alt": "Shopping basket illustration"}
    ),
    "wrong-name": lambda variant: variant["expected_evidence"]["candidate_evidence"]
      ["primary"]["image"].update({"accessible_name": "Shopping basket illustration"}),
    "wrong-identity": lambda variant: variant["expected_evidence"]["attributes"].update(
      {"data_testid": "task-priority-icon-task-review-copy"}
    ),
    "wrong-source": lambda variant: variant["expected_evidence"]
      ["attribute_contains"].update({"src": "M4 4h24v24"}),
    "wrong-task": lambda variant: variant["expected_evidence"]["candidate_evidence"]
      ["supporting"]["structure"]["nearest_heading"].update(
        {"text": "Review consent wording"}
      ),
    "missing-high-priority": lambda variant: variant["expected_evidence"]
      ["candidate_evidence"]["supporting"]["context"].update(
        {"nearby_text": "Active Priority: Medium"}
      ),
    "wrong-task-title": lambda variant: variant["expected_evidence"]
      ["candidate_evidence"]["supporting"]["image_alt_context_v1"]
      ["local_context"].update({"nearest_heading": "Draft benchmark note"}),
    "wrong-route": lambda variant: variant["expected_state"].update(
      {"routes": ["/tasks/active"]}
    ),
    "wrong-state": lambda variant: variant["expected_state"].update(
      {"benchmark_state_ids": ["TM-S4"]}
    ),
    "missing-image-evidence": lambda variant: variant["expected_evidence"].update(
      {"bucket": "buttons"}
    ),
  }
  for label, mutate in counterfactuals.items():
    assert score_counterfactual(
      artifact_root / "seeded",
      CASE,
      label,
      tmp_path,
      mutate,
      profile=PROFILE_103,
      candidate_type="image-alt-not-descriptive",
    ) == (0, 0)

  seeded_run = artifact_root / "seeded"

  raw_html_removed = _mutate_seeded_image_evidence(
    seeded_run,
    artifact_root / "counterfactual-raw-html-removed",
    lambda _run, _context, image: image.update({"raw_html": ""}),
  )
  raw_candidates = build_candidates(raw_html_removed, "image-alt-not-descriptive")
  raw_target = next(
    candidate for candidate in raw_candidates
    if candidate["state_id"] == "state_0001"
    and candidate["evidence"]["primary"]["image"].get("data_testid") == ICON_TEST_ID
  )
  assert "raw_html" not in raw_target["evidence"]["primary"]["image"]
  assert raw_target["evidence"]["dom_snippets"] == []
  assert score_existing_candidates(
    raw_html_removed,
    CASE,
    "raw-html-removed",
    profile=PROFILE_103,
  ) == (1, 1)

  snippets_removed = _copy_run(
    seeded_run, artifact_root / "counterfactual-dom-snippets-removed"
  )
  build_candidates(snippets_removed, "image-alt-not-descriptive")
  _remove_target_dom_snippets(snippets_removed)
  assert score_existing_candidates(
    snippets_removed,
    CASE,
    "dom-snippets-removed",
    profile=PROFILE_103,
  ) == (1, 1)

  serialized_removed = _mutate_seeded_image_evidence(
    seeded_run,
    artifact_root / "counterfactual-serialized-fields-removed",
    lambda _run, _context, image: image.update({"raw_html": ""}),
  )
  build_candidates(serialized_removed, "image-alt-not-descriptive")
  _remove_target_dom_snippets(serialized_removed)
  assert score_existing_candidates(
    serialized_removed,
    CASE,
    "serialized-fields-removed",
    profile=PROFILE_103,
  ) == (1, 1)

  def wrong_identity(_run, _context, image):
    image["data_testid"] = "task-priority-icon-other"

  def missing_identity(_run, _context, image):
    image["data_testid"] = None

  def correct_identity_on_other_image(_run, context, image):
    image["data_testid"] = "task-priority-icon-other"
    decoy = copy.deepcopy(image)
    decoy.update({
      "element_id": "e_unrelated_image",
      "selector": "img#unrelated",
      "xpath": "/html[1]/body[1]/img[1]",
      "data_testid": ICON_TEST_ID,
      "text": "Unrelated illustration",
      "accessible_name": "Unrelated illustration",
      "alt": "Unrelated illustration",
      "src": "unrelated.svg",
      "raw_html": f'<img data-testid="{ICON_TEST_ID}" alt="Unrelated illustration">',
    })
    context["images"].append(decoy)

  def different_high_priority_task(_run, _context, image):
    image["structure"]["nearest_heading"] = {
      "element_id": "e_other_high_task",
      "tag": "h3",
      "text": "Other high-priority task",
      "selector": "h3#other-high-task",
    }

  def wrong_source(_run, _context, image):
    image["src"] = str(image["src"]).replace(ICON_SOURCE_MARKER, "M4 4h24v24")

  def wrong_alt(_run, _context, image):
    image.update({
      "alt": "Shopping basket illustration",
      "accessible_name": "Shopping basket illustration",
      "text": "Shopping basket illustration",
    })

  def wrong_priority(_run, _context, image):
    image["context"].update({
      "nearby_text": "Active Priority: Medium",
      "parent_text": "ActivePriority: MediumDue: 2026-06-03",
    })

  def wrong_route(run_dir, _context, _image):
    path = run_dir / "states/state_0001/metadata.json"
    metadata = json.loads(path.read_text(encoding="utf-8"))
    metadata["route"] = "/tasks/active"
    path.write_text(json.dumps(metadata), encoding="utf-8")

  def wrong_state(run_dir, _context, _image):
    path = run_dir / "states/state_0001/metadata.json"
    metadata = json.loads(path.read_text(encoding="utf-8"))
    metadata["focused_acquisition"]["benchmark_state_id"] = "TM-S4"
    path.write_text(json.dumps(metadata), encoding="utf-8")

  evidence_counterfactuals = {
    "structured-wrong-identity": wrong_identity,
    "structured-missing-identity": missing_identity,
    "identity-on-other-image": correct_identity_on_other_image,
    "different-high-priority-task": different_high_priority_task,
    "evidence-wrong-source": wrong_source,
    "evidence-wrong-alt": wrong_alt,
    "evidence-wrong-priority": wrong_priority,
    "evidence-wrong-route": wrong_route,
    "evidence-wrong-state": wrong_state,
  }
  for label, mutate in evidence_counterfactuals.items():
    counterfactual = _mutate_seeded_image_evidence(
      seeded_run,
      artifact_root / f"counterfactual-{label}",
      mutate,
    )
    assert score(
      counterfactual,
      CASE,
      label,
      profile=PROFILE_103,
      candidate_type="image-alt-not-descriptive",
    ) == (0, 0)

  contract = contract_from_dict(json.loads(CONTRACT_PATH.read_text(encoding="utf-8")))
  report = validate_case(artifact_root / "clean", artifact_root / "seeded", contract)
  assert report["overall_status"] == "PASS"
  assert report["capture_identity"]["status"] == "PASS"
  assert report["target_coverage"]["status"] == "PASS"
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

  dom_relative = Path("states/state_0001/dom.html")
  ax_relative = Path("states/state_0001/aria_snapshot.json")
  icon_pattern = r'<img alt="Shopping cart illustration"[^>]+>'
  seeded_dom = (seeded_run / dom_relative).read_text(encoding="utf-8")
  icon = re.search(icon_pattern, seeded_dom)
  assert icon is not None
  icon_html = icon.group(0)

  dom_mutations = {
    "additional-image": lambda text: text.replace(
      "</p><h1>Task Manager</h1>",
      '<img alt="Unrelated image" src="unrelated.svg"></p><h1>Task Manager</h1>',
      1,
    ),
    "different-task": lambda text: text.replace(icon_html, "", 1).replace(
      '<h3 id="task-title-task-review-copy" data-testid="task-title-task-review-copy">Review consent wording</h3><p>',
      '<h3 id="task-title-task-review-copy" data-testid="task-title-task-review-copy">Review consent wording</h3><p>' + icon_html,
      1,
    ),
    "wrong-source": lambda text: text.replace(ICON_SOURCE_MARKER, "M4 4h24v24", 1),
    "wrong-alt": lambda text: text.replace(ICON_ALT, "Shopping basket illustration", 1),
    "duplicate-image": lambda text: text.replace(
      icon_html,
      icon_html + icon_html.replace(ICON_TEST_ID, f"{ICON_TEST_ID}-copy"),
      1,
    ),
    "missing-image": lambda text: text.replace(
      icon_html,
      f'<span data-testid="{ICON_TEST_ID}"></span>',
      1,
    ),
    "unrelated-text": lambda text: text.replace(
      "Review consent wording", "Review altered wording", 1
    ),
  }
  for label, mutate in dom_mutations.items():
    tampered = _copy_run(seeded_run, artifact_root / f"tampered-{label}")
    path = tampered / dom_relative
    changed = mutate(path.read_text(encoding="utf-8"))
    assert changed != seeded_dom
    path.write_text(changed, encoding="utf-8")
    assert validate_case(artifact_root / "clean", tampered, contract)[
      "overall_status"
    ] == "FAIL"

  ax_tampered = _copy_run(seeded_run, artifact_root / "tampered-ax")
  ax_path = ax_tampered / ax_relative
  ax_data = json.loads(ax_path.read_text(encoding="utf-8"))
  ax_data["raw"] += '\n- img "Unrelated image"'
  ax_path.write_text(json.dumps(ax_data), encoding="utf-8")
  assert validate_case(artifact_root / "clean", ax_tampered, contract)[
    "overall_status"
  ] == "FAIL"

  route_tampered = _copy_run(seeded_run, artifact_root / "tampered-route")
  metadata_path = route_tampered / "states/state_0001/metadata.json"
  metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
  metadata["route"] = "/tasks/active"
  metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
  assert validate_case(artifact_root / "clean", route_tampered, contract)[
    "overall_status"
  ] == "FAIL"

  state_tampered = _copy_run(seeded_run, artifact_root / "tampered-state")
  metadata_path = state_tampered / "states/state_0001/metadata.json"
  metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
  metadata["focused_acquisition"]["benchmark_state_id"] = "TM-S4"
  metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
  assert validate_case(artifact_root / "clean", state_tampered, contract)[
    "overall_status"
  ] == "FAIL"

  profile_tampered = _copy_run(seeded_run, artifact_root / "tampered-profile")
  acquisition_path = profile_tampered / "task_manager_acquisition.json"
  acquisition = json.loads(acquisition_path.read_text(encoding="utf-8"))
  acquisition["launch"]["profile_value"] = None
  acquisition_path.write_text(json.dumps(acquisition), encoding="utf-8")
  assert validate_case(artifact_root / "clean", profile_tampered, contract)[
    "overall_status"
  ] == "FAIL"


def test_tm_sem_103_historical_profile_uses_the_generic_effect(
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
      image = page.get_by_test_id(ICON_TEST_ID)
      assert await image.count() == 1
      assert await image.get_attribute("alt") == ICON_ALT
      assert ICON_SOURCE_MARKER in await image.get_attribute("src")
      assert await page.locator('[data-testid^="task-priority-icon-"]').count() == 1
      active = await page.evaluate("window.__ACCESSGRAPH_ACTIVE_SEMANTIC_SEEDS__")
      assert len(active) == 9
      assert "tm-sem-103-task-priority-icon-alt-shopping-cart" in active
    finally:
      await context.close()

  run_async(task_manager_browser, exercise())
