"""Shared fixtures and helpers for the Course Portal case tests.

Semantic assertions stay explicit in each test file; this module only wraps the
student's pipeline (focused capture, candidate builder, seeded scorer) and the
extension's clean-vs-seeded checker.
"""
from __future__ import annotations

import asyncio
import json
import subprocess
from pathlib import Path

import pytest

from extension.scripts.course_portal.runner import (
  COURSE_CLEAN_PROFILE,
  course_benchmark_state_id_for_url,
  open_course_portal_run,
)
from extension.scripts.course_portal.spa_process import open_course_portal_spa
from extension.tools.check_case import check_pair
from src.analysis.candidates import build_semantic_candidates
from src.analysis.evaluation.benchmark_registry import load_benchmark_registry
from src.analysis.evaluation.seeded_scorer import SeededScorerOptions, score_seeded_experiment
from src.crawler.state.focused_run import (
  FocusedRunRecorder,
  FocusedStateSpec,
  capture_focused_transition_trigger,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
APP_DIR = REPO_ROOT / "extension" / "apps" / "course-portal"
REGISTRY = REPO_ROOT / "extension" / "registry" / "course-portal" / "benchmark-case-registry.json"
CLEAN = COURSE_CLEAN_PROFILE

__all__ = [
  "CLEAN",
  "REGISTRY",
  "app_source",
  "build_candidates",
  "capture",
  "capture_transition",
  "check_single_fault",
  "course_browser",
  "course_spa",
  "cue_texts",
  "fill_enrollment",
  "open_course_portal_run",
  "registry_variant",
  "resolve_profile",
  "run_async",
  "score",
  "score_counterfactual",
]


@pytest.fixture(scope="module")
def course_spa():
  with open_course_portal_spa() as server:
    yield server


@pytest.fixture(scope="module")
def course_browser():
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


def run_async(course_browser, coroutine):
  loop, _ = course_browser
  return loop.run_until_complete(coroutine)


def _recorder(run_dir: Path, label: str) -> FocusedRunRecorder:
  return FocusedRunRecorder(
    run_dir=run_dir,
    app_name="course-portal",
    benchmark_name=f"course-portal-{label}",
    source_script="extension/tests/course_portal",
  )


async def capture(page, run_dir: Path, *, state_name: str, action_path: list[str], selectors: list[str],
                  canonical_state_required: bool = True):
  """Capture one focused state and write the run artifacts."""
  recorder = _recorder(run_dir, run_dir.name)
  record = await recorder.capture_page_state(
    page,
    FocusedStateSpec(
      benchmark_state_id=course_benchmark_state_id_for_url(page.url, required=canonical_state_required),
      focused_state_name=state_name,
      action_path=action_path,
      key_validated_selectors=selectors,
    ),
  )
  recorder.write_run_artifacts()
  return record


async def capture_transition(page, run_dir: Path, *, source_name: str, source_selectors: list[str],
                             trigger_testid: str, action_text: str, destination_name: str, wait_for=None):
  """Capture a source state, activate one trigger, and capture the destination with its transition."""
  recorder = _recorder(run_dir, run_dir.name)
  source = await recorder.capture_page_state(
    page,
    FocusedStateSpec(
      benchmark_state_id=course_benchmark_state_id_for_url(page.url),
      focused_state_name=source_name,
      action_path=[f"open {source_name}"],
      key_validated_selectors=source_selectors,
    ),
  )
  selector = f'[data-testid="{trigger_testid}"]'
  target = page.locator(selector)
  trigger = await capture_focused_transition_trigger(target, action_type="click", selector=selector)
  await target.click()
  if wait_for is not None:
    await wait_for()
  destination = await recorder.capture_page_state(
    page,
    FocusedStateSpec(
      benchmark_state_id=course_benchmark_state_id_for_url(page.url, required=False),
      focused_state_name=destination_name,
      action_path=[action_text],
      key_validated_selectors=[selector] if await target.count() else [],
      parent_focused_state_name=source_name,
      transition_text=action_text,
      transition_trigger=trigger,
    ),
  )
  recorder.write_run_artifacts()
  return source, destination


async def fill_enrollment(page, *, full_name="Maya Ortiz", email="maya.ortiz@example.com", student_id="20261234",
                          agree=True) -> None:
  """Fill the enrollment form through its labelled controls (no submit)."""
  await page.locator('[data-testid="enroll-full-name"]').fill(full_name)
  await page.locator('[data-testid="enroll-email"]').fill(email)
  await page.locator('[data-testid="enroll-student-id"]').fill(student_id)
  if agree:
    await page.locator('[data-testid="enroll-code-of-conduct"]').check()


async def cue_texts(page) -> list[str]:
  return await page.evaluate("() => Array.from(document.querySelector('video track').track.cues).map((cue) => cue.text)")


def build_candidates(run_dir: Path, candidate_type: str) -> list[dict]:
  build = build_semantic_candidates(run_dir, candidate_types=[candidate_type])
  lines = (build.output_dir / "candidates.jsonl").read_text(encoding="utf-8").splitlines()
  candidates = [json.loads(line) for line in lines if line]
  for candidate in candidates:
    serialized = json.dumps(candidate).casefold()
    assert "cp-sem" not in serialized and "course-portal-cp" not in serialized
  return candidates


def score(run_dir: Path, *, config_id: str, label: str, expected: int, matched_entries: int | None = None) -> list[dict]:
  """Run the student's seeded scorer and assert expected/recovered/matched counts.

  matched_entries defaults to the recovered count; all_of variants match one entry per evidence item.
  """
  entries = expected if matched_entries is None else matched_entries
  result = score_seeded_experiment(
    SeededScorerOptions(run_dir=run_dir, config_id=config_id, registry_path=REGISTRY, score_run_id=f"{config_id}-{label}")
  )
  counts = result.summary["counts"]
  assert counts["expected_seeds"] == 1
  assert counts["recovered_seeds"] == expected
  assert counts["matched_candidates"] == entries
  matched = result.summary["results"][0].get("matched_candidates", [])
  assert len(matched) == entries
  return matched


def score_counterfactual(run_dir: Path, *, case_id: str, label: str, scratch: Path, mutate) -> tuple[int, int]:
  """Score with a copied registry whose target variant expectation is modified by ``mutate``."""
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
      config_id=f"course-portal-{case_id}",
      registry_path=root / REGISTRY.name,
      score_run_id=f"{case_id}-{label}",
    )
  )
  counts = result.summary["counts"]
  return counts["recovered_seeds"], counts["matched_candidates"]


def check_single_fault(clean_dir: Path, seeded_dir: Path, state: str, *, scope_testids=(), allow=(), scope_selectors=()):
  report = check_pair(clean_dir, seeded_dir, state, scope_testids=scope_testids, allow=allow, scope_selectors=scope_selectors)
  assert report["pass"], json.dumps(
    {
      key: report[key]
      for key in ("dom_changed_lines", "dom_changes_outside_scope", "axe_violations_clean_only", "axe_violations_seeded_only")
    },
    indent=2,
  )
  return report


def registry_variant(case_id: str) -> dict:
  registry = load_benchmark_registry(REGISTRY)
  matches = [variant for variant in registry["variants"] if variant["variant_id"] == case_id]
  assert len(matches) == 1
  configs = [c for c in registry["seeded_configurations"] if c["configuration_id"] == f"course-portal-{case_id}"]
  assert len(configs) == 1 and configs[0]["seed_ids"] == [case_id]
  return matches[0]


def app_source(relative: str) -> str:
  return (APP_DIR / "src" / relative).read_text(encoding="utf-8")


_RESOLVE_JS = """
const [profilesUrl, effectsUrl, subjectsUrl, profileId] = process.argv.slice(1);
const { COURSE_PROFILES, resolveCourseProfile } = await import(profilesUrl);
const { resolveCourseEffects } = await import(effectsUrl);
const { COURSE_SUBJECT_BY_ID } = await import(subjectsUrl);
const seeds = resolveCourseProfile(profileId);
const effects = resolveCourseEffects(seeds);
const owners = Object.entries(COURSE_PROFILES)
  .filter(([, ids]) => ids.some((id) => seeds.includes(id)))
  .map(([id]) => id);
const testIds = Object.fromEntries(Object.keys(effects).map((id) => [id, COURSE_SUBJECT_BY_ID[id].testId]));
console.log(JSON.stringify({ seeds, effects, owners, testIds }));
"""


def resolve_profile(profile: str) -> dict:
  """Resolve a profile with the app's own profile/effect modules (Node), returning seeds, effects and owners."""
  bench = APP_DIR / "src" / "benchmark"
  result = subprocess.run(
    ["node", "--input-type=module", "-e", _RESOLVE_JS,
     (bench / "profiles.js").as_uri(), (bench / "effects.js").as_uri(), (bench / "subjects.js").as_uri(), profile],
    cwd=APP_DIR, capture_output=True, text=True, check=True, timeout=60,
  )
  return json.loads(result.stdout)
