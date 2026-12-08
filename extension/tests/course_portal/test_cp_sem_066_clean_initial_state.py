from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from extension.scripts.course_portal.runner import (
  COURSE_CLEAN_PROFILE,
  CoursePortalRunnerError,
  open_course_portal_run,
)
from extension.tests.course_portal.helpers import (
  capture_transition,
  course_browser,
  course_spa,
  fill_enrollment,
  run_async,
)
from extension.tools.artifact_isolation import (
  DestinationReference,
  Status,
  contract_from_dict,
  validate_case,
)
from extension.tools.graph_references import (
  _capture_recipe,
  load_graph_reference_recipes,
  validate_graph_reference,
)
from extension.tools.transformed_references import tree_sha256


CASE = "cp-sem-066"
PROFILE = "course-portal-cp-sem-066"
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
PACKAGE = REPOSITORY_ROOT / "extension" / "artifact_validation"
RECIPES = PACKAGE / "cp-sem-066-initialized-reference-recipes-v2.json"
CONTRACT = PACKAGE / "contracts" / "batch-c-group-4-review-pending" / f"{CASE}.json"
PACKET = PACKAGE / "cp-sem-066-initialized-reference-review-pending.json"
V2_RECORD = PACKAGE / "cp-sem-066-frozen-source-reference-review-pending-v2.json"
V2_TECHNICAL = PACKAGE / "cp-sem-066-frozen-source-reference-technical-approval-v2.json"
V2_AUTHORIZATION = PACKAGE / "cp-sem-066-frozen-source-reference-human-approval-v2.json"
V2_ACTIVATION_RESULTS = (
  PACKAGE / "cp-sem-066-frozen-source-reference-activation-results-v2.json")
V2_ACTIVATION_RESULTS_SHA256 = "9a5fdb69d72894a82290e0d49a15bcb0133ad5e11b28be475df82f9781c57e81"
EVIDENCE = PACKAGE / "review-evidence" / CASE
INITIAL_STATE = {"route": "/enroll", "enroll": {"detailsSaved": True}}
EXPECTED_FIELDS = {
  "enroll-full-name": "Maya Ortiz",
  "enroll-email": "maya.ortiz@example.com",
  "enroll-student-id": "20261234",
}


def _sha256(path: Path) -> str:
  return hashlib.sha256(path.read_bytes()).hexdigest()


def test_cp_sem_066_review_packet_is_pinned_and_not_activated() -> None:
  packet = json.loads(PACKET.read_text(encoding="utf-8"))
  assert packet["review_status"] == "pending-independent-review"
  assert packet["formal_authorization_established"] is False
  assert packet["production_activation"] is False
  assert packet["production_policy"] == {
    "case_status": "INSUFFICIENT_EVIDENCE",
    "active_contract_changed": False,
    "active_manifest_changed": False,
    "approval_record_created": False,
    "expected_aggregate": {"PASS": 118, "FAIL": 0, "INSUFFICIENT_EVIDENCE": 3},
  }

  for key in ("natural_clean_provenance", "initialized_clean_reference"):
    item = packet[key]
    assert tree_sha256(REPOSITORY_ROOT / item["path"]) == item["tree_sha256"]
  for item in packet["ordinary_observations"].values():
    assert tree_sha256(REPOSITORY_ROOT / item["path"]) == item["tree_sha256"]
  for item in packet["source_files"]:
    assert _sha256(REPOSITORY_ROOT / item["path"]) == item["sha256"]
  assert _sha256(REPOSITORY_ROOT / packet["recipe"]["path"]) == packet["recipe"]["sha256"]
  comparison = packet["mechanical_comparison"]
  assert _sha256(REPOSITORY_ROOT / comparison["path"]) == comparison["sha256"]


def test_cp_sem_066_v2_reference_has_completed_post_activation_validation() -> None:
  record = json.loads(V2_RECORD.read_text(encoding="utf-8"))
  technical = json.loads(V2_TECHNICAL.read_text(encoding="utf-8"))
  activation = json.loads(V2_ACTIVATION_RESULTS.read_text(encoding="utf-8"))
  policy = json.loads((PACKAGE / "implemented-current-policy-status.json").read_text(
    encoding="utf-8"))
  assert policy["implemented_case_count"] == 286
  assert policy["status_counts"] == {
    "PASS": 284,
    "FAIL": 0,
    "INSUFFICIENT_EVIDENCE": 2,
    "UNCONTRACTED": 0,
  }
  assert CASE not in policy["insufficient_evidence"]

  approval_path = V2_AUTHORIZATION
  approval = json.loads(approval_path.read_text(encoding="utf-8"))
  assert approval["review_status"] == "human-approved"
  assert approval["explicit_decision"] == "approve"
  assert approval["decision"]["case_id"] == CASE
  assert approval["decision"]["decision"] == "approved"
  assert technical["decision"] == "approved-with-documented-limitations"
  assert approval["technical_review"]["evidence_packet_sha256"] == _sha256(V2_TECHNICAL)
  assert approval["reference_set"]["id"] == record["proposed_reference_set_id"]
  assert {item["reference_id"]: item["tree_sha256"] for item in approval["references"]} == {
    item["reference_id"]: item["tree_sha256"] for item in record["references"]
  }
  assert _sha256(V2_ACTIVATION_RESULTS) == V2_ACTIVATION_RESULTS_SHA256
  assert activation["case_id"] == CASE
  assert activation["activation"]["commit"] == (
    "9f38a071c8ccfb5e8ce6f7db6274e012716ad7ef")
  assert activation["activation"]["tree"] == (
    "c28476dd66ce846cd7e53e2818fc3d350a67c6ad")
  assert activation["activated_case"]["status"] == "PASS"
  cohort = activation["post_activation_validation"]["cohort_result"]
  assert cohort["status_counts"] == {
    "PASS": 119, "FAIL": 0, "INSUFFICIENT_EVIDENCE": 2, "NOT_APPLICABLE": 0,
  }
  assert cohort["insufficient_evidence_cases"] == ["fp-sem-029", "fp-sem-063"]
  status = policy["initialized_reference_review"]
  assert status["review_status"] == (
    "v2-active-validation-complete-with-documented-limitations")
  assert status["last_validated_reference_version"] == "frozen-source-v2"
  assert status["active_reference_version"] == "frozen-source-v2"
  assert status["post_activation_validation_status"] == (
    "complete-with-documented-limitations")
  assert status["validated_active_cases"] == ["cp-sem-066", "fp-sem-061"]
  assert status["prospectively_validated_active_cases"] == []
  assert status["cases"][CASE]["activation_results"] == V2_ACTIVATION_RESULTS.name
  assert status["cases"][CASE]["expected_activation_results"] == V2_ACTIVATION_RESULTS.name


def test_course_clean_initial_state_resolver_is_strict() -> None:
  module = (
    REPOSITORY_ROOT
    / "extension/apps/course-portal/src/validation/cleanInitialState.js"
  ).resolve().as_uri()
  script = f"""
    import assert from 'node:assert/strict';
    import {{ resolveCourseCleanInitialState }} from {json.dumps(module)};
    const clean = 'course-portal-clean';
    const valid = {{route:'/enroll', enroll:{{detailsSaved:true}}}};
    assert.deepEqual(resolveCourseCleanInitialState(clean, valid), valid);
    assert.equal(resolveCourseCleanInitialState(clean, null), null);
    for (const value of [
      [],
      {{route:'/catalog', enroll:{{detailsSaved:true}}}},
      {{route:'/enroll', enroll:{{detailsSaved:false}}}},
      {{route:'/enroll', enroll:{{detailsSaved:'true'}}}},
      {{route:'/enroll', enroll:{{detailsSaved:true, step:1}}}},
      {{route:'/enroll', enroll:{{detailsSaved:true}}, fields:{{fullName:'unsafe'}}}},
    ]) assert.throws(() => resolveCourseCleanInitialState(clean, value));
    assert.throws(() => resolveCourseCleanInitialState('course-portal-cp-sem-066', valid));
  """
  completed = subprocess.run(
    ["node", "--input-type=module", "--eval", script],
    cwd=REPOSITORY_ROOT,
    check=False,
    capture_output=True,
    text=True,
  )
  assert completed.returncode == 0, completed.stderr


def test_course_initialized_saved_details_are_rendered_without_leaking(
  course_spa, course_browser,
) -> None:
  async def exercise() -> None:
    _, browser = course_browser
    async with open_course_portal_run(
      browser,
      base_url=course_spa.base_url,
      profile=COURSE_CLEAN_PROFILE,
      target_state="catalog",
      initial_state=INITIAL_STATE,
    ) as run:
      await run.page.locator('nav[aria-label="Main"] a[href="/enroll"]').click()
      await run.page.wait_for_url("**/enroll")
      assert await run.page.locator("#enroll-step-heading").inner_text() == (
        "Step 1 of 2: Your details")
      assert await run.page.get_by_test_id("enroll-status").inner_text() == "Details saved."
      await fill_enrollment(run.page)
      for testid, value in EXPECTED_FIELDS.items():
        assert await run.page.get_by_test_id(testid).input_value() == value
      assert await run.page.get_by_test_id("enroll-code-of-conduct").is_checked()
      assert await run.page.get_by_test_id("enroll-status").inner_text() == "Details saved."
      assert run.requested_initial_state == INITIAL_STATE
      assert run.normalized_initial_state == INITIAL_STATE

    async with open_course_portal_run(
      browser,
      base_url=course_spa.base_url,
      profile=COURSE_CLEAN_PROFILE,
      target_state="enroll",
    ) as clean_run:
      assert await clean_run.page.get_by_test_id("enroll-status").inner_text() == ""
      await fill_enrollment(clean_run.page)
      await clean_run.page.get_by_test_id("enroll-submit").click()
      assert await clean_run.page.locator("#enroll-step-heading").inner_text() == (
        "Step 2 of 2: Course choice")
      assert await clean_run.page.get_by_test_id("enroll-status").inner_text() == (
        "Details saved.")
      assert clean_run.requested_initial_state is None
      assert clean_run.normalized_initial_state is None

    with pytest.raises(CoursePortalRunnerError, match="requires the course-portal-clean profile"):
      async with open_course_portal_run(
        browser,
        base_url=course_spa.base_url,
        profile=PROFILE,
        target_state="catalog",
        initial_state=INITIAL_STATE,
      ):
        pass

  run_async(course_browser, exercise())


async def _settle_saved(page) -> None:
  await page.get_by_test_id("enroll-status").filter(has_text="Details saved.").wait_for()


def _replace_once(path: Path, old: str, new: str) -> None:
  content = path.read_text(encoding="utf-8")
  assert content.count(old) == 1
  path.write_text(content.replace(old, new), encoding="utf-8")


def test_cp_sem_066_initialized_reference_matches_only_the_seeded_destination(
  course_spa, course_browser, tmp_path: Path,
) -> None:
  recipes = load_graph_reference_recipes(RECIPES)
  assert set(recipes) == {
    "course-cp-sem-066-natural-step2",
    "course-cp-sem-066-initialized-step1-saved",
  }
  references_root = tmp_path / "references"
  observed_root = tmp_path / "observed"

  async def acquire_all() -> None:
    _, browser = course_browser
    for recipe in recipes.values():
      await _capture_recipe(browser, course_spa.base_url, references_root, recipe)
    for label, profile in (("clean", COURSE_CLEAN_PROFILE), ("seeded", PROFILE)):
      async with open_course_portal_run(
        browser, base_url=course_spa.base_url, profile=profile, target_state="enroll",
      ) as run:
        await fill_enrollment(run.page)
        await capture_transition(
          run.page,
          observed_root / label,
          source_name="source",
          source_selectors=['[data-testid="enroll-submit"]'],
          trigger_testid="enroll-submit",
          action_text="activate Save and continue",
          destination_name="result",
          wait_for=lambda: _settle_saved(run.page),
        )
        if label == "seeded":
          assert await run.page.locator('[style=""]').count() == 0

  run_async(course_browser, acquire_all())

  contract_data = json.loads(CONTRACT.read_text(encoding="utf-8"))
  contract = contract_from_dict(contract_data)
  for reference_id in recipes:
    result = validate_graph_reference(
      recipes,
      reference_id,
      references_root,
      contract,
      contract_data,
      require_contract_declaration=False,
    )
    assert result["status"] == Status.PASS.value, result

  destination_references = {
    "clean": DestinationReference(
      references_root / "course-cp-sem-066-natural-step2", "enroll-natural-step2"),
    "seeded": DestinationReference(
      references_root / "course-cp-sem-066-initialized-step1-saved",
      "enroll-initialized-saved-details",
    ),
  }
  result = validate_case(
    observed_root / "clean",
    observed_root / "seeded",
    contract,
    destination_references,
  )
  assert result["overall_status"] == Status.PASS.value, result
  comparison = result["destination_isolation"]["reference_comparison"]
  for side in ("clean", "seeded"):
    assert comparison[side]["dom"]["status"] == Status.PASS.value
    assert comparison[side]["ax"]["status"] == Status.PASS.value

  initialized = references_root / "course-cp-sem-066-initialized-step1-saved"
  adversarial = []
  for name in ("wrong-status", "wrong-step", "wrong-field", "extra-dom", "ax-mismatch"):
    copied = tmp_path / name / initialized.name
    shutil.copytree(initialized, copied)
    adversarial.append((name, copied))
  _replace_once(
    adversarial[0][1] / "states/state_0001/dom.html",
    "Details saved.",
    "Details not saved.",
  )
  _replace_once(
    adversarial[1][1] / "states/state_0001/dom.html",
    "Step 1 of 2: Your details",
    "Step 2 of 2: Course choice",
  )
  _replace_once(
    adversarial[2][1] / "states/state_0001/dom.html",
    'value="Maya Ortiz"',
    'value="Other Person"',
  )
  _replace_once(
    adversarial[3][1] / "states/state_0001/dom.html",
    '<form aria-label="Enrollment details"',
    '<p>Unexpected content</p><form aria-label="Enrollment details"',
  )
  _replace_once(
    adversarial[4][1] / "states/state_0001/aria_snapshot.json",
    "Details saved.",
    "Details not saved.",
  )
  for name, copied in adversarial:
    bad = dict(destination_references)
    bad["seeded"] = DestinationReference(copied, "enroll-initialized-saved-details")
    rejected = validate_case(
      observed_root / "clean", observed_root / "seeded", contract, bad)
    assert rejected["overall_status"] == Status.FAIL.value, (name, rejected)

  bad_root = tmp_path / "wrong-provenance"
  copied = bad_root / initialized.name
  shutil.copytree(initialized, copied)
  capture_path = copied / "reference_capture.json"
  capture = json.loads(capture_path.read_text(encoding="utf-8"))
  capture["clean_state_initialization"]["normalized"]["enroll"]["detailsSaved"] = False
  capture_path.write_text(json.dumps(capture), encoding="utf-8")
  rejected = validate_graph_reference(
    recipes,
    initialized.name,
    bad_root,
    contract,
    contract_data,
    require_contract_declaration=False,
  )
  assert rejected["status"] == Status.FAIL.value

  missing_root = tmp_path / "missing-mutation-disabled"
  copied = missing_root / initialized.name
  shutil.copytree(initialized, copied)
  capture_path = copied / "reference_capture.json"
  capture = json.loads(capture_path.read_text(encoding="utf-8"))
  capture.pop("seeded_mutations_activated")
  capture_path.write_text(json.dumps(capture), encoding="utf-8")
  rejected = validate_graph_reference(
    recipes,
    initialized.name,
    missing_root,
    contract,
    contract_data,
    require_contract_declaration=False,
  )
  assert rejected["status"] == Status.INSUFFICIENT_EVIDENCE.value
