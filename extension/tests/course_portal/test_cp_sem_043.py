"""cp-sem-043 (heading-not-descriptive): FAQ question heading does not match its answer."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-043"
PROFILE = "course-portal-cp-sem-043"
TARGET = '[data-testid="faq-deadline-heading"]'


def test_cp_sem_043_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.help.faq.deadline.heading": {"text": "How do I reset my password?"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/help"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_043_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, 'When is the enrollment deadline?', 0), ("seeded", PROFILE, 'How do I reset my password?', 1))
    for label, profile, value, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="help") as run:
        page = run.page
        assert run.reached_route == "/help"
        assert await page.locator(TARGET).inner_text() == value
        assert (await page.locator('[data-testid="faq-deadline-answer"]').inner_text()).startswith("Enrollment for the autumn term closes on 31 August 2026.")
        assert await page.get_by_label("Password").count() == 0
        await capture(page, tmp_path / label, state_name="help", action_path=["open /help"], selectors=[TARGET])

      candidates = build_candidates(tmp_path / label, "heading-not-descriptive")
      assert candidates
      matched = score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the neighbouring FAQ heading Can I download lessons? is not matched.
    assert [item["text"] for item in matched] == ["How do I reset my password?"]

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "help", scope_testids=('faq-deadline-heading',))
