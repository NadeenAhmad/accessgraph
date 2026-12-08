"""Inventory, draft, and serialise artifact-isolation contracts.

Drafting is deliberately conservative. The legacy state-local path reads
authoritative mutation metadata and one clean artifact. The observed scaled
path explicitly compares retained clean and seeded evidence, records that
seeded consultation, and makes no clean-first provenance claim. Unsupported or
ambiguous effects remain review-pending for manual assessment.
"""
from __future__ import annotations

import argparse
import csv
import difflib
import json
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from typing import Any

from src.analysis.evaluation.benchmark_registry import load_benchmark_registry

from extension.tools.artifact_isolation import (
  ApprovedEffect,
  AxReplacement,
  DestinationInvariant,
  DomFact,
  DomDifference,
  IsolationContract,
  StateContract,
  TransitionContract,
  TransitionSide,
  _Node,
  _Text,
  _index_dom,
  _normalise_ax,
  _read_json,
  _resolve_authoritative_mutation,
  _resolve_state,
  compare_dom,
  contract_from_dict,
  validate_case,
)


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SUPPORTED_APPLICATIONS = (
  "booking-scheduler", "checkout-flow", "course-portal", "finance-portal",
  "task-manager",
)
LEGACY_INVENTORY_APPLICATIONS = ("course-portal", "finance-portal")
TRACKER = REPOSITORY_ROOT / "extension" / "benchmarks" / "case-tracker-extension.csv"
CONTRACT_ROOT = REPOSITORY_ROOT / "extension" / "artifact_validation" / "contracts"
ZERO_CONTROL_OUTCOME = {"recovered": 0, "matched": 0}

DIRECT_ATTRIBUTE_EFFECTS = {
  "accessibleName": "aria-label",
  "alt": "alt",
  "ariaChecked": "aria-checked",
  "ariaExpanded": "aria-expanded",
  "ariaCurrent": "aria-current",
  "ariaPressed": "aria-pressed",
  "autocomplete": "autocomplete",
  "href": "href",
  "lang": "lang",
  "src": "src",
}
AX_REVIEW_PROPERTIES = {"accessibleName", "alt", "ariaChecked", "ariaExpanded", "text"}

PROPERTY_CLASS = {
  **{name: "direct-dom-attribute" for name in DIRECT_ATTRIBUTE_EFFECTS},
  "text": "direct-dom-text",
  "title": "document-title",
  "headerIds": "compound-table-relationship",
  "rowHeaderId": "compound-table-relationship",
  "rowHeaderSource": "compound-table-relationship",
  "columnHeaderId": "compound-table-relationship",
  "id": "identity-changing-dom-attribute",
  "labelText": "label-and-accessible-name",
  "labelledBy": "accessibility-relationship",
  "trackSrc": "media-track-source",
}


def _tracker_rows() -> list[dict[str, str]]:
  with TRACKER.open(encoding="utf-8-sig", newline="") as handle:
    return list(csv.DictReader(handle))


def _variants(
  applications: tuple[str, ...] = LEGACY_INVENTORY_APPLICATIONS,
) -> dict[str, dict[str, Any]]:
  variants: dict[str, dict[str, Any]] = {}
  for application in applications:
    registry = load_benchmark_registry(
      REPOSITORY_ROOT / "extension" / "registry" / application
      / "benchmark-case-registry.json")
    variants.update({item["variant_id"]: item for item in registry["variants"]})
  return variants


def _contracted_case_ids() -> set[str]:
  # The remaining-case inventory is measured from the ten independently
  # approved baseline contracts. Pilot contracts remain part of the development
  # authoring backlog until they receive the same approval.
  approved = CONTRACT_ROOT / "approved"
  return {path.stem for path in approved.glob("*.json")}


def build_inventory() -> dict[str, Any]:
  variants = _variants()
  contracted = _contracted_case_ids()
  records = []
  for row in _tracker_rows():
    if (
      row["app"] not in LEGACY_INVENTORY_APPLICATIONS
      or row["status"] != "implemented"
      or row["case_id"] in contracted
    ):
      continue
    case_id, application = row["case_id"], row["app"]
    mutation = _resolve_authoritative_mutation(
      application, f"{application}-{case_id}", REPOSITORY_ROOT)
    graph = variants[case_id].get("graph_context_needed") == "required"
    properties = [effect.property for effect in mutation.effects]
    classes = [PROPERTY_CLASS.get(prop, "behavioral-or-structural") for prop in properties]
    unresolved = [asdict(item) for item in mutation.subject_resolutions
                  if not item.subject_exists or not item.targets or item.metadata_error]
    draftable = (
      not graph
      and not unresolved
      and all(prop in DIRECT_ATTRIBUTE_EFFECTS or prop == "text" for prop in properties)
    )
    records.append({
      "case_id": case_id,
      "application": application,
      "taxonomy": row["violation_type"],
      "effect_properties": properties,
      "effect_classes": classes,
      "effect_count": len(mutation.effects),
      "affected_subjects": sorted({effect.subject_id for effect in mutation.effects}),
      "affected_subject_count": len({effect.subject_id for effect in mutation.effects}),
      "graph_dependency": "graph-dependent" if graph else "state-local",
      "stable_targets": list(mutation.targets),
      "stable_target_available": not unresolved and bool(mutation.targets),
      "unresolved_subjects": unresolved,
      "required_dom_transformations": classes,
      "required_ax_review": any(prop in AX_REVIEW_PROPERTIES for prop in properties),
      "destination_invariants": "required" if graph else "not-applicable",
      "draft_classification": "generic-draft" if draftable else "manual-authoring",
    })

  summary = {
    "case_count": len(records),
    "by_application": dict(sorted(Counter(item["application"] for item in records).items())),
    "by_taxonomy": dict(sorted(Counter(item["taxonomy"] for item in records).items())),
    "by_effect_property": dict(sorted(Counter(
      prop for item in records for prop in item["effect_properties"]).items())),
    "by_affected_subject_count": {
      str(key): value for key, value in sorted(Counter(
        item["affected_subject_count"] for item in records).items())
    },
    "by_graph_dependency": dict(sorted(Counter(
      item["graph_dependency"] for item in records).items())),
    "by_target_availability": dict(sorted(Counter(
      "available" if item["stable_target_available"] else "missing"
      for item in records).items())),
    "by_draft_classification": dict(sorted(Counter(
      item["draft_classification"] for item in records).items())),
  }
  return {"schema_version": "artifact-contract-inventory-v1", "summary": summary,
          "cases": records}


def contract_to_dict(contract: IsolationContract) -> dict[str, Any]:
  return asdict(contract)


def _effect_value(value: Any) -> str | None:
  if isinstance(value, bool):
    return str(value).lower()
  if isinstance(value, (str, int, float)):
    return str(value)
  return None


def _direct_text(node: _Node) -> _Text | None:
  meaningful = [item for item in node.children
                if isinstance(item, _Text) and item.value.strip()]
  return meaningful[0] if len(meaningful) == 1 else None


def _evidence_path(path: Path) -> str:
  try:
    return path.resolve().relative_to(REPOSITORY_ROOT).as_posix()
  except ValueError:
    return str(path.resolve())


def _ax_replacements(clean_state: Path, seeded_state: Path) -> tuple[AxReplacement, ...]:
  """Derive small exact AX replacements from two successful snapshots."""
  clean_metadata = _read_json(clean_state / "metadata.json")
  seeded_metadata = _read_json(seeded_state / "metadata.json")
  if [clean_metadata.get("aria_snapshot", {}).get("status"),
      seeded_metadata.get("aria_snapshot", {}).get("status")] != ["ok", "ok"]:
    raise ValueError("clean and seeded AX captures must both report success")
  clean = _normalise_ax(_read_json(clean_state / "aria_snapshot.json")["raw"])
  seeded = _normalise_ax(_read_json(seeded_state / "aria_snapshot.json")["raw"])
  if clean == seeded:
    return ()
  clean_lines, seeded_lines = clean.splitlines(), seeded.splitlines()
  opcodes = difflib.SequenceMatcher(None, clean_lines, seeded_lines).get_opcodes()
  changed = [index for index, item in enumerate(opcodes) if item[0] != "equal"]
  replacements: list[AxReplacement] = []
  start = 0
  while start < len(changed):
    end = start
    while (
      end + 1 < len(changed)
      and changed[end + 1] == changed[end] + 2
      and opcodes[changed[end] + 1][2] - opcodes[changed[end] + 1][1] <= 2
    ):
      end += 1
    first, last = opcodes[changed[start]], opcodes[changed[end]]
    clean_start, clean_end = first[1], last[2]
    seeded_start, seeded_end = first[3], last[4]
    if clean_start == clean_end:
      if clean_start:
        clean_start -= 1
        seeded_start -= 1
      elif clean_end < len(clean_lines):
        clean_end += 1
        seeded_end += 1
    if seeded_start == seeded_end:
      if seeded_start:
        clean_start -= 1
        seeded_start -= 1
      elif seeded_end < len(seeded_lines):
        clean_end += 1
        seeded_end += 1
    replacements.append(AxReplacement(
      "\n".join(clean_lines[clean_start:clean_end]),
      "\n".join(seeded_lines[seeded_start:seeded_end]),
    ))
    start = end + 1
  return tuple(replacements)


def _one_transition(run: Path, source_state: str) -> tuple[dict[str, Any], dict[str, Any]]:
  graph = _read_json(run / "graph.json")
  source_dir, _ = _resolve_state(run, source_state)
  edges = [edge for edge in graph.get("edges", []) if edge.get("from") == source_dir.name]
  if len(edges) != 1:
    raise ValueError(
      f"expected one observed transition from {source_state}, found {len(edges)}")
  destination = edges[0].get("to")
  if not isinstance(destination, str):
    raise ValueError("observed transition has no destination state")
  _, destination_metadata = _resolve_state(run, destination)
  return edges[0], destination_metadata


def _transition_side_from_evidence(
  edge: dict[str, Any], destination: dict[str, Any],
) -> TransitionSide:
  trigger = edge.get("action", {}).get("primary_trigger")
  if not isinstance(trigger, dict) or not trigger:
    raise ValueError("observed transition has no primary trigger identity")
  destination_state = edge.get("to")
  return TransitionSide(
    destination_state=destination_state,
    expected_route=destination.get("route"),
    expected_canonical_state=destination.get("benchmark_state_id"),
    expected_url=destination.get("route"),
    trigger=trigger,
  )


def _destination_invariant(run: Path, state: str) -> DestinationInvariant:
  state_dir, _ = _resolve_state(run, state)
  indexed, errors = _index_dom((state_dir / "dom.html").read_text(encoding="utf-8"))
  if errors:
    raise ValueError(f"destination DOM identity is ambiguous: {errors}")
  headings = [
    item for item in indexed.values()
    if isinstance(item, _Node) and item.tag == "h1"
  ]
  if len(headings) != 1:
    raise ValueError(f"destination must expose one h1, found {len(headings)}")
  text = _direct_text(headings[0])
  if text is None:
    raise ValueError("destination h1 must expose one direct text node")
  raw_ax = _normalise_ax(_read_json(state_dir / "aria_snapshot.json")["raw"])
  fragments = [line for line in raw_ax.splitlines()
               if "heading " in line and "[level=1]" in line]
  if len(fragments) != 1:
    raise ValueError(
      f"destination AX snapshot must expose one level-one heading, found {len(fragments)}")
  return DestinationInvariant(
    state=state,
    dom_facts=(DomFact(path=text.key, field="text", value=text.value),),
    ax_fragments=(fragments[0],),
  )


def _sole_state_selector(run: Path, side: str) -> str:
  metadata = _read_json(run / "run_metadata.json")
  states = metadata.get("states")
  if not isinstance(states, list) or len(states) != 1:
    raise ValueError(
      f"explicit {side} source state is required for a multi-state run")
  state_id = states[0].get("state_id") if isinstance(states[0], dict) else None
  if not isinstance(state_id, str) or not state_id:
    raise ValueError(f"{side} run does not declare one usable state ID")
  return state_id


def draft_observed_contract(
  application: str,
  case_id: str,
  clean_run: Path,
  seeded_run: Path,
  *,
  graph_required: bool = False,
  source_state: str | None = None,
  clean_source_state: str | None = None,
  seeded_source_state: str | None = None,
) -> dict[str, Any]:
  """Draft an exact review-pending contract from retained clean/seeded evidence.

  This path is intentionally explicit about seeded-evidence consultation. It is
  intended for scaled preparation, not an affirmative contract decision.
  """
  clean_run, seeded_run = clean_run.resolve(), seeded_run.resolve()
  profile_prefix = {
    "booking-scheduler": "booking",
    "checkout-flow": "checkout",
  }.get(application, application)
  profile = f"{profile_prefix}-{case_id}"
  mutation = _resolve_authoritative_mutation(application, profile, REPOSITORY_ROOT)
  if mutation.seeds != (case_id,):
    raise ValueError(f"profile {profile!r} is not an independent single-seed profile")
  clean_selector = clean_source_state or source_state or _sole_state_selector(
    clean_run, "clean")
  seeded_selector = seeded_source_state or source_state or _sole_state_selector(
    seeded_run, "seeded")
  clean_state, clean_meta = _resolve_state(clean_run, clean_selector)
  seeded_state, seeded_meta = _resolve_state(seeded_run, seeded_selector)
  if clean_meta.get("route") != seeded_meta.get("route"):
    raise ValueError("clean and seeded source routes differ")
  if clean_meta.get("benchmark_state_id") != seeded_meta.get("benchmark_state_id"):
    raise ValueError("clean and seeded canonical source states differ")
  differences, _, parse_errors = compare_dom(
    (clean_state / "dom.html").read_text(encoding="utf-8"),
    (seeded_state / "dom.html").read_text(encoding="utf-8"),
  )
  if parse_errors:
    raise ValueError(f"source DOM identity is ambiguous: {parse_errors}")
  states = [StateContract(
    label=clean_meta.get("focused_state_name") or clean_selector,
    clean_state=clean_selector,
    seeded_state=seeded_selector,
    expected_route=clean_meta.get("route"),
    expected_canonical_state=clean_meta.get("benchmark_state_id"),
    dom_differences=tuple(differences),
    ax_replacements=_ax_replacements(clean_state, seeded_state),
  )]
  transition = None
  if graph_required:
    clean_edge, clean_destination = _one_transition(clean_run, clean_selector)
    seeded_edge, seeded_destination = _one_transition(seeded_run, seeded_selector)
    clean_side = _transition_side_from_evidence(clean_edge, clean_destination)
    seeded_side = _transition_side_from_evidence(seeded_edge, seeded_destination)
    equivalent = (
      clean_side.expected_route == seeded_side.expected_route
      and clean_side.expected_canonical_state == seeded_side.expected_canonical_state
    )
    label = None
    clean_invariant = seeded_invariant = None
    if equivalent:
      label = "observed-destination"
      clean_destination_dir, clean_destination_meta = _resolve_state(
        clean_run, clean_side.destination_state)
      seeded_destination_dir, _ = _resolve_state(
        seeded_run, seeded_side.destination_state)
      destination_differences, _, destination_errors = compare_dom(
        (clean_destination_dir / "dom.html").read_text(encoding="utf-8"),
        (seeded_destination_dir / "dom.html").read_text(encoding="utf-8"),
      )
      if destination_errors:
        raise ValueError(f"destination DOM identity is ambiguous: {destination_errors}")
      states.append(StateContract(
        label=label,
        clean_state=clean_side.destination_state,
        seeded_state=seeded_side.destination_state,
        expected_route=clean_side.expected_route,
        expected_canonical_state=clean_side.expected_canonical_state,
        dom_differences=tuple(destination_differences),
        ax_replacements=_ax_replacements(clean_destination_dir, seeded_destination_dir),
      ))
    else:
      clean_invariant = _destination_invariant(clean_run, clean_side.destination_state)
      seeded_invariant = _destination_invariant(seeded_run, seeded_side.destination_state)
    transition = TransitionContract(
      source_clean_state=clean_selector,
      source_seeded_state=seeded_selector,
      clean=clean_side,
      seeded=seeded_side,
      destinations_equivalent=equivalent,
      destination_comparison_label=label,
      clean_invariant=clean_invariant,
      seeded_invariant=seeded_invariant,
    )

  contract = IsolationContract(
    case_id=case_id,
    application=application,
    profile=profile,
    effects=mutation.effects,
    mutation_targets=mutation.targets,
    states=tuple(states),
    transition=transition,
  )
  value = {
    "schema_version": "artifact-isolation-contract-v1",
    **contract_to_dict(contract),
    "draft_review": {
      "status": "review-pending",
      "preparation_method": "observed-clean-seeded-exact-draft-v1",
      "derived_from": {
        "authoritative_profile": profile,
        "clean_run": _evidence_path(clean_run),
        "seeded_run": _evidence_path(seeded_run),
        "clean_source_state": clean_selector,
        "seeded_source_state": seeded_selector,
      },
      "seeded_artifact_consulted": True,
      "clean_first_provenance_claimed": False,
      "formal_approval_created": False,
      "unsupported_effects": [],
      "unresolved_expectations": [],
      "manual_decisions": [
        "The draft binds exact observed DOM and accessibility differences to the authoritative mutation metadata.",
        "Seeded evidence was consulted during scaled preparation; no clean-first or formal-approval claim is made.",
      ],
    },
  }
  report = validate_case(clean_run, seeded_run, contract_from_dict(value))
  if report["overall_status"] != "PASS":
    value["draft_review"]["unresolved_expectations"] = [
      "The production isolation validator did not accept this generated draft.",
    ]
    value["draft_review"]["preparation_validation"] = {
      "status": report["overall_status"],
      "provenance_status": report["provenance"]["status"],
      "unexpected_difference_count": len(report.get("unexpected_differences", [])),
      "missing_evidence_count": len(report.get("missing_evidence", [])),
    }
  else:
    value["draft_review"]["preparation_validation"] = {"status": "PASS"}
  return value


def draft_state_local_contract(application: str, case_id: str, clean_run: Path,
                               state_selector: str | None = None) -> dict[str, Any]:
  """Draft a direct-effect contract from authoritative metadata and clean evidence."""
  clean_run = clean_run.resolve()
  profile = f"{application}-{case_id}"
  mutation = _resolve_authoritative_mutation(application, profile, REPOSITORY_ROOT)
  if mutation.seeds != (case_id,):
    raise ValueError(f"profile {profile!r} is not an independent single-seed profile")
  run_metadata = _read_json(clean_run / "run_metadata.json")
  if state_selector is None:
    states = run_metadata.get("states", [])
    if len(states) != 1:
      raise ValueError("state selector is required when the clean run has multiple states")
    state_selector = states[0]["state_id"]
  state_dir, state_meta = _resolve_state(clean_run, state_selector)
  dom_path = state_dir / "dom.html"
  indexed, parse_errors = _index_dom(dom_path.read_text(encoding="utf-8"))
  if parse_errors:
    raise ValueError(f"clean DOM identity is ambiguous: {parse_errors}")

  differences: list[DomDifference] = []
  unsupported: list[dict[str, Any]] = []
  for effect, resolution in zip(mutation.effects, mutation.subject_resolutions, strict=True):
    if (not resolution.subject_exists or not resolution.targets
        or resolution.metadata_error):
      unsupported.append({"effect": asdict(effect), "reason": "unresolved subject identity"})
      continue
    if len(resolution.targets) != 1:
      unsupported.append({
        "effect": asdict(effect),
        "reason": "direct drafting does not support multi-target effect semantics",
      })
      continue
    node = indexed.get(f"testid:{resolution.targets[0]}")
    if not isinstance(node, _Node):
      unsupported.append({"effect": asdict(effect), "reason": "target absent from clean DOM"})
      continue
    seeded_value = _effect_value(effect.value)
    if effect.property in DIRECT_ATTRIBUTE_EFFECTS and seeded_value is not None:
      attribute = DIRECT_ATTRIBUTE_EFFECTS[effect.property]
      differences.append(DomDifference(
        node.key, "attribute", attribute, node.attrs.get(attribute), seeded_value))
    elif effect.property == "text" and seeded_value is not None:
      text = _direct_text(node)
      if text is None:
        unsupported.append({
          "effect": asdict(effect),
          "reason": "target does not have exactly one nonempty direct text node",
        })
      else:
        differences.append(DomDifference(
          text.key, "text", "value", text.value, seeded_value))
    else:
      unsupported.append({"effect": asdict(effect), "reason": "unsupported effect semantics"})

  contract = IsolationContract(
    case_id=case_id,
    application=application,
    profile=profile,
    effects=mutation.effects,
    mutation_targets=mutation.targets,
    states=(StateContract(
      label=state_meta.get("focused_state_name") or state_dir.name,
      clean_state=state_selector,
      seeded_state=state_selector,
      expected_route=state_meta.get("route"),
      expected_canonical_state=state_meta.get("benchmark_state_id"),
      dom_differences=tuple(differences),
    ),),
  )
  return {
    "schema_version": "artifact-isolation-contract-v1",
    **contract_to_dict(contract),
    "draft_review": {
      "status": "manual-review-required" if unsupported or any(
        effect.property in AX_REVIEW_PROPERTIES for effect in mutation.effects) else "dom-draft-complete",
      "derived_from": {
        "authoritative_profile": profile,
        "clean_run": str(clean_run.relative_to(REPOSITORY_ROOT)),
        "clean_state": state_selector,
      },
      "seeded_artifact_consulted": False,
      "ax_review_required": any(
        effect.property in AX_REVIEW_PROPERTIES for effect in mutation.effects),
      "unsupported_effects": unsupported,
    },
  }


def _write_json(path: Path, value: Any) -> None:
  path.parent.mkdir(parents=True, exist_ok=True)
  path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def validate_control_expectations(
  declared: dict[str, dict[str, int]],
  summaries: dict[str, dict[str, Any]],
) -> tuple[list[str], dict[str, dict[str, int]], dict[str, Any]]:
  """Compare scorer controls with independent declarations.

  Observed output is never promoted into an expectation. Missing declarations
  and missing executions remain distinguishable from failed configured checks.
  """
  observed_labels = set(summaries) - {"clean", "seeded"}
  declared_labels = set(declared)
  undeclared = sorted(observed_labels - declared_labels)
  missing = sorted(declared_labels - observed_labels)
  checks = []
  mismatched = []

  for label in sorted(declared_labels | observed_labels):
    expected = declared.get(label)
    summary = summaries.get(label)
    counts = (summary or {}).get("counts") or {}
    observed = None if summary is None else {
      "recovered": counts.get("recovered_seeds"),
      "matched": counts.get("matched_candidates"),
    }
    if expected is None:
      status = "NOT_CONFIGURED"
    elif observed is None:
      status = "NOT_RUN"
    elif observed != expected:
      status = "FAIL"
      mismatched.append(label)
    else:
      status = "PASS"
    checks.append({
      "label": label,
      "status": status,
      "expected": expected,
      "observed": observed,
    })

  errors = []
  if undeclared:
    errors.append(
      "observed controls lack independently declared expectations: "
      + ", ".join(undeclared))
  if missing:
    errors.append("declared controls were not executed: " + ", ".join(missing))
  if mismatched:
    errors.append("control outcomes did not match expectations: " + ", ".join(mismatched))

  if undeclared:
    status = "NOT_CONFIGURED"
  elif missing:
    status = "NOT_RUN"
  elif mismatched:
    status = "FAIL"
  elif declared:
    status = "PASS"
  else:
    status = "NOT_CONFIGURED"

  overrides = {
    label: dict(expected)
    for label, expected in sorted(declared.items())
    if expected != ZERO_CONTROL_OUTCOME
  }
  return sorted(declared), overrides, {
    "status": status,
    "checks": checks,
    "errors": errors,
  }


def main() -> None:
  parser = argparse.ArgumentParser(description=__doc__)
  subparsers = parser.add_subparsers(dest="command", required=True)
  inventory = subparsers.add_parser("inventory")
  inventory.add_argument("--json", type=Path)
  draft = subparsers.add_parser("draft")
  draft.add_argument("--application", required=True,
                     choices=SUPPORTED_APPLICATIONS)
  draft.add_argument("--case-id", required=True)
  draft.add_argument("--clean-run", required=True, type=Path)
  draft.add_argument("--state")
  draft.add_argument("--json", type=Path)
  observed = subparsers.add_parser("draft-observed")
  observed.add_argument("--application", required=True,
                        choices=SUPPORTED_APPLICATIONS)
  observed.add_argument("--case-id", required=True)
  observed.add_argument("--clean-run", required=True, type=Path)
  observed.add_argument("--seeded-run", required=True, type=Path)
  observed.add_argument("--state")
  observed.add_argument("--graph-required", action="store_true")
  observed.add_argument("--json", type=Path)
  args = parser.parse_args()
  if args.command == "inventory":
    result = build_inventory()
  elif args.command == "draft":
    result = draft_state_local_contract(
      args.application, args.case_id, args.clean_run, args.state)
  else:
    result = draft_observed_contract(
      args.application, args.case_id, args.clean_run, args.seeded_run,
      graph_required=args.graph_required, source_state=args.state)
  if args.json:
    _write_json(args.json, result)
  print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
  main()
