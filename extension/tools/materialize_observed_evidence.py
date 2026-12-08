"""Materialize authenticated observed runs into a disposable artifact root."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import stat
import uuid
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

from extension.tools.transformed_references import (
  TransformedReferenceError,
  tree_sha256,
)


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MAPPING = (
  REPOSITORY_ROOT / "extension" / "artifact_validation"
  / "versioned-observed-runs-v2.json"
)
EXPECTED_SCHEMA = "versioned-observed-evidence-map-v2"


class ObservedEvidenceError(ValueError):
  """Raised when observed evidence cannot be materialized safely."""


@dataclass(frozen=True)
class RunPlan:
  case_id: str
  role: str
  source: Path
  destination: Path
  file_count: int
  size_bytes: int
  tree_sha256: str


def _read_json(path: Path) -> dict[str, Any]:
  try:
    value = json.loads(path.read_text(encoding="utf-8"))
  except (OSError, json.JSONDecodeError) as exc:
    raise ObservedEvidenceError(f"cannot read evidence mapping {path}: {exc}") from exc
  if not isinstance(value, dict):
    raise ObservedEvidenceError("evidence mapping must be a JSON object")
  return value


def _safe_relative(value: object, label: str) -> Path:
  if not isinstance(value, str) or not value or value != value.strip():
    raise ObservedEvidenceError(f"{label} must be a nonempty relative path")
  posix = PurePosixPath(value)
  windows = PureWindowsPath(value)
  if ("\\" in value or posix.is_absolute() or windows.is_absolute()
      or windows.drive or not posix.parts
      or any(part in {"", ".", ".."} for part in posix.parts)):
    raise ObservedEvidenceError(f"{label} must be a confined relative path")
  return Path(*posix.parts)


def _is_reparse(path: Path) -> bool:
  if path.is_symlink():
    return True
  try:
    attributes = getattr(path.lstat(), "st_file_attributes", 0)
  except OSError:
    return False
  return bool(attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0))


def _assert_normal_root(root: Path, label: str) -> Path:
  if not root.exists() or not root.is_dir():
    raise ObservedEvidenceError(f"{label} must be an existing directory: {root}")
  if _is_reparse(root):
    raise ObservedEvidenceError(f"{label} may not be a symlink or junction: {root}")
  return root.resolve(strict=True)


def _confined_path(root: Path, relative: Path, label: str) -> Path:
  candidate = root.joinpath(*relative.parts)
  current = root
  for part in relative.parts:
    current = current / part
    if current.exists() or current.is_symlink():
      if _is_reparse(current):
        raise ObservedEvidenceError(f"{label} traverses a symlink or junction: {current}")
    else:
      break
  resolved = candidate.resolve(strict=False)
  try:
    resolved.relative_to(root)
  except ValueError as exc:
    raise ObservedEvidenceError(f"{label} escapes its configured root") from exc
  return candidate


def _assert_plain_tree(root: Path, label: str) -> None:
  if _is_reparse(root):
    raise ObservedEvidenceError(f"{label} may not be a symlink or junction: {root}")
  for directory, names, files in os.walk(root, followlinks=False):
    directory_path = Path(directory)
    if _is_reparse(directory_path):
      raise ObservedEvidenceError(
        f"{label} contains a symlink or junction: {directory_path}")
    for name in [*names, *files]:
      path = directory_path / name
      if _is_reparse(path):
        raise ObservedEvidenceError(f"{label} contains a symlink or junction: {path}")


def _tree_inventory(root: Path) -> tuple[int, int, str]:
  _assert_plain_tree(root, "evidence tree")
  files = [path for path in root.rglob("*") if path.is_file()]
  try:
    digest = tree_sha256(root)
  except TransformedReferenceError as exc:
    raise ObservedEvidenceError(str(exc)) from exc
  return len(files), sum(path.stat().st_size for path in files), digest


def _positive_integer(value: object, label: str) -> int:
  if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
    raise ObservedEvidenceError(f"{label} must be a positive integer")
  return value


def _digest(value: object, label: str) -> str:
  if (not isinstance(value, str) or len(value) != 64
      or any(character not in "0123456789abcdef" for character in value)):
    raise ObservedEvidenceError(f"{label} must be a lowercase SHA-256 digest")
  return value


def _plans(
  mapping: dict[str, Any], repository_root: Path, artifact_root: Path,
) -> list[RunPlan]:
  if mapping.get("schema_version") != EXPECTED_SCHEMA:
    raise ObservedEvidenceError("unsupported observed-evidence mapping schema")
  if mapping.get("status") != "inactive":
    raise ObservedEvidenceError("observed-evidence mapping must remain inactive")
  runs = mapping.get("runs")
  if not isinstance(runs, list) or not runs:
    raise ObservedEvidenceError("observed-evidence mapping must contain runs")

  plans: list[RunPlan] = []
  destinations: list[tuple[Path, Path]] = []
  for index, run in enumerate(runs):
    label = f"runs[{index}]"
    if not isinstance(run, dict):
      raise ObservedEvidenceError(f"{label} must be an object")
    case_id = run.get("case_id")
    role = run.get("role")
    if not isinstance(case_id, str) or not case_id:
      raise ObservedEvidenceError(f"{label}.case_id must be a nonempty string")
    if role not in {"clean", "seeded"}:
      raise ObservedEvidenceError(f"{label}.role must be clean or seeded")
    source_relative = _safe_relative(run.get("source_path"), f"{label}.source_path")
    destination_relative = _safe_relative(
      run.get("runtime_path"), f"{label}.runtime_path")
    source = _confined_path(repository_root, source_relative, f"{label}.source_path")
    destination = _confined_path(
      artifact_root, destination_relative, f"{label}.runtime_path")
    destination_identity = Path(os.path.normcase(
      str(destination.resolve(strict=False))))
    for existing_identity, existing_relative in destinations:
      if destination_identity == existing_identity:
        raise ObservedEvidenceError(
          f"duplicate destination mapping: {destination_relative}")
      if (existing_identity in destination_identity.parents
          or destination_identity in existing_identity.parents):
        raise ObservedEvidenceError(
          "conflicting destination mappings: "
          f"{existing_relative} and {destination_relative}")
    destinations.append((destination_identity, destination_relative))
    plans.append(RunPlan(
      case_id=case_id,
      role=role,
      source=source,
      destination=destination,
      file_count=_positive_integer(run.get("file_count"), f"{label}.file_count"),
      size_bytes=_positive_integer(run.get("size_bytes"), f"{label}.size_bytes"),
      tree_sha256=_digest(run.get("tree_sha256"), f"{label}.tree_sha256"),
    ))
  return plans


def _verify(plan: RunPlan, root: Path, label: str) -> None:
  if not root.is_dir():
    raise ObservedEvidenceError(f"{label} is not a directory: {root}")
  observed = _tree_inventory(root)
  expected = (plan.file_count, plan.size_bytes, plan.tree_sha256)
  if observed != expected:
    raise ObservedEvidenceError(
      f"{label} identity mismatch for {plan.case_id} {plan.role}: "
      f"expected={expected}, observed={observed}")


def materialize_observed_evidence(
  mapping_path: Path,
  artifact_root: Path,
  *,
  repository_root: Path = REPOSITORY_ROOT,
) -> dict[str, Any]:
  """Verify and copy every mapped run without overwriting mismatching evidence."""
  repository_root = _assert_normal_root(repository_root, "repository root")
  artifact_root = _assert_normal_root(artifact_root, "artifact root")
  mapping = _read_json(mapping_path)
  plans = _plans(mapping, repository_root, artifact_root)

  # Complete preflight happens before any destination is created.
  actions: dict[Path, str] = {}
  for plan in plans:
    _verify(plan, plan.source, "source evidence")
    if plan.destination.exists() or plan.destination.is_symlink():
      _verify(plan, plan.destination, "existing destination")
      actions[plan.destination] = "verified-existing"
    else:
      actions[plan.destination] = "materialize"

  results: list[dict[str, Any]] = []
  for plan in plans:
    action = actions[plan.destination]
    if action == "materialize":
      plan.destination.parent.mkdir(parents=True, exist_ok=True)
      _confined_path(
        artifact_root,
        plan.destination.relative_to(artifact_root),
        f"destination for {plan.case_id} {plan.role}",
      )
      temporary = artifact_root / f".observed-tmp-{uuid.uuid4().hex}"
      try:
        shutil.copytree(plan.source, temporary, copy_function=shutil.copy2)
        _verify(plan, temporary, "temporary destination")
        temporary.rename(plan.destination)
      except Exception:
        if temporary.exists():
          shutil.rmtree(temporary)
        raise
      _verify(plan, plan.destination, "materialized destination")
    results.append({
      "case_id": plan.case_id,
      "role": plan.role,
      "path": plan.destination.relative_to(artifact_root).as_posix(),
      "action": action,
      "file_count": plan.file_count,
      "size_bytes": plan.size_bytes,
      "tree_sha256": plan.tree_sha256,
    })
  for plan in plans:
    _verify(plan, plan.destination, "final destination")
  return {
    "status": "PASS",
    "mapping": str(mapping_path),
    "artifact_root": str(artifact_root),
    "runs": results,
  }


def main() -> int:
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument(
    "--artifact-root", type=Path, required=True,
    help="Existing disposable artifact root that will receive versioned runs.")
  parser.add_argument(
    "--mapping", type=Path, default=DEFAULT_MAPPING,
    help="Versioned observed-evidence mapping JSON.")
  args = parser.parse_args()
  try:
    result = materialize_observed_evidence(args.mapping, args.artifact_root)
  except ObservedEvidenceError as exc:
    parser.error(str(exc))
  print(json.dumps(result, indent=2, ensure_ascii=False))
  return 0


if __name__ == "__main__":
  raise SystemExit(main())
