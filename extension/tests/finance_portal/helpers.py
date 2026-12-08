"""Shared helpers for Finance Portal focused tests.

Each case test keeps its semantic assertions explicit; these helpers only wrap
the student's pipeline (focused recorder, candidate builder, seeded scorer)
and the coordinator's clean-vs-seeded check.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from extension.scripts.finance_portal.runner import (
  BENCHMARK_STATE_IDS,
  FINANCE_CLEAN_PROFILE,
  open_finance_run,
)
from src.analysis.candidates import build_semantic_candidates
from src.analysis.evaluation.benchmark_registry import load_benchmark_registry
from src.analysis.evaluation.seeded_scorer import SeededScorerOptions, score_seeded_experiment
from src.crawler.state.focused_run import (
  FocusedRunRecorder,
  FocusedStateSpec,
  capture_focused_transition_trigger,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
APP_DIR = REPO_ROOT / "extension" / "apps" / "finance-portal"
REGISTRY = REPO_ROOT / "extension" / "registry" / "finance-portal" / "benchmark-case-registry.json"
TRACKER = REPO_ROOT / "extension" / "benchmarks" / "case-tracker-extension.csv"
CLEAN = FINANCE_CLEAN_PROFILE
APP_NAME = "finance-portal"


def profile_for(case_id: str) -> str:
  return f"finance-portal-{case_id}"


def run_async(browser_fixture, coroutine):
  loop, _ = browser_fixture
  return loop.run_until_complete(coroutine)


def read_app_source(relative: str) -> str:
  return (APP_DIR / "src" / relative).read_text(encoding="utf-8")


def registry_variant(case_id: str) -> dict:
  registry = load_benchmark_registry(REGISTRY)
  matches = [variant for variant in registry["variants"] if variant["variant_id"] == case_id]
  assert len(matches) == 1, f"expected one registry variant for {case_id}"
  return matches[0]


def assert_registered(case_id: str, subject_id: str, prop: str) -> None:
  """Seed, single-seed profile and effect wiring are declared in the SPA catalogue."""
  seeds = read_app_source("benchmark/seeds.js")
  effects = read_app_source("benchmark/effects.js")
  subjects = read_app_source("benchmark/subjects.js")
  assert seeds.count(f'"{case_id}"') == 1
  assert f'"{subject_id}"' in subjects
  assert effects.count(f'property: "{prop}"') >= 1
  variant = registry_variant(case_id)
  assert variant["profile"] == profile_for(case_id)
  assert variant["app"] == APP_NAME


async def capture(
  page,
  run_dir: Path,
  *,
  label: str,
  state: str,
  focused_state_name: str,
  action_path: list[str],
  selectors: list[str] | None = None,
  recorder: FocusedRunRecorder | None = None,
  parent: str | None = None,
  transition_text: str | None = None,
  trigger: dict | None = None,
):
  """Capture the current page as one focused state; returns (recorder, record)."""
  recorder = recorder or FocusedRunRecorder(
    run_dir=run_dir,
    app_name=APP_NAME,
    benchmark_name=f"finance-portal-{label}",
    source_script="extension/tests/finance_portal",
  )
  record = await recorder.capture_page_state(
    page,
    FocusedStateSpec(
      benchmark_state_id=BENCHMARK_STATE_IDS[state],
      focused_state_name=focused_state_name,
      action_path=action_path,
      key_validated_selectors=selectors or [],
      parent_focused_state_name=parent,
      transition_text=transition_text,
      transition_trigger=trigger or {},
    ),
  )
  return recorder, record


async def acquire(
  finance_browser,
  base_url: str,
  run_dir: Path,
  *,
  profile: str,
  state: str,
  focused_state_name: str,
  action_path: list[str],
  interact=None,
  inspect=None,
):
  """Reach `state`, run the real UI `interact` steps, inspect, then capture one state."""
  _, browser = finance_browser
  async with open_finance_run(browser, base_url=base_url, profile=profile, target_state=state) as run:
    if interact is not None:
      await interact(run.page)
    observed = await inspect(run.page) if inspect is not None else None
    recorder, record = await capture(
      run.page,
      run_dir,
      label=f"{focused_state_name}-{profile}",
      state=state,
      focused_state_name=focused_state_name,
      action_path=action_path,
    )
    recorder.write_run_artifacts()
  assert record.state_id == "state_0000"
  return observed


async def acquire_transition(
  finance_browser,
  base_url: str,
  run_dir: Path,
  *,
  profile: str,
  state: str,
  source_name: str,
  trigger_testid: str,
  transition_text: str,
  destination_state: str | None,
  settle=None,
  inspect=None,
  interact=None,
):
  """Capture a source state, activate one element, and capture the observed destination.

  With destination_state=None only the source state is captured (source-only control).
  Returns (manifest, inspect result on the destination).
  """
  _, browser = finance_browser
  async with open_finance_run(browser, base_url=base_url, profile=profile, target_state=state) as run:
    if interact is not None:
      await interact(run.page)
    recorder, source = await capture(
      run.page, run_dir, label=f"{source_name}-{profile}", state=state,
      focused_state_name=source_name, action_path=[f"open {state}"],
    )
    observed = None
    if destination_state is not None:
      selector = f'[data-testid="{trigger_testid}"]'
      target = run.page.locator(selector)
      trigger = await trigger_for(target, selector)
      await target.click()
      if settle is not None:
        await settle(run.page)
      observed = await inspect(run.page) if inspect is not None else None
      await capture(
        run.page, run_dir, label=f"{source_name}-{profile}", state=destination_state,
        focused_state_name=f"{source_name}-destination", action_path=[transition_text],
        recorder=recorder, parent=source_name, transition_text=transition_text, trigger=trigger,
      )
    manifest = recorder.write_run_artifacts()
  assert source.state_id == "state_0000"
  return manifest, observed


async def trigger_for(locator, selector: str) -> dict:
  return await capture_focused_transition_trigger(locator, action_type="click", selector=selector)


def build_candidates(run_dir: Path, candidate_type: str) -> list[dict]:
  build = build_semantic_candidates(run_dir, candidate_types=[candidate_type])
  lines = (build.output_dir / "candidates.jsonl").read_text(encoding="utf-8").splitlines()
  candidates = [json.loads(line) for line in lines if line]
  text = json.dumps(candidates).casefold()
  assert "finance-portal-clean" not in text and "finance-portal-fp" not in text and "fp-sem" not in text
  return candidates


def score(run_dir: Path, case_id: str, label: str) -> tuple[int, int]:
  """Run the student's seeded scorer; returns (recovered seeds, matched entries).

  Candidates of the case's type are (re)built first, so every run is scored on
  the production candidate builder output.
  """
  build_candidates(run_dir, registry_variant(case_id)["candidate_type"])
  result = score_seeded_experiment(
    SeededScorerOptions(
      run_dir=run_dir,
      config_id=profile_for(case_id),
      registry_path=REGISTRY,
      score_run_id=f"{case_id}-{label}",
    )
  )
  counts = result.summary["counts"]
  assert counts["expected_seeds"] == 1
  return counts["recovered_seeds"], counts["matched_candidates"]


def score_counterfactual(run_dir: Path, case_id: str, label: str, scratch: Path, mutate) -> tuple[int, int]:
  """Score with a copy of the registry in which `mutate(variant)` alters this case's expectation."""
  import shutil

  root = scratch / f"registry-{label}"
  shutil.copytree(REGISTRY.parent, root)
  family = root / "families" / f"{registry_variant(case_id)['candidate_type']}.json"
  data = json.loads(family.read_text(encoding="utf-8"))
  for variant in data["variants"]:
    if variant["variant_id"] == case_id:
      mutate(variant)
  family.write_text(json.dumps(data), encoding="utf-8")
  result = score_seeded_experiment(
    SeededScorerOptions(
      run_dir=run_dir,
      config_id=profile_for(case_id),
      registry_path=root / REGISTRY.name,
      score_run_id=f"{case_id}-{label}",
    )
  )
  counts = result.summary["counts"]
  return counts["recovered_seeds"], counts["matched_candidates"]


def saved_dom(run_dir: Path, state_id: str = "state_0000") -> str:
  return (run_dir / "states" / state_id / "dom.html").read_text(encoding="utf-8")


def assert_dom_differs_only_by(clean_dir: Path, seeded_dir: Path, clean_fragment: str, seeded_fragment: str) -> None:
  """Saved DOMs are identical once the single seeded fragment is replaced by its clean value."""
  clean_dom, seeded_dom = saved_dom(clean_dir), saved_dom(seeded_dir)
  assert seeded_dom.count(seeded_fragment) == 1, seeded_fragment
  assert seeded_dom.replace(seeded_fragment, clean_fragment) == clean_dom


def check_single_fault(clean_dir: Path, seeded_dir: Path, state: str, *, scope=(), allow=(), selectors=()):
  from extension.tools.check_case import check_pair

  report = check_pair(
    clean_dir, seeded_dir, state, scope_testids=tuple(scope), allow=tuple(allow), scope_selectors=tuple(selectors)
  )
  assert report["pass"], json.dumps(
    {key: value for key, value in report.items() if key != "pass"}, indent=1, default=str
  )[:4000]
  return report


def tracker_row(case_id: str) -> dict:
  import csv

  with TRACKER.open(encoding="utf-8", newline="") as handle:
    rows = [row for row in csv.DictReader(handle) if row["case_id"] == case_id]
  assert len(rows) == 1
  return rows[0]


def make_browser_fixture():
  @pytest.fixture(scope="module")
  def finance_browser():
    playwright = pytest.importorskip("playwright.async_api")
    loop = asyncio.new_event_loop()
    manager = loop.run_until_complete(playwright.async_playwright().start())
    browser = loop.run_until_complete(manager.chromium.launch(headless=True))
    try:
      yield loop, browser
    finally:
      loop.run_until_complete(browser.close())
      loop.run_until_complete(manager.stop())
      loop.close()

  return finance_browser


__all__ = [
  "CLEAN",
  "build_candidates",
  "capture",
  "check_single_fault",
  "open_finance_run",
  "profile_for",
  "registry_variant",
  "run_async",
  "score",
  "trigger_for",
]
