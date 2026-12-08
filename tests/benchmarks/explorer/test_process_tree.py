from __future__ import annotations

import io
import os
import signal
import subprocess
import sys
from types import SimpleNamespace

import pytest

from extension.scripts import process_tree


def mock_posix(monkeypatch, *, reaped=False, reused=False):
  # Install the API symbols even on Windows, where these paths are mocked.
  for name, value in dict(P_PID=1, WEXITED=2, WNOHANG=4, WNOWAIT=8, CLD_EXITED=1).items():
    monkeypatch.setattr(process_tree.os, name, value, raising=False)
  monkeypatch.setattr(process_tree.signal, "SIGCHLD", 17, raising=False)
  monkeypatch.setattr(process_tree.signal, "SIGKILL", 9, raising=False)
  monkeypatch.setattr(process_tree.signal, "getsignal", lambda _sig: signal.SIG_DFL)
  events = []

  class Child:
    pid = 731
    returncode = None

    def wait(self, *, timeout):
      events.append("reap")
      self.returncode = 0

    def poll(self):
      assert self.returncode is not None, "early Popen.poll() would reap the leader"
      return self.returncode

  def waitid(which, pid, flags):
    assert (which, pid, flags) == (1, 731, 14)
    events.append("non-reaping wait")
    if reaped:
      raise ChildProcessError
    return SimpleNamespace(si_pid=pid, si_code=1, si_status=0)

  def signal_group(pid, sig):
    assert pid == 731
    if sig != 0:
      assert child.returncode is None, "a group signal after reaping is unsafe"
    events.append(("group", sig))
    if sig == 0 and not reused:
      raise ProcessLookupError

  def one_probe(predicate, message, _timeout):
    if not predicate():
      raise RuntimeError(message)

  child = Child()
  monkeypatch.setattr(process_tree.os, "waitid", waitid, raising=False)
  monkeypatch.setattr(process_tree.os, "killpg", signal_group, raising=False)
  monkeypatch.setattr(process_tree, "_wait_until", one_probe)
  return process_tree.OwnedProcess(child), events


def test_posix_leader_exit_keeps_identity_until_after_last_signal(monkeypatch):
  process, events = mock_posix(monkeypatch)
  assert process.poll() == 0
  process.stop()
  process.stop()
  assert events == ["non-reaping wait", "non-reaping wait", ("group", 9), "reap", ("group", 0)]


def test_posix_already_reaped_leader_refuses_to_signal_reused_group(monkeypatch):
  process, events = mock_posix(monkeypatch, reaped=True, reused=True)
  for _ in range(2):
    with pytest.raises(RuntimeError, match="no longer an owned child"):
      process.stop()
  assert events == ["non-reaping wait", "non-reaping wait"]


def test_posix_retry_probes_but_never_signals_a_group_reused_after_reaping(monkeypatch):
  process, events = mock_posix(monkeypatch, reused=True)
  for _ in range(2):
    with pytest.raises(RuntimeError, match="Cannot confirm"):
      process.stop()
  assert events.count(("group", 9)) == 1
  assert events[-3:] == [("group", 0), "reap", ("group", 0)]


class FakeGate:
  # No PID on purpose: neither gate nor child lookup should depend on it.
  def __init__(self, events):
    self.events = events
    self.stdin = io.StringIO()
    self.returncode = None

  def kill(self):
    self.events.append("kill gated process by handle")

  def wait(self, *, timeout):
    self.events.append("wait for gated process")
    self.returncode = 0

  def poll(self):
    return self.returncode


class FakeJob:
  def __init__(self, events, *, deny=False, fail_once=False):
    self.events, self.deny, self.fail_once = events, deny, fail_once
    self.running = 1

  def assign(self, gate):
    assert gate.stdin.getvalue() == ""
    self.events.append("assign owned handle before releasing gate")
    if self.deny:
      raise OSError("nested job denied")

  def active(self):
    return self.running

  def terminate(self):
    self.events.append("terminate by job handle")
    if self.fail_once:
      self.fail_once = False
      raise OSError("controlled job termination failure")
    self.running = 0

  def close(self):
    self.events.append("close job handle")


def test_windows_denied_assignment_never_releases_bootstrap_gate():
  events = []
  gate = FakeGate(events)

  def spawn(command, *, stdin):
    assert command[1:4] == ["-I", "-S", "-c"]
    assert "stdin=subprocess.DEVNULL" in command[4]
    assert stdin == subprocess.PIPE
    return gate

  with pytest.raises(OSError, match="nested job denied"):
    process_tree._start_windows(["owned-command"], {}, job_factory=lambda: FakeJob(events, deny=True), spawn=spawn)
  assert gate.stdin.closed
  assert events == ["assign owned handle before releasing gate", "kill gated process by handle",
                    "wait for gated process", "close job handle"]


def test_windows_retry_uses_job_after_root_exit_without_parent_pid_lookup():
  events = []
  job = FakeJob(events, fail_once=True)
  gate = FakeGate(events)
  process = process_tree._start_windows(["owned-command"], {}, job_factory=lambda: job,
                                        spawn=lambda *_a, **_kw: gate)
  assert gate.stdin.closed
  # The root can be dead or its PID stale while an owned descendant survives.
  gate.returncode = 0
  assert process.poll() == 0
  with pytest.raises(OSError, match="controlled job termination failure"):
    process.stop()
  assert job.running == 1
  process.stop()
  process.stop()
  assert job.running == 0
  assert events == ["assign owned handle before releasing gate", "terminate by job handle",
                    "terminate by job handle", "wait for gated process", "close job handle"]


@pytest.mark.skipif(sys.platform != "win32", reason="Requires native Windows Job Objects")
def test_real_windows_job_terminates_descendant_after_bootstrap_exit(tmp_path):
  other = subprocess.Popen([sys.executable, "-I", "-S", "-c", "import time; time.sleep(120)"],
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
  command = [
    sys.executable, "-I", "-S", "-c",
    "import subprocess, sys; "
    "assert not sys.stdin.read(); "
    "subprocess.Popen([sys.executable, '-I', '-S', '-c', 'import time; time.sleep(120)'], "
    "stdin=subprocess.DEVNULL)",
  ]
  process = None
  try:
    process = process_tree.start_owned_process(command, cwd=tmp_path, stdout=subprocess.DEVNULL,
                                               stderr=subprocess.DEVNULL)
    assert process.wait_for_exit(15) == 0
    assert process._job.active() == 1
    process.stop()
    assert process.poll() == 0
    assert other.poll() is None
  finally:
    if process is not None:
      process.stop()
    other.terminate()
    other.wait(timeout=5)


@pytest.mark.skipif(os.name == "nt" or not hasattr(os, "waitid"), reason="Requires native POSIX waitid")
def test_real_posix_leader_remains_waitable_after_exit(tmp_path):
  other = subprocess.Popen([sys.executable, "-I", "-S", "-c", "import time; time.sleep(120)"],
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           start_new_session=True)
  process = None
  try:
    process = process_tree.start_owned_process([sys.executable, "-I", "-S", "-c", "pass"],
                                               cwd=tmp_path, stdout=subprocess.DEVNULL,
                                               stderr=subprocess.DEVNULL)
    assert process.wait_for_exit(10) == 0
    child = process._process
    assert child.returncode is None
    status = os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
    assert status.si_pid == child.pid and status.si_code == os.CLD_EXITED
    process.stop()
    assert process.poll() == 0
    assert other.poll() is None
  finally:
    if process is not None:
      process.stop()
    other.terminate()
    other.wait(timeout=5)
