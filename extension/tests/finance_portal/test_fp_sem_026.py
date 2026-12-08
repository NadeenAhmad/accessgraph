"""fp-sem-026: March statement download link points to April's file (link-text-mismatch)."""
from __future__ import annotations

from extension.tests.finance_portal.helpers import (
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

CASE = "fp-sem-026"
LINKS_JS = "links => links.map(link => [link.textContent, link.getAttribute('href')])"


def test_fp_sem_026_is_registered_as_initial_statements_case():
  assert_registered(CASE, "finance.statements.marchDownload", "href")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S006"], "routes": ["/statements"]}


def test_fp_sem_026_only_seeded_download_href_is_recovered(finance_spa, finance_browser, tmp_path):
  runs = {label: tmp_path / label for label in ("clean", "seeded")}
  seen = {}
  for label, profile in (("clean", CLEAN), ("seeded", profile_for(CASE))):
    seen[label] = run_async(finance_browser, acquire(
      finance_browser, finance_spa.base_url, runs[label], profile=profile, state="statements",
      focused_state_name="statements", action_path=["open Statements"],
      inspect=lambda page: page.locator(".download-list a").evaluate_all(LINKS_JS),
    ))

  def links(march_href):
    return [
      ["Download January 2026 statement (PDF)", "/statements/2026-01.pdf"],
      ["Download February 2026 statement (PDF)", "/statements/2026-02.pdf"],
      ["Download March 2026 statement (PDF)", march_href],
      ["Download April 2026 statement (PDF)", "/statements/2026-04.pdf"],
    ]

  assert seen["clean"] == links("/statements/2026-03.pdf")
  assert seen["seeded"] == links("/statements/2026-04.pdf")

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  # Counterfactual: the same wrong file expected on the neighbouring February link does not match.
  def retarget(variant):
    february = "Download February 2026 statement (PDF)"
    variant["expected_evidence"].update(selector_hint='[data-testid="download-2026-02"]')
    variant["expected_evidence"]["attributes"]["text"] = february
    variant["expected_evidence"]["candidate_evidence"]["primary"]["link"].update(text=february, accessible_name=february)

  assert score_counterfactual(runs["seeded"], CASE, "neighbour", tmp_path, retarget) == (0, 0)
  check_single_fault(runs["clean"], runs["seeded"], "FP-S006", scope=("download-2026-03",))
