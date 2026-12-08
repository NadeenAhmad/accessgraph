"""Open one extension case in a visible browser for manual review.

The counterpart of scripts/benchmarks/inspect_case.py for the extension apps (that script and the Benchmark
Explorer only know Checkout and Booking, and were left unchanged). It builds and serves the case's app,
injects the case profile (or the clean profile with --clean) before the app loads, opens the case's
registry route and prints the tracker summary. Follow the printed interaction path for post-interaction
cases. Press Enter in the terminal to close.

  python -m extension.tools.open_case cp-sem-018
  python -m extension.tools.open_case fp-sem-027 --clean --skip-build
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

EXT = Path(__file__).resolve().parents[1]
APPS = {
  "cp": ("course-portal", "extension.scripts.course_portal.spa_process", "open_course_portal_spa",
         "__ACCESSGRAPH_COURSE_PORTAL_PROFILE__"),
  "fp": ("finance-portal", "extension.scripts.finance_portal.spa_process", "open_finance_spa",
         "__ACCESSGRAPH_FINANCE_PORTAL_PROFILE__"),
}


def tracker_row(case_id: str) -> dict:
  with open(EXT / "benchmarks" / "case-tracker-extension.csv", encoding="utf-8", newline="") as fh:
    for row in csv.DictReader(fh):
      if row["case_id"] == case_id:
        return row
  raise SystemExit(f"unknown case {case_id}")


def registry_route(app: str, row: dict) -> str:
  family = EXT / "registry" / app / "families" / f"{row['violation_type']}.json"
  if family.exists():
    for variant in json.loads(family.read_text(encoding="utf-8")).get("variants", []):
      if variant.get("variant_id") == row["case_id"]:
        routes = (variant.get("expected_state") or {}).get("routes") or []
        if routes:
          return routes[0]
  return "/"


def main() -> None:
  ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
  ap.add_argument("case_id")
  ap.add_argument("--clean", action="store_true", help="open the clean profile instead of the seeded one")
  ap.add_argument("--skip-build", action="store_true", help="reuse the existing dist/ build")
  ap.add_argument("--headless", action="store_true", help="no visible window (smoke test)")
  args = ap.parse_args()
  row = tracker_row(args.case_id)
  app, module, opener, profile_global = APPS[args.case_id[:2]]
  profile = f"{app}-clean" if args.clean else f"{app}-{args.case_id}"
  route = registry_route(app, row)
  open_spa = getattr(__import__(module, fromlist=[opener]), opener)

  print(f"{row['case_id']} [{row['status']}] {row['violation_type']} ({row['tier']}, {row['evidence_state']})")
  print(f"  {row['short_description']}")
  print(f"  Correct: {row['baseline']}")
  print(f"  Fault:   {row['mutation']}")
  print(f"  Path:    {row['interaction_path']}")
  print(f"  Profile: {profile}   Route: {route}")
  if row["status"] != "implemented":
    print("  Note: this case is not implemented; the profile activates no seed.")

  with open_spa(build=not args.skip_build) as spa, sync_playwright() as pw:
    browser = pw.chromium.launch(headless=args.headless)
    context = browser.new_context(viewport={"width": 1280, "height": 900})
    context.add_init_script(f"window.{profile_global} = {json.dumps(profile)};")
    page = context.new_page()
    page.goto(spa.base_url + route)
    print(f"  Opened: {page.url}  (title: {page.title()!r})")
    try:
      input("Browser open. Press Enter here to close... ")
    except (KeyboardInterrupt, EOFError):
      pass
    browser.close()


if __name__ == "__main__":
  main()
