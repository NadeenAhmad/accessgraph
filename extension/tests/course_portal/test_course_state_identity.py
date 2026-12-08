from __future__ import annotations

import json

import pytest

from extension.scripts.course_portal.runner import (
  BENCHMARK_STATE_IDS_BY_ROUTE,
  COURSE_PORTAL_STATES,
  CoursePortalRunnerError,
  CoursePortalState,
  _unique_states_by_route,
  course_benchmark_state_id_for_url,
)
from src.analysis.evaluation.benchmark_registry import load_benchmark_registry
from src.analysis.evaluation.seeded_scorer import _resolve_config

from .helpers import REGISTRY


def test_course_state_inventory_has_eleven_unique_canonical_pages():
  assert len(COURSE_PORTAL_STATES) == 11
  assert len(BENCHMARK_STATE_IDS_BY_ROUTE) == 11
  assert list(BENCHMARK_STATE_IDS_BY_ROUTE.values()) == [f"CP-S{index:03d}" for index in range(1, 12)]
  for state in COURSE_PORTAL_STATES.values():
    assert course_benchmark_state_id_for_url(f"https://course.test{state.route}") == state.benchmark_state_id


def test_course_state_resolution_rejects_missing_and_ambiguous_routes():
  with pytest.raises(CoursePortalRunnerError, match="No canonical Course state"):
    course_benchmark_state_id_for_url("https://course.test/course/data-analysis/lesson-3")
  with pytest.raises(CoursePortalRunnerError, match="Multiple Course states"):
    _unique_states_by_route(
      {
        "first": CoursePortalState("CP-X001", "/shared", "First"),
        "second": CoursePortalState("CP-X002", "/shared", "Second"),
      }
    )


def test_course_registry_resolves_every_variant_to_its_canonical_state():
  registry = load_benchmark_registry(REGISTRY)
  assert registry["benchmark_state_ids_by_route"] == BENCHMARK_STATE_IDS_BY_ROUTE
  assert len(registry["variants"]) == 69
  for configuration in registry["seeded_configurations"]:
    _, (seed,) = _resolve_config(registry, configuration["configuration_id"])
    routes = seed["expected_state"]["routes"]
    assert seed["expected_state"]["benchmark_state_ids"] == [
      BENCHMARK_STATE_IDS_BY_ROUTE[route]
      for route in routes
    ]


def test_course_registry_rejects_unmapped_expected_route(tmp_path):
  manifest = json.loads(REGISTRY.read_text(encoding="utf-8"))
  manifest["benchmark_state_ids_by_route"].pop("/help")
  manifest["family_files"] = [str((REGISTRY.parent / path).resolve()) for path in manifest["family_files"]]
  invalid_registry = tmp_path / "registry.json"
  invalid_registry.write_text(json.dumps(manifest), encoding="utf-8")
  with pytest.raises(ValueError, match="routes without canonical state ids"):
    load_benchmark_registry(invalid_registry)
