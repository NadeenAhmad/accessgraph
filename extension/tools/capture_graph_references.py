"""Regenerate reviewed clean graph-destination references from recipes."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from extension.tools.graph_references import (
  GraphReferenceError,
  REPOSITORY_ROOT,
  capture_graph_references,
  load_graph_reference_recipes,
)


def main() -> None:
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument(
    "--recipes", type=Path,
    default=REPOSITORY_ROOT / "extension" / "artifact_validation" /
            "graph-reference-recipes.json",
  )
  parser.add_argument(
    "--output-root", type=Path,
    default=REPOSITORY_ROOT / ".validation-artifacts" / "clean-references",
  )
  parser.add_argument(
    "--reference-id", action="append", dest="reference_ids", required=True,
    help="Recipe id to capture; repeat for multiple references.",
  )
  args = parser.parse_args()
  try:
    recipes = load_graph_reference_recipes(args.recipes)
    results = capture_graph_references(recipes, args.output_root, args.reference_ids)
  except (GraphReferenceError, FileNotFoundError) as exc:
    parser.error(str(exc))
  print(json.dumps({
    "schema_version": "clean-graph-reference-batch-v1",
    "reference_count": len(results),
    "references": results,
  }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
  main()
