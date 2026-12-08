from collections import Counter
import json

import pytest

from scripts.benchmarks.explorer.dataset import Dataset, DatasetError


def test_published_dataset_reconciles():
  dataset = Dataset()
  assert len(dataset.catalogue()) == len(dataset.annotations) == 300
  assert len(dataset.statistics["applications"]) == 5
  assert len(dataset.taxonomy) == 15
  assert Counter(c["context_dependency"] for c in dataset.catalogue()) == {
    "graph_dependent": 35, "isolated_state": 265,
  }
  seeded = dataset.detail("co-sem-124")["sides"]["seeded"]["states"][0]
  assert seeded["observed_attributes"] == [
    {"locator": "address-street", "attributes": {"autocomplete": "billing address-line1"}},
  ]


@pytest.fixture
def future_release(tmp_path):
  root = tmp_path / "accessgraph-dataset"
  root.mkdir()

  def write(name, data):
    (root / name).write_text(json.dumps(data), encoding="utf-8")

  cases = [{"case_id": "new-301", "application": "new-app", "violation_type": "new-family",
            "context_dependency": "isolated_state", "description": "A neutral description",
            "affected_element": {"locators": ["target"]}}]
  annotations = [{"case_id": "new-301", "clean": "no_targeted_violation",
                  "seeded": "targeted_violation", "rationale": "Recorded rationale."}]
  for name, rows in (("cases.jsonl", cases), ("annotations.jsonl", annotations)):
    (root / name).write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
  write("dataset-manifest.json", {
    "schema_version": 1, "case_count": 1, "release_version": "2.0.0",
    "applications": {"new-app": "New App"}, "statistics": "dataset-statistics.json",
    "cases": {"path": "cases.jsonl"}, "annotations": {"path": "annotations.jsonl"},
    "taxonomy": {"path": "taxonomy.json"},
  })
  write("taxonomy.json", [{"violation_name": "new-family"}])
  one = {"count": 1, "percent_of_dataset": 100}
  zero = {"count": 0, "percent_of_dataset": 0}
  write("dataset-statistics.json", {
    "total": 1, "applications": {"new-app": one}, "violation_types": {"new-family": one},
    "context_dependency": {"isolated_state": one, "graph_dependent": zero},
    "application_by_family": {"new-family": {"new-app": 1}},
    "graph_by_family_and_application": {"new-family": {"new-app": 0}},
    "graph_by_family": {"new-family": 0}, "graph_by_application": {"new-app": 0},
  })
  return tmp_path


def test_future_case_discovered_without_registration(future_release):
  dataset = Dataset(future_release)
  assert dataset.catalogue()[0]["case_id"] == "new-301"
  assert dataset.annotations["new-301"]["rationale"] == "Recorded rationale."
  assert dataset.applications == {"new-app": "New App"}
  assert set(dataset.taxonomy) == {"new-family"}


def test_screenshot_outline_requires_verified_coordinates():
  from scripts.benchmarks.explorer.evidence_focus import highlight_box

  metrics = {"viewport": {"width": 100, "height": 80}, "scroll_offset": {"x": 0, "y": 20},
             "document": {"scroll_width": 100, "scroll_height": 200}}
  coordinates = {
    "schema_version": "coordinate_space_v1", "warnings": [],
    "bounding_boxes": {"units": "css_pixels", "origin": "viewport"},
    "screenshot": {"mode": "full_page", "image": {"width": 200, "height": 400}},
    "screenshot_capture": metrics, "evidence_capture": metrics,
  }
  context = {
    "extraction_metadata": {"coordinate_space": coordinates},
    "buttons": [{"data_testid": "change-service", "visible": True, "text": "Change service",
                 "bounding_box": {"x": 10, "y": 15, "width": 30, "height": 10}}],
  }
  box = highlight_box(context, {"change-service"}, (200, 400))
  assert box == {"x": 20, "y": 70, "width": 60, "height": 20, "image_width": 200, "image_height": 400,
                 "label": "Change service"}
  assert highlight_box(context, {"change-appointment"}, (200, 400)) is None
  assert highlight_box(context, {"change-service"}, (100, 200)) is None
  del context["extraction_metadata"]["coordinate_space"]
  assert highlight_box(context, {"change-service"}, (200, 400)) is None


@pytest.mark.parametrize("filename,message,duplicate", [
  ("cases.jsonl", "duplicate case_id", True),
  ("annotations.jsonl", "duplicate case_id", True),
  ("annotations.jsonl", "do not match", False),
  ("dataset-statistics.json", "do not reconcile", False),
])
def test_bad_membership_or_statistics_rejected(future_release, filename, message, duplicate):
  path = future_release / "accessgraph-dataset" / filename
  current = path.read_text(encoding="utf-8")
  if duplicate:
    updated = current + "\n" + current
  elif filename.endswith(".jsonl"):
    updated = '{"case_id":"different"}'
  else:
    updated = "{}"
  path.write_text(updated, encoding="utf-8")
  with pytest.raises(DatasetError, match=message):
    Dataset(future_release)
