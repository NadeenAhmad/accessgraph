"""Build and execute the complete extension artifact-validation cohort."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from collections import Counter
from pathlib import Path
from typing import Any

from extension.tools.artifact_isolation import Status
from extension.tools.graph_references import (
  GraphReferenceError,
  _booking_reference_package,
  _booking_package_run_relative,
  _read_pinned_booking_file,
  load_graph_reference_recipes,
)
from extension.tools.transformed_references import (
  TransformedReferenceError,
  build_transformed_reference,
  load_transformation_authorizations,
  tree_sha256,
)
from extension.tools.validate_artifact_contracts import (
  ARTIFACT_VALIDATION_ROOT,
  DEFAULT_GRAPH_INVENTORY,
  DEFAULT_GRAPH_REQUIREMENTS,
  DEFAULT_TRACKER,
  ManifestIntegrityError,
  load_expected_case_ids,
  load_graph_validation_requirements,
  validate_manifest,
)


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PLAN = ARTIFACT_VALIDATION_ROOT / "current-policy-validation-plan.json"
DEFAULT_CHECKOUT_TRACKER = REPOSITORY_ROOT / "benchmarks" / "case-tracker.csv"
CHECKOUT_POLICY_APPLICATION = "checkout-flow"
CHECKOUT_TRACKER_APPLICATION = "checkout"
CURRENT_POLICY_APPLICATIONS = frozenset({
  "booking-scheduler", CHECKOUT_POLICY_APPLICATION, "course-portal",
  "finance-portal", "task-manager",
})
EXTENSION_TRACKER_APPLICATIONS = (
  CURRENT_POLICY_APPLICATIONS - {CHECKOUT_POLICY_APPLICATION})


def _read_json(path: Path) -> dict[str, Any]:
  try:
    value = json.loads(path.read_text(encoding="utf-8"))
  except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
    raise ManifestIntegrityError(f"invalid current-policy input {path}: {exc}") from exc
  if not isinstance(value, dict):
    raise ManifestIntegrityError(f"current-policy input must be an object: {path}")
  return value


def _file_sha256(path: Path) -> str:
  return hashlib.sha256(path.read_bytes()).hexdigest()


def _canonical_json_sha256(value: Any) -> str:
  encoded = json.dumps(
    value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
  return hashlib.sha256(encoded).hexdigest()


def _safe_relative(value: object, label: str) -> Path:
  if not isinstance(value, str) or not value.strip():
    raise ManifestIntegrityError(f"{label} must be a nonempty relative path")
  path = Path(value)
  if path.is_absolute() or not path.parts or ".." in path.parts:
    raise ManifestIntegrityError(f"{label} must be a safe relative path")
  return path


def _resolve_within(root: Path, value: object, label: str) -> Path:
  path = (root / _safe_relative(value, label)).resolve()
  try:
    path.relative_to(root.resolve())
  except ValueError as exc:
    raise ManifestIntegrityError(f"{label} escapes its configured root") from exc
  return path


def load_current_policy_implemented_case_ids(
  extension_tracker_path: Path = DEFAULT_TRACKER,
  checkout_tracker_path: Path = DEFAULT_CHECKOUT_TRACKER,
) -> frozenset[str]:
  """Load implemented membership from the two authoritative policy trackers."""
  extension_cases = load_expected_case_ids(
    extension_tracker_path, applications=EXTENSION_TRACKER_APPLICATIONS)
  checkout_cases = load_expected_case_ids(
    checkout_tracker_path, applications=frozenset({CHECKOUT_TRACKER_APPLICATION}))
  conflicts = sorted(extension_cases & checkout_cases)
  if conflicts:
    raise ManifestIntegrityError(
      "current-policy trackers contain conflicting case ids: "
      f"{conflicts}")
  return extension_cases | checkout_cases


def build_combined_manifest(
  plan: dict[str, Any], tracker_path: Path = DEFAULT_TRACKER,
  checkout_tracker_path: Path = DEFAULT_CHECKOUT_TRACKER,
) -> dict[str, Any]:
  """Combine accepted cohort manifests and ensure every selected case is implemented."""
  if plan.get("schema_version") != "artifact-current-policy-validation-plan-v1":
    raise ManifestIntegrityError("unsupported current-policy validation plan")
  manifest_values = plan.get("active_manifests")
  if not isinstance(manifest_values, list) or not manifest_values:
    raise ManifestIntegrityError("current-policy plan must declare active_manifests")

  entries: list[dict[str, Any]] = []
  seen_cases: set[str] = set()
  seen_contracts: set[Path] = set()
  package_root = ARTIFACT_VALIDATION_ROOT.resolve()
  for index, value in enumerate(manifest_values):
    manifest_path = _resolve_within(
      package_root, value, f"active_manifests[{index}]")
    data = _read_json(manifest_path)
    cases = data.get("cases")
    if not isinstance(cases, list) or not cases:
      raise ManifestIntegrityError(f"active manifest has no cases: {manifest_path}")
    for item in cases:
      if not isinstance(item, dict) or not isinstance(item.get("case_id"), str):
        raise ManifestIntegrityError(f"invalid case entry in {manifest_path}")
      case_id = item["case_id"]
      if case_id in seen_cases:
        raise ManifestIntegrityError(f"duplicate active case across manifests: {case_id}")
      contract_path = _resolve_within(
        package_root, item.get("contract"), f"{case_id}.contract")
      if not contract_path.is_file():
        raise ManifestIntegrityError(f"active contract is missing: {contract_path}")
      contract = _read_json(contract_path)
      if contract.get("case_id") != case_id:
        raise ManifestIntegrityError(
          f"active contract {contract_path} belongs to {contract.get('case_id')!r}")
      if contract_path in seen_contracts:
        raise ManifestIntegrityError(f"duplicate active contract path: {contract_path}")
      seen_cases.add(case_id)
      seen_contracts.add(contract_path)
      entries.append(dict(item))

  implemented = load_current_policy_implemented_case_ids(
    tracker_path, checkout_tracker_path)
  actual = frozenset(seen_cases)
  unimplemented = sorted(actual - implemented)
  if unimplemented:
    raise ManifestIntegrityError(
      "combined manifest selects cases not implemented in the tracker: "
      f"{unimplemented}")
  return {
    "schema_version": "artifact-isolation-manifest-v1",
    "description": (
      "Generated complete current-policy manifest; active contracts are selected "
      "once from the independently declared cohort manifests."),
    "cases": entries,
  }


def _required_reference_ids(manifest: dict[str, Any]) -> frozenset[str]:
  values: list[str] = []
  for item in manifest["cases"]:
    graph_reference = item.get("graph_reference")
    if isinstance(graph_reference, str):
      values.append(graph_reference)
    references = item.get("destination_references", {})
    if not isinstance(references, dict):
      raise ManifestIntegrityError(
        f"{item['case_id']}.destination_references must be an object")
    transformed = item.get("transformed_references", {})
    if not isinstance(transformed, dict):
      raise ManifestIntegrityError(
        f"{item['case_id']}.transformed_references must be an object")
    values.extend(
      value for side, value in references.items()
      if side not in transformed and isinstance(value, str))
  return frozenset(values)


def _records_insufficient_evidence(value: object, case_id: str) -> bool:
  if isinstance(value, dict):
    if value.get("case_id") == case_id and value.get("status") == (
      Status.INSUFFICIENT_EVIDENCE.value
    ):
      return True
    if value.get(case_id) == Status.INSUFFICIENT_EVIDENCE.value:
      return True
    return any(_records_insufficient_evidence(item, case_id)
               for item in value.values())
  if isinstance(value, list):
    return any(_records_insufficient_evidence(item, case_id) for item in value)
  return False


def load_preclassified_insufficient_evidence(
  plan: dict[str, Any], manifest: dict[str, Any],
) -> dict[str, dict[str, str]]:
  """Verify policy-blocked cases against preserved source-controlled results."""
  values = plan.get("preclassified_insufficient_evidence")
  if not isinstance(values, list):
    raise ManifestIntegrityError(
      "current-policy plan must declare preclassified_insufficient_evidence")
  active_ids = {item["case_id"] for item in manifest["cases"]}
  result: dict[str, dict[str, str]] = {}
  for index, value in enumerate(values):
    label = f"preclassified_insufficient_evidence[{index}]"
    if not isinstance(value, dict):
      raise ManifestIntegrityError(f"{label} must be an object")
    case_id = value.get("case_id")
    reason = value.get("reason")
    if not isinstance(case_id, str) or case_id not in active_ids:
      raise ManifestIntegrityError(f"{label}.case_id is not an active case")
    if case_id in result:
      raise ManifestIntegrityError(f"duplicate preclassified case: {case_id}")
    if not isinstance(reason, str) or not reason.strip():
      raise ManifestIntegrityError(f"{label}.reason must be nonempty")
    authority_path = _resolve_within(
      ARTIFACT_VALIDATION_ROOT.resolve(), value.get("authority"),
      f"{label}.authority")
    authority = _read_json(authority_path)
    if not _records_insufficient_evidence(authority, case_id):
      raise ManifestIntegrityError(
        f"preclassification authority does not record {case_id} as insufficient")
    result[case_id] = {
      "reason": reason.strip(),
      "authority": str(authority_path.relative_to(ARTIFACT_VALIDATION_ROOT.resolve())),
    }

  requirements = load_graph_validation_requirements()
  review_required = {
    case_id for case_id, item in requirements.items()
    if item["strategy"] == "review_required"
  }
  if not review_required <= result.keys():
    raise ManifestIntegrityError(
      "all review_required graph cases must be explicitly preclassified: "
      f"missing={sorted(review_required - result.keys())}")
  return result


def _copy_booking_archive(
  source: Path, target: Path, manifest_file: str, manifest_sha256: str,
  inventory_key: str, extra_pins: dict[str, str],
) -> None:
  if source.name != target.name:
    raise ManifestIntegrityError("sealed Booking package name must be preserved")
  try:
    manifest_bytes = _read_pinned_booking_file(source, manifest_file, manifest_sha256)
    entries = json.loads(manifest_bytes)[inventory_key]
    pins = dict(extra_pins)
    pins[manifest_file] = manifest_sha256
    for entry in entries:
      relative = _safe_relative(entry["path"], "Booking archive file").as_posix()
      if relative in pins:
        raise ManifestIntegrityError(f"duplicate Booking archive path: {relative}")
      pins[relative] = entry["sha256"]
    physical_paths = {path.relative_to(source).as_posix()
                      for path in source.rglob("*") if path.is_file() or path.is_symlink()}
    if physical_paths != set(pins):
      raise ManifestIntegrityError(f"sealed Booking archive inventory differs: {source.name}")
    artifacts = {
      relative: (manifest_bytes if relative == manifest_file else
                 _read_pinned_booking_file(source, relative, digest))
      for relative, digest in pins.items()
    }
  except (GraphReferenceError, OSError, ValueError, KeyError, TypeError) as exc:
    raise ManifestIntegrityError(f"invalid sealed Booking archive {source.name}: {exc}") from exc
  # Carry only exact manifest-listed bytes and the seal into the fresh bundle.
  target.mkdir(exist_ok=False)
  for relative, content in artifacts.items():
    destination = target / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("xb") as stream:
      stream.write(content)


def prepare_reference_bundle(
  plan: dict[str, Any], manifest: dict[str, Any], output_root: Path,
  *, booking_archive_root: Path | None = None,
) -> tuple[Path, Path]:
  """Copy digest-pinned clean references and merge their reviewed recipes."""
  source_values = plan.get("reference_sources")
  if not isinstance(source_values, list) or not source_values:
    raise ManifestIntegrityError("current-policy plan must declare reference_sources")
  required = _required_reference_ids(manifest)
  configured: dict[str, tuple[Path, str, dict[str, Any]]] = {}
  merged_recipes: list[dict[str, Any]] = []
  recipe_case_sides: set[tuple[str, str]] = set()
  booking_packages: dict[str, tuple[Path, dict[str, Any]]] = {}
  booking_recipe_roots: dict[str, str] = {}
  packaged_ids: set[str] = set()

  for source_index, source in enumerate(source_values):
    if not isinstance(source, dict):
      raise ManifestIntegrityError(f"reference_sources[{source_index}] must be an object")
    pins = source.get("references")
    if not isinstance(pins, dict) or not pins:
      raise ManifestIntegrityError(
        f"reference_sources[{source_index}].references must be a nonempty object")
    package_id = source.get("booking_package")
    if "booking_package" in source:
      descriptor = _booking_reference_package(next(iter(pins)))
      if (descriptor is None or package_id != descriptor["package_id"]
          or any(_booking_reference_package(ref) is not descriptor for ref in pins)
          or set(source) != {"booking_package", "recipe_root", "references"}):
        raise ManifestIntegrityError("Booking reference source must identify one sealed package")
      if booking_archive_root is None or package_id in booking_packages:
        raise ManifestIntegrityError("Booking archive root is missing or package is repeated")
      artifact_root = _resolve_within(booking_archive_root, package_id, "Booking archive package")
      recipe_file = ("acquisition-recipes.json" if descriptor.get("format") == "current-source-v1"
                     else "payload/acquisition-recipes.json")
      recipe_path = artifact_root / recipe_file
      recipe_root = (
        REPOSITORY_ROOT.resolve() if source["recipe_root"] == "." else
        _resolve_within(REPOSITORY_ROOT, source["recipe_root"], "Booking recipe root"))
      try:
        _read_pinned_booking_file(artifact_root, recipe_file, descriptor["required_files"][recipe_file])
      except (GraphReferenceError, OSError) as exc:
        raise ManifestIntegrityError(f"invalid sealed Booking recipes: {exc}") from exc
      recipes = load_graph_reference_recipes(recipe_path, resolution_root=recipe_root)
      booking_packages[package_id] = (artifact_root, descriptor)
      booking_recipe_roots[package_id] = source["recipe_root"]
      packaged_ids.update(pins)
    else:
      artifact_root = _resolve_within(
        REPOSITORY_ROOT, source.get("artifact_root"),
        f"reference_sources[{source_index}].artifact_root")
      recipe_path = _resolve_within(
        REPOSITORY_ROOT, source.get("recipe_file"),
        f"reference_sources[{source_index}].recipe_file")
      recipes = load_graph_reference_recipes(recipe_path)
    initialized = [
      recipes[reference_id]
      for reference_id in pins
      if reference_id in recipes and recipes[reference_id].get("initial_state") is not None
    ]
    authorization = source.get("authorization")
    if initialized:
      if not isinstance(authorization, dict) or set(authorization) != {"record", "sha256"}:
        raise ManifestIntegrityError(
          f"reference_sources[{source_index}] initialized references require exact authorization")
      approval_path = _resolve_within(
        REPOSITORY_ROOT, authorization["record"],
        f"reference_sources[{source_index}].authorization.record")
      expected_approval_sha = authorization["sha256"]
      if not isinstance(expected_approval_sha, str) or len(expected_approval_sha) != 64:
        raise ManifestIntegrityError("initialized reference authorization digest is invalid")
      observed_approval_sha = _file_sha256(approval_path)
      if observed_approval_sha != expected_approval_sha:
        raise ManifestIntegrityError("initialized reference authorization digest changed")
      approval = _read_json(approval_path)
      if approval.get("schema_version") != "initialized-clean-reference-human-authorization-v1":
        raise ManifestIntegrityError("unsupported initialized reference authorization")
      if approval.get("review_status") != "human-approved":
        raise ManifestIntegrityError("initialized reference authorization is not human-approved")
      decision = approval.get("decision")
      selected_recipes = [recipes[reference_id] for reference_id in pins if reference_id in recipes]
      case_ids = {recipe["case_id"] for recipe in selected_recipes}
      applications = {recipe["application"] for recipe in selected_recipes}
      clean_profiles = {recipe["clean_profile"] for recipe in selected_recipes}
      if (not isinstance(decision, dict) or decision.get("decision") != "approved"
          or decision.get("case_id") not in case_ids or len(case_ids) != 1
          or decision.get("application") not in applications or len(applications) != 1
          or decision.get("profile") not in clean_profiles or len(clean_profiles) != 1):
        raise ManifestIntegrityError("initialized reference authorization decision is inconsistent")
      initializer = decision.get("initializer")
      if not isinstance(initializer, dict) or set(initializer) != {"normalized", "sha256"}:
        raise ManifestIntegrityError("initialized reference authorization lacks exact initializer")
      if _canonical_json_sha256(initializer["normalized"]) != initializer["sha256"]:
        raise ManifestIntegrityError("initialized reference authorization initializer digest changed")
      if any(recipe["initial_state"] != initializer["normalized"] for recipe in initialized):
        raise ManifestIntegrityError("initialized reference authorization initializer is inconsistent")
      approved_recipe = approval.get("recipe")
      recipe_relative = recipe_path.relative_to(REPOSITORY_ROOT.resolve()).as_posix()
      if (not isinstance(approved_recipe, dict)
          or approved_recipe.get("path") != recipe_relative
          or approved_recipe.get("sha256") != _file_sha256(recipe_path)):
        raise ManifestIntegrityError("initialized reference authorization recipe is inconsistent")
      technical_review = approval.get("technical_review")
      if not isinstance(technical_review, dict):
        raise ManifestIntegrityError("initialized reference authorization lacks technical review")
      packet_path = _resolve_within(
        REPOSITORY_ROOT, technical_review.get("evidence_packet"),
        "initialized reference technical review packet")
      if _file_sha256(packet_path) != technical_review.get("evidence_packet_sha256"):
        raise ManifestIntegrityError("initialized reference technical review packet changed")
      approved_references = approval.get("references")
      if not isinstance(approved_references, list):
        raise ManifestIntegrityError("initialized reference authorization lacks references")
      approved_pins = {
        item.get("reference_id"): item.get("tree_sha256")
        for item in approved_references if isinstance(item, dict)
      }
      if approved_pins != pins or len(approved_pins) != len(approved_references):
        raise ManifestIntegrityError("initialized reference authorization set is inconsistent")
      artifact_relative = artifact_root.relative_to(REPOSITORY_ROOT.resolve())
      for item in approved_references:
        reference_id = item["reference_id"]
        expected_path = (artifact_relative / reference_id).as_posix()
        if (item.get("path") != expected_path or item.get("profile") not in clean_profiles
            or item.get("seeded_mutations_activated") is not False):
          raise ManifestIntegrityError("initialized reference authorization provenance is inconsistent")
      requirement = load_graph_validation_requirements().get(decision["case_id"], {})
      expected_requirement_approval = {
        "approval_id": approval.get("approval_id"),
        "approval_record_sha256": observed_approval_sha,
      }
      if requirement.get("reference_approval") != expected_requirement_approval:
        raise ManifestIntegrityError("initialized reference approval contradicts graph requirements")
    elif authorization is not None:
      raise ManifestIntegrityError(
        f"reference_sources[{source_index}] authorization has no initialized reference")
    for reference_id, expected_digest in pins.items():
      if reference_id in configured:
        raise ManifestIntegrityError(f"duplicate reference source: {reference_id}")
      if not isinstance(expected_digest, str) or len(expected_digest) != 64:
        raise ManifestIntegrityError(f"invalid tree digest for {reference_id}")
      recipe = recipes.get(reference_id)
      if recipe is None:
        raise ManifestIntegrityError(
          f"reference {reference_id} is absent from {recipe_path}")
      if package_id is None:
        source_run = artifact_root / reference_id
      else:
        relative = _booking_package_run_relative(descriptor, recipe["output_subdir"])
        source_run = _resolve_within(artifact_root, relative.as_posix(), "Booking reference run")
      if not source_run.is_dir():
        raise ManifestIntegrityError(f"reference source is missing: {source_run}")
      observed_digest = tree_sha256(source_run)
      if observed_digest != expected_digest:
        raise ManifestIntegrityError(
          f"reference source digest changed for {reference_id}: {observed_digest}")
      case_side = (recipe["case_id"], recipe["contract_invariant"])
      if case_side in recipe_case_sides:
        raise ManifestIntegrityError(
          f"duplicate combined graph recipe case side: {case_side[0]} {case_side[1]}")
      recipe_case_sides.add(case_side)
      raw_recipe = {key: value for key, value in recipe.items() if not key.startswith("_")}
      merged_recipes.append(raw_recipe)
      configured[reference_id] = (source_run, expected_digest, raw_recipe)

  if frozenset(configured) != required:
    raise ManifestIntegrityError(
      "reference catalog contradicts combined manifest: "
      f"missing={sorted(required - configured.keys())}, "
      f"unexpected={sorted(configured.keys() - required)}")

  reference_root = output_root / "references"
  reference_root.mkdir(parents=True, exist_ok=False)
  for package_id, (source, descriptor) in sorted(booking_packages.items()):
    _copy_booking_archive(
      source, reference_root / package_id, "package-manifest.json", descriptor["manifest_sha256"],
      "files", {"package-tree.txt": descriptor["package_tree_sha256"]})
    if descriptor.get("format") == "current-source-v1":
      stage_a = descriptor["benchmark_package_id"]
      _copy_booking_archive(
        _resolve_within(source.parent, stage_a, "Booking Stage A sibling"),
        reference_root / stage_a, "acquisition-manifest.json",
        descriptor["source"]["stage_a_acquisition_manifest_sha256"], "artifact_inventory", {})
  for reference_id in sorted(configured.keys() - packaged_ids):
    shutil.copytree(configured[reference_id][0], reference_root / reference_id)
  for reference_id in sorted(packaged_ids):
    _, expected_digest, raw_recipe = configured[reference_id]
    package = _booking_reference_package(reference_id)
    assert package is not None
    copied_run = reference_root / package["package_id"] / _booking_package_run_relative(
      package, raw_recipe["output_subdir"])
    if tree_sha256(copied_run) != expected_digest:
      raise ManifestIntegrityError(f"materialized Booking reference digest differs: {reference_id}")
  recipe_path = output_root / "graph-reference-recipes.json"
  recipe_path.write_text(json.dumps({
    "schema_version": "clean-graph-reference-recipes-v1",
    "description": "Generated exact recipe set for the complete current-policy cohort.",
    **({"booking_recipe_roots": booking_recipe_roots} if booking_recipe_roots else {}),
    "recipes": sorted(merged_recipes, key=lambda item: item["reference_id"]),
  }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
  return reference_root, recipe_path


def prepare_transformed_reference_bundle(
  plan: dict[str, Any], manifest: dict[str, Any], output_root: Path,
) -> tuple[Path, Path, Path, Path] | None:
  """Materialize exactly the transformed references selected by active manifests."""
  required = {
    transformation_id
    for item in manifest["cases"]
    for transformation_id in item.get("transformed_references", {}).values()
  }
  configuration = plan.get("transformed_references")
  if not required:
    if configuration is not None:
      raise ManifestIntegrityError(
        "current-policy plan configures transformed references but selects none")
    return None
  if not isinstance(configuration, dict) or set(configuration) != {
    "requirements", "approval", "source_root",
  }:
    raise ManifestIntegrityError(
      "current-policy transformed_references must declare requirements, approval, "
      "and source_root")
  requirements_path = _resolve_within(
    REPOSITORY_ROOT, configuration["requirements"],
    "transformed_references.requirements")
  approval_path = _resolve_within(
    REPOSITORY_ROOT, configuration["approval"],
    "transformed_references.approval")
  source_root = _resolve_within(
    REPOSITORY_ROOT, configuration["source_root"],
    "transformed_references.source_root")
  try:
    authorizations = load_transformation_authorizations(
      requirements_path, approval_path)
  except TransformedReferenceError as exc:
    raise ManifestIntegrityError(str(exc)) from exc
  if set(authorizations) != required:
    raise ManifestIntegrityError(
      "current-policy transformed authorization set contradicts active manifests: "
      f"missing={sorted(required - authorizations.keys())}, "
      f"unexpected={sorted(authorizations.keys() - required)}")
  transformed_root = output_root / "transformed-references"
  try:
    for transformation_id in sorted(required):
      build_transformed_reference(
        authorizations, transformation_id, source_root, transformed_root)
  except TransformedReferenceError as exc:
    raise ManifestIntegrityError(str(exc)) from exc
  return requirements_path, approval_path, source_root, transformed_root


def run_current_policy_validation(
  plan_path: Path, output_root: Path, artifact_root: Path,
  *, booking_archive_root: Path | None = None,
) -> dict[str, Any]:
  """Generate and run the complete offline current-policy validation."""
  if output_root.exists():
    raise ManifestIntegrityError(
      f"current-policy output already exists; choose a fresh directory: {output_root}")
  output_root.mkdir(parents=True)
  plan = _read_json(plan_path.resolve(strict=True))
  manifest = build_combined_manifest(plan)
  manifest_path = output_root / "manifest.json"
  manifest_path.write_text(
    json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
  expected = frozenset(item["case_id"] for item in manifest["cases"])
  preclassified = load_preclassified_insufficient_evidence(plan, manifest)
  executable_cases = []
  for item in manifest["cases"]:
    if item["case_id"] in preclassified:
      continue
    executable_cases.append({
      **item,
      "contract": str(_resolve_within(
        ARTIFACT_VALIDATION_ROOT.resolve(), item["contract"],
        f"{item['case_id']}.contract")),
    })
  executable_manifest = {
    **manifest,
    "description": "Executable subset of the complete current-policy manifest.",
    "cases": executable_cases,
  }
  executable_manifest_path = output_root / "executable-manifest.json"
  executable_manifest_path.write_text(
    json.dumps(executable_manifest, indent=2, ensure_ascii=False) + "\n",
    encoding="utf-8")
  reference_root, recipe_path = prepare_reference_bundle(
    plan, executable_manifest, output_root, booking_archive_root=booking_archive_root)
  transformed_bundle = prepare_transformed_reference_bundle(
    plan, manifest, output_root)
  transformed_options: dict[str, Path] = {}
  if transformed_bundle is not None:
    requirements_path, approval_path, source_root, transformed_root = transformed_bundle
    transformed_options = {
      "transformed_requirements_path": requirements_path,
      "transformed_approval_path": approval_path,
      "transformed_source_root": source_root,
      "transformed_reference_root": transformed_root,
    }
  executable_expected = expected - preclassified.keys()
  executed = validate_manifest(
    executable_manifest_path, artifact_root, executable_expected,
    output_root / "reports",
    reference_root, recipe_path, DEFAULT_GRAPH_REQUIREMENTS, DEFAULT_TRACKER,
    DEFAULT_GRAPH_INVENTORY, graph_recipe_root=ARTIFACT_VALIDATION_ROOT,
    **transformed_options)
  case_statuses = dict(executed["cases"])
  for case_id, details in preclassified.items():
    case_statuses[case_id] = Status.INSUFFICIENT_EVIDENCE.value
    (output_root / "reports" / f"{case_id}.json").write_text(json.dumps({
      "schema_version": "artifact-isolation-preclassified-result-v1",
      "case_id": case_id,
      "batch_status": Status.INSUFFICIENT_EVIDENCE.value,
      **details,
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
  counts = Counter(case_statuses.values())
  summary = {
    **executed,
    "case_count": len(case_statuses),
    "executed_case_count": executed["case_count"],
    "preclassified_insufficient_evidence": preclassified,
    "status_counts": {status.value: counts[status.value] for status in Status},
    "cases": dict(sorted(case_statuses.items())),
  }
  status_total = sum(summary["status_counts"].values())
  if (set(case_statuses) != expected or summary["case_count"] != len(expected)
      or status_total != len(expected)):
    raise ManifestIntegrityError("current-policy validation omitted case results")
  (output_root / "results.json").write_text(
    json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
  return summary


def _selected_case_ids(plan_path: Path) -> frozenset[str]:
  plan = _read_json(plan_path.resolve(strict=True))
  manifest = build_combined_manifest(plan)
  return frozenset(item["case_id"] for item in manifest["cases"])


def _cli_validation_succeeded(
  summary: dict[str, Any], expected_case_ids: frozenset[str],
) -> bool:
  cases = summary.get("cases")
  status_counts = summary.get("status_counts")
  if not isinstance(cases, dict) or not isinstance(status_counts, dict):
    return False
  valid_statuses = frozenset(status.value for status in Status)
  if set(status_counts) != valid_statuses:
    return False
  if any(not isinstance(value, int) or value < 0
         for value in status_counts.values()):
    return False
  if any(value not in valid_statuses for value in cases.values()):
    return False
  actual_counts = Counter(cases.values())
  return (
    set(cases) == expected_case_ids
    and summary.get("case_count") == len(expected_case_ids)
    and sum(status_counts.values()) == len(expected_case_ids)
    and all(status_counts[status] == actual_counts[status]
            for status in valid_statuses)
    and status_counts[Status.FAIL.value] == 0
  )


def main() -> None:
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument("--plan", type=Path, default=DEFAULT_PLAN)
  parser.add_argument("--artifact-root", type=Path,
                      default=REPOSITORY_ROOT / ".validation-artifacts")
  parser.add_argument("--output-root", required=True, type=Path)
  parser.add_argument("--booking-archive-root", type=Path,
                      help="Directory holding the exact sealed Booking packages as siblings.")
  args = parser.parse_args()
  try:
    expected_case_ids = _selected_case_ids(args.plan)
    booking_options = ({"booking_archive_root": args.booking_archive_root}
                       if args.booking_archive_root is not None else {})
    summary = run_current_policy_validation(
      args.plan, args.output_root, args.artifact_root, **booking_options)
  except (GraphReferenceError, ManifestIntegrityError, FileNotFoundError) as exc:
    parser.error(str(exc))
  print(json.dumps({
    "case_count": summary["case_count"],
    "executed_case_count": summary["executed_case_count"],
    "status_counts": summary["status_counts"],
    "preclassified_insufficient_evidence": sorted(
      summary["preclassified_insufficient_evidence"]),
    "results": str(args.output_root / "results.json"),
  }, indent=2, ensure_ascii=False))
  raise SystemExit(0 if _cli_validation_succeeded(
    summary, expected_case_ids) else 1)


if __name__ == "__main__":
  main()
