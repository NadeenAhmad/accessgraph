"""Ownership of the local benchmark build and preview subprocesses."""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from collections.abc import Callable


SHUTDOWN_TIMEOUT = 5
POLL_INTERVAL = 0.05

# The Windows bootstrap cannot start the command until the parent has assigned
# its process handle to our job. The real command never inherits this gate.
_WINDOWS_GATE = (
  "import subprocess, sys; "
  "permission = sys.stdin.buffer.read(1); "
  "sys.exit(subprocess.call(sys.argv[1:], stdin=subprocess.DEVNULL) "
  "if permission == b'1' else 1)"
)


class ProcessStartError(RuntimeError):
  def __init__(self, error: BaseException, cleanup: Callable[[], None]) -> None:
    super().__init__(f"Could not establish benchmark process ownership: {error}")
    self.cleanup = cleanup


def _wait_until(done: Callable[[], bool], message: str, timeout: float) -> None:
  deadline = time.monotonic() + timeout
  while not done():
    if time.monotonic() >= deadline:
      raise RuntimeError(message)
    time.sleep(POLL_INTERVAL)


class OwnedProcess:
  """Keep the original process object and, on Windows, the private job alive."""

  def __init__(self, process: subprocess.Popen, job=None) -> None:
    self._process = process
    self._job = job
    self._group_signalled = False
    self._stopped = False

  @property
  def returncode(self) -> int | None:
    return self.poll()

  def _poll_posix(self) -> int | None:
    if signal.getsignal(signal.SIGCHLD) != signal.SIG_DFL:
      raise RuntimeError("Cannot verify benchmark process ownership with a custom SIGCHLD handler.")
    if self._process.returncode is not None:
      raise RuntimeError("The benchmark process-group leader was already reaped.")
    try:
      state = os.waitid(os.P_PID, self._process.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
    except ChildProcessError as exc:
      raise RuntimeError("The benchmark process-group leader is no longer an owned child.") from exc
    if state is None or state.si_pid == 0:
      return None
    return state.si_status if state.si_code == os.CLD_EXITED else -state.si_status

  def poll(self) -> int | None:
    if self._job is not None or self._group_signalled or self._stopped:
      return self._process.poll()
    return self._poll_posix()

  def wait_for_exit(self, timeout: float) -> int:
    deadline = time.monotonic() + timeout
    while (result := self.poll()) is None:
      if time.monotonic() >= deadline:
        raise subprocess.TimeoutExpired(self._process.args, timeout)
      time.sleep(POLL_INTERVAL)
    return result

  def _group_absent(self) -> bool:
    # Only a non-signalling probe is permitted after reaping the leader.
    try:
      os.killpg(self._process.pid, 0)
    except ProcessLookupError:
      return True
    except PermissionError:
      return False
    return False

  def stop(self) -> None:
    if self._stopped:
      return
    if self._job is not None:
      if self._job.active():
        self._job.terminate()
      _wait_until(lambda: not self._job.active(), "The owned Windows job is not empty.", SHUTDOWN_TIMEOUT)
      self._process.wait(timeout=SHUTDOWN_TIMEOUT)
      self._job.close()
    else:
      if not self._group_signalled:
        # The private Popen is never polled or waited on before this signal.
        # An exited but unreaped session leader still pins the group ID.
        self._poll_posix()
        try:
          os.killpg(self._process.pid, signal.SIGKILL)
        except ProcessLookupError:
          pass
        self._group_signalled = True
      self._process.wait(timeout=SHUTDOWN_TIMEOUT)
      _wait_until(self._group_absent, "Cannot confirm the owned POSIX process group is gone.", SHUTDOWN_TIMEOUT)
    self._stopped = True


def _start_windows(command, options, *, job_factory, spawn=subprocess.Popen) -> OwnedProcess:
  job = job_factory()
  gate = None
  assigned = False
  try:
    gate = spawn([sys.executable, "-I", "-S", "-c", _WINDOWS_GATE, *command],
                 stdin=subprocess.PIPE, **options)
    job.assign(gate)
    assigned = True
    gate.stdin.write("1")
    gate.stdin.flush()
    gate.stdin.close()
    return OwnedProcess(gate, job)
  except BaseException as error:
    owned = OwnedProcess(gate, job) if assigned else None

    def cleanup() -> None:
      if gate is not None:
        if owned is not None:
          owned.stop()
          gate.stdin.close()
          return
        # The gate never received permission; no benchmark child was started.
        if gate.poll() is None:
          gate.kill()
        gate.wait(timeout=SHUTDOWN_TIMEOUT)
        if gate.stdin is not None:
          gate.stdin.close()
      job.close()

    try:
      cleanup()
    except Exception as cleanup_error:
      error.add_note(f"Launch gate cleanup also failed: {cleanup_error}")
      raise ProcessStartError(error, cleanup) from error
    raise


def start_owned_process(command, *, cwd, stdout, stderr) -> OwnedProcess:
  options = dict(cwd=cwd, stdout=stdout, stderr=stderr, text=True)
  if os.name == "nt":
    return _start_windows(command, options, job_factory=_WindowsJob)
  if not all(hasattr(os, name) for name in ("waitid", "P_PID", "WNOWAIT")):
    raise RuntimeError("Live benchmark commands require non-reaping waitid support.")
  if signal.getsignal(signal.SIGCHLD) != signal.SIG_DFL:
    raise RuntimeError("Live benchmark commands require the default SIGCHLD handler.")
  process = subprocess.Popen(command, start_new_session=True, stdin=subprocess.DEVNULL, **options)
  return OwnedProcess(process)


def stop_owned_process(process: OwnedProcess) -> None:
  process.stop()


class _WindowsJob:
  def __init__(self) -> None:
    import ctypes
    from ctypes import wintypes

    class BasicLimits(ctypes.Structure):
      _fields_ = [
        ("time_per_process", ctypes.c_longlong), ("time_per_job", ctypes.c_longlong),
        ("flags", wintypes.DWORD), ("min_working_set", ctypes.c_size_t),
        ("max_working_set", ctypes.c_size_t), ("active_limit", wintypes.DWORD),
        ("affinity", ctypes.c_size_t), ("priority_class", wintypes.DWORD),
        ("scheduling_class", wintypes.DWORD),
      ]

    class ExtendedLimits(ctypes.Structure):
      _fields_ = [
        ("basic", BasicLimits), ("io_counters", ctypes.c_ulonglong * 6),
        ("process_memory_limit", ctypes.c_size_t), ("job_memory_limit", ctypes.c_size_t),
        ("peak_process_memory", ctypes.c_size_t), ("peak_job_memory", ctypes.c_size_t),
      ]

    class Accounting(ctypes.Structure):
      _fields_ = [
        ("times", ctypes.c_longlong * 4), ("page_faults", wintypes.DWORD),
        ("total_processes", wintypes.DWORD), ("active", wintypes.DWORD),
        ("terminated", wintypes.DWORD),
      ]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    pointer, dword, handle = ctypes.c_void_p, wintypes.DWORD, wintypes.HANDLE
    signatures = {
      "CreateJobObjectW": ([pointer, wintypes.LPCWSTR], handle),
      "SetInformationJobObject": ([handle, ctypes.c_int, pointer, dword], wintypes.BOOL),
      "AssignProcessToJobObject": ([handle, handle], wintypes.BOOL),
      "QueryInformationJobObject": ([handle, ctypes.c_int, pointer, dword, pointer], wintypes.BOOL),
      "TerminateJobObject": ([handle, wintypes.UINT], wintypes.BOOL),
      "CloseHandle": ([handle], wintypes.BOOL),
    }
    for name, (params, result) in signatures.items():
      function = getattr(kernel, name)
      function.argtypes, function.restype = params, result
    self._kernel = kernel
    self._ctypes = ctypes
    self._accounting = Accounting
    self._handle = kernel.CreateJobObjectW(None, None)
    if not self._handle:
      raise ctypes.WinError(ctypes.get_last_error())
    limits = ExtendedLimits()
    limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE; no breakaway flags.
    try:
      self._check(kernel.SetInformationJobObject(self._handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)))
    except BaseException:
      self.close()
      raise

  def _check(self, ok, operation: str = "Windows job operation") -> None:
    if not ok:
      exc = self._ctypes.WinError(self._ctypes.get_last_error())
      raise RuntimeError(f"{operation} failed: {exc}") from exc

  def assign(self, gate: subprocess.Popen) -> None:
    self._check(self._kernel.AssignProcessToJobObject(self._handle, int(gate._handle)),
                "AssignProcessToJobObject (no breakaway fallback)")

  def active(self) -> int:
    data = self._accounting()
    c = self._ctypes
    self._check(self._kernel.QueryInformationJobObject(self._handle, 1, c.byref(data), c.sizeof(data), None))
    return data.active

  def terminate(self) -> None:
    self._check(self._kernel.TerminateJobObject(self._handle, 1))

  def close(self) -> None:
    if self._handle:
      self._check(self._kernel.CloseHandle(self._handle))
      self._handle = None


# Helpers of the benchmark version used for the paper evaluation (dataset commit d98f636a); some capture tests
# still use them. They are kept unchanged next to the newer OwnedProcess API above.
SHUTDOWN_TIMEOUT_SECONDS = 5
PROCESS_GROUP_POLL_INTERVAL_SECONDS = 0.05


def process_group_popen_options() -> dict[str, Any]:
  if os.name == "nt":
    return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
  return {"start_new_session": True}


def _wait_for_process_exit(process: subprocess.Popen, timeout: float) -> None:
  try:
    process.wait(timeout=timeout)
  except subprocess.TimeoutExpired:
    process.kill()
    process.wait(timeout=timeout)


def _stop_windows_process_tree(process: subprocess.Popen, timeout: float) -> None:
  try:
    result = subprocess.run(
      ["taskkill.exe", "/PID", str(process.pid), "/T", "/F"],
      text=True,
      capture_output=True,
      timeout=timeout,
      check=False,
    )
  except subprocess.TimeoutExpired as exc:
    _wait_for_process_exit(process, timeout)
    raise RuntimeError(
      f"Timed out while stopping process tree {process.pid}."
    ) from exc

  if result.returncode != 0 and process.poll() is None:
    _wait_for_process_exit(process, timeout)
    raise RuntimeError(
      f"Could not stop process tree {process.pid}: "
      f"{result.stderr.strip() or result.stdout.strip()}"
    )
  _wait_for_process_exit(process, timeout)


def _stop_posix_process_group(process: subprocess.Popen, timeout: float) -> None:
  process_group_id = process.pid

  def group_exists() -> bool:
    try:
      os.killpg(process_group_id, 0)
    except ProcessLookupError:
      return False
    except PermissionError:
      return True
    return True

  def wait_for_group_exit() -> bool:
    deadline = time.monotonic() + timeout
    while True:
      process.poll()
      if not group_exists():
        return True
      if time.monotonic() >= deadline:
        return False
      time.sleep(PROCESS_GROUP_POLL_INTERVAL_SECONDS)

  if not group_exists():
    process.poll()
    return

  try:
    os.killpg(process_group_id, signal.SIGTERM)
  except ProcessLookupError:
    process.poll()
    return

  if not wait_for_group_exit():
    try:
      os.killpg(process_group_id, signal.SIGKILL)
    except ProcessLookupError:
      pass
    if not wait_for_group_exit():
      raise RuntimeError(f"Process group {process_group_id} did not stop.")

  process.poll()


def stop_process_tree(
  process: subprocess.Popen,
  *,
  timeout: float = SHUTDOWN_TIMEOUT_SECONDS,
) -> None:
  if os.name == "nt":
    if process.poll() is None:
      _stop_windows_process_tree(process, timeout)
    return
  _stop_posix_process_group(process, timeout)
