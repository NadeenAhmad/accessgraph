"""Readiness checks using live in-memory observations, not artifact acquisition."""
from __future__ import annotations

import asyncio
import csv
import json
from contextlib import asynccontextmanager
from types import SimpleNamespace
from urllib.parse import urlsplit

import pytest

import extension.scripts.backward_transition_capture as cohort
import extension.scripts.task_manager.runner as tm
import extension.tests.course_portal.helpers as course_helpers
import extension.tools.graph_references as reference_tools
import src.crawler.state.focused_run as focused_run
from extension.tests.course_portal.helpers import course_spa, course_browser  # noqa: F401
from extension.tests.task_manager.conftest import task_manager_spa, task_manager_browser  # noqa: F401
from extension.tests.task_manager.helpers import validate_backward_case_manifest
from extension.tools.artifact_isolation import (
  _check_provenance, _dom_fact_value, _index_dom, _normalise_ax,
  _replace_exact_ax_block, compare_dom, contract_from_dict,
)
from extension.tools.graph_references import load_graph_reference_recipes
from extension.tools.validate_artifact_contracts import (
  load_expected_case_ids, load_graph_validation_requirements, validate_manifest,
)
from src.analysis.evaluation.benchmark_registry import load_benchmark_registry
from src.crawler.state.focused_run import FocusedStateRecord
from src.crawler.state.state_extractor import _capture_primary_screenshot


PLAN = cohort.load_plan()
CASES = {case["case_id"]: case for case in PLAN["cases"]}


def _contract(case):
  return contract_from_dict(json.loads((cohort.COHORT / case["contract"]).read_text(encoding="utf-8")))


def test_cp_sem_066_screenshot_preserves_inline_style_identity(course_browser, tmp_path):
  loop, browser = course_browser

  async def exercise():
    page = await browser.new_page()
    try:
      await page.set_content(
        '<main><input id="name" value="Example"><input type="email"><input type="text">'
        '<input type="number"><input type="number"><input type="checkbox">'
        '<select><option>May</option></select><button>Save and continue</button></main>'
      )
      before = await page.content()
      before_ax = await page.locator("body").aria_snapshot()
      assert await page.locator("input[style]").count() == 0
      mode = await _capture_primary_screenshot(cohort._CaretPreservingPage(page), tmp_path / "synthetic.png")
      assert mode == "full_page"
      assert await page.locator("input[style]").count() == 0
      assert await page.content() == before
      assert await page.locator("body").aria_snapshot() == before_ax
      assert (tmp_path / "synthetic.png").stat().st_size > 0
    finally:
      await page.close()

  loop.run_until_complete(exercise())


def test_replacement_capture_selects_only_cp_sem_066(monkeypatch, tmp_path):
  recapture = json.loads(cohort.RECAPTURE_PLAN.read_bytes())
  recapture["browser_version"] = "test-browser"
  captured, bindings = [], []

  async def close():
    pass

  async def launch(**kwargs):
    return SimpleNamespace(version="test-browser", close=close)

  @asynccontextmanager
  async def manager():
    yield SimpleNamespace(chromium=SimpleNamespace(launch=launch))

  async def capture(browser, base_url, case, side, run_dir):
    captured.append((case["case_id"], side, run_dir.relative_to(tmp_path).as_posix()))

  def bind(run_dir, provenance, **identity):
    bindings.append((run_dir.relative_to(tmp_path).as_posix(), identity))

  monkeypatch.setattr("playwright.async_api.async_playwright", manager)
  monkeypatch.setattr(cohort, "capture_course_case", capture)
  monkeypatch.setattr(cohort, "_verify_build", lambda *args: None)
  monkeypatch.setattr(cohort, "_bind_run", bind)
  monkeypatch.setattr(cohort, "_capture_recipe", lambda *a, **k: pytest.fail("Reference recapture attempted"))
  asyncio.run(cohort._capture_application("course-portal", SimpleNamespace(base_url="test"), PLAN,
                                         tmp_path, {}, recapture=recapture))
  assert captured == [("cp-sem-066", side, f"cases/cp-sem-066/{side}") for side in ("clean", "seeded")]
  for rel, identity in bindings:
    assert identity["screenshot_caret"] == "initial"
    assert identity["recapture_plan_sha256"] == cohort.sha256_file(cohort.RECAPTURE_PLAN)
    assert identity["supersedes"]["provenance_sha256"] == recapture["original_runs"][rel]
    assert identity["supersedes"]["commit"] == recapture["original_commit"]
  assert len(bindings) == 2 and not list(tmp_path.iterdir())


def test_retained_run_copy_preserves_original_provenance(tmp_path):
  original, output = tmp_path / "original", tmp_path / "combined"
  replacement = ["cases/cp-sem-066/clean", "cases/cp-sem-066/seeded"]
  retained = "references/test-only"
  digests = {}
  for rel in [*replacement, retained]:
    run = original / rel
    run.mkdir(parents=True)
    (run / "test-only.txt").write_text(rel, encoding="utf-8")
    record = {"commit": "a" * 40, "capture_artifacts": cohort._directory_inventory(run)}
    path = run / "source-provenance.json"
    path.write_text(json.dumps(record), encoding="utf-8")
    digests[rel] = cohort.sha256_file(path)
  cohort.copy_retained_runs(original, output, {"original_runs": digests, "replacement_runs": replacement})
  assert not any((output / rel).exists() for rel in replacement)
  assert cohort._verified_saved_run(output / retained, digests[retained])["commit"] == "a" * 40
  assert (output / retained / "source-provenance.json").read_bytes() == (original / retained / "source-provenance.json").read_bytes()
  (output / retained / "test-only.txt").write_text("changed fixture", encoding="utf-8")
  with pytest.raises(RuntimeError, match="Original run artifacts differ"):
    cohort._verified_saved_run(output / retained, digests[retained])
  cohort._verified_saved_run(original / retained, digests[retained])


def test_cohort_contracts_and_reference_recipes():
  assert set(CASES) == {"tm-sem-115", "cp-sem-074", "tm-sem-005", "tm-sem-006", "tm-sem-010", "tm-sem-015", "cp-sem-066"}
  assert len(CASES) == len(PLAN["cases"]) == 7
  for app, pin in PLAN["reviewed_application_sources"].items():
    actual = cohort.application_source_inventory(app)
    assert {key: actual[key] for key in pin} == pin
    registry = load_benchmark_registry(cohort.REPO / "extension/registry" / app / "benchmark-case-registry.json")
    variants = {v["variant_id"]: v for v in registry["variants"]}
    for case in (c for c in CASES.values() if c["application"] == app):
      raw = json.loads((cohort.COHORT / case["contract"]).read_text(encoding="utf-8"))
      contract = _contract(case)
      assert raw["draft_review"]["status"] == "review-pending"
      assert raw["draft_review"]["capture_status"] == "not-acquired"
      assert contract.case_id == case["case_id"] and contract.profile == case["profiles"]["seeded"]
      assert _check_provenance(contract, cohort.REPO)["status"] == "PASS"
      variant = variants[contract.case_id]
      assert (variant["graph_context_needed"] == "required") == (contract.transition is not None)
      assert (variant.get("transition_direction") == "backward") == (case["kind"] == "new")
      assert all(s.clean_state != "CP-S010" and s.seeded_state != "CP-S010" for s in contract.states)
  recipes = load_graph_reference_recipes(cohort.COHORT / PLAN["references"]["recipe_file"])
  assert set(recipes) == {r["reference_id"] for r in PLAN["references"]["runs"]}
  cp66 = _contract(CASES["cp-sem-066"])
  for recipe in recipes.values():
    invariant = getattr(cp66.transition, f"{recipe['contract_invariant']}_invariant")
    facts = {(fact.path, fact.field): fact.value for fact in invariant.dom_facts}
    for fact in recipe["reference_invariant"]["dom_facts"]:
      assert facts[(fact["path"], fact["field"])] == fact["value"]
    assert set(recipe["reference_invariant"]["ax_fragments"]) <= set(invariant.ax_fragments)
  assert recipes["course-cp-sem-066-initialized-step1-saved-backward-v1"]["initial_state"] == {
    "route": "/enroll", "enroll": {"detailsSaved": True},
  }


def test_real_manifest_preflight_without_acquisition(tmp_path):
  base = cohort.COHORT
  expected = load_expected_case_ids(base / "cohort-membership.json")
  tracker = base / "cohort-tracker.csv"
  requirements = base / "graph-validation-requirements.json"
  inventory = base / "graph-inventory.json"
  assert expected == set(CASES)
  with tracker.open(encoding="utf-8-sig", newline="") as handle:
    scoped_rows = list(csv.DictReader(handle))
  with (cohort.REPO / "extension/benchmarks/case-tracker-extension.csv").open(
    encoding="utf-8-sig", newline="",
  ) as handle:
    original_rows = {row["case_id"]: row for row in csv.DictReader(handle) if row["case_id"] in expected}
  assert len(scoped_rows) == len(expected)
  assert {row["case_id"]: row for row in scoped_rows} == original_rows
  graph = load_graph_validation_requirements(requirements, tracker, inventory)
  assert set(graph) == {cid for cid, case in CASES.items() if _contract(case).transition is not None}
  manifest = json.loads((base / "validation-manifest.json").read_bytes())
  for entry in manifest["cases"]:
    cid = entry["case_id"]
    assert entry["contract"] == CASES[cid]["contract"]
    assert entry["clean_run"] == f"cases/{cid}/clean"
    assert entry["seeded_run"] == f"cases/{cid}/seeded"
  root = tmp_path / "not-acquired"
  result = validate_manifest(
    base / "validation-manifest.json", root, expected,
    graph_reference_root=root / "references",
    graph_recipes_path=base / PLAN["references"]["recipe_file"],
    graph_requirements_path=requirements, tracker_path=tracker, graph_inventory_path=inventory,
  )
  assert result["case_count"] == 7
  assert result["status_counts"] == {"PASS": 0, "FAIL": 0, "INSUFFICIENT_EVIDENCE": 7, "NOT_APPLICABLE": 0}
  refs = result["destination_graph_references"]
  assert set(refs) == {"cp-sem-066"}
  assert {side: ref["reference_id"] for side, ref in refs["cp-sem-066"].items()} == {
    ref["contract_side"]: ref["reference_id"] for ref in PLAN["references"]["runs"]
  }
  assert all(ref["status"] == "INSUFFICIENT_EVIDENCE" for ref in refs["cp-sem-066"].values())
  assert not root.exists()


@pytest.mark.parametrize("case_id", ["tm-sem-005", "tm-sem-006", "tm-sem-010", "tm-sem-015"])
def test_task_manager_single_case_manifest(case_id, tmp_path):
  run_dir = cohort.COHORT / "evidence" / "cases" / case_id
  result = validate_backward_case_manifest(case_id, run_dir, tmp_path)
  assert result["case_count"] == 1
  assert result["cases"] == {case_id: "PASS"}


def test_evaluation_handoff_membership_and_paths(monkeypatch):
  from eval import d1

  handoff = json.loads((cohort.COHORT / "evaluation-handoff.json").read_bytes())
  expected = set(CASES)
  assert d1.ACCEPTED.is_file() and len(d1.cases()) == 300 and not {"tm-sem-115", "cp-sem-074"} & set(d1.cases())
  # D1 has no cohort CLI option; check its actual callable selection with local path overrides.
  monkeypatch.setattr(d1, "ACCEPTED", cohort.COHORT / handoff["membership"])
  monkeypatch.setattr(d1, "RUNS", d1.ROOT / handoff["run_root"])
  assert set(d1.cases()) == expected
  assert len(handoff["cases"]) == len(expected)
  assert {case["case_id"] for case in handoff["cases"]} == expected
  for app in PLAN["reviewed_application_sources"]:
    assert set(d1._profiles(app)) == {c["profiles"]["seeded"] for c in CASES.values() if c["application"] == app}
  locations = []
  for case in handoff["cases"]:
    cid, app, profile = case["case_id"], case["application"], case["configuration_id"]
    variant = next(v for v in load_benchmark_registry(d1.registry(app))["variants"] if v["variant_id"] == cid)
    assert case["candidate_type"] == variant["candidate_type"]
    assert case["graph_context_needed"] == variant["graph_context_needed"]
    assert case["direction"] == d1.direction(variant["candidate_type"], variant["graph_context_needed"])
    assert case["focal_states"] == CASES[cid]["focal_states"]
    assert profile == CASES[cid]["profiles"]["seeded"]
    folder = d1.RUNS / d1.RUN_FOLDER.get(app, app) / profile
    for side in ("clean", "seeded"):
      assert case["runs"][side]["capture"] == f"cases/{cid}/{side}"
      assert d1.ROOT / case["runs"][side]["evaluation"] == folder / side
      locations.append(case["runs"][side]["evaluation"])
  assert len(set(locations)) == 14
  assert {r["reference_id"] for r in handoff["reference_runs"]} == {
    r["reference_id"] for r in PLAN["references"]["runs"]
  }


def test_committed_source_gate_rejects_dirty_before_output(monkeypatch, tmp_path):
  commit, tree = "a" * 40, "b" * 40
  results = {
    ("rev-parse", "HEAD"): commit.encode(),
    ("rev-parse", "HEAD^{tree}"): tree.encode(),
    ("status", "--porcelain=v1", "--untracked-files=all"): b" M extension/apps/task-manager/src/App.jsx\n",
  }
  monkeypatch.setattr(cohort, "_git", lambda *args: results[args])
  output = tmp_path / "not-created"
  with pytest.raises(RuntimeError, match="requires a clean committed source"):
    cohort.capture_cohort(output, commit, tree)
  with pytest.raises(RuntimeError, match="requires a clean committed source"):
    cohort.recapture_cp_sem_066(tmp_path / "original", output, commit, tree)
  assert not output.exists()
  with pytest.raises(RuntimeError, match="HEAD does not match"):
    cohort.require_committed_source("c" * 40, tree)


def test_source_and_build_drift_are_rejected(monkeypatch):
  monkeypatch.setattr(cohort, "require_committed_source", lambda *args: None)
  monkeypatch.setattr(cohort, "application_source_inventory", lambda app: {"file_count": 1, "sha256": "changed"})
  with pytest.raises(RuntimeError, match="working-source bytes changed"):
    cohort._build_provenance("task-manager", PLAN, "a" * 40, "b" * 40)
  source = {"file_count": 1, "sha256": "original"}
  monkeypatch.setattr(cohort, "application_source_inventory", lambda app: source)
  monkeypatch.setattr(cohort, "_directory_inventory", lambda path: {"sha256": "changed-build"})
  with pytest.raises(RuntimeError, match="Built application bytes changed"):
    cohort._verify_build({"application": "task-manager", "commit": "a" * 40, "tree": "b" * 40,
                          "source": source, "build": {"output": {"sha256": "original-build"}}})


def test_run_provenance_binds_bytes_without_overwrite(monkeypatch, tmp_path):
  monkeypatch.setattr(cohort, "_verify_build", lambda provenance: None)
  sentinel = tmp_path / "test-only.txt"
  sentinel.write_text("provenance test fixture", encoding="utf-8")
  provenance = {"commit": "a" * 40, "tree": "b" * 40}
  cohort._bind_run(tmp_path, provenance, case_id="test-only")
  path = tmp_path / "source-provenance.json"
  recorded = json.loads(path.read_text(encoding="utf-8"))
  assert recorded["capture_plan_sha256"] == cohort.sha256_file(cohort.PLAN)
  assert recorded["capture_artifacts"]["files"] == [{
    "path": sentinel.name, "size": sentinel.stat().st_size, "sha256": cohort.sha256_file(sentinel),
  }]
  first = path.read_bytes()
  with pytest.raises(FileExistsError):
    cohort._bind_run(tmp_path, provenance, case_id="test-only")
  assert path.read_bytes() == first


def test_task_manager_metadata_distinguishes_historical_import(tmp_path):
  record = FocusedStateRecord("state_0000", "TM-S0", "tm_s0_all_tasks", "/tasks", None)
  # This is metadata-only test data, not a captured state.
  tm._write_phase_a_metadata(tmp_path, requested_states=["all"], records=[record])
  value = json.loads((tmp_path / "task_manager_phase_a.json").read_text(encoding="utf-8"))
  assert value["source"] == {"status": "unbound-development-capture"}
  assert value["historical_import"]["revision"] == tm.SOURCE_REVISION
  pin = {"status": "bound-current-committed-source", "commit": "a" * 40, "tree": "b" * 40}
  tm._write_phase_a_metadata(tmp_path, requested_states=["all"], records=[record], source_provenance=pin)
  value = json.loads((tmp_path / "task_manager_phase_a.json").read_text(encoding="utf-8"))
  assert value["source"] == pin
  assert value["source"]["commit"] != value["historical_import"]["revision"]


class MemoryRecorder:
  """Exercise the acquisition action sequence without writing capture artifacts."""

  def __init__(self):
    self.observed = []

  async def capture_page_state(self, page, spec):
    state_id = f"state_{len(self.observed):04d}"
    parent = next((item["record"].state_id for item in self.observed
                   if item["spec"].focused_state_name == spec.parent_focused_state_name), None)
    record = FocusedStateRecord(state_id, spec.benchmark_state_id, spec.focused_state_name,
                                urlsplit(page.url).path, parent)
    self.observed.append({"record": record, "spec": spec, "dom": await page.content(),
                          "ax": await page.locator("body").aria_snapshot()})
    return record

  def write_run_artifacts(self):
    return {"state_count": len(self.observed), "transition_count": len(self.observed) - 1}


def _check_pair(contract, clean, seeded):
  def resolve(records, selector):
    return next(item for item in records if selector in (item["record"].state_id, item["spec"].focused_state_name))
  for expected in contract.states:
    c, s = resolve(clean, expected.clean_state), resolve(seeded, expected.seeded_state)
    differences, scopes, errors = compare_dom(c["dom"], s["dom"])
    assert not errors
    assert [item.to_dict() for item in differences] == [item.to_dict() for item in expected.dom_differences]
    assert all(set(scopes[d.path]) & set(contract.mutation_targets) for d in differences)
    transformed = _normalise_ax(c["ax"])
    for replacement in expected.ax_replacements:
      transformed, count = _replace_exact_ax_block(transformed, replacement.clean, replacement.seeded)
      assert count == 1, (contract.case_id, replacement, c["ax"])
    assert transformed == _normalise_ax(s["ax"])
  if contract.transition:
    for observed, side in ((clean, contract.transition.clean), (seeded, contract.transition.seeded)):
      actual = resolve(observed, side.destination_state)["spec"].transition_trigger
      assert all(actual[key] == value for key, value in side.trigger.items())
  if contract.case_id == "cp-sem-066":
    for observed, invariant in ((clean, contract.transition.clean_invariant), (seeded, contract.transition.seeded_invariant)):
      indexed, errors = _index_dom(observed[1]["dom"])
      assert not errors
      for fact in invariant.dom_facts:
        assert _dom_fact_value(indexed[fact.path], fact.field) == fact.value
      for fragment in invariant.ax_fragments:
        assert fragment in observed[1]["ax"].splitlines()


def _check_edge(case, records):
  assert [entry["record"].state_id for entry in records] == ["state_0000", "state_0001"]
  assert records[1]["record"].parent_state_id == "state_0000"
  assert [entry["spec"].focused_state_name for entry in records] == [case["source"]["focused_state"], case["destination"]["focused_state"]]
  assert [entry["spec"].benchmark_state_id for entry in records] == [case["source"]["canonical_state"], case["destination"]["canonical_state"]]
  assert [entry["record"].route for entry in records] == [case["source"]["route"], case["destination"]["route"]]
  assert records[1]["spec"].transition_trigger["data_testid"] == case["trigger"]["data_testid"]


@pytest.mark.parametrize("case_id", ["tm-sem-005", "tm-sem-006", "tm-sem-010", "tm-sem-015", "tm-sem-115"])
def test_task_manager_capture_sequence_in_memory(task_manager_spa, task_manager_browser, monkeypatch, tmp_path, case_id):
  case = CASES[case_id]
  loop, browser = task_manager_browser
  observed = []
  monkeypatch.setattr(tm, "_write_acquisition_metadata", lambda *args, **kwargs: None)

  async def exercise(side):
    recorder = MemoryRecorder()
    monkeypatch.setattr(tm, "_recorder", lambda *args: recorder)
    await cohort._capture_task_case(browser, task_manager_spa.base_url, case, side, tmp_path / side, {})
    return recorder.observed

  for side in ("clean", "seeded"):
    records = loop.run_until_complete(exercise(side))
    _check_edge(case, records)
    observed.append(records)
  _check_pair(_contract(case), *observed)
  assert not list(tmp_path.iterdir())


def test_task_manager_active_incoming_transition(task_manager_spa, task_manager_browser, monkeypatch, tmp_path):
  loop, browser = task_manager_browser
  monkeypatch.setattr(tm, "_write_acquisition_metadata", lambda *args, **kwargs: None)

  async def exercise(profile):
    recorder = MemoryRecorder()
    monkeypatch.setattr(tm, "_recorder", lambda *args: recorder)
    async with tm.open_task_manager_run(browser, base_url=task_manager_spa.base_url, profile=profile, target_state="active") as run:
      await tm.capture_task_manager_transition(run, tmp_path / "unused", destination_state="delete-review-dialog-active")
    source, dest = recorder.observed
    assert (source["spec"].benchmark_state_id, dest["spec"].benchmark_state_id) == ("TM-S1", "TM-S17")
    assert dest["record"].parent_state_id == "state_0000"
    assert dest["spec"].transition_trigger["accessible_name"] == "Delete Review consent wording"

  for profile in (None, "task-manager-tm-sem-115"):
    loop.run_until_complete(exercise(profile))
  assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("case_id", ["cp-sem-066", "cp-sem-074"])
def test_course_capture_sequence_in_memory(course_spa, course_browser, monkeypatch, tmp_path, case_id):
  case = CASES[case_id]
  loop, browser = course_browser
  observed = []
  for side in ("clean", "seeded"):
    recorder = MemoryRecorder()
    monkeypatch.setattr(course_helpers, "_recorder", lambda *args: recorder)
    loop.run_until_complete(cohort.capture_course_case(browser, course_spa.base_url, case, side, tmp_path / side))
    _check_edge(case, recorder.observed)
    observed.append(recorder.observed)
  _check_pair(_contract(case), *observed)
  if case_id == "cp-sem-066":
    recipes = load_graph_reference_recipes(cohort.COHORT / PLAN["references"]["recipe_file"])
    monkeypatch.setattr(reference_tools, "_write_reference_capture", lambda *args, **kwargs: None)
    for recipe in recipes.values():
      recorder = MemoryRecorder()
      monkeypatch.setattr(focused_run, "FocusedRunRecorder", lambda **kwargs: recorder)
      loop.run_until_complete(reference_tools._capture_recipe(
        browser, course_spa.base_url, tmp_path / "references", recipe,
      ))
      assert len(recorder.observed) == 2
      source, destination = recorder.observed
      assert source["spec"].focused_state_name == recipe["source"]["focused_state"]
      assert destination["spec"].focused_state_name == recipe["destination"]["focused_state"]
      assert destination["record"].parent_state_id == source["record"].state_id
      expected = observed[0 if recipe["contract_invariant"] == "clean" else 1][1]
      differences, _, errors = compare_dom(expected["dom"], destination["dom"])
      assert not errors and not differences
      assert _normalise_ax(expected["ax"]) == _normalise_ax(destination["ax"])
  assert not list(tmp_path.iterdir())


def test_checkout_combined_manifest_preflight(tmp_path):
  base = cohort.CHECKOUT_BATCH
  plan = cohort.load_checkout_plan()
  expected = load_expected_case_ids(base / "cohort-membership.json")
  assert expected == set(CASES) | set(cohort.CHECKOUT_CASES)
  assert len(cohort.verify_retained_checkout_batch_inputs()) == 16
  assert plan["new_case_runs"] == 4 and plan["replacement_case_runs"] == 8
  source = cohort.application_source_inventory("checkout-flow")
  assert {k: source[k] for k in ("file_count", "sha256")} == plan["reviewed_application_sources"]["checkout-flow"]
  with (base / "checkout-tracker.csv").open(encoding="utf-8-sig", newline="") as handle:
    projected = list(csv.DictReader(handle))
  with (cohort.REPO / "benchmarks/case-tracker.csv").open(encoding="utf-8-sig", newline="") as handle:
    assert projected == [row for row in csv.DictReader(handle) if row["case_id"] in cohort.CHECKOUT_CASES]
  for case in plan["cases"]:
    contract = contract_from_dict(json.loads((base / case["contract"]).read_bytes()))
    assert _check_provenance(contract, cohort.REPO)["status"] == "PASS"
    assert (contract.transition is not None) == (case["kind"] == "new")
  for root, passed in ((tmp_path / "not-acquired", 0), (cohort.COHORT / "evidence", 7)):
    result = validate_manifest(
      base / "validation-manifest.json", root, expected,
      graph_reference_root=root / "references", graph_recipes_path=cohort.COHORT / PLAN["references"]["recipe_file"],
      graph_requirements_path=base / "graph-validation-requirements.json", tracker_path=cohort.COHORT / "cohort-tracker.csv",
      graph_inventory_path=base / "graph-inventory.json", checkout_tracker_path=base / "checkout-tracker.csv",
    )
    assert result["status_counts"] == {"PASS": passed, "FAIL": 0, "INSUFFICIENT_EVIDENCE": 13-passed, "NOT_APPLICABLE": 0}
    assert all(r["status"] == ("PASS" if passed else "INSUFFICIENT_EVIDENCE")
               for r in result["destination_graph_references"]["cp-sem-066"].values())
  assert not (tmp_path / "not-acquired").exists()
  assert cohort.checkout_manifest_preflight()["status_counts"]["PASS"] == 7


def test_checkout_capture_gate_rejects_dirty_source(monkeypatch, tmp_path):
  def rejected(*args):
    raise RuntimeError("dirty source")
  monkeypatch.setattr(cohort, "require_committed_source", rejected)
  with pytest.raises(RuntimeError, match="dirty source"):
    cohort.capture_checkout_batch(tmp_path / "not-created", "a" * 40, "b" * 40)
  assert not list(tmp_path.iterdir())


def test_checkout_capture_sequences_in_memory(monkeypatch, tmp_path):
  from playwright.async_api import async_playwright
  from src.crawler.evidence.extractor import extract_accessibility_context
  from src.analysis.evaluation.seeded_scorer import _data_cell_matches_expected

  plan = cohort.load_checkout_plan()

  class CheckoutMemoryRecorder(MemoryRecorder):
    async def capture_page_state(self, page, spec):
      record = await super().capture_page_state(page, spec)
      self.observed[-1]["context"] = await extract_accessibility_context(
        page, state_id=record.state_id, screenshot_path=tmp_path / "unused.png")
      return record

  async def exercise(url):
    async with async_playwright() as manager:
      browser = await manager.chromium.launch(headless=True)
      try:
        async def run(case, side, control=None):
          recorder = CheckoutMemoryRecorder()
          monkeypatch.setattr(cohort, "FocusedRunRecorder", lambda **kwargs: recorder)
          await cohort.capture_checkout_case(browser, url, case, side, tmp_path / side, counterfactual=control)
          records = recorder.observed
          assert [(r["record"].state_id, r["spec"].focused_state_name, r["record"].route, r["spec"].benchmark_state_id)
                  for r in records] == [(s["clean_state"], s["label"], s["expected_route"], s["expected_canonical_state"])
                                       for s in case["state_sequence"]]
          assert [r["record"].parent_state_id for r in records] == [None] + [r["record"].state_id for r in records[:-1]]
          return records

        for case in plan["cases"]:
          contract = contract_from_dict(json.loads((cohort.CHECKOUT_BATCH / case["contract"]).read_bytes()))
          clean, seeded = [await run(case, side) for side in ("clean", "seeded")]
          _check_pair(contract, clean, seeded)
          if case["case_id"] == "co-sem-075":
            expected = contract.effects[0].value["expected_evidence"]["data_cell"]
            assert expected["text"] == "1 Edit"
            def cell(observed):
              return next(c for t in observed[-1]["context"]["tables"] for c in t["data_cells"]
                          if c["row_index"] == 1 and c["column_index"] == 1)
            assert _data_cell_matches_expected(cell(seeded), expected)
            assert not _data_cell_matches_expected(cell(clean), expected)
          if case["case_id"] == "co-sem-142":
            for records in (clean, seeded):
              number = cohort.checkout.VALID_PAYMENT_VALUES["payment-card-number"]
              assert any(c.get("name") == "cardNumber" and c.get("current_value") == number
                         for c in records[3]["context"]["form_controls"])
              assert number in records[3]["dom"] and number not in records[-1]["dom"]
          for control in plan["counterfactuals"]:
            if control["case_id"] == case["case_id"]:
              other = await run(case, "clean", control)
              differences, _, errors = compare_dom(seeded[-1]["dom"], other[-1]["dom"])
              assert not differences and not errors
              assert _normalise_ax(seeded[-1]["ax"]) == _normalise_ax(other[-1]["ax"])
              assert seeded[-1]["context"] == other[-1]["context"]
      finally:
        await browser.close()

  cohort.checkout_spa.build_checkout_app()
  with cohort._checkout_preview() as url:
    asyncio.run(exercise(url))
  assert not list(tmp_path.iterdir())
