"""Build and serve the Course Portal SPA with Vite preview (mirrors the Booking SPA process helper)."""
from __future__ import annotations

import os
import socket
import subprocess
import tempfile
import time
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator
from urllib.request import urlopen

from extension.scripts.process_tree import OwnedProcess, start_owned_process, stop_owned_process


REPO_ROOT = Path(__file__).resolve().parents[3]
COURSE_PORTAL_DIR = REPO_ROOT / "extension" / "apps" / "course-portal"
COURSE_PORTAL_HOST = "127.0.0.1"
BUILD_TIMEOUT_SECONDS = 120
READINESS_TIMEOUT_SECONDS = 20


@dataclass(frozen=True)
class CoursePortalSpaProcess:
  process: OwnedProcess
  base_url: str
  port: int


def npm_executable() -> str:
  return "npm.cmd" if os.name == "nt" else "npm"


def build_course_portal_app(*, run=subprocess.run) -> subprocess.CompletedProcess[str]:
  command = [npm_executable(), "run", "build"]
  try:
    result = run(
      command,
      cwd=COURSE_PORTAL_DIR,
      stdin=subprocess.DEVNULL,
      text=True,
      capture_output=True,
      timeout=BUILD_TIMEOUT_SECONDS,
      check=False,
    )
  except subprocess.TimeoutExpired as exc:
    raise RuntimeError(
      f"Course portal build timed out after {BUILD_TIMEOUT_SECONDS} seconds.\n"
      f"STDOUT:\n{exc.stdout or ''}\n\nSTDERR:\n{exc.stderr or ''}"
    ) from exc
  if result.returncode != 0:
    raise RuntimeError(
      f"Course portal build failed (exit code {result.returncode}).\n"
      f"STDOUT:\n{result.stdout}\n\nSTDERR:\n{result.stderr}"
    )
  return result


def find_free_port() -> int:
  with closing(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) as sock:
    sock.bind((COURSE_PORTAL_HOST, 0))
    return int(sock.getsockname()[1])


def start_vite_preview(*, port: int, log_file) -> OwnedProcess:
  vite_bin = COURSE_PORTAL_DIR / "node_modules" / "vite" / "bin" / "vite.js"
  if not vite_bin.exists():
    raise FileNotFoundError(
      f"Vite executable not found at {vite_bin}. Run `npm ci` in {COURSE_PORTAL_DIR} first."
    )
  return start_owned_process(
    ["node", str(vite_bin), "preview", "--host", COURSE_PORTAL_HOST, "--port", str(port), "--strictPort"],
    cwd=COURSE_PORTAL_DIR,
    stdout=log_file,
    stderr=subprocess.STDOUT,
  )


def wait_for_preview(process: OwnedProcess, url: str, log_file) -> None:
  deadline = time.perf_counter() + READINESS_TIMEOUT_SECONDS
  last_error: Exception | None = None
  while time.perf_counter() < deadline:
    if process.poll() is not None:
      raise RuntimeError(f"Course portal preview exited early (code {process.returncode}).\n{_read_log(log_file)}")
    try:
      with urlopen(url, timeout=1) as response:
        if response.status == 200:
          return
    except Exception as error:  # noqa: BLE001 - retried until the deadline
      last_error = error
      time.sleep(0.25)
  raise RuntimeError(f"Timed out waiting for course portal preview at {url}: {last_error}\n{_read_log(log_file)}")


def _read_log(log_file) -> str:
  log_file.flush()
  log_file.seek(0)
  return log_file.read()


@contextmanager
def open_course_portal_spa(
  *, port: int | None = None, build: bool = True, stop_preview=None, run_build=subprocess.run,
) -> Iterator[CoursePortalSpaProcess]:
  if build:
    build_course_portal_app(run=run_build)
  selected_port = port if port is not None else find_free_port()
  base_url = f"http://{COURSE_PORTAL_HOST}:{selected_port}"
  with tempfile.TemporaryFile(mode="w+", encoding="utf-8") as log_file:
    process = start_vite_preview(port=selected_port, log_file=log_file)
    try:
      wait_for_preview(process, f"{base_url}/catalog", log_file)
      yield CoursePortalSpaProcess(process=process, base_url=base_url, port=selected_port)
    finally:
      (stop_preview or stop_owned_process)(process)
