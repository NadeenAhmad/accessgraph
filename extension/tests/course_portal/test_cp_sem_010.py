"""cp-sem-010: Course total cells are associated with the Quiz 1 row header."""
from __future__ import annotations

import csv
import hashlib
import json
import shutil
from pathlib import Path

from extension.tools.artifact_isolation import contract_from_dict, validate_case
from extension.tools.validate_artifact_contracts import load_expected_case_ids, validate_manifest
from src.analysis.evaluation.seeded_scorer import SeededScorerOptions, score_seeded_experiment

from .helpers import (
  CLEAN,
  build_candidates,
  capture,
  check_single_fault,
  course_browser,
  course_spa,
  open_course_portal_run,
  registry_variant,
  resolve_profile,
  run_async,
  score,
  score_counterfactual,
)

CASE = "cp-sem-010"
PROFILE = f"course-portal-{CASE}"
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
TRACKER = REPOSITORY_ROOT / "extension/benchmarks/case-tracker-extension.csv"
CONTRACT_PATH = REPOSITORY_ROOT / "extension/artifact_validation/contracts/course-review-pending/cp-sem-010.json"
COHORT_PATH = REPOSITORY_ROOT / "extension/artifact_validation/cohorts/course-cp-sem-010-review-pending.json"
MANIFEST_PATH = REPOSITORY_ROOT / "extension/artifact_validation/course-cp-sem-010-manifest.json"
REGISTRY_PATH = REPOSITORY_ROOT / "extension/registry/course-portal/benchmark-case-registry.json"
FOOTER_VALUES = ["95/110", "100%", "18 December 2026", "In progress"]
COLUMNS = ["score", "weight", "due", "status"]


def _tracker_row() -> dict[str, str]:
  with TRACKER.open(encoding="utf-8-sig", newline="") as handle:
    matches = [row for row in csv.DictReader(handle) if row["case_id"] == CASE]
  assert len(matches) == 1
  return matches[0]


def _gradebook_candidate(candidates: list[dict]) -> dict:
  matches = [
    candidate for candidate in candidates
    if candidate["evidence"]["primary"]["table"]["caption"]
    == "Data Analysis Basics, Autumn term 2026"
  ]
  assert len(matches) == 1
  return matches[0]


async def _inspect(page) -> dict:
  return await page.evaluate("""() => {
    const table = document.querySelector('[data-testid="gradebook-table"]');
    const footerCells = Array.from(table.querySelectorAll('tfoot td'));
    const ids = Array.from(document.querySelectorAll('[id]')).map((node) => node.id);
    const references = footerCells.map((cell) => cell.getAttribute('headers').split(/\\s+/).map((id) => ({
      id,
      text: document.getElementById(id)?.textContent?.trim() ?? null,
    })));
    return {
      route: window.location.pathname,
      caption: table.caption.textContent.trim(),
      activeTerm: Array.from(document.querySelectorAll('[role="tab"][aria-selected="true"]')).map((node) => node.textContent.trim()),
      footerValues: footerCells.map((cell) => cell.textContent.trim()),
      footerHeaders: footerCells.map((cell) => cell.getAttribute('headers')),
      references,
      duplicateIds: [...new Set(ids.filter((id, index) => ids.indexOf(id) !== index))],
      quiz1Values: Array.from(document.querySelectorAll('[data-testid="gradebook-row-quiz1"] td')).map((cell) => cell.textContent.trim()),
      sessionsCaption: document.querySelector('[data-testid="sessions-table"] caption').textContent.trim(),
      sessionsHeaders: Array.from(document.querySelectorAll('[data-testid="sessions-table"] td')).map((cell) => cell.getAttribute('headers')),
    };
  }""")


async def _set_footer_row_header(page, row_header: str, count: int = 4) -> None:
  await page.locator('[data-testid="gradebook-row-total"] td').evaluate_all(
    """(cells, args) => cells.slice(0, args.count).forEach((cell) => {
      const tokens = cell.getAttribute('headers').split(/\\s+/);
      cell.setAttribute('headers', [args.rowHeader, ...tokens.slice(1)].join(' '));
    })""",
    {"rowHeader": row_header, "count": count},
  )


async def _remove_footer_headers(page) -> None:
  await page.locator('[data-testid="gradebook-row-total"] td').evaluate_all(
    "cells => cells.forEach((cell) => cell.removeAttribute('headers'))"
  )


def _sha256(path: Path) -> str:
  return hashlib.sha256(path.read_bytes()).hexdigest()


def _copy_with_canonical_state(source: Path, destination: Path, state_id: str) -> Path:
  shutil.copytree(source, destination)
  state_metadata = destination / "states/state_0000/metadata.json"
  metadata = json.loads(state_metadata.read_text(encoding="utf-8"))
  metadata["focused_acquisition"]["benchmark_state_id"] = state_id
  state_metadata.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

  run_metadata = destination / "run_metadata.json"
  run = json.loads(run_metadata.read_text(encoding="utf-8"))
  run["states"][0]["benchmark_state_id"] = state_id
  run_metadata.write_text(json.dumps(run, indent=2), encoding="utf-8")

  graph_path = destination / "graph.json"
  graph = json.loads(graph_path.read_text(encoding="utf-8"))
  graph["nodes"][0]["benchmark_state_id"] = state_id
  graph_path.write_text(json.dumps(graph, indent=2), encoding="utf-8")
  return destination


def _copy_with_candidate_partitions(
  source: Path,
  destination: Path,
  label: str,
  partitions: tuple[tuple[int, ...], ...],
  mutate_cells=None,
) -> tuple[Path, list[str]]:
  shutil.copytree(source, destination)
  candidate_path = destination / "candidates/candidates.jsonl"
  records = [
    json.loads(line)
    for line in candidate_path.read_text(encoding="utf-8").splitlines()
    if line
  ]
  gradebook = [
    candidate for candidate in records
    if candidate["evidence"]["primary"]["table"]["caption"]
    == "Data Analysis Basics, Autumn term 2026"
  ]
  assert len(gradebook) == 1
  template = gradebook[0]
  output = [candidate for candidate in records if candidate is not template]
  candidate_ids = []

  for index, seeded_columns in enumerate(partitions, start=1):
    candidate = json.loads(json.dumps(template))
    candidate_id = f"{CASE}-{label}-{index}"
    candidate["candidate_id"] = candidate_id
    candidate_ids.append(candidate_id)
    context = candidate["evidence"]["supporting"]["table_header_association_context_v1"]
    cells = context["associated_data_cells"]
    assert len(cells) == 20
    for cell in cells:
      column_index = cell.get("column_index")
      if cell.get("row_index") != 5 or column_index not in range(1, 5):
        continue
      if column_index in seeded_columns:
        continue
      assert cell["header_ids"][0] == "grade-row-quiz1"
      cell["header_ids"][0] = "grade-row-total"
      row_header = next(
        header for header in cell["associated_headers"]
        if header["id"] == "grade-row-quiz1"
      )
      row_header.update({
        "id": "grade-row-total",
        "text": "Course total",
        "scope": "row",
        "row_index": 5,
        "column_index": 0,
        "selector": "#grade-row-total",
      })
    if mutate_cells is not None:
      assert len(partitions) == 1
      mutate_cells(cells)
    output.append(candidate)

  candidate_path.write_text(
    "\n".join(json.dumps(candidate) for candidate in output) + "\n",
    encoding="utf-8",
  )
  return destination, candidate_ids


def test_cp_sem_010_registration_is_precise_and_review_pending():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {
    "course.grades.totalRow": {"rowHeaderId": "grade-row-quiz1"}
  }

  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/grades"]}
  expected = variant["expected_evidence"]
  assert "all_of" not in expected
  assert expected["bucket"] == "tables"
  assert expected["selector_hint"] == '[data-testid="gradebook-table"]'
  assert expected["attributes"] == {
    "caption": "Data Analysis Basics, Autumn term 2026",
    "header_count": 10,
    "data_cell_count": 20,
  }
  context = expected["candidate_evidence"]["supporting"][
    "table_header_association_context_v1"
  ]
  assert context["relationship_summary"] == {
    "total_associated_data_cell_count": 20,
    "included_associated_data_cell_count": 20,
    "associated_data_cells_omitted": False,
    "associated_data_cell_selection_strategy": "all",
  }
  cells = context["associated_data_cells"]
  assert len(cells) == 4
  column_labels = {
    "score": "Score",
    "weight": "Weight",
    "due": "Due date",
    "status": "Status",
  }
  for column_index, (column, value, cell) in enumerate(
    zip(COLUMNS, FOOTER_VALUES, cells), start=1
  ):
    assert cell == {
      "text": value,
      "header_ids": ["grade-row-quiz1", f"grade-col-{column}"],
      "headers_all_resolved": True,
      "row_index": 5,
      "column_index": column_index,
      "associated_headers": [
        {
          "id": "grade-row-quiz1",
          "text": "Quiz 1",
          "scope": "row",
          "row_index": 1,
          "column_index": 0,
        },
        {
          "id": f"grade-col-{column}",
          "text": column_labels[column],
          "scope": "col",
          "row_index": 0,
          "column_index": column_index,
        },
      ],
    }

  assert _tracker_row()["status"] == "implemented"
  contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
  assert contract["draft_review"]["status"] == "review-pending"


def test_cp_sem_010_requires_all_footer_relationships_in_one_candidate(
  course_spa, course_browser, tmp_path,
):
  async def verify():
    seeded_dir = tmp_path / CASE / "candidate-scope-seeded"
    _, browser = course_browser
    async with open_course_portal_run(
      browser,
      base_url=course_spa.base_url,
      profile=PROFILE,
      target_state="grades",
    ) as run:
      await capture(
        run.page,
        seeded_dir,
        state_name="grades",
        action_path=["open Grades"],
        selectors=['[data-testid="gradebook-table"]'],
      )
    build_candidates(seeded_dir, "table-header-association-mismatch")

    split_scenarios = {
      "four-way": ((1,), (2,), (3,), (4,)),
      "two-two": ((1, 2), (3, 4)),
      "three-one": ((1, 2, 3), (4,)),
    }
    for label, partitions in split_scenarios.items():
      split_dir, split_ids = _copy_with_candidate_partitions(
        seeded_dir,
        tmp_path / CASE / f"candidate-scope-{label}",
        label,
        partitions,
      )
      result = score_seeded_experiment(SeededScorerOptions(
        run_dir=split_dir,
        config_id=PROFILE,
        registry_path=REGISTRY_PATH,
        score_run_id=f"{PROFILE}-{label}",
      ))
      assert result.summary["counts"]["expected_seeds"] == 1
      assert result.summary["counts"]["recovered_seeds"] == 0
      assert result.summary["counts"]["matched_candidates"] == 0
      assert result.summary["results"][0]["matched_candidates"] == []
      assert split_ids

    def duplicate_due_date_cell(cells):
      due_date = next(
        cell for cell in cells
        if cell.get("row_index") == 5 and cell.get("column_index") == 3
      )
      status_index = next(
        index for index, cell in enumerate(cells)
        if cell.get("row_index") == 5 and cell.get("column_index") == 4
      )
      cells[status_index] = json.loads(json.dumps(due_date))

    def move_status_cell_to_wrong_row(cells):
      status = next(
        cell for cell in cells
        if cell.get("row_index") == 5 and cell.get("column_index") == 4
      )
      assert status["text"] == "In progress"
      assert status["header_ids"] == ["grade-row-quiz1", "grade-col-status"]
      assert status["headers_all_resolved"] is True
      status["row_index"] = 4

    candidate_mutations = {
      "duplicate-footer-evidence": duplicate_due_date_cell,
      "wrong-footer-position": move_status_cell_to_wrong_row,
    }
    for label, mutate_cells in candidate_mutations.items():
      counterfactual_dir, candidate_ids = _copy_with_candidate_partitions(
        seeded_dir,
        tmp_path / CASE / f"candidate-scope-{label}",
        label,
        ((1, 2, 3, 4),),
        mutate_cells=mutate_cells,
      )
      result = score_seeded_experiment(SeededScorerOptions(
        run_dir=counterfactual_dir,
        config_id=PROFILE,
        registry_path=REGISTRY_PATH,
        score_run_id=f"{PROFILE}-{label}",
      ))
      assert result.summary["counts"]["expected_seeds"] == 1
      assert result.summary["counts"]["recovered_seeds"] == 0
      assert result.summary["counts"]["matched_candidates"] == 0
      assert result.summary["results"][0]["matched_candidates"] == []
      assert candidate_ids

    valid_dir, valid_ids = _copy_with_candidate_partitions(
      seeded_dir,
      tmp_path / CASE / "candidate-scope-valid",
      "valid",
      ((1, 2, 3, 4),),
    )
    result = score_seeded_experiment(SeededScorerOptions(
      run_dir=valid_dir,
      config_id=PROFILE,
      registry_path=REGISTRY_PATH,
      score_run_id=f"{PROFILE}-valid",
    ))
    matched = result.summary["results"][0]["matched_candidates"]
    assert result.summary["counts"]["expected_seeds"] == 1
    assert result.summary["counts"]["recovered_seeds"] == 1
    assert result.summary["counts"]["matched_candidates"] == 1
    assert [candidate["candidate_id"] for candidate in matched] == valid_ids

  run_async(course_browser, verify())


def test_cp_sem_010_browser_evidence_recovery_and_counterfactuals(
  course_spa, course_browser, tmp_path,
):
  async def acquire(label: str, profile: str, mutate=None):
    run_dir = tmp_path / CASE / label
    _, browser = course_browser
    async with open_course_portal_run(
      browser, base_url=course_spa.base_url, profile=profile, target_state="grades"
    ) as run:
      page = run.page
      if mutate is not None:
        await mutate(page)
      observed = await _inspect(page)
      await capture(
        page,
        run_dir,
        state_name="grades",
        action_path=["open Grades"],
        selectors=['[data-testid="gradebook-table"]'],
      )
    build_candidates(run_dir, "table-header-association-mismatch")
    return run_dir, observed

  async def verify():
    clean_dir, clean = await acquire("clean", CLEAN)
    seeded_dir, seeded = await acquire("seeded", PROFILE)
    restored_dir, restored = await acquire("clean-after-seeded", CLEAN)
    sibling_dir, sibling = await acquire("sibling-cp-sem-058", "course-portal-cp-sem-058")
    one_dir, _ = await acquire(
      "one-footer-cell", CLEAN, lambda page: _set_footer_row_header(page, "grade-row-quiz1", 1)
    )
    three_dir, _ = await acquire(
      "three-footer-cells", CLEAN, lambda page: _set_footer_row_header(page, "grade-row-quiz1", 3)
    )
    project_dir, _ = await acquire(
      "project-row-header", CLEAN, lambda page: _set_footer_row_header(page, "grade-row-project")
    )
    midterm_dir, _ = await acquire(
      "midterm-row-header", CLEAN, lambda page: _set_footer_row_header(page, "grade-row-midterm")
    )
    missing_tail_dir, _ = await acquire("missing-footer-evidence", CLEAN, _remove_footer_headers)

    async def blank_quiz1_header(page):
      await _set_footer_row_header(page, "grade-row-quiz1")
      await page.locator("#grade-row-quiz1").evaluate("node => { node.textContent = ''; }")

    missing_text_dir, _ = await acquire("missing-associated-header-text", CLEAN, blank_quiz1_header)
    unresolved_dir, _ = await acquire(
      "unresolved-row-header", CLEAN, lambda page: _set_footer_row_header(page, "grade-row-missing")
    )

    clean_headers = [f"grade-row-total grade-col-{column}" for column in COLUMNS]
    seeded_headers = [f"grade-row-quiz1 grade-col-{column}" for column in COLUMNS]
    invariant = {
      "route": "/grades",
      "caption": "Data Analysis Basics, Autumn term 2026",
      "activeTerm": ["Autumn term"],
      "footerValues": FOOTER_VALUES,
      "duplicateIds": [],
      "quiz1Values": ["18/20", "10%", "18 September 2026", "Graded"],
      "sessionsCaption": "Weekly live sessions for Data Analysis Basics",
    }
    for observed in (clean, seeded, restored, sibling):
      assert {key: observed[key] for key in invariant} == invariant
    assert clean["footerHeaders"] == restored["footerHeaders"] == clean_headers
    assert seeded["footerHeaders"] == seeded_headers
    assert sibling["footerHeaders"] == clean_headers
    assert clean["sessionsHeaders"] == seeded["sessionsHeaders"] == restored["sessionsHeaders"]
    assert [[item["text"] for item in refs] for refs in seeded["references"]] == [
      ["Quiz 1", "Score"],
      ["Quiz 1", "Weight"],
      ["Quiz 1", "Due date"],
      ["Quiz 1", "Status"],
    ]

    candidates = {}
    for label, run_dir in (("clean", clean_dir), ("seeded", seeded_dir)):
      built = build_candidates(run_dir, "table-header-association-mismatch")
      assert len(built) == 2
      candidates[label] = _gradebook_candidate(built)
      context = candidates[label]["evidence"]["supporting"]["table_header_association_context_v1"]
      assert len(context["associated_data_cells"]) == 20
      assert context["relationship_summary"] == {
        "uses_headers_attribute": True,
        "all_included_associations_resolved": True,
        "total_associated_data_cell_count": 20,
        "included_associated_data_cell_count": 20,
        "associated_data_cells_omitted": False,
        "associated_data_cell_selection_strategy": "all",
        "syntax_notes": "Invalid or unresolved header references are excluded from this semantic candidate rule.",
      }
      footer = [cell for cell in context["associated_data_cells"] if cell["row_index"] == 5]
      assert [cell["text"] for cell in footer] == FOOTER_VALUES
      expected_row = "grade-row-total" if label == "clean" else "grade-row-quiz1"
      assert [cell["header_ids"] for cell in footer] == [
        [expected_row, f"grade-col-{column}"] for column in COLUMNS
      ]
      assert all(cell["headers_all_resolved"] for cell in footer)

    assert score(clean_dir, config_id=PROFILE, label="clean", expected=0) == []
    matched = score(seeded_dir, config_id=PROFILE, label="seeded", expected=1)
    assert len(matched) == 1
    assert score(restored_dir, config_id=PROFILE, label="clean-after-seeded", expected=0) == []
    wrong_state_dir = _copy_with_canonical_state(
      seeded_dir, tmp_path / CASE / "wrong-canonical-state", "CP-S008"
    )
    assert score(
      wrong_state_dir, config_id=PROFILE, label="wrong-canonical-state", expected=0
    ) == []
    for label, run_dir in (
      ("one-footer-cell", one_dir),
      ("three-footer-cells", three_dir),
      ("project-row-header", project_dir),
      ("midterm-row-header", midterm_dir),
      ("missing-footer-evidence", missing_tail_dir),
      ("missing-associated-header-text", missing_text_dir),
      ("unresolved-row-header", unresolved_dir),
    ):
      assert score(run_dir, config_id=PROFILE, label=label, expected=0) == []

    # The real seeded page must not activate any neighboring Grades-table design.
    for sibling_case in ("cp-sem-008", "cp-sem-011", "cp-sem-012", "cp-sem-058"):
      assert score(
        seeded_dir,
        config_id=f"course-portal-{sibling_case}",
        label=f"sibling-{sibling_case}",
        expected=0,
      ) == []

    expected = lambda variant: variant["expected_evidence"]
    counterfactuals = {
      "wrong-table": lambda variant: expected(variant).update(
        selector_hint='[data-testid="sessions-table"]'
      ),
      "wrong-caption": lambda variant: expected(variant)["attributes"].update(
        caption="Weekly live sessions for Data Analysis Basics"
      ),
      "wrong-route": lambda variant: variant["expected_state"].update(routes=["/help"]),
    }
    for label, mutate in counterfactuals.items():
      assert score_counterfactual(
        seeded_dir, case_id=CASE, label=label, scratch=tmp_path, mutate=mutate
      ) == (0, 0)

    return clean_dir, seeded_dir

  clean_dir, seeded_dir = run_async(course_browser, verify())
  report = check_single_fault(
    clean_dir, seeded_dir, "CP-S009", scope_testids=("grade-row-total",)
  )
  assert len(report["dom_changed_lines"]) == 8
  assert _sha256(clean_dir / "states/state_0000/screenshot.png") == _sha256(
    seeded_dir / "states/state_0000/screenshot.png"
  )
  assert (clean_dir / "states/state_0000/aria_snapshot.json").read_bytes() == (
    seeded_dir / "states/state_0000/aria_snapshot.json"
  ).read_bytes()

  contract = contract_from_dict(json.loads(CONTRACT_PATH.read_text(encoding="utf-8")))
  artifact_report = validate_case(clean_dir, seeded_dir, contract)
  assert artifact_report["overall_status"] == "PASS"
  assert artifact_report["dom_isolation_result"]["status"] == "PASS"
  assert artifact_report["ax_isolation_result"]["status"] == "PASS"
  assert artifact_report["unexpected_differences"] == []

  expected = load_expected_case_ids(COHORT_PATH)
  batch = validate_manifest(MANIFEST_PATH, tmp_path, expected)
  assert batch["case_count"] == 1
  assert batch["cases"] == {CASE: "PASS"}
