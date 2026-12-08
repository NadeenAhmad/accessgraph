from collections import Counter
import asyncio
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from threading import Event, Thread
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from scripts.benchmarks.explorer.dataset import Dataset
from scripts.benchmarks.explorer.live import APPLICATIONS, LiveExplorer, LiveUnavailable
from test_explorer_server import explorer  # noqa: F401


@pytest.fixture
def managed_platform(monkeypatch):
  from scripts.benchmarks.explorer import live

  monkeypatch.setattr(live, "managed_live_supported", lambda: True)


def test_unsupported_platform_rejects_http_launch_before_dependencies(explorer, monkeypatch):
  from scripts.benchmarks.explorer import live

  def unexpected(*_args, **_kwargs):
    pytest.fail("Unsupported launch reached live setup or subprocess creation.")

  monkeypatch.setattr(live, "managed_live_supported", lambda: False)
  monkeypatch.setattr(LiveExplorer, "resolve", unexpected)
  monkeypatch.setattr(LiveExplorer, "_dependencies", unexpected)
  monkeypatch.setattr(subprocess, "Popen", unexpected)
  origin, _ = explorer
  with urlopen(origin + "/api/live") as response:
    assert json.load(response) == {"state": "unsupported", "message": live.MANAGED_LIVE_UNSUPPORTED}
  request = Request(origin + "/api/live/open", method="POST",
                    headers={"Origin": origin, "Content-Type": "application/json"},
                    data=b'{"case_id":"bs-sem-115","mode":"seeded"}')
  with pytest.raises(HTTPError) as failure:
    urlopen(request)
  with failure.value as response:
    assert response.code == 409
    assert json.load(response) == {"error": live.MANAGED_LIVE_UNSUPPORTED}
  with urlopen(origin + "/api/cases/bs-sem-115") as response:
    assert json.load(response)["case"]["case_id"] == "bs-sem-115"


def test_direct_session_rejects_unsupported_platform_before_runner(monkeypatch):
  pytest.importorskip("playwright")
  from scripts.benchmarks.explorer import live, live_session

  def unexpected(*_args, **_kwargs):
    pytest.fail("The unsupported direct entry point reached a session worker.")

  case = LiveExplorer(Dataset()).resolve("bs-sem-115")
  monkeypatch.setattr(live, "managed_live_supported", lambda: False)
  monkeypatch.setattr(Thread, "start", unexpected)
  session = live_session.BenchmarkExplorerSession(variant_runner=unexpected)
  with pytest.raises(live.LiveUnavailable, match="Windows only"):
    session.open_case(case)
  assert session.stop().state == "idle"


def test_release_registry_covers_canonical_membership():
  dataset = Dataset()
  live = LiveExplorer(dataset)
  cases = [live.resolve(cid) for cid in dataset.cases]
  assert Counter(case.app for case in cases) == {
    "checkout": 107, "booking-scheduler": 49, "course-portal": 70, "finance-portal": 57, "task-manager": 17,
  }
  assert all(case.seed_ids == (case.case_id,) and case.expected_routes for case in cases)


def test_missing_dependencies_are_actionable(monkeypatch, tmp_path):
  live = LiveExplorer(Dataset(), repo=tmp_path)
  monkeypatch.setattr(shutil, "which", lambda name: name)
  with pytest.raises(LiveUnavailable, match="npm ci"):
    live._dependencies("checkout-flow")


@pytest.mark.skipif(sys.platform != "win32", reason="Windows handle inheritance")
def test_booking_command_does_not_inherit_invalid_windows_stdin(monkeypatch, tmp_path):
  import _winapi
  from ctypes import WinError
  from scripts.benchmarks.explorer.release_booking import run_command

  get_std_handle = _winapi.GetStdHandle

  def without_stdin(which):
    if which == _winapi.STD_INPUT_HANDLE:
      raise WinError(6)
    return get_std_handle(which)

  monkeypatch.setattr(_winapi, "GetStdHandle", without_stdin)
  # A real child proves Windows can launch it without consulting the inherited handle.
  result = run_command(
    [sys.executable, "-c", "import sys; assert sys.stdin.read() == ''; print('child ok')"],
    cwd=tmp_path, timeout_seconds=10,
  )
  assert result.returncode == 0, result.stderr
  assert result.stdout.strip() == "child ok"


def test_post_only_dispatches_same_origin_published_case_and_mode(explorer, monkeypatch):
  origin, _ = explorer
  calls = []

  def launch(self, case_id, mode):
    assert case_id in self.dataset.cases
    calls.append((case_id, mode))
    return {"state": "running", "case_id": case_id, "mode": mode}

  monkeypatch.setattr(LiveExplorer, "open", launch)

  def post(sender, body):
    return urlopen(Request(origin + "/api/live/open", method="POST",
                           headers={"Origin": sender, "Content-Type": "application/json"},
                           data=json.dumps(body).encode()))

  body = {"case_id": "bs-sem-115", "mode": "seeded"}
  for sender, args, expected in [("http://elsewhere.test", body, 403),
                                 (origin, dict(body, mode="unknown"), 400),
                                 (origin, dict(body, command="no"), 400)]:
    with pytest.raises(HTTPError) as error:
      post(sender, args)
    assert error.value.code == expected
  assert calls == []
  with post(origin, body) as response:
    assert json.load(response)["state"] == "running"
  assert calls == [("bs-sem-115", "seeded")]


@pytest.mark.skipif(os.environ.get("ACCESSGRAPH_LIVE_SMOKE") != "1", reason="Requires optional live dependencies")
def test_executable_profile_maps_match_all_300_cases():
  dataset = Dataset()
  live = LiveExplorer(dataset)
  exports = {
    "checkout-flow": "getActiveSeeds", "booking-scheduler": "resolveBookingProfile",
    "course-portal": "resolveCourseProfile", "finance-portal": "resolveFinanceProfile",
    "task-manager": "resolveTaskManagerProfile",
  }
  for app, config in APPLICATIONS.items():
    pairs = [(case.executable_profile, case.seed_ids)
             for cid, row in dataset.cases.items() if row["application"] == app for case in [live.resolve(cid)]]
    code = (
      "import { " + exports[app] + " as seeds } from './src/benchmark/profiles.js';"
      "const pairs=JSON.parse(process.argv[1]);"
      "console.log(JSON.stringify(pairs.map(([profile])=>seeds(profile))));"
    )
    output = subprocess.check_output(
      ["node", "--input-type=module", "-e", code, json.dumps([*pairs, (config.clean_profile, [])])],
      cwd=live.repo / config.root, text=True,
    )
    assert json.loads(output) == [*[list(seeds) for _, seeds in pairs], []]


@pytest.mark.skipif(os.environ.get("ACCESSGRAPH_LIVE_SMOKE") != "1", reason="Requires optional live dependencies")
@pytest.mark.skipif(sys.platform != "win32", reason="Managed launching requires Windows")
def test_real_live_http_open_and_stop():
  from scripts.benchmarks.explorer.live_session import BenchmarkExplorerSession
  from scripts.benchmarks.explorer.server import create_server

  dataset = Dataset()
  live = LiveExplorer(dataset, session_factory=lambda: BenchmarkExplorerSession(headless=True))
  with create_server(dataset=dataset, live=live) as server:
    thread = Thread(target=server.serve_forever)
    thread.start()
    origin = f"http://127.0.0.1:{server.server_port}"

    def post(action, body):
      with urlopen(Request(origin + "/api/live/" + action, method="POST",
                           headers={"Origin": origin, "Content-Type": "application/json"},
                           data=json.dumps(body).encode()), timeout=90) as response:
        return json.load(response)

    try:
      result = post("open", {"case_id": "bs-sem-115", "mode": "seeded"})
      assert result["state"] == "running" and result["mode"] == "seeded"
      assert result["url"].endswith("/review")
      assert post("stop", {})["state"] == "idle"
    finally:
      live.shutdown()
      server.shutdown()
      thread.join()


@pytest.mark.skipif(os.environ.get("ACCESSGRAPH_LIVE_SMOKE") != "1", reason="Requires optional live dependencies")
@pytest.mark.skipif(sys.platform != "win32", reason="Managed launching requires Windows")
@pytest.mark.parametrize("cid", ["co-sem-139", "bs-sem-115", "cp-sem-023", "fp-sem-019", "tm-sem-107"])
def test_clean_and_seeded_release_browser(cid, monkeypatch):
  from playwright.async_api import async_playwright
  from scripts.benchmarks.explorer import live_session

  # Observe the real launcher-owned context, without adding test hooks to its API.
  seen = []
  state = []
  drivers = []
  browsers = []
  previews = []
  stop_process = live_session._SessionCleanup.stop_process

  def track_process(cleanup, process, *args, **kwargs):
    previews.append(process)
    return stop_process(cleanup, process, *args, **kwargs)

  async def start():
    runtime = await async_playwright().start()
    drivers.append(runtime._impl_obj._connection._transport._proc)

    async def launch(**options):
      browser = await runtime.chromium.launch(**options)
      browsers.append(browser)
      new_context = browser.new_context

      async def observe(**context_options):
        context = await new_context(**context_options)
        loop = asyncio.get_running_loop()
        context.on("page", lambda page: seen.append((loop, page)))
        return context

      browser.new_context = observe
      return browser

    return SimpleNamespace(chromium=SimpleNamespace(launch=launch), stop=runtime.stop, _impl_obj=runtime._impl_obj)

  monkeypatch.setattr(live_session, "async_playwright", lambda: SimpleNamespace(start=start))
  monkeypatch.setattr(live_session._SessionCleanup, "stop_process", track_process)
  dataset = Dataset()
  live = LiveExplorer(dataset)
  case = live.resolve(cid)
  session = live_session.BenchmarkExplorerSession(headless=True)
  detail = dataset.detail(cid)
  profile_key = {
    "checkout": "__ACCESSGRAPH_CHECKOUT_PROFILE__",
    "booking-scheduler": "__ACCESSGRAPH_BOOKING_PROFILE__",
    "course-portal": "__ACCESSGRAPH_COURSE_PORTAL_PROFILE__",
    "finance-portal": "__ACCESSGRAPH_FINANCE_PORTAL_PROFILE__",
    "task-manager": "__ACCESSGRAPH_SEMANTIC_PROFILE__",
  }[case.app]

  async def verify(page, mode):
    profile = case.clean_profile if mode == "clean" else case.executable_profile
    identity = await page.evaluate("key => [Object.hasOwn(window, key), window[key]]", profile_key)
    assert identity == [True, profile]
    if cid == "tm-sem-107":
      assert await page.evaluate("window.__ACCESSGRAPH_ACTIVE_SEMANTIC_SEEDS__") == (
        [] if mode == "clean" else [cid]
      )
    if cid == "bs-sem-115":
      assert page.url.endswith("/review")
      control = page.get_by_test_id("change-service")
      assert await control.inner_text() == "Change service"
      assert await control.get_attribute("href") == "/services"
      await control.click()
      route = "/services" if mode == "clean" else "/schedule"
      await page.wait_for_url(f"**{route}")
      return route
    if cid == "co-sem-139":
      track = page.locator("video track[kind=captions]")
      url = await track.get_attribute("src")
      expected = Path(detail["media"]["identity"]["path"]).stem
      suffix = ".en.vtt" if mode == "clean" else ".co-sem-139.en.vtt"
      assert url == f"/media/{expected}{suffix}"
      await page.wait_for_function("document.querySelector('video').readyState >= 1")
      return url
    if cid == "tm-sem-107":
      observed = await page.locator("html").get_attribute("lang")
      assert observed == ("en" if mode == "clean" else "fr")
      return observed
    observed = await page.title()
    expected = {
      "cp-sem-023": ("Statistics for Research | Halden Academy", "Data Analysis Basics | Halden Academy"),
      "fp-sem-019": ("Send a transfer | Fennick Bank", "Fennick Bank"),
    }[cid]
    assert observed == expected[mode == "seeded"]
    return observed

  try:
    for mode in ("clean", "seeded"):
      status = session.open_case(case, mode=mode)
      assert status.state == "running" and status.mode == mode
      assert status.profile == (case.clean_profile if mode == "clean" else case.executable_profile)
      loop, page = seen.pop()
      state.append(asyncio.run_coroutine_threadsafe(verify(page, mode), loop).result(timeout=30))
      if cid == "bs-sem-115" and mode == "seeded":
        asyncio.run_coroutine_threadsafe(page.close(), loop).result(timeout=10)
        deadline = time.monotonic() + 10
        while session.status().state != "idle" and time.monotonic() < deadline:
          time.sleep(.05)
        assert session.status().state == "idle"
      assert session.stop().state == "idle"
    assert state[0] != state[1]
    assert len(previews) == 4  # One build and one preview per variant.
    assert len(drivers) == len(browsers) == 2
    assert all(process.poll() is not None for process in previews)
    assert all(driver.returncode is not None for driver in drivers)
    assert all(not browser.is_connected() for browser in browsers)
  finally:
    assert session.stop().state == "idle"


def test_http_rejects_duplicate_launch_and_preserves_ownership(managed_platform):
  from scripts.benchmarks.explorer.live_session import BenchmarkExplorerSession, SessionStatus
  from scripts.benchmarks.explorer.server import create_server

  started, ready, stopping, release = (Event() for _ in range(4))

  async def runner(case, profile, _skip, _headless, stop, on_ready, _logger, _cleanup):
    started.set()
    await asyncio.to_thread(ready.wait, 10)
    on_ready(SessionStatus("running", case.case_id, profile))
    await asyncio.to_thread(stop.wait, 10)
    stopping.set()
    await asyncio.to_thread(release.wait, 10)

  dataset = Dataset()
  live = LiveExplorer(dataset, session_factory=lambda: BenchmarkExplorerSession(variant_runner=runner))
  live._dependencies = lambda _app: None
  with create_server(dataset=dataset, live=live) as server:
    serve = Thread(target=server.serve_forever)
    serve.start()
    origin = f"http://127.0.0.1:{server.server_port}"

    def post(action, body):
      try:
        with urlopen(Request(origin + "/api/live/" + action, method="POST",
                             headers={"Origin": origin, "Content-Type": "application/json"},
                             data=json.dumps(body).encode()), timeout=20) as response:
          return response.status
      except HTTPError as error:
        return error.code

    launch = {"case_id": "bs-sem-115", "mode": "seeded"}
    other = {"case_id": "bs-sem-112", "mode": "clean"}
    results = []
    begin = Thread(target=lambda: results.append(post("open", launch)))
    end = Thread(target=lambda: results.append(post("stop", {})))
    begin.start()
    try:
      assert started.wait(5)
      assert live.status()["state"] == "starting"
      assert post("open", other) == 409
      ready.set()
      begin.join(10)
      assert results == [200]
      assert post("open", other) == 409
      assert live.status()["case_id"] == launch["case_id"]
      end.start()
      assert stopping.wait(5)
      assert live.status()["state"] == "stopping"
      assert post("open", other) == 409
      release.set()
      end.join(10)
      assert results == [200, 200]
      assert live.status()["state"] == "idle"
    finally:
      ready.set()
      release.set()
      begin.join()
      if end.ident:
        end.join()
      live.shutdown()
      server.shutdown()
      serve.join()


def test_timed_out_launch_cannot_be_replaced_during_cleanup(managed_platform):
  from scripts.benchmarks.explorer.live_session import (
    BenchmarkExplorerSession, CaseNotLaunchableError, LaunchError,
  )

  release = Event()

  async def runner(_case, _profile, _skip, _headless, _stop, _on_ready, _logger, _cleanup):
    await asyncio.to_thread(release.wait, 10)
    raise RuntimeError("controlled startup failure")

  session = BenchmarkExplorerSession(variant_runner=runner, startup_timeout=.1, shutdown_timeout=.1)
  case = LiveExplorer(Dataset()).resolve("bs-sem-115")
  try:
    with pytest.raises(LaunchError, match="Cleanup is still in progress"):
      session.open_case(case)
    assert session.status().state == "cleanup_pending"
    with pytest.raises(CaseNotLaunchableError, match="Stop the current"):
      session.open_case(case, mode="clean")
    release.set()
    deadline = time.monotonic() + 5
    while session.status().state != "error" and time.monotonic() < deadline:
      time.sleep(.025)
    assert session.status().message == "controlled startup failure"
    assert session.stop().state == "idle"
  finally:
    release.set()
    session.shutdown()


def test_stop_retries_only_the_owned_process_after_worker_exit(managed_platform):
  from scripts.benchmarks.explorer.live_session import (
    BenchmarkExplorerSession, CaseNotLaunchableError, LaunchError, SessionStatus,
  )

  command = [sys.executable, "-c", "import time; time.sleep(120)"]
  args = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL}
  attempts = []
  launched = []

  def stop_owned(process):
    attempts.append(process)
    if len(attempts) <= 2:
      raise RuntimeError(f"controlled cleanup error {len(attempts)}")
    process.terminate()
    process.wait(timeout=5)

  with subprocess.Popen(command, **args) as owned, subprocess.Popen(command, **args) as unrelated:
    async def runner(case, profile, _skip, _headless, stop, ready, _logger, cleanup):
      launched.append(case.case_id)
      try:
        ready(SessionStatus("running", case.case_id, profile))
        await asyncio.to_thread(stop.wait, 5)
      finally:
        if len(launched) == 1:
          cleanup.stop_process(owned, stop_owned)

    session = BenchmarkExplorerSession(variant_runner=runner)
    live = LiveExplorer(Dataset())
    case = live.resolve("bs-sem-115")
    other = live.resolve("bs-sem-112")
    try:
      assert session.open_case(case, mode="seeded").state == "running"
      active = session._active
      with pytest.raises(LaunchError, match="controlled cleanup error 1"):
        session.stop()
      active.thread.join(timeout=5)
      assert not active.thread.is_alive()
      assert session._active is active
      assert session.status().state == "cleanup_failed"
      assert (session.status().case_id, session.status().mode) == (case.case_id, "seeded")
      assert owned.poll() is None
      with pytest.raises(CaseNotLaunchableError):
        session.open_case(other, mode="clean")
      with pytest.raises(LaunchError, match="controlled cleanup error 1"):
        session.stop()
      assert session.status().state == "cleanup_failed"
      assert session._active is active
      with pytest.raises(CaseNotLaunchableError):
        session.open_case(other, mode="clean")
      assert session.stop().state == "idle"
      assert owned.poll() is not None
      assert unrelated.poll() is None
      assert attempts == [owned, owned, owned]
      assert session.open_case(other, mode="clean").state == "running"
      assert session.stop().state == "idle"
      assert launched == [case.case_id, other.case_id]
    finally:
      for process in (owned, unrelated):
        if process.poll() is None:
          process.terminate()


def test_browser_cleanup_retry_uses_the_original_event_loop(monkeypatch, managed_platform):
  from scripts.benchmarks.explorer import live_session

  events = []
  connected = True
  driver = SimpleNamespace(returncode=None)

  async def launch(**_options):
    owner_loop = asyncio.get_running_loop()

    async def close():
      nonlocal connected
      assert asyncio.get_running_loop() is owner_loop
      events.append("close")
      if events == ["close"]:
        raise RuntimeError("controlled Chromium cleanup error")
      connected = False

    return SimpleNamespace(close=close, is_connected=lambda: connected)

  async def stop_runtime():
    events.append("stop Playwright")
    driver.returncode = 0

  async def start():
    connection = SimpleNamespace(_transport=SimpleNamespace(_proc=driver))
    return SimpleNamespace(chromium=SimpleNamespace(launch=launch), stop=stop_runtime,
                           _impl_obj=SimpleNamespace(_connection=connection))

  async def runner(case, profile, _skip, headless, stop, ready, _logger, cleanup):
    async with live_session._open_live_browser(headless, cleanup):
      ready(live_session.SessionStatus("running", case.case_id, profile))
      await asyncio.to_thread(stop.wait, 5)

  monkeypatch.setattr(live_session, "async_playwright", lambda: SimpleNamespace(start=start))
  session = live_session.BenchmarkExplorerSession(variant_runner=runner)
  case = LiveExplorer(Dataset()).resolve("bs-sem-115")
  assert session.open_case(case).state == "running"
  with pytest.raises(live_session.LaunchError, match="controlled Chromium cleanup error"):
    session.stop()
  assert events == ["close"]
  assert session.status().state == "cleanup_failed"
  assert session.stop().state == "idle"
  assert events == ["close", "close", "stop Playwright"]


def test_untracked_runner_teardown_failure_cannot_claim_idle(managed_platform):
  from scripts.benchmarks.explorer import live_session

  async def runner(case, profile, _skip, _headless, stop, ready, _logger, _cleanup):
    ready(live_session.SessionStatus("running", case.case_id, profile))
    await asyncio.to_thread(stop.wait, 5)
    raise RuntimeError("controlled untracked teardown error")

  session = live_session.BenchmarkExplorerSession(variant_runner=runner)
  case = LiveExplorer(Dataset()).resolve("bs-sem-115")
  assert session.open_case(case).state == "running"
  for _ in range(2):
    with pytest.raises(live_session.LaunchError, match="controlled untracked teardown error"):
      session.stop()
    assert session.status().state == "cleanup_failed"
    with pytest.raises(live_session.CaseNotLaunchableError):
      session.open_case(case)


def test_failed_gate_cleanup_stays_owned_until_retry(managed_platform):
  from extension.scripts.process_tree import ProcessStartError
  from scripts.benchmarks.explorer import live_session

  attempts = []

  def cleanup():
    attempts.append("owned gate")
    if len(attempts) == 1:
      raise RuntimeError("controlled gate cleanup failure")

  async def runner(_case, _profile, _skip, _headless, _stop, _ready, _logger, _cleanup):
    raise ProcessStartError(OSError("controlled assignment failure"), cleanup)

  session = live_session.BenchmarkExplorerSession(variant_runner=runner)
  case = LiveExplorer(Dataset()).resolve("bs-sem-115")
  with pytest.raises(live_session.LaunchError, match="controlled assignment failure"):
    session.open_case(case)
  assert session.status().state == "cleanup_failed"
  with pytest.raises(live_session.CaseNotLaunchableError):
    session.open_case(case)
  with pytest.raises(live_session.LaunchError, match="controlled assignment failure"):
    session.stop()
  assert session.status().state == "cleanup_failed"
  assert session.stop().state == "idle"
  assert attempts == ["owned gate", "owned gate"]


def test_unexpected_playwright_transport_exit_is_not_confirmed(monkeypatch):
  from scripts.benchmarks.explorer import live_session

  driver = SimpleNamespace(returncode=None)
  browser = SimpleNamespace(is_connected=lambda: False)

  async def launch(**_options):
    return browser

  async def stop_runtime():
    pytest.fail("A lost driver cannot confirm browser shutdown.")

  async def start():
    connection = SimpleNamespace(_transport=SimpleNamespace(_proc=driver))
    return SimpleNamespace(chromium=SimpleNamespace(launch=launch), stop=stop_runtime,
                           _impl_obj=SimpleNamespace(_connection=connection))

  async def run():
    cleanup = live_session._SessionCleanup()
    async with live_session._open_live_browser(True, cleanup):
      driver.returncode = 17
    assert cleanup.close_browser is not None
    assert "before browser shutdown could be verified" in str(cleanup.first_error)

  monkeypatch.setattr(live_session, "async_playwright", lambda: SimpleNamespace(start=start))
  asyncio.run(run())
