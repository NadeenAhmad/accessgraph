"""Prepare/reproduce the separate backward-transition cohort after source approval.

No capture is performed on import. The CLI requires an explicit capture flag,
the reviewed committed source identity, and a fresh external output directory.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

from extension.scripts.course_portal.runner import open_course_portal_run
from extension.scripts.course_portal.spa_process import build_course_portal_app, open_course_portal_spa
from extension.scripts.task_manager.runner import open_task_manager_run, capture_task_manager_transition
from extension.scripts.task_manager.spa_process import build_task_manager_app, open_task_manager_spa
from extension.tests.course_portal.helpers import capture_transition, fill_enrollment
from extension.tools.graph_references import load_graph_reference_recipes, _capture_recipe


REPO = Path(__file__).resolve().parents[2]
COHORT = REPO / "extension/artifact_validation/backward-transition-v1"
PLAN = COHORT / "capture-plan.json"
RECAPTURE_PLAN = COHORT / "cp-sem-066-recapture.json"
APPLICATIONS = ("task-manager", "course-portal")


def sha256_file(path: Path) -> str:
  return hashlib.sha256(path.read_bytes()).hexdigest()


def _git(*args: str) -> bytes:
  return subprocess.check_output(
    ["git", "-c", f"safe.directory={REPO.as_posix()}", *args], cwd=REPO,
  )


def _inventory(root: Path, paths: list[Path]) -> dict:
  files = [
    {"path": path.relative_to(root).as_posix(), "size": path.stat().st_size, "sha256": sha256_file(path)}
    for path in sorted(paths, key=lambda p: p.relative_to(root).as_posix())
  ]
  if not files:
    raise RuntimeError(f"Empty input/output inventory: {root}")
  canonical = json.dumps(files, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
  return {"file_count": len(files), "sha256": hashlib.sha256(canonical).hexdigest(), "files": files}


def _directory_inventory(root: Path) -> dict:
  return _inventory(root, [path for path in root.rglob("*") if path.is_file()])


def application_source_inventory(application: str) -> dict:
  if application not in APPLICATIONS:
    raise RuntimeError(f"Unsupported cohort application: {application}")
  relative = f"extension/apps/{application}"
  paths = [REPO / name.decode("utf-8") for name in _git("ls-files", "-z", "--", relative).split(b"\0") if name]
  return _inventory(REPO / relative, paths)


def require_committed_source(commit: str, tree: str) -> None:
  for identity in (commit, tree):
    if not re.fullmatch(r"[0-9a-f]{40}", identity):
      raise RuntimeError("Capture requires explicit reviewed Git commit and tree SHAs")
  if _git("rev-parse", "HEAD").decode().strip() != commit:
    raise RuntimeError("Capture HEAD does not match the reviewed commit")
  if _git("rev-parse", "HEAD^{tree}").decode().strip() != tree:
    raise RuntimeError("Capture tree does not match the reviewed tree")
  if _git("status", "--porcelain=v1", "--untracked-files=all").strip():
    raise RuntimeError("Formal capture requires a clean committed source and empty index")


def load_plan() -> dict:
  plan = json.loads(PLAN.read_text(encoding="utf-8"))
  for relative, expected in plan["validation_inputs"].items():
    if sha256_file(COHORT / relative) != expected:
      raise RuntimeError(f"Validation input digest mismatch: {relative}")
  for case in plan["cases"]:
    if sha256_file(COHORT / case["contract"]) != case["contract_sha256"]:
      raise RuntimeError(f"Contract digest mismatch: {case['case_id']}")
  reference = plan["references"]
  if sha256_file(COHORT / reference["recipe_file"]) != reference["recipe_sha256"]:
    raise RuntimeError("Reference recipe digest mismatch")
  return plan


def _build_provenance(application: str, plan: dict, commit: str, tree: str) -> dict:
  require_committed_source(commit, tree)
  source = application_source_inventory(application)
  pin = plan["reviewed_application_sources"][application]
  if {key: source[key] for key in ("file_count", "sha256")} != pin:
    raise RuntimeError(f"Reviewed {application} working-source bytes changed")
  app_root = REPO / f"extension/apps/{application}"
  dependencies = _directory_inventory(app_root / "node_modules")
  runtime = {
    "node": subprocess.check_output(["node", "--version"], text=True).strip(),
    "npm": subprocess.check_output(["npm.cmd" if os.name == "nt" else "npm", "--version"], text=True).strip(),
    "python": sys.version,
    "playwright": version("playwright"),
  }
  build = build_task_manager_app if application == "task-manager" else build_course_portal_app
  result = build()
  require_committed_source(commit, tree)
  if application_source_inventory(application) != source:
    raise RuntimeError("Application source changed during build")
  if _directory_inventory(app_root / "node_modules") != dependencies:
    raise RuntimeError("Installed dependency bytes changed during build")
  return {
    "status": "bound-current-committed-source",
    "repository": REPO.as_posix(),
    "branch": _git("branch", "--show-current").decode().strip(),
    "commit": commit,
    "tree": tree,
    "application": application,
    "application_git_tree": _git("rev-parse", f"HEAD:extension/apps/{application}").decode().strip(),
    "source": source,
    "lockfile_sha256": sha256_file(app_root / "package-lock.json"),
    "dependencies": dependencies,
    "runtime": runtime,
    "build": {
      "command": "npm run build",
      "exit_code": result.returncode,
      "stdout_sha256": hashlib.sha256(result.stdout.encode("utf-8")).hexdigest(),
      "stderr_sha256": hashlib.sha256(result.stderr.encode("utf-8")).hexdigest(),
      "output": _directory_inventory(app_root / "dist"),
    },
  }


def _verify_build(provenance: dict) -> None:
  require_committed_source(provenance["commit"], provenance["tree"])
  application = provenance["application"]
  app_root = REPO / f"extension/apps/{application}"
  if application_source_inventory(application) != provenance["source"]:
    raise RuntimeError("Application source changed after build")
  if _directory_inventory(app_root / "dist") != provenance["build"]["output"]:
    raise RuntimeError("Built application bytes changed after build")
  if _directory_inventory(app_root / "node_modules") != provenance["dependencies"]:
    raise RuntimeError("Installed dependency bytes changed after build")


class _CaretPreservingPage:
  """Keep screenshot caret handling local to the benchmark capture."""

  def __init__(self, page):
    self._page = page

  def __getattr__(self, name):
    return getattr(self._page, name)

  async def screenshot(self, **kwargs):
    return await self._page.screenshot(**{**kwargs, "caret": "initial"})


async def capture_course_case(browser, base_url: str, case: dict, side: str, run_dir: Path):
  """Use the existing same-route focused transition helper for both Course cases."""
  profile = case["profiles"][side]
  async with open_course_portal_run(browser, base_url=base_url, profile=profile, target_state="enroll") as run:
    page = run.page
    await fill_enrollment(page)
    if case["case_id"] == "cp-sem-074":
      await page.get_by_test_id("enroll-submit").click()
      await page.get_by_role("radio", name="Visual Design Foundations", exact=True).check()
      trigger = page.get_by_test_id("enroll-confirm")
      if await trigger.inner_text() != "Enroll in Visual Design Foundations":
        raise RuntimeError("Contextual enrollment trigger is incorrect")

      async def settled():
        heading = page.get_by_test_id("enroll-confirmation-heading")
        await heading.wait_for(state="visible")
        await page.wait_for_function("document.activeElement?.id === 'enroll-confirmation-heading'")
        expected = case["expected_heading"][side]
        if await heading.inner_text() != expected or await page.locator("main form").count():
          raise RuntimeError("Enrollment confirmation did not reach the approved state")
        if await page.get_by_test_id("enroll-success").inner_text() != "Thank you, Maya Ortiz.":
          raise RuntimeError("Applicant acknowledgement changed")
    else:
      async def settled():
        await page.get_by_test_id("enroll-status").filter(has_text="Details saved.").wait_for()
        if await page.locator("#enroll-step-heading").inner_text() != case["expected_heading"][side]:
          raise RuntimeError("Save and continue reached the wrong enrollment step")
        if side == "clean" and (await page.get_by_test_id("enroll-confirm").inner_text() != "Enroll"
                              or await page.locator('input[name="course"]:checked').count()):
          raise RuntimeError("Unselected course-choice screen changed")
    capture_page = _CaretPreservingPage(page) if case["case_id"] == "cp-sem-066" else page
    return await capture_transition(
      capture_page, run_dir, source_name=case["source"]["focused_state"],
      source_selectors=case["source"]["selectors"], trigger_testid=case["trigger"]["data_testid"],
      action_text=case["trigger"]["action_text"], destination_name=case["destination"]["focused_state"],
      wait_for=settled,
    )


async def _capture_task_case(browser, base_url: str, case: dict, side: str, run_dir: Path, provenance: dict):
  async with open_task_manager_run(
    browser, base_url=base_url, profile=case["profiles"][side], target_state=case["source"]["runner_state"],
  ) as run:
    if case["case_id"] != "tm-sem-115":
      if await run.page.locator("#delete-task-dialog-description").inner_text() != "This task will be removed from your task list.":
        raise RuntimeError("Revised deletion description was not reached")
    await capture_task_manager_transition(
      run, run_dir, destination_state=case["destination"]["runner_state"], source_provenance=provenance,
    )
    if case["case_id"] == "tm-sem-115":
      # Verify the selected-task behavior after the focal dialog has been recorded.
      await run.page.get_by_test_id("delete-task-dialog-confirm").click()
      await run.page.get_by_test_id("delete-task-dialog").wait_for(state="detached")
      if (await run.page.get_by_test_id("task-task-review-copy").count()
          or await run.page.get_by_test_id("task-task-outline-slides").count() != 1
          or await run.page.get_by_test_id("status-region").inner_text() != "Review consent wording deleted."):
        raise RuntimeError("Deletion did not preserve the actual selected task")
      return {"post_capture_behavior": "Review consent wording deleted; Prepare slide outline retained"}
  return {}


def _bind_run(run_dir: Path, provenance: dict, **identity) -> None:
  _verify_build(provenance)
  artifacts = _directory_inventory(run_dir)
  with (run_dir / "source-provenance.json").open("x", encoding="utf-8") as handle:
    json.dump({**provenance, **identity, "capture_plan_sha256": sha256_file(PLAN),
               "capture_artifacts": artifacts}, handle, indent=2, ensure_ascii=False)
    handle.write("\n")


async def _capture_application(application: str, server, plan: dict, output: Path, provenance: dict,
                               *, recapture: dict | None = None) -> None:
  from playwright.async_api import async_playwright

  async with async_playwright() as manager:
    browser = await manager.chromium.launch(headless=True)
    try:
      provenance = {**provenance, "browser_version": browser.version}
      if recapture is not None and browser.version != recapture["browser_version"]:
        raise RuntimeError("Replacement browser version differs from the original capture")
      for case in plan["cases"]:
        if case["application"] != application:
          continue
        if recapture is not None and case["case_id"] != "cp-sem-066":
          continue
        for side in ("clean", "seeded"):
          _verify_build(provenance)
          run_dir = output / "cases" / case["case_id"] / side
          if run_dir.exists():
            raise RuntimeError(f"Capture output already exists: {run_dir}")
          if application == "task-manager":
            observed = await _capture_task_case(browser, server.base_url, case, side, run_dir, provenance)
          else:
            await capture_course_case(browser, server.base_url, case, side, run_dir)
            observed = {"screenshot_caret": "initial"} if case["case_id"] == "cp-sem-066" else {}
          if recapture is not None:
            relative = run_dir.relative_to(output).as_posix()
            observed.update({
              "recapture_plan_sha256": sha256_file(RECAPTURE_PLAN),
              "supersedes": {
                "commit": recapture["original_commit"], "tree": recapture["original_tree"],
                "provenance_sha256": recapture["original_runs"][relative],
              },
            })
          _bind_run(run_dir, provenance, case_id=case["case_id"], profile=case["profiles"][side],
                    side=side, contract_sha256=case["contract_sha256"], **observed)
      if application == "course-portal" and recapture is None:
        recipes = load_graph_reference_recipes(COHORT / plan["references"]["recipe_file"])
        for recipe in recipes.values():
          _verify_build(provenance)
          run_dir = await _capture_recipe(browser, server.base_url, output / "references", recipe)
          _bind_run(run_dir, provenance, reference_id=recipe["reference_id"], profile=recipe["clean_profile"],
                    recipe_sha256=plan["references"]["recipe_sha256"])
    finally:
      await browser.close()


def capture_cohort(output: Path, commit: str, tree: str) -> None:
  require_committed_source(commit, tree)
  plan = load_plan()
  output = output.resolve()
  if output.is_relative_to(REPO.resolve()) or output.exists():
    raise RuntimeError("Capture requires a fresh external output directory")
  for application in APPLICATIONS:
    source = application_source_inventory(application)
    if {key: source[key] for key in ("file_count", "sha256")} != plan["reviewed_application_sources"][application]:
      raise RuntimeError(f"Reviewed {application} source changed")
  output.mkdir()
  for application in APPLICATIONS:
    provenance = _build_provenance(application, plan, commit, tree)
    open_spa = open_task_manager_spa if application == "task-manager" else open_course_portal_spa
    with open_spa(build=False) as server:
      asyncio.run(_capture_application(application, server, plan, output, provenance))
  require_committed_source(commit, tree)


def _verified_saved_run(run: Path, expected_digest: str) -> dict:
  path = run / "source-provenance.json"
  raw = path.read_bytes()
  if hashlib.sha256(raw).hexdigest() != expected_digest:
    raise RuntimeError(f"Original run provenance differs: {run}")
  provenance = json.loads(raw)
  inventory = _inventory(run, [p for p in run.rglob("*") if p.is_file() and p != path])
  if inventory != provenance["capture_artifacts"]:
    raise RuntimeError(f"Original run artifacts differ: {run}")
  return provenance


def verify_original_package(original: Path, plan: dict, recapture: dict) -> dict[str, dict]:
  """Check the exact reviewed acquisition before reusing any run."""
  if (recapture["replacement_runs"] != ["cases/cp-sem-066/clean", "cases/cp-sem-066/seeded"]
      or recapture["screenshot_caret"] != "initial"):
    raise RuntimeError("Replacement scope or screenshot policy differs")
  if sha256_file(PLAN) != recapture["original_capture_plan_sha256"]:
    raise RuntimeError("Original capture plan differs")
  summary = original / "validation-summary.json"
  if sha256_file(summary) != recapture["original_validation_summary_sha256"]:
    raise RuntimeError("Original validation summary differs")
  result = json.loads(summary.read_bytes())
  expected_cases = {case["case_id"]: "FAIL" if case["case_id"] == "cp-sem-066" else "PASS"
                    for case in plan["cases"]}
  if result["cases"] != expected_cases or any(
    result["destination_graph_references"]["cp-sem-066"][ref["contract_side"]]["status"] != "PASS"
    for ref in plan["references"]["runs"]
  ):
    raise RuntimeError("Original validation results do not authorize fourteen retained runs")
  paths = {f"cases/{case['case_id']}/{side}" for case in plan["cases"] for side in ("clean", "seeded")}
  paths.update(f"references/{ref['reference_id']}" for ref in plan["references"]["runs"])
  actual = {p.parent.relative_to(original).as_posix() for p in original.rglob("source-provenance.json")}
  if actual != paths or set(recapture["original_runs"]) != paths:
    raise RuntimeError("Original run membership differs")
  records = {rel: _verified_saved_run(original / rel, digest)
             for rel, digest in recapture["original_runs"].items()}
  for rel, record in records.items():
    if (record["commit"], record["tree"], record["capture_plan_sha256"]) != (
      recapture["original_commit"], recapture["original_tree"], recapture["original_capture_plan_sha256"],
    ):
      raise RuntimeError(f"Original source binding differs: {rel}")
  return records


def copy_retained_runs(original: Path, output: Path, recapture: dict) -> None:
  for rel, digest in recapture["original_runs"].items():
    if rel in recapture["replacement_runs"]:
      continue
    _verified_saved_run(original / rel, digest)
    shutil.copytree(original / rel, output / rel)
    _verified_saved_run(output / rel, digest)


def _verify_original_applications(records: dict[str, dict]) -> None:
  for application in APPLICATIONS:
    root = REPO / f"extension/apps/{application}"
    source = application_source_inventory(application)
    dependencies = _directory_inventory(root / "node_modules")
    build = _directory_inventory(root / "dist")
    application_tree = _git("rev-parse", f"HEAD:extension/apps/{application}").decode().strip()
    for record in records.values():
      if record["application"] == application and (
        record["source"] != source or record["dependencies"] != dependencies
        or record["build"]["output"] != build or record["application_git_tree"] != application_tree
      ):
        raise RuntimeError(f"Original {application} source, dependency or build identity changed")


def recapture_cp_sem_066(original: Path, output: Path, commit: str, tree: str) -> None:
  require_committed_source(commit, tree)
  plan = load_plan()
  recapture = json.loads(RECAPTURE_PLAN.read_bytes())
  original, output = original.resolve(), output.resolve()
  if output.exists() or output.is_relative_to(REPO.resolve()) or output.is_relative_to(original):
    raise RuntimeError("Replacement capture requires a fresh external output outside the original package")
  if commit == recapture["original_commit"]:
    raise RuntimeError("Replacement capture requires the reviewed correction commit")
  if _git("rev-parse", f"{recapture['original_commit']}^{{tree}}").decode().strip() != recapture["original_tree"]:
    raise RuntimeError("Original committed tree differs")
  _git("merge-base", "--is-ancestor", recapture["original_commit"], commit)
  if _git("diff", "--name-only", recapture["original_commit"], commit, "--", "src", "eval", "scripts/evaluation",
          "accessgraph-dataset", "extension/tools/artifact_isolation.py", "extension/tools/validate_artifact_contracts.py",
          "extension/tools/graph_references.py"):
    raise RuntimeError("Frozen components or published evidence changed since original acquisition")
  records = verify_original_package(original, plan, recapture)
  _verify_original_applications(records)
  old = records["cases/cp-sem-066/clean"]
  provenance = _build_provenance("course-portal", plan, commit, tree)
  if (provenance["source"] != old["source"] or provenance["dependencies"] != old["dependencies"]
      or provenance["build"]["output"] != old["build"]["output"] or provenance["runtime"] != old["runtime"]):
    raise RuntimeError("Replacement build or runtime differs from the original acquisition")
  output.mkdir()
  copy_retained_runs(original, output, recapture)
  with open_course_portal_spa(build=False) as server:
    asyncio.run(_capture_application("course-portal", server, plan, output, provenance,
                                     recapture={**recapture, "browser_version": old["browser_version"]}))
  require_committed_source(commit, tree)
  with (output / "recapture-composition.json").open("x", encoding="utf-8") as handle:
    json.dump({
      "status": "captured-not-validated", "recapture_plan_sha256": sha256_file(RECAPTURE_PLAN),
      "original_package": str(original),
      "original_source": {"commit": recapture["original_commit"], "tree": recapture["original_tree"]},
      "replacement_source": {"commit": commit, "tree": tree},
      "runs": {rel: {"origin": "replacement" if rel.startswith("cases/cp-sem-066/") else "retained",
                     "provenance_sha256": sha256_file(output / rel / "source-provenance.json")}
               for rel in records},
    }, handle, indent=2)
    handle.write("\n")


def main() -> None:
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument("--capture", action="store_true", required=True)
  parser.add_argument("--commit", required=True)
  parser.add_argument("--tree", required=True)
  parser.add_argument("--output", type=Path, required=True)
  parser.add_argument("--recapture-from", type=Path,
                      help="Retain fourteen verified original runs and recapture only the cp-sem-066 pair")
  args = parser.parse_args()
  if args.recapture_from is not None:
    recapture_cp_sem_066(args.recapture_from, args.output, args.commit, args.tree)
  else:
    capture_cohort(args.output, args.commit, args.tree)


if __name__ == "__main__":
  main()
