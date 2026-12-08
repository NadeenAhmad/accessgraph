"""cp-sem-077: birth year declares payment-card expiration-year purpose."""
from __future__ import annotations

import csv
from copy import deepcopy
import hashlib
import json
from pathlib import Path

from extension.tests.course_portal.helpers import (
  CLEAN,
  REGISTRY,
  build_candidates,
  capture,
  check_single_fault,
  course_browser,
  course_spa,
  open_course_portal_run,
  registry_variant,
  resolve_profile,
  run_async,
  score,
)
from extension.tools.artifact_isolation import contract_from_dict, validate_case
from extension.tools.validate_artifact_contracts import (
  load_expected_case_ids,
  validate_manifest,
)
from src.analysis.evaluation.seeded_scorer import (
  SeededScorerOptions,
  score_seeded_experiment,
)

CASE = "cp-sem-077"
PROFILE = "course-portal-cp-sem-077"
SIBLING_PROFILE = "course-portal-cp-sem-054"
TARGET = '[data-testid="enroll-birth-year"]'
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
CONTRACT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/contracts/course-review-pending/cp-sem-077.json"
)
COHORT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/cohorts/course-cp-sem-077-review-pending.json"
)
MANIFEST_PATH = (
  REPOSITORY_ROOT / "extension/artifact_validation/course-cp-sem-077-manifest.json"
)


def _target_candidate(candidates: list[dict]) -> dict:
  matches = [
    candidate
    for candidate in candidates
    if candidate["evidence"]["primary"]["form_control"].get("id")
    == "birth-year"
  ]
  assert len(matches) == 1
  return matches[0]


def _purpose_context(candidate: dict) -> dict:
  return candidate["evidence"]["supporting"][
    "autocomplete_purpose_context_v1"
  ]


def _group_context(candidate: dict) -> dict:
  return _purpose_context(candidate)["field_purpose_evidence"][
    "containing_form_group"
  ]


def _score_mutated_candidates(
  run_dir: Path,
  scratch: Path,
  label: str,
  mutate,
) -> tuple[int, int]:
  records = deepcopy(build_candidates(run_dir, "autocomplete-purpose-mismatch"))
  mutate(_target_candidate(records))
  candidate_path = scratch / f"{label}-candidates.jsonl"
  candidate_path.write_text(
    "".join(json.dumps(record, sort_keys=True) + "\n" for record in records),
    encoding="utf-8",
  )
  result = score_seeded_experiment(
    SeededScorerOptions(
      run_dir=run_dir,
      config_id=PROFILE,
      registry_path=REGISTRY,
      candidates_path=candidate_path,
      score_run_id=f"{CASE}-{label}",
    )
  )
  counts = result.summary["counts"]
  return counts["recovered_seeds"], counts["matched_candidates"]


def _score_mutated_run(
  run_dir: Path,
  scratch: Path,
  label: str,
  mutate,
) -> tuple[int, int]:
  """Score a copied run after changing only its route or state identity."""
  import shutil

  copied_run = scratch / f"{label}-run"
  shutil.copytree(run_dir, copied_run)
  state_dirs = sorted(copied_run.glob("states/state_*"))
  assert len(state_dirs) == 1
  metadata_path = state_dirs[0] / "metadata.json"
  context_path = state_dirs[0] / "accessibility_context.json"
  metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
  context = json.loads(context_path.read_text(encoding="utf-8"))
  mutate(metadata, context)
  metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
  context_path.write_text(json.dumps(context), encoding="utf-8")
  result = score_seeded_experiment(
    SeededScorerOptions(
      run_dir=copied_run,
      config_id=PROFILE,
      registry_path=REGISTRY,
      score_run_id=f"{CASE}-{label}",
    )
  )
  counts = result.summary["counts"]
  return counts["recovered_seeds"], counts["matched_candidates"]


def _payment_fixture_element(
  element_id: str,
  *,
  tag: str,
  selector: str,
  text: str,
  raw_html: str,
  role: str | None = None,
  x: int = 20,
  y: int = 20,
) -> dict:
  return {
    "element_id": element_id,
    "kind": tag,
    "tag": tag,
    "role": role,
    "selector": selector,
    "xpath": f"/html[1]/body[1]/{tag}[1]",
    "text": text,
    "accessible_name": text,
    "aria_label": None,
    "aria_labelledby": None,
    "aria_describedby": None,
    "title": None,
    "visible": True,
    "bounding_box": {"x": x, "y": y, "width": 120, "height": 32},
    "computed_style": {
      "display": "block",
      "color": "rgb(0, 0, 0)",
      "background_color": "rgb(255, 255, 255)",
    },
    "structure": {
      "nearest_heading": {
        "element_id": "e_payment_heading",
        "tag": "h1",
        "text": "Payment details",
        "selector": "h1#payment-details-heading",
      },
    },
    "context": {
      "nearby_text": "Payment details Card expiration",
      "parent_text": (
        "Payment details Card expiration Expiration month Expiration year"
      ),
      "section_heading": "Payment details",
    },
    "raw_html": raw_html,
  }


def _write_payment_fixture_run(run_dir: Path) -> Path:
  fieldset_html = (
    '<fieldset id="card-expiration" data-testid="card-expiration">'
    '<legend id="card-expiration-legend">'
    'Card expiration</legend><label for="card-expiration-month">'
    'Expiration month</label><input id="card-expiration-month" '
    'data-testid="card-expiration-month" type="number" '
    'name="cardExpirationMonth" autocomplete="cc-exp-month">'
    '<label for="card-expiration-year">Expiration year</label>'
    '<input id="card-expiration-year" data-testid="card-expiration-year" '
    'type="number" name="cardExpirationYear" autocomplete="cc-exp-year">'
    '</fieldset>'
  )
  form_html = (
    '<form id="payment-details" data-testid="payment-details" '
    f'aria-label="Payment details">{fieldset_html}</form>'
  )
  payment_html = (
    '<main><h1 id="payment-details-heading">Payment details</h1>'
    f'{form_html}</main>'
  )
  form = _payment_fixture_element(
    "e_payment_form",
    tag="form",
    selector="form#payment-details",
    text=(
      "Payment details Card expiration Expiration month Expiration year"
    ),
    raw_html=form_html,
  )
  form["xpath"] = "/html[1]/body[1]/main[1]/form[1]"
  form["accessible_name"] = "Payment details"
  form["data_testid"] = "payment-details"
  parent_form = {
    "element_id": form["element_id"],
    "selector": form["selector"],
    "accessible_name": form["accessible_name"],
    "data_testid": form["data_testid"],
  }
  heading = _payment_fixture_element(
    "e_payment_heading",
    tag="h1",
    selector="h1#payment-details-heading",
    text="Payment details",
    raw_html='<h1 id="payment-details-heading">Payment details</h1>',
  )
  heading["xpath"] = "/html[1]/body[1]/main[1]/h1[1]"
  legend = _payment_fixture_element(
    "e_card_expiration_legend",
    tag="legend",
    selector="legend#card-expiration-legend",
    text="Card expiration",
    raw_html=(
      '<legend id="card-expiration-legend">Card expiration</legend>'
    ),
    y=60,
  )
  legend["xpath"] = (
    "/html[1]/body[1]/main[1]/form[1]/fieldset[1]/legend[1]"
  )
  legend["reference_type"] = "legend"
  month_label = _payment_fixture_element(
    "e_card_expiration_month_label",
    tag="label",
    selector='label[for="card-expiration-month"]',
    text="Expiration month",
    raw_html=(
      '<label for="card-expiration-month">Expiration month</label>'
    ),
    x=20,
    y=100,
  )
  month_label["xpath"] = (
    "/html[1]/body[1]/main[1]/form[1]/fieldset[1]/label[1]"
  )
  month_label.update(
    reference_type="label-for",
    text_segments=["Expiration month"],
  )
  year_label = _payment_fixture_element(
    "e_card_expiration_year_label",
    tag="label",
    selector='label[for="card-expiration-year"]',
    text="Expiration year",
    raw_html='<label for="card-expiration-year">Expiration year</label>',
    x=180,
    y=100,
  )
  year_label["xpath"] = (
    "/html[1]/body[1]/main[1]/form[1]/fieldset[1]/label[2]"
  )
  year_label.update(
    reference_type="label-for",
    text_segments=["Expiration year"],
  )

  def control(
    element_id: str,
    *,
    control_id: str,
    name: str,
    label: str,
    autocomplete: str,
    x: int,
  ) -> dict:
    item = _payment_fixture_element(
      element_id,
      tag="input",
      role="spinbutton",
      selector=f"input#{control_id}",
      text="",
      raw_html=(
        f'<input id="{control_id}" data-testid="{control_id}" '
        f'type="number" name="{name}" autocomplete="{autocomplete}">'
      ),
      x=x,
      y=130,
    )
    item.update({
      "kind": "form_control",
      "type": "number",
      "name": name,
      "id": control_id,
      "data_testid": control_id,
      "accessible_name": label,
      "label": label,
      "autocomplete": autocomplete,
      "required": False,
      "disabled": False,
      "readonly": False,
      "invalid": False,
      "native_validity": {"valid": True},
      "has_value": False,
      "checked": False,
      "parent_form": parent_form,
    })
    item["xpath"] = (
      "/html[1]/body[1]/main[1]/form[1]/fieldset[1]/input[1]"
      if control_id == "card-expiration-month"
      else "/html[1]/body[1]/main[1]/form[1]/fieldset[1]/input[2]"
    )
    return item

  month = control(
    "e_card_expiration_month",
    control_id="card-expiration-month",
    name="cardExpirationMonth",
    label="Expiration month",
    autocomplete="cc-exp-month",
    x=20,
  )
  year = control(
    "e_card_expiration_year",
    control_id="card-expiration-year",
    name="cardExpirationYear",
    label="Expiration year",
    autocomplete="cc-exp-year",
    x=180,
  )

  def member(item: dict) -> dict:
    return {
      key: item.get(key)
      for key in (
        "element_id", "selector", "xpath", "tag", "role", "type",
        "name", "id", "data_testid", "accessible_name", "label",
        "disabled", "checked",
      )
    }

  naming_source = {
    "type": "legend",
    "element_id": legend["element_id"],
    "selector": legend["selector"],
    "xpath": legend["xpath"],
    "tag": legend["tag"],
    "role": legend["role"],
    "text": legend["text"],
    "data_testid": None,
  }
  group = _payment_fixture_element(
    "e_card_expiration_group",
    tag="fieldset",
    role="group",
    selector="fieldset#card-expiration",
    text="Card expiration Expiration month Expiration year",
    raw_html=fieldset_html,
    y=50,
  )
  group["xpath"] = "/html[1]/body[1]/main[1]/form[1]/fieldset[1]"
  group.update({
    "kind": "form_group",
    "accessible_name": "Card expiration",
    "data_testid": "card-expiration",
    "description": None,
    "naming_source": naming_source,
    "legend": {key: value for key, value in naming_source.items() if key != "type"},
    "parent_form": parent_form,
    "members": [member(month), member(year)],
    "member_coverage": {
      "total_count": 2,
      "included_count": 2,
      "truncated": False,
      "limit": 50,
    },
    "structure": {
      "nearest_heading": {
        "element_id": heading["element_id"],
        "tag": heading["tag"],
        "text": heading["text"],
        "selector": heading["selector"],
      },
      "parent_form": parent_form,
    },
  })
  relationships = [
    {
      "type": "labels",
      "from_element_id": legend["element_id"],
      "to_element_id": group["element_id"],
      "method": "legend",
    },
    {
      "type": "labels",
      "from_element_id": month_label["element_id"],
      "to_element_id": month["element_id"],
      "method": "for",
    },
    {
      "type": "labels",
      "from_element_id": year_label["element_id"],
      "to_element_id": year["element_id"],
      "method": "for",
    },
    *[
      {
        "type": "form_group_contains",
        "from_element_id": group["element_id"],
        "to_element_id": item["element_id"],
        "method": "descendant",
      }
      for item in (month, year)
    ],
    {
      "type": "form_contains",
      "from_element_id": form["element_id"],
      "to_element_id": group["element_id"],
      "method": "descendant",
    },
    {
      "type": "heading_context",
      "from_element_id": heading["element_id"],
      "to_element_id": group["element_id"],
      "method": "nearest_preceding",
    },
  ]
  context = {
    "schema_version": "1",
    "state_id": "state_0000",
    "state_context": {
      "depth": 0,
      "parent_state": None,
      "action_from_parent": None,
      "url": "https://fixture.invalid/enroll",
      "route": "/enroll",
      "title": "Payment details",
    },
    "page": {
      "url": "https://fixture.invalid/enroll",
      "title": "Payment details",
      "document_lang": "en",
      "html_lang": "en",
      "body_text_sample": (
        "Payment details Card expiration Expiration month Expiration year"
      ),
      "body_text_length": 64,
    },
    "referenced_elements": [legend, month_label, year_label],
    "forms": [form],
    "form_groups": [group],
    "form_controls": [month, year],
    "headings": [heading],
    "relationships": relationships,
    "extraction_metadata": {
      "status": "success",
      "truncated": False,
      "truncation": {},
      "limits": {},
    },
  }
  state_dir = run_dir / "states/state_0000"
  state_dir.mkdir(parents=True)
  state_dir.joinpath("metadata.json").write_text(json.dumps({
    "state_id": "state_0000",
    "url": "https://fixture.invalid/enroll",
    "route": "/enroll",
    "title": "Payment details",
    "depth": 0,
    "parent_state": None,
    "action_from_parent": None,
    "focused_acquisition": {
      "benchmark_state_id": "CP-S010",
      "focused_state_name": "payment-fixture",
    },
  }), encoding="utf-8")
  state_dir.joinpath("accessibility_context.json").write_text(
    json.dumps(context), encoding="utf-8"
  )
  state_dir.joinpath("dom.html").write_text(payment_html, encoding="utf-8")
  state_dir.joinpath("screenshot.png").write_bytes(b"payment-fixture")
  run_dir.joinpath("graph.json").write_text(json.dumps({
    "start_state": "state_0000",
    "states": ["state_0000"],
    "nodes": [],
    "edges": [],
  }), encoding="utf-8")
  run_dir.joinpath("transitions.json").write_text("[]", encoding="utf-8")
  return run_dir


def test_cp_sem_077_registration_tracker_and_review_pending_artifact() -> None:
  assert resolve_profile(PROFILE) == {
    "seeds": [CASE],
    "effects": {
      "course.enroll.birthYear": {"autocomplete": "cc-exp-year"},
    },
    "owners": [PROFILE],
    "testIds": {"course.enroll.birthYear": "enroll-birth-year"},
  }
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {
    "benchmark_state_ids": ["CP-S010"],
    "routes": ["/enroll"],
  }
  assert variant["graph_context_needed"] == "not_required"
  assert variant["mutation_targets"] == [{
    "subject": "course.enroll.birthYear",
    "mutation_property": "autocomplete",
  }]

  tracker = REPOSITORY_ROOT / "extension/benchmarks/case-tracker-extension.csv"
  with tracker.open(encoding="utf-8-sig", newline="") as handle:
    rows = [row for row in csv.DictReader(handle) if row["case_id"] == CASE]
  assert len(rows) == 1
  assert rows[0]["status"] == "implemented"
  assert rows[0]["violation_type"] == "autocomplete-purpose-mismatch"
  assert rows[0]["evidence_state"] == "initial"

  contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
  assert contract["draft_review"]["status"] == "review-pending"
  assert contract["effects"] == [{
    "seed_id": CASE,
    "subject_id": "course.enroll.birthYear",
    "property": "autocomplete",
    "value": "cc-exp-year",
  }]


async def _inspect(page) -> dict:
  target = page.locator(TARGET)
  fieldset = page.get_by_role(
    "group", name="Date of birth (optional)", exact=True
  )
  return {
    "route": await page.evaluate("location.pathname"),
    "title": await page.title(),
    "heading": await page.get_by_role(
      "heading", name="Enroll in a course", exact=True
    ).inner_text(),
    "form_count": await page.get_by_role(
      "form", name="Enrollment details", exact=True
    ).count(),
    "group_count": await fieldset.count(),
    "legend": await fieldset.locator("legend").inner_text(),
    "day_label": await page.locator('label[for="birth-day"]').inner_text(),
    "day_autocomplete": await page.locator("#birth-day").get_attribute(
      "autocomplete"
    ),
    "month_label": await page.locator('label[for="birth-month"]').inner_text(),
    "month_autocomplete": await page.locator("#birth-month").get_attribute(
      "autocomplete"
    ),
    "year_label": await page.locator('label[for="birth-year"]').inner_text(),
    "year_autocomplete": await target.get_attribute("autocomplete"),
    "year_type": await target.get_attribute("type"),
    "year_name": await target.get_attribute("name"),
    "year_id": await target.get_attribute("id"),
    "year_value": await target.input_value(),
    "year_required": await target.get_attribute("required"),
    "body_text": await page.locator("main").inner_text(),
  }


def test_cp_sem_077_browser_recovery_counterfactuals_and_isolation(
  course_spa,
  course_browser,
  tmp_path,
) -> None:
  artifact_root = tmp_path / CASE
  observed = {}

  async def acquire_all():
    _, browser = course_browser
    for label, profile in (
      ("clean", CLEAN),
      ("seeded", PROFILE),
      ("clean-after-seeded", CLEAN),
      ("sibling-cp-sem-054", SIBLING_PROFILE),
    ):
      async with open_course_portal_run(
        browser,
        base_url=course_spa.base_url,
        profile=profile,
        target_state="enroll",
      ) as run:
        assert run.reached_route == "/enroll"
        observed[label] = await _inspect(run.page)
        await capture(
          run.page,
          artifact_root / label,
          state_name="enroll",
          action_path=["open /enroll"],
          selectors=[
            TARGET,
            '[data-testid="enroll-birth-day"]',
            '[data-testid="enroll-birth-month"]',
            '[data-testid="enroll-form"]',
          ],
        )
        target = run.page.locator(TARGET)
        await target.fill("1990")
        await run.page.get_by_role(
          "button", name="Save and continue", exact=True
        ).click()
        await run.page.locator("#full-name-error").wait_for()
        await run.page.wait_for_timeout(20)
        invalid_messages = [
          await run.page.locator(selector).inner_text()
          for selector in (
            "#full-name-error",
            "#email-error",
            "#student-id-error",
            "#code-of-conduct-error",
          )
        ]
        focused_after_invalid = await run.page.evaluate(
          "document.activeElement && document.activeElement.id"
        )
        birth_year_after_invalid = await target.input_value()

        await run.page.get_by_label("Full name", exact=True).fill("Ada Lovelace")
        await run.page.get_by_label("Email", exact=True).fill("ada@example.com")
        await run.page.get_by_label("Student ID", exact=True).fill("20261234")
        await run.page.get_by_label(
          "I agree to the course code of conduct", exact=True
        ).check()
        await run.page.get_by_role(
          "button", name="Save and continue", exact=True
        ).click()
        step_heading = run.page.get_by_role(
          "heading", name="Step 2 of 2: Course choice", exact=True
        )
        await step_heading.wait_for()
        observed[label]["interaction"] = {
          "invalid_messages": invalid_messages,
          "focused_after_invalid": focused_after_invalid,
          "birth_year_after_invalid": birth_year_after_invalid,
          "route_after_submit": await run.page.evaluate("location.pathname"),
          "step_heading_after_submit": await step_heading.inner_text(),
          "save_status_after_submit": await run.page.get_by_test_id(
            "enroll-status"
          ).inner_text(),
        }

  run_async(course_browser, acquire_all())

  shared = {
    "route": "/enroll",
    "title": "Enroll | Halden Academy",
    "heading": "Enroll in a course",
    "form_count": 1,
    "group_count": 1,
    "legend": "Date of birth (optional)",
    "day_label": "Day",
    "month_label": "Month",
    "month_autocomplete": "bday-month",
    "year_label": "Year",
    "year_type": "number",
    "year_name": "birthYear",
    "year_id": "birth-year",
    "year_value": "",
    "year_required": None,
  }
  for details in observed.values():
    assert {key: details[key] for key in shared} == shared
  assert observed["clean"]["day_autocomplete"] == "bday-day"
  assert observed["seeded"]["day_autocomplete"] == "bday-day"
  assert observed["clean-after-seeded"]["day_autocomplete"] == "bday-day"
  assert observed["sibling-cp-sem-054"]["day_autocomplete"] == "bday-month"
  assert observed["clean"]["year_autocomplete"] == "bday-year"
  assert observed["seeded"]["year_autocomplete"] == "cc-exp-year"
  assert observed["clean-after-seeded"]["year_autocomplete"] == "bday-year"
  assert observed["sibling-cp-sem-054"]["year_autocomplete"] == "bday-year"
  assert observed["clean"]["body_text"] == observed["seeded"]["body_text"]
  expected_interaction = {
    "invalid_messages": [
      "Enter your full name.",
      "Enter your email address.",
      "Enter 8 digits, for example 20261234.",
      "Agree to the code of conduct to enroll.",
    ],
    "focused_after_invalid": "full-name",
    "birth_year_after_invalid": "1990",
    "route_after_submit": "/enroll",
    "step_heading_after_submit": "Step 2 of 2: Course choice",
    "save_status_after_submit": "Details saved.",
  }
  for details in observed.values():
    assert details["interaction"] == expected_interaction

  candidates_by_label = {
    label: build_candidates(
      artifact_root / label, "autocomplete-purpose-mismatch"
    )
    for label in observed
  }
  seeded_candidates = candidates_by_label["seeded"]
  target = _target_candidate(seeded_candidates)
  primary = target["evidence"]["primary"]["form_control"]
  context = _purpose_context(target)
  group = _group_context(target)
  assert {
    key: primary[key]
    for key in (
      "selector", "tag", "type", "name", "id", "autocomplete",
      "required", "accessible_name", "label",
    )
  } == {
    "selector": "input#birth-year",
    "tag": "input",
    "type": "number",
    "name": "birthYear",
    "id": "birth-year",
    "autocomplete": "cc-exp-year",
    "required": False,
    "accessible_name": "Year",
    "label": "Year",
  }
  assert context["autocomplete_evidence"] == {
    "raw_value": "cc-exp-year",
    "tokens": ["cc-exp-year"],
    "section_tokens": [],
    "context_tokens": [],
    "purpose_token": "cc-exp-year",
    "recognized_purpose": "payment card expiration year",
    "token_category": "payment",
    "is_known_token": True,
    "unknown_tokens": [],
  }
  assert group["group"]["accessible_name"] == "Date of birth (optional)"
  assert group["group"]["legend"]["text"] == "Date of birth (optional)"
  assert [member["id"] for member in group["group"]["members"]] == [
    "birth-day",
    "birth-month",
    "birth-year",
  ]
  assert group["relationship_coverage"] == {
    "expected_member_count": 3,
    "included_relationship_count": 3,
    "complete": True,
  }
  assert group["parent_form"]["accessible_name"] == "Enrollment details"

  assert score(
    artifact_root / "clean", config_id=PROFILE, label="clean", expected=0
  ) == []
  matched = score(
    artifact_root / "seeded", config_id=PROFILE, label="seeded", expected=1
  )
  assert matched[0]["id"] == "birth-year"
  assert matched[0]["autocomplete"] == "cc-exp-year"
  assert score(
    artifact_root / "clean-after-seeded",
    config_id=PROFILE,
    label="clean-after-seeded",
    expected=0,
  ) == []
  assert score(
    artifact_root / "sibling-cp-sem-054",
    config_id=PROFILE,
    label="sibling-cp-sem-054",
    expected=0,
  ) == []

  # The clean Day and Month purposes produce candidates but cannot satisfy the
  # exact Year-control identity and payment-purpose constraints.
  clean_candidates = candidates_by_label["clean"]
  by_id = {
    candidate["evidence"]["primary"]["form_control"].get("id"):
    candidate["evidence"]["primary"]["form_control"].get("autocomplete")
    for candidate in clean_candidates
  }
  assert by_id["birth-day"] == "bday-day"
  assert by_id["birth-month"] == "bday-month"
  assert by_id["birth-year"] == "bday-year"

  def change_control(field, value):
    def mutate(candidate):
      candidate["evidence"]["primary"]["form_control"][field] = value
      _purpose_context(candidate)["control"][field] = value
      purpose_key = "input_type" if field == "type" else field
      _purpose_context(candidate)["field_purpose_evidence"][purpose_key] = value
    return mutate

  def wrong_label(candidate):
    candidate["evidence"]["primary"]["form_control"].update(
      label="Expiration year", accessible_name="Expiration year"
    )
    context = _purpose_context(candidate)
    context["labeling"].update(
      visible_label="Expiration year",
      computed_accessible_name="Expiration year",
    )
    context["field_purpose_evidence"].update(
      visible_label="Expiration year",
      computed_accessible_name="Expiration year",
    )

  def without_group(candidate):
    _purpose_context(candidate)["field_purpose_evidence"][
      "containing_form_group"
    ] = {}

  def renamed_group(candidate):
    group_context = _group_context(candidate)
    group_context["group"]["accessible_name"] = "Payment card"
    group_context["group"]["legend"]["text"] = "Payment card"
    group_context["naming"]["accessible_name"] = "Payment card"
    group_context["naming"]["legend"]["text"] = "Payment card"
    for relationship in group_context["member_relationships"]:
      relationship["group"]["accessible_name"] = "Payment card"

  def wrong_group_identity(candidate):
    group_context = _group_context(candidate)
    group_context["group"]["selector"] = "fieldset#other-group"
    for relationship in group_context["member_relationships"]:
      relationship["group"]["selector"] = "fieldset#other-group"

  def missing_month(candidate):
    group_context = _group_context(candidate)
    group_context["group"]["members"] = [
      member
      for member in group_context["group"]["members"]
      if member.get("id") != "birth-month"
    ]
    group_context["members"] = [
      member
      for member in group_context["members"]
      if member.get("id") != "birth-month"
    ]
    group_context["member_relationships"] = [
      relationship
      for relationship in group_context["member_relationships"]
      if relationship["member"].get("id") != "birth-month"
    ]
    group_context["relationship_coverage"].update(
      expected_member_count=2,
      included_relationship_count=2,
      complete=True,
    )

  def incorrect_month_identity(candidate):
    group_context = _group_context(candidate)
    for collection in (
      group_context["group"]["members"],
      group_context["members"],
    ):
      member = next(item for item in collection if item.get("id") == "birth-month")
      member.update(id="preferred-month", name="preferredMonth")
    relationship = next(
      item
      for item in group_context["member_relationships"]
      if item["member"].get("id") == "birth-month"
    )
    relationship["member"].update(
      id="preferred-month",
      name="preferredMonth",
    )

  def wrong_form(candidate):
    context = _purpose_context(candidate)["field_purpose_evidence"]
    context["form_context"]["accessible_name"] = "Payment details"
    context["containing_form_group"]["parent_form"][
      "accessible_name"
    ] = "Payment details"

  def incomplete_group(candidate):
    group_context = _group_context(candidate)
    group_context["relationship_coverage"].update(
      included_relationship_count=2,
      complete=False,
    )

  def remove_relationship(member_id):
    def mutate(candidate):
      group_context = _group_context(candidate)
      group_context["member_relationships"] = [
        relationship
        for relationship in group_context["member_relationships"]
        if relationship["member"].get("id") != member_id
      ]
    return mutate

  def remove_all_member_relationships(candidate):
    _group_context(candidate)["member_relationships"] = []

  def remove_member_evidence(candidate):
    group_context = _group_context(candidate)
    group_context.pop("members")
    group_context["group"].pop("members")

  def remove_members_and_relationships(candidate):
    remove_member_evidence(candidate)
    remove_all_member_relationships(candidate)

  def change_relationship_endpoint(candidate):
    relationship = next(
      item
      for item in _group_context(candidate)["member_relationships"]
      if item["member"].get("id") == "birth-year"
    )
    relationship["member"].update(
      id="card-expiration-year",
      name="cardExpirationYear",
    )

  def relationship_from_other_group(candidate):
    relationship = next(
      item
      for item in _group_context(candidate)["member_relationships"]
      if item["member"].get("id") == "birth-day"
    )
    relationship["group"].update(
      selector="fieldset#payment-card",
      accessible_name="Payment card",
    )

  def unrelated_relationship_cannot_substitute(candidate):
    group_context = _group_context(candidate)
    group_context["member_relationships"] = [
      relationship
      for relationship in group_context["member_relationships"]
      if relationship["member"].get("id") != "birth-day"
    ]
    group_context["member_relationships"].append({
      "type": "form_group_contains",
      "method": "descendant",
      "group": {
        "element_id": "e_other_group",
        "selector": "fieldset#other-group",
        "tag": "fieldset",
        "role": "group",
        "accessible_name": "Other group",
      },
      "member": {
        "element_id": "e_other_day",
        "selector": "input#other-day",
        "tag": "input",
        "role": "spinbutton",
        "type": "number",
        "name": "otherDay",
        "id": "other-day",
        "accessible_name": "Day",
        "label": "Day",
      },
    })

  candidate_counterfactuals = {
    "wrong-control-id": change_control("id", "card-expiration-year"),
    "wrong-control-name": change_control("name", "cardExpirationYear"),
    "wrong-control-type": change_control("type", "text"),
    "wrong-label": wrong_label,
    "missing-group": without_group,
    "renamed-group": renamed_group,
    "wrong-group-identity": wrong_group_identity,
    "missing-month-sibling": missing_month,
    "incorrect-month-identity": incorrect_month_identity,
    "wrong-form": wrong_form,
    "incomplete-group": incomplete_group,
    "missing-day-relationship": remove_relationship("birth-day"),
    "missing-month-relationship": remove_relationship("birth-month"),
    "missing-year-relationship": remove_relationship("birth-year"),
    "missing-all-member-relationships": remove_all_member_relationships,
    "missing-member-evidence": remove_member_evidence,
    "original-malformed-relationship-shape": (
      remove_members_and_relationships
    ),
    "changed-relationship-endpoint": change_relationship_endpoint,
    "relationship-from-other-group": relationship_from_other_group,
    "unrelated-relationship-cannot-substitute": (
      unrelated_relationship_cannot_substitute
    ),
  }
  for label, mutate in candidate_counterfactuals.items():
    assert _score_mutated_candidates(
      artifact_root / "seeded", artifact_root, label, mutate
    ) == (0, 0), label

  payment_run = _write_payment_fixture_run(artifact_root / "payment-fixture")
  payment_candidates = build_candidates(
    payment_run, "autocomplete-purpose-mismatch"
  )
  payment_by_id = {
    candidate["evidence"]["primary"]["form_control"].get("id"): candidate
    for candidate in payment_candidates
  }
  assert set(payment_by_id) == {
    "card-expiration-month",
    "card-expiration-year",
  }
  payment_year = payment_by_id["card-expiration-year"]
  payment_primary = payment_year["evidence"]["primary"]["form_control"]
  assert {
    key: payment_primary[key]
    for key in (
      "selector", "tag", "type", "name", "id", "autocomplete",
      "accessible_name", "label",
    )
  } == {
    "selector": "input#card-expiration-year",
    "tag": "input",
    "type": "number",
    "name": "cardExpirationYear",
    "id": "card-expiration-year",
    "autocomplete": "cc-exp-year",
    "accessible_name": "Expiration year",
    "label": "Expiration year",
  }
  payment_context = _purpose_context(payment_year)
  assert payment_context["control"]["html"] == (
    '<input id="card-expiration-year" data-testid="card-expiration-year" '
    'type="number" name="cardExpirationYear" autocomplete="cc-exp-year">'
  )
  assert payment_context["labeling"] == {
    "visible_label": "Expiration year",
    "computed_accessible_name": "Expiration year",
    "label_element_text": "Expiration year",
    "label_sources": [{
      "element_id": "e_card_expiration_year_label",
      "selector": 'label[for="card-expiration-year"]',
      "text": "Expiration year",
      "reference_type": "label-for",
      "relationship_type": "labels",
      "method": "for",
      "text_segments": ["Expiration year"],
    }],
    "aria_label": None,
    "aria_labelledby": None,
    "aria_labelledby_text": "",
    "title": None,
  }
  payment_purpose = payment_context["field_purpose_evidence"]
  assert payment_purpose["nearby_instructions"] == (
    "Payment details Card expiration"
  )
  assert payment_purpose["fieldset_or_group"] == "Payment details"
  assert payment_purpose["form_context"] == {
    "element_id": "e_payment_form",
    "selector": "form#payment-details",
    "accessible_name": "Payment details",
  }
  payment_group = payment_purpose["containing_form_group"]
  assert payment_group["group"]["accessible_name"] == "Card expiration"
  assert payment_group["group"]["naming_source"]["text"] == (
    "Card expiration"
  )
  assert payment_group["naming"]["source"]["text"] == "Card expiration"
  assert payment_group["naming"]["legend"]["text"] == "Card expiration"
  assert [member["id"] for member in payment_group["members"]] == [
    "card-expiration-month",
    "card-expiration-year",
  ]
  assert payment_group["relationship_coverage"] == {
    "expected_member_count": 2,
    "included_relationship_count": 2,
    "complete": True,
  }
  assert payment_group["evidence_coverage"] == {
    "total_count": 2,
    "included_count": 2,
    "truncated": False,
    "limit": 50,
  }
  relationships = payment_group["member_relationships"]
  assert [relationship["member"]["id"] for relationship in relationships] == [
    "card-expiration-month",
    "card-expiration-year",
  ]
  assert all(
    relationship["type"] == "form_group_contains"
    and relationship["method"] == "descendant"
    and relationship["group"] == {
      "element_id": "e_card_expiration_group",
      "selector": "fieldset#card-expiration",
      "tag": "fieldset",
      "role": "group",
      "accessible_name": "Card expiration",
    }
    for relationship in relationships
  )
  assert payment_context["visual_pairing"]["label_boxes"] == [{
    "element_id": "e_card_expiration_year_label",
    "selector": 'label[for="card-expiration-year"]',
    "bounding_box": {"x": 180, "y": 100, "width": 120, "height": 32},
  }]
  source_context = json.loads(
    payment_run.joinpath(
      "states/state_0000/accessibility_context.json"
    ).read_text(encoding="utf-8")
  )
  source_ids_by_bucket = {
    bucket: {
      item["element_id"] for item in source_context.get(bucket, [])
    }
    for bucket in ("form_controls", "form_groups", "forms", "referenced_elements")
  }
  assert all(
    ref["element_id"] in source_ids_by_bucket[ref["bucket"]]
    for ref in payment_year["element_refs"]
  )
  serialized_payment = json.dumps(payment_year, sort_keys=True)
  for forbidden in (
    "birth-year", "birthYear", "enroll-birth-year",
    "Date of birth (optional)", "e_07e6ebe7",
  ):
    assert forbidden not in serialized_payment
  assert payment_context["autocomplete_evidence"] == {
    "raw_value": "cc-exp-year",
    "tokens": ["cc-exp-year"],
    "section_tokens": [],
    "context_tokens": [],
    "purpose_token": "cc-exp-year",
    "recognized_purpose": "payment card expiration year",
    "token_category": "payment",
    "is_known_token": True,
    "unknown_tokens": [],
  }
  payment_score = score_seeded_experiment(SeededScorerOptions(
    run_dir=payment_run,
    config_id=PROFILE,
    registry_path=REGISTRY,
    candidates_path=payment_run / "candidates/candidates.jsonl",
    score_run_id=f"{CASE}-legitimate-payment-control",
  ))
  assert payment_score.summary["counts"]["expected_seeds"] == 1
  assert payment_score.summary["counts"]["recovered_seeds"] == 0
  assert payment_score.summary["counts"]["matched_candidates"] == 0

  def wrong_route(metadata, context):
    assert metadata["focused_acquisition"]["benchmark_state_id"] == "CP-S010"
    metadata["route"] = "/grades"
    for owner in (metadata, context.get("page", {}), context.get("state_context", {})):
      url = owner.get("url")
      if isinstance(url, str) and url.endswith("/enroll"):
        owner["url"] = f"{url[:-len('/enroll')]}/grades"

  def wrong_state(metadata, context):
    assert metadata["route"] == "/enroll"
    assert context["page"]["url"].endswith("/enroll")
    focused = metadata["focused_acquisition"]
    assert focused["benchmark_state_id"] == "CP-S010"
    focused["benchmark_state_id"] = "CP-S009"

  run_counterfactuals = {
    "wrong-route": wrong_route,
    "wrong-state": wrong_state,
  }
  for label, mutate in run_counterfactuals.items():
    assert _score_mutated_run(
      artifact_root / "seeded", artifact_root, label, mutate
    ) == (0, 0), label

  report = check_single_fault(
    artifact_root / "clean",
    artifact_root / "seeded",
    "enroll",
    scope_testids=("enroll-birth-year",),
  )
  assert report["dom_changes_outside_scope"] == []
  clean_state = artifact_root / "clean/states/state_0000"
  seeded_state = artifact_root / "seeded/states/state_0000"
  assert hashlib.sha256(
    clean_state.joinpath("screenshot.png").read_bytes()
  ).digest() == hashlib.sha256(
    seeded_state.joinpath("screenshot.png").read_bytes()
  ).digest()
  assert json.loads(
    clean_state.joinpath("aria_snapshot.json").read_text(encoding="utf-8")
  )["raw"] == json.loads(
    seeded_state.joinpath("aria_snapshot.json").read_text(encoding="utf-8")
  )["raw"]

  contract = contract_from_dict(json.loads(CONTRACT_PATH.read_text(encoding="utf-8")))
  isolation = validate_case(
    artifact_root / "clean", artifact_root / "seeded", contract
  )
  assert isolation["overall_status"] == "PASS"
  assert isolation["unexpected_differences"] == []
  expected = load_expected_case_ids(COHORT_PATH)
  batch = validate_manifest(MANIFEST_PATH, tmp_path, expected)
  assert batch["case_count"] == 1
  assert batch["cases"] == {CASE: "PASS"}
