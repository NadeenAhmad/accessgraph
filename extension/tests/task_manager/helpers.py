from __future__ import annotations

import json
import shutil
from pathlib import Path

from extension.scripts.task_manager.runner import (
  TASK_MANAGER_CLEAN_PROFILE,
  TASK_MANAGER_TM_SEM_010_PROFILE,
  TASK_MANAGER_TM_SEM_101_PROFILE,
  TASK_MANAGER_TM_SEM_102_PROFILE,
  TASK_MANAGER_TM_SEM_107_PROFILE,
  TASK_MANAGER_TM_SEM_109_PROFILE,
  TASK_MANAGER_TM_SEM_103_PROFILE,
  TASK_MANAGER_TM_SEM_112_PROFILE,
  TASK_MANAGER_TM_SEM_014_PROFILE,
  TASK_MANAGER_TM_SEM_113_PROFILE,
  TASK_MANAGER_TM_SEM_005_PROFILE,
  TASK_MANAGER_TM_SEM_104_PROFILE,
  TASK_MANAGER_TM_SEM_110_PROFILE,
  TASK_MANAGER_TM_SEM_111_PROFILE,
  TASK_MANAGER_TM_SEM_004_PROFILE,
  TASK_MANAGER_TM_SEM_006_PROFILE,
  TASK_MANAGER_TM_SEM_114_PROFILE,
  TASK_MANAGER_TM_SEM_015_PROFILE,
  capture_task_manager_state,
  capture_task_manager_transition,
  open_task_manager_run,
)
from extension.tools.validate_artifact_contracts import load_expected_case_ids, validate_manifest
from src.analysis.candidates import build_semantic_candidates
from src.analysis.evaluation.benchmark_registry import load_benchmark_registry
from src.analysis.evaluation.seeded_scorer import SeededScorerOptions, score_seeded_experiment


REPO_ROOT = Path(__file__).resolve().parents[3]
BACKWARD_COHORT = REPO_ROOT / "extension/artifact_validation/backward-transition-v1"
REGISTRY = REPO_ROOT / "extension" / "registry" / "task-manager" / "benchmark-case-registry.json"
CLEAN = TASK_MANAGER_CLEAN_PROFILE
PROFILE_010 = TASK_MANAGER_TM_SEM_010_PROFILE
PROFILE_101 = TASK_MANAGER_TM_SEM_101_PROFILE
PROFILE_102 = TASK_MANAGER_TM_SEM_102_PROFILE
PROFILE_107 = TASK_MANAGER_TM_SEM_107_PROFILE
PROFILE_109 = TASK_MANAGER_TM_SEM_109_PROFILE
PROFILE_103 = TASK_MANAGER_TM_SEM_103_PROFILE
PROFILE_112 = TASK_MANAGER_TM_SEM_112_PROFILE
PROFILE_014 = TASK_MANAGER_TM_SEM_014_PROFILE
PROFILE_113 = TASK_MANAGER_TM_SEM_113_PROFILE
PROFILE_005 = TASK_MANAGER_TM_SEM_005_PROFILE
PROFILE_104 = TASK_MANAGER_TM_SEM_104_PROFILE
PROFILE_110 = TASK_MANAGER_TM_SEM_110_PROFILE
PROFILE_111 = TASK_MANAGER_TM_SEM_111_PROFILE
PROFILE_004 = TASK_MANAGER_TM_SEM_004_PROFILE
PROFILE_006 = TASK_MANAGER_TM_SEM_006_PROFILE
PROFILE_114 = TASK_MANAGER_TM_SEM_114_PROFILE
PROFILE_015 = TASK_MANAGER_TM_SEM_015_PROFILE
PROFILE = PROFILE_101


def validate_backward_case_manifest(case_id: str, run_dir: Path, tmp_path: Path) -> dict:
  """Validate one fresh pair with the reviewed cohort's authoritative graph scope."""
  membership = load_expected_case_ids(BACKWARD_COHORT / "cohort-membership.json")
  assert case_id in membership
  manifest = json.loads((BACKWARD_COHORT / "validation-manifest.json").read_text(encoding="utf-8"))
  entries = manifest["cases"]
  assert len(entries) == len(membership)
  assert {entry["case_id"] for entry in entries} == membership
  entry = next(entry for entry in entries if entry["case_id"] == case_id)
  assert entry["contract"] == f"contracts/{case_id}.json"
  assert entry["clean_run"] == f"cases/{case_id}/clean"
  assert entry["seeded_run"] == f"cases/{case_id}/seeded"
  manifest["cases"] = [{
    **entry,
    "contract": str(BACKWARD_COHORT / entry["contract"]),
    "clean_run": "clean",
    "seeded_run": "seeded",
  }]
  manifest_path = tmp_path / f"{case_id}-validation-manifest.json"
  manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
  return validate_manifest(
    manifest_path, run_dir, {case_id},
    graph_requirements_path=BACKWARD_COHORT / "graph-validation-requirements.json",
    tracker_path=BACKWARD_COHORT / "cohort-tracker.csv",
    graph_inventory_path=BACKWARD_COHORT / "graph-inventory.json",
  )


def run_async(browser_fixture, coroutine):
  loop, _ = browser_fixture
  return loop.run_until_complete(coroutine)


def registry_variant(case_id: str) -> dict:
  registry = load_benchmark_registry(REGISTRY)
  matches = [item for item in registry["variants"] if item["variant_id"] == case_id]
  assert len(matches) == 1
  return matches[0]


async def acquire(
  browser_fixture,
  base_url: str,
  run_dir: Path,
  *,
  profile,
  target_state: str = "create-validation",
  inspect=None,
):
  _, browser = browser_fixture
  async with open_task_manager_run(
    browser,
    base_url=base_url,
    profile=profile,
    target_state=target_state,
  ) as run:
    observed = await inspect(run) if inspect is not None else None
    await capture_task_manager_state(run, run_dir)
  return observed


async def acquire_completed_empty_transition(
  browser_fixture,
  base_url: str,
  run_dir: Path,
  *,
  profile,
  inspect=None,
):
  _, browser = browser_fixture
  async with open_task_manager_run(
    browser,
    base_url=base_url,
    profile=profile,
    target_state="delete-dialog",
  ) as run:
    await capture_task_manager_transition(
      run,
      run_dir,
      destination_state="completed-empty",
    )
    observed = await inspect(run) if inspect is not None else None
  return observed


async def acquire_create_success_transition(
  browser_fixture,
  base_url: str,
  run_dir: Path,
  *,
  profile,
  inspect=None,
):
  _, browser = browser_fixture
  async with open_task_manager_run(
    browser,
    base_url=base_url,
    profile=profile,
    target_state="create-validation",
  ) as run:
    await capture_task_manager_transition(
      run,
      run_dir,
      destination_state="create-success",
    )
    observed = await inspect(run) if inspect is not None else None
  return observed


def build_candidates(
  run_dir: Path,
  candidate_type: str = "button-label-mismatch",
) -> list[dict]:
  build = build_semantic_candidates(run_dir, candidate_types=[candidate_type])
  candidates = [
    json.loads(line)
    for line in (build.output_dir / "candidates.jsonl").read_text(encoding="utf-8").splitlines()
    if line
  ]
  serialized = json.dumps(candidates).casefold()
  for case_id in (
    "tm-sem-010", "tm-sem-101", "tm-sem-102", "tm-sem-103", "tm-sem-107", "tm-sem-109",
    "tm-sem-112",
    "tm-sem-014",
    "tm-sem-113",
    "tm-sem-005",
    "tm-sem-104",
    "tm-sem-110",
    "tm-sem-111",
    "tm-sem-004",
    "tm-sem-006",
    "tm-sem-114",
    "tm-sem-015",
  ):
    assert case_id not in serialized
    assert f"task-manager-{case_id}" not in serialized
  return candidates


def score(
  run_dir: Path,
  case_id: str,
  label: str,
  *,
  profile: str = PROFILE,
  candidate_type: str = "button-label-mismatch",
  registry_path: Path = REGISTRY,
):
  build_candidates(run_dir, candidate_type)
  return score_existing_candidates(
    run_dir,
    case_id,
    label,
    profile=profile,
    registry_path=registry_path,
  )


def score_existing_candidates(
  run_dir: Path,
  case_id: str,
  label: str,
  *,
  profile: str = PROFILE,
  registry_path: Path = REGISTRY,
):
  result = score_seeded_experiment(SeededScorerOptions(
    run_dir=run_dir,
    config_id=profile,
    registry_path=registry_path,
    score_run_id=f"{case_id}-{label}",
  ))
  counts = result.summary["counts"]
  assert counts["expected_seeds"] == 1
  return counts["recovered_seeds"], counts["matched_candidates"]


def score_counterfactual(
  run_dir: Path,
  case_id: str,
  label: str,
  scratch: Path,
  mutate,
  *,
  profile: str = PROFILE,
  candidate_type: str = "button-label-mismatch",
):
  root = scratch / f"registry-{label}"
  shutil.copytree(REGISTRY.parent, root)
  family = root / "families" / f"{candidate_type}.json"
  data = json.loads(family.read_text(encoding="utf-8"))
  variant = next(item for item in data["variants"] if item["variant_id"] == case_id)
  mutate(variant)
  family.write_text(json.dumps(data), encoding="utf-8")
  return score(
    run_dir,
    case_id,
    label,
    profile=profile,
    candidate_type=candidate_type,
    registry_path=root / REGISTRY.name,
  )
