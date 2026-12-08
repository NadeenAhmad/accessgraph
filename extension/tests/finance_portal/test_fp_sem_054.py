"""fp-sem-054: income chart alt gives the wrong value for March (image-alt-not-descriptive)."""
from __future__ import annotations

from extension.tests.finance_portal.helpers import (
  APP_DIR,
  CLEAN,
  acquire,
  assert_registered,
  check_single_fault,
  profile_for,
  registry_variant,
  run_async,
  score,
  score_counterfactual,
)

CASE = "fp-sem-054"
CLEAN_ALT = "Income by month; March is highest at 2,831 euros."
SEEDED_ALT = "Income by month; March is highest at 2,400 euros."


async def inspect(page):
  image = page.get_by_test_id("income-chart-image")
  return {"alt": await image.get_attribute("alt"), "src": await image.get_attribute("src")}


def test_fp_sem_054_is_registered_and_chart_labels_march_2831():
  assert_registered(CASE, "finance.accounts.incomeChart", "alt")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S001"], "routes": ["/accounts"]}
  chart = (APP_DIR / "public" / "images" / "income-by-month.svg").read_text(encoding="utf-8")
  assert [label in chart for label in (">March<", ">2,831<", ">2,400<")] == [True, True, True]


def test_fp_sem_054_only_seeded_chart_alt_is_recovered(finance_spa, finance_browser, tmp_path):
  runs = {label: tmp_path / label for label in ("clean", "seeded")}
  seen = {}
  for label, profile in (("clean", CLEAN), ("seeded", profile_for(CASE))):
    seen[label] = run_async(finance_browser, acquire(
      finance_browser, finance_spa.base_url, runs[label], profile=profile, state="accounts",
      focused_state_name="accounts", action_path=["open Accounts"], inspect=inspect,
    ))

  assert seen["clean"] == {"alt": CLEAN_ALT, "src": "/images/income-by-month.svg"}
  assert seen["seeded"] == {"alt": SEEDED_ALT, "src": "/images/income-by-month.svg"}

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  # Counterfactual: the expectation moved to the neighbouring spending chart does not match.
  def retarget(variant):
    variant["expected_evidence"].update(selector_hint='[data-testid="spending-chart-image"]',
                                        attribute_contains={"src": "/images/spending-month.svg"})

  assert score_counterfactual(runs["seeded"], CASE, "neighbour", tmp_path, retarget) == (0, 0)
  check_single_fault(runs["clean"], runs["seeded"], "FP-S001", scope=("income-chart-image",))
