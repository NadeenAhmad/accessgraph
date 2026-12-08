"""Prepare conservative Booking contracts and an explicit scaled-batch spec."""
from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import json
import subprocess
from dataclasses import asdict
from pathlib import Path, PurePosixPath
from typing import Any

from src.analysis.evaluation.benchmark_registry import load_benchmark_registry

from extension.tools.artifact_contracts import (
  ZERO_CONTROL_OUTCOME,
  draft_observed_contract,
  validate_control_expectations,
)
from extension.tools.artifact_isolation import (
  _resolve_authoritative_mutation,
  contract_from_dict,
  validate_case,
)
from extension.tools.scaled_batch import (
  _score_summaries,
  find_case_evidence_root,
  tracked_tree_sha256,
)


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
CASE_IDS = (
  "bs-sem-112", "bs-sem-113", "bs-sem-114", "bs-sem-115", "bs-sem-116",
  "bs-sem-117", "bs-sem-118", "bs-sem-119", "bs-sem-120", "bs-sem-121",
  "bs-sem-122", "bs-sem-123", "bs-sem-124", "bs-sem-125", "bs-sem-126",
  "bs-sem-127", "bs-sem-128", "bs-sem-129", "bs-sem-130", "bs-sem-131",
  "bs-sem-132", "bs-sem-133", "bs-sem-134", "bs-sem-135", "bs-sem-136",
  "bs-sem-137", "bs-sem-138", "bs-sem-139", "bs-sem-140", "bs-sem-141",
  "bs-sem-142", "bs-sem-143", "bs-sem-144", "bs-sem-145", "bs-sem-147",
  "bs-sem-148", "bs-sem-149", "bs-sem-150", "bs-sem-151", "bs-sem-152",
  "bs-sem-153", "bs-sem-154", "bs-sem-155", "bs-sem-156", "bs-sem-157",
  "bs-sem-158", "bs-sem-159", "bs-sem-160", "bs-sem-161", "bs-sem-162",
)
EXISTING_CONTRACTS = frozenset({
  "bs-sem-142", "bs-sem-143", "bs-sem-144", "bs-sem-145",
  "bs-sem-147", "bs-sem-148", "bs-sem-149", "bs-sem-150",
})
TEST_MODULE = "tests/test_booking_accessgraph_integration.py"
APP_ROOT = "benchmarks/local-spas/booking-scheduler"
REGISTRY = "benchmarks/registry/benchmark-case-registry.json"
TRACKER = "benchmarks/case-tracker.csv"
# These expectations come from the focused tests that author the retained
# control runs. Scorer output is evidence to compare, never an expectation.
CONTROL_EXPECTATIONS: dict[str, dict[str, dict[str, int]]] = {
  "bs-sem-113": {"june-16-control": dict(ZERO_CONTROL_OUTCOME)},
  "bs-sem-115": {"source-only": dict(ZERO_CONTROL_OUTCOME)},
  "bs-sem-137": {"cross-bs-sem-136": dict(ZERO_CONTROL_OUTCOME)},
  "bs-sem-151": {"as-152-seeded": dict(ZERO_CONTROL_OUTCOME)},
  "bs-sem-152": {"as-151-seeded": dict(ZERO_CONTROL_OUTCOME)},
}


def _sha256(path: Path) -> str:
  return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_json(path: Path, value: Any) -> None:
  path.parent.mkdir(parents=True, exist_ok=True)
  path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _git(repository: Path, *args: str) -> str:
  return subprocess.run(
    ["git", "-C", str(repository), *args], check=True,
    capture_output=True, text=True,
  ).stdout.strip()


def _tracker_inventory(repository: Path) -> dict[str, dict[str, str]]:
  with (repository / TRACKER).open(encoding="utf-8-sig", newline="") as handle:
    rows = {
      row["case_id"]: row for row in csv.DictReader(handle)
      if row["app"] == "booking-scheduler" and row["status"] == "implemented"
    }
  if set(rows) != set(CASE_IDS):
    raise ValueError(
      f"Booking inventory mismatch: missing={sorted(set(CASE_IDS) - set(rows))}, "
      f"unexpected={sorted(set(rows) - set(CASE_IDS))}")
  return rows


def _test_nodes(repository: Path) -> dict[str, str]:
  module = repository / TEST_MODULE
  parsed = ast.parse(module.read_text(encoding="utf-8"))
  names = [node.name for node in parsed.body if isinstance(node, ast.FunctionDef)]
  result: dict[str, str] = {}
  for case_id in CASE_IDS:
    prefix = f"test_{case_id.replace('-', '_')}_"
    matches = [name for name in names if name.startswith(prefix)]
    if len(matches) != 1:
      raise ValueError(f"expected one focused test for {case_id}, found {matches}")
    result[case_id] = f"{TEST_MODULE}::{matches[0]}"
  return result


def _contract_path(case_id: str) -> str:
  if case_id in EXISTING_CONTRACTS:
    return f"extension/artifact_validation/contracts/booking-review-pending/{case_id}.json"
  return (
    "extension/artifact_validation/contracts/booking-scaled-batch-review-pending/"
    f"{case_id}.json"
  )


def _control_configuration(
  case_id: str,
  summaries: dict[str, dict[str, Any]],
) -> tuple[list[str], dict[str, dict[str, int]], dict[str, Any]]:
  return validate_control_expectations(
    CONTROL_EXPECTATIONS.get(case_id, {}), summaries)


def _unresolved_contract(case_id: str, variant: dict[str, Any], reason: str) -> dict[str, Any]:
  profile = f"booking-{case_id}"
  mutation = _resolve_authoritative_mutation(
    "booking-scheduler", profile, REPOSITORY_ROOT)
  expected = variant.get("expected_state") or {}
  routes = expected.get("routes") or []
  states = expected.get("benchmark_state_ids") or []
  return {
    "schema_version": "artifact-isolation-contract-v1",
    "case_id": case_id,
    "application": "booking-scheduler",
    "profile": profile,
    "effects": [asdict(item) for item in mutation.effects],
    "mutation_targets": list(mutation.targets),
    "states": [{
      "label": "unresolved-source",
      "clean_state": "state_0000",
      "seeded_state": "state_0000",
      "expected_route": routes[0] if len(routes) == 1 else None,
      "expected_canonical_state": states[0] if len(states) == 1 else None,
      "dom_differences": [],
      "ax_replacements": [],
    }],
    "transition": None,
    "draft_review": {
      "status": "review-pending",
      "preparation_method": "quarantined-incomplete-observed-draft-v1",
      "derived_from": {"authoritative_profile": profile},
      "seeded_artifact_consulted": False,
      "clean_first_provenance_claimed": False,
      "formal_approval_created": False,
      "unsupported_effects": [],
      "unresolved_expectations": [reason],
      "preparation_validation": {"status": "NOT_RUN"},
      "manual_decisions": [
        "No expected mutation difference was invented after focused preparation failed.",
        "The case remains quarantined until its focused candidate-count regression is resolved.",
      ],
    },
  }


def prepare(
  repository: Path,
  preparation_root: Path,
  spec_path: Path,
  summary_path: Path,
) -> dict[str, Any]:
  repository, preparation_root = repository.resolve(), preparation_root.resolve()
  rows = _tracker_inventory(repository)
  nodes = _test_nodes(repository)
  registry = load_benchmark_registry(repository / REGISTRY)
  variants = {item["variant_id"]: item for item in registry["variants"]}
  if not set(CASE_IDS) <= set(variants):
    raise ValueError("Booking registry does not contain every explicit batch member")

  cases = []
  preparation = []
  for case_id in CASE_IDS:
    variant = variants[case_id]
    evidence_root = None
    try:
      evidence_root = find_case_evidence_root(preparation_root, case_id)
    except ValueError as exc:
      preparation_error = str(exc)
    else:
      preparation_error = None
    contract_relative = _contract_path(case_id)
    contract_path = repository / Path(*PurePosixPath(contract_relative).parts)
    graph_required = variant.get("graph_context_needed") == "required"
    generated = case_id not in EXISTING_CONTRACTS
    if generated and preparation_error is not None:
      contract_value = _unresolved_contract(case_id, variant, preparation_error)
      _write_json(contract_path, contract_value)
      report = {"overall_status": "NOT_RUN"}
    elif generated:
      assert evidence_root is not None
      clean, seeded = evidence_root / "clean", evidence_root / "seeded"
      contract_value = draft_observed_contract(
        "booking-scheduler", case_id, clean, seeded,
        graph_required=graph_required,
        source_state="state_0000",
      )
      _write_json(contract_path, contract_value)
    else:
      contract_value = json.loads(contract_path.read_text(encoding="utf-8"))
    if preparation_error is None:
      assert evidence_root is not None
      clean, seeded = evidence_root / "clean", evidence_root / "seeded"
      report = validate_case(clean, seeded, contract_from_dict(contract_value))
    unresolved = (contract_value.get("draft_review") or {}).get(
      "unresolved_expectations", [])
    quarantine = None
    if preparation_error is not None:
      quarantine = {
        "disposition": "BLOCKED",
        "reason": f"Focused preparation did not produce complete clean/seeded evidence: {preparation_error}",
      }
    elif report["overall_status"] != "PASS" or unresolved:
      quarantine = {
        "disposition": "INSUFFICIENT_EVIDENCE",
        "reason": (
          "The conservative draft is not executable under the production "
          f"isolation validator: {report['overall_status']}."
        ),
      }

    summaries = _score_summaries(preparation_root, case_id)
    if preparation_error is None and not {"clean", "seeded"} <= set(summaries):
      raise ValueError(f"clean/seeded scorer outputs are missing for {case_id}")
    controls, control_overrides, control_validation = _control_configuration(
      case_id, summaries)
    if control_validation["errors"]:
      control_reason = (
        f"Control validation {control_validation['status']}: "
        + "; ".join(control_validation["errors"])
      )
      if quarantine is None:
        quarantine = {
          "disposition": "INSUFFICIENT_EVIDENCE",
          "reason": control_reason,
        }
      else:
        quarantine["reason"] += f" {control_reason}"
    expected_state = variant.get("expected_state") or {}
    case = {
      "case_id": case_id,
      "candidate_type": variant["candidate_type"],
      "clean_profile": None,
      "seeded_profile": variant["profile"],
      "focused_test_node": nodes[case_id],
      "interaction_path": variant.get("workflow_state") or rows[case_id].get("notes", ""),
      "target": {
        "routes": expected_state.get("routes"),
        "states": expected_state.get("benchmark_state_ids"),
      },
      "contract": {"path": contract_relative, "sha256": _sha256(contract_path)},
      "graph_evidence": {
        "required": graph_required,
        **({"validation": "artifact-contract"} if graph_required else {}),
        "helpful": variant.get("graph_context_needed") == "helpful_not_required",
      },
      "expected_recovery": {
        "clean": {"recovered": 0, "matched": 0},
        "seeded": {"recovered": 1, "matched": 1},
      },
      "controls": controls,
      **({"control_overrides": control_overrides} if control_overrides else {}),
      "limitations": [
        "Candidate recovery is deterministic taxonomy-guided scoring, not LLM confirmation.",
        *( ["This contract was prepared from retained clean and seeded evidence and requires formal review."]
           if generated else []),
      ],
    }
    if quarantine is not None:
      case["quarantine"] = quarantine
    cases.append(case)
    preparation.append({
      "case_id": case_id,
      "contract_origin": "generated" if generated else "existing",
      "contract_path": contract_relative,
      "contract_sha256": _sha256(contract_path),
      "preparation_validation": report["overall_status"],
      "quarantine": quarantine,
      "clean_run": str(evidence_root / "clean") if evidence_root else None,
      "seeded_run": str(evidence_root / "seeded") if evidence_root else None,
      "control_count": len(controls),
      "control_validation": control_validation,
    })

  commit = _git(repository, "rev-parse", "HEAD")
  tree = _git(repository, "rev-parse", "HEAD^{tree}")
  app_tree = _git(repository, "rev-parse", f"HEAD:{APP_ROOT}")
  file_count, app_digest = tracked_tree_sha256(repository, commit, APP_ROOT)
  spec = {
    "schema_version": "batch-spec-v1",
    "batch_id": f"booking-50-scaled-evidence-{commit[:8]}-v1",
    "status": "evidence-pilot",
    "source": {"commit": commit, "tree": tree},
    "application": {
      "name": "booking-scheduler",
      "source_root": APP_ROOT,
      "git_tree": app_tree,
      "tracked_file_count": file_count,
      "tracked_content_sha256": app_digest,
      "lockfile": f"{APP_ROOT}/package-lock.json",
      "lockfile_sha256": _sha256(repository / APP_ROOT / "package-lock.json"),
      "python_requirements": [
        {"path": name, "sha256": _sha256(repository / name)}
        for name in ("requirements.txt", "requirements-dev.txt")
      ],
      "registry": REGISTRY,
    },
    "selection": {
      "tracker": TRACKER,
      "application": "booking-scheduler",
      "status": "implemented",
      "exclude_active_policy": True,
    },
    "smoke_cases": ["bs-sem-112", "bs-sem-123"],
    "control_default": {"recovered": 0, "matched": 0},
    "shared_limitations": [
      "All contracts remain review-pending; this package creates no formal approval.",
      "Generated contracts consulted seeded evidence and make no clean-first provenance claim.",
      "The package is external evidence and is not selected by the active artifact policy.",
    ],
    "cases": cases,
  }
  _write_json(spec_path, spec)
  summary = {
    "schema_version": "booking-contract-preparation-summary-v1",
    "source": spec["source"],
    "case_count": len(cases),
    "existing_contract_count": len(EXISTING_CONTRACTS),
    "generated_contract_count": len(cases) - len(EXISTING_CONTRACTS),
    "executable_count": sum("quarantine" not in case for case in cases),
    "quarantined_count": sum("quarantine" in case for case in cases),
    "cases": preparation,
  }
  _write_json(summary_path, summary)
  return summary


def main() -> None:
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument("--repository", type=Path, default=REPOSITORY_ROOT)
  parser.add_argument("--preparation-root", type=Path, required=True)
  parser.add_argument("--spec", type=Path, required=True)
  parser.add_argument("--summary", type=Path, required=True)
  args = parser.parse_args()
  print(json.dumps(prepare(
    args.repository, args.preparation_root, args.spec, args.summary,
  ), indent=2, ensure_ascii=False))


if __name__ == "__main__":
  main()
