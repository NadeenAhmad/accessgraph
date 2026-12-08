from __future__ import annotations

from unittest.mock import Mock

import pytest

from extension.scripts.task_manager import spa_process


def test_startup_failure_stops_only_the_owned_preview(monkeypatch) -> None:
  owned_process = Mock()
  stopped: list[object] = []

  monkeypatch.setattr(spa_process, "build_task_manager_app", lambda: None)
  monkeypatch.setattr(spa_process, "start_vite_preview", lambda **_kwargs: owned_process)
  monkeypatch.setattr(
    spa_process,
    "wait_for_preview",
    lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("not ready")),
  )
  monkeypatch.setattr(spa_process, "stop_process_tree", stopped.append)

  with pytest.raises(RuntimeError, match="not ready"):
    with spa_process.open_task_manager_spa(port=41791, build=True):
      raise AssertionError("unreachable")

  assert stopped == [owned_process]
