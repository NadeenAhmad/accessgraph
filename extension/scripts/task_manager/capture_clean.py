"""Capture one neutral Task Manager clean state or supported transition."""
from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from playwright.async_api import async_playwright

from extension.scripts.task_manager.runner import (
  SUPPORTED_FUNCTIONAL_STATES,
  capture_task_manager_state,
  capture_task_manager_transition,
  open_task_manager_run,
)
from extension.scripts.task_manager.spa_process import open_task_manager_spa


async def _capture(
  *,
  output: Path,
  state: str,
  destination_state: str | None,
  skip_build: bool,
) -> None:
  with open_task_manager_spa(build=not skip_build) as spa:
    async with async_playwright() as playwright:
      browser = await playwright.chromium.launch(headless=True)
      try:
        async with open_task_manager_run(
          browser,
          base_url=spa.base_url,
          target_state=state,
        ) as run:
          if destination_state is None:
            await capture_task_manager_state(run, output)
          else:
            await capture_task_manager_transition(
              run,
              output,
              destination_state=destination_state,
            )
      finally:
        await browser.close()


def main() -> int:
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument("--output", type=Path, required=True)
  parser.add_argument("--state", choices=SUPPORTED_FUNCTIONAL_STATES, required=True)
  parser.add_argument("--destination-state", choices=SUPPORTED_FUNCTIONAL_STATES)
  parser.add_argument("--skip-build", action="store_true")
  args = parser.parse_args()
  asyncio.run(
    _capture(
      output=args.output.resolve(),
      state=args.state,
      destination_state=args.destination_state,
      skip_build=args.skip_build,
    )
  )
  return 0


if __name__ == "__main__":
  raise SystemExit(main())
