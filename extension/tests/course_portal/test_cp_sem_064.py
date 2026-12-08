"""cp-sem-064 (link-text-mismatch, graph): Design courses filter link shows Data courses."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, capture_transition, check_single_fault, course_browser, course_spa,
  fill_enrollment, open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-064"
PROFILE = "course-portal-cp-sem-064"
TRIGGER = '[data-testid="category-link-design"]'


def test_cp_sem_064_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.catalog.category.design": {"activationTargetRoute": "/catalog?category=data"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/catalog"]}
  assert variant["graph_context_needed"] == "required"
  assert variant["expected_candidate"]['destination_route'] == '/catalog'
  assert variant["expected_candidate"]['destination_elements'] == [{'bucket': 'links', 'text': 'View Statistics for Research'}]


async def prepare(page):
  """Reach the source state through real UI actions."""
  pass


def test_cp_sem_064_requires_observed_result(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, '/catalog?category=design', 0), ("seeded", PROFILE, '/catalog?category=data', 1))
    for label, profile, dest, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="catalog") as run:
        page = run.page
        await prepare(page)
        assert await page.locator(".course-card h3").count() == 4

        async def settled():
          await page.wait_for_function("(d) => location.pathname + location.search === d", arg=dest)

        await capture_transition(
          page, tmp_path / label, source_name="source", source_selectors=[TRIGGER],
          trigger_testid="category-link-design", action_text="activate Design courses", destination_name="result", wait_for=settled,
        )
        titles = await page.locator(".course-card h3").all_inner_texts()
        assert titles == {"clean": ["Visual Design Foundations"], "seeded": ["Data Analysis Basics", "Statistics for Research"]}[label]
        assert await page.locator("#all-courses-heading").inner_text() == "All courses"

      build_candidates(tmp_path / label, "link-text-mismatch")
      score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the seeded source state without the observed result is not recovered.
    async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=PROFILE, target_state="catalog") as run:
      await prepare(run.page)
      await capture(run.page, tmp_path / "source-only", state_name="source", action_path=["prepare source"], selectors=[TRIGGER])
    build_candidates(tmp_path / "source-only", "link-text-mismatch")
    score(tmp_path / "source-only", config_id=PROFILE, label="source-only", expected=0)

  run_async(course_browser, verify())
  # The source state is identical in clean and seeded runs; only the observed result differs.
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "source")
