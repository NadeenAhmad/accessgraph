from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.benchmarks.checkout import runner as checkout_runner
from scripts.benchmarks.checkout import spa_process as checkout_process
from src.crawler.state.focused_run import FocusedStateRecord


EXPECTED_WORKFLOWS = {
  "products-spanish": {
    "state": "CO-S007",
    "route": "/products",
    "actions": (
      "goto /products",
      "click [data-testid=products-language-es]",
    ),
    "cases": ("co-sem-012", "co-sem-015", "co-sem-019", "co-sem-130"),
  },
  "products-spanish-cart": {
    "state": "CO-S002",
    "route": "/cart",
    "actions": (
      "goto /products",
      "click [data-testid=products-language-es]",
      "click [data-testid=nav-cart]",
    ),
    "cases": ("co-sem-014",),
  },
  "products-office-supplies": {
    "state": "CO-S012",
    "route": "/products",
    "actions": (
      "goto /products",
      "click [data-testid=product-category-tab-office-supplies]",
    ),
    "cases": ("co-sem-067",),
  },
  "products-support-shipping": {
    "state": "CO-S008",
    "route": "/shipping-information.html",
    "actions": (
      "goto /products",
      "click [data-testid=support-shipping]",
    ),
    "cases": ("co-sem-102",),
    "controlled_support_destination": True,
  },
  "cart-delivery-estimate": {
    "state": "CO-S013",
    "route": "/cart",
    "actions": (
      "goto /products",
      "click [data-testid=nav-cart]",
      "click [data-testid=delivery-estimate-trigger]",
    ),
    "cases": ("co-sem-068",),
  },
  "cart-gift-receipt": {
    "state": "CO-S014",
    "route": "/cart",
    "actions": (
      "goto /products",
      "click [data-testid=nav-cart]",
      "click [data-testid=gift-receipt-switch]",
    ),
    "cases": ("co-sem-070",),
  },
  "cart-save-cart": {
    "state": "CO-S015",
    "route": "/cart",
    "actions": (
      "goto /products",
      "click [data-testid=nav-cart]",
      "click [data-testid=save-cart-toggle]",
    ),
    "cases": ("co-sem-072",),
  },
  "cart-empty": {
    "state": "CO-S017",
    "route": "/cart",
    "actions": (
      "goto /products",
      "click [data-testid=nav-cart]",
      "click [data-testid=cart-decrement-prod-desk-lamp]",
    ),
    "cases": ("co-sem-092",),
    "empty_cart": True,
  },
  "cart-desk-lamp-increment": {
    "state": "CO-S019",
    "route": "/cart",
    "actions": (
      "goto /products",
      "click [data-testid=product-add-prod-notebook-set]",
      "click [data-testid=nav-cart]",
      "click [data-testid=cart-increment-prod-desk-lamp]",
    ),
    "cases": ("co-sem-104",),
    "cart_quantity_trigger_selector": (
      checkout_runner.DESK_LAMP_INCREMENT_SELECTOR
    ),
    "cart_quantity_expected_result": ("2", "1"),
  },
  "products-spanish-english": {
    "state": "CO-S020",
    "route": "/products",
    "actions": (
      "goto /products",
      "click [data-testid=products-language-es]",
      "click [data-testid=products-language-en]",
    ),
    "cases": ("co-sem-137",),
  },
  "products-spanish-cart-shipping-information": {
    "state": "CO-S016",
    "route": "/cart",
    "actions": (
      "goto /products",
      "click [data-testid=products-language-es]",
      "click [data-testid=nav-cart]",
      "click [data-testid=shipping-information-trigger]",
    ),
    "cases": ("co-sem-138",),
  },
  "address-email-required-error": {
    "state": "CO-S010",
    "route": "/checkout/address",
    "actions": (
      "goto /products",
      "click [data-testid=nav-cart]",
      "click [data-testid=continue-to-address]",
      "fill valid address fields except address-email",
      "click [data-testid=continue-to-payment]",
    ),
    "cases": ("co-sem-076",),
    "scenario_profile": "checkout-co-sem-076",
  },
  "address-postal-code-required-error": {
    "state": "CO-S010",
    "route": "/checkout/address",
    "actions": (
      "goto /products",
      "click [data-testid=nav-cart]",
      "click [data-testid=continue-to-address]",
      "fill valid address fields except address-postal-code",
      "click [data-testid=continue-to-payment]",
    ),
    "cases": ("co-sem-077",),
    "scenario_profile": "checkout-co-sem-077",
  },
  "address-full-name-required-error": {
    "state": "CO-S010",
    "route": "/checkout/address",
    "actions": (
      "goto /products",
      "click [data-testid=nav-cart]",
      "click [data-testid=continue-to-address]",
      "fill valid address fields except address-full-name",
      "click [data-testid=continue-to-payment]",
    ),
    "cases": ("co-sem-078",),
    "scenario_profile": "checkout-co-sem-078",
  },
  "payment-card-number-required-error": {
    "state": "CO-S011",
    "route": "/checkout/payment",
    "actions": (
      "goto /products",
      "click [data-testid=nav-cart]",
      "click [data-testid=continue-to-address]",
      "fill valid address fields",
      "click [data-testid=continue-to-payment]",
      "fill valid payment fields except payment-card-number",
      "click [data-testid=continue-to-review]",
    ),
    "cases": ("co-sem-079",),
    "scenario_profile": "checkout-co-sem-079",
  },
  "payment-security-code-required-error": {
    "state": "CO-S011",
    "route": "/checkout/payment",
    "actions": (
      "goto /products",
      "click [data-testid=nav-cart]",
      "click [data-testid=continue-to-address]",
      "fill valid address fields",
      "click [data-testid=continue-to-payment]",
      "fill valid payment fields except payment-security-code",
      "click [data-testid=continue-to-review]",
    ),
    "cases": ("co-sem-080",),
    "scenario_profile": "checkout-co-sem-080",
  },
  "payment-expiry-required-error": {
    "state": "CO-S011",
    "route": "/checkout/payment",
    "actions": (
      "goto /products",
      "click [data-testid=nav-cart]",
      "click [data-testid=continue-to-address]",
      "fill valid address fields",
      "click [data-testid=continue-to-payment]",
      "fill valid payment fields except payment-expiry",
      "click [data-testid=continue-to-review]",
    ),
    "cases": ("co-sem-081",),
    "scenario_profile": "checkout-co-sem-081",
  },
  "review-two-items": {
    "state": "CO-S005",
    "route": "/checkout/review",
    "actions": (
      "goto /products",
      "click [data-testid=product-add-prod-notebook-set]",
      "click [data-testid=nav-cart]",
      "click [data-testid=continue-to-address]",
      "fill valid address fields",
      "click [data-testid=continue-to-payment]",
      "fill valid payment fields",
      "click [data-testid=continue-to-review]",
    ),
    "cases": ("co-sem-131", "co-sem-132"),
    "two_item_review": True,
  },
  "address-postal-code-format-error": {
    "state": "CO-S022",
    "route": "/checkout/address",
    "actions": (
      "goto /products",
      "click [data-testid=nav-cart]",
      "click [data-testid=continue-to-address]",
      "fill valid address fields except address-postal-code",
      "click [data-testid=continue-to-payment]",
      "fill address-postal-code with malformed value 1234",
    ),
    "cases": ("co-sem-134",),
    "scenario_profile": "checkout-co-sem-134",
    "clean_changed_error_text": "Enter a valid 5-digit ZIP code.",
  },
  "address-email-format-error": {
    "state": "CO-S021",
    "route": "/checkout/address",
    "actions": (
      "goto /products",
      "click [data-testid=nav-cart]",
      "click [data-testid=continue-to-address]",
      "fill valid address fields except address-email",
      "click [data-testid=continue-to-payment]",
      "fill address-email with malformed value invalid-email",
    ),
    "cases": ("co-sem-135",),
    "scenario_profile": "checkout-co-sem-135",
    "clean_changed_error_text": "Enter a valid email address.",
  },
  "payment-security-code-format-error": {
    "state": "CO-S023",
    "route": "/checkout/payment",
    "actions": (
      "goto /products",
      "click [data-testid=nav-cart]",
      "click [data-testid=continue-to-address]",
      "fill valid address fields",
      "click [data-testid=continue-to-payment]",
      "fill valid payment fields except payment-security-code",
      "click [data-testid=continue-to-review]",
      "fill payment-security-code with malformed value 12",
    ),
    "cases": ("co-sem-136",),
    "scenario_profile": "checkout-co-sem-136",
    "clean_changed_error_text": "Enter a 3 or 4 digit security code.",
  },
}

BATCH3_CASE_WORKFLOWS = {
  "co-sem-076": "address-email-required-error",
  "co-sem-077": "address-postal-code-required-error",
  "co-sem-078": "address-full-name-required-error",
  "co-sem-079": "payment-card-number-required-error",
  "co-sem-080": "payment-security-code-required-error",
  "co-sem-081": "payment-expiry-required-error",
  "co-sem-131": "review-two-items",
  "co-sem-132": "review-two-items",
  "co-sem-134": "address-postal-code-format-error",
  "co-sem-135": "address-email-format-error",
  "co-sem-136": "payment-security-code-format-error",
}


def test_targeted_workflows_include_the_reviewed_plan():
  assert set(checkout_runner.TARGETED_CLEAN_WORKFLOWS) == set(EXPECTED_WORKFLOWS)
  bound_cases = []
  for workflow_id, expected in EXPECTED_WORKFLOWS.items():
    workflow = checkout_runner.TARGETED_CLEAN_WORKFLOWS[workflow_id]
    assert workflow.workflow_id == workflow_id
    assert workflow.expected_benchmark_state_id == expected["state"]
    assert workflow.expected_route == expected["route"]
    assert workflow.actions == expected["actions"]
    assert workflow.case_bindings == expected["cases"]
    assert workflow.scenario_profile == expected.get("scenario_profile")
    assert workflow.clean_changed_error_text == expected.get(
      "clean_changed_error_text")
    assert workflow.empty_cart is expected.get("empty_cart", False)
    assert workflow.two_item_review is expected.get("two_item_review", False)
    assert workflow.controlled_support_destination is expected.get(
      "controlled_support_destination", False)
    assert workflow.cart_quantity_trigger_selector == expected.get(
      "cart_quantity_trigger_selector")
    assert workflow.cart_quantity_expected_result == expected.get(
      "cart_quantity_expected_result")
    assert checkout_runner._resolve_interaction_workflow(
      checkout_runner.CLEAN_PROFILE,
      workflow_id,
    ) is workflow
    bound_cases.extend(workflow.case_bindings)

  assert len(bound_cases) == 25
  assert len(set(bound_cases)) == 25
  assert set(bound_cases) == {
    "co-sem-012",
    "co-sem-014",
    "co-sem-015",
    "co-sem-019",
    "co-sem-067",
    "co-sem-068",
    "co-sem-070",
    "co-sem-072",
    "co-sem-076",
    "co-sem-077",
    "co-sem-078",
    "co-sem-079",
    "co-sem-080",
    "co-sem-081",
    "co-sem-092",
    "co-sem-102",
    "co-sem-104",
    "co-sem-130",
    "co-sem-131",
    "co-sem-132",
    "co-sem-134",
    "co-sem-135",
    "co-sem-136",
    "co-sem-137",
    "co-sem-138",
  }
  assert (
    checkout_runner.TARGETED_CLEAN_WORKFLOWS["products-spanish"].case_bindings
    == ("co-sem-012", "co-sem-015", "co-sem-019", "co-sem-130")
  )


def test_batch3_maps_eleven_cases_to_exactly_ten_clean_workflows():
  assert len(BATCH3_CASE_WORKFLOWS) == 11
  assert len(set(BATCH3_CASE_WORKFLOWS.values())) == 10
  for case_id, workflow_id in BATCH3_CASE_WORKFLOWS.items():
    assert case_id in (
      checkout_runner.TARGETED_CLEAN_WORKFLOWS[workflow_id].case_bindings)


@pytest.mark.parametrize(
  ("workflow_id", "kind"),
  [
    ("address-email-required-error", "address"),
    ("address-postal-code-required-error", "address"),
    ("address-full-name-required-error", "address"),
    ("payment-card-number-required-error", "payment"),
    ("payment-security-code-required-error", "payment"),
    ("payment-expiry-required-error", "payment"),
    ("address-postal-code-format-error", "address"),
    ("address-email-format-error", "address"),
    ("payment-security-code-format-error", "payment"),
  ],
)
def test_batch3_error_workflows_reuse_seeded_scenarios(workflow_id, kind):
  workflow = checkout_runner.TARGETED_CLEAN_WORKFLOWS[workflow_id]
  resolver = (
    checkout_runner._invalid_address_submit_scenario
    if kind == "address"
    else checkout_runner._invalid_payment_submit_scenario
  )
  clean_scenario = resolver(checkout_runner.CLEAN_PROFILE, workflow)
  seeded_scenario = resolver(workflow.scenario_profile)

  assert clean_scenario is not None
  assert seeded_scenario is not None
  for key in (
    "empty_test_id",
    "error_selector",
    "benchmark_state_id",
    "focused_state_name",
    "action_path",
    "transition_text",
    "changed_value",
    "changed_benchmark_state_id",
    "changed_focused_state_name",
    "changed_action_path",
    "changed_transition_text",
    "changed_native_validity",
  ):
    assert clean_scenario.get(key) == seeded_scenario.get(key)

  final_state = clean_scenario.get(
    "changed_benchmark_state_id", clean_scenario["benchmark_state_id"])
  assert final_state == workflow.expected_benchmark_state_id
  if workflow.clean_changed_error_text is None:
    assert clean_scenario is seeded_scenario
  else:
    assert clean_scenario["changed_error_text"] == (
      workflow.clean_changed_error_text)
    assert clean_scenario["changed_error_text"] != (
      seeded_scenario["changed_error_text"])


def test_batch3_required_error_workflows_keep_distinct_missing_fields():
  address_fields = {
    checkout_runner._invalid_address_submit_scenario(
      checkout_runner.CLEAN_PROFILE,
      checkout_runner.TARGETED_CLEAN_WORKFLOWS[workflow_id],
    )["empty_test_id"]
    for workflow_id in (
      "address-email-required-error",
      "address-postal-code-required-error",
      "address-full-name-required-error",
    )
  }
  payment_fields = {
    checkout_runner._invalid_payment_submit_scenario(
      checkout_runner.CLEAN_PROFILE,
      checkout_runner.TARGETED_CLEAN_WORKFLOWS[workflow_id],
    )["empty_test_id"]
    for workflow_id in (
      "payment-card-number-required-error",
      "payment-security-code-required-error",
      "payment-expiry-required-error",
    )
  }
  assert address_fields == {
    "address-email", "address-postal-code", "address-full-name"}
  assert payment_fields == {
    "payment-card-number", "payment-security-code", "payment-expiry"}


def test_batch3_two_item_review_workflow_is_shared_without_changing_seeded_rules():
  workflow = checkout_runner.TARGETED_CLEAN_WORKFLOWS["review-two-items"]
  assert workflow.case_bindings == ("co-sem-131", "co-sem-132")
  assert checkout_runner._requires_two_item_review(
    checkout_runner.CLEAN_PROFILE, workflow)
  assert checkout_runner._requires_two_item_review("checkout-co-sem-131")
  assert checkout_runner._requires_two_item_review("checkout-co-sem-132")
  assert not checkout_runner._requires_two_item_review(
    checkout_runner.CLEAN_PROFILE)


def test_clean_empty_cart_workflow_is_explicit_and_mutation_isolated():
  workflow = checkout_runner.TARGETED_CLEAN_WORKFLOWS["cart-empty"]

  assert checkout_runner._resolve_interaction_workflow(
    checkout_runner.CLEAN_PROFILE, "cart-empty") is workflow
  assert workflow.case_bindings == ("co-sem-092",)
  assert workflow.expected_benchmark_state_id == "CO-S017"
  assert workflow.actions[-1] == (
    "click [data-testid=cart-decrement-prod-desk-lamp]")
  assert checkout_runner._requires_empty_cart_capture(
    checkout_runner.CLEAN_PROFILE, workflow)
  assert not checkout_runner._requires_empty_cart_capture(
    checkout_runner.CLEAN_PROFILE)
  assert not checkout_runner._requires_empty_cart_capture(
    checkout_runner.CLEAN_PROFILE,
    checkout_runner.TARGETED_CLEAN_WORKFLOWS["cart-save-cart"],
  )
  assert checkout_runner._requires_empty_cart_capture("checkout-co-sem-092")
  assert not checkout_runner._requires_empty_cart_capture("checkout-co-sem-091")
  assert "checkout-co-sem-092" not in checkout_runner._profile_init_script(
    checkout_runner.CLEAN_PROFILE)


def test_graph_case_clean_workflows_select_exact_helpers_and_keep_seeded_results():
  shipping = checkout_runner.TARGETED_CLEAN_WORKFLOWS[
    "products-support-shipping"]
  quantity = checkout_runner.TARGETED_CLEAN_WORKFLOWS[
    "cart-desk-lamp-increment"]

  assert checkout_runner._resolve_interaction_workflow(
    checkout_runner.CLEAN_PROFILE,
    shipping.workflow_id,
  ) is shipping
  shipping_spec = checkout_runner._controlled_support_capture_spec(
    checkout_runner.CLEAN_PROFILE,
    shipping,
  )
  assert shipping_spec == {
    "link_selector": checkout_runner.CONTROLLED_SUPPORT_SHIPPING_LINK_SELECTOR,
    "source_url": checkout_runner.CONTROLLED_SUPPORT_SHIPPING_URL,
    "destination_url": checkout_runner.CONTROLLED_SUPPORT_SHIPPING_URL,
    "destination_title": "Shipping information",
  }
  assert checkout_runner._controlled_support_capture_spec(
    "checkout-co-sem-027") == {
      "link_selector": checkout_runner.CONTROLLED_SUPPORT_LINK_SELECTOR,
      "source_url": checkout_runner.CONTROLLED_SUPPORT_RETURNS_URL,
      "destination_url": checkout_runner.CONTROLLED_SUPPORT_RETURNS_URL,
      "destination_title": "Returns and refunds",
    }
  assert checkout_runner._controlled_support_capture_spec(
    "checkout-co-sem-102") == {
      "link_selector": checkout_runner.CONTROLLED_SUPPORT_SHIPPING_LINK_SELECTOR,
      "source_url": checkout_runner.CONTROLLED_SUPPORT_RESOURCE_URL,
      "destination_url": checkout_runner.CONTROLLED_SUPPORT_RETURNS_URL,
      "destination_title": "Returns and refunds",
    }

  assert checkout_runner._resolve_cart_quantity_result_capture(
    checkout_runner.CLEAN_PROFILE,
    quantity,
    None,
  ) == (checkout_runner.DESK_LAMP_INCREMENT_SELECTOR, ("2", "1"))
  assert checkout_runner._resolve_cart_quantity_result_capture(
    "checkout-co-sem-104",
    None,
    None,
  ) == (checkout_runner.DESK_LAMP_INCREMENT_SELECTOR, ("1", "2"))
  with pytest.raises(ValueError, match="does not match"):
    checkout_runner._resolve_cart_quantity_result_capture(
      checkout_runner.CLEAN_PROFILE,
      quantity,
      checkout_runner.NOTEBOOK_SET_INCREMENT_SELECTOR,
    )

  clean_init = checkout_runner._profile_init_script(checkout_runner.CLEAN_PROFILE)
  assert "checkout-co-sem-102" not in clean_init
  assert "checkout-co-sem-104" not in clean_init


@pytest.mark.parametrize("profile", [None, "", "checkout-co-sem-012"])
def test_explicit_workflows_reject_non_clean_application_profiles(profile, tmp_path):
  with pytest.raises(ValueError, match="requires application profile"):
    asyncio.run(
      checkout_runner._run_capture(
        base_url="http://127.0.0.1:1",
        run_dir=tmp_path / "must-not-start",
        profile=profile,
        workflow_id="products-spanish",
      )
    )
  assert not (tmp_path / "must-not-start").exists()


def test_unknown_workflow_rejects_before_browser_launch(tmp_path):
  with pytest.raises(ValueError, match="unknown Checkout interaction workflow"):
    asyncio.run(
      checkout_runner._run_capture(
        base_url="http://127.0.0.1:1",
        run_dir=tmp_path / "must-not-start",
        profile=checkout_runner.CLEAN_PROFILE,
        workflow_id="unknown-workflow",
      )
    )
  assert not (tmp_path / "must-not-start").exists()


def test_profile_injection_uses_only_the_application_profile():
  clean_script = checkout_runner._profile_init_script(checkout_runner.CLEAN_PROFILE)
  assert checkout_runner.CLEAN_PROFILE in clean_script
  assert "products-spanish" not in clean_script

  seeded_script = checkout_runner._profile_init_script("checkout-co-sem-012")
  assert "checkout-co-sem-012" in seeded_script
  assert checkout_runner.CLEAN_PROFILE not in seeded_script

  assert checkout_runner._resolve_interaction_workflow(
    "checkout-co-sem-012", None) is None
  assert checkout_runner._resolve_interaction_workflow(
    checkout_runner.CLEAN_PROFILE, None) is None


def _synthetic_application_source(tmp_path: Path):
  repository_root = tmp_path / "selected-source"
  checkout_dir = repository_root / "benchmarks/local-spas/checkout-flow"
  return checkout_runner.CheckoutApplicationSource(
    repository_root=repository_root,
    checkout_dir=checkout_dir,
    public_dir=checkout_dir / "public",
    explicit=True,
    frozen_source_verified=True,
    identities={"repository_root": str(repository_root)},
  )


def test_cli_passes_profile_workflow_and_source_independently(monkeypatch, tmp_path):
  captured = {}
  preview = object()
  application_source = _synthetic_application_source(tmp_path)
  monkeypatch.setattr(
    checkout_runner,
    "_parse_args",
    lambda: SimpleNamespace(
      profile=checkout_runner.CLEAN_PROFILE,
      workflow="products-spanish",
      source_root=application_source.repository_root,
      run_dir=tmp_path / "run",
      skip_build=True,
      capture_controlled_support_destination=False,
    ),
  )
  monkeypatch.setattr(
    checkout_runner,
    "_resolve_application_source",
    lambda *_args, **_kwargs: application_source,
  )
  monkeypatch.setattr(
    checkout_runner,
    "_assert_application_source_unchanged",
    lambda _source: None,
  )
  monkeypatch.setattr(checkout_runner, "_find_free_port", lambda: 43123)
  preview_arguments = {}

  def start_preview(**kwargs):
    preview_arguments.update(kwargs)
    return preview

  monkeypatch.setattr(checkout_runner, "_start_vite_preview", start_preview)
  monkeypatch.setattr(checkout_runner, "_wait_for_url", lambda *_args, **_kwargs: None)
  monkeypatch.setattr(checkout_runner, "_stop_process", lambda process: None)

  async def run_capture(**kwargs):
    captured.update(kwargs)
    return {"status": "synthetic-success"}

  monkeypatch.setattr(checkout_runner, "_run_capture", run_capture)
  assert checkout_runner.main() == 0
  assert captured["profile"] == checkout_runner.CLEAN_PROFILE
  assert captured["workflow_id"] == "products-spanish"
  assert captured["run_dir"] == tmp_path / "run"
  assert captured["application_source"] is application_source
  assert preview_arguments["checkout_dir"] == application_source.checkout_dir


def test_cli_shipping_workflow_auto_enables_controlled_destination(
  monkeypatch,
  tmp_path,
):
  captured = {}
  waited_urls = []
  stopped = []
  preview = object()
  support = object()
  application_source = _synthetic_application_source(tmp_path)
  monkeypatch.setattr(
    checkout_runner,
    "_parse_args",
    lambda: SimpleNamespace(
      profile=checkout_runner.CLEAN_PROFILE,
      workflow="products-support-shipping",
      source_root=application_source.repository_root,
      run_dir=tmp_path / "run",
      skip_build=True,
      capture_controlled_support_destination=False,
    ),
  )
  monkeypatch.setattr(
    checkout_runner,
    "_resolve_application_source",
    lambda *_args, **_kwargs: application_source,
  )
  monkeypatch.setattr(
    checkout_runner,
    "_assert_application_source_unchanged",
    lambda _source: None,
  )
  monkeypatch.setattr(
    checkout_runner,
    "_start_controlled_support_server",
    lambda **_kwargs: support,
  )
  monkeypatch.setattr(checkout_runner, "_find_free_port", lambda: 43123)
  monkeypatch.setattr(
    checkout_runner,
    "_start_vite_preview",
    lambda **_kwargs: preview,
  )
  monkeypatch.setattr(
    checkout_runner,
    "_wait_for_url",
    lambda url, **_kwargs: waited_urls.append(url),
  )
  monkeypatch.setattr(
    checkout_runner,
    "_stop_process",
    lambda process: stopped.append(process),
  )

  async def run_capture(**kwargs):
    captured.update(kwargs)
    return {"status": "synthetic-success"}

  monkeypatch.setattr(checkout_runner, "_run_capture", run_capture)
  assert checkout_runner.main() == 0
  assert waited_urls == [
    checkout_runner.CONTROLLED_SUPPORT_SHIPPING_URL,
    "http://127.0.0.1:43123/products",
  ]
  assert captured["capture_controlled_support_destination"] is True
  assert captured["workflow_id"] == "products-support-shipping"
  assert stopped == [preview, support]


def test_cli_build_preview_and_public_fixtures_use_selected_source(
  monkeypatch,
  tmp_path,
):
  application_source = _synthetic_application_source(tmp_path)
  observed = {}
  preview = object()
  support = object()
  monkeypatch.setattr(
    checkout_runner,
    "_parse_args",
    lambda: SimpleNamespace(
      profile=checkout_runner.CLEAN_PROFILE,
      workflow="products-spanish",
      source_root=application_source.repository_root,
      run_dir=tmp_path / "run",
      skip_build=False,
      capture_controlled_support_destination=True,
    ),
  )
  monkeypatch.setattr(
    checkout_runner,
    "_resolve_application_source",
    lambda *_args, **_kwargs: application_source,
  )
  monkeypatch.setattr(
    checkout_runner,
    "_assert_application_source_unchanged",
    lambda source: observed.setdefault("verified", []).append(source),
  )
  monkeypatch.setattr(
    checkout_runner,
    "_build_app",
    lambda **kwargs: observed.setdefault("build", kwargs),
  )
  monkeypatch.setattr(
    checkout_runner,
    "_start_controlled_support_server",
    lambda **kwargs: (observed.setdefault("support", kwargs), support)[1],
  )
  monkeypatch.setattr(checkout_runner, "_find_free_port", lambda: 43123)
  monkeypatch.setattr(
    checkout_runner,
    "_start_vite_preview",
    lambda **kwargs: (observed.setdefault("preview", kwargs), preview)[1],
  )
  monkeypatch.setattr(checkout_runner, "_wait_for_url", lambda *_a, **_k: None)
  monkeypatch.setattr(checkout_runner, "_stop_process", lambda _process: None)

  async def run_capture(**kwargs):
    observed["capture"] = kwargs
    return {"status": "synthetic-success"}

  monkeypatch.setattr(checkout_runner, "_run_capture", run_capture)
  assert checkout_runner.main() == 0
  assert observed["build"]["checkout_dir"] == application_source.checkout_dir
  assert observed["preview"]["checkout_dir"] == application_source.checkout_dir
  assert observed["support"]["public_dir"] == application_source.public_dir
  assert observed["capture"]["application_source"] is application_source
  assert observed["verified"] == [application_source, application_source]


def test_process_helpers_accept_explicit_application_paths(monkeypatch, tmp_path):
  checkout_dir = tmp_path / "checkout"
  public_dir = checkout_dir / "public"
  vite = checkout_dir / "node_modules/vite/bin/vite.js"
  vite.parent.mkdir(parents=True)
  vite.write_text("", encoding="utf-8")
  public_dir.mkdir(parents=True)
  for name in ("returns-and-refunds.html", "resource.html"):
    (public_dir / name).write_text("fixture", encoding="utf-8")

  observed = {}
  monkeypatch.setattr(
    checkout_process,
    "run_command",
    lambda command, **kwargs: (
      observed.setdefault("build", (command, kwargs)),
      SimpleNamespace(returncode=0, stdout="", stderr=""),
    )[1],
  )
  processes = []

  def popen(command, **kwargs):
    process = object()
    processes.append((command, kwargs, process))
    return process

  monkeypatch.setattr(checkout_process.subprocess, "Popen", popen)
  checkout_process.build_checkout_app(checkout_dir=checkout_dir)
  preview = checkout_process.start_vite_preview(
    port=43123,
    checkout_dir=checkout_dir,
  )
  support = checkout_process.start_controlled_support_server(
    public_dir=public_dir,
  )
  assert observed["build"][1]["cwd"] == checkout_dir
  assert processes[0][0][1] == str(vite)
  assert processes[0][1]["cwd"] == checkout_dir
  assert preview is processes[0][2]
  assert str(public_dir) in processes[1][0]
  assert processes[1][1]["cwd"] == public_dir
  assert support is processes[1][2]


class _IncompleteRecorder:
  def __init__(self, run_dir: Path, records: list[FocusedStateRecord]):
    self.run_dir = run_dir
    self.records = records
    self.write_called = False

  def write_run_artifacts(self):
    self.write_called = True
    return {"states": []}


@pytest.mark.parametrize(
  ("records", "message"),
  [
    ([], "without a captured state"),
    ([FocusedStateRecord("state_0001", "CO-S001", "products", "/products", None)],
     "ended at benchmark state"),
    ([FocusedStateRecord("state_0001", "CO-S007", "products_spanish", "/cart", None)],
     "ended on route"),
  ],
)
def test_incomplete_or_mismatched_workflows_cannot_write_success(
  records,
  message,
  tmp_path,
):
  recorder = _IncompleteRecorder(tmp_path, records)
  workflow = checkout_runner.TARGETED_CLEAN_WORKFLOWS["products-spanish"]
  with pytest.raises(AssertionError, match=message):
    checkout_runner._write_capture_artifacts(
      recorder,
      profile=checkout_runner.CLEAN_PROFILE,
      workflow=workflow,
    )
  assert not recorder.write_called


class _SyntheticLocator:
  def __init__(self, *, visible: bool, click_error: Exception | None = None):
    self.visible = visible
    self.click_error = click_error

  async def is_visible(self):
    return self.visible

  async def click(self):
    if self.click_error:
      raise self.click_error


class _SyntheticPage:
  def __init__(self, locators):
    self.locators = locators

  def locator(self, selector):
    return self.locators[selector]


def test_shipping_workflow_captures_real_link_destination_edge(monkeypatch):
  events = []
  workflow = checkout_runner.TARGETED_CLEAN_WORKFLOWS[
    "products-support-shipping"]

  class Locator:
    def __init__(self, selector):
      self.selector = selector

    async def click(self):
      events.append(("click", self.selector))

  class Page:
    def locator(self, selector):
      return Locator(selector)

    async def goto(self, url, *, wait_until):
      events.append(("goto", url, wait_until))

    async def wait_for_url(self, url):
      events.append(("wait_for_url", url))

    async def wait_for_load_state(self, state):
      events.append(("load_state", state))

    async def title(self):
      return "Shipping information"

  async def no_op(*_args, **_kwargs):
    return None

  async def assert_attribute(_page, selector, name, value, _message):
    events.append(("attribute", selector, name, value))

  async def capture_trigger(_page, selector):
    return {
      "selector": selector,
      "data_testid": "support-shipping",
      "accessible_name": "Shipping information",
    }

  async def capture_state(*_args, **kwargs):
    events.append(("capture", kwargs))

  monkeypatch.setattr(checkout_runner, "_assert_products_workflow_ready", no_op)
  monkeypatch.setattr(checkout_runner, "_assert_attribute", assert_attribute)
  monkeypatch.setattr(checkout_runner, "_assert_text", no_op)
  monkeypatch.setattr(checkout_runner, "_capture_click_trigger", capture_trigger)
  monkeypatch.setattr(checkout_runner, "_capture_state", capture_state)

  asyncio.run(
    checkout_runner._capture_controlled_support_destination(
      Page(),
      object(),
      base_url="http://127.0.0.1:43123",
      profile=checkout_runner.CLEAN_PROFILE,
      workflow=workflow,
    )
  )

  assert events[:4] == [
    ("goto", "http://127.0.0.1:43123/products", "networkidle"),
    (
      "attribute",
      checkout_runner.CONTROLLED_SUPPORT_SHIPPING_LINK_SELECTOR,
      "href",
      checkout_runner.CONTROLLED_SUPPORT_SHIPPING_URL,
    ),
    ("click", checkout_runner.CONTROLLED_SUPPORT_SHIPPING_LINK_SELECTOR),
    ("wait_for_url", checkout_runner.CONTROLLED_SUPPORT_SHIPPING_URL),
  ]
  capture = next(event[1] for event in events if event[0] == "capture")
  assert capture["benchmark_state_id"] == "CO-S008"
  assert capture["parent_focused_state_name"] == "products"
  assert capture["transition_trigger"] == {
    "selector": checkout_runner.CONTROLLED_SUPPORT_SHIPPING_LINK_SELECTOR,
    "data_testid": "support-shipping",
    "accessible_name": "Shipping information",
  }


def test_cart_quantity_capture_enforces_source_result_and_real_trigger(monkeypatch):
  captures = []

  class Locator:
    def __init__(self, page, selector):
      self.page = page
      self.selector = selector

    async def click(self):
      if self.selector == checkout_runner.DESK_LAMP_INCREMENT_SELECTOR:
        self.page.quantities[
          checkout_runner.DESK_LAMP_CART_QUANTITY_SELECTOR
        ] += 1
      elif self.selector == checkout_runner.NOTEBOOK_SET_INCREMENT_SELECTOR:
        self.page.quantities[
          checkout_runner.NOTEBOOK_SET_CART_QUANTITY_SELECTOR
        ] += 1

  class Page:
    def __init__(self, *, desk=1, notebook=1):
      self.quantities = {
        checkout_runner.DESK_LAMP_CART_QUANTITY_SELECTOR: desk,
        checkout_runner.NOTEBOOK_SET_CART_QUANTITY_SELECTOR: notebook,
      }

    def locator(self, selector):
      return Locator(self, selector)

    async def title(self):
      return "Cart | Brightlane Checkout"

  async def assert_text(page, selector, expected, message):
    actual = "Cart" if selector == "h1" else str(page.quantities[selector])
    if actual != expected:
      raise AssertionError(f"{message}: expected {expected!r}, got {actual!r}")

  async def no_op(*_args, **_kwargs):
    return None

  async def capture_trigger(_page, selector):
    return {
      "selector": selector,
      "accessible_name": "Increase Desk lamp quantity",
    }

  async def capture_state(*_args, **kwargs):
    captures.append(kwargs)

  monkeypatch.setattr(checkout_runner, "_assert_text", assert_text)
  monkeypatch.setattr(checkout_runner, "_assert_visible", no_op)
  monkeypatch.setattr(checkout_runner, "_assert_cart_workflow_ready", no_op)
  monkeypatch.setattr(checkout_runner, "_capture_click_trigger", capture_trigger)
  monkeypatch.setattr(checkout_runner, "_capture_state", capture_state)

  asyncio.run(
    checkout_runner._capture_cart_quantity_result(
      Page(),
      object(),
      trigger_selector=checkout_runner.DESK_LAMP_INCREMENT_SELECTOR,
      action_path=["Products", "Add Notebook set", "Cart"],
      expected_result=("2", "1"),
    )
  )
  assert captures[0]["benchmark_state_id"] == "CO-S019"
  assert captures[0]["parent_focused_state_name"] == "cart"
  assert captures[0]["transition_trigger"]["selector"] == (
    checkout_runner.DESK_LAMP_INCREMENT_SELECTOR)

  with pytest.raises(AssertionError, match="start at quantity one"):
    asyncio.run(
      checkout_runner._capture_cart_quantity_result(
        Page(desk=2),
        object(),
        trigger_selector=checkout_runner.DESK_LAMP_INCREMENT_SELECTOR,
        action_path=["Products", "Add Notebook set", "Cart"],
        expected_result=("2", "1"),
      )
    )
  with pytest.raises(AssertionError, match="post-interaction result"):
    asyncio.run(
      checkout_runner._capture_cart_quantity_result(
        Page(),
        object(),
        trigger_selector=checkout_runner.DESK_LAMP_INCREMENT_SELECTOR,
        action_path=["Products", "Add Notebook set", "Cart"],
        expected_result=("1", "2"),
      )
    )


def test_empty_cart_capture_stops_clean_target_and_preserves_seeded_restore(monkeypatch):
  events = []

  class Locator:
    def __init__(self, selector):
      self.selector = selector

    async def click(self):
      events.append(("click", self.selector))

    async def wait_for(self, *, state):
      events.append(("wait", self.selector, state))

    async def count(self):
      return 0

  class Page:
    def locator(self, selector):
      return Locator(selector)

    async def wait_for_url(self, url):
      events.append(("url", url))

  async def capture_trigger(_page, selector):
    return {"selector": selector}

  async def no_op(*_args, **_kwargs):
    return None

  async def capture_state(*_args, **kwargs):
    events.append(("capture", kwargs))

  monkeypatch.setattr(checkout_runner, "_capture_click_trigger", capture_trigger)
  monkeypatch.setattr(checkout_runner, "_assert_visible", no_op)
  monkeypatch.setattr(checkout_runner, "_assert_text_contains", no_op)
  monkeypatch.setattr(checkout_runner, "_assert_text", no_op)
  monkeypatch.setattr(checkout_runner, "_assert_cart_workflow_ready", no_op)
  monkeypatch.setattr(checkout_runner, "_capture_state", capture_state)

  asyncio.run(checkout_runner._capture_empty_cart(
    Page(),
    object(),
    restore_for_checkout=False,
  ))

  assert events[0] == (
    "click", checkout_runner.EMPTY_CART_DECREMENT_SELECTOR)
  assert events[1] == (
    "wait", checkout_runner.EMPTY_CART_HEADING_SELECTOR, "visible")
  capture = next(event[1] for event in events if event[0] == "capture")
  assert capture["benchmark_state_id"] == "CO-S017"
  assert capture["transition_trigger"] == {
    "selector": checkout_runner.EMPTY_CART_DECREMENT_SELECTOR}
  assert ("click", '[data-testid="empty-cart-continue"]') not in events
  assert ("click", '[data-testid="product-add-prod-desk-lamp"]') not in events

  events.clear()
  asyncio.run(checkout_runner._capture_empty_cart(Page(), object()))
  assert ("click", '[data-testid="empty-cart-continue"]') in events
  assert ("url", "**/products") in events
  assert ("click", '[data-testid="product-add-prod-desk-lamp"]') in events
  assert ("click", '[data-testid="nav-cart"]') in events
  assert ("url", "**/cart") in events


def test_missing_workflow_control_rejects():
  page = _SyntheticPage({
    checkout_runner.DELIVERY_ESTIMATE_TRIGGER_SELECTOR: _SyntheticLocator(
      visible=False),
  })
  with pytest.raises(AssertionError, match="should be available"):
    asyncio.run(checkout_runner._capture_delivery_estimate_expanded(page, None))


def test_failed_workflow_action_rejects(monkeypatch):
  page = _SyntheticPage({
    checkout_runner.DELIVERY_ESTIMATE_TRIGGER_SELECTOR: _SyntheticLocator(
      visible=True,
      click_error=RuntimeError("synthetic click failure"),
    ),
    checkout_runner.DELIVERY_ESTIMATE_PANEL_SELECTOR: _SyntheticLocator(
      visible=False),
  })

  async def capture_trigger(*_args, **_kwargs):
    return {"type": "click"}

  monkeypatch.setattr(checkout_runner, "_capture_click_trigger", capture_trigger)
  with pytest.raises(RuntimeError, match="synthetic click failure"):
    asyncio.run(checkout_runner._capture_delivery_estimate_expanded(page, None))


def test_targeted_workflow_provenance_rejects_wrong_source(monkeypatch):
  original = checkout_runner._git_identity

  def changed_subtree(repository_root, reference):
    if reference == "HEAD:benchmarks/local-spas/checkout-flow":
      return "0" * 40
    return original(repository_root, reference)

  monkeypatch.setattr(checkout_runner, "_git_identity", changed_subtree)
  with pytest.raises(RuntimeError, match="does not match the reviewed frozen source"):
    checkout_runner._verify_application_source(
      checkout_runner.REPO_ROOT,
      require_exact_repository=False,
    )


def test_targeted_workflow_provenance_rejects_dirty_source(monkeypatch):
  monkeypatch.setattr(
    checkout_runner,
    "_checkout_source_status",
    lambda _root: " M benchmarks/local-spas/checkout-flow/src/App.jsx",
  )
  with pytest.raises(RuntimeError, match="modified tracked files"):
    checkout_runner._verify_application_source(
      checkout_runner.REPO_ROOT,
      require_exact_repository=False,
    )


def test_explicit_source_requires_exact_frozen_repository_before_browser(tmp_path):
  with pytest.raises(RuntimeError, match="does not match the reviewed frozen source"):
    checkout_runner._resolve_application_source(
      checkout_runner.REPO_ROOT,
      workflow_requested=True,
    )
  assert not (tmp_path / "must-not-start").exists()


def test_targeted_capture_rejects_unverified_source_before_browser(tmp_path):
  source = _synthetic_application_source(tmp_path)
  source = checkout_runner.CheckoutApplicationSource(
    repository_root=source.repository_root,
    checkout_dir=source.checkout_dir,
    public_dir=source.public_dir,
    explicit=False,
    frozen_source_verified=False,
    identities=source.identities,
  )
  with pytest.raises(RuntimeError, match="before browser startup"):
    asyncio.run(
      checkout_runner._run_capture(
        base_url="http://127.0.0.1:1",
        run_dir=tmp_path / "must-not-start",
        profile=checkout_runner.CLEAN_PROFILE,
        workflow_id="products-spanish",
        application_source=source,
      )
    )
  assert not (tmp_path / "must-not-start").exists()


def test_targeted_quantity_workflow_rejects_wrong_control_before_browser(tmp_path):
  source = _synthetic_application_source(tmp_path)
  with pytest.raises(ValueError, match="does not match"):
    asyncio.run(
      checkout_runner._run_capture(
        base_url="http://127.0.0.1:1",
        run_dir=tmp_path / "must-not-start",
        profile=checkout_runner.CLEAN_PROFILE,
        workflow_id="cart-desk-lamp-increment",
        application_source=source,
        cart_quantity_result_trigger_selector=(
          checkout_runner.NOTEBOOK_SET_INCREMENT_SELECTOR
        ),
      )
    )
  assert not (tmp_path / "must-not-start").exists()


def test_omitted_source_root_preserves_legacy_application_location():
  source = checkout_runner._resolve_application_source(
    None,
    workflow_requested=False,
  )
  assert source.repository_root == checkout_runner.REPO_ROOT
  assert source.checkout_dir == checkout_runner.CHECKOUT_DIR
  assert source.public_dir == checkout_runner.CHECKOUT_PUBLIC_DIR
  assert source.frozen_source_verified is False


def test_selected_source_is_independent_of_current_working_directory(
  monkeypatch,
  tmp_path,
):
  selected = tmp_path / "selected"
  expected = _synthetic_application_source(tmp_path)
  observed = []

  def verify(root, *, require_exact_repository):
    observed.append((root, require_exact_repository, Path.cwd()))
    return expected

  monkeypatch.setattr(checkout_runner, "_verify_application_source", verify)
  unrelated = tmp_path / "unrelated"
  unrelated.mkdir()
  monkeypatch.chdir(unrelated)
  assert checkout_runner._resolve_application_source(
    selected,
    workflow_requested=True,
  ) is expected
  assert observed == [(selected, True, unrelated)]


def test_all_targeted_clean_workflows_reach_observed_states(tmp_path):
  source_root_value = os.environ.get("ACCESSGRAPH_CHECKOUT_PINNED_SOURCE_ROOT")
  if not source_root_value:
    pytest.skip("pinned Checkout source root was not provided")
  application_source = checkout_runner._resolve_application_source(
    Path(source_root_value),
    workflow_requested=True,
  )
  vite = (
    application_source.checkout_dir
    / "node_modules"
    / "vite"
    / "bin"
    / "vite.js"
  )
  dist = application_source.checkout_dir / "dist" / "index.html"
  if not vite.exists() or not dist.exists():
    pytest.skip("Checkout Vite preview dependencies are unavailable")

  preview = None
  try:
    port = checkout_runner._find_free_port()
    preview = checkout_runner._start_vite_preview(
      port=port,
      checkout_dir=application_source.checkout_dir,
    )
    base_url = f"http://127.0.0.1:{port}"
    checkout_runner._wait_for_url(f"{base_url}/products", timeout_seconds=20)

    for workflow_id, expected in EXPECTED_WORKFLOWS.items():
      run_dir = tmp_path / workflow_id
      manifest = asyncio.run(
        checkout_runner._run_capture(
          base_url=base_url,
          run_dir=run_dir,
          profile=checkout_runner.CLEAN_PROFILE,
          workflow_id=workflow_id,
          application_source=application_source,
        )
      )
      observed = manifest["states"][-1]
      assert observed["benchmark_state_id"] == expected["state"]
      assert observed["route"] == expected["route"]
      targeted = manifest["checkout_targeted_acquisition"]
      assert targeted["application_profile"] == checkout_runner.CLEAN_PROFILE
      assert targeted["interaction_workflow"] == workflow_id
      assert targeted["executed_actions"] == list(expected["actions"])
      assert targeted["case_bindings"] == list(expected["cases"])
      assert targeted["observed_final_state_id"] == observed["state_id"]
      assert targeted["observed_final_benchmark_state_id"] == expected["state"]
      assert targeted["observed_final_route"] == expected["route"]
      source = targeted["source_and_tooling"]["application_source"]
      tooling = targeted["source_and_tooling"]["tooling"]
      assert source["checkout_source_root"] == str(application_source.checkout_dir)
      assert source["exact_frozen_repository_match"] is True
      assert source["checkout_source_worktree_clean"] is True
      assert source["checkout_subtree"] == (
        checkout_runner.TARGETED_CLEAN_FROZEN_SOURCE["checkout_subtree"])
      assert source["repository_commit"] == (
        checkout_runner.TARGETED_CLEAN_FROZEN_SOURCE["commit"])
      assert tooling["repository_root"] == str(checkout_runner.REPO_ROOT)
      assert tooling["repository_commit"] != source["repository_commit"]
      assert json.loads((run_dir / "run_metadata.json").read_text(
        encoding="utf-8")) == manifest

    seeded_run = tmp_path / "legacy-seeded-co-sem-012"
    seeded_manifest = asyncio.run(
      checkout_runner._run_capture(
        base_url=base_url,
        run_dir=seeded_run,
        profile="checkout-co-sem-012",
        application_source=application_source,
      )
    )
    assert "checkout_targeted_acquisition" not in seeded_manifest
    seeded_spanish = next(
      state for state in seeded_manifest["states"]
      if state["benchmark_state_id"] == "CO-S007"
    )
    seeded_dom = (
      seeded_run / "states" / seeded_spanish["state_id"] / "dom.html"
    ).read_text(encoding="utf-8")
    assert '<html lang="en"' in seeded_dom
  finally:
    if preview is not None:
      checkout_runner._stop_process(preview)
    checkout_runner._assert_application_source_unchanged(application_source)
