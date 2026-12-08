"""Clean-vs-seeded checks for one benchmark case, on saved run artifacts.

1. Single fault: the rendered DOM snapshots of the same state differ only inside the declared target scope
   (elements carrying the given data-testid values and their descendants), plus explicitly allowed
   document-level fields (`title`, `lang`). With no scope, the two snapshots must be identical
   (used for the source state of graph cases, where only the resulting state may differ).
2. Syntax unchanged: axe-core reports the same violations (rule id + target) for both snapshots, so the
   planted fault is semantic, not a new syntax-level failure.

Snapshots are loaded as static HTML (no app scripts run, no network), so both sides are compared under
identical conditions. Usage:

  python -m extension.tools.check_case --clean-run RUN --seeded-run RUN --state STATE \
      [--scope-testid ID ...] [--scope-selector CSS ...] [--allow title,lang] [--json OUT]

STATE is a state directory name (state_0003) or a benchmark/focused state id from run_metadata.json.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

AXE_PATH = Path(__file__).resolve().parent / "node_modules" / "axe-core" / "axe.min.js"

SERIALIZE_JS = r"""
(selectors) => {
  const lines = [];
  const pathOf = (el) => {
    const parts = [];
    for (let n = el; n && n.nodeType === 1; n = n.parentElement) {
      let i = 0;
      for (let s = n.previousElementSibling; s; s = s.previousElementSibling) if (s.tagName === n.tagName) i++;
      parts.unshift(n.tagName.toLowerCase() + "[" + i + "]");
    }
    return parts.join(">");
  };
  const scopesOf = (el) => {
    const ids = [];
    for (let n = el; n && n.nodeType === 1; n = n.parentElement) {
      const t = n.getAttribute("data-testid");
      if (t) ids.push(t);
    }
    for (const sel of selectors) if (el.closest(sel)) ids.push("selector:" + sel);
    return ids;
  };
  for (const el of document.querySelectorAll("*")) {
    const p = pathOf(el), scopes = scopesOf(el);
    lines.push({ key: p + "|<" + el.tagName.toLowerCase() + ">", scopes });
    for (const a of [...el.attributes].sort((x, y) => x.name.localeCompare(y.name)))
      lines.push({ key: p + "|@" + a.name + "=" + a.value, scopes });
    let t = 0;
    for (const c of el.childNodes) {
      if (c.nodeType === 3 && c.textContent.trim()) {
        lines.push({ key: p + "|#text" + t + "=" + c.textContent.replace(/\s+/g, " ").trim(), scopes });
        t++;
      }
    }
  }
  return lines;
}
"""

DOCUMENT_FIELDS = {"title": "html[0]>head[0]>title[0]|", "lang": "html[0]|@lang="}


def resolve_state(run: Path, state: str) -> Path:
  direct = run / "states" / state
  if direct.is_dir():
    return direct
  meta = json.loads((run / "run_metadata.json").read_text(encoding="utf-8"))
  for entry in meta.get("states", []):
    if state in {entry.get("benchmark_state_id"), entry.get("focused_state_name"), entry.get("state_id")}:
      return run / "states" / entry["state_id"]
  raise SystemExit(f"state {state!r} not found in {run}")


def snapshot(page, html: str, selectors=()) -> tuple[list[dict], list[tuple[str, str]]]:
  page.set_content(html, wait_until="domcontentloaded")
  lines = page.evaluate(SERIALIZE_JS, list(selectors))
  page.add_script_tag(path=str(AXE_PATH))
  result = page.evaluate("async () => await axe.run(document, {resultTypes: ['violations']})")
  violations = sorted(
    (v["id"], json.dumps(node["target"])) for v in result["violations"] for node in v["nodes"]
  )
  return lines, violations


def check_pair(clean_run, seeded_run, state, scope_testids=(), allow=(), scope_selectors=()) -> dict:
  clean_dir = resolve_state(Path(clean_run), state)
  seeded_dir = resolve_state(Path(seeded_run), state)
  with sync_playwright() as pw:
    browser = pw.chromium.launch()
    page = browser.new_page(java_script_enabled=True)
    page.route("**/*", lambda route: route.abort())
    clean_lines, clean_axe = snapshot(page, (clean_dir / "dom.html").read_text(encoding="utf-8"), scope_selectors)
    seeded_lines, seeded_axe = snapshot(page, (seeded_dir / "dom.html").read_text(encoding="utf-8"), scope_selectors)
    browser.close()

  clean_keys = {line["key"]: line["scopes"] for line in clean_lines}
  seeded_keys = {line["key"]: line["scopes"] for line in seeded_lines}
  changed = [("clean", k, s) for k, s in clean_keys.items() if k not in seeded_keys]
  changed += [("seeded", k, s) for k, s in seeded_keys.items() if k not in clean_keys]
  allowed_prefixes = [DOCUMENT_FIELDS[name] for name in allow]
  scope = set(scope_testids) | {"selector:" + sel for sel in scope_selectors}

  def inside(key: str, scopes: list[str]) -> bool:
    return bool(scope.intersection(scopes)) or any(key.startswith(p) for p in allowed_prefixes)

  outside = [f"{side}: {key}" for side, key, scopes in changed if not inside(key, scopes)]
  axe_clean_only = sorted(set(clean_axe) - set(seeded_axe))
  axe_seeded_only = sorted(set(seeded_axe) - set(clean_axe))
  report = {
    "state": state,
    "clean_state_dir": str(clean_dir),
    "seeded_state_dir": str(seeded_dir),
    "scope_testids": sorted(scope),
    "allow": list(allow),
    "dom_changed_lines": [f"{side}: {key}" for side, key, _ in changed],
    "dom_changes_outside_scope": outside,
    "axe_violations_clean_only": axe_clean_only,
    "axe_violations_seeded_only": axe_seeded_only,
  }
  report["single_fault"] = not outside and (bool(changed) == bool(scope or allow))
  report["axe_equal"] = not axe_clean_only and not axe_seeded_only
  report["pass"] = report["single_fault"] and report["axe_equal"]
  return report


def main() -> None:
  ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
  ap.add_argument("--clean-run", required=True)
  ap.add_argument("--seeded-run", required=True)
  ap.add_argument("--state", required=True)
  ap.add_argument("--scope-testid", action="append", default=[])
  ap.add_argument("--scope-selector", action="append", default=[], help="CSS selector; element and descendants are in scope")
  ap.add_argument("--allow", default="", help="comma list of document fields: title,lang")
  ap.add_argument("--json")
  args = ap.parse_args()
  allow = tuple(a for a in args.allow.split(",") if a)
  unknown = set(allow) - set(DOCUMENT_FIELDS)
  if unknown:
    raise SystemExit(f"unknown --allow fields: {sorted(unknown)}")
  report = check_pair(args.clean_run, args.seeded_run, args.state, args.scope_testid, allow, args.scope_selector)
  text = json.dumps(report, indent=2, ensure_ascii=False)
  if args.json:
    Path(args.json).write_text(text + "\n", encoding="utf-8")
  print(text)
  sys.exit(0 if report["pass"] else 1)


if __name__ == "__main__":
  main()
