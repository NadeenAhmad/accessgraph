"""Read the canonical benchmark and resolve only case-bound artifacts."""
from __future__ import annotations

import json
import struct
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

from scripts.benchmarks.explorer.evidence_focus import DOM_FIELDS, highlight_box, recorded_dom_attributes

REPO_ROOT = Path(__file__).resolve().parents[3]
CHECKOUT_VIDEO = "benchmarks/local-spas/checkout-flow/public/media/brightlane-checkout-walkthrough.mp4"
CHECKOUT_SHA = "e94eb1ffae7c860abde4adcc43769bf68522abf9c07b93fa669ffad359b64536"
SIDES = ("clean", "seeded")
CONTEXTS = ("graph_dependent", "isolated_state")
STATE_FILES = {
  "screenshot": ("screenshot.png", "image/png"),
  "dom": ("dom.html", "text/plain; charset=utf-8"),
  "ax": ("aria_snapshot.json", "application/json"),
  "context": ("accessibility_context.json", "application/json"),
}


class DatasetError(ValueError):
  """Invalid canonical metadata."""


@dataclass(frozen=True)
class Artifact:
  path: str
  content_type: str
  digest: str | None = None
  repository: bool = False


def _parts(path: str) -> list[str]:
  parts = path.split("/")
  if any(p in {"", ".", ".."} or any(c in p for c in "\\:\0") for p in parts):
    raise ValueError("Invalid relative path")
  return parts


def _index(rows, key):
  found = {}
  for row in rows:
    value = row[key]
    if not isinstance(value, str) or not value or value in found:
      raise DatasetError(f"Invalid or duplicate {key}: {value!r}")
    found[value] = row
  return found


class Dataset:
  def __init__(self, repo: Path = REPO_ROOT):
    self.repo = repo.resolve()
    self.root = self.repo / "accessgraph-dataset"
    if self.root.resolve() != self.root:
      raise DatasetError("Redirected dataset root.")
    self.manifest = self._metadata("dataset-manifest.json")
    if self.manifest["schema_version"] != 1:
      raise DatasetError("Unsupported dataset schema.")
    self.applications = self.manifest["applications"]
    self.cases = _index(self._metadata(self.manifest["cases"]["path"], lines=True), "case_id")
    self.annotations = _index(self._metadata(self.manifest["annotations"]["path"], lines=True), "case_id")
    self.taxonomy = _index(self._metadata(self.manifest["taxonomy"]["path"]), "violation_name")
    if self.cases.keys() != self.annotations.keys():
      raise DatasetError("Case and annotation IDs do not match.")
    self.statistics = self._metadata(self.manifest["statistics"])
    self._reconcile()

  def _metadata(self, name, *, lines=False):
    if len(_parts(name)) != 1:
      raise DatasetError("Metadata must be at the dataset root.")
    path = self.root / name
    if path.resolve() != path:
      raise DatasetError("Redirected metadata file.")
    data = path.read_text(encoding="utf-8")
    return [json.loads(line) for line in data.splitlines() if line.strip()] if lines else json.loads(data)

  def _reconcile(self):
    all_counts = Counter()
    graph_counts = Counter()
    for case in self.cases.values():
      app, family, context = (case[k] for k in ("application", "violation_type", "context_dependency"))
      if app not in self.applications or family not in self.taxonomy or context not in CONTEXTS:
        raise DatasetError(f"Unknown classification for {case['case_id']}.")
      all_counts[family, app] += 1
      if context == "graph_dependent":
        graph_counts[family, app] += 1
    total = len(self.cases)
    graphs = sum(graph_counts.values())

    def distribution(counts, *, omit_zero=False):
      return {k: {"count": n, "percent_of_dataset": round(100 * n / total, 2) if total else 0}
              for k, n in counts.items() if n or not omit_zero}

    apps, families = self.applications, self.taxonomy
    expected = {
      "total": total,
      "applications": distribution({a: sum(all_counts[f, a] for f in families) for a in apps}, omit_zero=True),
      "violation_types": distribution({f: sum(all_counts[f, a] for a in apps) for f in families}, omit_zero=True),
      "context_dependency": distribution(dict(zip(CONTEXTS, (graphs, total - graphs)))),
      "application_by_family": {f: {a: all_counts[f, a] for a in apps} for f in families},
      "graph_by_family_and_application": {f: {a: graph_counts[f, a] for a in apps} for f in families},
      "graph_by_family": {f: sum(graph_counts[f, a] for a in apps) for f in families},
      "graph_by_application": {a: sum(graph_counts[f, a] for f in families) for a in apps},
    }
    if self.manifest["case_count"] != total:
      raise DatasetError("Manifest case count does not match membership.")
    for key, value in expected.items():
      if self.statistics.get(key) != value:
        raise DatasetError(f"Published statistics do not reconcile: {key}.")

  def catalogue(self):
    return [{k: row[k] for k in (
      "case_id", "application", "violation_type", "description", "context_dependency", "affected_element",
    )} for row in self.cases.values()]

  def resolve(self, artifact: Artifact) -> Path:
    try:
      parts = _parts(artifact.path)
      if artifact.repository:
        if artifact.path != CHECKOUT_VIDEO or artifact.digest != CHECKOUT_SHA:
          raise ValueError("Unrecognized repository media")
        path = self.repo.joinpath(*parts)
        if path.resolve(strict=True) != path:
          raise ValueError("Redirected repository media")
      else:
        if parts[0] not in {"evidence", "references"}:
          raise ValueError("Not a dataset asset")
        path = self.root.joinpath(*parts)
        if path.resolve(strict=True) != path:
          raise ValueError("Redirected dataset asset")
      if path.is_file():
        return path
    except (OSError, RuntimeError, ValueError):
      pass
    raise FileNotFoundError("Recorded artifact unavailable.")

  def _bindings(self, case_id):
    """Build opaque, case-scoped artifact IDs without reading captured files."""
    case = self.cases[case_id]
    artifacts = {}

    def add(key, path, mime, *, digest=None, repository=False):
      artifacts[key] = Artifact(path, mime, digest, repository)
      return f"/api/evidence/{quote(case_id, safe='')}/{key}"

    def run_view(key, run, states, transition):
      files = {kind: add(f"{key}-{kind}", f"{run}/{kind}.json", "application/json")
               for kind in ("graph", "transitions")}
      views = []
      for index, state in enumerate(dict.fromkeys(states)):
        assets = {kind: add(f"{key}-{index}-{kind}", f"{run}/states/{state}/{name}", mime)
                  for kind, (name, mime) in STATE_FILES.items()}
        views.append({"id": state, "assets": assets})
      return {"states": views, "files": files, "transition": transition}

    graph = case.get("graph_context", {})
    sides = {}
    for side in SIDES:
      evidence = case["evidence"][side]
      transition = graph.get("transitions", {}).get(side)
      states = list(evidence["focal_states"])
      if transition:
        states.extend(transition[k] for k in ("source_state", "destination_state") if transition.get(k))
      sides[side] = run_view(side, evidence["run"], states, transition)

    references = []
    for i, ref in enumerate(graph.get("references", [])):
      view = run_view(f"ref-{i}", ref["run"], ref["states"], ref.get("observed_transition"))
      references.append({**view, **{k: ref[k] for k in ("id", "kind", "role", "transformation_basis") if k in ref}})

    media = None
    if info := case.get("multimedia"):
      media = {"captions": {side: add(f"caption-{side}", path, "text/vtt; charset=utf-8")
                            for side, path in info.get("caption_tracks", {}).items() if side in SIDES}}
      if path := info.get("narration"):
        media["narration"] = add("narration", path, "application/json")
      if video := info.get("original_video"):
        media["identity"] = video
        if video.get("root") in {"repository", "dataset"} and video.get("sha256"):
          media["video"] = add("video", video["path"], "video/mp4", digest=video["sha256"],
                               repository=video["root"] == "repository")
    return artifacts, sides, references, media

  def artifact(self, case_id, key):
    return self._bindings(case_id)[0][key]

  def detail(self, case_id):
    case = self.cases[case_id]
    artifacts, sides, references, media = self._bindings(case_id)
    runs = [*sides.items(), *((f"ref-{i}", v) for i, v in enumerate(references))]
    for key, view in runs:
      try:
        path = self.resolve(artifacts[f"{key}-graph"])
        nodes = json.loads(path.read_text(encoding="utf-8")).get("nodes", [])
        states = {n["state_id"]: n for n in nodes}
      except (OSError, ValueError, TypeError, KeyError, AttributeError):
        states = {}
      for state in view["states"]:
        node = states.get(state["id"], {})
        state.update({k: node[k] for k in ("route", "title", "benchmark_state_id") if k in node})
        action = node.get("incoming_action")
        if isinstance(action, dict) and isinstance(action.get("text"), str):
          state["arrival"] = action["text"]
      if key in SIDES:
        self._focus(case, key, view, artifacts)
    return {
      "case": case,
      "annotation": self.annotations[case_id],
      "definition": self.taxonomy[case["violation_type"]],
      "sides": sides,
      "references": references,
      "media": media,
    }

  def _focus(self, case, side, view, artifacts):
    family = case["violation_type"]
    locators = set(case["affected_element"].get("locators", []))
    transition = view["transition"]
    target_states = {transition["source_state"]} if transition and transition.get("source_state") else {
      state["id"] for state in view["states"]}
    for index, state in enumerate(view["states"]):
      if state["id"] not in target_states:
        continue
      if side != "seeded" and family not in {"page-title-not-descriptive", "lang-mismatch", *DOM_FIELDS}:
        continue
      if side == "seeded":
        state["affected"] = sorted(locators)
      if fields := DOM_FIELDS.get(family):
        try:
          html = self.resolve(artifacts[f"{side}-{index}-dom"]).read_text(encoding="utf-8")
          state["observed_attributes"] = recorded_dom_attributes(html, locators, fields)
        except (OSError, ValueError):
          pass
        if side != "seeded":
          continue
      try:
        context = json.loads(self.resolve(artifacts[f"{side}-{index}-context"]).read_text(encoding="utf-8"))
        if context.get("state_id") != state["id"]:
          continue
        if family in {"page-title-not-descriptive", "lang-mismatch"}:
          key = "title" if family == "page-title-not-descriptive" else "html_lang"
          state["observed"] = {
            "label": "Page title" if key == "title" else "HTML lang",
            "value": context.get("page", {}).get(key) or "Not recorded",
          }
        elif side == "seeded" and not case.get("multimedia"):
          with self.resolve(artifacts[f"{side}-{index}-screenshot"]).open("rb") as stream:
            header = stream.read(24)
          if len(header) == 24 and header[:8] == b"\x89PNG\r\n\x1a\n" and header[12:16] == b"IHDR":
            box = highlight_box(context, locators, struct.unpack(">II", header[16:24]))
            if box:
              state["highlight"] = box
      except (OSError, ValueError, TypeError, KeyError, AttributeError):
        continue
