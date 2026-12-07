"""D1 tables (free): every system's results on the 303 seeded violations and their unmodified counterparts.

  python -m eval.d1_report            # -> results/d1/REPORT.md, results/d1/report.json

Systems (whatever exists in results/d1):
- AccessGraph runs: predictions/ag-*.csv (eval/d1.py judge), one row per gold row.
- Baselines on recorded states (eval/d1.py baseline ...): <tool>/<model>/<case>.json with `prediction`
  (Rampa: `predictions.default` and `.review`), and rule_tools/<tool>.csv (`flagged`); "any rule tool" is their union.

Groups: state-local cases (direction none) and transition-dependent forward cases, each with its counterparts.
Recall = share of seeded violations predicted `violation` (strict: uncertain and not judged count as missed), over
the cases a system has an output for (column "Covered": a tool that does not cover a type, or a case without a
recorded state, has none). False alarms = share of counterparts predicted `violation`, likewise. A counterpart that no system output covers (e.g. no
candidate on the clean element) counts as not flagged. Differences AccessGraph minus baseline on the same cases:
95% CI from a bootstrap over cases (10,000), two-sided paired permutation test, Holm within each measure and group.
"""
from __future__ import annotations

import csv
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
  sys.path.insert(0, str(ROOT))

from eval.predictions import read_gold  # noqa: E402
from eval.stats import holm  # noqa: E402

D1 = ROOT / "results" / "d1"
RULE_TOOLS = ("axe", "alfa", "qualweb", "ibm", "pa11y")
SEED = 20261207


def systems() -> dict[str, dict[str, str]]:
  out: dict[str, dict[str, str]] = {}
  for path in sorted((D1 / "predictions").glob("*.csv")) + sorted((ROOT / "results" / "d1-forward" / "predictions").glob("*.csv")):
    with path.open(encoding="utf-8") as stream:
      out[path.stem] = {r["case_id"]: r["prediction"] for r in csv.DictReader(stream)}
  for tool_dir in sorted(p for p in D1.iterdir() if p.is_dir() and p.name not in ("predictions", "scores", "explore",
                                                                                     "rule_tools", "cache")):
    for model_dir in sorted(p for p in tool_dir.iterdir() if p.is_dir()):
      preds: dict[str, dict[str, str]] = defaultdict(dict)
      for path in model_dir.glob("*.json"):
        r = json.loads(path.read_text(encoding="utf-8"))
        if "case_id" not in r:
          continue
        if isinstance(r.get("predictions"), dict):
          for reading, value in r["predictions"].items():
            preds[f"{tool_dir.name}-{reading}"][r["case_id"]] = value
        elif r.get("prediction"):
          preds[tool_dir.name][r["case_id"]] = r["prediction"]
      for name, values in preds.items():
        out[f"{name}__{model_dir.name}"] = values
  union: dict[str, str] = {}
  for tool in RULE_TOOLS:
    path = D1 / "rule_tools" / f"{tool}.csv"
    if path.exists():
      with path.open(encoding="utf-8") as stream:
        rows = {r["case_id"]: ("violation" if r["flagged"] == "1" else "no_violation") for r in csv.DictReader(stream)}
      out[f"rule-{tool}"] = rows
      for cid, value in rows.items():
        if value == "violation" or cid not in union:
          union[cid] = value
  if union:
    out["rule-any"] = union
  return out


def hit(pred: str | None) -> int:
  return int(pred == "violation")


def boot_diff(pairs: list[tuple[int, int]], reps: int = 10000) -> tuple[float, float]:
  rng = random.Random(SEED)
  n = len(pairs)
  diffs = []
  for _ in range(reps):
    sample = [pairs[rng.randrange(n)] for _ in range(n)]
    diffs.append(sum(a - b for a, b in sample) / n)
  diffs.sort()
  return diffs[int(0.025 * reps)], diffs[int(0.975 * reps) - 1]


def perm_p(pairs: list[tuple[int, int]], reps: int = 10000) -> float:
  rng = random.Random(SEED)
  observed = abs(sum(a - b for a, b in pairs))
  extreme = 0
  for _ in range(reps):
    total = sum((a - b) if rng.random() < 0.5 else (b - a) for a, b in pairs)
    extreme += abs(total) >= observed
  return (extreme + 1) / (reps + 1)


def main() -> int:
  gold = read_gold(D1 / "gold.csv")
  preds = systems()
  groups = {"state-local": lambda g: g.direction == "none", "forward (transition)": lambda g: g.direction == "forward",
            "all": lambda g: True}
  main_names = [n for n in preds if n.startswith("ag-main")]
  reference = main_names[0] if main_names else None
  lines = ["# D1: results", "", f"Gold rows: {len(gold)} ({Counter(g.expected for g in gold)}); systems: {len(preds)}.",
           ""]
  report: dict = {"systems": {}, "tests": {}}
  for group, keep in groups.items():
    pos = [g for g in gold if keep(g) and g.expected == "violation"]
    neg = [g for g in gold if keep(g) and g.expected == "no_violation"]
    lines += [f"## {group}: {len(pos)} seeded violations, {len(neg)} counterparts", "",
              "| System | Recall | False alarms | Covered (pos/neg) |", "|---|---|---|---|"]
    for name, p in sorted(preds.items()):
      cpos, cneg = [g for g in pos if g.case_id in p], [g for g in neg if g.case_id in p]
      rec = sum(hit(p.get(g.case_id)) for g in cpos) / len(cpos) if cpos else float("nan")
      fa = sum(hit(p.get(g.case_id)) for g in cneg) / len(cneg) if cneg else float("nan")
      cov = (len(cpos), len(cneg))
      report["systems"].setdefault(name, {})[group] = {"recall": rec, "false_alarms": fa, "covered": cov}
      lines.append(f"| {name} | {rec:.3f} | {fa:.3f} | {cov[0]}/{cov[1]} |")
    if reference:
      for measure, items in (("recall", pos), ("false_alarms", neg)):
        tests, raw = {}, {}
        for name, p in preds.items():
          if name.startswith("ag-main"):
            continue
          shared = [g for g in items if g.case_id in p]
          if not shared:
            continue
          pairs = [(hit(preds[reference].get(g.case_id)), hit(p.get(g.case_id))) for g in shared]
          lo, hi = boot_diff(pairs)
          raw[name] = perm_p(pairs)
          tests[name] = {"n": len(pairs), "diff": sum(a - b for a, b in pairs) / len(pairs), "ci": (lo, hi)}
        adjusted = holm(raw) if raw else {}
        for name in tests:
          tests[name]["p_holm"] = adjusted[name]
        report["tests"][f"{group}|{measure}"] = tests
        if tests:
          lines += ["", f"{reference} minus baseline, {measure} ({group}):", "",
                    "| Baseline | n | Difference | 95% CI | p (Holm) |", "|---|---|---|---|---|"]
          lines += [f"| {n} | {t['n']} | {t['diff']:+.3f} | {t['ci'][0]:+.3f} to {t['ci'][1]:+.3f} | {t['p_holm']:.3f} |"
                    for n, t in sorted(tests.items())]
    lines.append("")
  runs = sorted(main_names)
  if len(runs) > 1:
    from eval.stats import fleiss_kappa, flip_rate, mean_sd
    lines += [f"## Repeatability: {len(runs)} runs of AccessGraph", "", "| Group | Recall mean (SD) | False alarms mean (SD) |",
              "|---|---|---|"]
    for group, keep in groups.items():
      pos = [g for g in gold if keep(g) and g.expected == "violation"]
      neg = [g for g in gold if keep(g) and g.expected == "no_violation"]
      rec = mean_sd([sum(hit(preds[r].get(g.case_id)) for g in pos) / len(pos) for r in runs])
      fa = mean_sd([sum(hit(preds[r].get(g.case_id)) for g in neg) / len(neg) for r in runs])
      lines.append(f"| {group} | {rec[0]:.3f} ({rec[1]:.3f}) | {fa[0]:.3f} ({fa[1]:.3f}) |")
    labels = [[preds[r].get(g.case_id, "not_applicable") for r in runs] for g in gold]
    kappa = fleiss_kappa(labels)
    flips = flip_rate([[preds[r].get(g.case_id, "not_applicable") for g in gold] for r in runs])
    report["repeatability"] = {"runs": runs, "fleiss_kappa": kappa, "flip_rate": flips}
    lines += ["", f"Fleiss' kappa over the {len(runs)} runs (all {len(gold)} rows, verdicts): {kappa:.3f}; "
              f"share of rows whose verdict changes across runs: {flips:.3f}.", ""]
  (D1 / "REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
  (D1 / "report.json").write_text(json.dumps(report, indent=1, default=str) + "\n", encoding="utf-8")
  print("\n".join(lines))
  return 0


if __name__ == "__main__":
  raise SystemExit(main())
