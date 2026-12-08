"""Run a pinned multi-case evidence batch with per-case dispositions."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any, Callable, Iterable

from extension.tools.artifact_isolation import contract_from_dict, validate_case
from extension.tools.current_policy_validation import build_combined_manifest
from extension.tools.transformed_references import tree_sha256
from src.analysis.evaluation.benchmark_registry import load_benchmark_registry


SCHEMA_VERSION = "batch-spec-v1"
SUMMARY_SCHEMA = "scaled-batch-execution-summary-v1"
DISPOSITIONS = frozenset({
  "READY_FOR_REVIEW", "FAILED", "BLOCKED", "INSUFFICIENT_EVIDENCE",
})
PRESERVATION_BOUNDARIES = {
  "formal_approvals_created": False,
  "active_policy_modified": False,
  "llm_judgment_performed": False,
  "crawler_semantics_modified": False,
}
CASE_ID_RE = re.compile(r"^[a-z]{2}-sem-[0-9]{3}$")
SCORER_RUN_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
GIT_ID_RE = re.compile(r"^[0-9a-f]{40}$")
REQUIRED_RUN_FILES = ("graph.json", "transitions.json", "run_metadata.json")
REQUIRED_STATE_FILES = (
  "dom.html", "screenshot.png", "aria_snapshot.json",
  "accessibility_context.json", "metadata.json",
)
GRAPH_REQUIRED_CONTEXTS = frozenset({
  "required", "required_destination_state_evidence",
})
CHECKOUT_PARTITION_SPECS = {
  "1-initial-ordinary": (
    "extension/artifact_validation/batch-specs/"
    "checkout-33-initial-ordinary-preparation-v1.json"
  ),
  "2-early-post-interaction": (
    "extension/artifact_validation/batch-specs/"
    "checkout-27-early-post-interaction-preparation-v1.json"
  ),
  "3-late-post-interaction": (
    "extension/artifact_validation/batch-specs/"
    "checkout-27-late-post-interaction-preparation-v1.json"
  ),
  "4-graph-relevant-helpful": (
    "extension/artifact_validation/batch-specs/"
    "checkout-21-graph-preparation-v1.json"
  ),
}


class BatchSpecError(ValueError):
  """Raised when a batch specification or pinned source is inconsistent."""


class BatchPhaseError(RuntimeError):
  """Report an interrupted phase with any results completed before failure."""

  def __init__(
    self,
    message: str,
    *,
    completed_results: dict[str, dict[str, Any]] | None = None,
    interrupted_case_id: str | None = None,
    diagnostics: Any = None,
  ) -> None:
    super().__init__(message)
    self.completed_results = completed_results or {}
    self.interrupted_case_id = interrupted_case_id
    self.diagnostics = diagnostics


def _utc_now() -> str:
  return datetime.now(timezone.utc).isoformat()


def _read_json(path: Path) -> dict[str, Any]:
  try:
    value = json.loads(path.read_text(encoding="utf-8"))
  except (OSError, json.JSONDecodeError) as exc:
    raise BatchSpecError(f"cannot read JSON {path}: {exc}") from exc
  if not isinstance(value, dict):
    raise BatchSpecError(f"JSON root must be an object: {path}")
  return value


def _read_json_value(path: Path) -> Any:
  try:
    return json.loads(path.read_text(encoding="utf-8"))
  except (OSError, json.JSONDecodeError) as exc:
    raise BatchSpecError(f"cannot read JSON {path}: {exc}") from exc


def _write_json(path: Path, value: Any) -> None:
  path.parent.mkdir(parents=True, exist_ok=True)
  path.write_text(
    json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _sha256_bytes(value: bytes) -> str:
  return hashlib.sha256(value).hexdigest()


def _sha256_file(path: Path) -> str:
  return _sha256_bytes(path.read_bytes())


def _canonical_sha256(value: Any) -> str:
  return _sha256_bytes(json.dumps(
    value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
  ).encode("utf-8"))


def _relative_path(value: object, label: str) -> Path:
  if not isinstance(value, str) or not value or value != value.strip():
    raise BatchSpecError(f"{label} must be a nonempty relative path")
  pure = PurePosixPath(value)
  if pure.is_absolute() or "\\" in value or any(part in {"", ".", ".."} for part in pure.parts):
    raise BatchSpecError(f"{label} must be a confined POSIX relative path")
  return Path(*pure.parts)


def _within(root: Path, relative: Path, label: str) -> Path:
  root = root.resolve()
  candidate = (root / relative).resolve()
  try:
    candidate.relative_to(root)
  except ValueError as exc:
    raise BatchSpecError(f"{label} escapes the repository") from exc
  return candidate


def _git(repository: Path, *args: str, binary: bool = False) -> str | bytes:
  result = subprocess.run(
    ["git", "-C", str(repository), *args], capture_output=True,
    text=not binary, check=False,
  )
  if result.returncode:
    stderr = result.stderr.decode("utf-8", "replace") if binary else result.stderr
    raise BatchSpecError(f"git {' '.join(args)} failed: {stderr.strip()}")
  return result.stdout


def tracked_tree_sha256(repository: Path, commit: str, source_root: str) -> tuple[int, str]:
  """Hash tracked path, mode, length, and blob bytes for one Git subtree."""
  raw = _git(repository, "ls-tree", "-r", "-z", commit, "--", source_root, binary=True)
  assert isinstance(raw, bytes)
  digest = hashlib.sha256()
  count = 0
  prefix = f"{source_root.rstrip('/')}/".encode("utf-8")
  for item in raw.split(b"\0"):
    if not item:
      continue
    metadata, path = item.split(b"\t", 1)
    mode, object_type, object_id = metadata.split()
    if object_type != b"blob" or not path.startswith(prefix):
      raise BatchSpecError(f"unsupported Git tree entry: {item!r}")
    data = _git(repository, "cat-file", "blob", object_id.decode("ascii"), binary=True)
    assert isinstance(data, bytes)
    relative = path[len(prefix):]
    digest.update(mode + b"\0" + relative + b"\0")
    digest.update(str(len(data)).encode("ascii") + b"\0" + data)
    count += 1
  if not count:
    raise BatchSpecError(f"application source has no tracked files: {source_root}")
  return count, digest.hexdigest()


def _expected_case_ids(repository: Path, spec: dict[str, Any]) -> frozenset[str]:
  selection = spec["selection"]
  tracker = _within(
    repository, _relative_path(selection["tracker"], "selection.tracker"),
    "selection.tracker",
  )
  import csv
  with tracker.open(encoding="utf-8-sig", newline="") as handle:
    rows = list(csv.DictReader(handle))
  selected = {
    row["case_id"] for row in rows
    if row["app"] == selection["application"]
    and row["status"] == selection["status"]
  }
  if selection.get("exclude_active_policy", False):
    plan_relative = "extension/artifact_validation/current-policy-validation-plan.json"
    pinned_plan = json.loads(str(_git(
      repository, "show", f"{spec['source']['commit']}:{plan_relative}")))
    active = build_combined_manifest(pinned_plan)
    selected -= {item["case_id"] for item in active["cases"]}

  partition = selection.get("partition")
  if partition is None:
    return frozenset(selected)
  if selection.get("application") != "checkout":
    raise BatchSpecError("partitioned selection is only supported for Checkout")
  if partition not in CHECKOUT_PARTITION_SPECS:
    raise BatchSpecError(f"unknown Checkout partition: {partition!r}")

  memberships: dict[str, frozenset[str]] = {}
  observed: set[str] = set()
  for name, relative in CHECKOUT_PARTITION_SPECS.items():
    path = _within(
      repository, _relative_path(relative, f"Checkout partition {name}"),
      f"Checkout partition {name}",
    )
    authoritative = _read_json(path)
    authoritative_selection = authoritative.get("selection") or {}
    if (
      authoritative.get("schema_version") != SCHEMA_VERSION
      or authoritative.get("status") != "preparation-pending"
      or authoritative_selection.get("application") != selection.get("application")
      or authoritative_selection.get("status") != selection.get("status")
      or authoritative_selection.get("partition") != name
    ):
      raise BatchSpecError(f"invalid authoritative Checkout partition: {name}")
    case_ids = [item.get("case_id") for item in authoritative.get("cases", [])]
    if (
      any(not isinstance(case_id, str) or not CASE_ID_RE.fullmatch(case_id)
          for case_id in case_ids)
      or len(case_ids) != len(set(case_ids))
    ):
      raise BatchSpecError(
        f"authoritative Checkout partition has invalid or duplicate cases: {name}")
    membership = frozenset(case_ids)
    if observed & membership:
      raise BatchSpecError("authoritative Checkout partitions overlap")
    if not membership <= selected:
      raise BatchSpecError(
        f"Checkout partition references inactive or nonimplemented cases: {name}")
    memberships[name] = membership
    observed.update(membership)
  if observed != selected:
    raise BatchSpecError(
      "authoritative Checkout partitions do not cover the implemented cohort")
  return memberships[partition]


def _validate_digest(value: object, label: str, pattern: re.Pattern[str] = SHA256_RE) -> str:
  if not isinstance(value, str) or not pattern.fullmatch(value):
    raise BatchSpecError(f"{label} has an invalid digest")
  return value


def graph_evidence_required(variant: dict[str, Any]) -> bool:
  return variant.get("graph_context_needed") in GRAPH_REQUIRED_CONTEXTS


def validate_spec(spec_path: Path, repository: Path) -> dict[str, Any]:
  repository = repository.resolve()
  spec = _read_json(spec_path)
  if spec.get("schema_version") != SCHEMA_VERSION:
    raise BatchSpecError("unsupported batch specification schema")
  if spec.get("status") != "evidence-pilot":
    raise BatchSpecError("batch specification must remain evidence-pilot")
  source = spec.get("source")
  application = spec.get("application")
  cases = spec.get("cases")
  if not isinstance(source, dict) or not isinstance(application, dict):
    raise BatchSpecError("source and application must be objects")
  if not isinstance(cases, list) or not cases:
    raise BatchSpecError("cases must be a nonempty array")
  control_default = spec.get("control_default")
  if control_default != {"recovered": 0, "matched": 0}:
    raise BatchSpecError("control_default must require zero recovery and matching")

  commit = _validate_digest(source.get("commit"), "source.commit", GIT_ID_RE)
  expected_tree = _validate_digest(source.get("tree"), "source.tree", GIT_ID_RE)
  actual_head = str(_git(repository, "rev-parse", "HEAD")).strip()
  pinned_tree = str(_git(repository, "rev-parse", f"{commit}^{{tree}}")).strip()
  ancestor = subprocess.run(
    ["git", "-C", str(repository), "merge-base", "--is-ancestor", commit, actual_head],
    capture_output=True, text=True, check=False,
  )
  if pinned_tree != expected_tree or ancestor.returncode != 0:
    raise BatchSpecError(
      f"pinned source is not an ancestor with tree {expected_tree}: "
      f"commit={commit}, HEAD={actual_head}, tree={pinned_tree}")

  app_root_value = application.get("source_root")
  app_root_relative = _relative_path(app_root_value, "application.source_root")
  app_root = _within(repository, app_root_relative, "application.source_root")
  if not app_root.is_dir():
    raise BatchSpecError(f"application source is missing: {app_root}")
  source_status = str(_git(
    repository, "status", "--porcelain=v1", "--", app_root_relative.as_posix())).strip()
  if source_status:
    raise BatchSpecError(f"application source is not clean: {source_status}")
  expected_app_tree = _validate_digest(
    application.get("git_tree"), "application.git_tree", GIT_ID_RE)
  actual_app_tree = str(_git(
    repository, "rev-parse", f"HEAD:{app_root_relative.as_posix()}")).strip()
  if actual_app_tree != expected_app_tree:
    raise BatchSpecError("application Git tree identity mismatch")
  file_count, content_digest = tracked_tree_sha256(
    repository, commit, app_root_relative.as_posix())
  if file_count != application.get("tracked_file_count"):
    raise BatchSpecError("application tracked-file count mismatch")
  if content_digest != application.get("tracked_content_sha256"):
    raise BatchSpecError("application tracked-content digest mismatch")

  lock_path = _within(
    repository, _relative_path(application.get("lockfile"), "application.lockfile"),
    "application.lockfile",
  )
  if _sha256_file(lock_path) != _validate_digest(
    application.get("lockfile_sha256"), "application.lockfile_sha256"):
    raise BatchSpecError("application lockfile digest mismatch")
  dependencies = application.get("python_requirements")
  if not isinstance(dependencies, list) or not dependencies:
    raise BatchSpecError("application.python_requirements must be a nonempty array")
  for index, dependency in enumerate(dependencies):
    label = f"application.python_requirements[{index}]"
    if not isinstance(dependency, dict):
      raise BatchSpecError(f"{label} must be an object")
    dependency_path = _within(
      repository, _relative_path(dependency.get("path"), f"{label}.path"),
      f"{label}.path",
    )
    if _sha256_file(dependency_path) != _validate_digest(
      dependency.get("sha256"), f"{label}.sha256"):
      raise BatchSpecError(f"dependency digest mismatch: {dependency_path}")

  registry_path = _within(
    repository, _relative_path(application.get("registry"), "application.registry"),
    "application.registry",
  )
  variants = {
    item["variant_id"]: item
    for item in load_benchmark_registry(registry_path)["variants"]
  }
  observed_ids: list[str] = []
  for index, case in enumerate(cases):
    label = f"cases[{index}]"
    if not isinstance(case, dict):
      raise BatchSpecError(f"{label} must be an object")
    case_id = case.get("case_id")
    if not isinstance(case_id, str) or not CASE_ID_RE.fullmatch(case_id):
      raise BatchSpecError(f"{label}.case_id is invalid")
    observed_ids.append(case_id)
    case["registry_path"] = application["registry"]
    variant = variants.get(case_id)
    if variant is None:
      raise BatchSpecError(f"registry variant is missing: {case_id}")
    if variant.get("profile") != case.get("seeded_profile"):
      raise BatchSpecError(f"seeded profile mismatch: {case_id}")
    expected_state = variant.get("expected_state") or {}
    target = case.get("target") or {}
    if target.get("routes") != expected_state.get("routes"):
      raise BatchSpecError(f"target routes contradict registry: {case_id}")
    if target.get("states") != expected_state.get("benchmark_state_ids"):
      raise BatchSpecError(f"target states contradict registry: {case_id}")
    if case.get("candidate_type") != variant.get("candidate_type"):
      raise BatchSpecError(f"candidate type mismatch: {case_id}")
    graph = case.get("graph_evidence") or {}
    graph_required = graph_evidence_required(variant)
    if bool(graph.get("required")) != graph_required:
      raise BatchSpecError(f"graph requirement mismatch: {case_id}")

    contract_binding = case.get("contract") or {}
    contract_path = _within(
      repository,
      _relative_path(contract_binding.get("path"), f"{label}.contract.path"),
      f"{label}.contract.path",
    )
    contract = _read_json(contract_path)
    if contract.get("case_id") != case_id or contract.get("profile") != case["seeded_profile"]:
      raise BatchSpecError(f"contract identity mismatch: {case_id}")
    if (contract.get("draft_review") or {}).get("status") != "review-pending":
      raise BatchSpecError(f"contract is not review-pending: {case_id}")
    if (
      variant.get("graph_context_needed") == "required_destination_state_evidence"
      and contract.get("transition") is None
    ):
      raise BatchSpecError(
        f"destination-state contract has no transition binding: {case_id}")
    if _sha256_file(contract_path) != _validate_digest(
      contract_binding.get("sha256"), f"{label}.contract.sha256"):
      raise BatchSpecError(f"contract digest mismatch: {case_id}")
    test_node_value = case.get("focused_test_node")
    if not isinstance(test_node_value, str) or test_node_value.count("::") != 1:
      raise BatchSpecError(f"focused test node is invalid: {case_id}")
    test_module, test_name = test_node_value.split("::")
    test_node = _relative_path(test_module, f"{label}.focused_test_node")
    if not test_name.startswith("test_") or not _within(
      repository, test_node, f"{label}.focused_test_node"
    ).is_file():
      raise BatchSpecError(f"focused test module is missing: {case_id}")
    control_labels = case.get("controls")
    overrides = case.get("control_overrides", {})
    if not isinstance(control_labels, list):
      raise BatchSpecError(f"controls must be an array: {case_id}")
    if (
      any(not isinstance(item, str) or not item for item in control_labels)
      or len(set(control_labels)) != len(control_labels)
      or {"clean", "seeded"} & set(control_labels)
    ):
      raise BatchSpecError(f"control labels are missing or duplicated: {case_id}")
    if not isinstance(overrides, dict) or not set(overrides) <= set(control_labels):
      raise BatchSpecError(f"control overrides are invalid: {case_id}")
    normalized_controls = []
    for control_label in control_labels:
      outcome = overrides.get(control_label, control_default)
      if (
        not isinstance(outcome, dict)
        or set(outcome) != {"recovered", "matched"}
        or any(value not in {0, 1} for value in outcome.values())
      ):
        raise BatchSpecError(
          f"control outcome is invalid: {case_id} {control_label}")
      normalized_controls.append({"label": control_label, **outcome})
    case["controls"] = normalized_controls
    shared_limitations = spec.get("shared_limitations", [])
    limitations = case.get("limitations", [])
    if (
      not isinstance(shared_limitations, list)
      or not isinstance(limitations, list)
      or any(not isinstance(item, str) or not item for item in [
        *shared_limitations, *limitations,
      ])
    ):
      raise BatchSpecError(f"limitations are invalid: {case_id}")
    case["limitations"] = [*shared_limitations, *limitations]
    quarantine = case.get("quarantine")
    if quarantine is not None:
      if (
        not isinstance(quarantine, dict)
        or quarantine.get("disposition") not in {"BLOCKED", "INSUFFICIENT_EVIDENCE"}
        or not isinstance(quarantine.get("reason"), str)
        or not quarantine["reason"].strip()
      ):
        raise BatchSpecError(f"quarantine is invalid: {case_id}")

  if len(observed_ids) != len(set(observed_ids)):
    raise BatchSpecError("batch specification contains duplicate case IDs")
  declared = frozenset(observed_ids)
  expected = _expected_case_ids(repository, spec)
  if declared != expected:
    raise BatchSpecError(
      f"batch membership mismatch: missing={sorted(expected - declared)}, "
      f"unexpected={sorted(declared - expected)}")
  smoke = spec.get("smoke_cases")
  executable = {
    case["case_id"] for case in cases if case.get("quarantine") is None
  }
  if not isinstance(smoke, list) or len(smoke) != 2 or not set(smoke) <= executable:
    raise BatchSpecError("smoke_cases must identify two batch members")
  run_ids: set[str] = set()
  for case in cases:
    phase = "smoke" if case["case_id"] in smoke else "remaining"
    case["scorer_runs"] = _normalize_scorer_runs(
      case, application["name"], phase)
    for binding in case["scorer_runs"].values():
      if binding["run_id"] in run_ids:
        raise BatchSpecError(
          "batch specification contains duplicate scorer run IDs")
      run_ids.add(binding["run_id"])
  executable_graph_cases = {
    case["case_id"] for case in cases
    if case["case_id"] in executable
    and (case.get("graph_evidence") or {}).get("required")
  }
  if executable_graph_cases and not set(smoke) & executable_graph_cases:
    raise BatchSpecError("smoke_cases must include the graph-required execution path")
  if not any(not (case.get("graph_evidence") or {}).get("required") for case in cases if case["case_id"] in smoke):
    raise BatchSpecError("smoke_cases must include an ordinary execution path")
  return spec


def _module_case_results(junit_path: Path, case_ids: Iterable[str]) -> dict[str, dict[str, Any]]:
  result = {case_id: {"tests": [], "status": "MISSING"} for case_id in case_ids}
  if not junit_path.is_file():
    return result
  root = ET.parse(junit_path).getroot()
  for test in root.iter("testcase"):
    identity = f"{test.get('classname', '')}::{test.get('name', '')}"
    for case_id in result:
      if case_id.replace("-", "_") not in identity:
        continue
      if test.find("error") is not None or test.find("failure") is not None:
        status = "FAILED"
      elif test.find("skipped") is not None:
        status = "SKIPPED"
      else:
        status = "PASSED"
      result[case_id]["tests"].append({"node": identity, "status": status})
  for case_id, value in result.items():
    statuses = {item["status"] for item in value["tests"]}
    if not statuses:
      value["status"] = "MISSING"
    elif "FAILED" in statuses:
      value["status"] = "FAILED"
    elif "SKIPPED" in statuses:
      value["status"] = "SKIPPED"
    else:
      value["status"] = "PASSED"
  return result


def find_case_evidence_root(work_root: Path, case_id: str) -> Path:
  matches = []
  for candidate in work_root.rglob(case_id):
    if candidate.is_dir() and (candidate / "clean").is_dir() and (candidate / "seeded").is_dir():
      matches.append(candidate.resolve())
  for metadata_path in work_root.rglob("seeded/run_metadata.json"):
    try:
      metadata = _read_json(metadata_path)
    except (OSError, ValueError, json.JSONDecodeError):
      continue
    benchmark = metadata.get("benchmark_name")
    if (
      isinstance(benchmark, str)
      and case_id in benchmark
      and (metadata_path.parent.parent / "clean").is_dir()
    ):
      matches.append(metadata_path.parent.parent.resolve())
  unique = sorted(set(matches), key=lambda item: item.as_posix())
  if len(unique) != 1:
    raise BatchSpecError(
      f"expected one clean/seeded evidence root for {case_id}, found {len(unique)}")
  return unique[0]


def _verify_run_artifacts(run_root: Path, *, require_transition: bool) -> dict[str, Any]:
  missing = [name for name in REQUIRED_RUN_FILES if not (run_root / name).is_file()]
  states_root = run_root / "states"
  state_dirs = sorted(path for path in states_root.glob("state_*") if path.is_dir())
  if not state_dirs:
    missing.append("states/state_*")
  for state in state_dirs:
    missing.extend(
      f"states/{state.name}/{name}" for name in REQUIRED_STATE_FILES
      if not (state / name).is_file()
    )
  transition_count = 0
  if (run_root / "transitions.json").is_file():
    transitions = _read_json_value(run_root / "transitions.json")
    values = transitions
    if isinstance(transitions, dict):
      values = transitions.get("transitions", transitions.get("edges", []))
    if isinstance(values, list):
      transition_count = len(values)
  if require_transition and transition_count < 1:
    missing.append("captured transition")
  return {
    "status": "PASS" if not missing else "FAIL",
    "missing": missing,
    "state_count": len(state_dirs),
    "transition_count": transition_count,
  }


def _normalize_scorer_runs(
  case: dict[str, Any],
  application: str,
  phase: str,
) -> dict[str, dict[str, Any]]:
  case_id = case["case_id"]
  labels = ["clean", "seeded", *(item["label"] for item in case["controls"])]
  declared = case.get("scorer_runs")
  if declared is None:
    declared = {
      label: {
        "run_id": f"{case_id}-{label}",
        "application": application,
        "case_id": case_id,
        "configuration": case["seeded_profile"],
        "profile": (
          case["clean_profile"] if label == "clean"
          else case["seeded_profile"] if label == "seeded"
          else None
        ),
        "phase": phase,
      }
      for label in labels
    }
  if not isinstance(declared, dict) or set(declared) != set(labels):
    raise BatchSpecError(
      f"scorer run labels do not match required outputs: {case_id}")
  normalized: dict[str, dict[str, Any]] = {}
  observed_run_ids: set[str] = set()
  required_fields = {
    "run_id", "application", "case_id", "configuration", "profile", "phase",
  }
  for label in labels:
    binding = declared[label]
    if not isinstance(binding, dict) or set(binding) != required_fields:
      raise BatchSpecError(f"scorer run declaration is invalid: {case_id} {label}")
    run_id = binding.get("run_id")
    if not isinstance(run_id, str) or not SCORER_RUN_ID_RE.fullmatch(run_id):
      raise BatchSpecError(f"scorer run ID is invalid: {case_id} {label}")
    expected_profile = (
      case["clean_profile"] if label == "clean"
      else case["seeded_profile"] if label == "seeded"
      else binding.get("profile")
    )
    expected = {
      "application": application,
      "case_id": case_id,
      "configuration": case["seeded_profile"],
      "profile": expected_profile,
      "phase": phase,
    }
    if any(binding.get(key) != value for key, value in expected.items()):
      raise BatchSpecError(f"scorer run binding mismatch: {case_id} {label}")
    if run_id in observed_run_ids:
      raise BatchSpecError(f"duplicate scorer run ID declaration: {case_id}")
    observed_run_ids.add(run_id)
    normalized[label] = dict(binding)
  return normalized


def _normalized_run_path(value: object) -> str:
  return str(value).replace("\\", "/") if isinstance(value, str) else ""


def _score_summaries(
  evidence_root: Path,
  scorer_runs: dict[str, dict[str, Any]],
  *,
  verify_phase: bool = True,
) -> dict[str, dict[str, Any]]:
  expected_by_id = {
    binding["run_id"]: (label, binding)
    for label, binding in scorer_runs.items()
  }
  summaries: dict[str, dict[str, Any]] = {}
  for path in evidence_root.rglob("seeded_recovery_summary.json"):
    value = _read_json(path)
    run_id = value.get("score_run_id")
    if not isinstance(run_id, str) or run_id not in expected_by_id:
      raise BatchSpecError(f"unknown scorer output: {run_id!r}")
    label, binding = expected_by_id[run_id]
    if value.get("app") != binding["application"]:
      raise BatchSpecError(f"scorer application mismatch: {run_id}")
    if value.get("config_id") != binding["configuration"]:
      raise BatchSpecError(f"scorer configuration mismatch: {run_id}")
    results = value.get("results")
    if (
      not isinstance(results, list)
      or len(results) != 1
      or not isinstance(results[0], dict)
    ):
      raise BatchSpecError(f"scorer result membership mismatch: {run_id}")
    if results[0].get("seed_id") != binding["case_id"]:
      raise BatchSpecError(f"cross-case scorer output: {run_id}")
    input_run = _normalized_run_path((value.get("inputs") or {}).get("run_dir"))
    output_run = _normalized_run_path((value.get("outputs") or {}).get("output_dir"))
    phase_mismatch = (
      verify_phase
      and f"/{binding['phase']}/" not in f"/{input_run.strip('/')}/"
    )
    if (
      not input_run.endswith(f"/{label}")
      or phase_mismatch
      or not output_run.endswith(f"/{run_id}")
    ):
      raise BatchSpecError(f"scorer run provenance mismatch: {run_id}")
    if label in {"clean", "seeded"}:
      metadata = _read_json(evidence_root / label / "run_metadata.json")
      if (
        metadata.get("app_name") != binding["application"]
        or metadata.get("run_id") != label
      ):
        raise BatchSpecError(f"scorer profile role mismatch: {run_id}")
    provenance = {
      "app": value.get("app"),
      "config_id": value.get("config_id"),
      "score_run_id": run_id,
      "input_run_dir": input_run,
      "output_dir": output_run,
    }
    if label in summaries:
      existing = summaries[label]
      digest = _sha256_file(path)
      if digest != existing["sha256"] or provenance != existing["provenance"]:
        raise BatchSpecError(
          f"conflicting duplicate scorer output for {binding['case_id']} {label}")
      existing["alias_paths"].append(path.as_posix())
      continue
    summaries[label] = {
      "path": path.as_posix(),
      "sha256": _sha256_file(path),
      "counts": value.get("counts"),
      "provenance": provenance,
      "alias_paths": [],
    }
  expected_labels = set(scorer_runs)
  if set(summaries) != expected_labels:
    raise BatchSpecError(
      "scorer output set mismatch: "
      f"missing={sorted(expected_labels - set(summaries))}, "
      f"unexpected={sorted(set(summaries) - expected_labels)}")
  return summaries


def _validate_score_outputs(
  summaries: dict[str, dict[str, Any]],
  expected_scores: list[dict[str, Any]],
) -> list[dict[str, Any]]:
  expected_labels = {item["label"] for item in expected_scores}
  observed_labels = set(summaries)
  if observed_labels != expected_labels:
    raise BatchSpecError(
      "scorer output set mismatch: "
      f"missing={sorted(expected_labels - observed_labels)}, "
      f"unexpected={sorted(observed_labels - expected_labels)}")
  score_results = []
  for expected in expected_scores:
    actual = summaries[expected["label"]]
    counts = actual.get("counts") or {}
    observed = {
      "expected_seeds": counts.get("expected_seeds"),
      "recovered_seeds": counts.get("recovered_seeds"),
      "matched_candidates": counts.get("matched_candidates"),
    }
    required = {
      "expected_seeds": 1,
      "recovered_seeds": expected["recovered"],
      "matched_candidates": expected["matched"],
    }
    if observed != required:
      raise BatchSpecError(
        f"scorer output mismatch for {expected['label']}: {observed} != {required}")
    score_results.append({
      "label": expected["label"], "expected": required,
      "observed": observed, "summary_sha256": actual["sha256"],
      "identical_alias_count": len(actual.get("alias_paths", [])),
    })
  return score_results


def _find_nested_values(value: Any, key: str) -> list[Any]:
  found: list[Any] = []
  if isinstance(value, dict):
    for name, child in value.items():
      if name == key:
        found.append(child)
      found.extend(_find_nested_values(child, key))
  elif isinstance(value, list):
    for child in value:
      found.extend(_find_nested_values(child, key))
  return found


def _verify_graph_evidence(
  seeded: Path,
  requirement: dict[str, Any],
  isolation: dict[str, Any] | None = None,
) -> dict[str, Any]:
  if not requirement.get("required"):
    return {"status": "NOT_REQUIRED"}
  if requirement.get("validation") == "artifact-contract":
    transition = (isolation or {}).get("transition") or {}
    required_checks = [
      transition.get("clean", {}).get("status"),
      transition.get("seeded", {}).get("status"),
      (isolation or {}).get("destination_isolation", {}).get("status"),
    ]
    return {
      "status": "PASS" if required_checks == ["PASS", "PASS", "PASS"] else "FAIL",
      "validation": "artifact-contract",
      "required_check_statuses": required_checks,
      "transition": transition,
      "destination_isolation": (isolation or {}).get("destination_isolation"),
    }
  action_contexts: list[dict[str, Any]] = []
  for path in seeded.rglob("candidates.jsonl"):
    for line in path.read_text(encoding="utf-8").splitlines():
      if line.strip():
        action_contexts.extend(
          item for item in _find_nested_values(json.loads(line), "button_action_context_v1")
          if isinstance(item, dict)
        )
  expected = requirement["transition"]
  matches = []
  transitions = []
  for context in action_contexts:
    action = context.get("action_evidence") or {}
    transition = action.get("matched_outgoing_transition") or {}
    if not isinstance(transition, dict):
      continue
    transitions.append(transition)
    trigger = transition.get("trigger") or {}
    result = action.get("result_state_context") or {}
    headings = result.get("headings") or []
    statuses = result.get("status_texts") or []
    if (
      transition.get("from_state") == expected["from_state"]
      and transition.get("to_state") == expected["to_state"]
      and trigger.get("data_testid") == expected["trigger_testid"]
      and result.get("route") == expected["result_route"]
      and expected["result_heading"] in headings
      and expected["result_status"] in statuses
    ):
      matches.append(transition)
  return {
    "status": "PASS" if len(matches) == 1 else "FAIL",
    "candidate_transition_count": len(transitions),
    "matching_transition_count": len(matches),
    "expected": expected,
  }


def _copy_case_evidence(source: Path, destination: Path) -> None:
  destination.mkdir(parents=True, exist_ok=False)
  for child in sorted(source.iterdir(), key=lambda item: item.name):
    target = destination / child.name
    if child.is_dir():
      shutil.copytree(child, target, copy_function=shutil.copy2)
    elif child.is_file():
      shutil.copy2(child, target)


def _copy_counterfactual_inputs(
  work_root: Path, registry_root: Path, destination: Path,
) -> list[dict[str, Any]]:
  records = []
  for root in sorted(
    (path for path in work_root.rglob("registry-*") if path.is_dir()),
    key=lambda item: item.as_posix(),
  ):
    label = root.name.removeprefix("registry-")
    changed = []
    for path in sorted(root.rglob("*.json"), key=lambda item: item.as_posix()):
      relative = path.relative_to(root)
      authoritative = registry_root / relative
      if authoritative.is_file() and path.read_bytes() == authoritative.read_bytes():
        continue
      target = destination / label / relative
      target.parent.mkdir(parents=True, exist_ok=True)
      shutil.copy2(path, target)
      changed.append({
        "path": target.relative_to(destination.parent).as_posix(),
        "sha256": _sha256_file(target),
      })
    if changed:
      records.append({"label": label, "changed_inputs": changed})
  return records


def _assess_case(
  repository: Path,
  package_root: Path,
  work_root: Path,
  case: dict[str, Any],
  test_result: dict[str, Any],
  source_identity: dict[str, Any],
) -> dict[str, Any]:
  case_id = case["case_id"]
  case_root = package_root / "cases" / case_id
  case_root.mkdir(parents=True, exist_ok=True)
  focused_path = case_root / "focused-tests.json"
  _write_json(focused_path, test_result)
  base = {
    "schema_version": "scaled-batch-case-dossier-v1",
    "case_id": case_id,
    "source": source_identity,
    "contract": case["contract"],
    "profile": {"clean": case["clean_profile"], "seeded": case["seeded_profile"]},
    "target": case["target"],
    "focused_test": {
      "node": case["focused_test_node"],
      "result": test_result,
    },
    "limitations": case.get("limitations", []),
    "formal_approval_created": False,
    "policy_activated": False,
  }
  if test_result["status"] == "MISSING" or test_result["status"] == "SKIPPED":
    return {**base, "disposition": "BLOCKED", "reason": "focused tests did not execute"}
  if test_result["status"] != "PASSED":
    return {**base, "disposition": "FAILED", "reason": "one or more focused tests failed"}
  try:
    evidence_source = find_case_evidence_root(work_root, case_id)
    evidence_target = case_root / "evidence"
    _copy_case_evidence(evidence_source, evidence_target)
    clean = evidence_target / "clean"
    seeded = evidence_target / "seeded"
    clean_artifacts = _verify_run_artifacts(clean, require_transition=False)
    seeded_artifacts = _verify_run_artifacts(
      seeded, require_transition=bool(case["graph_evidence"]["required"]))
    if clean_artifacts["status"] != "PASS" or seeded_artifacts["status"] != "PASS":
      raise BatchSpecError("required run artifacts are incomplete")

    contract_path = repository / Path(*PurePosixPath(case["contract"]["path"]).parts)
    contract = contract_from_dict(_read_json(contract_path))
    isolation = validate_case(clean, seeded, contract)
    if isolation["overall_status"] != "PASS":
      raise BatchSpecError("mutation-isolation validation failed")
    summaries = _score_summaries(evidence_source, case["scorer_runs"])
    expected_scores = [
      {"label": "clean", **case["expected_recovery"]["clean"]},
      {"label": "seeded", **case["expected_recovery"]["seeded"]},
      *case["controls"],
    ]
    score_results = _validate_score_outputs(summaries, expected_scores)
    registry_root = repository / Path(*PurePosixPath(
      case["registry_path"]).parent.parts)
    counterfactual_inputs = _copy_counterfactual_inputs(
      evidence_source.parent, registry_root, case_root / "counterfactual-inputs")
    graph = _verify_graph_evidence(seeded, case["graph_evidence"], isolation)
    if graph["status"] == "FAIL":
      raise BatchSpecError("required graph transition evidence is missing")
    result = {
      **base,
      "disposition": "READY_FOR_REVIEW",
      "reason": "all required pilot checks passed",
      "artifact_integrity": {
        "clean_tree_sha256": tree_sha256(clean),
        "seeded_tree_sha256": tree_sha256(seeded),
        "retained_evidence_tree_sha256": tree_sha256(evidence_target),
      },
      "artifact_completeness": {
        "clean": clean_artifacts, "seeded": seeded_artifacts,
      },
      "mutation_isolation": isolation,
      "candidate_recovery": score_results[:2],
      "controls": score_results[2:],
      "counterfactual_inputs": counterfactual_inputs,
      "graph_evidence": graph,
    }
    return result
  except (BatchSpecError, FileNotFoundError, ValueError, json.JSONDecodeError) as exc:
    return {**base, "disposition": "INSUFFICIENT_EVIDENCE", "reason": str(exc)}


def _run_pytest_phase(
  repository: Path,
  case_ids: list[str],
  cases_by_id: dict[str, dict[str, Any]],
  work_root: Path,
  log_root: Path,
  phase: str,
) -> dict[str, dict[str, Any]]:
  phase_work = work_root / phase
  phase_work.mkdir(parents=True, exist_ok=False)
  junit = log_root / f"{phase}.junit.xml"
  command = [
    sys.executable, "-m", "pytest",
    *(cases_by_id[case_id]["focused_test_node"] for case_id in case_ids),
    "-q", "--basetemp", str(phase_work), "--junitxml", str(junit),
  ]
  env = os.environ.copy()
  env["PYTHONPATH"] = str(repository)
  env["PYTHONDONTWRITEBYTECODE"] = "1"
  started = _utc_now()
  completed = subprocess.run(
    command, cwd=repository, env=env, capture_output=True, text=True, check=False)
  ended = _utc_now()
  (log_root / f"{phase}.stdout.log").write_text(completed.stdout, encoding="utf-8")
  (log_root / f"{phase}.stderr.log").write_text(completed.stderr, encoding="utf-8")
  results = _module_case_results(junit, case_ids)
  for value in results.values():
    value.update({
      "phase": phase, "command": command, "process_exit_code": completed.returncode,
      "started_at_utc": started, "ended_at_utc": ended,
      "junit": junit.relative_to(log_root.parent).as_posix(),
    })
  return results


def _command_version(command: list[str]) -> dict[str, Any]:
  result = subprocess.run(command, capture_output=True, text=True, check=False)
  return {
    "command": command,
    "exit_code": result.returncode,
    "stdout": result.stdout.strip(),
    "stderr": result.stderr.strip(),
  }


def _shared_setup(repository: Path, spec: dict[str, Any]) -> dict[str, Any]:
  checks = {
    "python": _command_version([sys.executable, "--version"]),
    "node": _command_version(["node", "--version"]),
    "npm": _command_version(["npm.cmd" if os.name == "nt" else "npm", "--version"]),
  }
  try:
    import playwright  # noqa: F401
    import pytest  # noqa: F401
    imports = {"status": "PASS"}
  except ImportError as exc:
    imports = {"status": "FAIL", "reason": str(exc)}
  app_root = repository / Path(*PurePosixPath(spec["application"]["source_root"]).parts)
  node_modules = app_root / "node_modules"
  status = "PASS" if (
    all(item["exit_code"] == 0 for item in checks.values())
    and imports["status"] == "PASS" and node_modules.is_dir()
  ) else "FAIL"
  return {
    "status": status,
    "commands": checks,
    "python_imports": imports,
    "node_modules_present": node_modules.is_dir(),
  }


def _shared_setup_blocked_dossier(
  case: dict[str, Any],
  source_identity: dict[str, Any],
  setup: dict[str, Any],
) -> dict[str, Any]:
  reason = "shared source or dependency setup failed before case execution"
  checks = {
    name: {"status": "NOT_RUN", "reason": reason}
    for name in (
      "focused_test", "acquisition", "mutation_isolation",
      "candidate_recovery", "counterfactual_controls", "graph_evidence",
    )
  }
  return {
    "schema_version": "scaled-batch-case-dossier-v1",
    "case_id": case["case_id"],
    "source": source_identity,
    "contract": case["contract"],
    "profile": {"clean": case["clean_profile"], "seeded": case["seeded_profile"]},
    "target": case["target"],
    "focused_test": {
      "node": case["focused_test_node"],
      "result": checks["focused_test"],
    },
    "shared_setup": setup,
    "execution_checks": checks,
    "limitations": case.get("limitations", []),
    "disposition": "BLOCKED",
    "reason": reason,
    "formal_approval_created": False,
    "policy_activated": False,
  }


def _contract_quarantine_dossier(
  case: dict[str, Any],
  source_identity: dict[str, Any],
) -> dict[str, Any]:
  quarantine = case["quarantine"]
  reason = quarantine["reason"]
  checks = {
    name: {"status": "NOT_RUN", "reason": reason}
    for name in (
      "focused_test", "acquisition", "mutation_isolation",
      "candidate_recovery", "counterfactual_controls", "graph_evidence",
    )
  }
  return {
    "schema_version": "scaled-batch-case-dossier-v1",
    "case_id": case["case_id"],
    "source": source_identity,
    "contract": case["contract"],
    "profile": {"clean": case["clean_profile"], "seeded": case["seeded_profile"]},
    "target": case["target"],
    "focused_test": {
      "node": case["focused_test_node"],
      "result": checks["focused_test"],
    },
    "execution_checks": checks,
    "limitations": case.get("limitations", []),
    "disposition": quarantine["disposition"],
    "reason": reason,
    "formal_approval_created": False,
    "policy_activated": False,
  }


def _write_case_dossier(
  package_root: Path,
  case_id: str,
  dossier: dict[str, Any],
) -> None:
  _write_json(package_root / "cases" / case_id / "dossier.json", dossier)


def _phase_failure_record(phase: str, exc: Exception) -> dict[str, Any]:
  diagnostics = getattr(exc, "diagnostics", None)
  try:
    json.dumps(diagnostics)
  except (TypeError, ValueError):
    diagnostics = repr(diagnostics)
  return {
    "phase": phase,
    "exception_type": type(exc).__name__,
    "message": str(exc),
    "diagnostics": diagnostics,
  }


def _phase_exception_dossier(
  case: dict[str, Any],
  source_identity: dict[str, Any],
  failure: dict[str, Any],
  execution_state: str,
  focused_result: dict[str, Any] | None = None,
) -> dict[str, Any]:
  attempted = execution_state != "NOT_STARTED"
  check_status = "NOT_VERIFIED" if attempted else "NOT_RUN"
  reason = (
    f"{failure['phase']} phase exception left this case {execution_state.lower()}: "
    f"{failure['exception_type']}: {failure['message']}"
  )
  focused = focused_result or {"status": check_status, "tests": [], "reason": reason}
  checks = {
    name: {"status": check_status, "reason": reason}
    for name in (
      "focused_test", "acquisition", "mutation_isolation",
      "candidate_recovery", "counterfactual_controls", "graph_evidence",
    )
  }
  if focused_result is not None:
    checks["focused_test"] = {
      "status": focused_result.get("status", "NOT_VERIFIED"),
      "reason": "focused test result was retained before later case assessment failed",
    }
  return {
    "schema_version": "scaled-batch-case-dossier-v1",
    "case_id": case["case_id"],
    "source": source_identity,
    "contract": case["contract"],
    "profile": {"clean": case["clean_profile"], "seeded": case["seeded_profile"]},
    "target": case["target"],
    "focused_test": {"node": case["focused_test_node"], "result": focused},
    "phase_failure": failure,
    "execution_state": execution_state,
    "execution_checks": checks,
    "limitations": case.get("limitations", []),
    "disposition": "FAILED" if execution_state == "ATTEMPTED_INCOMPLETE" else "BLOCKED",
    "reason": reason,
    "formal_approval_created": False,
    "policy_activated": False,
  }


def _execute_phase(
  repository: Path,
  package_root: Path,
  work_root: Path,
  log_root: Path,
  phase: str,
  case_ids: list[str],
  cases_by_id: dict[str, dict[str, Any]],
  source_identity: dict[str, Any],
  dossiers: dict[str, dict[str, Any]],
  phase_runner: Callable[..., dict[str, dict[str, Any]]],
) -> tuple[list[dict[str, Any]], bool]:
  failures: list[dict[str, Any]] = []
  try:
    results = phase_runner(
      repository, case_ids, cases_by_id, work_root, log_root, phase)
    if not isinstance(results, dict):
      raise BatchPhaseError("phase runner did not return a result mapping")
  except Exception as exc:
    failure = _phase_failure_record(phase, exc)
    raw_completed = getattr(exc, "completed_results", {})
    completed = raw_completed if isinstance(raw_completed, dict) else {}
    interrupted = getattr(exc, "interrupted_case_id", None)
    interrupted_index = case_ids.index(interrupted) if interrupted in case_ids else None
    failure["reported_completed_case_ids"] = [
      case_id for case_id in case_ids
      if case_id in completed and isinstance(completed[case_id], dict)
    ]
    failure["interrupted_case_id"] = interrupted if interrupted in case_ids else None
    failures.append(failure)
    for index, case_id in enumerate(case_ids):
      result = completed.get(case_id)
      if isinstance(result, dict):
        try:
          dossiers[case_id] = _assess_case(
            repository, package_root, work_root / phase, cases_by_id[case_id],
            result, source_identity)
        except Exception as assessment_exc:
          assessment_failure = _phase_failure_record(
            f"{phase}-assessment", assessment_exc)
          failures.append(assessment_failure)
          dossiers[case_id] = _phase_exception_dossier(
            cases_by_id[case_id], source_identity, assessment_failure,
            "ATTEMPTED_INCOMPLETE", result)
      else:
        if case_id == interrupted:
          execution_state = "ATTEMPTED_INCOMPLETE"
        elif interrupted_index is not None and index > interrupted_index:
          execution_state = "NOT_STARTED"
        else:
          execution_state = "ATTEMPTED_UNVERIFIED"
        dossiers[case_id] = _phase_exception_dossier(
          cases_by_id[case_id], source_identity, failure, execution_state)
      _write_case_dossier(package_root, case_id, dossiers[case_id])
    return failures, True

  for case_id in case_ids:
    result = results.get(case_id)
    if not isinstance(result, dict):
      failure = _phase_failure_record(
        phase, BatchPhaseError(
          f"phase runner omitted a valid result for {case_id}",
          interrupted_case_id=case_id,
        ))
      failures.append(failure)
      dossiers[case_id] = _phase_exception_dossier(
        cases_by_id[case_id], source_identity, failure, "ATTEMPTED_UNVERIFIED")
    else:
      try:
        dossiers[case_id] = _assess_case(
          repository, package_root, work_root / phase, cases_by_id[case_id],
          result, source_identity)
      except Exception as exc:
        failure = _phase_failure_record(f"{phase}-assessment", exc)
        failures.append(failure)
        dossiers[case_id] = _phase_exception_dossier(
          cases_by_id[case_id], source_identity, failure,
          "ATTEMPTED_INCOMPLETE", result)
    _write_case_dossier(package_root, case_id, dossiers[case_id])
  return failures, False


def _replay_script(spec: dict[str, Any]) -> str:
  commit = spec["source"]["commit"]
  application_root = str(PurePosixPath(spec["application"]["source_root"])).replace("/", "\\")
  token_prefix = re.sub(r"[^a-z0-9]", "", spec["application"]["name"].lower())[:10]
  return f'''[CmdletBinding()]
param(
  [string]$Repository = "D:\\Thesis\\accessgraph-semantic-a11y",
  [string]$ReplayRoot = "D:\\ag-batch-replay",
  [string]$BootstrapPython = "python.exe",
  [string]$RunToken = ""
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
function Invoke-LoggedNative {{
  param([scriptblock]$Command, [string]$Label)
  $previousPreference = $ErrorActionPreference
  $nativeExitCode = -1
  $nativeOutput = @()
  try {{
    $ErrorActionPreference = "Continue"
    $nativeOutput = & $Command 2>&1
    $nativeExitCode = $LASTEXITCODE
  }} finally {{
    $ErrorActionPreference = $previousPreference
  }}
  if ($null -ne $nativeOutput) {{
    $nativeOutput | Tee-Object -FilePath $Log -Append | Write-Output
  }}
  if ($nativeExitCode -ne 0) {{ throw "$Label failed: $nativeExitCode" }}
}}
function Get-RelativeChildPath {{
  param([string]$Root, [string]$Path)
  $RootFull = [System.IO.Path]::GetFullPath($Root).TrimEnd([char[]]"\\/") + "\"
  $PathFull = [System.IO.Path]::GetFullPath($Path)
  if (-not $PathFull.StartsWith(
    $RootFull, [System.StringComparison]::OrdinalIgnoreCase
  )) {{
    throw "Path is outside repository inputs: $PathFull"
  }}
  return $PathFull.Substring($RootFull.Length)
}}
if ([string]::IsNullOrWhiteSpace($RunToken)) {{
  $RunToken = "{token_prefix}-" + [guid]::NewGuid().ToString("N").Substring(0, 8)
}}
if ($RunToken -notmatch '^[A-Za-z0-9-]{{1,32}}$') {{ throw "Invalid RunToken" }}
$RunRoot = Join-Path ([System.IO.Path]::GetFullPath($ReplayRoot)) $RunToken
if (Test-Path -LiteralPath $RunRoot) {{ throw "Replay output already exists: $RunRoot" }}
New-Item -ItemType Directory -Path $RunRoot | Out-Null
$Worktree = Join-Path $RunRoot "w"
$Output = Join-Path $RunRoot "o"
$PackageRoot = $PSScriptRoot
$Log = Join-Path $RunRoot "replay.log"
$registered = $false
try {{
  Invoke-LoggedNative {{ & git -C $Repository worktree add --detach $Worktree {commit} }} "git worktree add"
  $registered = $true
  $Inputs = Join-Path $PackageRoot "repository-inputs"
  if (Test-Path -LiteralPath $Inputs) {{
    Get-ChildItem -LiteralPath $Inputs -Recurse -File | ForEach-Object {{
      $Relative = Get-RelativeChildPath -Root $Inputs -Path $_.FullName
      $Target = Join-Path $Worktree $Relative
      New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Target) | Out-Null
      Copy-Item -LiteralPath $_.FullName -Destination $Target
    }}
  }}
  Invoke-LoggedNative {{ & $BootstrapPython -m venv (Join-Path $Worktree ".venv") }} "venv creation"
  $Python = Join-Path $Worktree ".venv\\Scripts\\python.exe"
  Invoke-LoggedNative {{ & $Python -m pip install -r (Join-Path $Worktree "requirements.txt") -r (Join-Path $Worktree "requirements-dev.txt") }} "pip install"
  Push-Location (Join-Path $Worktree "{application_root}")
  try {{
    Invoke-LoggedNative {{ & npm.cmd ci --ignore-scripts }} "npm ci"
  }} finally {{ Pop-Location }}
  Invoke-LoggedNative {{ & $Python -m playwright install chromium }} "Playwright install"
  $env:PYTHONPATH = $Worktree
  Invoke-LoggedNative {{ & $Python (Join-Path $PackageRoot "tooling\\scaled_batch.py") --repository $Worktree --spec (Join-Path $PackageRoot "batch-spec.json") --output (Join-Path $Output "package") --work-root (Join-Path $Output "work") }} "scaled batch"
}} finally {{
  if ($registered) {{
    Invoke-LoggedNative {{ & git -C $Repository worktree remove --force $Worktree }} "worktree cleanup"
  }}
}}
Write-Output "Replay package: $Output\\package"
'''


def _write_package_integrity(package_root: Path) -> tuple[str, str]:
  excluded = {"package-files.sha256", "package-tree-sha256.txt"}
  records = []
  for path in sorted(package_root.rglob("*"), key=lambda item: item.relative_to(package_root).as_posix()):
    if path.is_symlink():
      raise BatchSpecError(f"package may not contain symlinks: {path}")
    if path.is_file() and path.name not in excluded:
      records.append({
        "path": path.relative_to(package_root).as_posix(),
        "sha256": _sha256_file(path),
      })
  manifest = "".join(f"{item['sha256']}  {item['path']}\n" for item in records)
  manifest_path = package_root / "package-files.sha256"
  manifest_path.write_text(manifest, encoding="ascii")
  manifest_sha = _sha256_file(manifest_path)
  tree_sha = _canonical_sha256(records)
  (package_root / "package-tree-sha256.txt").write_text(tree_sha + "\n", encoding="ascii")
  return manifest_sha, tree_sha


def run_batch(
  spec_path: Path,
  repository: Path,
  output: Path,
  work_root: Path | None = None,
  *,
  phase_runner: Callable[..., dict[str, dict[str, Any]]] = _run_pytest_phase,
) -> dict[str, Any]:
  repository = repository.resolve()
  output = output.resolve()
  try:
    output.relative_to(repository)
  except ValueError:
    pass
  else:
    raise BatchSpecError("batch output must be outside the live repository")
  if output.exists():
    raise BatchSpecError(f"batch output already exists: {output}")
  spec = validate_spec(spec_path, repository)
  output.mkdir(parents=True)
  log_root = output / "logs"
  log_root.mkdir()
  shutil.copy2(spec_path, output / "batch-spec.json")
  tooling = output / "tooling"
  tooling.mkdir()
  shutil.copy2(Path(__file__), tooling / "scaled_batch.py")
  inputs = output / "repository-inputs"
  for case in spec["cases"]:
    relative = _relative_path(
      case["contract"]["path"], f"{case['case_id']}.contract.path")
    source = _within(repository, relative, f"{case['case_id']}.contract.path")
    target = inputs / Path(*relative.parts)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)
  (output / "replay.ps1").write_text(_replay_script(spec), encoding="utf-8")

  if work_root is None:
    work_root = Path(tempfile.mkdtemp(prefix="ag-batch-"))
  else:
    work_root = work_root.resolve()
    if work_root.exists():
      raise BatchSpecError(f"work root already exists: {work_root}")
    work_root.mkdir(parents=True)
  setup = _shared_setup(repository, spec)
  _write_json(output / "environment.json", {
    "generated_at_utc": _utc_now(), "repository": str(repository),
    "work_root": str(work_root), "setup": setup,
  })
  cases_by_id = {case["case_id"]: case for case in spec["cases"]}
  source_identity = {
    **spec["source"],
    "application_git_tree": spec["application"]["git_tree"],
    "application_tracked_content_sha256": spec["application"]["tracked_content_sha256"],
    "lockfile_sha256": spec["application"]["lockfile_sha256"],
  }
  dossiers: dict[str, dict[str, Any]] = {}
  phase_failures: list[dict[str, Any]] = []
  started = _utc_now()
  try:
    for case_id, case in cases_by_id.items():
      if case.get("quarantine") is not None:
        dossiers[case_id] = _contract_quarantine_dossier(case, source_identity)
        _write_case_dossier(output, case_id, dossiers[case_id])
    executable_ids = [
      case_id for case_id, case in cases_by_id.items()
      if case.get("quarantine") is None
    ]
    if setup["status"] != "PASS":
      for case_id in executable_ids:
        case = cases_by_id[case_id]
        dossiers[case_id] = _shared_setup_blocked_dossier(
          case, source_identity, setup)
        _write_case_dossier(output, case_id, dossiers[case_id])
    else:
      smoke_ids = list(spec["smoke_cases"])
      smoke_failures, smoke_interrupted = _execute_phase(
        repository, output, work_root, log_root, "smoke", smoke_ids,
        cases_by_id, source_identity, dossiers, phase_runner)
      phase_failures.extend(smoke_failures)
      remaining = [case_id for case_id in executable_ids if case_id not in smoke_ids]
      if smoke_interrupted:
        failure = smoke_failures[0]
        for case_id in remaining:
          dossiers[case_id] = _phase_exception_dossier(
            cases_by_id[case_id], source_identity, failure, "NOT_STARTED")
          _write_case_dossier(output, case_id, dossiers[case_id])
      elif remaining:
        remaining_failures, _ = _execute_phase(
          repository, output, work_root, log_root, "remaining", remaining,
          cases_by_id, source_identity, dossiers, phase_runner)
        phase_failures.extend(remaining_failures)
  finally:
    if work_root.exists():
      shutil.rmtree(work_root)

  counts = Counter(item["disposition"] for item in dossiers.values())
  if set(counts) - DISPOSITIONS:
    raise BatchSpecError("runner produced an unsupported disposition")
  summary = {
    "schema_version": SUMMARY_SCHEMA,
    "batch_id": spec["batch_id"],
    "started_at_utc": started,
    "ended_at_utc": _utc_now(),
    "source": source_identity,
    "case_count": len(cases_by_id),
    "case_ids": list(cases_by_id),
    "disposition_counts": {name: counts[name] for name in sorted(DISPOSITIONS)},
    "cases": {
      case_id: {
        "disposition": dossiers[case_id]["disposition"],
        "reason": dossiers[case_id]["reason"],
        "dossier": f"cases/{case_id}/dossier.json",
      }
      for case_id in cases_by_id
    },
    "boundaries": dict(PRESERVATION_BOUNDARIES),
  }
  if phase_failures:
    summary["phase_failures"] = phase_failures
  _write_json(output / "batch-summary.json", summary)
  manifest_sha, tree_sha = _write_package_integrity(output)
  return {**summary, "package_manifest_sha256": manifest_sha, "package_tree_sha256": tree_sha}


def main() -> int:
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument("--repository", type=Path, required=True)
  parser.add_argument("--spec", type=Path, required=True)
  parser.add_argument("--output", type=Path, required=True)
  parser.add_argument("--work-root", type=Path)
  args = parser.parse_args()
  try:
    summary = run_batch(args.spec, args.repository, args.output, args.work_root)
  except BatchSpecError as exc:
    parser.error(str(exc))
  print(json.dumps(summary, indent=2, ensure_ascii=False))
  all_cases_ready = (
    summary["disposition_counts"]["READY_FOR_REVIEW"] == summary["case_count"])
  return 0 if all_cases_ready and not summary.get("phase_failures") else 1


if __name__ == "__main__":
  raise SystemExit(main())
