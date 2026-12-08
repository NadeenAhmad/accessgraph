from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from extension.tools.prepare_checkout_batch import load_templates
from scripts.benchmarks.checkout.spa_process import build_checkout_app
from src.analysis.candidates import build_semantic_candidates
from src.analysis.evaluation.seeded_scorer import (
  SeededScorerOptions,
  score_seeded_experiment,
)


REPOSITORY = Path(__file__).resolve().parents[1]
REGISTRY = REPOSITORY / "benchmarks" / "registry" / "benchmark-case-registry.json"
RUNNER = REPOSITORY / "scripts" / "benchmarks" / "checkout" / "runner.py"


def _assert_candidate_types(candidates: list[dict], expected: str) -> None:
  assert all(candidate["candidate_type"] == expected for candidate in candidates)


def _cases() -> list[dict]:
  cases = [case for template in load_templates(REPOSITORY)
           for case in template["cases"]]
  if len(cases) != 108 or len({case["case_id"] for case in cases}) != 108:
    raise RuntimeError("Checkout integration membership must contain 108 unique cases")
  return cases


CHECKOUT_CASES = _cases()


@pytest.fixture(scope="module", autouse=True)
def checkout_application_build() -> None:
  build_checkout_app()


def _capture(run_dir: Path, profile: str) -> None:
  result = subprocess.run(
    [
      sys.executable,
      str(RUNNER),
      "--profile", profile,
      "--run-dir", str(run_dir),
      "--skip-build",
    ],
    cwd=REPOSITORY,
    capture_output=True,
    text=True,
    check=False,
  )
  if result.returncode:
    raise AssertionError(
      f"Checkout capture failed for {profile}:\n{result.stdout}\n{result.stderr}")


def _recover(
  run_dir: Path,
  *,
  candidate_type: str,
  config_id: str,
  score_run_id: str,
) -> dict:
  build = build_semantic_candidates(run_dir, candidate_types=[candidate_type])
  candidates = [
    json.loads(line)
    for line in (build.output_dir / "candidates.jsonl").read_text(
      encoding="utf-8").splitlines()
    if line
  ]
  _assert_candidate_types(candidates, candidate_type)
  score = score_seeded_experiment(SeededScorerOptions(
    run_dir=run_dir,
    config_id=config_id,
    registry_path=REGISTRY,
    score_run_id=score_run_id,
  ))
  return score.summary


@pytest.mark.parametrize(
  "case",
  CHECKOUT_CASES,
  ids=[case["case_id"].replace("-", "_") for case in CHECKOUT_CASES],
)
def test_checkout_case_clean_and_seeded_recovery(
  case: dict,
  tmp_path: Path,
) -> None:
  """Acquire one source-pinned pair and verify matched recovery, not totals."""
  case_id = case["case_id"]
  case_root = tmp_path / case_id
  clean = case_root / "clean"
  seeded = case_root / "seeded"
  _capture(clean, case["clean_profile"])
  _capture(seeded, case["seeded_profile"])

  clean_summary = _recover(
    clean,
    candidate_type=case["candidate_type"],
    config_id=case["seeded_profile"],
    score_run_id=f"checkout-{case_id}-clean",
  )
  seeded_summary = _recover(
    seeded,
    candidate_type=case["candidate_type"],
    config_id=case["seeded_profile"],
    score_run_id=f"checkout-{case_id}-seeded",
  )

  assert clean_summary["counts"]["expected_seeds"] == 1
  assert clean_summary["counts"]["recovered_seeds"] == 0
  assert clean_summary["counts"]["matched_candidates"] == 0
  assert seeded_summary["counts"]["expected_seeds"] == 1
  assert seeded_summary["counts"]["recovered_seeds"] == 1
  assert seeded_summary["counts"]["matched_candidates"] == (
    case["expected_candidate_cardinality"])
