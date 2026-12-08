from __future__ import annotations

import json
from pathlib import Path

import pytest

from extension.scripts.finance_portal.runner import FINANCE_CLEAN_PROFILE, open_finance_run
from extension.tests.finance_portal.helpers import run_async
from extension.tools.graph_references import (
  GraphReferenceError,
  _capture_recipe,
  apply_declared_actions,
  load_graph_reference_recipes,
)


PACKAGE = Path(__file__).resolve().parents[2] / "artifact_validation"


def test_graph_reference_actions_prepare_filtered_transaction_state(
  finance_spa, finance_browser,
) -> None:
  async def exercise() -> None:
    _, browser = finance_browser
    async with open_finance_run(
      browser,
      base_url=finance_spa.base_url,
      profile=FINANCE_CLEAN_PROFILE,
      target_state="transactions",
    ) as run:
      await apply_declared_actions(run.page, [
        {
          "type": "fill",
          "data_testid": "transaction-search-input",
          "value": "coffee",
        },
        {
          "type": "click",
          "data_testid": "transaction-search-submit",
          "expect": {"data_testid": "search-results", "visible": True},
        },
        {
          "type": "click",
          "data_testid": "show-filters",
          "expect": {"data_testid": "filters-panel", "visible": True},
        },
        {
          "type": "select_option",
          "selector": "#filter-category",
          "value": "Groceries",
        },
        {
          "type": "click",
          "data_testid": "apply-filters",
          "expect": {
            "data_testid": "filter-status",
            "text_contains": "Filters applied.",
          },
        },
      ])
      assert await run.page.get_by_test_id("transaction-search-input").input_value() == "coffee"
      assert await run.page.locator("#filter-category").input_value() == "Groceries"

    page = await browser.new_page()
    try:
      await page.set_content('<input type="checkbox" data-testid="agreement">')
      await apply_declared_actions(page, [{
        "type": "check",
        "data_testid": "agreement",
        "checked": True,
        "expect": {"data_testid": "agreement", "checked": True},
      }])
      with pytest.raises(GraphReferenceError, match="unsupported clean-reference action"):
        await apply_declared_actions(page, [{"type": "evaluate", "selector": "body"}])
      with pytest.raises(GraphReferenceError, match="requires a selector or data_testid"):
        await apply_declared_actions(page, [{"type": "click"}])
      with pytest.raises(GraphReferenceError, match="actions must be an array"):
        await apply_declared_actions(page, None)
      await page.set_content('<button data-testid="go">Go</button>')
      await apply_declared_actions(page, [{
        "type": "click",
        "data_testid": "go",
        "expect": {"data_testid": "go", "visible": True},
      }])
      for expectation, message in [
        ({"selector": "body", "visibile": True}, "unsupported action expectation keys"),
        ({"selector": "body", "unknown": True}, "unsupported action expectation keys"),
        ({"selector": "body", "visible": "yes"}, "visibility did not match"),
        ({"selector": "body"}, "requires a supported condition"),
        (
          {"selector": "body", "attribute": {"name": "data-state"}},
          "attribute.value must be a string",
        ),
      ]:
        with pytest.raises(GraphReferenceError, match=message):
          await apply_declared_actions(page, [{
            "type": "click",
            "data_testid": "go",
            "expect": expectation,
          }])
      await page.set_content('<button class="duplicate">One</button><button class="duplicate">Two</button>')
      with pytest.raises(GraphReferenceError, match="matched 2, expected 1"):
        await apply_declared_actions(page, [{"type": "click", "selector": ".duplicate"}])
    finally:
      await page.close()

  run_async(finance_browser, exercise())


def test_offline_https_reference_is_fulfilled_before_capture(
  finance_spa, finance_browser, tmp_path: Path,
) -> None:
  recipes = load_graph_reference_recipes(
    PACKAGE / "batch-c-group-3-graph-reference-recipes.json")
  recipe = recipes["finance-fp-sem-057-clean-partner"]

  async def exercise() -> None:
    _, browser = finance_browser
    run_dir = await _capture_recipe(browser, finance_spa.base_url, tmp_path, recipe)
    provenance = json.loads((run_dir / "reference_capture.json").read_text(encoding="utf-8"))
    offline = provenance["offline_https_response"]
    assert offline == {
      "url": "https://insurance.fennick-partner.example/",
      "fixture": "fixtures/finance-insurance-partner.html",
      "content_type": "text/html",
      "sha256": "8818d333bed31d7fef16a794e55a20d2b6602d40ace9cfe0944251b46358cdfb",
      "request_count": 1,
      "unexpected_request_count": 0,
      "fulfilled_locally": True,
    }
    metadata = json.loads((
      run_dir / "states" / "state_0001" / "metadata.json"
    ).read_text(encoding="utf-8"))
    assert metadata["url"] == "https://insurance.fennick-partner.example/"
    assert metadata["focused_acquisition"]["benchmark_state_id"] == "FP-X001"

  run_async(finance_browser, exercise())


def test_offline_https_reference_rejects_an_unactivated_route(
  finance_spa, finance_browser, tmp_path: Path,
) -> None:
  recipes = load_graph_reference_recipes(
    PACKAGE / "batch-c-group-3-graph-reference-recipes.json")
  recipe = dict(recipes["finance-fp-sem-057-clean-partner"])
  recipe["trigger"] = {
    "data_testid": "nav-accounts",
    "href": "/accounts",
    "text": "Accounts",
    "action_text": "activate Accounts in primary navigation",
  }
  recipe["destination"] = {
    "focused_state": "result",
    "route": "/accounts",
    "url": "/accounts",
    "canonical_state": "FP-S001",
    "h1": "Accounts overview",
    "waits": [{"type": "url_contains", "value": "/accounts"}],
    "dom_assertions": [{"selector": "[data-testid=\"route-accounts\"]", "count": 1}],
  }

  async def exercise() -> None:
    _, browser = finance_browser
    with pytest.raises(GraphReferenceError, match="activated exactly once; observed 0"):
      await _capture_recipe(browser, finance_spa.base_url, tmp_path, recipe)

  run_async(finance_browser, exercise())
