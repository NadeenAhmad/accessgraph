"""fp-sem-036: the transfer-speed group legend says Notification preference."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path

from extension.tests.finance_portal.helpers import (
  CLEAN,
  acquire,
  assert_dom_differs_only_by,
  assert_registered,
  build_candidates,
  check_single_fault,
  profile_for,
  registry_variant,
  run_async,
  score,
  score_counterfactual,
  tracker_row,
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

CASE = "fp-sem-036"
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
CONTRACT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/contracts/finance-review-pending/fp-sem-036.json"
)
COHORT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/cohorts/finance-fp-sem-036-review-pending.json"
)
MANIFEST_PATH = (
  REPOSITORY_ROOT / "extension/artifact_validation/finance-fp-sem-036-manifest.json"
)
CLEAN_NAME = "Transfer speed"
SEEDED_NAME = "Notification preference"
STANDARD = "Standard (1-2 days)"
INSTANT = "Instant (0.50 euro fee)"


async def inspect(page):
  group = page.get_by_role("group", name=SEEDED_NAME, exact=True)
  if not await group.count():
    group = page.get_by_role("group", name=CLEAN_NAME, exact=True)
  standard = page.get_by_test_id("speed-standard")
  instant = page.get_by_test_id("speed-instant")
  initial_checked = "standard" if await standard.is_checked() else "instant"
  await instant.check()
  instant_checked = await instant.is_checked()
  await page.get_by_test_id("recipient-name").fill("Avery Chen")
  await page.get_by_test_id("recipient-account").fill("12345678")
  await page.get_by_test_id("amount").fill("20")
  await page.get_by_test_id("review-transfer").click()
  await page.wait_for_url("**/transfer/review")
  review = {
    "speed": await page.get_by_test_id("summary-speed").inner_text(),
    "total": await page.get_by_test_id("total-to-pay").inner_text(),
  }
  await page.get_by_test_id("change-transfer").click()
  await page.wait_for_url("**/transfer")
  persisted_checked = await page.get_by_test_id("speed-instant").is_checked()
  await page.get_by_test_id("speed-standard").check()
  legend = page.get_by_test_id("transfer-speed-legend")
  original_legend = await legend.inner_text()
  await legend.evaluate(
    "(element) => { element.textContent = 'Normalized transfer speed legend'; }"
  )
  normalized_screenshot = await page.screenshot(full_page=True)
  await legend.evaluate(
    "(element, text) => { element.textContent = text; }",
    original_legend,
  )
  return {
    "legend": await legend.inner_text(),
    "group_count": await group.count(),
    "standard_name": await page.get_by_label(STANDARD, exact=True).get_attribute("name"),
    "instant_name": await page.get_by_label(INSTANT, exact=True).get_attribute("name"),
    "initial_checked": initial_checked,
    "instant_checked": instant_checked,
    "persisted_checked": persisted_checked,
    "restored_standard": await page.get_by_test_id("speed-standard").is_checked(),
    "review": review,
    "route": await page.evaluate("location.pathname"),
    "heading": await page.get_by_role("heading", name="Send a transfer", exact=True).inner_text(),
    "normalized_screenshot_sha256": hashlib.sha256(normalized_screenshot).hexdigest(),
  }


def _context(run_dir: Path) -> dict:
  return json.loads(
    (run_dir / "states/state_0000/accessibility_context.json").read_text(encoding="utf-8")
  )


def _ax(run_dir: Path) -> str:
  return json.loads(
    (run_dir / "states/state_0000/aria_snapshot.json").read_text(encoding="utf-8")
  )["raw"]


def _target_group(candidates: list[dict]) -> dict:
  matches = [
    candidate for candidate in candidates
    if candidate["evidence"]["primary"].get("form_group", {}).get(
      "naming_source", {}
    ).get("data_testid") == "transfer-speed-legend"
  ]
  assert len(matches) == 1
  return matches[0]


def _score_mutated_candidates(
  run_dir: Path,
  scratch: Path,
  label: str,
  mutate,
) -> tuple[int, int]:
  records = deepcopy(build_candidates(run_dir, "form-label-mismatch"))
  mutate(records)
  candidate_path = scratch / f"{label}-candidates.jsonl"
  candidate_path.write_text(
    "".join(json.dumps(record, sort_keys=True) + "\n" for record in records),
    encoding="utf-8",
  )
  result = score_seeded_experiment(
    SeededScorerOptions(
      run_dir=run_dir,
      config_id=profile_for(CASE),
      registry_path=(
        REPOSITORY_ROOT
        / "extension/registry/finance-portal/benchmark-case-registry.json"
      ),
      candidates_path=candidate_path,
      score_run_id=f"{CASE}-{label}",
    )
  )
  counts = result.summary["counts"]
  return counts["recovered_seeds"], counts["matched_candidates"]


def _group_context(candidate: dict) -> dict:
  return candidate["evidence"]["supporting"]["form_group_label_context_v1"]


def _set_members(candidate: dict, keep_testids: set[str]) -> None:
  primary = candidate["evidence"]["primary"]["form_group"]
  context = _group_context(candidate)
  primary["members"] = [
    member for member in primary["members"]
    if member["data_testid"] in keep_testids
  ]
  context["members"] = [
    member for member in context["members"]
    if member["data_testid"] in keep_testids
  ]
  context["member_relationships"] = [
    relationship for relationship in context["member_relationships"]
    if relationship["member"]["data_testid"] in keep_testids
  ]
  count = len(keep_testids)
  primary["member_coverage"].update(
    total_count=count, included_count=count, truncated=False
  )
  context["relationship_coverage"].update(
    expected_member_count=count,
    included_relationship_count=count,
    complete=True,
  )
  context["evidence_coverage"].update(
    total_count=count, included_count=count, truncated=False
  )


def test_fp_sem_036_is_registered_as_named_transfer_group_case():
  assert_registered(CASE, "finance.transfer.speedLegend", "text")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {
    "benchmark_state_ids": ["FP-S003"],
    "routes": ["/transfer"],
  }
  evidence = variant["expected_evidence"]
  assert evidence["bucket"] == "form_groups"
  assert evidence["primary_evidence_key"] == "form_group"
  assert evidence["attributes"] == {
    "tag": "fieldset",
    "role": "group",
    "accessible_name": SEEDED_NAME,
  }
  row = tracker_row(CASE)
  assert row["status"] == "implemented"
  assert row["short_description"] == (
    "Transfer speed group legend says Notification preference"
  )
  contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
  assert contract["draft_review"]["status"] == "review-pending"


def test_fp_sem_036_only_seeded_transfer_group_is_recovered(
  finance_spa, finance_browser, tmp_path,
):
  artifact_root = tmp_path / CASE
  profiles = (
    ("clean", CLEAN),
    ("seeded", profile_for(CASE)),
    ("clean-after-seeded", CLEAN),
    ("sibling-profile", profile_for("fp-sem-037")),
  )
  runs = {label: artifact_root / label for label, _ in profiles}
  seen = {}
  for label, profile in profiles:
    seen[label] = run_async(finance_browser, acquire(
      finance_browser,
      finance_spa.base_url,
      runs[label],
      profile=profile,
      state="transfer",
      focused_state_name="transfer",
      action_path=["open Transfer"],
      inspect=inspect,
    ))

  normalized_screenshots = {
    observation.pop("normalized_screenshot_sha256")
    for observation in seen.values()
  }
  assert len(normalized_screenshots) == 1

  behavior = {
    "group_count": 1,
    "standard_name": "transfer-speed",
    "instant_name": "transfer-speed",
    "initial_checked": "standard",
    "instant_checked": True,
    "persisted_checked": True,
    "restored_standard": True,
    "review": {
      "speed": INSTANT,
      "total": "Total to pay: 20.50 euros (including the 0.50 euro instant fee)",
    },
    "route": "/transfer",
    "heading": "Send a transfer",
  }
  assert seen["clean"] == {"legend": CLEAN_NAME, **behavior}
  assert seen["seeded"] == {"legend": SEEDED_NAME, **behavior}
  assert seen["clean-after-seeded"] == {"legend": CLEAN_NAME, **behavior}
  assert seen["sibling-profile"] == {"legend": CLEAN_NAME, **behavior}

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  assert score(runs["clean-after-seeded"], CASE, "clean-after-seeded") == (0, 0)
  assert score(runs["sibling-profile"], CASE, "sibling-profile") == (0, 0)

  clean_context = _context(runs["clean"])
  seeded_context = _context(runs["seeded"])
  clean_groups = clean_context["form_groups"]
  seeded_groups = seeded_context["form_groups"]
  assert [group["accessible_name"] for group in clean_groups] == [
    "Recipient type", CLEAN_NAME,
  ]
  assert [group["accessible_name"] for group in seeded_groups] == [
    "Recipient type", SEEDED_NAME,
  ]
  target_group = seeded_groups[1]
  assert target_group["tag"] == "fieldset"
  assert target_group["role"] == "group"
  assert target_group["naming_source"]["type"] == "legend"
  assert target_group["naming_source"]["data_testid"] == "transfer-speed-legend"
  assert target_group["legend"]["text"] == SEEDED_NAME
  assert target_group["parent_form"]["data_testid"] == "transfer-form"
  assert target_group["structure"]["nearest_heading"]["text"] == "Send a transfer"
  assert [member["data_testid"] for member in target_group["members"]] == [
    "speed-standard", "speed-instant",
  ]
  assert [member["role"] for member in target_group["members"]] == [
    "radio", "radio",
  ]
  assert [member["name"] for member in target_group["members"]] == [
    "transfer-speed", "transfer-speed",
  ]
  assert [member["label"] for member in target_group["members"]] == [
    STANDARD, INSTANT,
  ]
  member_ids = {member["element_id"] for member in target_group["members"]}
  assert {
    relationship["to_element_id"]
    for relationship in seeded_context["relationships"]
    if relationship["type"] == "form_group_contains"
    and relationship["from_element_id"] == target_group["element_id"]
  } == member_ids

  clean_candidates = build_candidates(runs["clean"], "form-label-mismatch")
  seeded_candidates = build_candidates(runs["seeded"], "form-label-mismatch")
  clean_controls = [
    candidate["evidence"]["primary"]["form_control"]
    for candidate in clean_candidates
    if "form_control" in candidate["evidence"]["primary"]
  ]
  seeded_controls = [
    candidate["evidence"]["primary"]["form_control"]
    for candidate in seeded_candidates
    if "form_control" in candidate["evidence"]["primary"]
  ]
  assert {
    control["element_id"]: control for control in clean_controls
  } == {
    control["element_id"]: control for control in seeded_controls
  }
  assert len([
    candidate for candidate in seeded_candidates
    if "form_group" in candidate["evidence"]["primary"]
  ]) == 2
  target = _target_group(seeded_candidates)
  group = target["evidence"]["primary"]["form_group"]
  context = _group_context(target)
  assert group["accessible_name"] == SEEDED_NAME
  assert [member["accessible_name"] for member in group["members"]] == [
    STANDARD, INSTANT,
  ]
  assert context["relationship_coverage"] == {
    "expected_member_count": 2,
    "included_relationship_count": 2,
    "complete": True,
  }

  evidence = lambda variant: variant["expected_evidence"]
  expected_candidate = lambda variant: evidence(variant)["candidate_evidence"]
  expected_primary = lambda variant: expected_candidate(variant)["primary"]["form_group"]
  expected_context = lambda variant: expected_candidate(variant)["supporting"][
    "form_group_label_context_v1"
  ]
  counterfactuals = {
    "clean-name": lambda variant: evidence(variant)["attributes"].update(
      accessible_name=CLEAN_NAME),
    "wrong-group": lambda variant: expected_primary(variant).update(
      data_testid="notification-preferences"),
    "wrong-legend": lambda variant: expected_primary(variant)["legend"].update(
      data_testid="notification-preference-legend"),
    "wrong-naming-source": lambda variant: expected_primary(variant)[
      "naming_source"
    ].update(type="aria-label"),
    "wrong-label": lambda variant: expected_primary(variant)["members"][0].update(
      label="Standard notifications"),
    "wrong-control-name": lambda variant: expected_primary(variant)["members"][0].update(
      name="notification-preference"),
    "wrong-parent-form": lambda variant: expected_context(variant)["parent_form"].update(
      data_testid="notification-form"),
    "wrong-heading": lambda variant: expected_context(variant)["purpose_context"][
      "nearest_heading"
    ].update(text="Notification settings"),
    "wrong-route": lambda variant: variant["expected_state"].update(
      routes=["/profile"]),
    "wrong-state": lambda variant: variant["expected_state"].update(
      benchmark_state_ids=["FP-S007"]),
  }
  for label, mutate in counterfactuals.items():
    result = score_counterfactual(
      runs["seeded"], CASE, label, tmp_path, mutate
    )
    assert result == (0, 0), (label, result)

  def without_member(testid):
    def mutate(records):
      candidate = _target_group(records)
      keep = {"speed-standard", "speed-instant"} - {testid}
      _set_members(candidate, keep)
    return mutate

  def without_instant_relationship(records):
    candidate = _target_group(records)
    context = _group_context(candidate)
    context["member_relationships"] = [
      relationship for relationship in context["member_relationships"]
      if relationship["member"]["data_testid"] != "speed-instant"
    ]
    context["relationship_coverage"].update(
      included_relationship_count=1,
      complete=False,
    )

  for label, mutate in (
    ("missing-standard", without_member("speed-standard")),
    ("missing-instant", without_member("speed-instant")),
    ("missing-relationship", without_instant_relationship),
  ):
    result = _score_mutated_candidates(runs["seeded"], tmp_path, label, mutate)
    assert result == (0, 0), (label, result)

  def split_members(records):
    original = _target_group(records)
    index = records.index(original)
    standard_only = deepcopy(original)
    instant_only = deepcopy(original)
    standard_only["candidate_id"] += "-standard-only"
    instant_only["candidate_id"] += "-instant-only"
    _set_members(standard_only, {"speed-standard"})
    _set_members(instant_only, {"speed-instant"})
    records[index:index + 1] = [standard_only, instant_only]

  assert _score_mutated_candidates(
    runs["seeded"], tmp_path, "split-members", split_members
  ) == (0, 0)

  def individual_only(records):
    records[:] = [
      candidate for candidate in records
      if "form_control" in candidate["evidence"]["primary"]
    ]

  assert _score_mutated_candidates(
    runs["seeded"], tmp_path, "individual-only", individual_only
  ) == (0, 0)

  def incomplete_group_coverage(records):
    candidate = _target_group(records)
    candidate["evidence"]["primary"]["form_group"]["member_coverage"].update(
      total_count=3,
      truncated=True,
    )
    _group_context(candidate)["evidence_coverage"].update(
      total_count=3,
      truncated=True,
    )

  assert _score_mutated_candidates(
    runs["seeded"], tmp_path, "incomplete-coverage", incomplete_group_coverage
  ) == (0, 0)

  def legitimate_notification_group(records):
    candidate = _target_group(records)
    primary = candidate["evidence"]["primary"]["form_group"]
    group_context = _group_context(candidate)
    primary["naming_source"]["data_testid"] = "notification-preference-legend"
    primary["legend"]["data_testid"] = "notification-preference-legend"
    group_context["naming"]["source"]["data_testid"] = "notification-preference-legend"
    group_context["naming"]["legend"]["data_testid"] = "notification-preference-legend"
    for index, (testid, label) in enumerate((
      ("email-notifications", "Email notifications"),
      ("sms-notifications", "SMS notifications"),
    )):
      for members in (primary["members"], group_context["members"]):
        members[index].update(
          data_testid=testid,
          name="notification-preference",
          accessible_name=label,
          label=label,
        )
      group_context["member_relationships"][index]["member"].update(
        data_testid=testid,
        name="notification-preference",
        accessible_name=label,
        label=label,
      )
    group_context["parent_form"]["data_testid"] = "notification-form"
    group_context["purpose_context"]["nearest_heading"]["text"] = "Notification settings"
    group_context["purpose_context"]["section_heading"] = "Notification settings"

  assert _score_mutated_candidates(
    runs["seeded"], tmp_path, "legitimate-notifications", legitimate_notification_group
  ) == (0, 0)

  check_single_fault(
    runs["clean"], runs["seeded"], "FP-S003",
    scope=("transfer-speed-legend",),
  )
  assert_dom_differs_only_by(
    runs["clean"], runs["seeded"], CLEAN_NAME, SEEDED_NAME
  )
  clean_ax = _ax(runs["clean"])
  seeded_ax = _ax(runs["seeded"])
  assert f'- group "{CLEAN_NAME}"' in clean_ax
  assert f'- group "{SEEDED_NAME}"' in seeded_ax
  assert seeded_ax.replace(SEEDED_NAME, CLEAN_NAME) == clean_ax

  contract = contract_from_dict(json.loads(CONTRACT_PATH.read_text(encoding="utf-8")))
  report = validate_case(runs["clean"], runs["seeded"], contract)
  assert report["overall_status"] == "PASS"
  assert report["capture_identity"]["status"] == "NOT_APPLICABLE"
  assert report["dom_isolation_result"]["status"] == "PASS"
  assert report["ax_isolation_result"]["status"] == "PASS"
  assert report["unexpected_differences"] == []

  expected = load_expected_case_ids(COHORT_PATH)
  batch = validate_manifest(MANIFEST_PATH, tmp_path, expected)
  assert batch["case_count"] == 1
  assert batch["cases"] == {CASE: "PASS"}
