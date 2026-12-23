"""Focused live checks for the backward-dependent enrollment heading."""
from __future__ import annotations

import csv
import io
from urllib.parse import urlsplit

from PIL import Image, ImageChops
from playwright.async_api import expect

from .helpers import (  # noqa: F401
  CLEAN, REPO_ROOT, capture_transition, course_browser, course_spa, fill_enrollment,
  open_course_portal_run, registry_variant, resolve_profile, run_async,
)


CASE = "cp-sem-074"
PROFILE = "course-portal-cp-sem-074"
VISUAL = "Visual Design Foundations"
DATA = "Data Analysis Basics"
SUBJECT = "course.enroll.confirmationHeading"
TARGET = "enroll-confirmation-heading"


def confirmation(course):
  return f"Enrollment request for {course} received"


def test_registration():
  assert resolve_profile(CLEAN)["effects"] == {}
  assert resolve_profile(PROFILE) == {
    "seeds": [CASE],
    "owners": [PROFILE],
    "effects": {SUBJECT: {"text": confirmation(DATA)}},
    "testIds": {SUBJECT: TARGET},
  }
  assert resolve_profile("course-portal-cp-sem-077")["effects"] == {
    "course.enroll.birthYear": {"autocomplete": "cc-exp-year"},
  }
  variant = registry_variant(CASE)
  assert variant["profile"] == PROFILE
  assert variant["candidate_type"] == "heading-not-descriptive"
  assert variant["graph_context_needed"] == "required"
  assert variant["transition_direction"] == "backward"
  assert variant["expected_state"] == {"routes": ["/enroll"], "benchmark_state_ids": ["CP-S010"]}
  assert variant["mutation_targets"] == [{"subject": SUBJECT, "mutation_property": "text"}]
  assert variant["expected_incoming_transition"]["action"]["accessible_name"] == f"Enroll in {VISUAL}"
  with (REPO_ROOT / "extension/benchmarks/case-tracker-extension.csv").open(
    encoding="utf-8-sig", newline=""
  ) as handle:
    rows = [row for row in csv.DictReader(handle) if row["case_id"] == CASE]
  assert len(rows) == 1 and rows[0]["status"] == "implemented"
  assert "transition-direction: backward" in rows[0]["notes"]


async def _reach_course_choice(page):
  await fill_enrollment(page)
  await page.get_by_test_id("enroll-submit").click()
  await expect(page.locator("#enroll-step-heading")).to_have_text("Step 2 of 2: Course choice")
  await expect(page.get_by_test_id("enroll-status")).to_have_text("Details saved.")
  await expect(page.get_by_test_id("enroll-confirm")).to_have_accessible_name("Enroll")
  assert await page.locator('input[name="course"]:checked').count() == 0


async def _expect_confirmation(page, title):
  heading = page.get_by_test_id(TARGET)
  await expect(heading).to_have_text(confirmation(title))
  await expect(heading).to_have_accessible_name(confirmation(title))
  await expect(heading).to_be_focused()
  await expect(page.get_by_test_id("enroll-success")).to_have_text("Thank you, Maya Ortiz.")
  await expect(page.locator("main form")).to_have_count(0)
  await expect(page.locator("main input, main select, main textarea")).to_have_count(0)
  await expect(page.get_by_test_id("enroll-confirm")).to_have_count(0)
  await expect(page.get_by_test_id("enroll-status")).to_have_count(0)
  await expect(page).to_have_title("Enroll | Halden Academy")
  assert urlsplit(page.url).path == "/enroll"


def test_cp_sem_074_acquire_pair(course_spa, course_browser, tmp_path):
  """Produce ordinary D1 clean/seeded runs with the contextual submit action."""
  _, browser = course_browser

  async def acquire():
    for label, profile, title in (("clean", CLEAN, VISUAL), ("seeded", PROFILE, DATA)):
      async with open_course_portal_run(
        browser, base_url=course_spa.base_url, profile=profile, target_state="enroll",
      ) as run:
        page = run.page
        await _reach_course_choice(page)
        await page.get_by_role("radio", name=VISUAL, exact=True).check()
        await expect(page.get_by_test_id("enroll-confirm")).to_have_accessible_name(f"Enroll in {VISUAL}")

        async def settled():
          await _expect_confirmation(page, title)

        await capture_transition(
          page, tmp_path / CASE / label,
          source_name="enroll-course-choice-visual-design",
          source_selectors=['#choose-visual-design:checked', '[data-testid="enroll-confirm"]'],
          trigger_testid="enroll-confirm", action_text=f"activate Enroll in {VISUAL}",
          destination_name="enroll-confirmation", wait_for=settled,
        )

  run_async(course_browser, acquire())


def test_contextual_submit_and_backward_dependency(course_spa, course_browser):
  _, browser = course_browser

  async def exercise(profile, course, expected_heading):
    async with open_course_portal_run(
      browser, base_url=course_spa.base_url, profile=profile,
      target_state="course",
    ) as run:
      page = run.page
      if course == DATA:
        # The alternative request follows a legitimate withdrawal from the existing course.
        await page.get_by_test_id("leave-course").click()
        await page.get_by_test_id("leave-dialog-confirm").click()
        await expect(page.get_by_test_id("enrolled-course-data-analysis")).to_have_count(0)
      await page.get_by_role("navigation", name="Main").get_by_role("link", name="Enroll", exact=True).click()
      await expect(page).to_have_title("Enroll | Halden Academy")
      await _reach_course_choice(page)
      radio = page.get_by_role("radio", name=course, exact=True)
      await radio.check()
      await expect(radio).to_be_checked()
      submit = page.get_by_test_id("enroll-confirm")
      await expect(submit).to_have_text(f"Enroll in {course}")
      await expect(submit).to_have_accessible_name(f"Enroll in {course}")
      source = await page.content()
      await submit.click()
      await _expect_confirmation(page, expected_heading)
      await page.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
      # Only in-memory observations; no benchmark artifacts are written.
      with Image.open(io.BytesIO(await page.screenshot(animations="disabled"))) as screenshot:
        pixels = screenshot.convert("RGB")
      return source, {
        "html": await page.content(),
        "ax": await page.locator("body").aria_snapshot(),
        "pixels": pixels,
      }

  clean_source, clean = run_async(course_browser, exercise(CLEAN, VISUAL, VISUAL))
  seeded_source, seeded = run_async(course_browser, exercise(PROFILE, VISUAL, DATA))
  _, alternative = run_async(course_browser, exercise(CLEAN, DATA, DATA))
  _, unaffected = run_async(course_browser, exercise(PROFILE, DATA, DATA))
  assert clean_source == seeded_source
  assert seeded["html"] == clean["html"].replace(confirmation(VISUAL), confirmation(DATA), 1)
  assert seeded["ax"] == clean["ax"].replace(confirmation(VISUAL), confirmation(DATA))
  # The clean alternative submits a different course but has the same destination evidence.
  for other in (alternative, unaffected):
    assert seeded["html"] == other["html"]
    assert seeded["ax"] == other["ax"]
    difference = ImageChops.difference(seeded["pixels"], other["pixels"])
    red, green, blue = difference.split()
    strongest = ImageChops.lighter(ImageChops.lighter(red, green), blue)
    assert sum(strongest.histogram()[3:]) <= 8


def test_selection_validation_and_other_course(course_spa, course_browser):
  _, browser = course_browser

  async def exercise():
    async with open_course_portal_run(
      browser, base_url=course_spa.base_url, profile=PROFILE, target_state="enroll",
    ) as run:
      page = run.page
      await _reach_course_choice(page)
      submit = page.get_by_test_id("enroll-confirm")
      await submit.click()
      await expect(page.locator("#course-choice-error")).to_have_text("Choose a course to enroll in.")
      await expect(page.get_by_test_id(TARGET)).to_have_count(0)
      await page.get_by_role("radio", name=VISUAL, exact=True).check()
      await expect(submit).to_have_accessible_name(f"Enroll in {VISUAL}")
      await page.locator("#choose-spanish").check()
      spanish = await page.locator('label[for="choose-spanish"]').inner_text()
      await expect(submit).to_have_accessible_name(f"Enroll in {spanish}")
      await expect(submit.locator('[lang="es"]')).to_have_text(spanish)
      await submit.click()
      await _expect_confirmation(page, spanish)
      await expect(page.get_by_test_id(TARGET).locator('[lang="es"]')).to_have_text(spanish)

  run_async(course_browser, exercise())


def test_existing_save_and_continue_and_validation_profiles(course_spa, course_browser):
  _, browser = course_browser

  async def exercise():
    for profile in (CLEAN, "course-portal-cp-sem-066"):
      async with open_course_portal_run(
        browser, base_url=course_spa.base_url, profile=profile, target_state="enroll",
      ) as run:
        page = run.page
        if profile == CLEAN:
          await _reach_course_choice(page)
        else:
          await fill_enrollment(page)
          await page.get_by_test_id("enroll-submit").click()
          await expect(page.get_by_test_id("enroll-status")).to_have_text("Details saved.")
          await expect(page.locator("#enroll-step-heading")).to_have_text("Step 1 of 2: Your details")
          await expect(page.get_by_test_id("enroll-confirm")).to_have_count(0)
        await expect(page.get_by_test_id(TARGET)).to_have_count(0)

    async with open_course_portal_run(
      browser, base_url=course_spa.base_url, profile="course-portal-cp-sem-051", target_state="enroll",
    ) as run:
      page = run.page
      await fill_enrollment(page, email="not-an-email")
      await page.get_by_test_id("enroll-submit").click()
      await expect(page.get_by_test_id("enroll-email-error")).to_have_text("Looks good!")
      await expect(page.get_by_test_id("enroll-email")).to_have_attribute("aria-invalid", "true")
      await expect(page.get_by_test_id(TARGET)).to_have_count(0)

    async with open_course_portal_run(
      browser, base_url=course_spa.base_url, profile="course-portal-cp-sem-071", target_state="enroll",
    ) as run:
      page = run.page
      await page.get_by_test_id("course-language-button").click()
      await page.get_by_test_id("language-option-de").click()
      await expect(page.get_by_test_id("course-language-button")).to_have_text("Spanish")
      await _reach_course_choice(page)
      await page.get_by_role("radio", name=VISUAL, exact=True).check()
      await page.get_by_test_id("enroll-confirm").click()
      await _expect_confirmation(page, VISUAL)

  run_async(course_browser, exercise())
