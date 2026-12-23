"""Temporary benchmark-side input selection for the two backward cases.

Link reviewed captures by default; --fresh uses the ordinary per-case tests.
Only local copies and a scoped membership are written. No model calls.

Run from a freeze-compatible checkout:
  python -m extension.scripts.link_backward_cases --cases tm-sem-115 cp-sem-074
  python -m extension.scripts.link_backward_cases --fresh --output runs/backward-fresh
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from hashlib import sha256
from pathlib import Path

from eval import d1
from eval.freeze import verify_freeze


CASES = {
  "tm-sem-115": "task-manager",
  "cp-sem-074": "course-portal",
}
COHORT = d1.ROOT / "extension/artifact_validation/backward-transition-v1"


def _inventory(root: Path) -> dict[str, str]:
  return {p.relative_to(root).as_posix(): sha256(p.read_bytes()).hexdigest()
          for p in root.rglob("*") if p.is_file()}


def _capture(cases: list[str], output: Path) -> None:
  tests = []
  for case in cases:
    name = case.replace("-", "_")
    folder = CASES[case].replace("-", "_")
    tests.append(f"extension/tests/{folder}/test_{name}.py::test_{name}_acquire_pair")
  subprocess.run([sys.executable, "-B", "-m", "pytest", *tests, "-q", "-p", "no:cacheprovider",
                  f"--basetemp={output / 'pytest'}"], cwd=d1.ROOT, check=True)


def _verify_links(cases: list[str], results: Path) -> None:
  links = [json.loads(line) for line in (results / "links.jsonl").read_text(encoding="utf-8").splitlines()]
  expected = {case + suffix for case in cases for suffix in ("", "~clean")}
  if len(links) != len(expected) or {link["case_id"] for link in links} != expected:
    raise RuntimeError("D1 did not link exactly the selected clean/seeded pairs")
  for link in links:
    path = d1.ROOT / link["run_dir"] / "candidates/candidates.jsonl"
    candidates = {c["candidate_id"]: c for c in map(json.loads, path.read_text(encoding="utf-8").splitlines())}
    linked = [candidates[cid] for cid in link["candidate_ids"]]
    if not any(c["candidate_type"] == "heading-not-descriptive" and c["state_id"] == "state_0001"
               and c.get("evidence_scope") == "incoming" for c in linked):
      raise RuntimeError(f"Missing incoming destination-heading link: {link['case_id']}")


def main(argv: list[str] | None = None) -> int:
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument("--cases", nargs="+", choices=sorted(CASES), default=list(CASES))
  parser.add_argument("--fresh", action="store_true", help="Acquire via the focused per-case pytest tests")
  parser.add_argument("--output", type=Path, default=Path("runs/backward-transition-evaluation"))
  args = parser.parse_args(argv)
  cases = list(dict.fromkeys(args.cases))
  output = (d1.ROOT / args.output).resolve()
  if output == d1.ROOT / "runs" or not output.is_relative_to(d1.ROOT / "runs"):
    parser.error("--output must be a fresh directory beneath runs/")

  verify_freeze(root=d1.ROOT, path=d1.ROOT / "eval/FREEZE.json")
  output.mkdir(parents=True, exist_ok=False)
  if args.fresh:
    _capture(cases, output)
    inventory = None
  else:
    inventory = dict((path, digest) for digest, path in
                     (line.split("  ", 1) for line in
                      (COHORT / "combined-evidence.sha256").read_text(encoding="utf-8").splitlines()))

  for case in cases:
    app = CASES[case]
    for side in ("clean", "seeded"):
      if args.fresh:
        matches = list((output / "pytest").rglob(f"{case}/{side}/run_metadata.json"))
        if len(matches) != 1:
          raise RuntimeError(f"Expected exactly one fresh {case}/{side} acquisition, found {len(matches)}")
        source = matches[0].parent
        expected = _inventory(source)
      else:
        prefix = f"cases/{case}/{side}/"
        source = COHORT / "evidence" / prefix
        expected = {path[len(prefix):]: digest for path, digest in inventory.items() if path.startswith(prefix)}
        if not expected or _inventory(source) != expected:
          raise RuntimeError(f"Reviewed evidence inventory mismatch: {case}/{side}")
      if "run_metadata.json" not in expected:
        raise RuntimeError(f"Not a D1 acquisition: {case}/{side}")
      target = output / "runs" / app / f"{app}-{case}" / side
      shutil.copytree(source, target)
      if _inventory(target) != expected:
        raise RuntimeError(f"Evidence copy mismatch: {case}/{side}")

  d1.ACCEPTED = output / "membership.json"
  d1.ACCEPTED.write_text(json.dumps({"case_ids": cases}, indent=2) + "\n", encoding="utf-8")
  d1.RUNS = output / "runs"
  d1.RESULTS = output / "results"
  d1.write_cases()
  d1.link()
  _verify_links(cases, d1.RESULTS)
  print(f"Linked {len(cases)} seeded cases and their clean twins -> {d1.RESULTS}")
  return 0


if __name__ == "__main__":
  raise SystemExit(main())
