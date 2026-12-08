"""Materialize reviewed transformed clean references from pinned natural captures."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from extension.tools.graph_references import REPOSITORY_ROOT
from extension.tools.transformed_references import (
  TransformedReferenceError,
  build_transformed_reference,
  load_transformation_authorizations,
)


def main() -> None:
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument("--requirements", required=True, type=Path)
  parser.add_argument(
    "--approval", required=True, type=Path,
    help="Separately reviewed approval record for the exact requirements document.")
  parser.add_argument(
    "--source-root", type=Path,
    default=REPOSITORY_ROOT / ".validation-artifacts" / "clean-references")
  parser.add_argument(
    "--output-root", type=Path,
    default=REPOSITORY_ROOT / ".validation-artifacts" / "transformed-references")
  parser.add_argument("--transformation-id", action="append", required=True)
  args = parser.parse_args()
  try:
    authorizations = load_transformation_authorizations(args.requirements, args.approval)
    if len(args.transformation_id) != len(set(args.transformation_id)):
      raise TransformedReferenceError("transformation ids must be unique")
    results = [
      build_transformed_reference(
        authorizations, transformation_id, args.source_root, args.output_root)
      for transformation_id in args.transformation_id
    ]
  except (FileNotFoundError, TransformedReferenceError) as exc:
    parser.error(str(exc))
  print(json.dumps({
    "schema_version": "transformed-clean-reference-batch-v1",
    "reference_count": len(results),
    "references": results,
  }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
  main()
