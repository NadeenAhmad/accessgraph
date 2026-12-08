from __future__ import annotations

import csv
import json
import shutil
from pathlib import Path

from extension.scripts.task_manager.runner import (
  TASK_MANAGER_TM_SEM_107_SEED,
)
from extension.tests.task_manager.helpers import (
  CLEAN,
  PROFILE_107,
  acquire_create_success_transition,
  build_candidates,
  registry_variant,
  run_async,
  score,
  score_counterfactual,
)
from extension.tools.artifact_isolation import contract_from_dict, validate_case
from extension.tools.validate_artifact_contracts import (
  load_expected_case_ids,
  validate_manifest,
)


CASE = "tm-sem-107"
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
CONTRACT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/contracts/task-manager-review-pending/tm-sem-107.json"
)
MANIFEST_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/task-manager-tm-sem-107-manifest.json"
)
COHORT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/cohorts/task-manager-tm-sem-107-review-pending.json"
)


def test_tm_sem_107_registration_and_tracker_contract() -> None:
  variant = registry_variant(CASE)
  assert variant["profile"] == PROFILE_107
  assert variant["app"] == "task-manager"
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {
    "benchmark_state_ids": ["TM-S6"],
    "routes": ["/tasks"],
  }
  assert variant["mutation_targets"] == [{
    "subject": "taskManager.document",
    "mutation_property": "lang",
  }]
  assert variant["expected_evidence"]["candidate_evidence"]["supporting"][
    "lang_mismatch_context_v1"
  ]["representative_text_samples"] == [
    {
      "text_excerpt": "Task Manager",
      "selector": "h1:nth-of-type(1)",
      "tag": "h1",
      "is_visible": True,
    },
    {
      "text_excerpt": (
        "Prepare slide outline Active Priority: High Due: 2026-06-03 Edit Delete"
      ),
      "selector": "li:nth-of-type(1)",
      "tag": "li",
      "is_visible": True,
    },
  ]
  tracker = REPOSITORY_ROOT / "extension/benchmarks/case-tracker-extension.csv"
  with tracker.open(encoding="utf-8-sig", newline="") as handle:
    rows = [row for row in csv.DictReader(handle) if row["case_id"] == CASE]
  assert len(rows) == 1
  assert rows[0]["status"] == "implemented"
  assert rows[0]["violation_type"] == "lang-mismatch"
  assert rows[0]["interaction_path"] == (
    "Open Create task -> submit empty title -> enter Draft benchmark note -> Save"
  )


async def _inspect_create_success(run):
  page = run.page
  return {
    "state": "TM-S6",
    "route": await page.evaluate("location.pathname"),
    "seeds": run.active_seed_ids,
    "lang": await page.locator("html").get_attribute("lang"),
    "html_test_id": await page.locator("html").get_attribute("data-testid"),
    "title": await page.title(),
    "heading": (await page.locator("#task-view-heading").inner_text()).strip(),
    "created_task": (
      await page.get_by_test_id("task-title-task-created-1").inner_text()
    ).strip(),
    "status": (await page.get_by_test_id("status-region").inner_text()).strip(),
    "total": (await page.get_by_test_id("summary-total").inner_text()).strip(),
    "active": (await page.get_by_test_id("summary-active").inner_text()).strip(),
    "dialog_count": await page.get_by_role("dialog").count(),
  }


def _assert_create_transition(run_dir: Path) -> None:
  transitions = json.loads((run_dir / "transitions.json").read_text(encoding="utf-8"))
  assert len(transitions) == 1
  assert transitions[0]["from"] == "state_0000"
  assert transitions[0]["to"] == "state_0001"
  action = transitions[0]["action"]
  assert action["text"] == "enter Draft benchmark note and activate Save"
  assert action["primary_trigger"]["data_testid"] == "create-task-dialog-save"
  source = json.loads(
    (run_dir / "states/state_0000/metadata.json").read_text(encoding="utf-8")
  )
  destination = json.loads(
    (run_dir / "states/state_0001/metadata.json").read_text(encoding="utf-8")
  )
  assert source["focused_acquisition"]["benchmark_state_id"] == "TM-S4"
  assert destination["focused_acquisition"]["benchmark_state_id"] == "TM-S6"
  assert destination["route"] == "/tasks"
  assert destination["parent_state"] == "state_0000"


def _replace_language_context(
  source: Path,
  destination: Path,
  *,
  body_text: str,
  sample_texts: tuple[str, ...],
) -> None:
  shutil.copytree(source, destination)
  shutil.rmtree(destination / "candidates", ignore_errors=True)
  shutil.rmtree(destination / "scores", ignore_errors=True)
  context_path = destination / "states/state_0001/accessibility_context.json"
  context = json.loads(context_path.read_text(encoding="utf-8"))
  context["page"]["body_text_sample"] = body_text
  context["page"]["body_text_length"] = len(body_text)
  for index, sample in enumerate(context["language_samples"]):
    text = sample_texts[index % len(sample_texts)] if sample_texts else ""
    sample["text"] = text
    sample["language_text"] = text
    sample["accessible_name"] = text
  context_path.write_text(json.dumps(context), encoding="utf-8")


def _registry_without_representative_samples(destination: Path) -> Path:
  shutil.copytree(
    REPOSITORY_ROOT / "extension/registry/task-manager",
    destination,
  )
  family = destination / "families/lang-mismatch.json"
  data = json.loads(family.read_text(encoding="utf-8"))
  variant = next(item for item in data["variants"] if item["variant_id"] == CASE)
  context = variant["expected_evidence"]["candidate_evidence"]["supporting"][
    "lang_mismatch_context_v1"
  ]
  context.pop("representative_text_samples")
  family.write_text(json.dumps(data), encoding="utf-8")
  return destination / "benchmark-case-registry.json"


def test_tm_sem_107_browser_semantics_recovery_and_artifact_isolation(
  task_manager_spa,
  task_manager_browser,
  tmp_path,
) -> None:
  observed = {}
  artifact_root = tmp_path / CASE
  for label, profile in (
    ("clean", CLEAN),
    ("seeded", PROFILE_107),
    ("clean-after-seeded", CLEAN),
  ):
    observed[label] = run_async(task_manager_browser, acquire_create_success_transition(
      task_manager_browser,
      task_manager_spa.base_url,
      artifact_root / label,
      profile=profile,
      inspect=_inspect_create_success,
    ))

  shared = {
    "state": "TM-S6",
    "route": "/tasks",
    "html_test_id": None,
    "title": "All tasks | Task Manager Benchmark",
    "heading": "All tasks",
    "created_task": "Draft benchmark note",
    "status": "Draft benchmark note created.",
    "total": "4",
    "active": "3",
    "dialog_count": 0,
  }
  clean = {**shared, "seeds": (), "lang": "en"}
  assert observed["clean"] == clean
  assert observed["seeded"] == {
    **shared,
    "seeds": (TASK_MANAGER_TM_SEM_107_SEED,),
    "lang": "fr",
  }
  assert observed["clean-after-seeded"] == clean

  for label in ("clean", "seeded", "clean-after-seeded"):
    _assert_create_transition(artifact_root / label)

  assert score(
    artifact_root / "clean",
    CASE,
    "clean",
    profile=PROFILE_107,
    candidate_type="lang-mismatch",
  ) == (0, 0)
  assert score(
    artifact_root / "seeded",
    CASE,
    "seeded",
    profile=PROFILE_107,
    candidate_type="lang-mismatch",
  ) == (1, 1)
  candidates = build_candidates(artifact_root / "seeded", "lang-mismatch")
  assert len(candidates) == 2
  target = [item for item in candidates if item["state_id"] == "state_0001"]
  assert len(target) == 1
  page = target[0]["evidence"]["primary"]["page"]
  context = target[0]["evidence"]["supporting"]["lang_mismatch_context_v1"]
  assert page["html_lang"] == page["document_lang"] == "fr"
  assert page["title"] == "All tasks | Task Manager Benchmark"
  assert "Draft benchmark note" in page["body_text_sample"]
  assert context["state_context"] == {
    "state_id": "state_0001",
    "route": "/tasks",
    "benchmark_state": "TM-S6",
  }
  representative_samples = context["representative_text_samples"]
  assert [
    {
      key: sample[key]
      for key in ("text_excerpt", "selector", "tag", "is_visible")
    }
    for sample in representative_samples
  ] == [
    {
      "text_excerpt": "Task Manager",
      "selector": "h1:nth-of-type(1)",
      "tag": "h1",
      "is_visible": True,
    },
    {
      "text_excerpt": (
        "Prepare slide outline Active Priority: High Due: 2026-06-03 Edit Delete"
      ),
      "selector": "li:nth-of-type(1)",
      "tag": "li",
      "is_visible": True,
    },
  ]
  assert all(
    sample["declared_language_scope"]["source"] == "root"
    for sample in representative_samples
  )

  french_context = artifact_root / "predominantly-french"
  _replace_language_context(
    artifact_root / "seeded",
    french_context,
    body_text=(
      "Bonjour et merci. Gerez vos taches avec votre equipe, creez une tache, "
      "et utilisez la recherche pour votre travail. Draft benchmark note"
    ),
    sample_texts=(
      "Gestionnaire des taches pour votre equipe",
      "Bonjour avec votre equipe pour la recherche",
    ),
  )
  legacy_registry = _registry_without_representative_samples(
    tmp_path / "registry-before-english-content-fix"
  )
  assert score(
    french_context,
    CASE,
    "predominantly-french-before-fix",
    profile=PROFILE_107,
    candidate_type="lang-mismatch",
    registry_path=legacy_registry,
  ) == (1, 1)
  french_candidates = build_candidates(french_context, "lang-mismatch")
  french_target = next(
    item for item in french_candidates if item["state_id"] == "state_0001"
  )
  french_evidence = french_target["evidence"]
  assert french_evidence["primary"]["page"]["title"] == (
    "All tasks | Task Manager Benchmark"
  )
  assert "Draft benchmark note" in french_evidence["primary"]["page"][
    "body_text_sample"
  ]
  french_language_context = french_evidence["supporting"][
    "lang_mismatch_context_v1"
  ]
  assert french_language_context["page_text_evidence"][
    "strongest_marker_language_hint"
  ] == "fr"
  assert all(
    sample["language_hint"] == "fr"
    for sample in french_language_context["representative_text_samples"]
  )
  assert score(
    french_context,
    CASE,
    "predominantly-french",
    profile=PROFILE_107,
    candidate_type="lang-mismatch",
  ) == (0, 0)

  missing_context = artifact_root / "missing-language-context"
  _replace_language_context(
    artifact_root / "seeded",
    missing_context,
    body_text="Draft benchmark note",
    sample_texts=(),
  )
  assert score(
    missing_context,
    CASE,
    "missing-language-context",
    profile=PROFILE_107,
    candidate_type="lang-mismatch",
  ) == (0, 0)

  counterfactuals = {
    "clean-language": lambda variant: variant["expected_evidence"]["attributes"].update(
      {"html_lang": "en", "document_lang": "en"}
    ),
    "wrong-title": lambda variant: variant["expected_evidence"]["attributes"].update(
      {"title": "Completed tasks | Task Manager Benchmark"}
    ),
    "missing-created-task": lambda variant: variant["expected_evidence"].update(
      {"attribute_contains": {"body_text_sample": "Missing task"}}
    ),
    "wrong-declared-context": lambda variant: variant["expected_evidence"]
      ["candidate_evidence"]["supporting"]["lang_mismatch_context_v1"]
      ["declared_page_language"].update({"document_lang": "de"}),
    "wrong-route": lambda variant: variant["expected_state"].update(
      {"routes": ["/tasks/completed"]}
    ),
    "wrong-state": lambda variant: variant["expected_state"].update(
      {"benchmark_state_ids": ["TM-S0"]}
    ),
  }
  for label, mutate in counterfactuals.items():
    assert score_counterfactual(
      artifact_root / "seeded",
      CASE,
      label,
      tmp_path,
      mutate,
      profile=PROFILE_107,
      candidate_type="lang-mismatch",
    ) == (0, 0)

  contract = contract_from_dict(json.loads(CONTRACT_PATH.read_text(encoding="utf-8")))
  report = validate_case(artifact_root / "clean", artifact_root / "seeded", contract)
  assert report["overall_status"] == "PASS"
  assert report["capture_identity"]["status"] == "PASS"
  assert report["dom_isolation_result"]["status"] == "PASS"
  assert report["ax_isolation_result"]["status"] == "PASS"
  assert report["unexpected_differences"] == []

  expected = load_expected_case_ids(COHORT_PATH)
  batch = validate_manifest(MANIFEST_PATH, tmp_path, expected)
  assert batch["case_count"] == 1
  assert batch["cases"] == {CASE: "PASS"}
  assert validate_case(
    artifact_root / "clean", artifact_root / "clean", contract
  )["overall_status"] == "FAIL"

  tampered = artifact_root / "tampered-seeded"
  shutil.copytree(artifact_root / "seeded", tampered)
  dom_path = tampered / "states/state_0001/dom.html"
  dom_path.write_text(
    dom_path.read_text(encoding="utf-8").replace(
      "Draft benchmark note", "Altered benchmark note", 1
    ),
    encoding="utf-8",
  )
  assert validate_case(artifact_root / "clean", tampered, contract)[
    "overall_status"
  ] == "FAIL"


def test_tm_sem_107_historical_profile_uses_the_generic_effect(
  task_manager_spa,
  task_manager_browser,
) -> None:
  _, browser = task_manager_browser

  async def exercise() -> None:
    context = await browser.new_context()
    try:
      await context.add_init_script(
        """Object.defineProperty(
          window,
          '__ACCESSGRAPH_SEMANTIC_PROFILE__',
          {
            value: 'task-manager-evaluation-v1',
            writable: false,
            configurable: false
          }
        )""",
      )
      page = await context.new_page()
      await page.goto(f"{task_manager_spa.base_url}/tasks")
      await page.get_by_test_id("task-manager-app").wait_for(state="visible")
      assert await page.locator("html").get_attribute("lang") == "fr"
      active = await page.evaluate("window.__ACCESSGRAPH_ACTIVE_SEMANTIC_SEEDS__")
      assert len(active) == 9
      assert "tm-sem-107-all-route-document-lang-fr" in active
      await page.get_by_test_id("create-task-button").click()
      assert await page.locator("html").get_attribute("lang") == "en"
      await page.get_by_test_id("create-task-dialog-cancel").click()
      assert await page.locator("html").get_attribute("lang") == "fr"
    finally:
      await context.close()

  run_async(task_manager_browser, exercise())
