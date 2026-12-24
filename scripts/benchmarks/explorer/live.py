"""Bind canonical cases to the release registries and lazily start a live session."""
from __future__ import annotations

import shutil
import sys
import threading
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from src.analysis.evaluation.benchmark_registry import load_benchmark_registry

from scripts.benchmarks.explorer.dataset import REPO_ROOT

LOCAL = Path("benchmarks/explorer-fixtures")
EXTENSION = Path("extension")
LOCAL_REGISTRY = LOCAL / "registry/benchmark-case-registry.json"


@dataclass(frozen=True)
class Application:
  root: Path
  registry: Path
  clean_profile: str | None
  runner_app: str


APPLICATIONS = {
  "checkout-flow": Application(LOCAL / "checkout-flow", LOCAL_REGISTRY, "checkout-clean-v1", "checkout"),
  "booking-scheduler": Application(LOCAL / "booking-scheduler", LOCAL_REGISTRY, "booking-clean", "booking-scheduler"),
  **{
    key: Application(EXTENSION / "apps" / key,
                     EXTENSION / "registry" / key / "benchmark-case-registry.json", clean, key)
    for key, clean in (
      ("course-portal", "course-portal-clean"),
      ("finance-portal", "finance-portal-clean"),
      ("task-manager", None),
    )
  },
}


class LiveUnavailable(ValueError):
  """A requested live configuration is unavailable."""


MANAGED_LIVE_UNSUPPORTED = "Managed live launching is currently supported on Windows only."


def managed_live_supported():
  return sys.platform == "win32"


def require_managed_live():
  if not managed_live_supported():
    raise LiveUnavailable(MANAGED_LIVE_UNSUPPORTED)


@dataclass(frozen=True)
class LiveCase:
  case_id: str
  app: str
  executable_profile: str
  clean_profile: str | None
  expected_routes: tuple[str, ...]
  expected_state_ids: tuple[str, ...]
  seed_ids: tuple[str, ...]
  workflow: str
  is_launchable = True
  clean_profile_configured = True


class LiveExplorer:
  def __init__(self, dataset, *, repo=REPO_ROOT, session_factory=None):
    self.dataset = dataset
    self.repo = repo
    self._session_factory = session_factory
    self._session = None
    self._lock = threading.Lock()

  @cached_property
  def registries(self):
    return {path: load_benchmark_registry(self.repo / path)
            for path in {app.registry for app in APPLICATIONS.values()}}

  def resolve(self, case_id):
    case = self.dataset.cases[case_id]
    app = APPLICATIONS.get(case["application"])
    if app is None:
      raise LiveUnavailable("No live fixture for this application.")
    registry = self.registries[app.registry]
    variant = next((v for v in registry["variants"] if v["variant_id"] == case_id), None)
    if not variant or variant.get("app") != case["application"] or variant.get("candidate_type") != case["violation_type"]:
      raise LiveUnavailable("This dataset case has no matching release variant.")
    profile = variant.get("profile")
    config = next((c for c in registry["seeded_configurations"] if c["configuration_id"] == profile), None)
    if (not config or config["app"] != case["application"] or config["seed_ids"] != [case_id]
        or config["status"] not in {"implemented", "accepted"}):
      raise LiveUnavailable("This case has no matching single-case release profile.")
    expected = variant["expected_state"]
    routes = tuple(expected.get("routes", ()))
    route_states = registry.get("benchmark_state_ids_by_route", {})
    states = tuple(expected.get("benchmark_state_ids", ())) or tuple(
      route_states[r] for r in routes if r in route_states)
    # A case may name its own clean profile when it needs a feature that the ordinary app does not show.
    clean_profile = variant.get("clean_profile", app.clean_profile)
    return LiveCase(case_id, app.runner_app, profile, clean_profile, routes, states,
                    tuple(config["seed_ids"]), variant.get("workflow_state", ""))

  def describe(self, case_id):
    case = self.resolve(case_id)
    return {"routes": case.expected_routes, "workflow": case.workflow,
            "clean_profile": case.clean_profile, "seeded_profile": case.executable_profile}

  def _dependencies(self, application):
    app = APPLICATIONS[application]
    if not shutil.which("node") or not (shutil.which("npm.cmd") or shutil.which("npm")):
      raise LiveUnavailable("Install a Node.js version compatible with the fixture lockfiles and ensure npm is on PATH.")
    if not (self.repo / app.root / "node_modules/vite/bin/vite.js").is_file():
      raise LiveUnavailable(f"Missing locked SPA dependencies. Run npm ci in {app.root.as_posix()}.")

  def open(self, case_id, mode):
    if not self._lock.acquire(blocking=False):
      raise LiveUnavailable("A live session is starting or stopping.")
    try:
      return self._open(case_id, mode)
    finally:
      self._lock.release()

  def _open(self, case_id, mode):
    require_managed_live()
    if mode not in ("clean", "seeded"):
      raise LiveUnavailable("Choose clean or seeded.")
    case = self.resolve(case_id)
    self._dependencies(self.dataset.cases[case_id]["application"])
    if self._session is None:
      if self._session_factory:
        self._session = self._session_factory()
      else:
        try:
          from playwright.sync_api import sync_playwright
          from scripts.benchmarks.explorer.live_session import BenchmarkExplorerSession
        except ImportError as error:
          raise LiveUnavailable("Install Playwright and run python -m playwright install chromium.") from error
        with sync_playwright() as runtime:
          if not Path(runtime.chromium.executable_path).is_file():
            raise LiveUnavailable("Install Chromium with python -m playwright install chromium.")
        self._session = BenchmarkExplorerSession(logger=print)
    try:
      return self._session.open_case(case, mode=mode).to_dict()
    except RuntimeError as error:
      raise LiveUnavailable(str(error)) from error
    except Exception as error:
      # The release session translates runner startup failures into SessionError.
      from scripts.benchmarks.explorer.live_session import SessionError
      if not isinstance(error, SessionError):
        raise
      raise LiveUnavailable(str(error)) from error

  def status(self):
    if not managed_live_supported():
      return {"state": "unsupported", "message": MANAGED_LIVE_UNSUPPORTED}
    return self._session.status().to_dict() if self._session else {"state": "idle"}

  def stop(self):
    if not managed_live_supported():
      return self.status()
    if not self._lock.acquire(blocking=False):
      raise LiveUnavailable("A live session is starting or stopping.")
    try:
      return self._session.stop().to_dict() if self._session else {"state": "idle"}
    except Exception as error:
      from scripts.benchmarks.explorer.live_session import SessionError
      if not isinstance(error, SessionError):
        raise
      raise LiveUnavailable(str(error)) from error
    finally:
      self._lock.release()

  def shutdown(self):
    with self._lock:
      if self._session:
        self._session.shutdown()
