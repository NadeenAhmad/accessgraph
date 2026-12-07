"""D5 extra: would a rule checker flag the violations the expert confirmed on the real apps? Runs
axe-core on the recorded screen of every exported D5 item and records which rules flag the judged element. Free (no
model calls).

  python -m eval.d5_axe run [ITEM ...]   # -> results/d5/axe/axe_items.json (axe results only, no expert labels)
  python -m eval.d5_axe score LABELS.csv # counts over the confirmed violations; LABELS.csv (item_id, final_label)
                                         # stays outside the repo, the per-item table is written next to it

axe-core: the version Rampa's harness ships (4.14.0, as in D3/D6), default configuration (every rule it enables by
default). Screen: the recorded DOM of the judged state with its scripts removed (the app cannot re-render it), loaded
at the recorded URL while the app is served for its styles, images and fonts; 1280 x 800, as the review site's
recorded screens; requests to other sites (web fonts, pictures) are left out. Element: the judged element's xpath on that DOM (its CSS selector if the xpath finds nothing).

Reading, per item: a result counts for the item when it is on the judged element or inside it (page-level items,
the title and the page language: anywhere on the page), and it is "same criterion" when one of the rule's WCAG tags
is a criterion of the item's type (eval/d5_site.QUESTIONS). axe-core's `violations` are definite failures, its
`incomplete` results need human review.
"""
from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from eval.paths import RAMPA

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "results" / "d5" / "export165"
RUNS = ROOT / "runs" / "w4a-d5"
OUT = ROOT / "results" / "d5" / "axe"
AXE = RAMPA / "bench" / "node_modules" / "axe-core"
AXE_VERSION = "4.14.0"
PAGE_LEVEL = {"page-title-not-descriptive", "lang-mismatch"}

RUN_JS = """async ({src, xpath, selector}) => {
  (0, eval)(src);
  let el = xpath ? document.evaluate(xpath, document, null, 9, null).singleNodeValue : null;
  if (!el && selector) { const all = document.querySelectorAll(selector); if (all.length === 1) el = all[0]; }
  const res = await axe.run(document, {resultTypes: ['violations', 'incomplete']});
  const out = {axe: axe.version, found: !!el, text: el ? (el.innerText || el.getAttribute('alt') || '').slice(0, 80) : '',
               on_element: [], page: []};
  for (const [kind, list] of [['violation', res.violations], ['review', res.incomplete]]) {
    for (const r of list) {
      out.page.push({rule: r.id, kind, tags: r.tags, nodes: r.nodes.length});
      for (const n of r.nodes) {
        const t = n.target[0];
        let node = null;
        try { node = typeof t === 'string' ? document.querySelector(t) : null; } catch (e) {}
        if (el && node && (node === el || el.contains(node)))
          out.on_element.push({rule: r.id, kind, tags: r.tags, where: node === el ? 'element' : 'inside',
                               target: n.target.flat().join(' '), summary: (n.failureSummary || '').slice(0, 300)});
      }
    }
  }
  return out;
}"""


def criteria(ctype: str) -> set[str]:
  """WCAG criteria of the item's type, as axe-core tags (2.4.6 -> wcag246)."""
  from eval.d5_site import QUESTIONS
  return {"wcag" + c.replace(".", "") for c in re.findall(r"\b(\d\.\d\.\d+)\b", QUESTIONS[ctype][1])}


def _items() -> list[dict]:
  with (SRC / "key_do_not_share.csv").open(encoding="utf-8") as stream:
    return [{"item_id": r["item_id"], "app": r["app"], "type": r["type"]} for r in csv.DictReader(stream)]


def run(only: list[str]) -> None:
  from playwright.sync_api import sync_playwright
  from eval.d5 import serve
  assert json.loads((AXE / "package.json").read_text())["version"] == AXE_VERSION, "axe-core is not the pinned version"
  src = (AXE / "axe.min.js").read_text(encoding="utf-8")
  OUT.mkdir(parents=True, exist_ok=True)
  path = OUT / "axe_items.json"
  done = json.loads(path.read_text()) if path.exists() else {}  # cached: a re-run only checks what is missing
  todo = [i for i in _items() if (i["item_id"] in only if only else i["item_id"] not in done)]
  by_app = defaultdict(list)
  for item in todo:
    by_app[item["app"]].append(item)
  for app, items in sorted(by_app.items()):
    print(f"{app}: {len(items)} items", flush=True)
    with serve(app), sync_playwright() as pw:
      browser = pw.chromium.launch()
      for item in items:
        ev = json.loads((SRC / "items" / item["item_id"] / "evidence.json").read_text(encoding="utf-8"))
        state = ev["state_id"]
        ref = (ev.get("element_refs") or [{}])[0]
        folder = RUNS / app / "explore" / "states" / state
        url = json.loads((folder / "metadata.json").read_text())["url"]
        dom = (folder / "dom.html").read_text(encoding="utf-8", errors="ignore")
        dom = re.sub(r"<script\b[^>]*>.*?</script\s*>", "", dom, flags=re.S | re.I)  # the app must not re-render it
        dom = re.sub(r"<noscript\b[^>]*>.*?</noscript\s*>", "", dom, flags=re.S | re.I)
        page = browser.new_context(viewport={"width": 1280, "height": 800}).new_page()

        def route(r):  # one argument only: Playwright passes the request too if the handler takes two
          if r.request.is_navigation_request() and r.request.frame == page.main_frame:
            r.fulfill(status=200, content_type="text/html; charset=utf-8", body=dom)
          elif r.request.url.startswith(("http://127.0.0.1", "http://localhost")):
            r.continue_()
          else:  # other sites (web fonts, pictures): left out so that the check does not depend on the network
            r.abort()
        page.route("**/*", route)
        page.goto(url, wait_until="domcontentloaded")
        try:  # styles, images and fonts of the app; a slow one does not hold the check up
          page.wait_for_load_state("load", timeout=15000)
        except Exception:  # noqa: BLE001
          pass
        page.wait_for_timeout(300)
        page.unroute("**/*")
        xpath = "" if item["type"] in PAGE_LEVEL else ref.get("xpath") or ""
        selector = "" if item["type"] in PAGE_LEVEL else ref.get("selector") or ""
        res = page.evaluate(RUN_JS, {"src": src, "xpath": xpath, "selector": selector})
        page.context.close()
        done[item["item_id"]] = {**item, "state": state, "url": url, "page_level": item["type"] in PAGE_LEVEL,
                                 "criteria": sorted(criteria(item["type"])), **res}
        flag = "page" if item["type"] in PAGE_LEVEL else ("found" if res["found"] else "ELEMENT NOT FOUND")
        print(f"  {item['item_id']} {item['type']}: {flag}; {len(res['on_element'])} on element", flush=True)
        path.write_text(json.dumps(done, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
      browser.close()
  print(f"{len(done)} items in {path}")


def reading(r: dict) -> str:
  """What axe-core says about the judged element (or, for page-level items, the page) for this item."""
  crit = set(r["criteria"])
  hits = [h for h in (r["page"] if r["page_level"] else r["on_element"]) if crit & set(h["tags"])]
  if any(h["kind"] == "violation" for h in hits):
    return "same criterion: failure"
  if hits:
    return "same criterion: needs review"
  if not r["page_level"] and r["on_element"]:
    return "other criterion or best practice only"
  return "nothing"


def score(labels_path: str) -> None:
  axe = json.loads((OUT / "axe_items.json").read_text(encoding="utf-8"))
  with open(labels_path, encoding="utf-8") as stream:
    labels = {r["item_id"]: r["final_label"] for r in csv.DictReader(stream)}
  confirmed = [axe[i] for i, lab in labels.items() if lab == "violation"]
  missing = [r["item_id"] for r in confirmed if not r["page_level"] and not r["found"]]
  per_item = [(r["item_id"], r["type"], reading(r),
               "; ".join(sorted({f"{h['rule']} ({h['kind']}, {h['where']})" for h in r["on_element"]})) or
               ("; ".join(sorted({f"{h['rule']} ({h['kind']})" for h in r["page"] if set(r["criteria"]) & set(h["tags"])}))
                if r["page_level"] else ""))
              for r in confirmed]
  counts = Counter(p[2] for p in per_item)
  by_type = defaultdict(Counter)
  for p in per_item:
    by_type[p[1]][p[2]] += 1
  rules = Counter(h["rule"] for r in confirmed for h in r["on_element"])
  order = ["same criterion: failure", "same criterion: needs review", "other criterion or best practice only", "nothing"]
  lines = ["# D5: axe-core on the confirmed violations", "",
           f"axe-core {AXE_VERSION} (the version in Rampa's harness, as in D3/D6), default rules, on the recorded screen "
           "of each item (eval/d5_axe.py). Items: the D5 study items whose final expert label (after adjudication) is "
           f"a violation: {len(confirmed)}. Element items count results on the judged element or inside it; page-level "
           "items (title, language) count results anywhere on the page.", "",
           "| What axe-core reports | Items |", "|---|---|"]
  lines += [f"| {k} | {counts.get(k, 0)} |" for k in order]
  lines += ["", "| Type | " + " | ".join(order) + " |", "|---|" + "---|" * len(order)]
  lines += [f"| {t} ({sum(c.values())}) | " + " | ".join(str(c.get(k, 0)) for k in order) + " |" for t, c in sorted(by_type.items())]
  lines += ["", "Rules with a result on a judged element (any criterion): " +
            (", ".join(f"{k} {v}" for k, v in rules.most_common()) or "none")]
  same = [(r["item_id"], h) for r in confirmed for h in (r["page"] if r["page_level"] else r["on_element"])
          if set(r["criteria"]) & set(h["tags"])]
  if same:  # what the same-criterion results say, to check that they are about the confirmed problem
    lines += ["", "Same-criterion results, what axe-core says:"]
    lines += [f"- {i}: {h['rule']} ({h['kind']}): " + " ".join((h.get("summary") or "").split("\n")[1:2]).strip()
              for i, h in same]
  if missing:
    lines += ["", f"Judged element not found on the rebuilt screen: {len(missing)} ({', '.join(missing)})."]
  (OUT / "SUMMARY.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
  private = Path(labels_path).with_name("axe-on-confirmed-violations.csv")
  with private.open("w", newline="", encoding="utf-8") as stream:
    w = csv.writer(stream)
    w.writerow(["item_id", "type", "axe_reading", "axe_results"])
    w.writerows(per_item)
  private.chmod(0o600)
  print("\n".join(lines))
  print(f"\nper item (private): {private}")


if __name__ == "__main__":
  if sys.argv[1] == "run":
    run(sys.argv[2:])
  else:
    score(sys.argv[2])
