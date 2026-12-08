"""Validate authoritative graph-reference approvals without activating them."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError, ValidationError


EXPECTED_SCHEMA_DRAFT = "https://json-schema.org/draft/2020-12/schema"
SCHEMA_VERSION = "graph-reference-approval-v1"
VALID_STATUS = "VALID_AUTHORITATIVE_REFERENCE_APPROVAL"
DEFAULT_SCHEMA_PATH = (
  Path(__file__).resolve().parents[1]
  / "artifact_validation/schemas/graph-reference-approval-v1.schema.json"
)


class GraphReferenceApprovalValidationError(ValueError):
  """Raised when an authoritative graph-reference approval is invalid."""


def _read_json_bytes(path: Path, *, label: str) -> bytes:
  try:
    return path.read_bytes()
  except OSError as exc:
    raise GraphReferenceApprovalValidationError(
      f"cannot read {label} JSON from {path}: {exc}") from exc


def _decode_json_bytes(data: bytes, *, path: Path, label: str) -> Any:
  try:
    return json.loads(data)
  except (UnicodeDecodeError, json.JSONDecodeError) as exc:
    raise GraphReferenceApprovalValidationError(
      f"cannot read {label} JSON from {path}: {exc}") from exc


def _read_json(path: Path, *, label: str) -> Any:
  return _decode_json_bytes(
    _read_json_bytes(path, label=label), path=path, label=label)


def _sha256(path: Path, *, label: str) -> str:
  try:
    return hashlib.sha256(path.read_bytes()).hexdigest()
  except OSError as exc:
    raise GraphReferenceApprovalValidationError(
      f"cannot read {label} artifact {path}: {exc}") from exc


def _error_path(error: ValidationError) -> str:
  path = "$"
  for part in error.absolute_path:
    path += f"[{part}]" if isinstance(part, int) else f".{part}"
  return path


def load_approval_validator(
  schema_path: Path = DEFAULT_SCHEMA_PATH,
) -> Draft202012Validator:
  """Load and validate the graph-reference approval schema."""
  schema = _read_json(schema_path, label="schema")
  if not isinstance(schema, dict):
    raise GraphReferenceApprovalValidationError(
      f"schema must be a JSON object: {schema_path}")
  if schema.get("$schema") != EXPECTED_SCHEMA_DRAFT:
    raise GraphReferenceApprovalValidationError(
      f"schema {schema_path} must declare {EXPECTED_SCHEMA_DRAFT!r}")
  try:
    Draft202012Validator.check_schema(schema)
  except SchemaError as exc:
    raise GraphReferenceApprovalValidationError(
      f"invalid Draft 2020-12 schema {schema_path}: {exc.message}") from exc
  return Draft202012Validator(schema)


def _validate_schema(
  document: object,
  validator: Draft202012Validator,
  *,
  source: str,
) -> None:
  errors = sorted(
    validator.iter_errors(document),
    key=lambda error: (
      tuple(str(part) for part in error.absolute_path), error.message),
  )
  if not errors:
    return
  details = "; ".join(
    f"{_error_path(error)}: {error.message}" for error in errors)
  raise GraphReferenceApprovalValidationError(
    f"invalid graph-reference approval {source}: {details}")


def _resolve_repo_path(repo_root: Path, declared: str, *, label: str) -> Path:
  root = repo_root.resolve()
  candidate = Path(declared)
  if candidate.is_absolute():
    resolved = candidate.resolve()
  else:
    resolved = (root / candidate).resolve()
  try:
    resolved.relative_to(root)
  except ValueError as exc:
    raise GraphReferenceApprovalValidationError(
      f"{label} must resolve within repository root: {declared}") from exc
  return resolved


def _resolve_artifact_path(repo_root: Path, declared: str) -> Path:
  candidate = Path(declared)
  if candidate.is_absolute():
    return candidate.resolve()
  return _resolve_repo_path(repo_root, declared, label="artifact path")


def _json_pointer(document: object, pointer: str, *, label: str) -> object:
  current = document
  for raw_token in pointer[1:].split("/"):
    token = raw_token.replace("~1", "/").replace("~0", "~")
    if isinstance(current, dict):
      if token not in current:
        raise GraphReferenceApprovalValidationError(
          f"{label} JSON pointer {pointer!r} does not exist")
      current = current[token]
    elif isinstance(current, list):
      if not token.isdigit() or (len(token) > 1 and token.startswith("0")):
        raise GraphReferenceApprovalValidationError(
          f"{label} JSON pointer {pointer!r} does not exist")
      try:
        current = current[int(token)]
      except IndexError as exc:
        raise GraphReferenceApprovalValidationError(
          f"{label} JSON pointer {pointer!r} does not exist") from exc
    else:
      raise GraphReferenceApprovalValidationError(
        f"{label} JSON pointer {pointer!r} does not exist")
  return current


def _require_equal(observed: object, expected: object, *, label: str) -> None:
  if observed != expected or type(observed) is not type(expected):
    raise GraphReferenceApprovalValidationError(
      f"{label} mismatch: expected {expected!r}, observed {observed!r}")


def _validate_decision_timestamp(value: str) -> None:
  normalized = value[:-1] + "+00:00" if value.endswith("Z") else value
  try:
    parsed = datetime.fromisoformat(normalized)
  except ValueError as exc:
    raise GraphReferenceApprovalValidationError(
      f"decision timestamp is not a valid date-time: {value!r}") from exc
  if parsed.tzinfo is None or parsed.utcoffset() is None:
    raise GraphReferenceApprovalValidationError(
      f"decision timestamp must include a timezone: {value!r}")


def _verify_pointer_binding(
  proposal: object,
  pointer: str,
  expected: object,
  *,
  label: str,
) -> None:
  _require_equal(
    _json_pointer(proposal, pointer, label=label), expected, label=label)


def _verify_identity_binding(
  proposal: object,
  binding: dict[str, Any],
  *,
  label: str,
) -> None:
  _verify_pointer_binding(
    proposal,
    binding["proposal_pointer"],
    binding["value"],
    label=f"{label} {binding['name']}",
  )


def _verify_artifact_binding(
  proposal: object,
  binding: dict[str, Any],
  *,
  repo_root: Path,
  label: str,
) -> None:
  artifact_path = _resolve_artifact_path(repo_root, binding["path"])
  observed_digest = _sha256(artifact_path, label=label)
  _require_equal(
    observed_digest, binding["sha256"], label=f"{label} file digest")
  _verify_pointer_binding(
    proposal,
    binding["proposal_pointer"],
    binding["sha256"],
    label=f"{label} proposal digest",
  )


def _require_unique_names(
  bindings: Iterable[dict[str, Any]],
  *,
  label: str,
) -> None:
  names: set[str] = set()
  for binding in bindings:
    name = binding["name"]
    if name in names:
      raise GraphReferenceApprovalValidationError(
        f"duplicate {label} binding name: {name}")
    names.add(name)


def validate_approval_record(
  document: object,
  *,
  repo_root: Path,
  source: str = "<document>",
  validator: Draft202012Validator | None = None,
) -> dict[str, str]:
  """Validate one decoded approval and all immutable proposal bindings."""
  active_validator = validator or load_approval_validator()
  _validate_schema(document, active_validator, source=source)
  assert isinstance(document, dict)
  _validate_decision_timestamp(document["decision"]["decided_at"])

  proposal_binding = document["proposal"]
  proposal_path = _resolve_repo_path(
    repo_root, proposal_binding["path"], label="proposal path")
  proposal_bytes = _read_json_bytes(proposal_path, label="proposal")
  observed_proposal_digest = hashlib.sha256(proposal_bytes).hexdigest()
  _require_equal(
    observed_proposal_digest,
    proposal_binding["sha256"],
    label="proposal digest",
  )
  proposal = _decode_json_bytes(
    proposal_bytes, path=proposal_path, label="proposal")
  if not isinstance(proposal, dict):
    raise GraphReferenceApprovalValidationError(
      f"proposal must be a JSON object: {proposal_path}")

  _require_equal(
    proposal.get("proposal_id"),
    proposal_binding["proposal_id"],
    label="proposal identifier",
  )
  reference = document["reference"]
  for field in ("reference_id", "case_id", "application", "profile"):
    _require_equal(
      proposal.get(field), reference[field], label=f"reference {field}")

  transition = document["transition"]
  transition_bindings = (
    ("/transition/source_state", transition["source_state"], "source state"),
    (
      "/transition/destination_state",
      transition["destination_state"],
      "destination state",
    ),
    ("/transition/source/route", transition["source"]["route"], "source route"),
    (
      "/transition/source/canonical_state",
      transition["source"]["canonical_state"],
      "source canonical identity",
    ),
    ("/transition/trigger/data_testid", transition["action"], "transition action"),
    (
      "/transition/destination/route",
      transition["destination"]["route"],
      "destination route",
    ),
    (
      "/transition/destination/canonical_state",
      transition["destination"]["canonical_state"],
      "destination canonical identity",
    ),
  )
  for pointer, expected, label in transition_bindings:
    _verify_pointer_binding(proposal, pointer, expected, label=label)

  _verify_identity_binding(
    proposal, document["source_revision"], label="source revision")
  technical = document["technical_validation"]
  _verify_pointer_binding(
    proposal,
    technical["proposal_pointer"],
    technical["outcome"],
    label="technical validation outcome",
  )
  _verify_artifact_binding(
    proposal,
    technical["result"],
    repo_root=repo_root,
    label="technical result",
  )

  evidence_bindings = document["evidence"]["bindings"]
  provenance = document["provenance"]
  provenance_identities = provenance["identities"]
  provenance_bindings = provenance["bindings"]
  optional_review_binding = document["independent_review"].get("artifact")
  artifact_bindings = [technical["result"], *evidence_bindings, *provenance_bindings]
  if optional_review_binding is not None:
    artifact_bindings.append(optional_review_binding)
  _require_unique_names(artifact_bindings, label="artifact")
  _require_unique_names(
    [document["source_revision"], *provenance_identities], label="identity")

  for binding in evidence_bindings:
    _verify_artifact_binding(
      proposal, binding, repo_root=repo_root, label=f"evidence {binding['name']}")
  for binding in provenance_identities:
    _verify_identity_binding(
      proposal, binding, label="provenance identity")
  for binding in provenance_bindings:
    _verify_artifact_binding(
      proposal,
      binding,
      repo_root=repo_root,
      label=f"provenance {binding['name']}",
    )

  review = document["independent_review"]
  _verify_pointer_binding(
    proposal,
    review["proposal_pointer"],
    review["outcome"],
    label="independent review outcome",
  )
  if optional_review_binding is not None:
    _verify_artifact_binding(
      proposal,
      optional_review_binding,
      repo_root=repo_root,
      label="independent review artifact",
    )

  if document["decision"]["outcome"] == "APPROVED":
    status = proposal.get("status")
    if not isinstance(status, dict):
      raise GraphReferenceApprovalValidationError(
        "approved reference proposal lacks lifecycle status")
    required_status = {
      "technical_validation": "TECHNICALLY_CHECKED",
      "approval_recommendation": "READY_FOR_APPROVAL",
    }
    for field, expected in required_status.items():
      _require_equal(
        status.get(field), expected, label=f"approved proposal status {field}")
    if status.get("independent_review") not in {"PASS", "PASS_WITH_LIMITATIONS"}:
      raise GraphReferenceApprovalValidationError(
        "approved proposal status independent_review is not passing")

  return {
    "status": VALID_STATUS,
    "approval_id": document["approval_id"],
    "reference_id": reference["reference_id"],
    "case_id": reference["case_id"],
    "decision": document["decision"]["outcome"],
  }


def validate_approval_file(
  approval_path: Path,
  *,
  repo_root: Path,
  validator: Draft202012Validator | None = None,
) -> dict[str, str]:
  """Load and validate one approval file without writing repository state."""
  document = _read_json(approval_path, label="approval")
  return validate_approval_record(
    document,
    repo_root=repo_root,
    source=str(approval_path),
    validator=validator,
  )


def validate_approval_files(
  approval_paths: Iterable[Path],
  *,
  repo_root: Path,
  schema_path: Path = DEFAULT_SCHEMA_PATH,
) -> list[dict[str, str]]:
  """Validate an approval set and reject duplicate IDs or reference ownership."""
  validator = load_approval_validator(schema_path)
  results: list[dict[str, str]] = []
  approval_ids: set[str] = set()
  reference_ids: set[str] = set()
  for approval_path in approval_paths:
    document = _read_json(approval_path, label="approval")
    result = validate_approval_record(
      document,
      repo_root=repo_root,
      source=str(approval_path),
      validator=validator,
    )
    assert isinstance(document, dict)
    reference = document["reference"]
    approval_id = document["approval_id"]
    reference_id = reference["reference_id"]
    if approval_id in approval_ids:
      raise GraphReferenceApprovalValidationError(
        f"duplicate approval identifier: {approval_id}")
    if reference_id in reference_ids:
      raise GraphReferenceApprovalValidationError(
        f"duplicate reference ownership: {reference_id}")
    approval_ids.add(approval_id)
    reference_ids.add(reference_id)
    results.append(result)
  if not results:
    raise GraphReferenceApprovalValidationError(
      "at least one approval record is required")
  return results


def main(argv: list[str] | None = None) -> int:
  parser = argparse.ArgumentParser(description=__doc__)
  subparsers = parser.add_subparsers(dest="command", required=True)
  validate_parser = subparsers.add_parser(
    "validate", help="validate one or more authoritative approval records")
  validate_parser.add_argument(
    "--approval", action="append", required=True, type=Path)
  validate_parser.add_argument("--repo-root", required=True, type=Path)
  validate_parser.add_argument("--schema", type=Path, default=DEFAULT_SCHEMA_PATH)
  args = parser.parse_args(argv)

  try:
    results = validate_approval_files(
      args.approval,
      repo_root=args.repo_root,
      schema_path=args.schema,
    )
  except GraphReferenceApprovalValidationError as exc:
    print(f"error: {exc}", file=sys.stderr)
    return 1

  print(json.dumps({
    "status": VALID_STATUS,
    "approval_count": len(results),
    "approvals": results,
  }, indent=2))
  return 0


if __name__ == "__main__":
  raise SystemExit(main())
