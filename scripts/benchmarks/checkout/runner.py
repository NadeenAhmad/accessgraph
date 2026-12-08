from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import subprocess
import sys
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, AsyncIterator, Iterator

from playwright.async_api import Page, async_playwright

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
  sys.path.insert(0, str(REPO_ROOT))

CHECKOUT_RUNNER_REPOSITORY_PATH = "scripts/benchmarks/checkout/runner.py"

from src.crawler.state.focused_run import (
  FocusedRunRecorder,
  FocusedStateSpec,
  capture_focused_transition_trigger,
)
from scripts.benchmarks.checkout.spa_process import (
  CHECKOUT_DIR,
  CHECKOUT_PUBLIC_DIR,
  CONTROLLED_SUPPORT_HOST,
  CONTROLLED_SUPPORT_ORIGIN,
  CONTROLLED_SUPPORT_PORT,
  CONTROLLED_SUPPORT_RESOURCE_PATH,
  CONTROLLED_SUPPORT_RESOURCE_URL,
  CONTROLLED_SUPPORT_RETURNS_PATH,
  CONTROLLED_SUPPORT_RETURNS_URL,
  build_checkout_app as _build_app,
  find_free_port as _find_free_port,
  requires_controlled_support_destination as _requires_controlled_support_destination_capture,
  run_command as _run_command,
  start_controlled_support_server as _start_controlled_support_server,
  start_vite_preview as _start_vite_preview,
  stop_process as _stop_process,
  wait_for_url as _wait_for_url,
)

DEFAULT_RUNS_ROOT = REPO_ROOT / "runs" / "benchmark" / "checkout_flow"
CLEAN_PROFILE = "checkout-clean-v1"
LANGUAGE_SWITCH_PROFILES = frozenset({
  "checkout-co-sem-012",
  "checkout-co-sem-014",
  "checkout-co-sem-015",
  "checkout-co-sem-019",
  "checkout-co-sem-130",
  "checkout-co-sem-137",
  "checkout-co-sem-138",
})
LANGUAGE_SWITCH_SPANISH_ROOT_LANG_BY_PROFILE = {
  "checkout-co-sem-012": "en",
  "checkout-co-sem-014": "es",
  "checkout-co-sem-015": "en",
  "checkout-co-sem-019": "es",
  "checkout-co-sem-130": "es",
  "checkout-co-sem-137": "es",
  "checkout-co-sem-138": "es",
}
LANGUAGE_SWITCH_SPANISH_ARIA_PRESSED_BY_PROFILE = {
  "checkout-co-sem-130": "false",
}
LANGUAGE_SWITCH_BACK_TO_ENGLISH_PROFILES = frozenset({
  "checkout-co-sem-137",
})
LANGUAGE_SWITCH_BACK_BENCHMARK_STATE_ID = "CO-S020"
LANGUAGE_SWITCH_BACK_FOCUSED_STATE = "products_english_restored"
CHECKOUT_PROFILE_GLOBAL = "__ACCESSGRAPH_CHECKOUT_PROFILE__"
CHECKOUT_SUPPORT_ORIGIN_GLOBAL = "__ACCESSGRAPH_CHECKOUT_SUPPORT_ORIGIN__"
CONTROLLED_SUPPORT_LINK_SELECTOR = '[data-testid="support-returns"]'
CONTROLLED_SUPPORT_SHIPPING_LINK_SELECTOR = '[data-testid="support-shipping"]'
CONTROLLED_SUPPORT_SHIPPING_PATH = "/shipping-information.html"
CONTROLLED_SUPPORT_SHIPPING_URL = (
  f"{CONTROLLED_SUPPORT_ORIGIN}{CONTROLLED_SUPPORT_SHIPPING_PATH}"
)
CONTROLLED_SUPPORT_CAPTURE_BY_PROFILE = {
  "checkout-co-sem-027": {
    "link_selector": CONTROLLED_SUPPORT_LINK_SELECTOR,
    "source_url": CONTROLLED_SUPPORT_RETURNS_URL,
    "destination_url": CONTROLLED_SUPPORT_RETURNS_URL,
    "destination_title": "Returns and refunds",
  },
  "checkout-co-sem-102": {
    "link_selector": CONTROLLED_SUPPORT_SHIPPING_LINK_SELECTOR,
    "source_url": CONTROLLED_SUPPORT_RESOURCE_URL,
    "destination_url": CONTROLLED_SUPPORT_RETURNS_URL,
    "destination_title": "Returns and refunds",
  },
}
CONTROLLED_SUPPORT_CAPTURE_BY_WORKFLOW = {
  "products-support-shipping": {
    "link_selector": CONTROLLED_SUPPORT_SHIPPING_LINK_SELECTOR,
    "source_url": CONTROLLED_SUPPORT_SHIPPING_URL,
    "destination_url": CONTROLLED_SUPPORT_SHIPPING_URL,
    "destination_title": "Shipping information",
  },
}
CONTROLLED_SUPPORT_DESTINATION_BENCHMARK_STATE_ID = "CO-S008"
CONTROLLED_SUPPORT_DESTINATION_FOCUSED_STATE = "controlled_support_destination"
DELIVERY_ESTIMATE_EXPANDED_PROFILE = "checkout-co-sem-068"
DELIVERY_ESTIMATE_WRONG_RESULT_PROFILE = "checkout-co-sem-089"
DELIVERY_ESTIMATE_TRIGGER_SELECTOR = '[data-testid="delivery-estimate-trigger"]'
DELIVERY_ESTIMATE_PANEL_SELECTOR = '[data-testid="delivery-estimate-panel"]'
DELIVERY_ESTIMATE_EXPANDED_BENCHMARK_STATE_ID = "CO-S013"
DELIVERY_ESTIMATE_EXPANDED_FOCUSED_STATE = "cart_delivery_estimate_expanded"
GIFT_RECEIPT_ENABLED_PROFILE = "checkout-co-sem-070"
GIFT_RECEIPT_SWITCH_SELECTOR = '[data-testid="gift-receipt-switch"]'
GIFT_RECEIPT_NOTE_SELECTOR = '[data-testid="gift-receipt-note"]'
GIFT_RECEIPT_ENABLED_BENCHMARK_STATE_ID = "CO-S014"
GIFT_RECEIPT_ENABLED_FOCUSED_STATE = "cart_gift_receipt_enabled"
SAVE_CART_ACTIVE_PROFILE = "checkout-co-sem-072"
SAVE_CART_TOGGLE_SELECTOR = '[data-testid="save-cart-toggle"]'
SAVE_CART_NOTE_SELECTOR = '[data-testid="save-cart-note"]'
SAVE_CART_ACTIVE_BENCHMARK_STATE_ID = "CO-S015"
SAVE_CART_ACTIVE_FOCUSED_STATE = "cart_saved"
SHIPPING_INFORMATION_DIALOG_PROFILE = "checkout-co-sem-138"
SHIPPING_INFORMATION_TRIGGER_SELECTOR = '[data-testid="shipping-information-trigger"]'
SHIPPING_INFORMATION_DIALOG_SELECTOR = '[data-testid="shipping-information-dialog"]'
SHIPPING_INFORMATION_BODY_SELECTOR = '[data-testid="shipping-information-body"]'
SHIPPING_INFORMATION_DIALOG_BENCHMARK_STATE_ID = "CO-S016"
SHIPPING_INFORMATION_DIALOG_FOCUSED_STATE = "cart_shipping_information_dialog"
EMPTY_CART_CAPTURE_PROFILE = "checkout-co-sem-092"
EMPTY_CART_DECREMENT_SELECTOR = '[data-testid="cart-decrement-prod-desk-lamp"]'
EMPTY_CART_HEADING_SELECTOR = "#empty-cart-heading"
EMPTY_CART_BENCHMARK_STATE_ID = "CO-S017"
EMPTY_CART_FOCUSED_STATE = "cart_empty"
DELIVERY_ESTIMATE_WRONG_RESULT_BENCHMARK_STATE_ID = "CO-S009"
DELIVERY_ESTIMATE_WRONG_RESULT_FOCUSED_STATE = "cart_delivery_estimate_shipping_dialog"
ADDRESS_CONTINUE_WRONG_RESULT_PROFILE = "checkout-co-sem-103"
ADDRESS_CONTINUE_TO_PAYMENT_SELECTOR = '[data-testid="continue-to-payment"]'
ADDRESS_CONTINUE_WRONG_RESULT_BENCHMARK_STATE_ID = "CO-S018"
ADDRESS_CONTINUE_WRONG_RESULT_FOCUSED_STATE = "address_continue_to_payment_cart"
CART_QUANTITY_WRONG_OBJECT_PROFILE = "checkout-co-sem-104"
DESK_LAMP_INCREMENT_SELECTOR = '[data-testid="cart-increment-prod-desk-lamp"]'
DESK_LAMP_CART_QUANTITY_SELECTOR = '[data-testid="cart-quantity-prod-desk-lamp"]'
NOTEBOOK_SET_INCREMENT_SELECTOR = '[data-testid="cart-increment-prod-notebook-set"]'
NOTEBOOK_SET_CART_QUANTITY_SELECTOR = '[data-testid="cart-quantity-prod-notebook-set"]'
CART_QUANTITY_RESULT_BENCHMARK_STATE_ID = "CO-S019"
CART_QUANTITY_RESULT_FOCUSED_STATE = "cart_quantity_result"
OFFICE_CATEGORY_CAPTURE_PROFILE = "checkout-co-sem-067"
DESK_CATEGORY_TAB_SELECTOR = '[data-testid="product-category-tab-desk-accessories"]'
OFFICE_CATEGORY_TAB_SELECTOR = '[data-testid="product-category-tab-office-supplies"]'
DESK_CATEGORY_PANEL_SELECTOR = '[data-testid="product-category-panel-desk-accessories"]'
OFFICE_CATEGORY_PANEL_SELECTOR = '[data-testid="product-category-panel-office-supplies"]'
OFFICE_CATEGORY_BENCHMARK_STATE_ID = "CO-S012"
OFFICE_CATEGORY_FOCUSED_STATE = "products_office_supplies"
TWO_ITEM_REVIEW_PROFILES = frozenset({
  "checkout-co-sem-131",
  "checkout-co-sem-132",
})
NOTEBOOK_SET_ADD_SELECTOR = '[data-testid="product-add-prod-notebook-set"]'
NOTEBOOK_SET_QUANTITY_SELECTOR = '[data-testid="product-quantity-prod-notebook-set"]'
POSTAL_CODE_FORMAT_INVALID_BENCHMARK_STATE_ID = "CO-S022"
POSTAL_CODE_FORMAT_INVALID_FOCUSED_STATE = "address_postal_code_format_error"
EMAIL_FORMAT_INVALID_BENCHMARK_STATE_ID = "CO-S021"
EMAIL_FORMAT_INVALID_FOCUSED_STATE = "address_email_format_error"
SECURITY_CODE_FORMAT_INVALID_BENCHMARK_STATE_ID = "CO-S023"
SECURITY_CODE_FORMAT_INVALID_FOCUSED_STATE = "payment_security_code_format_error"
INVALID_ADDRESS_SUBMIT_SCENARIOS = {
  "checkout-co-sem-076": {
    "empty_test_id": "address-email",
    "error_selector": "#address-email-error",
    "benchmark_state_id": "CO-S010",
    "focused_state_name": "address_email_error",
    "action_path": ["Products", "Cart", "Address", "Submit address with Email empty"],
    "transition_text": "Submit address with Email empty",
  },
  "checkout-co-sem-077": {
    "empty_test_id": "address-postal-code",
    "error_selector": "#address-postalCode-error",
    "benchmark_state_id": "CO-S010",
    "focused_state_name": "address_postal_code_error",
    "action_path": ["Products", "Cart", "Address", "Submit address with ZIP code empty"],
    "transition_text": "Submit address with ZIP code empty",
  },
  "checkout-co-sem-078": {
    "empty_test_id": "address-full-name",
    "error_selector": "#address-fullName-error",
    "benchmark_state_id": "CO-S010",
    "focused_state_name": "address_full_name_error",
    "action_path": ["Products", "Cart", "Address", "Submit address with Full name empty"],
    "transition_text": "Submit address with Full name empty",
  },
  "checkout-co-sem-134": {
    "empty_test_id": "address-postal-code",
    "error_selector": "#address-postalCode-error",
    "benchmark_state_id": "CO-S010",
    "focused_state_name": "address_postal_code_required_error",
    "action_path": ["Products", "Cart", "Address", "Submit address with ZIP code empty"],
    "transition_text": "Submit address with ZIP code empty",
    "changed_value": "1234",
    "changed_error_text": "ZIP code is required.",
    "changed_benchmark_state_id": POSTAL_CODE_FORMAT_INVALID_BENCHMARK_STATE_ID,
    "changed_focused_state_name": POSTAL_CODE_FORMAT_INVALID_FOCUSED_STATE,
    "changed_action_path": [
      "Products",
      "Cart",
      "Address",
      "Submit address with ZIP code empty",
      "Enter malformed ZIP code",
    ],
    "changed_transition_text": "Enter malformed ZIP code",
    "changed_native_validity": {
      "valid": False,
      "value_missing": False,
      "type_mismatch": False,
      "pattern_mismatch": True,
      "too_long": False,
      "too_short": False,
      "range_underflow": False,
      "range_overflow": False,
      "step_mismatch": False,
      "bad_input": False,
      "custom_error": False,
    },
  },
  "checkout-co-sem-135": {
    "empty_test_id": "address-email",
    "error_selector": "#address-email-error",
    "benchmark_state_id": "CO-S010",
    "focused_state_name": "address_email_required_error",
    "action_path": ["Products", "Cart", "Address", "Submit address with Email empty"],
    "transition_text": "Submit address with Email empty",
    "changed_value": "invalid-email",
    "changed_error_text": "Email is required.",
    "changed_benchmark_state_id": EMAIL_FORMAT_INVALID_BENCHMARK_STATE_ID,
    "changed_focused_state_name": EMAIL_FORMAT_INVALID_FOCUSED_STATE,
    "changed_action_path": [
      "Products",
      "Cart",
      "Address",
      "Submit address with Email empty",
      "Enter malformed Email",
    ],
    "changed_transition_text": "Enter malformed Email",
    "changed_native_validity": {
      "valid": False,
      "value_missing": False,
      "type_mismatch": True,
      "pattern_mismatch": True,
      "too_long": False,
      "too_short": False,
      "range_underflow": False,
      "range_overflow": False,
      "step_mismatch": False,
      "bad_input": False,
      "custom_error": False,
    },
  },
}
INVALID_PAYMENT_SUBMIT_SCENARIOS = {
  "checkout-co-sem-079": {
    "empty_test_id": "payment-card-number",
    "error_selector": "#payment-cardNumber-error",
    "benchmark_state_id": "CO-S011",
    "focused_state_name": "payment_card_number_error",
    "action_path": ["Products", "Cart", "Address", "Payment", "Submit payment with Card number empty"],
    "transition_text": "Submit payment with Card number empty",
  },
  "checkout-co-sem-080": {
    "empty_test_id": "payment-security-code",
    "error_selector": "#payment-securityCode-error",
    "benchmark_state_id": "CO-S011",
    "focused_state_name": "payment_security_code_error",
    "action_path": ["Products", "Cart", "Address", "Payment", "Submit payment with Security code empty"],
    "transition_text": "Submit payment with Security code empty",
  },
  "checkout-co-sem-081": {
    "empty_test_id": "payment-expiry",
    "error_selector": "#payment-expiry-error",
    "benchmark_state_id": "CO-S011",
    "focused_state_name": "payment_expiry_error",
    "action_path": ["Products", "Cart", "Address", "Payment", "Submit payment with Expiry empty"],
    "transition_text": "Submit payment with Expiry empty",
  },
  "checkout-co-sem-136": {
    "empty_test_id": "payment-security-code",
    "error_selector": "#payment-securityCode-error",
    "benchmark_state_id": "CO-S011",
    "focused_state_name": "payment_security_code_required_error",
    "action_path": ["Products", "Cart", "Address", "Payment", "Submit payment with Security code empty"],
    "transition_text": "Submit payment with Security code empty",
    "changed_value": "12",
    "changed_error_text": "Security code is required.",
    "changed_benchmark_state_id": SECURITY_CODE_FORMAT_INVALID_BENCHMARK_STATE_ID,
    "changed_focused_state_name": SECURITY_CODE_FORMAT_INVALID_FOCUSED_STATE,
    "changed_action_path": [
      "Products",
      "Cart",
      "Address",
      "Payment",
      "Submit payment with Security code empty",
      "Enter malformed Security code",
    ],
    "changed_transition_text": "Enter malformed Security code",
    "changed_native_validity": {
      "valid": False,
      "value_missing": False,
      "type_mismatch": False,
      "pattern_mismatch": True,
      "too_long": False,
      "too_short": False,
      "range_underflow": False,
      "range_overflow": False,
      "step_mismatch": False,
      "bad_input": False,
      "custom_error": False,
    },
  },
}
VIEWPORT = {"width": 1280, "height": 720}

VALID_ADDRESS_VALUES = {
  "address-full-name": "Jordan Lee",
  "address-email": "jordan.lee@example.test",
  "address-street": "42 Market Street",
  "address-city": "Portland",
  "address-state": "OR",
  "address-postal-code": "97205",
}

VALID_PAYMENT_VALUES = {
  "payment-cardholder": "Jordan Lee",
  "payment-card-number": "4242424242424242",
  "payment-expiry": "12/30",
  "payment-security-code": "123",
}


@dataclass(frozen=True)
class CheckoutInteractionWorkflow:
  workflow_id: str
  expected_benchmark_state_id: str
  expected_route: str
  actions: tuple[str, ...]
  case_bindings: tuple[str, ...]
  language_switch: bool = False
  language_switch_back: bool = False
  office_category: bool = False
  delivery_estimate_expanded: bool = False
  gift_receipt_enabled: bool = False
  save_cart_active: bool = False
  shipping_information_dialog: bool = False
  empty_cart: bool = False
  scenario_profile: str | None = None
  clean_changed_error_text: str | None = None
  two_item_review: bool = False
  controlled_support_destination: bool = False
  cart_quantity_trigger_selector: str | None = None
  cart_quantity_expected_result: tuple[str, str] | None = None


TARGETED_CLEAN_WORKFLOWS = {
  "products-spanish": CheckoutInteractionWorkflow(
    workflow_id="products-spanish",
    expected_benchmark_state_id="CO-S007",
    expected_route="/products",
    actions=(
      "goto /products",
      "click [data-testid=products-language-es]",
    ),
    case_bindings=("co-sem-012", "co-sem-015", "co-sem-019", "co-sem-130"),
    language_switch=True,
  ),
  "products-spanish-cart": CheckoutInteractionWorkflow(
    workflow_id="products-spanish-cart",
    expected_benchmark_state_id="CO-S002",
    expected_route="/cart",
    actions=(
      "goto /products",
      "click [data-testid=products-language-es]",
      "click [data-testid=nav-cart]",
    ),
    case_bindings=("co-sem-014",),
    language_switch=True,
  ),
  "products-office-supplies": CheckoutInteractionWorkflow(
    workflow_id="products-office-supplies",
    expected_benchmark_state_id="CO-S012",
    expected_route="/products",
    actions=(
      "goto /products",
      "click [data-testid=product-category-tab-office-supplies]",
    ),
    case_bindings=("co-sem-067",),
    office_category=True,
  ),
  "products-support-shipping": CheckoutInteractionWorkflow(
    workflow_id="products-support-shipping",
    expected_benchmark_state_id=CONTROLLED_SUPPORT_DESTINATION_BENCHMARK_STATE_ID,
    expected_route=CONTROLLED_SUPPORT_SHIPPING_PATH,
    actions=(
      "goto /products",
      "click [data-testid=support-shipping]",
    ),
    case_bindings=("co-sem-102",),
    controlled_support_destination=True,
  ),
  "cart-delivery-estimate": CheckoutInteractionWorkflow(
    workflow_id="cart-delivery-estimate",
    expected_benchmark_state_id="CO-S013",
    expected_route="/cart",
    actions=(
      "goto /products",
      "click [data-testid=nav-cart]",
      "click [data-testid=delivery-estimate-trigger]",
    ),
    case_bindings=("co-sem-068",),
    delivery_estimate_expanded=True,
  ),
  "cart-gift-receipt": CheckoutInteractionWorkflow(
    workflow_id="cart-gift-receipt",
    expected_benchmark_state_id="CO-S014",
    expected_route="/cart",
    actions=(
      "goto /products",
      "click [data-testid=nav-cart]",
      "click [data-testid=gift-receipt-switch]",
    ),
    case_bindings=("co-sem-070",),
    gift_receipt_enabled=True,
  ),
  "cart-save-cart": CheckoutInteractionWorkflow(
    workflow_id="cart-save-cart",
    expected_benchmark_state_id="CO-S015",
    expected_route="/cart",
    actions=(
      "goto /products",
      "click [data-testid=nav-cart]",
      "click [data-testid=save-cart-toggle]",
    ),
    case_bindings=("co-sem-072",),
    save_cart_active=True,
  ),
  "cart-empty": CheckoutInteractionWorkflow(
    workflow_id="cart-empty",
    expected_benchmark_state_id=EMPTY_CART_BENCHMARK_STATE_ID,
    expected_route="/cart",
    actions=(
      "goto /products",
      "click [data-testid=nav-cart]",
      "click [data-testid=cart-decrement-prod-desk-lamp]",
    ),
    case_bindings=("co-sem-092",),
    empty_cart=True,
  ),
  "cart-desk-lamp-increment": CheckoutInteractionWorkflow(
    workflow_id="cart-desk-lamp-increment",
    expected_benchmark_state_id=CART_QUANTITY_RESULT_BENCHMARK_STATE_ID,
    expected_route="/cart",
    actions=(
      "goto /products",
      "click [data-testid=product-add-prod-notebook-set]",
      "click [data-testid=nav-cart]",
      "click [data-testid=cart-increment-prod-desk-lamp]",
    ),
    case_bindings=("co-sem-104",),
    cart_quantity_trigger_selector=DESK_LAMP_INCREMENT_SELECTOR,
    cart_quantity_expected_result=("2", "1"),
  ),
  "products-spanish-english": CheckoutInteractionWorkflow(
    workflow_id="products-spanish-english",
    expected_benchmark_state_id="CO-S020",
    expected_route="/products",
    actions=(
      "goto /products",
      "click [data-testid=products-language-es]",
      "click [data-testid=products-language-en]",
    ),
    case_bindings=("co-sem-137",),
    language_switch=True,
    language_switch_back=True,
  ),
  "products-spanish-cart-shipping-information": CheckoutInteractionWorkflow(
    workflow_id="products-spanish-cart-shipping-information",
    expected_benchmark_state_id="CO-S016",
    expected_route="/cart",
    actions=(
      "goto /products",
      "click [data-testid=products-language-es]",
      "click [data-testid=nav-cart]",
      "click [data-testid=shipping-information-trigger]",
    ),
    case_bindings=("co-sem-138",),
    language_switch=True,
    shipping_information_dialog=True,
  ),
  "address-email-required-error": CheckoutInteractionWorkflow(
    workflow_id="address-email-required-error",
    expected_benchmark_state_id="CO-S010",
    expected_route="/checkout/address",
    actions=(
      "goto /products",
      "click [data-testid=nav-cart]",
      "click [data-testid=continue-to-address]",
      "fill valid address fields except address-email",
      "click [data-testid=continue-to-payment]",
    ),
    case_bindings=("co-sem-076",),
    scenario_profile="checkout-co-sem-076",
  ),
  "address-postal-code-required-error": CheckoutInteractionWorkflow(
    workflow_id="address-postal-code-required-error",
    expected_benchmark_state_id="CO-S010",
    expected_route="/checkout/address",
    actions=(
      "goto /products",
      "click [data-testid=nav-cart]",
      "click [data-testid=continue-to-address]",
      "fill valid address fields except address-postal-code",
      "click [data-testid=continue-to-payment]",
    ),
    case_bindings=("co-sem-077",),
    scenario_profile="checkout-co-sem-077",
  ),
  "address-full-name-required-error": CheckoutInteractionWorkflow(
    workflow_id="address-full-name-required-error",
    expected_benchmark_state_id="CO-S010",
    expected_route="/checkout/address",
    actions=(
      "goto /products",
      "click [data-testid=nav-cart]",
      "click [data-testid=continue-to-address]",
      "fill valid address fields except address-full-name",
      "click [data-testid=continue-to-payment]",
    ),
    case_bindings=("co-sem-078",),
    scenario_profile="checkout-co-sem-078",
  ),
  "payment-card-number-required-error": CheckoutInteractionWorkflow(
    workflow_id="payment-card-number-required-error",
    expected_benchmark_state_id="CO-S011",
    expected_route="/checkout/payment",
    actions=(
      "goto /products",
      "click [data-testid=nav-cart]",
      "click [data-testid=continue-to-address]",
      "fill valid address fields",
      "click [data-testid=continue-to-payment]",
      "fill valid payment fields except payment-card-number",
      "click [data-testid=continue-to-review]",
    ),
    case_bindings=("co-sem-079",),
    scenario_profile="checkout-co-sem-079",
  ),
  "payment-security-code-required-error": CheckoutInteractionWorkflow(
    workflow_id="payment-security-code-required-error",
    expected_benchmark_state_id="CO-S011",
    expected_route="/checkout/payment",
    actions=(
      "goto /products",
      "click [data-testid=nav-cart]",
      "click [data-testid=continue-to-address]",
      "fill valid address fields",
      "click [data-testid=continue-to-payment]",
      "fill valid payment fields except payment-security-code",
      "click [data-testid=continue-to-review]",
    ),
    case_bindings=("co-sem-080",),
    scenario_profile="checkout-co-sem-080",
  ),
  "payment-expiry-required-error": CheckoutInteractionWorkflow(
    workflow_id="payment-expiry-required-error",
    expected_benchmark_state_id="CO-S011",
    expected_route="/checkout/payment",
    actions=(
      "goto /products",
      "click [data-testid=nav-cart]",
      "click [data-testid=continue-to-address]",
      "fill valid address fields",
      "click [data-testid=continue-to-payment]",
      "fill valid payment fields except payment-expiry",
      "click [data-testid=continue-to-review]",
    ),
    case_bindings=("co-sem-081",),
    scenario_profile="checkout-co-sem-081",
  ),
  "review-two-items": CheckoutInteractionWorkflow(
    workflow_id="review-two-items",
    expected_benchmark_state_id="CO-S005",
    expected_route="/checkout/review",
    actions=(
      "goto /products",
      "click [data-testid=product-add-prod-notebook-set]",
      "click [data-testid=nav-cart]",
      "click [data-testid=continue-to-address]",
      "fill valid address fields",
      "click [data-testid=continue-to-payment]",
      "fill valid payment fields",
      "click [data-testid=continue-to-review]",
    ),
    case_bindings=("co-sem-131", "co-sem-132"),
    two_item_review=True,
  ),
  "address-postal-code-format-error": CheckoutInteractionWorkflow(
    workflow_id="address-postal-code-format-error",
    expected_benchmark_state_id=POSTAL_CODE_FORMAT_INVALID_BENCHMARK_STATE_ID,
    expected_route="/checkout/address",
    actions=(
      "goto /products",
      "click [data-testid=nav-cart]",
      "click [data-testid=continue-to-address]",
      "fill valid address fields except address-postal-code",
      "click [data-testid=continue-to-payment]",
      "fill address-postal-code with malformed value 1234",
    ),
    case_bindings=("co-sem-134",),
    scenario_profile="checkout-co-sem-134",
    clean_changed_error_text="Enter a valid 5-digit ZIP code.",
  ),
  "address-email-format-error": CheckoutInteractionWorkflow(
    workflow_id="address-email-format-error",
    expected_benchmark_state_id=EMAIL_FORMAT_INVALID_BENCHMARK_STATE_ID,
    expected_route="/checkout/address",
    actions=(
      "goto /products",
      "click [data-testid=nav-cart]",
      "click [data-testid=continue-to-address]",
      "fill valid address fields except address-email",
      "click [data-testid=continue-to-payment]",
      "fill address-email with malformed value invalid-email",
    ),
    case_bindings=("co-sem-135",),
    scenario_profile="checkout-co-sem-135",
    clean_changed_error_text="Enter a valid email address.",
  ),
  "payment-security-code-format-error": CheckoutInteractionWorkflow(
    workflow_id="payment-security-code-format-error",
    expected_benchmark_state_id=SECURITY_CODE_FORMAT_INVALID_BENCHMARK_STATE_ID,
    expected_route="/checkout/payment",
    actions=(
      "goto /products",
      "click [data-testid=nav-cart]",
      "click [data-testid=continue-to-address]",
      "fill valid address fields",
      "click [data-testid=continue-to-payment]",
      "fill valid payment fields except payment-security-code",
      "click [data-testid=continue-to-review]",
      "fill payment-security-code with malformed value 12",
    ),
    case_bindings=("co-sem-136",),
    scenario_profile="checkout-co-sem-136",
    clean_changed_error_text="Enter a 3 or 4 digit security code.",
  ),
}

TARGETED_CLEAN_FROZEN_SOURCE = {
  "commit": "658b692329057a7b2b54be76cfcca276a6e3d594",
  "root_tree": "b97fe0741cad849159bd80172a7ec9603439adb2",
  "checkout_subtree": "cd3a2dcc9c15912a3bb6c654f83a1cfa0376f4ad",
  "canonical_content_sha256": (
    "0840940e56679baa5379126f4b997e7e57c41da6bb64a7a16a74b92f3def29be"
  ),
  "lockfile_sha256": (
    "d8b9e7a5ee06bf0697540cb441e955bdc48c1ffb5679e8cddc2aec2315d54d67"
  ),
  "tracked_file_count": 52,
}

CHECKOUT_SOURCE_RELATIVE = Path("benchmarks/local-spas/checkout-flow")


@dataclass(frozen=True)
class CheckoutApplicationSource:
  repository_root: Path
  checkout_dir: Path
  public_dir: Path
  explicit: bool
  frozen_source_verified: bool
  identities: dict[str, object]


@dataclass(frozen=True)
class CheckoutReferenceSpa:
  base_url: str
  application_source: CheckoutApplicationSource
  controlled_support_origin: str | None


@dataclass(frozen=True)
class CheckoutCleanReferenceRun:
  page: Page
  context: Any
  profile: str
  target_state: str
  reached_route: str
  executed_actions: tuple[str, ...]
  source_and_tooling: dict[str, object]
  controlled_support_origin: str | None
  verified_preview_origin: str
  requested_initial_state: None = None
  normalized_initial_state: None = None


CHECKOUT_REFERENCE_SOURCE_ACTIONS = {
  "products": ("goto /products",),
  "cart": (
    "goto /products",
    "click [data-testid=nav-cart]",
  ),
  "cart-two-items": (
    "goto /products",
    "click [data-testid=product-add-prod-notebook-set]",
    "click [data-testid=nav-cart]",
  ),
  "address-valid": (
    "goto /products",
    "click [data-testid=nav-cart]",
    "click [data-testid=continue-to-address]",
    "fill valid address fields",
  ),
}


def checkout_reference_requires_controlled_support(recipe: dict[str, Any]) -> bool:
  """Return whether a clean-reference recipe needs the local support origin."""
  destination = recipe.get("destination", {})
  trigger = recipe.get("trigger", {})
  destination_url = destination.get("url")
  if isinstance(destination_url, str) and destination_url.startswith(
    f"{CONTROLLED_SUPPORT_ORIGIN}/"
  ):
    return True
  if destination.get("route") in {
    CONTROLLED_SUPPORT_RESOURCE_PATH,
    CONTROLLED_SUPPORT_RETURNS_PATH,
    CONTROLLED_SUPPORT_SHIPPING_PATH,
  }:
    return True
  return trigger.get("data_testid") in {"support-shipping", "support-returns"}


def _resolve_interaction_workflow(
  profile: str | None,
  workflow_id: str | None,
) -> CheckoutInteractionWorkflow | None:
  if workflow_id is None:
    return None
  workflow = TARGETED_CLEAN_WORKFLOWS.get(workflow_id)
  if workflow is None:
    supported = ", ".join(sorted(TARGETED_CLEAN_WORKFLOWS))
    raise ValueError(
      f"unknown Checkout interaction workflow {workflow_id!r}; expected one of: {supported}"
    )
  if profile != CLEAN_PROFILE:
    raise ValueError(
      f"interaction workflow {workflow_id!r} requires application profile "
      f"{CLEAN_PROFILE!r}; got {profile!r}"
    )
  return workflow


def _profile_init_script(profile: str) -> str:
  return f"window[{json.dumps(CHECKOUT_PROFILE_GLOBAL)}] = {json.dumps(profile)};"


def _workflow_targets(
  workflow: CheckoutInteractionWorkflow | None,
  benchmark_state_id: str,
) -> bool:
  return bool(
    workflow and workflow.expected_benchmark_state_id == benchmark_state_id
  )


def _controlled_support_capture_spec(
  profile: str | None,
  workflow: CheckoutInteractionWorkflow | None = None,
) -> dict[str, str]:
  if workflow and workflow.controlled_support_destination:
    capture_spec = CONTROLLED_SUPPORT_CAPTURE_BY_WORKFLOW.get(
      workflow.workflow_id)
    if capture_spec is None:
      raise ValueError(
        "controlled support destination workflow has no capture specification: "
        f"{workflow.workflow_id!r}"
      )
    return capture_spec
  return CONTROLLED_SUPPORT_CAPTURE_BY_PROFILE.get(
    profile,
    CONTROLLED_SUPPORT_CAPTURE_BY_PROFILE["checkout-co-sem-027"],
  )


def _git(
  repository_root: Path,
  *arguments: str,
  binary: bool = False,
) -> str | bytes:
  result = subprocess.run(
    ["git", "-C", str(repository_root), *arguments],
    capture_output=True,
    text=not binary,
    check=False,
  )
  if result.returncode:
    stderr = (
      result.stderr.decode("utf-8", "replace")
      if binary
      else result.stderr
    )
    raise RuntimeError(
      f"git {' '.join(arguments)} failed in {repository_root}: "
      f"{stderr.strip()}"
    )
  return result.stdout


def _git_identity(repository_root: Path, reference: str) -> str:
  value = _git(repository_root, "rev-parse", reference)
  assert isinstance(value, str)
  return value.strip()


def _checkout_source_status(repository_root: Path) -> str:
  value = _git(
    repository_root,
    "status",
    "--porcelain=v1",
    "--untracked-files=no",
    "--",
    CHECKOUT_SOURCE_RELATIVE.as_posix(),
  )
  assert isinstance(value, str)
  return value.strip()


def _sha256_file(path: Path) -> str:
  return hashlib.sha256(path.read_bytes()).hexdigest()


def _tracked_worktree_sha256(
  repository_root: Path,
  checkout_dir: Path,
) -> tuple[int, str]:
  raw = _git(
    repository_root,
    "ls-tree",
    "-r",
    "-z",
    "HEAD",
    "--",
    CHECKOUT_SOURCE_RELATIVE.as_posix(),
    binary=True,
  )
  assert isinstance(raw, bytes)
  prefix = f"{CHECKOUT_SOURCE_RELATIVE.as_posix().rstrip('/')}/".encode("utf-8")
  digest = hashlib.sha256()
  count = 0
  for item in raw.split(b"\0"):
    if not item:
      continue
    metadata, path = item.split(b"\t", 1)
    mode, object_type, object_id = metadata.split()
    if object_type != b"blob" or not path.startswith(prefix):
      raise RuntimeError(f"unsupported Checkout source tree entry: {item!r}")
    relative = path[len(prefix):]
    disk_path = checkout_dir / Path(relative.decode("utf-8"))
    if not disk_path.is_file():
      raise RuntimeError(f"tracked Checkout source file is missing: {disk_path}")
    repository_relative = path.decode("utf-8")
    observed_object = _git(
      repository_root,
      "hash-object",
      f"--path={repository_relative}",
      "--",
      repository_relative,
    )
    assert isinstance(observed_object, str)
    if observed_object.strip().encode("ascii") != object_id:
      raise RuntimeError(
        f"tracked Checkout source file differs from HEAD: {disk_path}"
      )
    data = _git(
      repository_root,
      "cat-file",
      "blob",
      object_id.decode("ascii"),
      binary=True,
    )
    assert isinstance(data, bytes)
    digest.update(mode + b"\0" + relative + b"\0")
    digest.update(str(len(data)).encode("ascii") + b"\0" + data)
    count += 1
  if not count:
    raise RuntimeError(
      f"Checkout source has no tracked files below {CHECKOUT_SOURCE_RELATIVE}"
    )
  return count, digest.hexdigest()


def _verify_application_source(
  repository_root: Path,
  *,
  require_exact_repository: bool,
) -> CheckoutApplicationSource:
  repository_root = repository_root.resolve(strict=True)
  top_level = Path(str(_git(repository_root, "rev-parse", "--show-toplevel")).strip())
  if top_level.resolve() != repository_root:
    raise RuntimeError(
      "Checkout --source-root must be the selected repository root: "
      f"expected {top_level.resolve()}, got {repository_root}"
    )
  checkout_dir = repository_root / CHECKOUT_SOURCE_RELATIVE
  public_dir = checkout_dir / "public"
  lockfile = checkout_dir / "package-lock.json"
  if not checkout_dir.is_dir() or not public_dir.is_dir() or not lockfile.is_file():
    raise RuntimeError(
      f"selected Checkout application source is incomplete: {checkout_dir}"
    )

  commit = _git_identity(repository_root, "HEAD")
  root_tree = _git_identity(repository_root, "HEAD^{tree}")
  checkout_subtree = _git_identity(
    repository_root,
    f"HEAD:{CHECKOUT_SOURCE_RELATIVE.as_posix()}",
  )
  source_status = _checkout_source_status(repository_root)
  file_count, content_sha256 = _tracked_worktree_sha256(
    repository_root,
    checkout_dir,
  )
  lockfile_sha256 = _sha256_file(lockfile)
  actual = {
    "checkout_subtree": checkout_subtree,
    "canonical_content_sha256": content_sha256,
    "lockfile_sha256": lockfile_sha256,
    "tracked_file_count": file_count,
  }
  if require_exact_repository:
    actual.update({"commit": commit, "root_tree": root_tree})
  mismatches = {
    key: {"expected": TARGETED_CLEAN_FROZEN_SOURCE[key], "observed": value}
    for key, value in actual.items()
    if value != TARGETED_CLEAN_FROZEN_SOURCE[key]
  }
  if mismatches:
    raise RuntimeError(
      "Checkout application source does not match the reviewed frozen source: "
      f"{json.dumps(mismatches, sort_keys=True)}"
    )
  if source_status:
    raise RuntimeError(
      "Checkout source worktree has modified tracked files: "
      f"{source_status}"
    )

  return CheckoutApplicationSource(
    repository_root=repository_root,
    checkout_dir=checkout_dir,
    public_dir=public_dir,
    explicit=require_exact_repository,
    frozen_source_verified=True,
    identities={
      "repository_root": str(repository_root),
      "repository_commit": commit,
      "repository_tree": root_tree,
      "checkout_subtree": checkout_subtree,
      "checkout_source_root": str(checkout_dir),
      "tracked_file_count": file_count,
      "canonical_content_sha256": content_sha256,
      "checkout_lockfile_sha256": lockfile_sha256,
      "checkout_source_worktree_clean": True,
      "exact_frozen_repository_match": (
        commit == TARGETED_CLEAN_FROZEN_SOURCE["commit"]
        and root_tree == TARGETED_CLEAN_FROZEN_SOURCE["root_tree"]
      ),
    },
  )


def _resolve_application_source(
  source_root: Path | None,
  *,
  workflow_requested: bool,
) -> CheckoutApplicationSource:
  if source_root is not None:
    return _verify_application_source(
      source_root,
      require_exact_repository=True,
    )
  if workflow_requested:
    return _verify_application_source(
      REPO_ROOT,
      require_exact_repository=False,
    )
  return CheckoutApplicationSource(
    repository_root=REPO_ROOT,
    checkout_dir=CHECKOUT_DIR,
    public_dir=CHECKOUT_PUBLIC_DIR,
    explicit=False,
    frozen_source_verified=False,
    identities={
      "repository_root": str(REPO_ROOT),
      "checkout_source_root": str(CHECKOUT_DIR),
    },
  )


def _assert_application_source_unchanged(
  application_source: CheckoutApplicationSource,
) -> None:
  if not application_source.frozen_source_verified:
    return
  observed = _verify_application_source(
    application_source.repository_root,
    require_exact_repository=application_source.explicit,
  )
  if observed.identities != application_source.identities:
    raise RuntimeError(
      "Checkout application source identities changed during execution"
    )


def _targeted_workflow_provenance(
  application_source: CheckoutApplicationSource,
) -> dict[str, object]:
  if not application_source.frozen_source_verified:
    raise RuntimeError(
      "targeted Checkout acquisition requires a verified application source"
    )
  return {
    "tooling": {
      "repository_root": str(REPO_ROOT),
      "repository_commit": _git_identity(REPO_ROOT, "HEAD"),
      "repository_tree": _git_identity(REPO_ROOT, "HEAD^{tree}"),
      "runner_path": Path(__file__).resolve().relative_to(REPO_ROOT).as_posix(),
      "runner_sha256": _sha256_file(Path(__file__)),
    },
    "application_source": application_source.identities,
    "reviewed_frozen_application_source": TARGETED_CLEAN_FROZEN_SOURCE,
    "reviewed_application_content_match": True,
  }


@contextmanager
def open_checkout_reference_spa(
  *,
  require_controlled_support: bool = False,
  source_root: Path | None = None,
  skip_build: bool = False,
) -> Iterator[CheckoutReferenceSpa]:
  """Start the verified Checkout application for clean-reference capture."""
  application_source = _resolve_application_source(
    source_root,
    workflow_requested=True,
  )
  preview: subprocess.Popen[str] | None = None
  support_server: subprocess.Popen[str] | None = None
  try:
    if not skip_build:
      _build_app(checkout_dir=application_source.checkout_dir)
      _assert_application_source_unchanged(application_source)
    if require_controlled_support:
      support_server = _start_controlled_support_server(
        public_dir=application_source.public_dir,
      )
      _wait_for_url(CONTROLLED_SUPPORT_RESOURCE_URL, timeout_seconds=20)

    port = _find_free_port()
    preview = _start_vite_preview(
      port=port,
      checkout_dir=application_source.checkout_dir,
    )
    base_url = f"http://127.0.0.1:{port}"
    _wait_for_url(f"{base_url}/products", timeout_seconds=20)
    yield CheckoutReferenceSpa(
      base_url=base_url,
      application_source=application_source,
      controlled_support_origin=(
        CONTROLLED_SUPPORT_ORIGIN if require_controlled_support else None
      ),
    )
  finally:
    if preview is not None:
      _stop_process(preview)
    if support_server is not None:
      _stop_process(support_server)
    _assert_application_source_unchanged(application_source)


def _write_capture_artifacts(
  recorder: FocusedRunRecorder,
  *,
  profile: str | None,
  workflow: CheckoutInteractionWorkflow | None,
  application_source: CheckoutApplicationSource | None = None,
) -> dict[str, object]:
  if workflow:
    if not recorder.records:
      raise AssertionError(
        f"workflow {workflow.workflow_id!r} completed without a captured state"
      )
    observed = recorder.records[-1]
    if observed.benchmark_state_id != workflow.expected_benchmark_state_id:
      raise AssertionError(
        f"workflow {workflow.workflow_id!r} ended at benchmark state "
        f"{observed.benchmark_state_id!r}, expected "
        f"{workflow.expected_benchmark_state_id!r}"
      )
    if observed.route != workflow.expected_route:
      raise AssertionError(
        f"workflow {workflow.workflow_id!r} ended on route {observed.route!r}, "
        f"expected {workflow.expected_route!r}"
      )

  if workflow:
    if application_source is None:
      raise RuntimeError(
        "targeted Checkout acquisition has no verified application source"
      )
    _assert_application_source_unchanged(application_source)

  manifest = recorder.write_run_artifacts()
  if workflow:
    manifest["checkout_targeted_acquisition"] = {
      "application_profile": profile,
      "interaction_workflow": workflow.workflow_id,
      "executed_actions": list(workflow.actions),
      "case_bindings": list(workflow.case_bindings),
      "observed_final_state_id": recorder.records[-1].state_id,
      "observed_final_benchmark_state_id": recorder.records[-1].benchmark_state_id,
      "observed_final_route": recorder.records[-1].route,
      "source_and_tooling": _targeted_workflow_provenance(application_source),
    }
    (recorder.run_dir / "run_metadata.json").write_text(
      json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
      encoding="utf-8",
    )
  return manifest


def _is_clean_profile(profile: str | None) -> bool:
  return profile in (None, "", CLEAN_PROFILE)


def _is_language_switch_profile(profile: str | None) -> bool:
  return profile in LANGUAGE_SWITCH_PROFILES


def _requires_language_switch_back_capture(profile: str | None) -> bool:
  return profile in LANGUAGE_SWITCH_BACK_TO_ENGLISH_PROFILES


def _requires_delivery_estimate_result_capture(profile: str | None) -> bool:
  return profile == DELIVERY_ESTIMATE_WRONG_RESULT_PROFILE


def _requires_address_continue_wrong_result_capture(profile: str | None) -> bool:
  return profile == ADDRESS_CONTINUE_WRONG_RESULT_PROFILE


def _requires_cart_quantity_result_capture(profile: str | None) -> bool:
  return profile == CART_QUANTITY_WRONG_OBJECT_PROFILE


def _resolve_cart_quantity_result_capture(
  profile: str | None,
  workflow: CheckoutInteractionWorkflow | None,
  configured_trigger_selector: str | None,
) -> tuple[str | None, tuple[str, str] | None]:
  expected_trigger_selector: str | None = None
  expected_result: tuple[str, str] | None = None
  if workflow and workflow.cart_quantity_trigger_selector:
    expected_trigger_selector = workflow.cart_quantity_trigger_selector
    expected_result = workflow.cart_quantity_expected_result
  elif _requires_cart_quantity_result_capture(profile):
    expected_trigger_selector = DESK_LAMP_INCREMENT_SELECTOR
    expected_result = ("1", "2")

  if expected_trigger_selector is None:
    return configured_trigger_selector, None
  if (
    configured_trigger_selector is not None
    and configured_trigger_selector != expected_trigger_selector
  ):
    raise ValueError(
      "configured Cart quantity trigger does not match the selected "
      f"workflow/profile: expected {expected_trigger_selector!r}, "
      f"got {configured_trigger_selector!r}"
    )
  if expected_result is None:
    raise ValueError(
      "Cart quantity workflow must declare its expected post-interaction result"
    )
  return expected_trigger_selector, expected_result


def _requires_delivery_estimate_expanded_capture(profile: str | None) -> bool:
  return profile == DELIVERY_ESTIMATE_EXPANDED_PROFILE


def _requires_gift_receipt_enabled_capture(profile: str | None) -> bool:
  return profile == GIFT_RECEIPT_ENABLED_PROFILE


def _requires_save_cart_active_capture(profile: str | None) -> bool:
  return profile == SAVE_CART_ACTIVE_PROFILE


def _requires_shipping_information_dialog_capture(profile: str | None) -> bool:
  return profile == SHIPPING_INFORMATION_DIALOG_PROFILE


def _requires_empty_cart_capture(
  profile: str | None,
  workflow: CheckoutInteractionWorkflow | None = None,
) -> bool:
  return profile == EMPTY_CART_CAPTURE_PROFILE or bool(workflow and workflow.empty_cart)


def _requires_office_category_capture(profile: str | None) -> bool:
  return profile == OFFICE_CATEGORY_CAPTURE_PROFILE


def _requires_two_item_review(
  profile: str | None,
  workflow: CheckoutInteractionWorkflow | None = None,
) -> bool:
  return profile in TWO_ITEM_REVIEW_PROFILES or bool(
    workflow and workflow.two_item_review)


def _scenario_profile(
  profile: str | None,
  workflow: CheckoutInteractionWorkflow | None,
) -> str:
  if workflow and workflow.scenario_profile:
    return workflow.scenario_profile
  return profile or ""


def _scenario_for_capture(
  scenarios: dict[str, dict[str, object]],
  profile: str | None,
  workflow: CheckoutInteractionWorkflow | None,
) -> dict[str, object] | None:
  scenario = scenarios.get(_scenario_profile(profile, workflow))
  if scenario is None:
    return None
  if workflow and workflow.clean_changed_error_text is not None:
    return {
      **scenario,
      "changed_error_text": workflow.clean_changed_error_text,
    }
  return scenario


def _invalid_address_submit_scenario(
  profile: str | None,
  workflow: CheckoutInteractionWorkflow | None = None,
) -> dict[str, object] | None:
  return _scenario_for_capture(
    INVALID_ADDRESS_SUBMIT_SCENARIOS, profile, workflow)


def _invalid_payment_submit_scenario(
  profile: str | None,
  workflow: CheckoutInteractionWorkflow | None = None,
) -> dict[str, object] | None:
  return _scenario_for_capture(
    INVALID_PAYMENT_SUBMIT_SCENARIOS, profile, workflow)


async def _assert_visible(page: Page, selector: str, message: str) -> None:
  if not await page.locator(selector).is_visible():
    raise AssertionError(message)


async def _assert_text(page: Page, selector: str, expected: str, message: str) -> None:
  actual = ((await page.locator(selector).text_content()) or "").strip()
  if actual != expected:
    raise AssertionError(f"{message}: expected {expected!r}, got {actual!r}")


async def _assert_text_contains(
  page: Page,
  selector: str,
  expected: str,
  message: str,
) -> None:
  actual = ((await page.locator(selector).text_content()) or "").strip()
  if expected not in actual:
    raise AssertionError(f"{message}: expected text to include {expected!r}, got {actual!r}")


async def _assert_attribute(
  page: Page,
  selector: str,
  name: str,
  expected: str | None,
  message: str,
) -> None:
  actual = await page.locator(selector).get_attribute(name)
  if actual != expected:
    raise AssertionError(f"{message}: expected {expected!r}, got {actual!r}")


async def _assert_label(page: Page, *, test_id: str, expected: str) -> None:
  actual = await page.evaluate(
    """({ testId }) => {
      const input = document.querySelector(`[data-testid="${testId}"]`);
      if (!input || !input.id) {
        return "";
      }
      const label = document.querySelector(`label[for="${input.id}"]`);
      return label ? label.textContent.trim() : "";
    }""",
    {"testId": test_id},
  )
  if expected not in actual:
    raise AssertionError(f"Label for {test_id} should include {expected!r}, got {actual!r}")


async def _assert_role_visible(page: Page, role: str, name: str, message: str) -> None:
  if not await page.get_by_role(role, name=name).is_visible():
    raise AssertionError(message)


async def _active_test_id(page: Page) -> str | None:
  return await page.evaluate(
    """() => {
      const active = document.activeElement;
      return active ? active.getAttribute("data-testid") : null;
    }"""
  )


async def _capture_state(
  page: Page,
  recorder: FocusedRunRecorder,
  *,
  benchmark_state_id: str,
  focused_state_name: str,
  action_path: list[str],
  key_validated_selectors: list[str],
  parent_focused_state_name: str | None = None,
  transition_text: str | None = None,
  transition_trigger: dict[str, object] | None = None,
) -> None:
  await recorder.capture_page_state(
    page,
    FocusedStateSpec(
      benchmark_state_id=benchmark_state_id,
      focused_state_name=focused_state_name,
      action_path=action_path,
      key_validated_selectors=key_validated_selectors,
      active_test_id=await _active_test_id(page),
      parent_focused_state_name=parent_focused_state_name,
      transition_text=transition_text,
      transition_trigger=transition_trigger or {},
    ),
  )


async def _capture_click_trigger(page: Page, selector: str) -> dict[str, object]:
  return await capture_focused_transition_trigger(
    page.locator(selector),
    action_type="click",
    selector=selector,
  )


async def _assert_products_workflow_ready(page: Page) -> None:
  await _assert_visible(page, '[data-testid="route-products"]', "Products route should be loaded")
  await _assert_visible(page, '[data-testid="product-list"]', "Product list should be visible")
  await _assert_visible(
    page,
    '[data-testid="product-add-prod-desk-lamp"]',
    "Desk lamp add button should be available for acquisition",
  )


async def _assert_products_clean_baseline(page: Page) -> None:
  await _assert_text(page, "h1", "Products", "Products route should have a clear h1")
  await _assert_attribute(
    page,
    '[data-testid="product-image-prod-desk-lamp"]',
    "alt",
    "Desk lamp with adjustable brass shade",
    "Desk lamp image alt should describe the baseline product image",
  )
  await _assert_role_visible(
    page,
    "button",
    "Add Desk lamp",
    "Desk lamp add button should expose the visible action name",
  )


async def _assert_office_category_selected(page: Page) -> None:
  await _assert_attribute(
    page,
    OFFICE_CATEGORY_TAB_SELECTOR,
    "tabindex",
    "0",
    "Office supplies should be the roving-tabindex target",
  )
  await _assert_attribute(
    page,
    DESK_CATEGORY_TAB_SELECTOR,
    "tabindex",
    "-1",
    "Desk accessories should leave the roving tabindex",
  )
  office_classes = (await page.locator(OFFICE_CATEGORY_TAB_SELECTOR).get_attribute("class")) or ""
  desk_classes = (await page.locator(DESK_CATEGORY_TAB_SELECTOR).get_attribute("class")) or ""
  if "is-selected" not in office_classes.split():
    raise AssertionError("Office supplies should have selected styling")
  if "is-selected" in desk_classes.split():
    raise AssertionError("Desk accessories should not have selected styling")
  await _assert_visible(
    page,
    OFFICE_CATEGORY_PANEL_SELECTOR,
    "Office supplies panel should be visible",
  )
  if await page.locator(DESK_CATEGORY_PANEL_SELECTOR).is_visible():
    raise AssertionError("Desk accessories panel should be hidden")


async def _assert_products_language_state(
  page: Page,
  *,
  expected_root_lang: str,
  expected_heading: str,
  expected_markers: list[str],
  selected_language_test_id: str,
  expected_selected_language_pressed: str = "true",
) -> None:
  actual_lang = await page.evaluate("document.documentElement.lang")
  if actual_lang != expected_root_lang:
    raise AssertionError(
      f"Products root language should be {expected_root_lang!r}, got {actual_lang!r}"
    )
  await _assert_text(
    page,
    "h1",
    expected_heading,
    "Products language state should expose the expected h1",
  )
  route_text = ((await page.locator('[data-testid="route-products"]').text_content()) or "")
  for marker in expected_markers:
    if marker not in route_text:
      raise AssertionError(
        f"Products language state should include {marker!r}; got {route_text!r}"
      )
  await _assert_attribute(
    page,
    f'[data-testid="{selected_language_test_id}"]',
    "aria-pressed",
    expected_selected_language_pressed,
    "Selected Products language control should expose pressed state",
  )


async def _assert_cart_workflow_ready(page: Page) -> None:
  await _assert_visible(page, '[data-testid="route-cart"]', "Cart route should be loaded")
  await _assert_visible(page, '[data-testid="cart-list"]', "Cart list should be visible")
  await _assert_visible(
    page,
    '[data-testid="continue-to-address"]',
    "Continue-to-address control should be available for acquisition",
  )


async def _assert_cart_clean_baseline(page: Page) -> None:
  await _assert_text(page, "h1", "Cart", "Cart route should have a clear h1")
  await _assert_attribute(
    page,
    '[data-testid="cart-totals-region"]',
    "aria-label",
    "Order totals",
    "Cart totals region should have a baseline landmark name",
  )
  await _assert_text(
    page,
    '[data-testid="cart-quantity-prod-desk-lamp"]',
    "1",
    "Initial desk lamp quantity should be deterministic",
  )
  await _assert_text(
    page,
    '[data-testid="cart-summary-total"]',
    "$37.00",
    "Cart total should include deterministic shipping",
  )


async def _assert_spanish_cart_clean_baseline(page: Page) -> None:
  actual_lang = await page.evaluate("document.documentElement.lang")
  if actual_lang != "es":
    raise AssertionError(
      f"Spanish Cart workflow should retain root language 'es', got {actual_lang!r}"
    )
  await _assert_text(page, "h1", "Carrito", "Spanish Cart should have its localized h1")
  await _assert_attribute(
    page,
    '[data-testid="cart-totals-region"]',
    "aria-label",
    "Totales del pedido",
    "Spanish Cart totals should retain their localized landmark name",
  )
  await _assert_text(
    page,
    '[data-testid="cart-quantity-prod-desk-lamp"]',
    "1",
    "Spanish Cart should retain the deterministic initial quantity",
  )
  await _assert_text(
    page,
    '[data-testid="cart-summary-total"]',
    "$37.00",
    "Spanish Cart should retain the deterministic total",
  )


async def _assert_address_workflow_ready(page: Page) -> None:
  await _assert_visible(page, '[data-testid="route-address"]', "Address route should be loaded")
  await _assert_visible(page, '[data-testid="address-form"]', "Address form should be visible")
  for test_id in (
    "address-full-name",
    "address-email",
    "address-street",
    "address-city",
    "address-state",
    "address-postal-code",
    "continue-to-payment",
  ):
    await _assert_visible(
      page,
      f'[data-testid="{test_id}"]',
      f"{test_id} should be available for acquisition",
    )


async def _assert_address_clean_baseline(page: Page) -> None:
  await _assert_text(
    page,
    "h1",
    "Shipping address",
    "Address route should have a clear h1",
  )
  await _assert_label(page, test_id="address-full-name", expected="Full name")
  await _assert_label(page, test_id="address-email", expected="Email")
  await _assert_label(page, test_id="address-street", expected="Street address")
  await _assert_label(page, test_id="address-postal-code", expected="ZIP code")
  await _assert_attribute(
    page,
    '[data-testid="address-street"]',
    "autocomplete",
    "shipping address-line1",
    "Street field autocomplete should match its purpose",
  )
  await _assert_attribute(
    page,
    '[data-testid="address-postal-code"]',
    "autocomplete",
    "postal-code",
    "Postal-code field autocomplete should match its purpose",
  )


async def _assert_payment_workflow_ready(page: Page) -> None:
  await _assert_visible(page, '[data-testid="route-payment"]', "Payment route should be loaded")
  await _assert_visible(page, '[data-testid="payment-form"]', "Payment form should be visible")
  for test_id in (
    "payment-cardholder",
    "payment-card-number",
    "payment-expiry",
    "payment-security-code",
    "continue-to-review",
  ):
    await _assert_visible(
      page,
      f'[data-testid="{test_id}"]',
      f"{test_id} should be available for acquisition",
    )


async def _assert_payment_clean_baseline(page: Page) -> None:
  await _assert_text(page, "h1", "Payment", "Payment route should have a clear h1")
  await _assert_role_visible(
    page,
    "group",
    "Card details",
    "Payment fields should be grouped under a card details legend",
  )
  await _assert_label(page, test_id="payment-cardholder", expected="Cardholder name")
  await _assert_label(page, test_id="payment-card-number", expected="Card number")
  await _assert_label(page, test_id="payment-expiry", expected="Expiry")
  await _assert_label(page, test_id="payment-security-code", expected="Security code")
  await _assert_attribute(
    page,
    '[data-testid="payment-cardholder"]',
    "autocomplete",
    "cc-name",
    "Cardholder autocomplete should match its purpose",
  )
  await _assert_attribute(
    page,
    '[data-testid="payment-card-number"]',
    "autocomplete",
    "cc-number",
    "Card number autocomplete should match its purpose",
  )
  await _assert_attribute(
    page,
    '[data-testid="payment-expiry"]',
    "autocomplete",
    "cc-exp",
    "Expiry autocomplete should match its purpose",
  )
  await _assert_attribute(
    page,
    '[data-testid="payment-security-code"]',
    "autocomplete",
    "cc-csc",
    "Security code autocomplete should match its purpose",
  )
  await _assert_role_visible(
    page,
    "button",
    "Continue to review",
    "Payment submit button should expose its visible action name",
  )


async def _assert_review_workflow_ready(page: Page) -> None:
  await _assert_visible(page, '[data-testid="route-review"]', "Review route should be loaded")
  await _assert_visible(
    page,
    '[data-testid="review-shipping-summary"]',
    "Review should contain submitted shipping summary",
  )
  await _assert_visible(
    page,
    '[data-testid="review-payment-summary"]',
    "Review should contain submitted payment summary",
  )
  await _assert_visible(
    page,
    '[data-testid="review-order-summary"]',
    "Review should contain submitted order summary",
  )
  await _assert_visible(
    page,
    '[data-testid="review-place-order"]',
    "Place-order control should be available for acquisition",
  )


async def _assert_review_clean_baseline(page: Page) -> None:
  await _assert_text(page, "h1", "Review", "Review route should have a clear h1")
  await _assert_text_contains(
    page,
    '[data-testid="review-payment-card"]',
    "4242",
    "Review payment summary should expose a masked card ending",
  )
  await _assert_attribute(
    page,
    '[data-testid="review-product-image-prod-desk-lamp"]',
    "alt",
    "Desk lamp with adjustable brass shade",
    "Review product image alt should stay descriptive",
  )
  await _assert_role_visible(
    page,
    "button",
    "Place order",
    "Review route should expose the final order action by name",
  )


async def _assert_two_item_review_ready(page: Page) -> None:
  await _assert_text(
    page,
    '#review-item-header-prod-desk-lamp',
    "Desk lamp",
    "Two-item Review should retain the Desk lamp row",
  )
  await _assert_text(
    page,
    '#review-item-header-prod-notebook-set',
    "Notebook set",
    "Two-item Review should include the Notebook set row",
  )
  await _assert_text(
    page,
    '[data-testid="review-order-line-total-prod-desk-lamp"]',
    "$32.00",
    "Desk lamp line total should remain unchanged",
  )
  await _assert_text(
    page,
    '[data-testid="review-order-line-total-prod-notebook-set"]',
    "$18.00",
    "Notebook set line total should reflect one added item",
  )


async def _fill_values(page: Page, values: dict[str, str]) -> None:
  for test_id, value in values.items():
    await page.locator(f'[data-testid="{test_id}"]').fill(value)


async def _fill_values_except(
  page: Page,
  values: dict[str, str],
  *,
  skipped_test_id: str,
) -> None:
  for test_id, value in values.items():
    if test_id == skipped_test_id:
      continue
    await page.locator(f'[data-testid="{test_id}"]').fill(value)


async def _capture_invalid_address_submit(
  page: Page,
  recorder: FocusedRunRecorder,
  *,
  scenario: dict[str, object],
) -> None:
  empty_test_id = str(scenario["empty_test_id"])
  error_selector = str(scenario["error_selector"])
  transition_text = str(scenario["transition_text"])

  submit_trigger = await _capture_click_trigger(
    page,
    '[data-testid="continue-to-payment"]',
  )
  await page.locator('[data-testid="continue-to-payment"]').click()
  await _assert_visible(
    page,
    '[data-testid="route-address"]',
    "Invalid address submit should remain on the Address route",
  )
  await page.locator(error_selector).wait_for(state="visible")
  await _assert_attribute(
    page,
    f'[data-testid="{empty_test_id}"]',
    "aria-invalid",
    "true",
    "Invalid address target should expose aria-invalid",
  )
  await _assert_attribute(
    page,
    f'[data-testid="{empty_test_id}"]',
    "aria-describedby",
    error_selector.removeprefix("#"),
    "Invalid address target should keep its own error relationship",
  )
  await page.wait_for_function(
    """testId => document.activeElement?.getAttribute("data-testid") === testId""",
    arg=empty_test_id,
  )

  for test_id in VALID_ADDRESS_VALUES:
    if test_id == empty_test_id:
      continue
    await _assert_attribute(
      page,
      f'[data-testid="{test_id}"]',
      "aria-invalid",
      None,
      f"{test_id} should not be invalid in the focused invalid-address state",
    )

  await _capture_state(
    page,
    recorder,
    benchmark_state_id=str(scenario["benchmark_state_id"]),
    focused_state_name=str(scenario["focused_state_name"]),
    action_path=list(scenario["action_path"]),
    key_validated_selectors=[
      '[data-testid="address-form"]',
      f'[data-testid="{empty_test_id}"]',
      error_selector,
      '[data-testid="continue-to-payment"]',
    ],
    parent_focused_state_name="address",
    transition_text=transition_text,
    transition_trigger=submit_trigger,
  )

  changed_value = scenario.get("changed_value")
  if changed_value is None:
    return

  target_selector = f'[data-testid="{empty_test_id}"]'
  target = page.locator(target_selector)
  changed_value_trigger = await capture_focused_transition_trigger(
    target,
    action_type="fill",
    selector=target_selector,
  )
  await target.fill(str(changed_value))
  await page.locator(error_selector).wait_for(state="visible")
  await _assert_visible(
    page,
    '[data-testid="route-address"]',
    "Changed invalid address value should remain on the Address route",
  )
  await _assert_text(
    page,
    error_selector,
    str(scenario["changed_error_text"]),
    "Changed invalid address value should expose the configured error text",
  )
  await _assert_attribute(
    page,
    target_selector,
    "aria-invalid",
    "true",
    "Changed invalid address target should expose aria-invalid",
  )
  await _assert_attribute(
    page,
    target_selector,
    "aria-describedby",
    error_selector.removeprefix("#"),
    "Changed invalid address target should keep its own error relationship",
  )
  native_validity = await target.evaluate(
    """node => ({
      valid: node.validity.valid,
      value_missing: node.validity.valueMissing,
      type_mismatch: node.validity.typeMismatch,
      pattern_mismatch: node.validity.patternMismatch,
      too_long: node.validity.tooLong,
      too_short: node.validity.tooShort,
      range_underflow: node.validity.rangeUnderflow,
      range_overflow: node.validity.rangeOverflow,
      step_mismatch: node.validity.stepMismatch,
      bad_input: node.validity.badInput,
      custom_error: node.validity.customError,
    })"""
  )
  if native_validity != scenario["changed_native_validity"]:
    raise AssertionError(
      "Changed invalid address target should expose the expected native validity: "
      f"expected {scenario['changed_native_validity']!r}, got {native_validity!r}"
    )

  for test_id in VALID_ADDRESS_VALUES:
    if test_id == empty_test_id:
      continue
    await _assert_attribute(
      page,
      f'[data-testid="{test_id}"]',
      "aria-invalid",
      None,
      f"{test_id} should remain valid after changing the focused invalid value",
    )

  await _capture_state(
    page,
    recorder,
    benchmark_state_id=str(scenario["changed_benchmark_state_id"]),
    focused_state_name=str(scenario["changed_focused_state_name"]),
    action_path=list(scenario["changed_action_path"]),
    key_validated_selectors=[
      '[data-testid="address-form"]',
      target_selector,
      error_selector,
      '[data-testid="continue-to-payment"]',
    ],
    parent_focused_state_name=str(scenario["focused_state_name"]),
    transition_text=str(scenario["changed_transition_text"]),
    transition_trigger=changed_value_trigger,
  )


async def _capture_invalid_payment_submit(
  page: Page,
  recorder: FocusedRunRecorder,
  *,
  scenario: dict[str, object],
) -> None:
  empty_test_id = str(scenario["empty_test_id"])
  error_selector = str(scenario["error_selector"])
  transition_text = str(scenario["transition_text"])

  submit_trigger = await _capture_click_trigger(
    page,
    '[data-testid="continue-to-review"]',
  )
  await page.locator('[data-testid="continue-to-review"]').click()
  await _assert_visible(
    page,
    '[data-testid="route-payment"]',
    "Invalid payment submit should remain on the Payment route",
  )
  await page.locator(error_selector).wait_for(state="visible")
  await _assert_attribute(
    page,
    f'[data-testid="{empty_test_id}"]',
    "aria-invalid",
    "true",
    "Invalid payment target should expose aria-invalid",
  )
  await _assert_attribute(
    page,
    f'[data-testid="{empty_test_id}"]',
    "aria-describedby",
    error_selector.removeprefix("#"),
    "Invalid payment target should keep its own error relationship",
  )
  await page.wait_for_function(
    """testId => document.activeElement?.getAttribute("data-testid") === testId""",
    arg=empty_test_id,
  )

  for test_id in VALID_PAYMENT_VALUES:
    if test_id == empty_test_id:
      continue
    await _assert_attribute(
      page,
      f'[data-testid="{test_id}"]',
      "aria-invalid",
      None,
      f"{test_id} should not be invalid in the focused invalid-payment state",
    )

  await _capture_state(
    page,
    recorder,
    benchmark_state_id=str(scenario["benchmark_state_id"]),
    focused_state_name=str(scenario["focused_state_name"]),
    action_path=list(scenario["action_path"]),
    key_validated_selectors=[
      '[data-testid="payment-form"]',
      f'[data-testid="{empty_test_id}"]',
      error_selector,
      '[data-testid="continue-to-review"]',
    ],
    parent_focused_state_name="payment",
    transition_text=transition_text,
    transition_trigger=submit_trigger,
  )

  changed_value = scenario.get("changed_value")
  if changed_value is None:
    return

  target_selector = f'[data-testid="{empty_test_id}"]'
  target = page.locator(target_selector)
  changed_value_trigger = await capture_focused_transition_trigger(
    target,
    action_type="fill",
    selector=target_selector,
  )
  await target.fill(str(changed_value))
  await page.locator(error_selector).wait_for(state="visible")
  await _assert_visible(
    page,
    '[data-testid="route-payment"]',
    "Changed invalid payment value should remain on the Payment route",
  )
  await _assert_text(
    page,
    error_selector,
    str(scenario["changed_error_text"]),
    "Changed invalid payment value should expose the configured error text",
  )
  await _assert_attribute(
    page,
    target_selector,
    "aria-invalid",
    "true",
    "Changed invalid payment target should expose aria-invalid",
  )
  await _assert_attribute(
    page,
    target_selector,
    "aria-describedby",
    error_selector.removeprefix("#"),
    "Changed invalid payment target should keep its own error relationship",
  )
  native_validity = await target.evaluate(
    """node => ({
      valid: node.validity.valid,
      value_missing: node.validity.valueMissing,
      type_mismatch: node.validity.typeMismatch,
      pattern_mismatch: node.validity.patternMismatch,
      too_long: node.validity.tooLong,
      too_short: node.validity.tooShort,
      range_underflow: node.validity.rangeUnderflow,
      range_overflow: node.validity.rangeOverflow,
      step_mismatch: node.validity.stepMismatch,
      bad_input: node.validity.badInput,
      custom_error: node.validity.customError,
    })"""
  )
  if native_validity != scenario["changed_native_validity"]:
    raise AssertionError(
      "Changed invalid payment target should expose the expected native validity: "
      f"expected {scenario['changed_native_validity']!r}, got {native_validity!r}"
    )

  for test_id in VALID_PAYMENT_VALUES:
    if test_id == empty_test_id:
      continue
    await _assert_attribute(
      page,
      f'[data-testid="{test_id}"]',
      "aria-invalid",
      None,
      f"{test_id} should remain valid after changing the focused invalid value",
    )

  await _capture_state(
    page,
    recorder,
    benchmark_state_id=str(scenario["changed_benchmark_state_id"]),
    focused_state_name=str(scenario["changed_focused_state_name"]),
    action_path=list(scenario["changed_action_path"]),
    key_validated_selectors=[
      '[data-testid="payment-form"]',
      target_selector,
      error_selector,
      '[data-testid="continue-to-review"]',
    ],
    parent_focused_state_name=str(scenario["focused_state_name"]),
    transition_text=str(scenario["changed_transition_text"]),
    transition_trigger=changed_value_trigger,
  )


async def _capture_controlled_support_destination(
  page: Page,
  recorder: FocusedRunRecorder,
  *,
  base_url: str,
  profile: str | None,
  workflow: CheckoutInteractionWorkflow | None = None,
) -> None:
  capture_spec = _controlled_support_capture_spec(profile, workflow)
  link_selector = capture_spec["link_selector"]
  source_url = capture_spec["source_url"]
  destination_url = capture_spec["destination_url"]
  destination_title = capture_spec["destination_title"]
  await page.goto(f"{base_url}/products", wait_until="networkidle")
  await _assert_products_workflow_ready(page)
  await _assert_attribute(
    page,
    link_selector,
    "href",
    source_url,
    "Controlled support link should point at the fixed support origin",
  )

  support_trigger = await _capture_click_trigger(
    page,
    link_selector,
  )
  await page.locator(link_selector).click()
  await page.wait_for_url(destination_url)
  await page.wait_for_load_state("networkidle")

  actual_title = await page.title()
  if actual_title != destination_title:
    raise AssertionError(
      "Controlled support destination title should be "
      f"{destination_title!r}, got {actual_title!r}"
    )
  await _assert_text(
    page,
    "h1",
    destination_title,
    "Controlled support destination should expose the expected h1",
  )

  await _capture_state(
    page,
    recorder,
    benchmark_state_id=CONTROLLED_SUPPORT_DESTINATION_BENCHMARK_STATE_ID,
    focused_state_name=CONTROLLED_SUPPORT_DESTINATION_FOCUSED_STATE,
    action_path=["Products", "Controlled support destination"],
    key_validated_selectors=["main", "h1"],
    parent_focused_state_name="products",
    transition_text="Open controlled support destination",
    transition_trigger=support_trigger,
  )


async def _capture_delivery_estimate_wrong_result(
  page: Page,
  recorder: FocusedRunRecorder,
) -> None:
  await _assert_visible(
    page,
    DELIVERY_ESTIMATE_TRIGGER_SELECTOR,
    "Delivery estimate trigger should be available for focused acquisition",
  )
  await _assert_attribute(
    page,
    DELIVERY_ESTIMATE_TRIGGER_SELECTOR,
    "aria-expanded",
    "false",
    "Delivery estimate should start collapsed before wrong-result activation",
  )
  await _assert_attribute(
    page,
    DELIVERY_ESTIMATE_TRIGGER_SELECTOR,
    "aria-controls",
    "delivery-estimate-panel",
    "Delivery estimate trigger should keep its stable control relationship",
  )
  delivery_estimate_trigger = await _capture_click_trigger(
    page,
    DELIVERY_ESTIMATE_TRIGGER_SELECTOR,
  )
  await page.locator(DELIVERY_ESTIMATE_TRIGGER_SELECTOR).click()
  await _assert_visible(
    page,
    '[data-testid="shipping-information-dialog"]',
    "Delivery estimate activation should open the Shipping information dialog for co-sem-089",
  )
  await _assert_attribute(
    page,
    '[data-testid="shipping-information-dialog"]',
    "role",
    "dialog",
    "Shipping information dialog role should remain valid",
  )
  await _assert_attribute(
    page,
    '[data-testid="shipping-information-dialog"]',
    "aria-modal",
    "true",
    "Shipping information dialog modal semantics should remain valid",
  )
  await _assert_text(
    page,
    "#shipping-information-title",
    "Shipping information",
    "Wrong-result destination should be the real Shipping information dialog",
  )

  await _capture_state(
    page,
    recorder,
    benchmark_state_id=DELIVERY_ESTIMATE_WRONG_RESULT_BENCHMARK_STATE_ID,
    focused_state_name=DELIVERY_ESTIMATE_WRONG_RESULT_FOCUSED_STATE,
    action_path=["Products", "Cart", "Delivery estimate"],
    key_validated_selectors=[
      '[data-testid="cart-list"]',
      DELIVERY_ESTIMATE_TRIGGER_SELECTOR,
      '[data-testid="shipping-information-dialog"]',
      "#shipping-information-title",
    ],
    parent_focused_state_name="cart",
    transition_text="Activate Delivery estimate",
    transition_trigger=delivery_estimate_trigger,
  )

  await page.locator('[data-testid="shipping-information-close"]').click()
  await page.locator('[data-testid="shipping-information-dialog"]').wait_for(state="detached")


async def _capture_cart_quantity_result(
  page: Page,
  recorder: FocusedRunRecorder,
  *,
  trigger_selector: str,
  action_path: list[str],
  expected_result: tuple[str, str] | None = None,
) -> None:
  await _assert_text(
    page,
    DESK_LAMP_CART_QUANTITY_SELECTOR,
    "1",
    "Desk lamp should start at quantity one before quantity-result capture",
  )
  await _assert_text(
    page,
    NOTEBOOK_SET_CART_QUANTITY_SELECTOR,
    "1",
    "Notebook set should start at quantity one before quantity-result capture",
  )
  await _assert_visible(
    page,
    trigger_selector,
    "Configured Cart quantity trigger should be visible",
  )
  quantity_trigger = await _capture_click_trigger(page, trigger_selector)
  trigger_name = str(quantity_trigger.get("accessible_name") or "quantity control")

  await page.locator(trigger_selector).click()
  await _assert_cart_workflow_ready(page)
  await _assert_text(page, "h1", "Cart", "Quantity result should remain on Cart")
  actual_title = await page.title()
  if actual_title != "Cart | Brightlane Checkout":
    raise AssertionError(
      "Cart quantity result title should remain "
      f"'Cart | Brightlane Checkout', got {actual_title!r}"
    )
  if expected_result is not None:
    expected_desk_lamp, expected_notebook_set = expected_result
    await _assert_text(
      page,
      DESK_LAMP_CART_QUANTITY_SELECTOR,
      expected_desk_lamp,
      "Desk lamp quantity should match the configured post-interaction result",
    )
    await _assert_text(
      page,
      NOTEBOOK_SET_CART_QUANTITY_SELECTOR,
      expected_notebook_set,
      "Notebook set quantity should match the configured post-interaction result",
    )

  await _capture_state(
    page,
    recorder,
    benchmark_state_id=CART_QUANTITY_RESULT_BENCHMARK_STATE_ID,
    focused_state_name=CART_QUANTITY_RESULT_FOCUSED_STATE,
    action_path=[*action_path, trigger_name],
    key_validated_selectors=[
      trigger_selector,
      DESK_LAMP_CART_QUANTITY_SELECTOR,
      NOTEBOOK_SET_CART_QUANTITY_SELECTOR,
    ],
    parent_focused_state_name="cart",
    transition_text=f"Activate {trigger_name}",
    transition_trigger=quantity_trigger,
  )


async def _capture_delivery_estimate_expanded(
  page: Page,
  recorder: FocusedRunRecorder,
) -> None:
  await _assert_visible(
    page,
    DELIVERY_ESTIMATE_TRIGGER_SELECTOR,
    "Delivery estimate trigger should be available for focused acquisition",
  )
  if await page.locator(DELIVERY_ESTIMATE_PANEL_SELECTOR).is_visible():
    raise AssertionError("Delivery estimate panel should start collapsed")

  delivery_estimate_trigger = await _capture_click_trigger(
    page,
    DELIVERY_ESTIMATE_TRIGGER_SELECTOR,
  )
  await page.locator(DELIVERY_ESTIMATE_TRIGGER_SELECTOR).click()
  await _assert_visible(
    page,
    DELIVERY_ESTIMATE_PANEL_SELECTOR,
    "Delivery estimate panel should be visible after activation",
  )
  await _assert_text(
    page,
    DELIVERY_ESTIMATE_PANEL_SELECTOR,
    "Standard delivery usually arrives in 3-5 business days after dispatch.",
    "Expanded Delivery estimate panel should keep its normal content",
  )

  await _capture_state(
    page,
    recorder,
    benchmark_state_id=DELIVERY_ESTIMATE_EXPANDED_BENCHMARK_STATE_ID,
    focused_state_name=DELIVERY_ESTIMATE_EXPANDED_FOCUSED_STATE,
    action_path=["Products", "Cart", "Delivery estimate"],
    key_validated_selectors=[
      '[data-testid="cart-list"]',
      DELIVERY_ESTIMATE_TRIGGER_SELECTOR,
      DELIVERY_ESTIMATE_PANEL_SELECTOR,
    ],
    parent_focused_state_name="cart",
    transition_text="Activate Delivery estimate",
    transition_trigger=delivery_estimate_trigger,
  )


async def _capture_gift_receipt_enabled(
  page: Page,
  recorder: FocusedRunRecorder,
) -> None:
  await _assert_visible(
    page,
    GIFT_RECEIPT_SWITCH_SELECTOR,
    "Gift receipt switch should be available for focused acquisition",
  )
  initial_classes = (
    await page.locator(GIFT_RECEIPT_SWITCH_SELECTOR).get_attribute("class")
  ) or ""
  if "is-on" in initial_classes.split():
    raise AssertionError("Gift receipt should start functionally off")
  if await page.locator(GIFT_RECEIPT_NOTE_SELECTOR).count() != 0:
    raise AssertionError("Gift receipt enabled helper should start absent")

  gift_receipt_trigger = await _capture_click_trigger(
    page,
    GIFT_RECEIPT_SWITCH_SELECTOR,
  )
  await page.locator(GIFT_RECEIPT_SWITCH_SELECTOR).click()

  enabled_classes = (
    await page.locator(GIFT_RECEIPT_SWITCH_SELECTOR).get_attribute("class")
  ) or ""
  if "is-on" not in enabled_classes.split():
    raise AssertionError("Gift receipt should have enabled styling after activation")
  await _assert_visible(
    page,
    GIFT_RECEIPT_NOTE_SELECTOR,
    "Gift receipt enabled helper should be visible after activation",
  )
  await _assert_text(
    page,
    GIFT_RECEIPT_NOTE_SELECTOR,
    "A gift receipt will be included.",
    "Gift receipt enabled helper should keep its normal content",
  )

  await _capture_state(
    page,
    recorder,
    benchmark_state_id=GIFT_RECEIPT_ENABLED_BENCHMARK_STATE_ID,
    focused_state_name=GIFT_RECEIPT_ENABLED_FOCUSED_STATE,
    action_path=["Products", "Cart", "Gift receipt"],
    key_validated_selectors=[
      '[data-testid="cart-list"]',
      GIFT_RECEIPT_SWITCH_SELECTOR,
      GIFT_RECEIPT_NOTE_SELECTOR,
    ],
    parent_focused_state_name="cart",
    transition_text="Activate Gift receipt",
    transition_trigger=gift_receipt_trigger,
  )


async def _capture_save_cart_active(
  page: Page,
  recorder: FocusedRunRecorder,
) -> None:
  await _assert_visible(
    page,
    SAVE_CART_TOGGLE_SELECTOR,
    "Save cart toggle should be available for focused acquisition",
  )
  initial_classes = (
    await page.locator(SAVE_CART_TOGGLE_SELECTOR).get_attribute("class")
  ) or ""
  if "is-saved" in initial_classes.split():
    raise AssertionError("Save cart should start functionally unsaved")
  if await page.locator(SAVE_CART_NOTE_SELECTOR).count() != 0:
    raise AssertionError("Saved-cart helper should start absent")

  save_cart_trigger = await _capture_click_trigger(
    page,
    SAVE_CART_TOGGLE_SELECTOR,
  )
  await page.locator(SAVE_CART_TOGGLE_SELECTOR).click()

  saved_classes = (
    await page.locator(SAVE_CART_TOGGLE_SELECTOR).get_attribute("class")
  ) or ""
  if "is-saved" not in saved_classes.split():
    raise AssertionError("Save cart should have active styling after activation")
  await _assert_visible(
    page,
    SAVE_CART_NOTE_SELECTOR,
    "Saved-cart helper should be visible after activation",
  )
  await _assert_text(
    page,
    SAVE_CART_NOTE_SELECTOR,
    "Cart saved for later.",
    "Saved-cart helper should keep its normal content",
  )

  await _capture_state(
    page,
    recorder,
    benchmark_state_id=SAVE_CART_ACTIVE_BENCHMARK_STATE_ID,
    focused_state_name=SAVE_CART_ACTIVE_FOCUSED_STATE,
    action_path=["Products", "Cart", "Save cart"],
    key_validated_selectors=[
      '[data-testid="cart-list"]',
      SAVE_CART_TOGGLE_SELECTOR,
      SAVE_CART_NOTE_SELECTOR,
    ],
    parent_focused_state_name="cart",
    transition_text="Activate Save cart",
    transition_trigger=save_cart_trigger,
  )


async def _capture_shipping_information_dialog(
  page: Page,
  recorder: FocusedRunRecorder,
  *,
  expected_body_lang: str | None = "en",
) -> None:
  if await page.evaluate("document.documentElement.lang") != "es":
    raise AssertionError("Shipping information dialog capture requires Spanish root lang es")
  await _assert_text(
    page,
    SHIPPING_INFORMATION_TRIGGER_SELECTOR,
    "Información de envío",
    "Shipping information trigger should remain localized in Spanish",
  )

  shipping_information_trigger = await _capture_click_trigger(
    page,
    SHIPPING_INFORMATION_TRIGGER_SELECTOR,
  )
  await page.locator(SHIPPING_INFORMATION_TRIGGER_SELECTOR).click()

  await _assert_visible(
    page,
    SHIPPING_INFORMATION_DIALOG_SELECTOR,
    "Shipping information dialog should be visible after activation",
  )
  await _assert_attribute(
    page,
    SHIPPING_INFORMATION_DIALOG_SELECTOR,
    "role",
    "dialog",
    "Shipping information dialog should retain its dialog role",
  )
  await _assert_attribute(
    page,
    SHIPPING_INFORMATION_DIALOG_SELECTOR,
    "aria-modal",
    "true",
    "Shipping information dialog should retain modal semantics",
  )
  await _assert_attribute(
    page,
    SHIPPING_INFORMATION_DIALOG_SELECTOR,
    "aria-labelledby",
    "shipping-information-title",
    "Shipping information dialog should retain its title relationship",
  )
  await _assert_role_visible(
    page,
    "dialog",
    "Información de envío",
    "Shipping information dialog should retain its Spanish accessible name",
  )
  await _assert_text(
    page,
    "#shipping-information-title",
    "Información de envío",
    "Shipping information dialog should retain its Spanish title",
  )
  await _assert_text(
    page,
    SHIPPING_INFORMATION_BODY_SELECTOR,
    (
      "El envío estándar se calcula durante la compra. Los detalles de entrega "
      "se confirman después de ingresar la dirección de envío."
    ),
    "Shipping information dialog should retain its Spanish body copy",
  )
  await _assert_attribute(
    page,
    SHIPPING_INFORMATION_BODY_SELECTOR,
    "lang",
    expected_body_lang,
    (
      "Shipping information body should expose the expected local language declaration"
    ),
  )
  if await page.evaluate("document.documentElement.lang") != "es":
    raise AssertionError("Shipping information body override must not change root lang es")

  await _capture_state(
    page,
    recorder,
    benchmark_state_id=SHIPPING_INFORMATION_DIALOG_BENCHMARK_STATE_ID,
    focused_state_name=SHIPPING_INFORMATION_DIALOG_FOCUSED_STATE,
    action_path=["Products", "Spanish language", "Cart", "Shipping information"],
    key_validated_selectors=[
      SHIPPING_INFORMATION_TRIGGER_SELECTOR,
      SHIPPING_INFORMATION_DIALOG_SELECTOR,
      "#shipping-information-title",
      SHIPPING_INFORMATION_BODY_SELECTOR,
    ],
    parent_focused_state_name="cart",
    transition_text="Open Shipping information",
    transition_trigger=shipping_information_trigger,
  )

  await page.locator('[data-testid="shipping-information-close"]').click()
  await page.locator(SHIPPING_INFORMATION_DIALOG_SELECTOR).wait_for(state="detached")


async def _capture_empty_cart(
  page: Page,
  recorder: FocusedRunRecorder,
  *,
  restore_for_checkout: bool = True,
) -> None:
  empty_cart_trigger = await _capture_click_trigger(
    page,
    EMPTY_CART_DECREMENT_SELECTOR,
  )
  await page.locator(EMPTY_CART_DECREMENT_SELECTOR).click()
  await page.locator(EMPTY_CART_HEADING_SELECTOR).wait_for(state="visible")

  if await page.locator('[data-testid^="cart-item-"]').count() != 0:
    raise AssertionError("Empty Cart capture should contain zero cart items")
  await _assert_visible(
    page,
    '[data-testid="empty-cart-continue"]',
    "Empty Cart should offer a return to Products",
  )
  await _assert_text_contains(
    page,
    '[data-testid="route-cart"]',
    "Add a product before continuing checkout.",
    "Empty Cart should retain its explanatory content",
  )

  await _capture_state(
    page,
    recorder,
    benchmark_state_id=EMPTY_CART_BENCHMARK_STATE_ID,
    focused_state_name=EMPTY_CART_FOCUSED_STATE,
    action_path=["Products", "Cart", "Decrease Desk lamp quantity"],
    key_validated_selectors=[
      '[data-testid="route-cart"]',
      EMPTY_CART_HEADING_SELECTOR,
      '[data-testid="empty-cart-continue"]',
    ],
    parent_focused_state_name="cart",
    transition_text="Decrease Desk lamp quantity to zero",
    transition_trigger=empty_cart_trigger,
  )

  if not restore_for_checkout:
    return

  await page.locator('[data-testid="empty-cart-continue"]').click()
  await page.wait_for_url("**/products")
  await page.locator('[data-testid="product-add-prod-desk-lamp"]').click()
  await _assert_text(
    page,
    '[data-testid="cart-summary-count"]',
    "1 item",
    "Desk lamp should be restored before the remaining checkout workflow",
  )
  await page.locator('[data-testid="nav-cart"]').click()
  await page.wait_for_url("**/cart")
  await _assert_cart_workflow_ready(page)


async def _prepare_checkout_reference_source(
  page: Page,
  *,
  base_url: str,
  target_state: str,
) -> tuple[str, ...]:
  actions = CHECKOUT_REFERENCE_SOURCE_ACTIONS.get(target_state)
  if actions is None:
    supported = ", ".join(sorted(CHECKOUT_REFERENCE_SOURCE_ACTIONS))
    raise ValueError(
      f"unsupported Checkout clean-reference source state {target_state!r}; "
      f"expected one of: {supported}"
    )

  await page.goto(f"{base_url}/products", wait_until="networkidle")
  await _assert_products_workflow_ready(page)
  await _assert_products_clean_baseline(page)
  if target_state == "products":
    return actions

  if target_state == "cart-two-items":
    await page.locator(NOTEBOOK_SET_ADD_SELECTOR).click()
    await _assert_text(
      page,
      NOTEBOOK_SET_QUANTITY_SELECTOR,
      "In cart: 1 item",
      "Notebook set should be added exactly once for the reference source",
    )

  await page.locator('[data-testid="nav-cart"]').click()
  await page.wait_for_url("**/cart")
  await _assert_cart_workflow_ready(page)
  if target_state == "cart":
    await _assert_cart_clean_baseline(page)
    return actions
  if target_state == "cart-two-items":
    await _assert_text(
      page,
      DESK_LAMP_CART_QUANTITY_SELECTOR,
      "1",
      "Desk lamp quantity should be one at the two-item reference source",
    )
    await _assert_text(
      page,
      NOTEBOOK_SET_CART_QUANTITY_SELECTOR,
      "1",
      "Notebook set quantity should be one at the two-item reference source",
    )
    return actions

  await _assert_cart_clean_baseline(page)
  await page.locator('[data-testid="continue-to-address"]').click()
  await page.wait_for_url("**/checkout/address")
  await _assert_address_workflow_ready(page)
  await _assert_address_clean_baseline(page)
  await _fill_values(page, VALID_ADDRESS_VALUES)
  for test_id, expected in VALID_ADDRESS_VALUES.items():
    actual = await page.locator(f'[data-testid="{test_id}"]').input_value()
    if actual != expected:
      raise AssertionError(
        f"Checkout clean-reference source field {test_id!r} is {actual!r}, "
        f"expected {expected!r}"
      )
  return actions


@asynccontextmanager
async def open_checkout_run(
  browser: Any,
  *,
  base_url: str,
  profile: str,
  target_state: str,
  initial_state: dict[str, Any] | None = None,
  application_source: CheckoutApplicationSource | None = None,
  controlled_support_origin: str | None = None,
) -> AsyncIterator[CheckoutCleanReferenceRun]:
  """Open a verified clean Checkout source state for graph-reference capture."""
  if profile != CLEAN_PROFILE:
    raise ValueError(
      f"Checkout clean-reference capture requires profile {CLEAN_PROFILE!r}; "
      f"got {profile!r}"
    )
  if initial_state is not None:
    raise ValueError("Checkout clean-reference capture does not permit initialized state")
  if target_state not in CHECKOUT_REFERENCE_SOURCE_ACTIONS:
    supported = ", ".join(sorted(CHECKOUT_REFERENCE_SOURCE_ACTIONS))
    raise ValueError(
      f"unsupported Checkout clean-reference source state {target_state!r}; "
      f"expected one of: {supported}"
    )
  if controlled_support_origin not in {None, CONTROLLED_SUPPORT_ORIGIN}:
    raise ValueError(
      "Checkout clean-reference capture only permits the controlled local support origin"
    )
  source = application_source or _resolve_application_source(
    None,
    workflow_requested=True,
  )
  if not source.frozen_source_verified:
    raise RuntimeError(
      "Checkout clean-reference capture requires a verified frozen application source"
    )

  context = await browser.new_context(viewport=VIEWPORT)
  await context.add_init_script(_profile_init_script(profile))
  if controlled_support_origin is not None:
    await context.add_init_script(
      f"window[{json.dumps(CHECKOUT_SUPPORT_ORIGIN_GLOBAL)}] = "
      f"{json.dumps(controlled_support_origin)};"
    )
  page = await context.new_page()
  try:
    actions = await _prepare_checkout_reference_source(
      page,
      base_url=base_url,
      target_state=target_state,
    )
    observed_profile = await page.evaluate(
      f"window[{json.dumps(CHECKOUT_PROFILE_GLOBAL)}]"
    )
    if observed_profile != CLEAN_PROFILE:
      raise AssertionError(
        f"Checkout page profile is {observed_profile!r}, expected {CLEAN_PROFILE!r}"
      )
    yield CheckoutCleanReferenceRun(
      page=page,
      context=context,
      profile=profile,
      target_state=target_state,
      reached_route=page.url.removeprefix(base_url) or "/",
      executed_actions=actions,
      source_and_tooling=_targeted_workflow_provenance(source),
      controlled_support_origin=controlled_support_origin,
      verified_preview_origin=base_url,
    )
  finally:
    await context.close()
    _assert_application_source_unchanged(source)


async def _run_capture(
  *,
  base_url: str,
  run_dir: Path,
  profile: str | None,
  workflow_id: str | None = None,
  application_source: CheckoutApplicationSource | None = None,
  capture_controlled_support_destination: bool = False,
  cart_quantity_result_trigger_selector: str | None = None,
) -> dict[str, object]:
  workflow = _resolve_interaction_workflow(profile, workflow_id)
  if workflow and (
    application_source is None
    or not application_source.frozen_source_verified
  ):
    raise RuntimeError(
      "targeted Checkout acquisition requires a verified application source "
      "before browser startup"
    )
  capture_controlled_support_destination = (
    capture_controlled_support_destination
    or bool(workflow and workflow.controlled_support_destination)
  )
  (
    quantity_result_trigger_selector,
    quantity_result_expected_result,
  ) = _resolve_cart_quantity_result_capture(
    profile,
    workflow,
    cart_quantity_result_trigger_selector,
  )
  async with async_playwright() as playwright:
    browser = await playwright.chromium.launch()
    context = await browser.new_context(viewport=VIEWPORT)
    should_assert_clean_baseline = _is_clean_profile(profile)
    if profile:
      await context.add_init_script(_profile_init_script(profile))
    if capture_controlled_support_destination:
      await context.add_init_script(
        f"window[{json.dumps(CHECKOUT_SUPPORT_ORIGIN_GLOBAL)}] = "
        f"{json.dumps(CONTROLLED_SUPPORT_ORIGIN)};"
      )
    page = await context.new_page()

    recorder = FocusedRunRecorder(
      run_dir=run_dir,
      app_name="checkout-flow",
      benchmark_name="controlled-local-spas-checkout-flow",
      source_script=str(Path(__file__).relative_to(REPO_ROOT)),
    )

    await page.goto(f"{base_url}/products", wait_until="networkidle")
    await _assert_products_workflow_ready(page)
    if should_assert_clean_baseline:
      await _assert_products_clean_baseline(page)
    await _capture_state(
      page,
      recorder,
      benchmark_state_id="CO-S001",
      focused_state_name="products",
      action_path=["Products"],
      key_validated_selectors=[
        '[data-testid="product-list"]',
        '[data-testid="product-image-prod-desk-lamp"]',
        '[data-testid="product-add-prod-desk-lamp"]',
      ],
    )

    if workflow and workflow.controlled_support_destination:
      await _capture_controlled_support_destination(
        page,
        recorder,
        base_url=base_url,
        profile=profile,
        workflow=workflow,
      )
      await browser.close()
      return _write_capture_artifacts(
        recorder,
        profile=profile,
        workflow=workflow,
        application_source=application_source,
      )

    cart_parent_state = "products"
    cart_action_path = ["Products", "Cart"]
    checkout_action_path = ["Products", "Cart"]
    if _requires_office_category_capture(profile) or bool(
      workflow and workflow.office_category
    ):
      activate_office_trigger = await _capture_click_trigger(
        page,
        OFFICE_CATEGORY_TAB_SELECTOR,
      )
      await page.locator(OFFICE_CATEGORY_TAB_SELECTOR).click()
      await _assert_office_category_selected(page)
      await _capture_state(
        page,
        recorder,
        benchmark_state_id=OFFICE_CATEGORY_BENCHMARK_STATE_ID,
        focused_state_name=OFFICE_CATEGORY_FOCUSED_STATE,
        action_path=["Products", "Office supplies"],
        key_validated_selectors=[
          DESK_CATEGORY_TAB_SELECTOR,
          OFFICE_CATEGORY_TAB_SELECTOR,
          OFFICE_CATEGORY_PANEL_SELECTOR,
        ],
        parent_focused_state_name="products",
        transition_text="Activate Office supplies",
        transition_trigger=activate_office_trigger,
      )
      cart_parent_state = OFFICE_CATEGORY_FOCUSED_STATE
      cart_action_path = ["Products", "Office supplies", "Cart"]
      if _workflow_targets(workflow, OFFICE_CATEGORY_BENCHMARK_STATE_ID):
        await browser.close()
        return _write_capture_artifacts(
          recorder,
          profile=profile,
          workflow=workflow,
          application_source=application_source,
        )

    if _is_language_switch_profile(profile) or bool(
      workflow and workflow.language_switch
    ):
      expected_spanish_root_lang = (
        "es"
        if workflow
        else LANGUAGE_SWITCH_SPANISH_ROOT_LANG_BY_PROFILE[profile]
      )
      await _assert_products_language_state(
        page,
        expected_root_lang="en",
        expected_heading="Products",
        expected_markers=[
          "Browse featured products and update the cart summary.",
          "Desk accessories",
          "Add Desk lamp",
        ],
        selected_language_test_id="products-language-en",
      )
      choose_spanish_trigger = await _capture_click_trigger(
        page,
        '[data-testid="products-language-es"]',
      )
      await page.locator('[data-testid="products-language-es"]').click()
      await _assert_products_language_state(
        page,
        expected_root_lang=expected_spanish_root_lang,
        expected_heading="Productos",
        expected_markers=[
          "Explora productos destacados y actualiza el resumen del carrito.",
          "Accesorios de escritorio",
          "Agregar Lámpara de escritorio",
        ],
        selected_language_test_id="products-language-es",
        expected_selected_language_pressed=(
          "true"
          if workflow
          else LANGUAGE_SWITCH_SPANISH_ARIA_PRESSED_BY_PROFILE.get(profile, "true")
        ),
      )
      await _capture_state(
        page,
        recorder,
        benchmark_state_id="CO-S007",
        focused_state_name="products_spanish",
        action_path=["Products", "Spanish language"],
        key_validated_selectors=[
          '[data-testid="products-language-switcher"]',
          '[data-testid="products-language-es"]',
          '[data-testid="product-list"]',
        ],
        parent_focused_state_name="products",
        transition_text="Choose Spanish products language",
        transition_trigger=choose_spanish_trigger,
      )
      cart_parent_state = "products_spanish"
      cart_action_path = ["Products", "Spanish language", "Cart"]
      if _workflow_targets(workflow, "CO-S007"):
        await browser.close()
        return _write_capture_artifacts(
          recorder,
          profile=profile,
          workflow=workflow,
          application_source=application_source,
        )

      if _requires_language_switch_back_capture(profile) or bool(
        workflow and workflow.language_switch_back
      ):
        choose_english_trigger = await _capture_click_trigger(
          page,
          '[data-testid="products-language-en"]',
        )
        await page.locator('[data-testid="products-language-en"]').click()
        await _assert_products_language_state(
          page,
          expected_root_lang="en" if workflow else "es",
          expected_heading="Products",
          expected_markers=[
            "Browse featured products and update the cart summary.",
            "Desk accessories",
            "Add Desk lamp",
          ],
          selected_language_test_id="products-language-en",
        )
        await _capture_state(
          page,
          recorder,
          benchmark_state_id=LANGUAGE_SWITCH_BACK_BENCHMARK_STATE_ID,
          focused_state_name=LANGUAGE_SWITCH_BACK_FOCUSED_STATE,
          action_path=["Products", "Spanish language", "English language"],
          key_validated_selectors=[
            '[data-testid="products-language-switcher"]',
            '[data-testid="products-language-en"]',
            '[data-testid="product-list"]',
          ],
          parent_focused_state_name="products_spanish",
          transition_text="Choose English products language",
          transition_trigger=choose_english_trigger,
        )
        cart_parent_state = LANGUAGE_SWITCH_BACK_FOCUSED_STATE
        cart_action_path = [
          "Products",
          "Spanish language",
          "English language",
          "Cart",
        ]
        if _workflow_targets(workflow, LANGUAGE_SWITCH_BACK_BENCHMARK_STATE_ID):
          await browser.close()
          return _write_capture_artifacts(
            recorder,
            profile=profile,
            workflow=workflow,
            application_source=application_source,
          )

    if _requires_two_item_review(profile, workflow) or quantity_result_trigger_selector:
      await page.locator(NOTEBOOK_SET_ADD_SELECTOR).click()
      await _assert_text(
        page,
        NOTEBOOK_SET_QUANTITY_SELECTOR,
        "In cart: 1 item",
        "Notebook set should be added once before checkout",
      )
      await _assert_text(
        page,
        '[data-testid="cart-summary-count"]',
        "2 items",
        "Multi-item Cart acquisition should have two cart items",
      )
      cart_action_path = ["Products", "Add Notebook set", "Cart"]
      checkout_action_path = ["Products", "Add Notebook set", "Cart"]

    open_cart_trigger = await _capture_click_trigger(page, '[data-testid="nav-cart"]')
    await page.locator('[data-testid="nav-cart"]').click()
    await page.wait_for_url("**/cart")
    await _assert_cart_workflow_ready(page)
    if (
      should_assert_clean_baseline
      and not quantity_result_trigger_selector
      and not _requires_two_item_review(profile, workflow)
    ):
      if workflow and workflow.language_switch:
        await _assert_spanish_cart_clean_baseline(page)
      else:
        await _assert_cart_clean_baseline(page)
    await _capture_state(
      page,
      recorder,
      benchmark_state_id="CO-S002",
      focused_state_name="cart",
      action_path=cart_action_path,
      key_validated_selectors=[
        '[data-testid="cart-list"]',
        '[data-testid="cart-totals-region"]',
        '[data-testid="continue-to-address"]',
      ],
      parent_focused_state_name=cart_parent_state,
      transition_text="Open cart",
      transition_trigger=open_cart_trigger,
    )

    if _workflow_targets(workflow, "CO-S002"):
      await browser.close()
      return _write_capture_artifacts(
        recorder,
        profile=profile,
        workflow=workflow,
        application_source=application_source,
      )

    if quantity_result_trigger_selector:
      await _capture_cart_quantity_result(
        page,
        recorder,
        trigger_selector=quantity_result_trigger_selector,
        action_path=cart_action_path,
        expected_result=quantity_result_expected_result,
      )
      await browser.close()
      return _write_capture_artifacts(
        recorder,
        profile=profile,
        workflow=workflow,
        application_source=application_source,
      )

    if _requires_delivery_estimate_result_capture(profile):
      await _capture_delivery_estimate_wrong_result(page, recorder)

    if _requires_delivery_estimate_expanded_capture(profile) or bool(
      workflow and workflow.delivery_estimate_expanded
    ):
      await _capture_delivery_estimate_expanded(page, recorder)
      if _workflow_targets(workflow, DELIVERY_ESTIMATE_EXPANDED_BENCHMARK_STATE_ID):
        await browser.close()
        return _write_capture_artifacts(
          recorder,
          profile=profile,
          workflow=workflow,
          application_source=application_source,
        )

    if _requires_gift_receipt_enabled_capture(profile) or bool(
      workflow and workflow.gift_receipt_enabled
    ):
      await _capture_gift_receipt_enabled(page, recorder)
      if _workflow_targets(workflow, GIFT_RECEIPT_ENABLED_BENCHMARK_STATE_ID):
        await browser.close()
        return _write_capture_artifacts(
          recorder,
          profile=profile,
          workflow=workflow,
          application_source=application_source,
        )

    if _requires_save_cart_active_capture(profile) or bool(
      workflow and workflow.save_cart_active
    ):
      await _capture_save_cart_active(page, recorder)
      if _workflow_targets(workflow, SAVE_CART_ACTIVE_BENCHMARK_STATE_ID):
        await browser.close()
        return _write_capture_artifacts(
          recorder,
          profile=profile,
          workflow=workflow,
          application_source=application_source,
        )

    if _requires_shipping_information_dialog_capture(profile) or bool(
      workflow and workflow.shipping_information_dialog
    ):
      await _capture_shipping_information_dialog(
        page,
        recorder,
        expected_body_lang=None if workflow else "en",
      )
      if _workflow_targets(
        workflow, SHIPPING_INFORMATION_DIALOG_BENCHMARK_STATE_ID
      ):
        await browser.close()
        return _write_capture_artifacts(
          recorder,
          profile=profile,
          workflow=workflow,
          application_source=application_source,
        )

    if _requires_empty_cart_capture(profile, workflow):
      empty_cart_is_target = _workflow_targets(
        workflow, EMPTY_CART_BENCHMARK_STATE_ID)
      await _capture_empty_cart(
        page,
        recorder,
        restore_for_checkout=not empty_cart_is_target,
      )
      if empty_cart_is_target:
        await browser.close()
        return _write_capture_artifacts(
          recorder,
          profile=profile,
          workflow=workflow,
          application_source=application_source,
        )

    continue_to_address_trigger = await _capture_click_trigger(
      page,
      '[data-testid="continue-to-address"]',
    )
    await page.locator('[data-testid="continue-to-address"]').click()
    await page.wait_for_url("**/checkout/address")
    await _assert_address_workflow_ready(page)
    if should_assert_clean_baseline:
      await _assert_address_clean_baseline(page)
    await _capture_state(
      page,
      recorder,
      benchmark_state_id="CO-S003",
      focused_state_name="address",
      action_path=[*checkout_action_path, "Address"],
      key_validated_selectors=[
        '[data-testid="address-form"]',
        '[data-testid="address-street"]',
        '[data-testid="continue-to-payment"]',
      ],
      parent_focused_state_name="cart",
      transition_text="Continue to address",
      transition_trigger=continue_to_address_trigger,
    )

    invalid_address_scenario = _invalid_address_submit_scenario(profile, workflow)
    if invalid_address_scenario:
      skipped_test_id = str(invalid_address_scenario["empty_test_id"])
      await _fill_values_except(
        page,
        VALID_ADDRESS_VALUES,
        skipped_test_id=skipped_test_id,
      )
      await _capture_invalid_address_submit(
        page,
        recorder,
        scenario=invalid_address_scenario,
      )
      if (
        workflow
        and workflow.scenario_profile in INVALID_ADDRESS_SUBMIT_SCENARIOS
      ):
        await browser.close()
        return _write_capture_artifacts(
          recorder,
          profile=profile,
          workflow=workflow,
          application_source=application_source,
        )
      await page.locator(f'[data-testid="{skipped_test_id}"]').fill(
        VALID_ADDRESS_VALUES[skipped_test_id],
      )
    else:
      await _fill_values(page, VALID_ADDRESS_VALUES)

    continue_to_payment_trigger = await _capture_click_trigger(
      page,
      ADDRESS_CONTINUE_TO_PAYMENT_SELECTOR,
    )
    await page.locator(ADDRESS_CONTINUE_TO_PAYMENT_SELECTOR).click()
    if _requires_address_continue_wrong_result_capture(profile):
      await page.wait_for_url("**/cart")
      await _assert_cart_workflow_ready(page)
      await _assert_text(
        page,
        "h1",
        "Cart",
        "Continue to payment should reach the seeded Cart result",
      )
      actual_title = await page.title()
      if actual_title != "Cart | Brightlane Checkout":
        raise AssertionError(
          "Seeded wrong-result destination title should be "
          f"'Cart | Brightlane Checkout', got {actual_title!r}"
        )
      await _capture_state(
        page,
        recorder,
        benchmark_state_id=ADDRESS_CONTINUE_WRONG_RESULT_BENCHMARK_STATE_ID,
        focused_state_name=ADDRESS_CONTINUE_WRONG_RESULT_FOCUSED_STATE,
        action_path=[*checkout_action_path, "Address", "Cart"],
        key_validated_selectors=[
          '[data-testid="cart-list"]',
          '[data-testid="cart-totals-region"]',
          '[data-testid="continue-to-address"]',
        ],
        parent_focused_state_name="address",
        transition_text="Submit shipping address",
        transition_trigger=continue_to_payment_trigger,
      )
      await browser.close()
      return _write_capture_artifacts(
        recorder,
        profile=profile,
        workflow=workflow,
        application_source=application_source,
      )

    await page.wait_for_url("**/checkout/payment")
    await _assert_payment_workflow_ready(page)
    if should_assert_clean_baseline:
      await _assert_payment_clean_baseline(page)
    await _capture_state(
      page,
      recorder,
      benchmark_state_id="CO-S004",
      focused_state_name="payment",
      action_path=[*checkout_action_path, "Address", "Payment"],
      key_validated_selectors=[
        '[data-testid="payment-form"]',
        '[data-testid="payment-card-number"]',
        '[data-testid="continue-to-review"]',
      ],
      parent_focused_state_name="address",
      transition_text="Submit shipping address",
      transition_trigger=continue_to_payment_trigger,
    )

    invalid_payment_scenario = _invalid_payment_submit_scenario(profile, workflow)
    if invalid_payment_scenario:
      skipped_test_id = str(invalid_payment_scenario["empty_test_id"])
      await _fill_values_except(
        page,
        VALID_PAYMENT_VALUES,
        skipped_test_id=skipped_test_id,
      )
      await _capture_invalid_payment_submit(
        page,
        recorder,
        scenario=invalid_payment_scenario,
      )
      if (
        workflow
        and workflow.scenario_profile in INVALID_PAYMENT_SUBMIT_SCENARIOS
      ):
        await browser.close()
        return _write_capture_artifacts(
          recorder,
          profile=profile,
          workflow=workflow,
          application_source=application_source,
        )
      await page.locator(f'[data-testid="{skipped_test_id}"]').fill(
        VALID_PAYMENT_VALUES[skipped_test_id],
      )
    else:
      await _fill_values(page, VALID_PAYMENT_VALUES)

    continue_to_review_trigger = await _capture_click_trigger(
      page,
      '[data-testid="continue-to-review"]',
    )
    await page.locator('[data-testid="continue-to-review"]').click()
    await page.wait_for_url("**/checkout/review")
    await _assert_review_workflow_ready(page)
    if _requires_two_item_review(profile, workflow):
      await _assert_two_item_review_ready(page)
    if should_assert_clean_baseline:
      await _assert_review_clean_baseline(page)
    await _capture_state(
      page,
      recorder,
      benchmark_state_id="CO-S005",
      focused_state_name="review",
      action_path=[*checkout_action_path, "Address", "Payment", "Review"],
      key_validated_selectors=[
        '[data-testid="review-shipping-summary"]',
        '[data-testid="review-payment-summary"]',
        '[data-testid="review-order-summary"]',
      ],
      parent_focused_state_name="payment",
      transition_text="Submit payment details",
      transition_trigger=continue_to_review_trigger,
    )

    if capture_controlled_support_destination:
      await _capture_controlled_support_destination(
        page,
        recorder,
        base_url=base_url,
        profile=profile,
        workflow=workflow,
      )

    await browser.close()
    return _write_capture_artifacts(
      recorder,
      profile=profile,
      workflow=workflow,
      application_source=application_source,
    )


def _profile_slug(profile: str | None) -> str:
  if not profile:
    return "no_profile"
  return "".join(character if character.isalnum() else "_" for character in profile).strip("_")


def _default_run_dir(
  profile: str | None,
  workflow_id: str | None = None,
) -> Path:
  timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
  run_group = _profile_slug(profile)
  if workflow_id:
    run_group = f"{run_group}__{_profile_slug(workflow_id)}"
  return DEFAULT_RUNS_ROOT / run_group / f"run_{timestamp}"


def _parse_args() -> argparse.Namespace:
  parser = argparse.ArgumentParser(
    description="Capture the clean Checkout benchmark baseline workflow."
  )
  parser.add_argument(
    "--profile",
    default=None,
    help=(
      "Checkout benchmark profile to inject. Omit for no profile. "
      f"The explicit clean profile is {CLEAN_PROFILE!r}."
    ),
  )
  parser.add_argument(
    "--workflow",
    choices=sorted(TARGETED_CLEAN_WORKFLOWS),
    default=None,
    help=(
      "Optional reviewed browser interaction workflow. Explicit workflows require "
      f"--profile {CLEAN_PROFILE} and never change the injected application profile."
    ),
  )
  parser.add_argument(
    "--source-root",
    type=Path,
    default=None,
    help=(
      "Repository root containing the Checkout application to build and serve. "
      "The runner continues to execute from the tooling checkout. Omit to use "
      "the Checkout application adjacent to this runner."
    ),
  )
  parser.add_argument(
    "--run-dir",
    type=Path,
    default=None,
    help="Directory for the normalized focused run artifacts.",
  )
  parser.add_argument(
    "--skip-build",
    action="store_true",
    help="Use the existing dist output instead of running npm run build first.",
  )
  parser.add_argument(
    "--capture-controlled-support-destination",
    action="store_true",
    help=(
      "Opt into one controlled second-origin support destination capture. "
      "This starts a fixed local support server on 127.0.0.1:8771 and records "
      "a Products -> support destination edge."
    ),
  )
  return parser.parse_args()


def main() -> int:
  args = _parse_args()
  workflow = _resolve_interaction_workflow(args.profile, args.workflow)
  application_source = _resolve_application_source(
    args.source_root,
    workflow_requested=workflow is not None,
  )
  run_dir = args.run_dir or _default_run_dir(args.profile, args.workflow)

  if not args.skip_build:
    _build_app(checkout_dir=application_source.checkout_dir)
    _assert_application_source_unchanged(application_source)

  capture_controlled_support_destination = (
    args.capture_controlled_support_destination
    or _requires_controlled_support_destination_capture(args.profile)
    or bool(workflow and workflow.controlled_support_destination)
  )
  support_server: subprocess.Popen[str] | None = None
  if capture_controlled_support_destination:
    support_server = _start_controlled_support_server(
      public_dir=application_source.public_dir,
    )
    support_capture_spec = _controlled_support_capture_spec(
      args.profile,
      workflow,
    )
    _wait_for_url(
      support_capture_spec["destination_url"],
      timeout_seconds=20,
    )

  preview: subprocess.Popen[str] | None = None
  try:
    port = _find_free_port()
    preview = _start_vite_preview(
      port=port,
      checkout_dir=application_source.checkout_dir,
    )
    base_url = f"http://127.0.0.1:{port}"
    _wait_for_url(f"{base_url}/products", timeout_seconds=20)
    manifest = asyncio.run(
      _run_capture(
        base_url=base_url,
        run_dir=run_dir,
        profile=args.profile,
        workflow_id=args.workflow,
        application_source=application_source,
        capture_controlled_support_destination=capture_controlled_support_destination,
      )
    )
  finally:
    if preview is not None:
      _stop_process(preview)
    if support_server is not None:
      _stop_process(support_server)
    _assert_application_source_unchanged(application_source)

  print(json.dumps(manifest, ensure_ascii=False, indent=2))
  return 0


if __name__ == "__main__":
  raise SystemExit(main())
