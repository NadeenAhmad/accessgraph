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
from contextlib import contextmanager

from extension.scripts.course_portal.runner import open_course_portal_run
from extension.scripts.course_portal.spa_process import build_course_portal_app, open_course_portal_spa
from extension.scripts.task_manager.runner import open_task_manager_run, capture_task_manager_transition
from extension.scripts.task_manager.spa_process import build_task_manager_app, open_task_manager_spa
from extension.tests.course_portal.helpers import capture_transition, fill_enrollment
from extension.tools.graph_references import load_graph_reference_recipes, _capture_recipe
from scripts.benchmarks.checkout import runner as checkout
from scripts.benchmarks.checkout import spa_process as checkout_spa
from src.crawler.state.focused_run import FocusedRunRecorder


REPO = Path(__file__).resolve().parents[2]
COHORT = REPO / "extension/artifact_validation/backward-transition-v1"
PLAN = COHORT / "capture-plan.json"
RECAPTURE_PLAN = COHORT / "cp-sem-066-recapture.json"
APPLICATIONS = ("task-manager", "course-portal")
CHECKOUT_BATCH = COHORT / "checkout-review-v1"
CHECKOUT_PLAN = CHECKOUT_BATCH / "capture-plan.json"
CHECKOUT_CASES = ("co-sem-074", "co-sem-075", "co-sem-131", "co-sem-132", "co-sem-141", "co-sem-142")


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


def _application_relative(application: str) -> str:
  if application == "checkout-flow":
    return "benchmarks/local-spas/checkout-flow"
  if application not in APPLICATIONS:
    raise RuntimeError(f"Unsupported cohort application: {application}")
  return f"extension/apps/{application}"


def application_source_inventory(application: str) -> dict:
  relative = _application_relative(application)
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
  relative = _application_relative(application)
  app_root = REPO / relative
  dependencies = _directory_inventory(app_root / "node_modules")
  runtime = {
    "node": subprocess.check_output(["node", "--version"], text=True).strip(),
    "npm": subprocess.check_output(["npm.cmd" if os.name == "nt" else "npm", "--version"], text=True).strip(),
    "python": sys.version,
    "playwright": version("playwright"),
  }
  if application == "checkout-flow":
    result = checkout_spa.run_command([checkout_spa.npm_executable(), "run", "build"],
                                     cwd=app_root, timeout_seconds=120)
    if result.returncode:
      raise RuntimeError(f"Checkout build failed: {result.stdout}\n{result.stderr}")
  else:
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
    "application_git_tree": _git("rev-parse", f"HEAD:{relative}").decode().strip(),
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
  app_root = REPO / _application_relative(application)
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


def _bind_run(run_dir: Path, provenance: dict, *, plan_path: Path = PLAN, **identity) -> None:
  _verify_build(provenance)
  artifacts = _directory_inventory(run_dir)
  with (run_dir / "source-provenance.json").open("x", encoding="utf-8") as handle:
    json.dump({**provenance, **identity, "capture_plan_sha256": sha256_file(plan_path),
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


def load_checkout_plan() -> dict:
  plan = json.loads(CHECKOUT_PLAN.read_bytes())
  for relative, expected in plan["validation_inputs"].items():
    if sha256_file(COHORT / relative) != expected:
      raise RuntimeError(f"Checkout validation input digest mismatch: {relative}")
  if tuple(case["case_id"] for case in plan["cases"]) != CHECKOUT_CASES:
    raise RuntimeError("Unexpected Checkout capture membership")
  for case in plan["cases"]:
    if sha256_file(CHECKOUT_BATCH / case["contract"]) != case["contract_sha256"]:
      raise RuntimeError(f"Checkout contract digest mismatch: {case['case_id']}")
    if case["profiles"] != {"clean": checkout.CLEAN_PROFILE, "seeded": f"checkout-{case['case_id']}"}:
      raise RuntimeError("Unexpected Checkout capture profile")
  if plan["counterfactuals"] != [
    {"case_id": "co-sem-141", "id": "notebook-quantity", "edit_product": "prod-notebook-set"},
    {"case_id": "co-sem-142", "id": "mastercard", "card_number": "5555555555594242"},
  ]:
    raise RuntimeError("Unexpected Checkout counterfactual scope")
  return plan


def verify_retained_checkout_batch_inputs() -> dict[str, str]:
  """Verify the published seven-case package without rewriting its identities."""
  root = COHORT / "evidence"
  inventory = {}
  for line in (COHORT / "combined-evidence.sha256").read_text(encoding="utf-8").splitlines():
    digest, relative = line.split("  ", 1)
    if relative in inventory or sha256_file(root / relative) != digest:
      raise RuntimeError(f"Retained evidence digest mismatch: {relative}")
    inventory[relative] = digest
  if set(inventory) != {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}:
    raise RuntimeError("Retained evidence inventory differs")
  runs = {str(Path(relative).parent.as_posix()): digest for relative, digest in inventory.items()
          if relative.endswith("/source-provenance.json")}
  if len(runs) != 16:
    raise RuntimeError("Expected sixteen retained runs")
  for relative, digest in runs.items():
    _verified_saved_run(root / relative, digest)
  return runs


def checkout_manifest_preflight() -> dict:
  from extension.tools.validate_artifact_contracts import load_expected_case_ids, validate_manifest

  root = COHORT / "evidence"
  result = validate_manifest(
    CHECKOUT_BATCH / "validation-manifest.json", root,
    load_expected_case_ids(CHECKOUT_BATCH / "cohort-membership.json"),
    graph_reference_root=root / "references", graph_recipes_path=COHORT / "cp-sem-066-reference-recipes.json",
    graph_requirements_path=CHECKOUT_BATCH / "graph-validation-requirements.json",
    tracker_path=COHORT / "cohort-tracker.csv", graph_inventory_path=CHECKOUT_BATCH / "graph-inventory.json",
    checkout_tracker_path=CHECKOUT_BATCH / "checkout-tracker.csv",
  )
  if result["cases"] != {
    **{c["case_id"]: "PASS" for c in load_plan()["cases"]},
    **{cid: "INSUFFICIENT_EVIDENCE" for cid in CHECKOUT_CASES},
  } or any(ref["status"] != "PASS" for ref in result["destination_graph_references"]["cp-sem-066"].values()):
    raise RuntimeError("Combined manifest preflight did not preserve the seven retained cases and references")
  return result


async def capture_checkout_case(browser, base_url: str, case: dict, side: str, run_dir: Path,
                                *, counterfactual: dict | None = None):
  """Use the ordinary Checkout workflow helpers and focused recorder, with two extra focal paths."""
  cid = case["case_id"]
  profile = case["profiles"][side]
  edit_product = (counterfactual or {}).get("edit_product", "prod-desk-lamp")
  payment = {**checkout.VALID_PAYMENT_VALUES}
  if counterfactual:
    if side != "clean" or counterfactual["case_id"] != cid:
      raise RuntimeError("Counterfactual must be the matching clean case")
    payment["payment-card-number"] = counterfactual.get("card_number", payment["payment-card-number"])
  context = await browser.new_context(viewport=checkout.VIEWPORT)
  try:
    await context.add_init_script(checkout._profile_init_script(profile))
    page = _CaretPreservingPage(await context.new_page())
    recorder = FocusedRunRecorder(run_dir=run_dir, app_name="checkout-flow",
                                  benchmark_name="controlled-local-spas-checkout-flow",
                                  source_script="extension/scripts/backward_transition_capture.py")
    path = ["Products"]

    async def record(canonical, name, selectors, parent=None, action=None, trigger=None):
      await checkout._capture_state(page, recorder, benchmark_state_id=canonical,
                                    focused_state_name=name, action_path=list(path),
                                    key_validated_selectors=selectors, parent_focused_state_name=parent,
                                    transition_text=action, transition_trigger=trigger)

    async def click(selector, route):
      trigger = await checkout._capture_click_trigger(page, selector)
      await page.locator(selector).click()
      await page.wait_for_url(f"**{route}")
      return trigger

    await page.goto(f"{base_url}/products", wait_until="networkidle")
    if await page.evaluate(f"window[{json.dumps(checkout.CHECKOUT_PROFILE_GLOBAL)}]") != profile:
      raise RuntimeError("Checkout profile mismatch")
    await checkout._assert_products_workflow_ready(page)
    await record("CO-S001", "products", ['[data-testid="product-list"]'])
    if case["two_items"]:
      await page.locator(checkout.NOTEBOOK_SET_ADD_SELECTOR).click()
      await checkout._assert_text(page, checkout.NOTEBOOK_SET_QUANTITY_SELECTOR, "In cart: 1 item", "Notebook set quantity")
      path.append("Add Notebook set")
    trigger = await click('[data-testid="nav-cart"]', "/cart")
    path.append("Cart")
    await checkout._assert_cart_workflow_ready(page)
    await record("CO-S002", "cart", ['[data-testid="cart-list"]'], "products", "Open cart", trigger)
    trigger = await click('[data-testid="continue-to-address"]', "/checkout/address")
    path.append("Address")
    await checkout._assert_address_workflow_ready(page)
    await record("CO-S003", "address", ['[data-testid="address-form"]'], "cart", "Continue to address", trigger)
    await checkout._fill_values(page, checkout.VALID_ADDRESS_VALUES)
    trigger = await click('[data-testid="continue-to-payment"]', "/checkout/payment")
    path.append("Payment")
    await checkout._assert_payment_workflow_ready(page)
    payment_name = "payment-populated" if cid == "co-sem-142" else "payment"
    if cid == "co-sem-142":
      await checkout._fill_values(page, payment)
      path.append("Fill synthetic payment form")
    await record("CO-S004", payment_name, ['[data-testid="payment-card-number"]', '[data-testid="continue-to-review"]'],
                 "address", "Submit shipping address" + ("; fill synthetic payment form" if cid == "co-sem-142" else ""), trigger)
    if cid != "co-sem-142":
      await checkout._fill_values(page, payment)
    for testid, value in payment.items():
      if await page.get_by_test_id(testid).input_value() != value:
        raise RuntimeError(f"Synthetic payment fixture mismatch: {testid}")
    trigger = await click('[data-testid="continue-to-review"]', "/checkout/review")
    path.append("Review")
    await checkout._assert_review_workflow_ready(page)
    if case["two_items"]:
      await checkout._assert_two_item_review_ready(page)
    expected_brand = "Mastercard" if (cid == "co-sem-142" and (side == "seeded" or counterfactual)) else "Visa"
    # The card name in this heading is a co-sem-142 feature only; other profiles keep the ordinary "Payment method".
    expected_heading = f"Payment method: {expected_brand}" if cid == "co-sem-142" else "Payment method"
    await checkout._assert_text(page, '#review-payment-heading', expected_heading, "Payment heading")
    await checkout._assert_text(page, '[data-testid="review-payment-card"]', "Card ending in 4242", "Masked payment")
    await record("CO-S005", "review", ['[data-testid="review-order-summary"]', '[data-testid="review-payment-summary"]'],
                 payment_name, "Submit payment details", trigger)
    if cid == "co-sem-141":
      for product in ("prod-desk-lamp", "prod-notebook-set"):
        await checkout._assert_text(page, f'[data-testid="review-order-quantity-value-{product}"]', "1", "Equal initial quantities")
      selector = f'[data-testid="review-edit-quantity-{edit_product}"]'
      trigger = await checkout._capture_click_trigger(page, selector)
      product_name = "Desk lamp" if edit_product == "prod-desk-lamp" else "Notebook set"
      if trigger["accessible_name"] != f"Edit {product_name} quantity":
        raise RuntimeError("Incorrect contextual Edit trigger")
      await page.locator(selector).click()
      heading = "Notebook set" if side == "seeded" else product_name
      await checkout._assert_text(page, '[data-testid="review-quantity-editor-heading"]', f"Edit {heading} quantity", "Quantity editor heading")
      path.append(f"Edit {product_name} quantity")
      await record("CO-S005", "review-quantity-editor", ['[data-testid="review-quantity-editor"]'],
                   "review", f"Activate Edit {product_name} quantity", trigger)
      editor = page.get_by_test_id("review-quantity-editor")
      await editor.get_by_role("button", name="Increase quantity").click()
      await editor.get_by_role("button", name="Cancel").click()
      await checkout._assert_text(page, f'[data-testid="review-order-quantity-value-{edit_product}"]', "1", "Cancel preserves quantity")
      await page.locator(selector).click()
      await editor.get_by_role("button", name="Increase quantity").click()
      await editor.get_by_role("button", name="Save").click()
      await checkout._assert_text(page, f'[data-testid="review-order-quantity-value-{edit_product}"]', "2", "Save updates actual product")
      other = "prod-notebook-set" if edit_product == "prod-desk-lamp" else "prod-desk-lamp"
      await checkout._assert_text(page, f'[data-testid="review-order-quantity-value-{other}"]', "1", "Other product unchanged")
      await checkout._assert_text(page, '[data-testid="cart-summary-total"]', "$87.00" if edit_product == "prod-desk-lamp" else "$73.00", "Updated total")
    recorder.write_run_artifacts()
    return {"screenshot_caret": "initial", "profile_observed": profile}
  finally:
    await context.close()


@contextmanager
def _checkout_preview():
  port = checkout_spa.find_free_port()
  server = checkout_spa.start_vite_preview(port=port)
  try:
    url = f"http://127.0.0.1:{port}"
    checkout_spa.wait_for_url(url, timeout_seconds=30)
    yield url
  finally:
    checkout_spa.stop_process(server)


def _verify_checkout_run(run: Path, case: dict, *, counterfactual: dict | None = None) -> None:
  metadata = json.loads((run / "run_metadata.json").read_bytes())
  observed = [(s["state_id"], s["focused_state_name"], s["route"], s["benchmark_state_id"])
              for s in metadata["states"]]
  expected = [(s["clean_state"], s["label"], s["expected_route"], s["expected_canonical_state"])
              for s in case["state_sequence"]]
  if observed != expected:
    raise RuntimeError(f"Recorded Checkout state identities differ: {run}")
  edges = json.loads((run / "transitions.json").read_bytes())
  if [(e["from"], e["to"]) for e in edges] != [(a[0], b[0]) for a, b in zip(expected, expected[1:])]:
    raise RuntimeError(f"Recorded Checkout path differs: {run}")
  if case["case_id"] == "co-sem-142":
    source = run / "states/state_0003"
    destination = run / "states/state_0004"
    number = (counterfactual or {}).get("card_number", checkout.VALID_PAYMENT_VALUES["payment-card-number"])
    context = json.loads((source / "accessibility_context.json").read_bytes())
    if not any(control.get("name") == "cardNumber" and control.get("current_value") == number
               for control in context["form_controls"]) or number not in (source / "dom.html").read_text(encoding="utf-8"):
      raise RuntimeError("Populated synthetic payment source not preserved")
    if any(number in (destination / name).read_text(encoding="utf-8")
           for name in ("dom.html", "aria_snapshot.json", "accessibility_context.json")):
      raise RuntimeError("Full synthetic card number exposed in Review artifacts")


async def _capture_checkout_batch(base_url, plan, output, provenance):
  from playwright.async_api import async_playwright

  async with async_playwright() as manager:
    browser = await manager.chromium.launch(headless=True)
    try:
      provenance = {**provenance, "browser_version": browser.version}
      for case in plan["cases"]:
        for side in ("clean", "seeded"):
          _verify_build(provenance)
          run = output / "cases" / case["case_id"] / side
          if run.exists():
            raise RuntimeError(f"Capture output already exists: {run}")
          observed = await capture_checkout_case(browser, base_url, case, side, run)
          _verify_checkout_run(run, case)
          _bind_run(run, provenance, plan_path=CHECKOUT_PLAN, case_id=case["case_id"],
                    side=side, profile=case["profiles"][side], contract_sha256=case["contract_sha256"], **observed)
      for control in plan["counterfactuals"]:
        case = next(c for c in plan["cases"] if c["case_id"] == control["case_id"])
        _verify_build(provenance)
        run = output / "counterfactuals" / control["id"]
        if run.exists():
          raise RuntimeError(f"Capture output already exists: {run}")
        observed = await capture_checkout_case(browser, base_url, case, "clean", run, counterfactual=control)
        _verify_checkout_run(run, case, counterfactual=control)
        from extension.tools.artifact_isolation import compare_dom, _normalise_ax
        focal = case["focal_states"][0]
        seeded = output / "cases" / case["case_id"] / "seeded" / "states" / focal
        other = run / "states" / focal
        differences, _, errors = compare_dom((seeded / "dom.html").read_text(encoding="utf-8"),
                                              (other / "dom.html").read_text(encoding="utf-8"))
        if errors or differences or _normalise_ax(json.loads((seeded / "aria_snapshot.json").read_bytes())["raw"]) != _normalise_ax(json.loads((other / "aria_snapshot.json").read_bytes())["raw"]):
          raise RuntimeError(f"Counterfactual destination differs: {control['id']}")
        _bind_run(run, provenance, plan_path=CHECKOUT_PLAN, case_id=case["case_id"],
                  profile=case["profiles"]["clean"], counterfactual=control, **observed)
    finally:
      await browser.close()


def capture_checkout_batch(output: Path, commit: str, tree: str) -> None:
  require_committed_source(commit, tree)
  plan = load_checkout_plan()
  output = output.resolve()
  if output.exists() or output.is_relative_to(REPO.resolve()):
    raise RuntimeError("Capture requires a fresh external output directory")
  retained = verify_retained_checkout_batch_inputs()
  checkout_manifest_preflight()
  provenance = _build_provenance("checkout-flow", plan, commit, tree)
  output.mkdir()
  # Carry only original runs, not old reports that would misrepresent this batch.
  for relative, digest in retained.items():
    shutil.copytree(COHORT / "evidence" / relative, output / relative)
    _verified_saved_run(output / relative, digest)
  with _checkout_preview() as url:
    asyncio.run(_capture_checkout_batch(url, plan, output, provenance))
  require_committed_source(commit, tree)
  new_runs = {f"cases/{case['case_id']}/{side}" for case in plan["cases"] for side in ("clean", "seeded")}
  new_runs.update(f"counterfactuals/{control['id']}" for control in plan["counterfactuals"])
  actual = {p.parent.relative_to(output).as_posix() for p in output.rglob("source-provenance.json")}
  if actual != set(retained) | new_runs:
    raise RuntimeError("Combined Checkout run inventory differs")
  new_digests = {relative: sha256_file(output / relative / "source-provenance.json") for relative in sorted(new_runs)}
  for relative, digest in {**retained, **new_digests}.items():
    _verified_saved_run(output / relative, digest)
  composition = {"status": "captured-not-validated", "retained_runs": retained,
                 "checkout_runs": new_digests,
                 "checkout_source": {"commit": commit, "tree": tree},
                 "checkout_capture_plan_sha256": sha256_file(CHECKOUT_PLAN)}
  with (output / "checkout-composition.json").open("x", encoding="utf-8") as handle:
    json.dump(composition, handle, indent=2)
    handle.write("\n")


def main() -> None:
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument("--capture", action="store_true", required=True)
  parser.add_argument("--commit", required=True)
  parser.add_argument("--tree", required=True)
  parser.add_argument("--output", type=Path, required=True)
  parser.add_argument("--recapture-from", type=Path,
                      help="Retain fourteen verified original runs and recapture only the cp-sem-066 pair")
  parser.add_argument("--checkout-review", action="store_true", help="Retain the sixteen prior runs; acquire the twelve Checkout runs and two clean controls")
  args = parser.parse_args()
  if args.checkout_review and args.recapture_from is not None:
    parser.error("--checkout-review and --recapture-from are mutually exclusive")
  if args.checkout_review:
    capture_checkout_batch(args.output, args.commit, args.tree)
  elif args.recapture_from is not None:
    recapture_cp_sem_066(args.recapture_from, args.output, args.commit, args.tree)
  else:
    capture_cohort(args.output, args.commit, args.tree)


if __name__ == "__main__":
  main()
