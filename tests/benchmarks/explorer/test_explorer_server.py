from dataclasses import replace
import json
from pathlib import Path
import subprocess
import sys
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from scripts.benchmarks.explorer.dataset import Artifact, Dataset
from scripts.benchmarks.explorer.server import create_server


@pytest.fixture
def explorer():
  dataset = Dataset()
  with create_server(dataset=dataset) as server:
    thread = Thread(target=server.serve_forever)
    thread.start()
    try:
      yield f"http://127.0.0.1:{server.server_port}", dataset
    finally:
      server.shutdown()
      thread.join()


def test_catalogue_and_detail(explorer):
  origin, _ = explorer
  with urlopen(origin + "/api/cases") as response:
    listing = json.load(response)
  assert len(listing["cases"]) == 300
  assert len(listing["applications"]) == 5
  with urlopen(origin + "/api/coverage") as response:
    assert json.load(response)["statistics"]["context_dependency"]["graph_dependent"]["count"] == 35
  with urlopen(origin + "/api/cases/bs-sem-115") as response:
    detail = json.load(response)
  assert detail["annotation"]["seeded"] == "targeted_violation"
  clean, seeded = (detail["sides"][side] for side in ("clean", "seeded"))
  assert clean["states"][0]["route"] == seeded["states"][0]["route"] == "/review"
  assert {x["transition"]["action"]["text"] for x in (clean, seeded)} == {"Change service"}
  assert [x["transition"]["destination_route"] for x in (clean, seeded)] == ["/services", "/schedule"]
  assert detail["references"][1]["transition"]["action"]["text"] == "Change appointment"


def test_html_and_screenshot_are_served_as_data(explorer):
  origin, dataset = explorer
  with urlopen(origin + "/api/evidence/bs-sem-115/clean-0-dom") as response:
    assert response.headers.get_content_type() == "text/plain"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.read() == dataset.resolve(dataset.artifact("bs-sem-115", "clean-0-dom")).read_bytes()
  with urlopen(origin + "/api/evidence/bs-sem-115/clean-0-screenshot") as response:
    assert response.headers.get_content_type() == "image/png"
    assert response.read(8) == b"\x89PNG\r\n\x1a\n"


@pytest.mark.parametrize("route", [
  "/api/evidence/bs-sem-115/%2e%2e",
  "/api/evidence/bs-sem-115/another-case-file",
  "/api/evidence/co-sem-012/video",
  "/accessgraph-dataset/dataset-manifest.json",
  "/api/session/status",
])
def test_unbound_routes_are_not_served(explorer, route):
  origin, _ = explorer
  with pytest.raises(HTTPError) as error:
    urlopen(origin + route)
  assert error.value.code == 404


def test_resolver_rejects_escaping_relative_and_redirected_paths(explorer, monkeypatch):
  _, dataset = explorer
  for candidate in ("evidence/../dataset-manifest.json", "dataset-manifest.json", r"evidence\fixture"):
    with pytest.raises(FileNotFoundError):
      dataset.resolve(Artifact(candidate, "text/plain"))
  bound = dataset.artifact("bs-sem-115", "clean-0-dom")
  exposed = dataset.root / bound.path
  original = Path.resolve

  def resolve(candidate, *args, **kwargs):
    if candidate == exposed:
      return dataset.repo / "README.md"
    return original(candidate, *args, **kwargs)

  monkeypatch.setattr(Path, "resolve", resolve)
  with pytest.raises(FileNotFoundError):
    dataset.resolve(bound)


def test_pinned_video_supports_byte_range(explorer):
  origin, _ = explorer
  with urlopen(Request(origin + "/api/evidence/co-sem-139/video", headers={"Range": "bytes=0-31"})) as response:
    assert response.status == 206
    assert response.headers["Content-Range"].startswith("bytes 0-31/")
    assert response.headers.get_content_type() == "video/mp4"
    assert len(response.read()) == 32
  with pytest.raises(HTTPError) as error:
    urlopen(Request(origin + "/api/evidence/co-sem-139/video", headers={"Range": "bytes=999999999-"}))
  assert error.value.code == 416


def test_missing_evidence_and_unrecognized_video_identity(explorer, monkeypatch):
  origin, dataset = explorer
  artifact = dataset.artifact

  def unavailable(case, key):
    record = artifact(case, key)
    if record.repository:
      return replace(record, digest="0" * 64)
    if record.digest:
      return replace(record, digest="0" * 64)
    return replace(record, path="evidence/missing")

  monkeypatch.setattr(dataset, "artifact", unavailable)
  for url in ("/api/evidence/co-sem-139/video", "/api/evidence/cp-sem-001/video",
              "/api/evidence/co-sem-139/clean-0-dom"):
    with pytest.raises(HTTPError) as error:
      urlopen(origin + url)
    assert error.value.code == 404
  with urlopen(origin + "/api/cases/co-sem-139") as response:
    assert response.status == 200


def test_passive_startup_without_site_packages():
  result = subprocess.run(
    [sys.executable, "-B", "-S", "-c",
     "from scripts.benchmarks.explorer.server import create_server; create_server().server_close()"],
    capture_output=True, text=True, timeout=15,
  )
  assert result.returncode == 0, result.stderr
