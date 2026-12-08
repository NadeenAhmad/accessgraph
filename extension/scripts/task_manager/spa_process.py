"""Build and serve the imported Task Manager SPA for focused acquisition."""
from __future__ import annotations

import os
import socket
import subprocess
import tempfile
import time
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, TextIO
from urllib.request import urlopen

from extension.scripts.process_tree import OwnedProcess, start_owned_process, stop_owned_process


REPO_ROOT = Path(__file__).resolve().parents[3]
TASK_MANAGER_DIR = REPO_ROOT / "extension" / "apps" / "task-manager"
TASK_MANAGER_HOST = "127.0.0.1"
BUILD_TIMEOUT_SECONDS = 120
READINESS_TIMEOUT_SECONDS = 20


@dataclass(frozen=True)
class TaskManagerSpaProcess:
  process: OwnedProcess
  base_url: str
  port: int


def npm_executable() -> str:
  return "npm.cmd" if os.name == "nt" else "npm"


def build_task_manager_app(*, run=subprocess.run) -> subprocess.CompletedProcess[str]:
  command = [npm_executable(), "run", "build"]
  try:
    result = run(
      command,
      cwd=TASK_MANAGER_DIR,
      stdin=subprocess.DEVNULL,
      text=True,
      capture_output=True,
      timeout=BUILD_TIMEOUT_SECONDS,
      check=False,
    )
  except subprocess.TimeoutExpired as exc:
    raise RuntimeError(
      f"Task Manager build timed out after {BUILD_TIMEOUT_SECONDS} seconds.\n"
      f"STDOUT:\n{exc.stdout or ''}\n\nSTDERR:\n{exc.stderr or ''}"
    ) from exc
  if result.returncode != 0:
    raise RuntimeError(
      f"Task Manager build failed (exit {result.returncode}).\n"
      f"STDOUT:\n{result.stdout}\n\nSTDERR:\n{result.stderr}"
    )
  return result


def find_free_port() -> int:
  with closing(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) as sock:
    sock.bind((TASK_MANAGER_HOST, 0))
    return int(sock.getsockname()[1])


def start_vite_preview(*, port: int, log_file: TextIO) -> OwnedProcess:
  vite_bin = TASK_MANAGER_DIR / "node_modules" / "vite" / "bin" / "vite.js"
  if not vite_bin.exists():
    raise FileNotFoundError(
      f"Vite executable not found at {vite_bin}. Run `npm ci` in "
      f"{TASK_MANAGER_DIR} first."
    )
  return start_owned_process(
    [
      "node",
      str(vite_bin),
      "preview",
      "--host",
      TASK_MANAGER_HOST,
      "--port",
      str(port),
      "--strictPort",
    ],
    cwd=TASK_MANAGER_DIR,
    stdout=log_file,
    stderr=subprocess.STDOUT,
  )


def _read_log(log_file: TextIO) -> str:
  log_file.flush()
  log_file.seek(0)
  return log_file.read()


def wait_for_preview(
  process: OwnedProcess,
  url: str,
  log_file: TextIO,
  *,
  timeout_seconds: float = READINESS_TIMEOUT_SECONDS,
) -> None:
  deadline = time.perf_counter() + timeout_seconds
  last_error: Exception | None = None
  while time.perf_counter() < deadline:
    if process.poll() is not None:
      raise RuntimeError(
        f"Task Manager preview exited early (exit {process.returncode}).\n"
        f"{_read_log(log_file)}"
      )
    try:
      with urlopen(url, timeout=1) as response:
        if response.status == 200:
          return
    except Exception as error:  # noqa: BLE001 - retried until the deadline
      last_error = error
      time.sleep(0.25)
  raise RuntimeError(
    f"Timed out waiting for Task Manager preview at {url}: {last_error}\n"
    f"{_read_log(log_file)}"
  )


@contextmanager
def open_task_manager_spa(
  *,
  port: int | None = None,
  build: bool = True,
  stop_preview=None,
  run_build=subprocess.run,
) -> Iterator[TaskManagerSpaProcess]:
  if build:
    build_task_manager_app(run=run_build)
  selected_port = port if port is not None else find_free_port()
  base_url = f"http://{TASK_MANAGER_HOST}:{selected_port}"
  with tempfile.TemporaryFile(mode="w+", encoding="utf-8") as log_file:
    process = start_vite_preview(port=selected_port, log_file=log_file)
    try:
      wait_for_preview(process, f"{base_url}/tasks", log_file)
      yield TaskManagerSpaProcess(
        process=process,
        base_url=base_url,
        port=selected_port,
      )
    finally:
      (stop_preview or stop_owned_process)(process)
