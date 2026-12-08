"""Hide extension tests from the student's default `pytest` run.

Run them explicitly with: ACCESSGRAPH_EXTENSION_TESTS=1 python -m pytest extension/tests
"""
import os

if not os.environ.get("ACCESSGRAPH_EXTENSION_TESTS"):
    collect_ignore_glob = ["*"]
