"""D1, our seeded benchmark: 303 seeded violations and, for each, the same element in the
unmodified application as the no-violation counterpart.

  python -m eval.d1 cases                      # results/d1/cases.csv: the 303 cases (free)
  python -m eval.d1 acquire [--app checkout|booking|ext|all]   # captures, seeded and clean (free, no LLM)
  python -m eval.d1 link                       # results/d1/gold.csv + links.jsonl (free)
  python -m eval.d1 judge --stage d1 --tag main-r1 [--dry-run] # AG-main via eval/dev_judge.py (paid)

Cases: every case the dataset's two trackers mark `implemented` (benchmarks/case-tracker.csv and
extension/benchmarks/case-tracker-extension.csv, snapshot e28d8039), minus co-sem-092, whose own review says it may
not be a violation. 286 of them pass the dataset's artifact check; the 17 Booking cases whose check is still under
review are included as they are.

Capture, linking and scoring are those of the dev set (eval/dev_acquire.py, eval/dev_link.py, eval/ext_eval.py),
with runs in runs/w4a-d1 and results in results/d1. Labels: `graph_context_needed` from the registry (labelled by two
authors together); a transition-dependent case's direction follows from its type.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
import subprocess
import sys
import time
from dataclasses import asdict, fields
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
  sys.path.insert(0, str(ROOT))

RUNS = ROOT / "runs" / "w4a-d1"
RESULTS = ROOT / "results" / "d1"
TRACKERS = (ROOT / "benchmarks" / "case-tracker.csv", ROOT / "extension" / "benchmarks" / "case-tracker-extension.csv")
EXCLUDED = {"co-sem-092": "the dataset's own review: the heading may reasonably name the section's topic"}
PREFIX_APP = {"co": "checkout-flow", "bs": "booking-scheduler", "cp": "course-portal", "fp": "finance-portal",
              "tm": "task-manager"}
RUN_FOLDER = {"checkout-flow": "checkout", "booking-scheduler": "booking"}
EXT_TESTS = {"cp": "course_portal", "fp": "finance_portal", "tm": "task_manager"}
BACKWARD = {"page-title-not-descriptive", "heading-not-descriptive", "landmark-purpose-mismatch", "form-label-mismatch"}
FORWARD = {"button-label-mismatch", "link-text-mismatch", "widget-label-purpose-mismatch"}
TRANSITION = {"required", "required_destination_state_evidence"}


def registry(app: str) -> Path:
  if app in ("checkout-flow", "booking-scheduler"):
    return ROOT / "benchmarks" / "registry" / "benchmark-case-registry.json"
  return ROOT / "extension" / "registry" / app / "benchmark-case-registry.json"


ACCEPTED = ROOT / "benchmarks" / "accepted-datasets" / "accessgraph-300-v1.json"


def cases() -> list[str]:
  """The dataset's accepted release (300 cases, snapshot d98f636a); before it, every implemented case minus EXCLUDED."""
  if ACCEPTED.exists():
    return sorted(set(re.findall(r"[a-z]{2}-sem-\d{3}", ACCEPTED.read_text(encoding="utf-8"))))
  ids = set()
  for path in TRACKERS:
    with path.open(encoding="utf-8") as stream:
      ids |= {r["case_id"] for r in csv.DictReader(stream) if r["status"] == "implemented"}
  return sorted(ids - set(EXCLUDED))


def direction(ctype: str, context: str) -> str:
  if context not in TRANSITION:
    return "none"
  return "backward" if ctype in BACKWARD else "forward" if ctype in FORWARD else "none"


def write_cases() -> None:
  from src.analysis.evaluation.benchmark_registry import load_benchmark_registry
  wanted = cases()
  variants = {}
  for app in sorted(set(PREFIX_APP.values())):
    variants.update({v["variant_id"]: v for v in load_benchmark_registry(registry(app))["variants"]})
  RESULTS.mkdir(parents=True, exist_ok=True)
  with (RESULTS / "cases.csv").open("w", encoding="utf-8", newline="") as stream:
    w = csv.writer(stream)
    w.writerow(["case_id", "app", "candidate_type", "graph_context_needed", "direction"])
    for cid in wanted:
      v = variants[cid]
      w.writerow([cid, PREFIX_APP[cid[:2]], v["candidate_type"], v["graph_context_needed"],
                  direction(v["candidate_type"], v["graph_context_needed"])])
  print(f"{len(wanted)} cases -> {RESULTS / 'cases.csv'}")


def _profiles(app: str) -> list[str]:
  """Seeded configurations of the app whose seeds are all D1 cases."""
  from src.analysis.evaluation.benchmark_registry import load_benchmark_registry
  wanted = set(cases())
  return [c["configuration_id"] for c in load_benchmark_registry(registry(app))["seeded_configurations"]
          if c.get("app") == app and c.get("seed_ids") and set(c["seed_ids"]) <= wanted]


def acquire_ext() -> None:
  base = RUNS / "ext-pytest"
  if base.exists():
    shutil.rmtree(base)
  base.mkdir(parents=True)  # pytest creates --basetemp but not its parents; without it every tmp_path test errors
  for prefix, folder in EXT_TESTS.items():
    started = time.perf_counter()
    files = sorted(str(p.relative_to(ROOT)) for p in (ROOT / "extension" / "tests" / folder).glob("test_*.py"))
    # files named one by one: given the folder, pytest collects nothing here
    done = subprocess.run([sys.executable, "-m", "pytest", *files, "-q", "-p", "no:cacheprovider",
                           f"--basetemp={base / folder}"], cwd=ROOT, capture_output=True, text=True)
    tail = done.stdout.strip().splitlines()[-1:] if done.stdout else []
    print(folder, "pytest:", tail, f"{time.perf_counter() - started:.0f} s", flush=True)
  wanted, found = set(cases()), 0
  for metadata in sorted(base.rglob("run_metadata.json")):
    source = metadata.parent
    match = re.search(r"(cp|fp|tm)[_-]sem[_-](\d+)", str(source.relative_to(base)))
    if not match or source.name not in ("clean", "seeded"):
      continue
    case = f"{match.group(1)}-sem-{match.group(2)}"
    if case not in wanted:
      continue
    app = PREFIX_APP[match.group(1)]
    target = RUNS / app / f"{app}-{case}" / source.name
    if target.exists():
      continue  # several tests can capture the same case; the first complete capture is kept
    shutil.copytree(source, target, ignore=shutil.ignore_patterns("candidates", "confirmations", "scores"))
    found += 1
  print(f"extension: collected {found} captures")


def acquire_booking_seeded_first() -> None:
  """Booking cases whose test stopped before the seeded capture.

  The dataset's tests capture clean, then seeded, and check the dataset's newer candidate rules on each capture; with
  the frozen tool some of those checks fail on the clean capture, so the seeded one is never taken. A temporary copy
  of the test file runs the same tests with the seeded profile first (nothing else changes); only seeded captures
  are kept, and the copy is deleted.
  """
  wanted = {c for c in cases() if c.startswith("bs-")}
  missing = sorted(c for c in wanted if not (RUNS / "booking" / f"booking-{c}" / "seeded" / "run_metadata.json").exists())
  if not missing:
    return
  source = (ROOT / "tests" / "test_booking_accessgraph_integration.py").read_text(encoding="utf-8")
  starts = [m.start() for m in re.finditer(r"^def test_", source, flags=re.M)] + [len(source)]
  parts, changed = [source[:starts[0]]], 0
  for a, b in zip(starts, starts[1:]):
    body = source[a:b]
    if any(re.match(rf"def test_bs_sem_{c[-3:]}_", body) for c in missing):
      body, n = re.subn(r"\bin cases:", "in tuple(reversed(cases)):", body)
      changed += n
    parts.append(body)
  copy = ROOT / "tests" / "test_zz_d1_seeded_first.py"
  base = RUNS / "booking" / "pytest-seeded-first"
  shutil.rmtree(base, ignore_errors=True)
  base.parent.mkdir(parents=True, exist_ok=True)
  try:
    copy.write_text("".join(parts), encoding="utf-8")
    keyword = " or ".join(f"bs_sem_{c[-3:]}" for c in missing)
    done = subprocess.run([sys.executable, "-m", "pytest", str(copy.relative_to(ROOT)), "-q", "-k", keyword,
                           f"--basetemp={base}", "-p", "no:cacheprovider"], cwd=ROOT, capture_output=True, text=True)
  finally:
    copy.unlink(missing_ok=True)
  print("booking seeded-first:", changed, "loops reordered;", (done.stdout.strip().splitlines() or [""])[-1], flush=True)
  for metadata in sorted(base.rglob("run_metadata.json")):
    match = re.search(r"bs_sem_(\d+)", str(metadata.relative_to(base)))
    if not match or metadata.parent.name != "seeded" or f"bs-sem-{match.group(1)}" not in missing:
      continue
    target = RUNS / "booking" / f"booking-bs-sem-{match.group(1)}" / "seeded"
    if not target.exists():
      shutil.copytree(metadata.parent, target, ignore=shutil.ignore_patterns("candidates", "confirmations",
                                                                             "evaluation", "reports"))
  left = [c for c in missing if not (RUNS / "booking" / f"booking-{c}" / "seeded" / "run_metadata.json").exists()]
  print("booking seeded still missing:", left)


def acquire(which: str) -> None:
  from eval import dev_acquire
  dev_acquire.RUNS, dev_acquire.RESULTS = RUNS, RESULTS
  if which in ("checkout", "all"):
    dev_acquire.acquire_checkout(set(_profiles("checkout-flow")))
  if which in ("booking", "all"):
    dev_acquire.acquire_booking(set(_profiles("booking-scheduler")))
  if which in ("booking", "booking-missing", "all"):
    acquire_booking_seeded_first()
  if which in ("ext", "all"):
    acquire_ext()


def _element_ids(candidate: dict) -> set[str]:
  ids = {r.get("element_id") for r in candidate.get("element_refs") or []}
  for value in ((candidate.get("evidence") or {}).get("primary") or {}).values():
    if isinstance(value, dict):
      ids.add(value.get("element_id"))
  return {i for i in ids if i}


def _fallback(result: dict, ctype: str, candidates: dict[str, dict], page_level: set[str]) -> list[str]:
  """Candidates of the case's type in the case's evidence state on the case's element.

  The dataset's matcher (snapshot e28d8039) finds the evidence state and the target element, then also requires
  candidate fields that only its newer candidate rules write (e.g. a selection reason or a heading context), so a
  candidate the frozen tool did propose for that element can be reported missing. This keeps the matcher's state and
  element and drops the field check; page-level types (title, page language) need only the state.
  """
  states = {s["state_id"] for s in result.get("matched_states") or []}
  elements = {e.get("element_id") for e in result.get("matched_evidence") or [] if e.get("element_id")}
  return sorted(cid for cid, c in candidates.items() if c["candidate_type"] == ctype and c["state_id"] in states
                and (ctype in page_level or elements & _element_ids(c)))


def _state_key(state: dict) -> tuple:
  if state.get("benchmark_state_id") or state.get("focused_state_name"):
    return ("bench", state.get("benchmark_state_id"), state.get("focused_state_name"))
  route = re.sub(r"^https?://[^/]+", "", state.get("route") or state.get("url") or "")
  return ("route", route.split("?")[0].split("#")[0], state.get("title"))


def _page_twins(seeded: list[dict], seeded_states: dict, clean: list[dict], clean_states: dict) -> list[str]:
  """Clean candidates of the same page-level type in the state that matches the seeded candidate's state."""
  wanted = {(c["candidate_type"], _state_key(seeded_states.get(c["state_id"]) or {})) for c in seeded}
  out = []
  for c in clean:
    key = _state_key(clean_states.get(c["state_id"]) or {})
    if key[0] == "route":  # without benchmark ids the title differs by design (it is what is seeded): route only
      key = key[:2]
      hit = any(c["candidate_type"] == t and w[:2] == key for t, w in wanted)
    else:
      hit = (c["candidate_type"], key) in wanted
    if hit:
      out.append(c["candidate_id"])
  return out


def link() -> None:
  from eval import ext_eval
  from eval.dev_link import PAGE_LEVEL, _candidates, _states, clean_twin_ids
  from eval.predictions import GoldCase
  from src.analysis.evaluation.benchmark_registry import load_benchmark_registry
  from src.analysis.evaluation.seeded_scorer import SeededScorerOptions, score_seeded_experiment
  wanted = set(cases())
  gold, links, missing = [], [], []
  for app in sorted(set(PREFIX_APP.values())):
    reg = load_benchmark_registry(registry(app))
    variants = {v["variant_id"]: v for v in reg["variants"]}
    for configuration in reg["seeded_configurations"]:
      seeds = [s for s in configuration.get("seed_ids") or [] if s in wanted]
      if configuration.get("app") != app or not seeds or set(configuration["seed_ids"]) - wanted:
        continue
      profile = configuration["configuration_id"]
      folder = RUNS / RUN_FOLDER.get(app, app) / profile  # dev_acquire keeps Checkout and Booking under short names
      seeded_dir, clean_dir = folder / "seeded", folder / "clean"
      if not (seeded_dir / "run_metadata.json").exists():
        missing += seeds
        continue
      seeded_all = {c["candidate_id"]: c for c in _candidates(seeded_dir)}
      seeded_states = _states(seeded_dir)
      score = score_seeded_experiment(SeededScorerOptions(run_dir=seeded_dir, config_id=profile,
                                                          registry_path=registry(app), score_run_id="d1_link",
                                                          overwrite=True))
      clean_ok = (clean_dir / "run_metadata.json").exists()
      clean_all = _candidates(clean_dir) if clean_ok else []
      clean_states = _states(clean_dir) if clean_ok else {}
      for result in score.summary["results"]:
        seed = result["seed_id"]
        variant = variants[seed]
        ctype = result["candidate_type"]
        context = str(variant.get("graph_context_needed") or "")
        matched = [m["candidate_id"] for m in result.get("matched_candidates") or []]
        status = result["status"]
        if not matched:  # see _fallback: the dataset's newer matcher also checks fields the frozen tool does not write
          matched = _fallback(result, ctype, seeded_all, PAGE_LEVEL)
          status = "linked_by_element" if matched else status
        clones = [cid for cid, c in seeded_all.items() if c.get("incoming_variant_of") in matched]
        seeded_ids = sorted(set(matched + clones))
        matched_states = result.get("matched_states") or []
        depth = max((seeded_states.get(s["state_id"], {}).get("depth", 0) for s in matched_states), default=0)
        common = dict(dataset="d1", app=app, candidate_type=ctype, direction=direction(ctype, context),
                      subgroup=context, requires_input=False, depth=depth, split="test",
                      page_level=ctype in PAGE_LEVEL)
        gold.append(GoldCase(case_id=seed, expected="violation", case_kind="seeded_positive", **common))
        links.append({"case_id": seed, "profile": profile, "kind": "seeded",
                      "run_dir": str(seeded_dir.relative_to(ROOT)), "candidate_ids": seeded_ids,
                      "status": status})
        if not clean_ok:
          continue
        twin_ids = clean_twin_ids([seeded_all[c] for c in seeded_ids], seeded_states, clean_all, clean_states)
        if not twin_ids and ctype in PAGE_LEVEL:  # page-level candidates have no element, so match on the state
          twin_ids = _page_twins([seeded_all[c] for c in seeded_ids], seeded_states, clean_all, clean_states)
        gold.append(GoldCase(case_id=f"{seed}~clean", expected="no_violation", case_kind="clean_twin", **common))
        links.append({"case_id": f"{seed}~clean", "profile": profile, "kind": "clean",
                      "run_dir": str(clean_dir.relative_to(ROOT)), "candidate_ids": sorted(twin_ids),
                      "status": "linked" if twin_ids else "no_candidate_on_clean_element"})
  RESULTS.mkdir(parents=True, exist_ok=True)
  with (RESULTS / "gold.csv").open("w", encoding="utf-8", newline="") as handle:
    writer = csv.DictWriter(handle, fieldnames=[f.name for f in fields(GoldCase)])
    writer.writeheader()
    for case in gold:
      writer.writerow(asdict(case))
  (RESULTS / "links.jsonl").write_text("".join(json.dumps(l) + "\n" for l in links), encoding="utf-8")
  positives = sum(1 for g in gold if g.expected == "violation")
  no_cand = sum(1 for l in links if l["kind"] == "seeded" and not l["candidate_ids"])
  print(f"gold: {positives} seeded + {len(gold) - positives} clean; seeded without candidate: {no_cand}; "
        f"missing captures: {len(missing)} {missing[:20]}")
  del ext_eval  # imported only so that a change to the dev rules shows up here too


def main(argv: list[str] | None = None) -> int:
  argv = list(sys.argv[1:] if argv is None else argv)
  step, rest = argv[0], argv[1:]
  if step == "cases":
    write_cases()
  elif step == "acquire":
    parser = argparse.ArgumentParser()
    parser.add_argument("--app", choices=("checkout", "booking", "booking-missing", "ext", "all"), default="all")
    acquire(parser.parse_args(rest).app)
  elif step == "link":
    link()
  elif step == "judge":
    from eval import dev_judge
    dev_judge.DEV = RESULTS
    if "--repeat" in rest:  # run 2 and 3 of AG-main: fresh answers, not the cached ones of run 1
      i = rest.index("--repeat")
      dev_judge.REPEAT_PARAMS = {"repeat": int(rest[i + 1])}
      rest = rest[:i] + rest[i + 2:]
    return dev_judge.main(["--model", "openai/gpt-6-luna", *rest])
  elif step == "baseline":  # python -m eval.d1 baseline rule_tools_state|rampa_state|intera11y_plus|... [args]
    import importlib
    from eval import intera11y_dev
    from eval.adapters import recorded
    for app in ("course-portal", "finance-portal", "task-manager"):
      intera11y_dev.APP_DIST[app] = ROOT / "extension" / "apps" / app / "dist"
    defaults = list(recorded.items.__defaults__)
    defaults[0], defaults[1] = RESULTS / "gold.csv", RESULTS / "links.jsonl"
    recorded.items.__defaults__ = tuple(defaults)  # the adapters read D1's cases instead of dev's
    adapter = importlib.import_module(f"eval.adapters.{rest[0]}")
    return adapter.main(["--dataset", "d1", *rest[1:]])
  elif step == "explore":  # python -m eval.d1 explore discovery|llm [--apps ...]  (llm: paid, stage d1_explore)
    parser = argparse.ArgumentParser()
    parser.add_argument("policy", choices=("discovery", "llm"))
    parser.add_argument("--apps", nargs="*", default=sorted(set(PREFIX_APP.values())))
    parser.add_argument("--tag", default="")
    parser.add_argument("--port-offset", type=int, default=0, help="so that crawls of the same app can run at once")
    args = parser.parse_args(rest)
    explore(args.policy, args.apps, args.tag, args.port_offset)
  elif step == "reach":
    reach()
  return 0


EXPLORE_APPS = {
  "course-portal": {"start": "/catalog", "global": "__ACCESSGRAPH_COURSE_PORTAL_PROFILE__", "profile": "course-portal-clean"},
  "finance-portal": {"start": "/accounts", "global": "__ACCESSGRAPH_FINANCE_PORTAL_PROFILE__",
                     "profile": "finance-portal-clean"},
  "task-manager": {"start": "/tasks", "global": "__ACCESSGRAPH_SEMANTIC_PROFILE__", "profile": None},
}
MODEL = "openai/gpt-6-luna"


def explore(policy: str, apps: list[str], tag: str = "", port_offset: int = 0) -> None:
  """One crawl per app with the paper's bounds and the clean application, as on dev (eval/dev_explore.py)."""
  from contextlib import contextmanager
  from eval import dev_explore as X
  X.RUNS = RUNS / ("explore" + (f"-{tag}" if tag else ""))
  X.APPS.update(EXPLORE_APPS)
  X.PORTS.update({"course-portal": 4313, "finance-portal": 4314, "task-manager": 4315})
  X._PORT_OFFSET = port_offset
  original = X.app_server

  @contextmanager
  def server(app: str):
    port = X.PORTS[app] + X._PORT_OFFSET
    if app == "course-portal":
      from extension.scripts.course_portal.spa_process import open_course_portal_spa as opener
    elif app == "finance-portal":
      from extension.scripts.finance_portal.spa_process import open_finance_spa as opener
    elif app == "task-manager":
      from extension.scripts.task_manager.spa_process import open_task_manager_spa as opener
    else:
      with original(app) as base:
        yield base
      return
    with opener(port=port, build=False) as process:
      yield process.base_url

  X.app_server = server
  X.explore(policy, MODEL if policy == "llm" else None, apps, None, "d1_explore")


def reach() -> None:
  """Share of D1 cases whose evidence state each crawl reached (rule of eval/dev_explore.reach, all five apps)."""
  from eval import dev_explore as X
  links = [json.loads(l) for l in (RESULTS / "links.jsonl").read_text().splitlines() if l]
  seeded = [l for l in links if l["kind"] == "seeded"]
  result = {}
  for base in sorted(RUNS.glob("explore*")):
    for run_dir in sorted(base.glob("*__*")):
      if not (run_dir / "graph.json").exists():
        continue
      app, policy = run_dir.name.split("__")[0], f"{base.name}:{run_dir.name.split('__', 1)[1]}"
      states = []
      for state in (run_dir / "states").iterdir():
        meta_path, dom_path = state / "metadata.json", state / "dom.html"
        if meta_path.exists() and dom_path.exists():
          meta = json.loads(meta_path.read_text())
          route = re.sub(r"^https?://[^/]+", "", meta.get("url") or "").split("?")[0].split("#")[0]
          states.append((route, dom_path.read_text(encoding="utf-8")))
      result.setdefault(policy, {"states": {}, "per_case": {}})["states"][app] = states
  out = {}
  for policy, data in result.items():
    detail = {}
    for link in seeded:
      app = PREFIX_APP[link["case_id"][:2]]
      if app not in data["states"] or not link["candidate_ids"]:
        continue
      run_dir = ROOT / link["run_dir"]
      cands = {c["candidate_id"]: c for c in (json.loads(x) for x in
                                              (run_dir / "candidates/candidates.jsonl").read_text().splitlines() if x)}
      cand = cands[link["candidate_ids"][0]]
      meta = json.loads((run_dir / "states" / cand["state_id"] / "metadata.json").read_text())
      route = re.sub(r"^https?://[^/]+", "", meta.get("route") or meta.get("url") or "").split("?")[0].split("#")[0]
      markers = [m for s in (meta.get("focused_acquisition") or {}).get("key_validated_selectors") or []
                 for m in X._selector_markers(s)]
      ctx = json.loads((run_dir / "states" / cand["state_id"] / "accessibility_context.json").read_text())
      ref = (cand.get("element_refs") or [{}])[0]
      element = next((e for e in ctx.get(ref.get("bucket"), []) if e.get("element_id") == ref.get("element_id")), {})
      markers += X._identity(element.get("raw_html") or "")
      detail[link["case_id"]] = any(r == route and all(m in dom for m in markers) for r, dom in data["states"][app])
    out[policy] = {"cases": len(detail), "reached": sum(detail.values()),
                   "states": {a: len(s) for a, s in data["states"].items()}, "per_case": detail}
    print(f"{policy}: reached {sum(detail.values())}/{len(detail)}; states {out[policy]['states']}")
  (RESULTS / "explore").mkdir(parents=True, exist_ok=True)
  (RESULTS / "explore" / "reach.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
  raise SystemExit(main())
