"""D5 / RQ4 from the expert labels (free): precision of AccessGraph's violation verdicts, negative predictive value,
the shares of confirmed violations beyond the initial state and depending on a transition, and labeller agreement.

  python -m eval.d5_rq4 LABELS.csv MAIN_DIR SHARED_DIR [SHARED_DIR ...]

LABELS.csv: the adjudicated labels (item_id, final_label; private, outside the repo). MAIN_DIR / SHARED_DIR: the
labellers' exported answers (<item>.json; private). Writes only aggregate numbers to results/d5/RQ4.md.

Weights (results/d5/export165/key_do_not_share.csv): `sample_weight` = candidates one judged item stands for
(stratified sample of 600 from 79,162), `export_weight` = judged items one study item stands for (violation verdicts
1, the others 537/100). Weighted figures use their product; "can't tell" labels are left out of every ratio and
counted apart. Agreement: each labeller's own blind answers (the main labeller's three confirmed corrections
included), three categories; Cohen's kappa per pair, Fleiss' kappa when three or more labellers answered all items.
"""
from __future__ import annotations

import csv
import json
import math
import random
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KEY = ROOT / "results" / "d5" / "export165" / "key_do_not_share.csv"
OUT = ROOT / "results" / "d5" / "RQ4.md"
CORRECTIONS = {"D5-236": "no_violation", "D5-297": "no_violation", "D5-164": "no_violation"}  # main labeller, confirmed
CATS = ("violation", "no_violation", "cannot_tell")


def answers(folder: str) -> dict[str, str]:
  out = {}
  for path in Path(folder).glob("D5-*.json"):
    out[path.stem] = json.loads(path.read_text(encoding="utf-8"))["answer"]
  return out


def cohen(a: list[str], b: list[str]) -> float:
  n = len(a)
  po = sum(x == y for x, y in zip(a, b)) / n
  ca, cb = Counter(a), Counter(b)
  pe = sum(ca[c] * cb[c] for c in CATS) / n / n
  return (po - pe) / (1 - pe) if pe < 1 else 1.0


def fleiss(rows: list[list[str]]) -> float:
  n, k = len(rows), len(rows[0])
  counts = [Counter(r) for r in rows]
  p_i = [(sum(c[x] ** 2 for x in CATS) - k) / (k * (k - 1)) for c in counts]
  p_j = [sum(c[x] for c in counts) / (n * k) for x in CATS]
  pbar, pe = sum(p_i) / n, sum(p ** 2 for p in p_j)
  return (pbar - pe) / (1 - pe) if pe < 1 else 1.0


def ratio(items: list[dict], hit: str, weight: str | None) -> tuple[float, float, int, int]:
  """Share of `hit` among the definite labels; (weighted share, unweighted share, hits, definite)."""
  definite = [i for i in items if i["label"] in ("violation", "no_violation")]
  hits = [i for i in definite if i["label"] == hit]
  w = lambda xs: sum(i[weight] for i in xs) if weight else len(xs)  # noqa: E731
  return (w(hits) / w(definite) if definite else math.nan, len(hits) / len(definite) if definite else math.nan,
          len(hits), len(definite))


def boot(items: list[dict], hit: str, weight: str, reps: int = 10000) -> tuple[float, float]:
  rng = random.Random(20261207)
  vals = []
  for _ in range(reps):
    sample = [rng.choice(items) for _ in items]
    vals.append(ratio(sample, hit, weight)[0])
  vals = sorted(v for v in vals if not math.isnan(v))
  return vals[int(0.025 * len(vals))], vals[int(0.975 * len(vals)) - 1]


def main(labels_csv: str, main_dir: str, shared_dirs: list[str]) -> None:
  with KEY.open(encoding="utf-8") as stream:
    key = {r["item_id"]: r for r in csv.DictReader(stream)}
  with open(labels_csv, encoding="utf-8") as stream:
    labels = {r["item_id"]: r["final_label"] for r in csv.DictReader(stream)}
  items = []
  for iid, label in labels.items():
    k = key[iid]
    items.append({"id": iid, "label": label, "ag": k["ag_decision"], "direction": k["direction"],
                  "depth": int(k["depth"]), "w": float(k["sample_weight"]) * float(k["export_weight"])})
  flagged = [i for i in items if i["ag"] == "violation"]
  others = [i for i in items if i["ag"] != "violation"]
  lines = ["# D5 / RQ4: expert-confirmed results (adjudicated labels)", "",
           f"Items: {len(items)} ({len(flagged)} violation verdicts, {len(others)} others: "
           f"{dict(Counter(i['ag'] for i in others))}). Final labels: {dict(Counter(i['label'] for i in items))}.", "",
           "| Measure | Weighted to all candidates | Unweighted | 95% CI (weighted, bootstrap) |", "|---|---|---|---|"]
  wp, up, h, d = ratio(flagged, "violation", "w")
  lo, hi = boot(flagged, "violation", "w")
  ct = sum(1 for i in flagged if i["label"] == "cannot_tell")
  lines.append(f"| Precision of violation verdicts | {wp:.3f} | {up:.3f} ({h}/{d}; {ct} can't tell) | {lo:.3f}-{hi:.3f} |")
  bound = h / (d + 1)
  lines.append(f"| Precision, the excluded read-aloud item counted as a false positive | | {bound:.3f} ({h}/{d + 1}) | |")
  for direction in ("state-local", "backward", "forward-link", "forward-button/widget"):
    sub = [i for i in flagged if i["direction"] == direction]
    if sub:
      wp, up, h, d = ratio(sub, "violation", "w")
      lines.append(f"| Precision, {direction} | {wp:.3f} | {up:.3f} ({h}/{d}) | |")
  wn, un, h, d = ratio(others, "no_violation", "w")
  lo, hi = boot(others, "no_violation", "w")
  ct = sum(1 for i in others if i["label"] == "cannot_tell")
  lines.append(f"| Negative predictive value (other verdicts) | {wn:.3f} | {un:.3f} ({h}/{d}; {ct} can't tell) | "
               f"{lo:.3f}-{hi:.3f} |")
  confirmed = [i for i in items if i["label"] == "violation"]
  tw = sum(i["w"] for i in confirmed)
  deep = sum(i["w"] for i in confirmed if i["depth"] >= 1) / tw
  trans = sum(i["w"] for i in confirmed if i["direction"] != "state-local") / tw
  cf = [i for i in confirmed if i["ag"] == "violation"]
  lines += ["", f"Confirmed violations: {len(confirmed)} ({len(cf)} among AccessGraph's violation verdicts, "
            f"{len(confirmed) - len(cf)} among its other verdicts = missed).",
            f"- Among the confirmed violations, weighted to all candidates: {deep:.1%} lie at depth 1 or more, "
            f"{trans:.1%} depend on a transition.",
            f"- Among confirmed violation verdicts only (unweighted): depth >= 1: "
            f"{sum(i['depth'] >= 1 for i in cf)}/{len(cf)}; by direction {dict(Counter(i['direction'] for i in cf))}."]
  raters = {"main": answers(main_dir)}
  raters["main"].update({k: v for k, v in CORRECTIONS.items() if k in raters["main"]})
  for n, folder in enumerate(shared_dirs, 1):
    raters[f"shared{n}"] = answers(folder)
  shared_items = sorted(set.intersection(*(set(r) for r in raters.values())))
  lines += ["", f"Agreement on the {len(shared_items)} items every labeller answered (blind answers, 3 categories):"]
  names = list(raters)
  for a in names:
    for b in names:
      if a < b:
        xa, xb = [raters[a][i] for i in shared_items], [raters[b][i] for i in shared_items]
        same = sum(x == y for x, y in zip(xa, xb))
        lines.append(f"- {a} vs {b}: Cohen's kappa {cohen(xa, xb):.3f}; same answer {same}/{len(shared_items)}")
  if len(names) >= 3:
    lines.append(f"- Fleiss' kappa ({len(names)} labellers): "
                 f"{fleiss([[raters[r][i] for r in names] for i in shared_items]):.3f}")
  OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
  print("\n".join(lines))


if __name__ == "__main__":
  main(sys.argv[1], sys.argv[2], sys.argv[3:])
