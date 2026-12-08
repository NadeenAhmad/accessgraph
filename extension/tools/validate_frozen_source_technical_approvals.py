"""Validate frozen-source technical approvals with JSON Schema Draft 2020-12."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError, ValidationError


EXPECTED_SCHEMA_DRAFT = "https://json-schema.org/draft/2020-12/schema"


class TechnicalApprovalValidationError(ValueError):
  """Raised when a schema or technical-approval document is invalid."""


def _read_json(path: Path) -> Any:
  try:
    return json.loads(path.read_text(encoding="utf-8"))
  except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
    raise TechnicalApprovalValidationError(
      f"cannot read JSON from {path}: {exc}") from exc


def load_technical_approval_validator(
  schema_path: Path,
) -> Draft202012Validator:
  """Load and validate a Draft 2020-12 technical-approval schema."""
  schema = _read_json(schema_path)
  if not isinstance(schema, dict):
    raise TechnicalApprovalValidationError(
      f"schema must be a JSON object: {schema_path}")
  if schema.get("$schema") != EXPECTED_SCHEMA_DRAFT:
    raise TechnicalApprovalValidationError(
      f"schema {schema_path} must declare {EXPECTED_SCHEMA_DRAFT!r}")
  try:
    Draft202012Validator.check_schema(schema)
  except SchemaError as exc:
    raise TechnicalApprovalValidationError(
      f"invalid Draft 2020-12 schema {schema_path}: {exc.message}") from exc
  return Draft202012Validator(schema)


def _error_path(error: ValidationError) -> str:
  path = "$"
  for part in error.absolute_path:
    path += f"[{part}]" if isinstance(part, int) else f".{part}"
  return path


def validate_technical_approval(
  document: object,
  validator: Draft202012Validator,
  *,
  source: str = "<document>",
) -> None:
  """Validate one decoded technical-approval document."""
  errors = sorted(
    validator.iter_errors(document),
    key=lambda error: (
      tuple(str(part) for part in error.absolute_path), error.message),
  )
  if not errors:
    return
  details = "; ".join(
    f"{_error_path(error)}: {error.message}" for error in errors)
  raise TechnicalApprovalValidationError(f"invalid approval {source}: {details}")


def validate_technical_approval_file(
  approval_path: Path,
  validator: Draft202012Validator,
) -> None:
  """Load and validate one technical-approval JSON file."""
  validate_technical_approval(
    _read_json(approval_path), validator, source=str(approval_path))


def main(argv: list[str] | None = None) -> int:
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument("--schema", required=True, type=Path)
  parser.add_argument("approvals", nargs="+", type=Path)
  args = parser.parse_args(argv)

  try:
    validator = load_technical_approval_validator(args.schema)
    for approval_path in args.approvals:
      validate_technical_approval_file(approval_path, validator)
  except TechnicalApprovalValidationError as exc:
    print(f"error: {exc}", file=sys.stderr)
    return 1

  for approval_path in args.approvals:
    print(f"valid: {approval_path}")
  return 0


if __name__ == "__main__":
  raise SystemExit(main())
