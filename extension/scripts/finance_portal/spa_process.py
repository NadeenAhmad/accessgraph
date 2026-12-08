"""Build and serve the Finance Portal SPA (Vite preview) for focused acquisition."""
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
FINANCE_DIR = REPO_ROOT / "extension" / "apps" / "finance-portal"
FINANCE_HOST = "127.0.0.1"
BUILD_TIMEOUT_SECONDS = 120
READINESS_TIMEOUT_SECONDS = 20


@dataclass(frozen=True)
class FinanceSpaProcess:
  process: OwnedProcess
  base_url: str
  port: int


def npm_executable() -> str:
  return "npm.cmd" if os.name == "nt" else "npm"


def build_finance_app(*, run=subprocess.run) -> subprocess.CompletedProcess[str]:
  command = [npm_executable(), "run", "build"]
  result = run(
    command,
    cwd=FINANCE_DIR,
    stdin=subprocess.DEVNULL,
    text=True,
    capture_output=True,
    timeout=BUILD_TIMEOUT_SECONDS,
    check=False,
  )
  if result.returncode != 0:
    raise RuntimeError(
      f"Finance Portal build failed (exit {result.returncode}).\n"
      f"STDOUT:\n{result.stdout}\n\nSTDERR:\n{result.stderr}"
    )
  return result


def find_free_port() -> int:
  with closing(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) as sock:
    sock.bind((FINANCE_HOST, 0))
    return int(sock.getsockname()[1])


def _start_preview(port: int, log) -> OwnedProcess:
  vite_bin = FINANCE_DIR / "node_modules" / "vite" / "bin" / "vite.js"
  if not vite_bin.exists():
    raise FileNotFoundError(
      f"Vite not found at {vite_bin}. Run `npm ci` in {FINANCE_DIR} first."
    )
  return start_owned_process(
    ["node", str(vite_bin), "preview", "--host", FINANCE_HOST, "--port", str(port), "--strictPort"],
    cwd=FINANCE_DIR,
    stdout=log,
    stderr=subprocess.STDOUT,
  )


def _wait_until_ready(process: OwnedProcess, url: str, log) -> None:
  deadline = time.perf_counter() + READINESS_TIMEOUT_SECONDS
  last_error: Exception | None = None
  while time.perf_counter() < deadline:
    if process.poll() is not None:
      log.seek(0)
      raise RuntimeError(
        f"Finance Portal preview exited early (exit {process.returncode}).\n{log.read()}"
      )
    try:
      with urlopen(url, timeout=1) as response:
        if response.status == 200:
          return
    except Exception as error:  # noqa: BLE001 - retry until deadline
      last_error = error
      time.sleep(0.25)
  raise RuntimeError(f"Timed out waiting for Finance Portal preview at {url}: {last_error}")


@contextmanager
def open_finance_spa(
  *, port: int | None = None, build: bool = True, stop_preview=None, run_build=subprocess.run,
) -> Iterator[FinanceSpaProcess]:
  if build:
    build_finance_app(run=run_build)
  selected_port = port if port is not None else find_free_port()
  base_url = f"http://{FINANCE_HOST}:{selected_port}"
  with tempfile.TemporaryFile(mode="w+", encoding="utf-8") as log:
    process = _start_preview(selected_port, log)
    try:
      _wait_until_ready(process, f"{base_url}/accounts", log)
      yield FinanceSpaProcess(process=process, base_url=base_url, port=selected_port)
    finally:
      (stop_preview or stop_owned_process)(process)
