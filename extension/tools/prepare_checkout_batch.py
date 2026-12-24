"""Prepare conservative Checkout contracts from fresh paired evidence.

The committed Checkout specifications are pre-acquisition membership inputs.
This adapter turns one input into an executable ``batch-spec-v1`` only after
the corresponding clean/seeded artifacts and scorer outputs exist.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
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
  _git,
  _score_summaries,
  find_case_evidence_root,
  graph_evidence_required,
  tracked_tree_sha256,
)


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SPEC_ROOT = REPOSITORY_ROOT / "extension" / "artifact_validation" / "batch-specs"
TEMPLATE_NAMES = (
  "checkout-33-initial-ordinary-preparation-v1.json",
  "checkout-27-early-post-interaction-preparation-v1.json",
  "checkout-27-late-post-interaction-preparation-v1.json",
  "checkout-21-graph-preparation-v1.json",
)
APP_ROOT = "benchmarks/local-spas/checkout-flow"
REGISTRY = "benchmarks/registry/benchmark-case-registry.json"
TRACKER = "benchmarks/case-tracker.csv"
CONTRACT_ROOT = (
  "extension/artifact_validation/contracts/checkout-scaled-batch-review-pending"
)
MANUAL_CONTRACT_CASES = frozenset({
  "co-sem-027", "co-sem-067", "co-sem-086", "co-sem-089", "co-sem-090",
  "co-sem-094", "co-sem-097", "co-sem-102", "co-sem-103", "co-sem-104",
  "co-sem-112", "co-sem-127", "co-sem-128", "co-sem-129", "co-sem-130",
  "co-sem-132", "co-sem-139",
})

# No Checkout control has completed independent expectation review yet.
CONTROL_EXPECTATIONS: dict[str, dict[str, dict[str, int]]] = {}
EXPECTED_SOURCE = {
  "commit": "658b692329057a7b2b54be76cfcca276a6e3d594",
  "tree": "b97fe0741cad849159bd80172a7ec9603439adb2",
}
EXPECTED_APP_TREE = "cd3a2dcc9c15912a3bb6c654f83a1cfa0376f4ad"
EXPECTED_APP_FILE_COUNT = 52
EXPECTED_APP_DIGEST = "0840940e56679baa5379126f4b997e7e57c41da6bb64a7a16a74b92f3def29be"
EXPECTED_LOCK_DIGEST = "d8b9e7a5ee06bf0697540cb441e955bdc48c1ffb5679e8cddc2aec2315d54d67"


def _read_json(path: Path) -> dict[str, Any]:
  value = json.loads(path.read_text(encoding="utf-8"))
  if not isinstance(value, dict):
    raise ValueError(f"JSON root must be an object: {path}")
  return value


def _write_json(path: Path, value: Any) -> None:
  path.parent.mkdir(parents=True, exist_ok=True)
  path.write_text(
    json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _sha256(path: Path) -> str:
  return hashlib.sha256(path.read_bytes()).hexdigest()


def _verify_checkout_source(repository: Path, template: dict[str, Any]) -> None:
  source = template.get("source") or {}
  application = template.get("application") or {}
  expected_metadata = {
    "source.commit": (source.get("commit"), EXPECTED_SOURCE["commit"]),
    "source.tree": (source.get("tree"), EXPECTED_SOURCE["tree"]),
    "application.git_tree": (application.get("git_tree"), EXPECTED_APP_TREE),
    "application.tracked_file_count": (
      application.get("tracked_file_count"), EXPECTED_APP_FILE_COUNT),
    "application.tracked_content_sha256": (
      application.get("tracked_content_sha256"), EXPECTED_APP_DIGEST),
    "application.lockfile_sha256": (
      application.get("lockfile_sha256"), EXPECTED_LOCK_DIGEST),
  }
  for label, (observed, expected) in expected_metadata.items():
    if observed != expected:
      raise ValueError(
        f"Checkout source metadata mismatch for {label}: "
        f"expected={expected!r}, observed={observed!r}")

  app_root = repository / APP_ROOT
  lockfile = repository / APP_ROOT / "package-lock.json"
  if not app_root.is_dir():
    raise ValueError(f"Checkout source directory is missing: {app_root}")
  if not lockfile.is_file():
    raise ValueError(f"Checkout lockfile is missing: {lockfile}")

  head = str(_git(repository, "rev-parse", "HEAD")).strip()
  root_tree = str(_git(repository, "rev-parse", "HEAD^{tree}")).strip()
  app_tree = str(_git(repository, "rev-parse", f"HEAD:{APP_ROOT}")).strip()
  actual = {
    "HEAD": (head, EXPECTED_SOURCE["commit"]),
    "root tree": (root_tree, EXPECTED_SOURCE["tree"]),
    "Checkout subtree": (app_tree, EXPECTED_APP_TREE),
  }
  for label, (observed, expected) in actual.items():
    if observed != expected:
      raise ValueError(
        f"Checkout source identity mismatch for {label}: "
        f"expected={expected}, observed={observed}")

  source_status = str(_git(
    repository, "status", "--porcelain=v1", "--untracked-files=all", "--", APP_ROOT,
  )).strip()
  if source_status:
    raise ValueError(f"Checkout source working tree is not clean: {source_status}")
  file_count, content_digest = tracked_tree_sha256(repository, head, APP_ROOT)
  if file_count != EXPECTED_APP_FILE_COUNT:
    raise ValueError(
      "Checkout tracked file-count mismatch: "
      f"expected={EXPECTED_APP_FILE_COUNT}, observed={file_count}")
  if content_digest != EXPECTED_APP_DIGEST:
    raise ValueError(
      "Checkout canonical content mismatch: "
      f"expected={EXPECTED_APP_DIGEST}, observed={content_digest}")
  lock_digest = _sha256(lockfile)
  if lock_digest != EXPECTED_LOCK_DIGEST:
    raise ValueError(
      "Checkout lockfile mismatch: "
      f"expected={EXPECTED_LOCK_DIGEST}, observed={lock_digest}")


def load_templates(repository: Path = REPOSITORY_ROOT) -> list[dict[str, Any]]:
  templates = [
    _read_json(repository / "extension" / "artifact_validation" / "batch-specs" / name)
    for name in TEMPLATE_NAMES
  ]
  case_ids = []
  for template in templates:
    if template.get("schema_version") != "batch-spec-v1":
      raise ValueError("Checkout preparation template has the wrong schema")
    if template.get("status") != "preparation-pending":
      raise ValueError("Checkout preparation template is not safely pending")
    case_ids.extend(item["case_id"] for item in template.get("cases", []))
  if len(case_ids) != 108 or len(set(case_ids)) != 108:
    raise ValueError("Checkout templates must contain 108 unique cases")

  with (repository / TRACKER).open(encoding="utf-8-sig", newline="") as handle:
    # Backward transition-dependent cases are validated in extension/artifact_validation/backward-transition-v1,
    # not in these batch templates.
    implemented = {
      row["case_id"] for row in csv.DictReader(handle)
      if row["app"] == "checkout" and row["status"] == "implemented"
      and "transition-direction: backward" not in row.get("notes", "")
    }
  if set(case_ids) != implemented:
    raise ValueError(
      "Checkout template membership mismatch: "
      f"missing={sorted(implemented - set(case_ids))}, "
      f"unexpected={sorted(set(case_ids) - implemented)}")
  return templates


def _unresolved_contract(
  case_id: str,
  variant: dict[str, Any],
  reason: str,
) -> dict[str, Any]:
  profile = f"checkout-{case_id}"
  mutation = _resolve_authoritative_mutation(
    "checkout-flow", profile, REPOSITORY_ROOT)
  expected = variant.get("expected_state") or {}
  routes = expected.get("routes") or []
  states = expected.get("benchmark_state_ids") or []
  return {
    "schema_version": "artifact-isolation-contract-v1",
    "case_id": case_id,
    "application": "checkout-flow",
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
        "No expected artifact difference was invented without fresh paired evidence.",
        "This provisional contract cannot be formally reviewed or executed as-is.",
      ],
    },
  }


def _declared_scorer_runs(
  case_id: str,
  seeded_profile: str,
  run_ids: object,
  phase: str,
) -> dict[str, dict[str, Any]]:
  if not isinstance(run_ids, dict) or set(run_ids) != {"clean", "seeded"}:
    raise ValueError(f"explicit clean/seeded scorer run IDs are required for {case_id}")
  if any(not isinstance(value, str) or not value for value in run_ids.values()):
    raise ValueError(f"invalid scorer run ID declaration for {case_id}")
  if len(set(run_ids.values())) != 2:
    raise ValueError(f"duplicate scorer run ID declaration for {case_id}")
  return {
    label: {
      "run_id": run_ids[label],
      "application": "checkout-flow",
      "case_id": case_id,
      "configuration": seeded_profile,
      "profile": "checkout-clean-v1" if label == "clean" else seeded_profile,
      "phase": phase,
    }
    for label in ("clean", "seeded")
  }


def _one_declared_target(
  case_id: str,
  planned: dict[str, Any],
  variant: dict[str, Any],
) -> tuple[str, str | None]:
  planned_target = planned.get("target") or {}
  expected_target = variant.get("expected_state") or {}
  planned_routes = planned_target.get("routes") or []
  planned_states = planned_target.get("states") or []
  expected_routes = expected_target.get("routes") or []
  expected_states = expected_target.get("benchmark_state_ids") or []
  if any(len(values) != 1 for values in (
    planned_routes, planned_states, expected_routes, expected_states,
  )):
    raise ValueError(
      f"{case_id} requires one authoritative route and canonical target state")
  planned_identity = (planned_routes[0], planned_states[0])
  expected_identity = (expected_routes[0], expected_states[0])
  if planned_identity != expected_identity:
    raise ValueError(
      f"{case_id} target declaration conflict: "
      f"planned={planned_identity!r}, registry={expected_identity!r}")
  route, canonical_state = planned_identity
  if not isinstance(route, str) or not route:
    raise ValueError(f"{case_id} target route is missing or malformed")
  if canonical_state is not None and (
    not isinstance(canonical_state, str) or not canonical_state
  ):
    raise ValueError(f"{case_id} target canonical state is malformed")
  return planned_identity


def _state_metadata_canonical_identity(
  case_id: str,
  label: str,
  metadata: dict[str, Any],
) -> str | None:
  identities: list[str | None] = []
  if "benchmark_state_id" in metadata:
    identities.append(metadata["benchmark_state_id"])
  focused = metadata.get("focused_acquisition")
  if focused is not None and not isinstance(focused, dict):
    raise ValueError(f"{case_id} {label} focused acquisition is malformed")
  if isinstance(focused, dict) and "benchmark_state_id" in focused:
    identities.append(focused["benchmark_state_id"])
  if not identities:
    raise ValueError(
      f"{case_id} {label} state metadata has no canonical identity")
  if any(
    identity is not None
    and (not isinstance(identity, str) or not identity)
    for identity in identities
  ):
    raise ValueError(
      f"{case_id} {label} state metadata canonical identity is malformed")
  if any(identity != identities[0] for identity in identities[1:]):
    raise ValueError(
      f"{case_id} {label} state metadata canonical identities conflict")
  return identities[0]


def _resolve_run_target_state(
  case_id: str,
  label: str,
  run: Path,
  route: str,
  canonical_state: str | None,
) -> str:
  metadata = _read_json(run / "run_metadata.json")
  if not isinstance(metadata, dict):
    raise ValueError(f"{case_id} {label} run metadata is malformed")
  states = metadata.get("states")
  if not isinstance(states, list):
    raise ValueError(f"{case_id} {label} run has no state inventory")
  matches = [
    state for state in states
    if isinstance(state, dict)
    and "benchmark_state_id" in state
    and state.get("route") == route
    and state.get("benchmark_state_id") == canonical_state
  ]
  if len(matches) != 1:
    raise ValueError(
      f"{case_id} {label} target state resolution expected one "
      f"{canonical_state} {route} state, found {len(matches)}")
  inventory = matches[0]
  state_id = inventory.get("state_id")
  if not isinstance(state_id, str) or not state_id:
    raise ValueError(f"{case_id} {label} target state has no state_id")
  inventory_route = inventory.get("route")
  inventory_canonical = inventory.get("benchmark_state_id")
  if not isinstance(inventory_route, str) or not inventory_route:
    raise ValueError(f"{case_id} {label} inventory route is malformed")
  if inventory_canonical is not None and (
    not isinstance(inventory_canonical, str) or not inventory_canonical
  ):
    raise ValueError(
      f"{case_id} {label} inventory canonical identity is malformed")

  state_metadata_path = run / "states" / state_id / "metadata.json"
  if not state_metadata_path.is_file():
    raise ValueError(
      f"{case_id} {label} target state metadata is missing: {state_id}")
  state_metadata = _read_json(state_metadata_path)
  if not isinstance(state_metadata, dict):
    raise ValueError(f"{case_id} {label} target state metadata is malformed")
  actual_state_id = state_metadata.get("state_id")
  if not isinstance(actual_state_id, str) or not actual_state_id:
    raise ValueError(f"{case_id} {label} state metadata state_id is malformed")
  if actual_state_id != state_id:
    raise ValueError(
      f"{case_id} {label} state ID conflict: "
      f"inventory={state_id!r}, metadata={actual_state_id!r}")
  actual_route = state_metadata.get("route")
  if not isinstance(actual_route, str) or not actual_route:
    raise ValueError(f"{case_id} {label} state metadata route is malformed")
  actual_canonical = _state_metadata_canonical_identity(
    case_id, label, state_metadata)
  if actual_route != inventory_route or actual_route != route:
    raise ValueError(
      f"{case_id} {label} route conflict: target={route!r}, "
      f"inventory={inventory_route!r}, metadata={actual_route!r}")
  if (
    actual_canonical != inventory_canonical
    or actual_canonical != canonical_state
  ):
    raise ValueError(
      f"{case_id} {label} canonical identity conflict: "
      f"target={canonical_state!r}, inventory={inventory_canonical!r}, "
      f"metadata={actual_canonical!r}")
  return state_id


def _verify_target_candidate(
  case_id: str,
  planned: dict[str, Any],
  variant: dict[str, Any],
  summaries: dict[str, dict[str, Any]],
  seeded_state: str,
) -> None:
  clean_counts = summaries["clean"].get("counts") or {}
  expected_clean = {"expected_seeds": 1, "recovered_seeds": 0,
                    "matched_candidates": 0}
  if any(clean_counts.get(key) != value for key, value in expected_clean.items()):
    raise ValueError(
      f"{case_id} clean scorer result is not the required 0/1 baseline")

  expected_cardinality = planned.get("expected_candidate_cardinality")
  seeded_counts = summaries["seeded"].get("counts") or {}
  expected_seeded = {"expected_seeds": 1, "recovered_seeds": 1,
                     "matched_candidates": expected_cardinality}
  if any(seeded_counts.get(key) != value for key, value in expected_seeded.items()):
    raise ValueError(
      f"{case_id} seeded scorer result does not match the declared cardinality")

  summary = _read_json(Path(summaries["seeded"]["path"]))
  results = summary.get("results")
  if not isinstance(results, list) or len(results) != 1:
    raise ValueError(f"{case_id} seeded scorer result membership is ambiguous")
  result = results[0]
  candidates = result.get("matched_candidates")
  states = result.get("matched_states")
  if (
    not isinstance(candidates, list)
    or len(candidates) != expected_cardinality
    or not isinstance(states, list)
    or len(states) != 1
  ):
    raise ValueError(f"{case_id} seeded target candidate binding is ambiguous")
  expected_type = variant.get("candidate_type")
  if any(
    candidate.get("candidate_type") != expected_type
    or candidate.get("state_id") != seeded_state
    or not candidate.get("candidate_id")
    for candidate in candidates
    if isinstance(candidate, dict)
  ) or any(not isinstance(candidate, dict) for candidate in candidates):
    raise ValueError(f"{case_id} matched candidate is bound to the wrong target state")
  matched_state = states[0]
  if not isinstance(matched_state, dict) or matched_state.get("state_id") != seeded_state:
    raise ValueError(f"{case_id} scorer matched a different target state")


def resolve_observed_target_states(
  case_id: str,
  planned: dict[str, Any],
  variant: dict[str, Any],
  evidence_root: Path,
  summaries: dict[str, dict[str, Any]],
) -> tuple[str, str]:
  """Resolve one evidence-backed clean/seeded target-state pair for drafting."""
  route, canonical_state = _one_declared_target(case_id, planned, variant)
  clean_state = _resolve_run_target_state(
    case_id, "clean", evidence_root / "clean", route, canonical_state)
  seeded_state = _resolve_run_target_state(
    case_id, "seeded", evidence_root / "seeded", route, canonical_state)
  _verify_target_candidate(case_id, planned, variant, summaries, seeded_state)
  return clean_state, seeded_state


def _select_smoke_cases(cases: list[dict[str, Any]]) -> list[str]:
  executable = [case for case in cases if "quarantine" not in case]
  graph = [case["case_id"] for case in executable
           if case["graph_evidence"]["required"]]
  ordinary = [case["case_id"] for case in executable
              if not case["graph_evidence"]["required"]]
  selected = []
  if ordinary:
    selected.append(ordinary[0])
  if graph:
    selected.append(graph[0])
  for case in executable:
    if case["case_id"] not in selected:
      selected.append(case["case_id"])
    if len(selected) == 2:
      break
  return selected


def prepare(
  repository: Path,
  template_path: Path,
  preparation_root: Path,
  spec_path: Path,
  summary_path: Path,
) -> dict[str, Any]:
  repository = repository.resolve()
  preparation_root = preparation_root.resolve()
  templates = load_templates(repository)
  template = _read_json(template_path.resolve())
  if template.get("batch_id") not in {item["batch_id"] for item in templates}:
    raise ValueError("template is not one of the authoritative Checkout partitions")
  _verify_checkout_source(repository, template)

  registry = load_benchmark_registry(repository / REGISTRY)
  variants = {
    item["variant_id"]: item for item in registry["variants"]
    if item.get("app") == "checkout-flow"
  }
  cases = []
  preparation = []
  for planned in template["cases"]:
    case_id = planned["case_id"]
    variant = variants[case_id]
    contract_relative = f"{CONTRACT_ROOT}/{case_id}.json"
    contract_path = repository / Path(*PurePosixPath(contract_relative).parts)
    graph_required = graph_evidence_required(variant)
    evidence_root = None
    try:
      evidence_root = find_case_evidence_root(preparation_root, case_id)
    except ValueError as exc:
      evidence_error = str(exc)
    else:
      evidence_error = None

    scorer_runs = _declared_scorer_runs(
      case_id, variant["profile"], planned.get("scorer_run_ids"), "remaining")
    summaries = (
      _score_summaries(evidence_root, scorer_runs, verify_phase=False)
      if evidence_root else {}
    )
    if evidence_error is None and not {"clean", "seeded"} <= set(summaries):
      raise ValueError(f"clean/seeded scorer outputs are missing for {case_id}")

    if case_id in MANUAL_CONTRACT_CASES:
      reason = (
        "The audit requires manual contract preparation for coordinated, media, "
        "or graph-dependent semantics."
      )
      contract_value = _unresolved_contract(case_id, variant, reason)
      quarantine = {"disposition": "INSUFFICIENT_EVIDENCE", "reason": reason}
      report = {"overall_status": "NOT_RUN"}
    elif evidence_error is not None:
      contract_value = _unresolved_contract(case_id, variant, evidence_error)
      quarantine = {
        "disposition": "BLOCKED",
        "reason": f"Fresh paired Checkout evidence is unavailable: {evidence_error}",
      }
      report = {"overall_status": "NOT_RUN"}
    else:
      assert evidence_root is not None
      clean, seeded = evidence_root / "clean", evidence_root / "seeded"
      try:
        clean_state, seeded_state = resolve_observed_target_states(
          case_id, planned, variant, evidence_root, summaries)
        contract_value = draft_observed_contract(
          "checkout-flow", case_id, clean, seeded,
          graph_required=graph_required,
          clean_source_state=clean_state,
          seeded_source_state=seeded_state,
        )
        report = validate_case(clean, seeded, contract_from_dict(contract_value))
      except ValueError as exc:
        reason = f"Target-state contract preparation rejected: {exc}"
        contract_value = _unresolved_contract(case_id, variant, reason)
        report = {"overall_status": "NOT_RUN"}
        quarantine = {
          "disposition": "INSUFFICIENT_EVIDENCE",
          "reason": reason,
        }
      else:
        unresolved = (contract_value.get("draft_review") or {}).get(
          "unresolved_expectations", [])
        quarantine = None
        if report["overall_status"] != "PASS" or unresolved:
          quarantine = {
            "disposition": "INSUFFICIENT_EVIDENCE",
            "reason": (
              "The conservative Checkout draft is not executable under the "
              f"production isolation validator: {report['overall_status']}."
            ),
          }
    _write_json(contract_path, contract_value)
    controls, control_overrides, control_validation = validate_control_expectations(
      CONTROL_EXPECTATIONS.get(case_id, {}), summaries)
    if control_validation["errors"]:
      control_reason = (
        f"Control validation {control_validation['status']}: "
        + "; ".join(control_validation["errors"])
      )
      if quarantine is None:
        quarantine = {"disposition": "INSUFFICIENT_EVIDENCE", "reason": control_reason}
      else:
        quarantine["reason"] += f" {control_reason}"

    case = {
      "case_id": case_id,
      "candidate_type": variant["candidate_type"],
      "clean_profile": "checkout-clean-v1",
      "seeded_profile": variant["profile"],
      "focused_test_node": planned["focused_test_node"],
      "interaction_path": planned["interaction_path"],
      "target": planned["target"],
      "contract": {"path": contract_relative, "sha256": _sha256(contract_path)},
      "graph_evidence": {
        "required": graph_required,
        "requirement": variant.get("graph_context_needed"),
        **({"validation": "artifact-contract"} if graph_required else {}),
        "helpful": variant.get("graph_context_needed") == "helpful_not_required",
      },
      "expected_recovery": {
        "clean": dict(ZERO_CONTROL_OUTCOME),
        "seeded": {
          "recovered": 1,
          "matched": planned["expected_candidate_cardinality"],
        },
      },
      "controls": controls,
      **({"control_overrides": control_overrides} if control_overrides else {}),
      "limitations": [
        "Candidate recovery is deterministic taxonomy-guided scoring, not LLM confirmation.",
        "The contract was prepared from fresh clean and seeded evidence and remains review-pending.",
      ],
      **({"quarantine": quarantine} if quarantine else {}),
    }
    cases.append(case)
    preparation.append({
      "case_id": case_id,
      "contract_path": contract_relative,
      "contract_sha256": _sha256(contract_path),
      "preparation_validation": report["overall_status"],
      "quarantine": quarantine,
      "clean_run": str(evidence_root / "clean") if evidence_root else None,
      "seeded_run": str(evidence_root / "seeded") if evidence_root else None,
      "control_validation": control_validation,
    })

  smoke_cases = _select_smoke_cases(cases)
  smoke_set = set(smoke_cases)
  planned_by_id = {item["case_id"]: item for item in template["cases"]}
  for case in cases:
    case["scorer_runs"] = _declared_scorer_runs(
      case["case_id"], case["seeded_profile"],
      planned_by_id[case["case_id"]].get("scorer_run_ids"),
      "smoke" if case["case_id"] in smoke_set else "remaining",
    )

  spec = {
    **{key: value for key, value in template.items()
       if key not in {"cases", "smoke_cases", "status"}},
    "status": "evidence-pilot",
    "smoke_cases": smoke_cases,
    "control_default": dict(ZERO_CONTROL_OUTCOME),
    "shared_limitations": [
      "All contracts remain review-pending; this package creates no formal approval.",
      "Generated contracts consulted seeded evidence and make no clean-first provenance claim.",
      "The package is external evidence and is not selected by the active artifact policy.",
    ],
    "cases": cases,
  }
  _write_json(spec_path, spec)
  summary = {
    "schema_version": "checkout-contract-preparation-summary-v1",
    "batch_id": template["batch_id"],
    "source": template["source"],
    "case_count": len(cases),
    "manual_contract_count": sum(
      case["case_id"] in MANUAL_CONTRACT_CASES for case in cases),
    "executable_count": sum("quarantine" not in case for case in cases),
    "quarantined_count": sum("quarantine" in case for case in cases),
    "cases": preparation,
  }
  _write_json(summary_path, summary)
  return summary


def main() -> None:
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument("--repository", type=Path, default=REPOSITORY_ROOT)
  parser.add_argument("--template", type=Path, required=True)
  parser.add_argument("--preparation-root", type=Path, required=True)
  parser.add_argument("--spec", type=Path, required=True)
  parser.add_argument("--summary", type=Path, required=True)
  args = parser.parse_args()
  print(json.dumps(prepare(
    args.repository, args.template, args.preparation_root,
    args.spec, args.summary,
  ), indent=2, ensure_ascii=False))


if __name__ == "__main__":
  main()
