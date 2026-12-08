from __future__ import annotations

import asyncio
import json
import subprocess
import tempfile
import threading
from collections.abc import Awaitable, Callable, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace

from playwright.async_api import Page, async_playwright

from extension.scripts.course_portal.runner import (
  BENCHMARK_STATE_IDS as COURSE_STATE_IDS,
  STATE_ROUTES as COURSE_STATE_ROUTES,
  open_course_portal_run,
)
from extension.scripts.course_portal.spa_process import open_course_portal_spa
from extension.scripts.finance_portal.runner import (
  BENCHMARK_STATE_IDS as FINANCE_STATE_IDS,
  STATE_SETUP as FINANCE_STATE_SETUP,
  open_finance_run,
)
from extension.scripts.finance_portal.spa_process import open_finance_spa
from extension.scripts.process_tree import ProcessStartError, start_owned_process, stop_owned_process
from extension.scripts.task_manager.runner import (
  STATE_DEFINITIONS as TASK_MANAGER_STATE_DEFINITIONS,
  open_task_manager_run,
)
from extension.scripts.task_manager.spa_process import open_task_manager_spa
from scripts.benchmarks.explorer.live import (
  LiveCase as BenchmarkCase,
  LiveUnavailable as CaseConfigurationError,
  require_managed_live,
)
from scripts.benchmarks.explorer.release_booking_runner import open_booking_run
from scripts.benchmarks.explorer.release_booking import open_booking_spa
from scripts.benchmarks.explorer.release_checkout import (
  CONTROLLED_SUPPORT_ORIGIN,
  CONTROLLED_SUPPORT_RETURNS_URL,
  build_checkout_app,
  find_free_port,
  requires_controlled_support_destination,
  start_controlled_support_server,
  start_vite_preview,
  wait_for_url,
)


CHECKOUT_APP = "checkout"
BOOKING_APP = "booking-scheduler"
COURSE_APP = "course-portal"
FINANCE_APP = "finance-portal"
TASK_MANAGER_APP = "task-manager"
SUPPORTED_EXPLORER_APPS = frozenset({
  CHECKOUT_APP,
  BOOKING_APP,
  COURSE_APP,
  FINANCE_APP,
  TASK_MANAGER_APP,
})
LAUNCH_MODES = frozenset({"seeded", "clean"})
DEFAULT_LAUNCH_MODE = "seeded"
CLEANUP_PENDING_STATE = "cleanup_pending"
CLEANUP_FAILED_STATE = "cleanup_failed"
CHECKOUT_INITIAL_ROUTE = "/products"
CHECKOUT_PROFILE_GLOBAL = "__ACCESSGRAPH_CHECKOUT_PROFILE__"
CHECKOUT_SUPPORT_ORIGIN_GLOBAL = "__ACCESSGRAPH_CHECKOUT_SUPPORT_ORIGIN__"
VIEWPORT = {"width": 1280, "height": 720}
BOOKING_ROUTE_TO_STATE = {
  "/services": "services",
  "/schedule": "schedule",
  "/details": "details",
  "/review": "review",
  "/confirmation": "confirmation",
  "/help": "help",
}
COURSE_ROUTE_TO_STATE = {
  route: state for state, (route, _) in COURSE_STATE_ROUTES.items()
}
FINANCE_STATE_ID_TO_TARGET = {
  state_id: state
  for state, state_id in FINANCE_STATE_IDS.items()
  if state in FINANCE_STATE_SETUP
}
FINANCE_TARGET_ROUTES = {
  "accounts": "/accounts",
  "transactions": "/transactions",
  "transactions-page-2": "/transactions",
  "transfer": "/transfer",
  "transfer-review": "/transfer/review",
  "transfer-sent": "/transfer/sent",
  "statements": "/statements",
  "profile": "/profile",
  "help": "/help",
  "not-found": "/no-such-page",
}
TASK_MANAGER_STATE_ID_TO_TARGET = {
  state.benchmark_state_id: target_state
  for target_state, state in TASK_MANAGER_STATE_DEFINITIONS.items()
}

SessionLogger = Callable[[str], None]
VariantRunner = Callable[
  [
    BenchmarkCase,
    str | None,
    bool,
    bool,
    threading.Event,
    Callable[["SessionStatus"], None],
    SessionLogger,
    "_SessionCleanup",
  ],
  Awaitable[None],
]


class SessionError(Exception):
  """Base error for expected Explorer session failures."""


class CaseNotLaunchableError(SessionError):
  pass


class UnsupportedAppError(SessionError):
  pass


class LaunchError(SessionError):
  pass


class InvalidLaunchModeError(SessionError):
  pass


def profile_for_mode(
  benchmark_case: BenchmarkCase,
  mode: str,
) -> str | None:
  if mode not in LAUNCH_MODES:
    supported = ", ".join(sorted(LAUNCH_MODES))
    raise InvalidLaunchModeError(
      f"Unsupported launch mode {mode!r}; expected one of: {supported}."
    )
  if mode == "clean":
    if not benchmark_case.clean_profile_configured:
      raise CaseConfigurationError(
        f"Case {benchmark_case.case_id} has no clean benchmark profile configuration."
      )
    return benchmark_case.clean_profile
  return benchmark_case.executable_profile


@dataclass(frozen=True)
class SessionStatus:
  state: str
  case_id: str | None = None
  profile: str | None = None
  mode: str | None = None
  url: str | None = None
  support_url: str | None = None
  message: str | None = None

  def to_dict(self) -> dict[str, str | None]:
    data: dict[str, str | None] = {"state": self.state}
    for key in ("case_id", "profile", "mode", "url", "support_url", "message"):
      value = getattr(self, key)
      if value is not None or (key == "profile" and self.mode is not None):
        data[key] = value
    return data


@dataclass
class _SessionCleanup:
  processes: list[Callable[[], None]] = field(default_factory=list)
  close_browser: Callable[[], Awaitable[None]] | None = None
  first_error: Exception | None = None
  unverified: bool = False

  def stop_process(self, process, stop=stop_owned_process) -> None:
    def release() -> None:
      stop(process)
      if process.poll() is None:
        raise RuntimeError("The owned command is still running.")

    try:
      release()
    except Exception as exc:
      self.retain_failure(release, exc)

  def retain_failure(self, retry: Callable[[], None], error: Exception) -> None:
    self.processes.append(retry)
    self.first_error = self.first_error or error

  def run_build(self, command, *, cwd, timeout, stdin, text, capture_output, check):
    if stdin != subprocess.DEVNULL or not text or not capture_output or check:
      raise ValueError("Explorer builds require captured text output and no stdin.")
    with (
      tempfile.TemporaryFile(mode="w+", errors="replace") as stdout,
      tempfile.TemporaryFile(mode="w+", errors="replace") as stderr,
    ):
      process = start_owned_process(command, cwd=cwd, stdout=stdout, stderr=stderr)
      try:
        code = process.wait_for_exit(timeout)
      finally:
        self.stop_process(process)
      if self.processes:
        raise LaunchError("The build process could not be cleaned up.")
      stdout.seek(0)
      stderr.seek(0)
      return subprocess.CompletedProcess(command, code, stdout.read(), stderr.read())

  def retry_processes(self) -> None:
    for release in self.processes[:]:
      try:
        release()
      except Exception as exc:
        self.first_error = self.first_error or exc
      else:
        self.processes.remove(release)

  async def release_browser(self) -> None:
    if self.close_browser is not None:
      try:
        await self.close_browser()
      except Exception as exc:
        self.first_error = self.first_error or exc
      else:
        self.close_browser = None


@dataclass
class _ActiveSession:
  case_id: str
  profile: str | None
  mode: str
  stop_event: threading.Event
  ready_event: threading.Event
  cleanup_attempt_done: threading.Event
  thread: threading.Thread
  cleanup: _SessionCleanup = field(default_factory=_SessionCleanup)
  retry_browser: Callable[[], None] | None = None
  error: BaseException | None = None


class BenchmarkExplorerSession:
  def __init__(
    self,
    *,
    skip_build: bool = False,
    headless: bool = False,
    startup_timeout: float = 180,
    shutdown_timeout: float = 30,
    logger: SessionLogger | None = None,
    variant_runner: VariantRunner | None = None,
    variant_runners: Mapping[str, VariantRunner] | None = None,
  ) -> None:
    if variant_runner is not None and variant_runners is not None:
      raise ValueError("Use variant_runner or variant_runners, not both.")
    self._skip_build = skip_build
    self._headless = headless
    self._startup_timeout = startup_timeout
    self._shutdown_timeout = shutdown_timeout
    self._logger = logger or (lambda message: None)
    if variant_runner is not None:
      self._variant_runners = {
        app: variant_runner for app in SUPPORTED_EXPLORER_APPS
      }
    else:
      self._variant_runners = dict(
        variant_runners or {
          CHECKOUT_APP: run_checkout_variant,
          BOOKING_APP: run_booking_variant,
          COURSE_APP: run_course_variant,
          FINANCE_APP: run_finance_variant,
          TASK_MANAGER_APP: run_task_manager_variant,
        }
      )
    self._lifecycle_lock = threading.RLock()
    self._lock = threading.RLock()
    self._status = SessionStatus(state="idle")
    self._active: _ActiveSession | None = None

  def status(self) -> SessionStatus:
    with self._lock:
      return self._status

  def open_case(
    self,
    benchmark_case: BenchmarkCase,
    *,
    mode: str = DEFAULT_LAUNCH_MODE,
  ) -> SessionStatus:
    if not self._lifecycle_lock.acquire(blocking=False):
      raise CaseNotLaunchableError("A live session is starting or stopping.")
    try:
      return self._open_case(benchmark_case, mode=mode)
    finally:
      self._lifecycle_lock.release()

  def _open_case(
    self,
    benchmark_case: BenchmarkCase,
    *,
    mode: str,
  ) -> SessionStatus:
    require_managed_live()
    if not benchmark_case.is_launchable:
      raise CaseNotLaunchableError(
        f"Case {benchmark_case.case_id} is not launchable."
      )
    variant_runner = self._variant_runners.get(benchmark_case.app)
    if variant_runner is None:
      raise UnsupportedAppError(
        f"Explorer launcher is not available for app {benchmark_case.app!r} yet."
      )
    profile = profile_for_mode(benchmark_case, mode)
    if mode == "seeded" and profile is None:
      raise CaseConfigurationError(
        f"Case {benchmark_case.case_id} has no {mode} benchmark profile."
      )

    with self._lock:
      if self._active is not None:
        raise CaseNotLaunchableError("Stop the current live session before launching another.")

    stop_event = threading.Event()
    ready_event = threading.Event()
    active = _ActiveSession(
      case_id=benchmark_case.case_id,
      profile=profile,
      mode=mode,
      stop_event=stop_event,
      ready_event=ready_event,
      cleanup_attempt_done=threading.Event(),
      thread=threading.Thread(),
    )

    def on_ready(status: SessionStatus) -> None:
      status = replace(status, mode=mode)
      with self._lock:
        if self._active is not active or stop_event.is_set():
          return
        self._status = status
      ready_event.set()

    async def run() -> None:
      try:
        await variant_runner(
          benchmark_case, profile, self._skip_build, self._headless,
          stop_event, on_ready, self._logger, active.cleanup,
        )
      except BaseException as exc:
        active.error = exc
        if isinstance(exc, ProcessStartError):
          active.cleanup.retain_failure(exc.cleanup, exc)
        self._logger(f"Benchmark SPA Explorer session failed: {exc}")
        if ready_event.is_set():
          # A runner that raises outside its owned cleanup callbacks did not
          # confirm teardown. Retrying what we know about cannot clear that.
          active.cleanup.unverified = True

      # Playwright resources belong to this event loop. Process handles can
      # still be retried after this worker exits.
      while active.cleanup.close_browser is not None:
        retry = asyncio.Event()
        loop = asyncio.get_running_loop()
        with self._lock:
          active.retry_browser = lambda: loop.call_soon_threadsafe(retry.set)
          self._publish_cleanup_failure(active)
        await retry.wait()
        await active.cleanup.release_browser()
        active.cleanup.retry_processes()

    def worker() -> None:
      try:
        asyncio.run(run())
      finally:
        with self._lock:
          active.retry_browser = None
          self._finish_cleanup(active)

    thread = threading.Thread(
      target=worker,
      name=f"benchmark-explorer-{benchmark_case.case_id}",
      daemon=True,
    )
    active.thread = thread
    with self._lock:
      self._active = active
      self._status = SessionStatus(
        state="starting",
        case_id=benchmark_case.case_id,
        profile=profile,
        mode=mode,
      )
    thread.start()

    if not ready_event.wait(timeout=self._startup_timeout):
      timeout_message = f"Timed out starting case {benchmark_case.case_id}."
      self._stop(pending_message=timeout_message)
      raise LaunchError(timeout_message)
    if active.error is not None:
      raise LaunchError(str(active.error) or active.error.__class__.__name__) from active.error
    status = self.status()
    if status.state == CLEANUP_FAILED_STATE:
      raise LaunchError(status.message)
    if status.state != "running":
      raise LaunchError("The live browser closed before the session was ready.")
    return status

  def stop(self) -> SessionStatus:
    if not self._lifecycle_lock.acquire(blocking=False):
      raise LaunchError("A live session is starting or stopping.")
    try:
      return self._stop()
    finally:
      self._lifecycle_lock.release()

  def _stop(self, *, pending_message: str | None = None) -> SessionStatus:
    with self._lock:
      active = self._active
      if active is None:
        self._status = SessionStatus(state="idle")
        return self._status
      retrying = self._status.state == CLEANUP_FAILED_STATE
      retry_browser = active.retry_browser if retrying else None
      if retrying:
        active.cleanup_attempt_done.clear()
      active.stop_event.set()
      self._status = replace(
        self._status, state="stopping",
        message=pending_message or f"Stopping case {active.case_id}.",
      )
      if retry_browser is not None:
        retry_browser()

    if retrying and retry_browser is None:
      active.thread.join()
      active.cleanup.retry_processes()
      with self._lock:
        self._finish_cleanup(active)
    else:
      active.cleanup_attempt_done.wait(timeout=self._shutdown_timeout)

    with self._lock:
      if self._active is active:
        if not active.cleanup_attempt_done.is_set():
          message = pending_message or f"Timed out stopping case {active.case_id}."
          message += " Cleanup is still in progress."
          self._status = replace(self._status, state=CLEANUP_PENDING_STATE, message=message)
        raise LaunchError(self._status.message)
      self._status = SessionStatus(state="idle")
      return self._status

  def _publish_cleanup_failure(self, active: _ActiveSession) -> None:
    error = active.cleanup.first_error or active.error
    message = f"Cleanup failed for {active.case_id}: {error}"
    if active.cleanup.unverified:
      message += " Runner teardown could not be verified."
    self._status = replace(self._status, state=CLEANUP_FAILED_STATE, message=message)
    active.cleanup_attempt_done.set()
    active.ready_event.set()

  def _finish_cleanup(self, active: _ActiveSession) -> None:
    if active.cleanup.processes or active.cleanup.close_browser is not None or active.cleanup.unverified:
      self._publish_cleanup_failure(active)
      return
    self._active = None
    self._status = (
      SessionStatus("error", active.case_id, active.profile, active.mode,
                    message=str(active.error) or active.error.__class__.__name__)
      if active.error else SessionStatus(state="idle")
    )
    active.cleanup_attempt_done.set()
    active.ready_event.set()

  def shutdown(self) -> SessionStatus:
    with self._lifecycle_lock:
      return self._stop()


async def _wait_for_session_end(browser, page, stop_event) -> None:
  while not stop_event.is_set() and browser.is_connected() and not page.is_closed():
    await asyncio.sleep(0.25)


@asynccontextmanager
async def _open_live_browser(headless: bool, cleanup: _SessionCleanup):
  manager = async_playwright()
  browser = None
  driver = None
  stop_runtime = getattr(manager, "__aexit__", None)
  stop_task = None

  async def close() -> None:
    nonlocal stop_task
    if driver is not None and stop_task is None and driver.returncode is not None:
      raise RuntimeError("The Playwright driver exited before browser shutdown could be verified.")
    if browser is not None and browser.is_connected():
      await browser.close()
      if browser.is_connected():
        raise RuntimeError("The owned Chromium browser is still connected.")
    if stop_runtime is not None:
      # Playwright's stop marks itself called before teardown completes.
      # Retain the result instead of treating a later no-op as confirmation.
      if stop_task is None:
        stop_task = asyncio.create_task(stop_runtime())
      await stop_task
      if driver is not None and driver.returncode != 0:
        raise RuntimeError("The Playwright driver did not exit normally.")

  cleanup.close_browser = close
  try:
    playwright = await manager.start()
    stop_runtime = playwright.stop
    # A disconnected browser alone is not proof of cleanup if its driver died.
    driver = playwright._impl_obj._connection._transport._proc
    browser = await playwright.chromium.launch(headless=headless)
    yield browser
  finally:
    await cleanup.release_browser()


async def run_checkout_variant(
  benchmark_case: BenchmarkCase,
  profile: str,
  skip_build: bool,
  headless: bool,
  stop_event: threading.Event,
  on_ready: Callable[[SessionStatus], None],
  logger: SessionLogger,
  cleanup: _SessionCleanup,
) -> None:
  support_server = None
  preview = None
  try:
    if not skip_build:
      build_checkout_app(run_build=cleanup.run_build)
    if stop_event.is_set():
      return

    needs_support_server = requires_controlled_support_destination(profile)
    if needs_support_server:
      support_server = start_controlled_support_server()
      wait_for_url(CONTROLLED_SUPPORT_RETURNS_URL, timeout_seconds=20)

    port = find_free_port()
    preview = start_vite_preview(port=port)
    initial_url = f"http://127.0.0.1:{port}{CHECKOUT_INITIAL_ROUTE}"
    wait_for_url(initial_url, timeout_seconds=20)

    async with _open_live_browser(headless, cleanup) as browser:
      context = await browser.new_context(viewport=VIEWPORT)
      await context.add_init_script(
        f"window[{json.dumps(CHECKOUT_PROFILE_GLOBAL)}] = {json.dumps(profile)};"
      )
      support_url = None
      if needs_support_server:
        support_url = CONTROLLED_SUPPORT_RETURNS_URL
        await context.add_init_script(
          f"window[{json.dumps(CHECKOUT_SUPPORT_ORIGIN_GLOBAL)}] = "
          f"{json.dumps(CONTROLLED_SUPPORT_ORIGIN)};"
        )
      page = await context.new_page()
      await page.goto(initial_url, wait_until="networkidle")
      on_ready(
        SessionStatus(
          state="running",
          case_id=benchmark_case.case_id,
          profile=profile,
          url=initial_url,
          support_url=support_url,
        )
      )

      await _wait_for_session_end(browser, page, stop_event)
  finally:
    if preview is not None:
      cleanup.stop_process(preview)
    if support_server is not None:
      cleanup.stop_process(support_server)


def booking_target_state(benchmark_case: BenchmarkCase) -> str:
  if len(benchmark_case.expected_routes) != 1:
    raise CaseConfigurationError(
      f"Booking case {benchmark_case.case_id} must declare exactly one expected route."
    )
  route = benchmark_case.expected_routes[0]
  target_state = BOOKING_ROUTE_TO_STATE.get(route)
  if target_state is None:
    supported = ", ".join(sorted(BOOKING_ROUTE_TO_STATE))
    raise CaseConfigurationError(
      f"Booking case {benchmark_case.case_id} uses unsupported route {route!r}; "
      f"expected one of: {supported}."
    )
  return target_state


def course_target_state(benchmark_case: BenchmarkCase) -> str:
  if len(benchmark_case.expected_routes) != 1:
    raise CaseConfigurationError(
      f"Course case {benchmark_case.case_id} must declare exactly one expected route."
    )
  route = benchmark_case.expected_routes[0]
  target_state = COURSE_ROUTE_TO_STATE.get(route)
  if target_state is None:
    raise CaseConfigurationError(
      f"Course case {benchmark_case.case_id} uses unsupported route {route!r}."
    )
  expected_state_id = COURSE_STATE_IDS[target_state]
  if benchmark_case.expected_state_ids not in ((), (expected_state_id,)):
    raise CaseConfigurationError(
      f"Course case {benchmark_case.case_id} route {route!r} conflicts with "
      f"canonical state {benchmark_case.expected_state_ids!r}."
    )
  return target_state


def finance_target_state(benchmark_case: BenchmarkCase) -> str:
  if len(benchmark_case.expected_state_ids) != 1:
    raise CaseConfigurationError(
      f"Finance case {benchmark_case.case_id} must declare exactly one "
      "canonical benchmark state."
    )
  state_id = benchmark_case.expected_state_ids[0]
  target_state = FINANCE_STATE_ID_TO_TARGET.get(state_id)
  if target_state is None:
    raise CaseConfigurationError(
      f"Finance case {benchmark_case.case_id} uses unsupported state {state_id!r}."
    )
  if benchmark_case.expected_routes != (FINANCE_TARGET_ROUTES[target_state],):
    raise CaseConfigurationError(
      f"Finance case {benchmark_case.case_id} state {state_id!r} conflicts "
      f"with route metadata {benchmark_case.expected_routes!r}."
    )
  return target_state


def task_manager_target_state(benchmark_case: BenchmarkCase) -> str:
  if len(benchmark_case.expected_state_ids) != 1:
    raise CaseConfigurationError(
      f"Task Manager case {benchmark_case.case_id} must declare exactly one "
      "canonical benchmark state."
    )
  state_id = benchmark_case.expected_state_ids[0]
  target_state = TASK_MANAGER_STATE_ID_TO_TARGET.get(state_id)
  if target_state is None:
    raise CaseConfigurationError(
      f"Task Manager case {benchmark_case.case_id} uses unsupported state {state_id!r}."
    )
  expected_route = TASK_MANAGER_STATE_DEFINITIONS[target_state].route
  if benchmark_case.expected_routes != (expected_route,):
    raise CaseConfigurationError(
      f"Task Manager case {benchmark_case.case_id} state {state_id!r} conflicts "
      f"with route metadata {benchmark_case.expected_routes!r}."
    )
  return target_state


async def run_booking_variant(
  benchmark_case: BenchmarkCase,
  profile: str,
  skip_build: bool,
  headless: bool,
  stop_event: threading.Event,
  on_ready: Callable[[SessionStatus], None],
  logger: SessionLogger,
  cleanup: _SessionCleanup,
) -> None:
  target_state = booking_target_state(benchmark_case)

  with open_booking_spa(
    build=not skip_build,
    stop_preview=cleanup.stop_process,
    run_build=cleanup.run_build,
  ) as spa:
    async with _open_live_browser(headless, cleanup) as browser:
      async with open_booking_run(
        browser,
        base_url=spa.base_url,
        profile=profile,
        target_state=target_state,
      ) as booking_run:
        on_ready(
          SessionStatus(
            state="running",
            case_id=benchmark_case.case_id,
            profile=profile,
            url=booking_run.page.url,
          )
        )
        await _wait_for_session_end(browser, booking_run.page, stop_event)


async def run_course_variant(
  benchmark_case: BenchmarkCase,
  profile: str,
  skip_build: bool,
  headless: bool,
  stop_event: threading.Event,
  on_ready: Callable[[SessionStatus], None],
  logger: SessionLogger,
  cleanup: _SessionCleanup,
) -> None:
  target_state = course_target_state(benchmark_case)
  with open_course_portal_spa(
    build=not skip_build,
    stop_preview=cleanup.stop_process,
    run_build=cleanup.run_build,
  ) as spa:
    async with _open_live_browser(headless, cleanup) as browser:
      async with open_course_portal_run(
        browser,
        base_url=spa.base_url,
        profile=profile,
        target_state=target_state,
      ) as course_run:
        on_ready(
          SessionStatus(
            state="running",
            case_id=benchmark_case.case_id,
            profile=profile,
            url=course_run.page.url,
          )
        )
        await _wait_for_session_end(browser, course_run.page, stop_event)


async def run_finance_variant(
  benchmark_case: BenchmarkCase,
  profile: str,
  skip_build: bool,
  headless: bool,
  stop_event: threading.Event,
  on_ready: Callable[[SessionStatus], None],
  logger: SessionLogger,
  cleanup: _SessionCleanup,
) -> None:
  target_state = finance_target_state(benchmark_case)
  with open_finance_spa(
    build=not skip_build,
    stop_preview=cleanup.stop_process,
    run_build=cleanup.run_build,
  ) as spa:
    async with _open_live_browser(headless, cleanup) as browser:
      async with open_finance_run(
        browser,
        base_url=spa.base_url,
        profile=profile,
        target_state=target_state,
      ) as finance_run:
        on_ready(
          SessionStatus(
            state="running",
            case_id=benchmark_case.case_id,
            profile=profile,
            url=finance_run.page.url,
          )
        )
        await _wait_for_session_end(browser, finance_run.page, stop_event)


async def run_task_manager_variant(
  benchmark_case: BenchmarkCase,
  profile: str | None,
  skip_build: bool,
  headless: bool,
  stop_event: threading.Event,
  on_ready: Callable[[SessionStatus], None],
  logger: SessionLogger,
  cleanup: _SessionCleanup,
) -> None:
  target_state = task_manager_target_state(benchmark_case)
  with open_task_manager_spa(
    build=not skip_build,
    stop_preview=cleanup.stop_process,
    run_build=cleanup.run_build,
  ) as spa:
    async with _open_live_browser(headless, cleanup) as browser:
      async with open_task_manager_run(
        browser,
        base_url=spa.base_url,
        profile=profile,
        target_state=target_state,
      ) as task_manager_run:
        on_ready(
          SessionStatus(
            state="running",
            case_id=benchmark_case.case_id,
            profile=profile,
            url=task_manager_run.page.url,
          )
        )
        await _wait_for_session_end(browser, task_manager_run.page, stop_event)
