"""Materialize and check the isolated Booking expansion without running evaluation."""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
from pathlib import Path

from extension.tools.current_policy_validation import (
  ARTIFACT_VALIDATION_ROOT,
  REPOSITORY_ROOT,
  ManifestIntegrityError,
  _file_sha256,
  _read_json,
  _resolve_within,
  build_combined_manifest,
  load_preclassified_insufficient_evidence,
  prepare_reference_bundle,
)
from extension.tools.graph_references import load_graph_reference_recipes, validate_graph_reference
from extension.tools.validate_artifact_contracts import (
  _load_manifest_entries,
  load_graph_validation_requirements,
)


OVERLAY = ARTIFACT_VALIDATION_ROOT / "prospective" / "booking-14-300-v1"


def _pinned_path(pin: dict) -> Path:
  path = _resolve_within(REPOSITORY_ROOT, pin["path"], "pinned configuration input")
  if _file_sha256(path) != pin["sha256"]:
    raise ManifestIntegrityError(f"reviewed digest differs: {pin['path']}")
  return path


def _committed_pin(commit: str, pin: dict) -> Path:
  path = _pinned_path(pin)
  def git(*args: str) -> str:
    return subprocess.check_output(
      ["git", "-C", str(REPOSITORY_ROOT), *args], text=True).strip()
  if git("hash-object", "--", pin["path"]) != git("rev-parse", f"{commit}:{pin['path']}"):
    raise ManifestIntegrityError(f"input differs from the approved commit: {pin['path']}")
  return path


def _csv(path: Path) -> tuple[list[str], list[dict]]:
  with path.open(encoding="utf-8-sig", newline="") as stream:
    reader = csv.DictReader(stream)
    return reader.fieldnames or [], list(reader)


def _write_json(path: Path, data: dict) -> None:
  path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def prepare(output: Path, archive_root: Path) -> dict:
  output = output.resolve()
  if output.is_relative_to(REPOSITORY_ROOT):
    raise ManifestIntegrityError("choose a fresh output directory outside the repository")
  config = _read_json(OVERLAY / "configuration.json")
  if config.get("schema_version") != "booking-14-prospective-configuration-v1":
    raise ManifestIntegrityError("unsupported Booking prospective configuration")
  commit = config["approval_commit"]
  baseline = {key: _pinned_path(pin) for key, pin in config["baseline"].items()}
  plan = _read_json(baseline["plan"])
  original = build_combined_manifest(plan, tracker_path=baseline["tracker"])
  fields, old_rows = _csv(baseline["tracker"])
  new_fields, new_rows = _csv(OVERLAY / "tracker-additions.csv")
  selected = OVERLAY / "booking-manifest.json"
  new_cases = _read_json(selected)["cases"]
  new_ids = {row["case_id"] for row in new_cases}
  if (new_fields != fields or len(new_rows) != len(new_cases) or len(new_ids) != 14
      or {row["case_id"] for row in new_rows} != new_ids
      or new_ids != config["case_approvals"].keys()
      or new_ids & {row["case_id"] for row in old_rows}
      or any(row["status"] != "implemented" or row["app"] != "booking-scheduler"
             for row in new_rows)):
    raise ManifestIntegrityError("Booking additions do not match the tracker and approval set")

  capture_bindings = {}
  for case in new_cases:
    case_id = case["case_id"]
    approval = _read_json(_committed_pin(commit, config["case_approvals"][case_id]))
    contract = _committed_pin(commit, approval["revision"]["approved_source_contract"])
    if (approval["case_id"] != case_id or approval["verdict"] != "PASS"
        or approval["decision"]["outcome"] != "APPROVED"
        or contract != _resolve_within(ARTIFACT_VALIDATION_ROOT, case["contract"], "contract")):
      raise ManifestIntegrityError(f"prospective contract does not match approval: {case_id}")
    capture = approval["evidence_binding"]["technical_validation"]["capture_binding"]
    capture_bindings[case_id] = {
      side: {"bundle_run": case[f"{side}_run"], **capture[side]}
      for side in ("clean", "seeded")
    }

  graph = _read_json(baseline["graph_requirements"])
  graph_additions = [
    next(row for row in _read_json(_committed_pin(commit, pin))["cases"]
         if row["case_id"] == case_id)
    for case_id, pin in config["graph_requirement_sources"].items()
  ]
  graph["cases"].extend(graph_additions)
  plan["active_manifests"].append(selected.relative_to(ARTIFACT_VALIDATION_ROOT).as_posix())
  plan["reference_sources"].extend(config["reference_sources"])

  output.mkdir(parents=True, exist_ok=False)
  tracker_path = output / "tracker.csv"
  with tracker_path.open("x", encoding="utf-8", newline="") as stream:
    writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(old_rows + new_rows)
  graph_path = output / "graph-validation-requirements.json"
  _write_json(graph_path, graph)
  requirements = load_graph_validation_requirements(graph_path, tracker_path)
  combined = build_combined_manifest(plan, tracker_path)
  original_ids = {row["case_id"] for row in original["cases"]}
  ids = {row["case_id"] for row in combined["cases"]}
  if len(original_ids) != 286 or ids != (original_ids | new_ids):
    raise ManifestIntegrityError("prospective manifest does not preserve the 286-case baseline")
  preclassified = load_preclassified_insufficient_evidence(plan, combined)
  executable = {**combined, "cases": [
    {**row, "contract": str(_resolve_within(ARTIFACT_VALIDATION_ROOT, row["contract"], "contract"))}
    for row in combined["cases"] if row["case_id"] not in preclassified
  ]}
  executable_path = output / "executable-manifest.json"
  _write_json(executable_path, executable)
  loaded = _load_manifest_entries(executable_path, ids - preclassified.keys(), requirements)
  refs_root, recipes_path = prepare_reference_bundle(
    plan, executable, output, booking_archive_root=archive_root)
  recipes = load_graph_reference_recipes(recipes_path, resolution_root=ARTIFACT_VALIDATION_ROOT)
  expected_refs = {
    ref: entry for entry in loaded if entry["case_id"] in new_ids
    for ref in entry["destination_references"].values()
  }
  if len(expected_refs) != 4 or expected_refs.keys() != config["reference_approvals"].keys():
    raise ManifestIntegrityError("prospective Booking references do not match their approvals")
  outcomes = {}
  for ref, entry in expected_refs.items():
    approval = _read_json(_committed_pin(commit, config["reference_approvals"][ref]))
    if (approval["decision"]["outcome"] != "APPROVED"
        or approval["reference"]["reference_id"] != ref
        or approval["reference"]["case_id"] != entry["case_id"]):
      raise ManifestIntegrityError(f"prospective reference does not match approval: {ref}")
    result = validate_graph_reference(
      recipes, ref, refs_root, entry["contract"], entry["contract_data"],
      require_contract_declaration=False)
    if result["status"] != "PASS":
      raise ManifestIntegrityError(f"prospective reference failed: {result}")
    outcomes[ref] = result["status"]
  counts = (len(ids), len(plan["active_manifests"]), len(recipes), len(requirements))
  if counts != (300, 175, 58, 37):
    raise ManifestIntegrityError(f"unexpected cases/manifests/references/requirements: {counts}")
  _write_json(output / "plan.json", plan)
  _write_json(output / "manifest.json", combined)
  _write_json(output / "booking-capture-bindings.json", capture_bindings)
  summary = dict(zip(("cases", "manifests", "references", "graph_requirements"), counts))
  summary.update(booking_reference_checks=outcomes, preclassified=sorted(preclassified),
                 evaluation_run=False)
  _write_json(output / "configuration-check.json", summary)
  return summary


def main() -> None:
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument("--booking-archive-root", required=True, type=Path)
  parser.add_argument("--output", required=True, type=Path)
  args = parser.parse_args()
  print(json.dumps(prepare(args.output, args.booking_archive_root), indent=2))


if __name__ == "__main__":
  main()
