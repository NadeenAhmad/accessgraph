"""Validate a manifest of clean/seeded artifact pairs against reviewed contracts."""
from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from collections.abc import Collection
from pathlib import Path

from extension.tools.artifact_isolation import (
  DestinationReference,
  Status,
  contract_from_dict,
  normalized_url_identity,
  validate_case,
)
from extension.tools.graph_references import (
  GraphReferenceError,
  load_graph_reference_recipes,
  validate_graph_reference,
)
from extension.tools.transformed_references import (
  TransformedReferenceError,
  approval_record_sha256,
  load_transformation_authorizations,
  validate_transformed_reference,
)


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
ARTIFACT_VALIDATION_ROOT = REPOSITORY_ROOT / "extension" / "artifact_validation"
DEFAULT_GRAPH_REQUIREMENTS = ARTIFACT_VALIDATION_ROOT / "graph-validation-requirements.json"
DEFAULT_TRACKER = REPOSITORY_ROOT / "extension" / "benchmarks" / "case-tracker-extension.csv"
DEFAULT_CHECKOUT_TRACKER = REPOSITORY_ROOT / "benchmarks" / "case-tracker.csv"
DEFAULT_GRAPH_INVENTORY = ARTIFACT_VALIDATION_ROOT / "remaining-case-inventory.json"
DEFAULT_TRANSFORMED_REQUIREMENTS = (
  ARTIFACT_VALIDATION_ROOT / "transformed-reference-requirements.json")
CHECKOUT_GRAPH_APPLICATION = "checkout-flow"
CHECKOUT_TRACKER_APPLICATION = "checkout"


def _read_json(path: Path) -> dict:
  return json.loads(path.read_text(encoding="utf-8"))


class ManifestIntegrityError(ValueError):
  """Raised before execution when a validation manifest is not trustworthy."""


def _nonempty_string(value: object, label: str) -> str:
  if not isinstance(value, str) or not value.strip():
    raise ManifestIntegrityError(f"{label} must be a nonempty string")
  return value.strip()


def _sha256(value: object, label: str) -> str:
  digest = _nonempty_string(value, label)
  if len(digest) != 64 or any(character not in "0123456789abcdef" for character in digest):
    raise ManifestIntegrityError(f"{label} must be a lowercase SHA-256 digest")
  return digest


def _unique_case_ids(values: Collection[str], label: str) -> frozenset[str]:
  case_ids = [_nonempty_string(value, f"{label} case id") for value in values]
  if not case_ids:
    raise ManifestIntegrityError(f"{label} must contain at least one case id")
  duplicates = sorted(case_id for case_id, count in Counter(case_ids).items() if count > 1)
  if duplicates:
    raise ManifestIntegrityError(f"{label} contains duplicate case ids: {', '.join(duplicates)}")
  return frozenset(case_ids)


def _load_tracker_rows(path: Path) -> list[dict[str, str]]:
  try:
    with path.resolve(strict=True).open(encoding="utf-8-sig", newline="") as handle:
      reader = csv.DictReader(handle)
      rows = list(reader)
      fieldnames = set(reader.fieldnames or ())
  except (FileNotFoundError, OSError, UnicodeDecodeError, csv.Error) as exc:
    raise ManifestIntegrityError(f"invalid tracker {path}: {exc}") from exc
  required = {"case_id", "status", "app", "notes"}
  if not rows or not required <= fieldnames:
    raise ManifestIntegrityError(
      f"tracker {path} must contain {', '.join(sorted(required))} columns")
  _unique_case_ids([row.get("case_id", "") for row in rows], f"tracker {path}")
  return rows


def load_expected_case_ids(
  path: Path,
  *,
  applications: frozenset[str] | None = None,
) -> frozenset[str]:
  """Load an expected cohort independently of the manifest under validation."""
  path = path.resolve(strict=True)
  if path.suffix.casefold() == ".csv":
    rows = _load_tracker_rows(path)
    values = []
    patterns = {
      "booking-scheduler": re.compile(r"^bs-sem-[0-9]{3}$"),
      "course-portal": re.compile(r"^cp-sem-[0-9]{3}$"),
      "finance-portal": re.compile(r"^fp-sem-[0-9]{3}$"),
      "task-manager": re.compile(r"^tm-sem-[0-9]{3}$"),
    }
    if applications is not None and "checkout" in applications:
      patterns["checkout"] = re.compile(r"^co-sem-[0-9]{3}$")
    for row in rows:
      if row.get("status", "").strip() != "implemented":
        continue
      case_id, application = row["case_id"].strip(), row["app"].strip()
      if applications is not None and application not in applications:
        continue
      pattern = patterns.get(application)
      if pattern is None:
        raise ManifestIntegrityError(
          f"implemented tracker case {case_id!r} has unsupported app {application!r}")
      if pattern.fullmatch(case_id) is None:
        raise ManifestIntegrityError(
          f"implemented tracker case {case_id!r} contradicts app {application!r}")
      values.append(case_id)
    return _unique_case_ids(values, f"implemented cohort from {path}")

  try:
    data = _read_json(path)
  except (json.JSONDecodeError, UnicodeDecodeError) as exc:
    raise ManifestIntegrityError(f"invalid expected cohort file {path}: {exc}") from exc
  if not isinstance(data, dict) or not isinstance(data.get("case_ids"), list):
    raise ManifestIntegrityError(f"expected cohort JSON {path} must contain a case_ids array")
  return _unique_case_ids(data["case_ids"], f"expected cohort from {path}")


def load_graph_validation_requirements(
  path: Path = DEFAULT_GRAPH_REQUIREMENTS,
  tracker_path: Path = DEFAULT_TRACKER,
  inventory_path: Path = DEFAULT_GRAPH_INVENTORY,
  checkout_tracker_path: Path = DEFAULT_CHECKOUT_TRACKER,
) -> dict[str, dict]:
  """Load graph requirements and cross-check tracker and inventory coverage."""
  try:
    data = _read_json(path.resolve(strict=True))
  except (FileNotFoundError, OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
    raise ManifestIntegrityError(f"invalid graph requirements {path}: {exc}") from exc
  items = data.get("cases") if isinstance(data, dict) else None
  if not isinstance(items, list) or not items:
    raise ManifestIntegrityError("graph requirements must contain a nonempty cases array")

  patterns = {
    "booking-scheduler": re.compile(r"^bs-sem-[0-9]{3}$"),
    CHECKOUT_GRAPH_APPLICATION: re.compile(r"^co-sem-[0-9]{3}$"),
    "course-portal": re.compile(r"^cp-sem-[0-9]{3}$"),
    "finance-portal": re.compile(r"^fp-sem-[0-9]{3}$"),
    "task-manager": re.compile(r"^tm-sem-[0-9]{3}$"),
  }
  strategies = {
    "paired_transition_invariants", "independent_clean_reference",
    "transformed_clean_reference", "review_required",
  }
  requirements: dict[str, dict] = {}
  for index, item in enumerate(items):
    label = f"graph requirement {index}"
    if not isinstance(item, dict):
      raise ManifestIntegrityError(f"{label} must be an object")
    case_id = _nonempty_string(item.get("case_id"), f"{label} case_id")
    application = _nonempty_string(item.get("application"), f"{label} application")
    if case_id in requirements:
      raise ManifestIntegrityError(f"duplicate graph requirement case id: {case_id}")
    if application not in patterns or patterns[application].fullmatch(case_id) is None:
      raise ManifestIntegrityError(
        f"graph requirement {case_id!r} contradicts app {application!r}")
    relation = _nonempty_string(
      item.get("destination_relation"), f"{label} destination_relation")
    if relation not in {"equivalent", "different"}:
      raise ManifestIntegrityError(f"{label} has unsupported destination relation {relation!r}")
    strategy = _nonempty_string(item.get("strategy"), f"{label} strategy")
    if strategy not in strategies:
      raise ManifestIntegrityError(f"{label} has unsupported strategy {strategy!r}")
    membership = _nonempty_string(
      item.get("inventory_membership"), f"{label} inventory_membership")
    if membership not in {"contracted", "remaining"}:
      raise ManifestIntegrityError(f"{label} has unsupported inventory membership {membership!r}")
    if strategy == "independent_clean_reference":
      _nonempty_string(item.get("reference_id"), f"{label} reference_id")
      _nonempty_string(item.get("declared_reference"), f"{label} declared_reference")
    elif item.get("reference_id") is not None or item.get("declared_reference") is not None:
      raise ManifestIntegrityError(
        f"{label} may declare reference metadata only for independent_clean_reference")
    transformed_references = item.get("transformed_references")
    transformed_approval = item.get("transformed_approval")
    reference_approval = item.get("reference_approval")
    if strategy == "transformed_clean_reference":
      if (not isinstance(transformed_references, dict) or not transformed_references
          or not set(transformed_references) <= {"clean", "seeded"}):
        raise ManifestIntegrityError(
          f"{label}.transformed_references must identify at least one contract side")
      for side_name, transformation_id in transformed_references.items():
        _nonempty_string(
          transformation_id, f"{label}.transformed_references.{side_name}")
      if not isinstance(transformed_approval, dict) or set(transformed_approval) != {
        "approval_id", "approval_record_sha256",
      }:
        raise ManifestIntegrityError(
          f"{label}.transformed_approval must pin one reviewed approval record")
      _nonempty_string(
        transformed_approval["approval_id"], f"{label}.transformed_approval.approval_id")
      _sha256(
        transformed_approval["approval_record_sha256"],
        f"{label}.transformed_approval.approval_record_sha256")
    elif transformed_references is not None:
      raise ManifestIntegrityError(
        f"{label} may declare transformed references only for transformed_clean_reference")
    elif transformed_approval is not None:
      raise ManifestIntegrityError(
        f"{label} may declare transformed approval only for transformed_clean_reference")
    if reference_approval is not None:
      if not isinstance(reference_approval, dict) or set(reference_approval) != {
        "approval_id", "approval_record_sha256",
      }:
        raise ManifestIntegrityError(
          f"{label}.reference_approval must pin one human-approval record")
      _nonempty_string(
        reference_approval["approval_id"], f"{label}.reference_approval.approval_id")
      _sha256(
        reference_approval["approval_record_sha256"],
        f"{label}.reference_approval.approval_record_sha256")
      if strategy == "review_required":
        raise ManifestIntegrityError(
          f"{label} may not approve references before strategy review")
    if strategy == "review_required":
      if any(item.get(key) is not None for key in (
        "source", "clean_destination", "seeded_destination",
      )):
        raise ManifestIntegrityError(
          f"{label} may not declare transition identity before strategy review")
    else:
      source = item.get("source")
      if not isinstance(source, dict):
        raise ManifestIntegrityError(f"{label}.source must be an object")
      for key in ("clean_state", "seeded_state", "route"):
        _nonempty_string(source.get(key), f"{label}.source.{key}")
      if source.get("canonical_state") is not None:
        _nonempty_string(source.get("canonical_state"), f"{label}.source.canonical_state")
      for side_name in ("clean_destination", "seeded_destination"):
        side = item.get(side_name)
        if not isinstance(side, dict):
          raise ManifestIntegrityError(f"{label}.{side_name} must be an object")
        for key in ("state", "route"):
          _nonempty_string(side.get(key), f"{label}.{side_name}.{key}")
        if side.get("url") is not None:
          url = _nonempty_string(side.get("url"), f"{label}.{side_name}.url")
          try:
            normalized_url_identity(url)
          except ValueError as exc:
            raise ManifestIntegrityError(
              f"{label}.{side_name}.url is invalid: {exc}") from exc
        if side.get("canonical_state") is not None:
          _nonempty_string(
            side.get("canonical_state"), f"{label}.{side_name}.canonical_state")
        trigger = side.get("trigger")
        if not isinstance(trigger, dict) or not trigger:
          raise ManifestIntegrityError(f"{label}.{side_name}.trigger must be nonempty")
        for key, value in trigger.items():
          _nonempty_string(value, f"{label}.{side_name}.trigger.{key}")
      destination_references = item.get("destination_references")
      if destination_references is not None:
        if (not isinstance(destination_references, dict)
            or set(destination_references) != {"clean", "seeded"}):
          raise ManifestIntegrityError(
            f"{label}.destination_references must contain clean and seeded")
        for side_name, reference_id in destination_references.items():
          _nonempty_string(
            reference_id, f"{label}.destination_references.{side_name}")
      if strategy == "transformed_clean_reference":
        if destination_references is None:
          raise ManifestIntegrityError(
            f"{label} transformed strategy requires clean and seeded destination references")
        for side_name, transformation_id in transformed_references.items():
          if destination_references[side_name] != transformation_id:
            raise ManifestIntegrityError(
              f"{label} transformed {side_name} id must equal its destination reference id")
    requirements[case_id] = dict(item)

  tracker_rows = _load_tracker_rows(tracker_path)
  tracker_graph = {
    row["case_id"].strip(): row
    for row in tracker_rows
    if row.get("status", "").strip() == "implemented"
    and row.get("app", "").strip() in patterns
    and "graph-context: required" in row.get("notes", "").casefold()
  }
  extension_requirements = {
    case_id: item for case_id, item in requirements.items()
    if item["application"] != CHECKOUT_GRAPH_APPLICATION
  }
  if set(tracker_graph) != set(extension_requirements):
    missing = sorted(set(tracker_graph) - set(extension_requirements))
    unexpected = sorted(set(extension_requirements) - set(tracker_graph))
    raise ManifestIntegrityError(
      "graph requirements do not match authoritative tracker: "
      f"missing={missing}, unexpected={unexpected}")
  for case_id, row in tracker_graph.items():
    if (case_id in extension_requirements
        and extension_requirements[case_id]["application"] != row["app"].strip()):
      raise ManifestIntegrityError(
        f"graph requirement application for {case_id} contradicts the tracker")

  checkout_rows = _load_tracker_rows(checkout_tracker_path)
  checkout_cases = {
    row["case_id"].strip(): row
    for row in checkout_rows
    if row.get("app", "").strip() == CHECKOUT_TRACKER_APPLICATION
  }
  conflicts = sorted(set(checkout_cases) & {
    row["case_id"].strip() for row in tracker_rows
  })
  if conflicts:
    raise ManifestIntegrityError(
      f"authoritative trackers contain conflicting case ids: {conflicts}")
  checkout_pattern = patterns[CHECKOUT_GRAPH_APPLICATION]
  malformed_checkout = sorted(
    case_id for case_id in checkout_cases
    if checkout_pattern.fullmatch(case_id) is None)
  if malformed_checkout:
    raise ManifestIntegrityError(
      "authoritative Checkout tracker contains malformed case ids: "
      f"{malformed_checkout}")
  for case_id, requirement in requirements.items():
    if requirement["application"] != CHECKOUT_GRAPH_APPLICATION:
      continue
    row = checkout_cases.get(case_id)
    if row is None:
      raise ManifestIntegrityError(
        f"graph requirement {case_id!r} is absent from the authoritative Checkout tracker")
    if row.get("status", "").strip() != "implemented":
      raise ManifestIntegrityError(
        f"graph requirement {case_id!r} is not implemented in the authoritative "
        "Checkout tracker")

  try:
    inventory = _read_json(inventory_path.resolve(strict=True))
  except (FileNotFoundError, OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
    raise ManifestIntegrityError(f"invalid graph inventory {inventory_path}: {exc}") from exc
  inventory_cases = inventory.get("cases") if isinstance(inventory, dict) else None
  if not isinstance(inventory_cases, list):
    raise ManifestIntegrityError("graph inventory must contain a cases array")
  inventory_graph = {
    _nonempty_string(item.get("case_id"), "graph inventory case_id")
    for item in inventory_cases
    if isinstance(item, dict) and item.get("graph_dependency") == "graph-dependent"
  }
  required_remaining = {
    case_id for case_id, item in requirements.items()
    if item["inventory_membership"] == "remaining"
  }
  if inventory_graph != required_remaining:
    raise ManifestIntegrityError(
      "graph requirements do not match validation inventory: "
      f"missing={sorted(inventory_graph - required_remaining)}, "
      f"unexpected={sorted(required_remaining - inventory_graph)}")
  return requirements


def _enforce_graph_contract_identity(contract, requirement: dict) -> None:
  transition = contract.transition
  assert transition is not None
  source = requirement["source"]
  if (transition.source_clean_state != source["clean_state"]
      or transition.source_seeded_state != source["seeded_state"]):
    raise ManifestIntegrityError(
      f"contract {contract.case_id} source states contradict authoritative requirements")
  clean_sources = [
    state for state in contract.states if state.clean_state == source["clean_state"]
  ]
  seeded_sources = [
    state for state in contract.states if state.seeded_state == source["seeded_state"]
  ]
  if len(clean_sources) != 1 or len(seeded_sources) != 1:
    raise ManifestIntegrityError(
      f"contract {contract.case_id} must bind each authoritative source exactly once")
  for state in (clean_sources[0], seeded_sources[0]):
    if (state.expected_route != source["route"]
        or state.expected_canonical_state != source.get("canonical_state")):
      raise ManifestIntegrityError(
        f"contract {contract.case_id} source identity contradicts authoritative requirements")

  for side_name in ("clean", "seeded"):
    side = getattr(transition, side_name)
    expected = requirement[f"{side_name}_destination"]
    if (side.destination_state != expected["state"]
        or side.expected_route != expected["route"]
        or side.expected_canonical_state != expected.get("canonical_state")
        or side.expected_url != expected.get("url")
        or side.trigger != expected["trigger"]):
      raise ManifestIntegrityError(
        f"contract {contract.case_id} {side_name} destination contradicts "
        "authoritative requirements")
    invariant = getattr(transition, f"{side_name}_invariant")
    if invariant is not None and invariant.state != expected["state"]:
      raise ManifestIntegrityError(
        f"contract {contract.case_id} {side_name} invariant targets the wrong destination")


def _load_manifest_entries(manifest_path: Path, expected_case_ids: Collection[str],
                           graph_requirements: dict[str, dict]) -> list[dict]:
  expected = _unique_case_ids(expected_case_ids, "expected cohort")
  try:
    data = _read_json(manifest_path)
  except (FileNotFoundError, json.JSONDecodeError, UnicodeDecodeError) as exc:
    raise ManifestIntegrityError(f"invalid manifest {manifest_path}: {exc}") from exc
  items = data.get("cases") if isinstance(data, dict) else None
  if not isinstance(items, list) or not items:
    raise ManifestIntegrityError("manifest must contain a nonempty cases array")

  entries: list[dict] = []
  manifest_ids: set[str] = set()
  contract_ids: set[str] = set()
  contract_paths: set[Path] = set()
  graph_reference_owners: dict[str, str] = {}
  for index, item in enumerate(items):
    label = f"manifest entry {index}"
    if not isinstance(item, dict):
      raise ManifestIntegrityError(f"{label} must be an object")
    case_id = _nonempty_string(item.get("case_id"), f"{label} case_id")
    contract_value = _nonempty_string(item.get("contract"), f"{label} contract")
    clean_run = _nonempty_string(item.get("clean_run"), f"{label} clean_run")
    seeded_run = _nonempty_string(item.get("seeded_run"), f"{label} seeded_run")
    if case_id in manifest_ids:
      raise ManifestIntegrityError(f"duplicate manifest case id: {case_id}")
    manifest_ids.add(case_id)

    candidate = Path(contract_value)
    contract_path = candidate if candidate.is_absolute() else manifest_path.parent / candidate
    try:
      contract_path = contract_path.resolve(strict=True)
    except (FileNotFoundError, OSError) as exc:
      raise ManifestIntegrityError(f"missing or invalid contract path for {case_id}: {candidate}") from exc
    if not contract_path.is_file():
      raise ManifestIntegrityError(f"contract path for {case_id} is not a file: {contract_path}")
    if contract_path in contract_paths:
      raise ManifestIntegrityError(f"duplicate contract-file reference: {contract_path}")
    contract_paths.add(contract_path)

    try:
      contract_data = _read_json(contract_path)
      contract = contract_from_dict(contract_data)
    except (KeyError, TypeError, ValueError, json.JSONDecodeError, UnicodeDecodeError) as exc:
      raise ManifestIntegrityError(f"invalid contract for {case_id}: {contract_path}: {exc}") from exc
    if contract.case_id in contract_ids:
      raise ManifestIntegrityError(f"duplicate loaded contract case id: {contract.case_id}")
    contract_ids.add(contract.case_id)
    if contract.case_id != case_id:
      raise ManifestIntegrityError(
        f"manifest case id {case_id!r} does not match contract case id {contract.case_id!r}")
    requirement = graph_requirements.get(case_id)
    if requirement is not None and contract.application != requirement["application"]:
      raise ManifestIntegrityError(
        f"contract {case_id} application contradicts authoritative requirements")
    transition = contract.transition
    if requirement is None and transition is not None:
      raise ManifestIntegrityError(
        f"contract {case_id} declares a graph transition absent from authoritative requirements")
    if requirement is not None:
      if transition is None:
        raise ManifestIntegrityError(
          f"graph-dependent case {case_id} requires source, transition, and destination validation")
      expected_equivalent = requirement["destination_relation"] == "equivalent"
      if transition.destinations_equivalent != expected_equivalent:
        raise ManifestIntegrityError(
          f"contract {case_id} destination relation contradicts authoritative requirements")
      if expected_equivalent:
        if not transition.destination_comparison_label:
          raise ManifestIntegrityError(
            f"equivalent graph case {case_id} requires a destination comparison")
      elif transition.clean_invariant is None or transition.seeded_invariant is None:
        raise ManifestIntegrityError(
          f"different-destination graph case {case_id} requires both destination invariants")
      if requirement["strategy"] == "review_required":
        raise ManifestIntegrityError(
          f"graph-dependent case {case_id} requires a reviewed destination strategy")
      _enforce_graph_contract_identity(contract, requirement)

    draft_review = contract_data.get("draft_review", {})
    declared_reference = (
      draft_review.get("independent_clean_reference")
      if isinstance(draft_review, dict) else None
    )
    required_reference = None
    if requirement is not None and requirement["strategy"] == "independent_clean_reference":
      required_reference = requirement["reference_id"]
      if declared_reference != requirement["declared_reference"]:
        raise ManifestIntegrityError(
          f"contract {case_id} lacks its authoritative independent clean reference declaration")
    elif declared_reference is not None:
      raise ManifestIntegrityError(
        f"contract {case_id} declares an independent reference contrary to its strategy")
    graph_reference = item.get("graph_reference")
    if required_reference is not None:
      graph_reference = _nonempty_string(
        graph_reference, f"{label} graph_reference required by authoritative requirements")
      if graph_reference != required_reference:
        raise ManifestIntegrityError(
          f"manifest graph_reference for {case_id} must be {required_reference!r}")
    elif graph_reference is not None:
      raise ManifestIntegrityError(
        f"manifest graph_reference for {case_id} is contrary to its validation strategy")
    expected_destination_references = (
      requirement.get("destination_references") if requirement is not None else None)
    destination_references = item.get("destination_references")
    if expected_destination_references is not None:
      if destination_references != expected_destination_references:
        raise ManifestIntegrityError(
          f"manifest destination_references for {case_id} contradict authoritative requirements")
    elif destination_references is not None:
      raise ManifestIntegrityError(
        f"manifest destination_references for {case_id} are not authoritative")
    expected_transformed_references = (
      requirement.get("transformed_references") if requirement is not None else None)
    transformed_references = item.get("transformed_references")
    if expected_transformed_references is not None:
      if transformed_references != expected_transformed_references:
        raise ManifestIntegrityError(
          f"manifest transformed_references for {case_id} contradict authoritative requirements")
    elif transformed_references is not None:
      raise ManifestIntegrityError(
        f"manifest transformed_references for {case_id} are not authoritative")
    all_references = ([graph_reference] if graph_reference is not None else []) + list(
      (destination_references or {}).values())
    for reference_id in all_references:
      owner = graph_reference_owners.get(reference_id)
      if owner is not None and owner != case_id:
        raise ManifestIntegrityError(
          f"graph-reference recipe {reference_id!r} is reused by {owner} and {case_id}")
      graph_reference_owners[reference_id] = case_id
    entries.append({
      "case_id": case_id,
      "contract": contract,
      "contract_data": contract_data,
      "contract_path": contract_path,
      "clean_run": clean_run,
      "seeded_run": seeded_run,
      "graph_reference": graph_reference,
      "required_graph_reference": required_reference,
      "destination_references": destination_references or {},
      "transformed_references": transformed_references or {},
      "transformed_approval": (
        requirement.get("transformed_approval") if requirement is not None else None),
    })

  observed = frozenset(manifest_ids)
  missing, unexpected = sorted(expected - observed), sorted(observed - expected)
  if missing or unexpected:
    details = []
    if missing:
      details.append(f"missing expected cases: {', '.join(missing)}")
    if unexpected:
      details.append(f"unexpected cases: {', '.join(unexpected)}")
    raise ManifestIntegrityError("; ".join(details))
  return entries


def validate_manifest(manifest_path: Path, artifact_root: Path,
                      expected_case_ids: Collection[str], output_dir: Path | None = None,
                      graph_reference_root: Path | None = None,
                      graph_recipes_path: Path | None = None,
                      graph_requirements_path: Path = DEFAULT_GRAPH_REQUIREMENTS,
                      tracker_path: Path = DEFAULT_TRACKER,
                      graph_inventory_path: Path = DEFAULT_GRAPH_INVENTORY,
                      transformed_requirements_path: Path | None = None,
                      transformed_reference_root: Path | None = None,
                      transformed_source_root: Path | None = None,
                      transformed_approval_path: Path | None = None,
                      graph_recipe_root: Path | None = None,
                      checkout_tracker_path: Path = DEFAULT_CHECKOUT_TRACKER) -> dict:
  manifest_path = manifest_path.resolve()
  graph_requirements = load_graph_validation_requirements(
    graph_requirements_path, tracker_path, graph_inventory_path, checkout_tracker_path)
  entries = _load_manifest_entries(manifest_path, expected_case_ids, graph_requirements)
  recipes = None
  has_natural_references = any(
    entry["graph_reference"] is not None
    or any(side_name not in entry["transformed_references"]
           for side_name in entry["destination_references"])
    for entry in entries)
  if has_natural_references:
    if graph_reference_root is None or graph_recipes_path is None:
      raise ManifestIntegrityError(
        "graph_reference_root and graph_recipes_path are required for graph references")
    try:
      recipes = load_graph_reference_recipes(
        graph_recipes_path, resolution_root=graph_recipe_root)
    except GraphReferenceError as exc:
      raise ManifestIntegrityError(str(exc)) from exc
  transformed_authorizations = None
  if any(entry["transformed_references"] for entry in entries):
    if (transformed_requirements_path is None or transformed_reference_root is None
        or transformed_source_root is None or transformed_approval_path is None):
      raise ManifestIntegrityError(
        "transformed requirements, reviewed approval, source root, and reference root are required")
    try:
      transformed_authorizations = load_transformation_authorizations(
        transformed_requirements_path, transformed_approval_path)
    except TransformedReferenceError as exc:
      raise ManifestIntegrityError(str(exc)) from exc
    authoritative_ids = {
      transformation_id
      for requirement in graph_requirements.values()
      for transformation_id in (requirement.get("transformed_references") or {}).values()
    }
    if set(transformed_authorizations) != authoritative_ids:
      raise ManifestIntegrityError(
        "reviewed transformed authorizations do not exactly match authoritative graph requirements")
    approval_pins = {
      (entry["transformed_approval"]["approval_id"],
       entry["transformed_approval"]["approval_record_sha256"])
      for entry in entries if entry["transformed_references"]
    }
    if len(approval_pins) != 1:
      raise ManifestIntegrityError(
        "transformed graph requirements must identify one reviewed approval record")
    expected_approval_id, expected_approval_digest = next(iter(approval_pins))
    actual_approval_digest = approval_record_sha256(transformed_approval_path)
    approval_metadata = next(iter(transformed_authorizations.values()))["_approval"]
    if (approval_metadata["approval_id"] != expected_approval_id
        or actual_approval_digest != expected_approval_digest
        or approval_metadata["record_sha256"] != expected_approval_digest):
      raise ManifestIntegrityError(
        "reviewed transformed approval contradicts authoritative graph requirements")
  reports = []
  case_statuses: dict[str, str] = {}
  graph_reference_results: dict[str, dict] = {}
  destination_reference_results: dict[str, dict[str, dict]] = {}
  for entry in entries:
    contract = entry["contract"]
    resolved_destination_references: dict[str, DestinationReference] = {}
    destination_results: dict[str, dict] = {}
    for side_name, reference_id in entry["destination_references"].items():
      verified_artifacts: dict[Path, bytes] = {}
      transformation_id = entry["transformed_references"].get(side_name)
      if transformation_id is not None:
        assert transformed_authorizations is not None
        assert transformed_source_root is not None and transformed_reference_root is not None
        try:
          reference = validate_transformed_reference(
            transformed_authorizations, transformation_id, transformed_source_root,
            transformed_reference_root, contract, side_name)
        except TransformedReferenceError as exc:
          raise ManifestIntegrityError(str(exc)) from exc
      else:
        assert recipes is not None and graph_reference_root is not None
        try:
          reference = validate_graph_reference(
            recipes, reference_id, graph_reference_root, contract,
            entry["contract_data"], require_contract_declaration=False,
            verified_artifacts_out=verified_artifacts)
        except GraphReferenceError as exc:
          raise ManifestIntegrityError(str(exc)) from exc
      destination_results[side_name] = reference
      if reference["status"] == Status.PASS.value:
        resolved_destination_references[side_name] = DestinationReference(
          Path(reference["run"]), reference["destination_state"], verified_artifacts or None)
    if destination_results:
      destination_reference_results[contract.case_id] = destination_results
    report = validate_case(
      artifact_root / entry["clean_run"], artifact_root / entry["seeded_run"], contract,
      resolved_destination_references)
    reports.append(report)
    status = report["overall_status"]
    reference_id = entry["graph_reference"]
    if reference_id is not None:
      if not isinstance(reference_id, str) or not reference_id.strip():
        raise ManifestIntegrityError(f"graph_reference for {contract.case_id} must be nonempty")
      assert recipes is not None and graph_reference_root is not None
      try:
        reference = validate_graph_reference(
          recipes, reference_id, graph_reference_root, contract, entry["contract_data"])
      except GraphReferenceError as exc:
        raise ManifestIntegrityError(str(exc)) from exc
      graph_reference_results[contract.case_id] = reference
      if reference["status"] == Status.FAIL.value:
        status = Status.FAIL.value
      elif reference["status"] != Status.PASS.value and status != Status.FAIL.value:
        status = Status.INSUFFICIENT_EVIDENCE.value
    for reference in destination_results.values():
      if reference["status"] == Status.FAIL.value:
        status = Status.FAIL.value
      elif reference["status"] != Status.PASS.value and status != Status.FAIL.value:
        status = Status.INSUFFICIENT_EVIDENCE.value
    case_statuses[contract.case_id] = status
    if output_dir is not None:
      output_dir.mkdir(parents=True, exist_ok=True)
      (output_dir / f"{contract.case_id}.json").write_text(
        json.dumps({**report, "batch_status": status,
                    "graph_reference": graph_reference_results.get(contract.case_id),
                    "destination_graph_references": destination_results or None},
                   indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
  counts = Counter(case_statuses.values())
  return {
    "schema_version": "artifact-isolation-batch-report-v1",
    "case_count": len(reports),
    "status_counts": {status.value: counts[status.value] for status in Status},
    "cases": case_statuses,
    "graph_references": graph_reference_results,
    "destination_graph_references": destination_reference_results,
  }


def main() -> None:
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument("--manifest", required=True, type=Path)
  parser.add_argument("--expected-cohort", required=True, type=Path)
  parser.add_argument("--artifact-root", type=Path,
                      default=REPOSITORY_ROOT / ".validation-artifacts")
  parser.add_argument("--graph-reference-root", type=Path,
                      default=REPOSITORY_ROOT / ".validation-artifacts" / "clean-references")
  parser.add_argument("--graph-recipes", type=Path,
                      default=REPOSITORY_ROOT / "extension" / "artifact_validation" /
                              "graph-reference-recipes.json")
  parser.add_argument(
    "--graph-recipe-root", type=Path,
    help="Base directory for contract and fixture paths in a generated recipe file.")
  parser.add_argument("--graph-requirements", type=Path, default=DEFAULT_GRAPH_REQUIREMENTS)
  parser.add_argument("--tracker", type=Path, default=DEFAULT_TRACKER)
  parser.add_argument("--checkout-tracker", type=Path, default=DEFAULT_CHECKOUT_TRACKER)
  parser.add_argument("--graph-inventory", type=Path, default=DEFAULT_GRAPH_INVENTORY)
  parser.add_argument("--transformed-requirements", type=Path)
  parser.add_argument("--transformed-approval", type=Path)
  parser.add_argument("--transformed-reference-root", type=Path)
  parser.add_argument("--transformed-source-root", type=Path)
  parser.add_argument("--output-dir", type=Path)
  args = parser.parse_args()
  try:
    expected = load_expected_case_ids(args.expected_cohort)
    summary = validate_manifest(
      args.manifest, args.artifact_root, expected, args.output_dir,
      args.graph_reference_root, args.graph_recipes, args.graph_requirements,
      args.tracker, args.graph_inventory, args.transformed_requirements,
      args.transformed_reference_root, args.transformed_source_root,
      args.transformed_approval, args.graph_recipe_root, args.checkout_tracker)
  except (ManifestIntegrityError, FileNotFoundError) as exc:
    parser.error(str(exc))
  print(json.dumps(summary, indent=2, ensure_ascii=False))
  raise SystemExit(0 if (
    summary["case_count"] == len(expected)
    and summary["status_counts"][Status.PASS.value] == len(expected)
  ) else 1)


if __name__ == "__main__":
  main()
