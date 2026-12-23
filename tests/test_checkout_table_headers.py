from __future__ import annotations

import asyncio
import csv
import io
import json
import socket
import subprocess
import sys
import time
from contextlib import closing
from pathlib import Path
from urllib.request import urlopen

import pytest
from PIL import Image, ImageChops
from playwright.async_api import expect

from extension.tools.artifact_isolation import compare_dom
from src.analysis.evaluation.benchmark_registry import load_benchmark_registry
from src.crawler.state.focused_run import (
  FocusedRunRecorder,
  FocusedStateSpec,
  capture_focused_transition_trigger,
)


REPO_ROOT = Path(__file__).resolve().parents[1]
CHECKOUT_DIR = REPO_ROOT / "benchmarks" / "local-spas" / "checkout-flow"
VIEWPORT = {"width": 1280, "height": 720}
CHECKOUT_PROFILE_GLOBAL = "__ACCESSGRAPH_CHECKOUT_PROFILE__"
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
BASELINE_QUANTITY_HEADERS = (
  "review-item-header-prod-desk-lamp review-quantity-header"
)
BASELINE_LINE_TOTAL_HEADERS = (
  "review-item-header-prod-desk-lamp review-line-total-header"
)
SEEDED_LINE_TOTAL_HEADERS = (
  "review-item-header-prod-desk-lamp review-quantity-header"
)
SEEDED_QUANTITY_HEADERS = (
  "review-item-header-prod-desk-lamp review-line-total-header"
)
NOTEBOOK_ROW_LINE_TOTAL_HEADERS = (
  "review-item-header-prod-notebook-set review-line-total-header"
)


def _find_free_port() -> int:
  with closing(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) as sock:
    sock.bind(("127.0.0.1", 0))
    return int(sock.getsockname()[1])


def _wait_for_url(url: str, *, timeout_seconds: int) -> None:
  deadline = time.perf_counter() + timeout_seconds
  last_error: Exception | None = None
  while time.perf_counter() < deadline:
    try:
      with urlopen(url, timeout=1) as response:
        if response.status == 200:
          return
    except Exception as error:
      last_error = error
      time.sleep(0.25)
  raise RuntimeError(f"Timed out waiting for {url}: {last_error}")


def _start_vite_dev(*, port: int) -> subprocess.Popen[str]:
  vite_bin = CHECKOUT_DIR / "node_modules" / "vite" / "bin" / "vite.js"
  if not vite_bin.exists():
    pytest.skip(f"Vite executable is unavailable: {vite_bin}")
  return subprocess.Popen(
    [
      "node",
      str(vite_bin),
      "--host",
      "127.0.0.1",
      "--port",
      str(port),
    ],
    cwd=CHECKOUT_DIR,
    text=True,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
  )


def _stop_process(process: subprocess.Popen[str]) -> None:
  if process.poll() is not None:
    return
  process.terminate()
  try:
    process.wait(timeout=5)
  except subprocess.TimeoutExpired:
    process.kill()


async def _with_checkout_page(callback, *, profile: str | None = None):
  playwright = pytest.importorskip("playwright.async_api")
  port = _find_free_port()
  server = _start_vite_dev(port=port)
  manager = None
  browser = None
  context = None
  try:
    base_url = f"http://127.0.0.1:{port}/"
    _wait_for_url(base_url, timeout_seconds=20)
    try:
      manager = await playwright.async_playwright().start()
    except Exception as exc:
      pytest.skip(f"Playwright could not start in this environment: {exc}")
    try:
      browser = await manager.chromium.launch(headless=True)
    except Exception as exc:
      pytest.skip(f"Playwright Chromium is unavailable: {exc}")
    context = await browser.new_context(viewport=VIEWPORT)
    if profile is not None:
      await context.add_init_script(
        f"window[{CHECKOUT_PROFILE_GLOBAL!r}] = {profile!r};"
      )
    page = await context.new_page()
    await page.goto(base_url, wait_until="domcontentloaded")
    return await callback(page)
  finally:
    if context is not None:
      await context.close()
    if browser is not None:
      await browser.close()
    if manager is not None:
      await manager.stop()
    _stop_process(server)


async def _fill_testid_values(page, values: dict[str, str]) -> None:
  for test_id, value in values.items():
    await page.locator(f'[data-testid="{test_id}"]').fill(value)


async def _complete_checkout_to_payment(page, *, add_notebook_set: bool = False) -> None:
  if add_notebook_set:
    await page.locator('[data-testid="product-add-prod-notebook-set"]').click()
    assert (
      (
        await page.locator(
          '[data-testid="product-quantity-prod-notebook-set"]'
        ).text_content()
      )
      or ""
    ).strip() == "In cart: 1 item"
  await page.get_by_role("link", name="Cart").click()
  await page.wait_for_url("**/cart")
  await page.locator('[data-testid="continue-to-address"]').click()
  await page.wait_for_url("**/checkout/address")
  await _fill_testid_values(page, VALID_ADDRESS_VALUES)
  await page.locator('[data-testid="continue-to-payment"]').click()
  await page.wait_for_url("**/checkout/payment")


async def _complete_checkout_to_review(page, *, add_notebook_set: bool = False) -> None:
  await _complete_checkout_to_payment(page, add_notebook_set=add_notebook_set)
  await _fill_testid_values(page, VALID_PAYMENT_VALUES)
  await page.locator('[data-testid="continue-to-review"]').click()
  await page.wait_for_url("**/checkout/review")

async def _review_table_snapshot(page) -> dict[str, object]:
  return await page.evaluate(
    """() => {
      const table = document.querySelector('[data-testid="review-order-table"]');
      const text = (selector) => document.querySelector(selector).textContent.trim();
      const attr = (selector, name) => document.querySelector(selector).getAttribute(name);
      const headerTexts = (headers) => headers.split(/\\s+/)
        .filter(Boolean)
        .map((id) => document.getElementById(id).textContent.trim());
      return {
        caption: table.querySelector('caption').textContent.trim(),
        rowCount: table.querySelectorAll('tbody tr').length,
        columnCount: table.querySelectorAll('thead th').length,
        columnHeaders: Array.from(table.querySelectorAll('thead th')).map((header) => ({
          id: header.id,
          text: header.textContent.trim(),
          scope: header.getAttribute('scope'),
        })),
        rowHeaderText: text('#review-item-header-prod-desk-lamp'),
        rowHeaderScope: attr('#review-item-header-prod-desk-lamp', 'scope'),
        quantityText: text('[data-testid="review-order-quantity-value-prod-desk-lamp"]'),
        quantityCellText: text('[data-testid="review-order-quantity-prod-desk-lamp"]'),
        quantityHeaders: attr('[data-testid="review-order-quantity-prod-desk-lamp"]', 'headers'),
        quantityAssociatedHeaders: headerTexts(attr('[data-testid="review-order-quantity-prod-desk-lamp"]', 'headers')),
        lineTotalText: text('[data-testid="review-order-line-total-prod-desk-lamp"]'),
        lineTotalHeaders: attr('[data-testid="review-order-line-total-prod-desk-lamp"]', 'headers'),
        lineTotalAssociatedHeaders: headerTexts(attr('[data-testid="review-order-line-total-prod-desk-lamp"]', 'headers')),
        rows: Array.from(table.querySelectorAll('tbody tr')).map((row) => {
          const rowHeader = row.querySelector('th[scope="row"]');
          const cells = row.querySelectorAll('td');
          return {
            rowTestId: row.getAttribute('data-testid'),
            rowHeaderId: rowHeader.id,
            rowHeaderText: rowHeader.textContent.trim(),
            rowHeaderScope: rowHeader.getAttribute('scope'),
            quantityText: cells[0].querySelector('[data-testid^="review-order-quantity-value-"]').textContent.trim(),
            quantityCellText: cells[0].textContent.trim(),
            quantityHeaders: cells[0].getAttribute('headers'),
            lineTotalText: cells[1].textContent.trim(),
            lineTotalHeaders: cells[1].getAttribute('headers'),
          };
        }),
      };
    }"""
  )


def _assert_table_structure(snapshot: dict[str, object]) -> None:
  assert snapshot["caption"] == "Product quantities and totals"
  assert snapshot["rowCount"] == 1
  assert snapshot["columnCount"] == 3
  assert snapshot["columnHeaders"] == [
    {"id": "review-item-header", "text": "Item", "scope": "col"},
    {"id": "review-quantity-header", "text": "Quantity", "scope": "col"},
    {"id": "review-line-total-header", "text": "Line total", "scope": "col"},
  ]
  assert snapshot["rowHeaderText"] == "Desk lamp"
  assert snapshot["rowHeaderScope"] == "row"
  assert snapshot["quantityText"] == "1"
  assert snapshot["quantityCellText"] == "1 Edit"
  assert snapshot["lineTotalText"] == "$32.00"


@pytest.mark.parametrize("profile", [None, "checkout-clean-v1", "checkout-co-sem-062"])
def test_review_table_header_associations_stay_correct_for_baseline_profiles(profile):
  async def run(page):
    await _complete_checkout_to_review(page)
    snapshot = await _review_table_snapshot(page)

    _assert_table_structure(snapshot)
    assert snapshot["quantityHeaders"] == BASELINE_QUANTITY_HEADERS
    assert snapshot["quantityAssociatedHeaders"] == ["Desk lamp", "Quantity"]
    assert snapshot["lineTotalHeaders"] == BASELINE_LINE_TOTAL_HEADERS
    assert snapshot["lineTotalAssociatedHeaders"] == ["Desk lamp", "Line total"]

  asyncio.run(_with_checkout_page(run, profile=profile))


def test_co_sem_074_changes_only_line_total_header_association():
  async def run(page):
    await _complete_checkout_to_review(page)
    snapshot = await _review_table_snapshot(page)

    _assert_table_structure(snapshot)
    assert snapshot["quantityHeaders"] == BASELINE_QUANTITY_HEADERS
    assert snapshot["quantityAssociatedHeaders"] == ["Desk lamp", "Quantity"]
    assert snapshot["lineTotalHeaders"] == SEEDED_LINE_TOTAL_HEADERS
    assert snapshot["lineTotalAssociatedHeaders"] == ["Desk lamp", "Quantity"]

  asyncio.run(_with_checkout_page(run, profile="checkout-co-sem-074"))


def test_co_sem_075_changes_only_quantity_header_association():
  async def run(page):
    await _complete_checkout_to_review(page)
    snapshot = await _review_table_snapshot(page)

    _assert_table_structure(snapshot)
    assert snapshot["quantityHeaders"] == SEEDED_QUANTITY_HEADERS
    assert snapshot["quantityAssociatedHeaders"] == ["Desk lamp", "Line total"]
    assert snapshot["lineTotalHeaders"] == BASELINE_LINE_TOTAL_HEADERS
    assert snapshot["lineTotalAssociatedHeaders"] == ["Desk lamp", "Line total"]

  asyncio.run(_with_checkout_page(run, profile="checkout-co-sem-075"))


@pytest.mark.parametrize(
  ("profile", "expected_desk_lamp_line_total_headers"),
  [
    (None, BASELINE_LINE_TOTAL_HEADERS),
    ("checkout-co-sem-131", NOTEBOOK_ROW_LINE_TOTAL_HEADERS),
  ],
)
def test_co_sem_131_changes_only_desk_lamp_line_total_row_header(
  profile,
  expected_desk_lamp_line_total_headers,
):
  async def run(page):
    await _complete_checkout_to_review(page, add_notebook_set=True)
    snapshot = await _review_table_snapshot(page)

    assert page.url.endswith("/checkout/review")
    assert await page.title() == "Review | Brightlane Checkout"
    assert ((await page.locator("h1").text_content()) or "").strip() == "Review"
    assert snapshot["caption"] == "Product quantities and totals"
    assert snapshot["rowCount"] == 2
    assert snapshot["columnCount"] == 3
    assert snapshot["columnHeaders"] == [
      {"id": "review-item-header", "text": "Item", "scope": "col"},
      {"id": "review-quantity-header", "text": "Quantity", "scope": "col"},
      {"id": "review-line-total-header", "text": "Line total", "scope": "col"},
    ]
    assert snapshot["rows"] == [
      {
        "rowTestId": "review-order-item-prod-desk-lamp",
        "rowHeaderId": "review-item-header-prod-desk-lamp",
        "rowHeaderText": "Desk lamp",
        "rowHeaderScope": "row",
        "quantityText": "1",
        "quantityCellText": "1 Edit",
        "quantityHeaders": BASELINE_QUANTITY_HEADERS,
        "lineTotalText": "$32.00",
        "lineTotalHeaders": expected_desk_lamp_line_total_headers,
      },
      {
        "rowTestId": "review-order-item-prod-notebook-set",
        "rowHeaderId": "review-item-header-prod-notebook-set",
        "rowHeaderText": "Notebook set",
        "rowHeaderScope": "row",
        "quantityText": "1",
        "quantityCellText": "1 Edit",
        "quantityHeaders": (
          "review-item-header-prod-notebook-set review-quantity-header"
        ),
        "lineTotalText": "$18.00",
        "lineTotalHeaders": NOTEBOOK_ROW_LINE_TOTAL_HEADERS,
      },
    ]

  asyncio.run(_with_checkout_page(run, profile=profile))


def test_co_sem_132_swaps_both_line_total_row_header_associations():
  async def run(page):
    await _complete_checkout_to_review(page, add_notebook_set=True)
    snapshot = await _review_table_snapshot(page)

    assert page.url.endswith("/checkout/review")
    assert await page.title() == "Review | Brightlane Checkout"
    assert ((await page.locator("h1").text_content()) or "").strip() == "Review"
    assert snapshot["caption"] == "Product quantities and totals"
    assert snapshot["rowCount"] == 2
    assert snapshot["columnCount"] == 3
    assert snapshot["columnHeaders"] == [
      {"id": "review-item-header", "text": "Item", "scope": "col"},
      {"id": "review-quantity-header", "text": "Quantity", "scope": "col"},
      {"id": "review-line-total-header", "text": "Line total", "scope": "col"},
    ]
    assert snapshot["rows"] == [
      {
        "rowTestId": "review-order-item-prod-desk-lamp",
        "rowHeaderId": "review-item-header-prod-desk-lamp",
        "rowHeaderText": "Desk lamp",
        "rowHeaderScope": "row",
        "quantityText": "1",
        "quantityCellText": "1 Edit",
        "quantityHeaders": BASELINE_QUANTITY_HEADERS,
        "lineTotalText": "$32.00",
        "lineTotalHeaders": NOTEBOOK_ROW_LINE_TOTAL_HEADERS,
      },
      {
        "rowTestId": "review-order-item-prod-notebook-set",
        "rowHeaderId": "review-item-header-prod-notebook-set",
        "rowHeaderText": "Notebook set",
        "rowHeaderScope": "row",
        "quantityText": "1",
        "quantityCellText": "1 Edit",
        "quantityHeaders": (
          "review-item-header-prod-notebook-set review-quantity-header"
        ),
        "lineTotalText": "$18.00",
        "lineTotalHeaders": BASELINE_LINE_TOTAL_HEADERS,
      },
    ]

  asyncio.run(_with_checkout_page(run, profile="checkout-co-sem-132"))


def test_co_sem_141_registration():
  registry = load_benchmark_registry(REPO_ROOT / "benchmarks/registry/benchmark-case-registry.json")
  variant = next(item for item in registry["variants"] if item["variant_id"] == "co-sem-141")
  assert variant["profile"] == "checkout-co-sem-141"
  assert variant["candidate_type"] == "heading-not-descriptive"
  assert variant["graph_context_needed"] == "required"
  assert variant["transition_direction"] == "backward"
  assert variant["expected_incoming_transition"]["action"]["accessible_name"] == "Edit Desk lamp quantity"
  assert variant["mutation_targets"] == [{
    "subject": "checkout.review.quantityEditor.deskLamp.heading",
    "mutation_property": "visible_text",
  }]
  with (REPO_ROOT / "benchmarks/case-tracker.csv").open(encoding="utf-8-sig", newline="") as handle:
    rows = [row for row in csv.DictReader(handle) if row["case_id"] == "co-sem-141"]
  assert len(rows) == 1 and rows[0]["status"] == "implemented"
  assert "transition-direction: backward" in rows[0]["notes"]


@pytest.mark.parametrize(
  "scenario,product_id,heading,expected_total",
  [
    ("notebook-absent", "prod-desk-lamp", "Edit Desk lamp quantity", "$69.00"),
    ("unequal-quantities", "prod-desk-lamp", "Edit Desk lamp quantity", "$105.00"),
    ("edit-notebook", "prod-notebook-set", "Edit Notebook set quantity", "$73.00"),
    ("extra-product", "prod-desk-lamp", "Edit Desk lamp quantity", "$99.00"),
  ],
)
def test_co_sem_141_heading_override_excludes_other_cart_contexts(
  scenario, product_id, heading, expected_total,
):
  async def run(page):
    if scenario == "extra-product":
      await page.get_by_test_id("product-add-prod-cable-organizer").click()
    await _complete_checkout_to_review(page, add_notebook_set=scenario != "notebook-absent")
    dialog = page.get_by_test_id("review-quantity-editor")

    if scenario == "unequal-quantities":
      await page.get_by_test_id("review-edit-quantity-prod-notebook-set").click()
      await expect(dialog).to_have_accessible_name("Edit Notebook set quantity")
      await dialog.get_by_role("button", name="Increase quantity").click()
      await dialog.get_by_role("button", name="Save").click()
      await expect(page.get_by_test_id("review-order-quantity-value-prod-notebook-set")).to_have_text("2")

    trigger = page.get_by_test_id(f"review-edit-quantity-{product_id}")
    await expect(trigger).to_have_accessible_name(heading)
    await trigger.click()
    await expect(dialog.get_by_role("heading", level=2)).to_have_text(heading)
    await expect(dialog).to_have_accessible_name(heading)
    await expect(dialog.get_by_test_id("review-quantity-draft")).to_have_text("1")
    await dialog.get_by_role("button", name="Increase quantity").click()
    await expect(dialog.get_by_test_id("review-quantity-draft")).to_have_text("2")
    await expect(dialog.get_by_role("heading", level=2)).to_have_text(heading)
    await expect(dialog).to_have_accessible_name(heading)
    await dialog.get_by_role("button", name="Save").click()
    await expect(dialog).to_have_count(0)
    await expect(trigger).to_be_focused()
    await expect(page.get_by_test_id(f"review-order-quantity-value-{product_id}")).to_have_text("2")
    await expect(page.get_by_test_id("cart-summary-total")).to_have_text(expected_total)
    if scenario == "unequal-quantities":
      await trigger.click()
      await expect(dialog).to_have_accessible_name("Edit Notebook set quantity")
      await dialog.get_by_role("button", name="Cancel").click()

  asyncio.run(_with_checkout_page(run, profile="checkout-co-sem-141"))


def test_co_sem_141_quantity_editor_behavior_and_backward_dependency(tmp_path):
  async def exercise(page, *, selected, product_id, heading, run_dir=None):
    await _complete_checkout_to_review(page, add_notebook_set=True)
    for pid, name in (("prod-desk-lamp", "Desk lamp"), ("prod-notebook-set", "Notebook set")):
      await expect(page.get_by_test_id(f"review-order-quantity-value-{pid}")).to_have_text("1")
      await expect(page.get_by_test_id(f"review-edit-quantity-{pid}")).to_have_accessible_name(f"Edit {name} quantity")
    await expect(page.get_by_test_id("cart-summary-total")).to_have_text("$55.00")
    source = await page.content()
    selector = f'[data-testid="review-edit-quantity-{product_id}"]'
    trigger = page.locator(selector)
    if run_dir is not None:
      recorder = FocusedRunRecorder(
        run_dir=run_dir, app_name="checkout-flow", benchmark_name="checkout-flow",
        source_script="tests/test_checkout_table_headers.py",
      )
      await recorder.capture_page_state(page, FocusedStateSpec(
        benchmark_state_id="CO-S005", focused_state_name="review",
        action_path=["complete checkout to review with two items"],
        key_validated_selectors=[selector],
      ))
    action = await capture_focused_transition_trigger(trigger, action_type="click", selector=selector)
    assert action["accessible_name"] == f"Edit {selected} quantity"
    await trigger.click()
    dialog = page.get_by_test_id("review-quantity-editor")
    await expect(dialog).to_be_visible()
    await expect(dialog).to_have_accessible_name(heading)
    await expect(dialog.get_by_role("heading", level=2)).to_have_text(heading)
    await expect(dialog.get_by_role("button", name="Cancel")).to_be_focused()
    await expect(dialog.get_by_test_id("review-quantity-draft")).to_have_text("1")
    assert await dialog.evaluate("element => element.matches(':modal')")
    await trigger.evaluate("element => element.focus()")
    await expect(dialog.get_by_role("button", name="Cancel")).to_be_focused()
    assert await page.locator(".route-layout button").evaluate_all(
      "buttons => buttons.every(button => getComputedStyle(button).filter === 'none')")
    session = await page.context.new_cdp_session(page)
    try:
      tree = await session.send("Accessibility.getFullAXTree")
      names = {node.get("name", {}).get("value") for node in tree["nodes"]
               if not node.get("ignored") and node.get("role", {}).get("value") == "button"}
      assert names == {"Decrease quantity", "Increase quantity", "Cancel", "Save"}
    finally:
      await session.detach()
    await page.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
    geometry = await page.evaluate("""() => ({
      scrollY: window.scrollY,
      regions: ["review-order-summary", "review-quantity-editor"].map(id => {
        const {x, y, width, height} = document.querySelector('[data-testid="' + id + '"]').getBoundingClientRect();
        return {x, y, width, height};
      }),
    })""")
    with Image.open(io.BytesIO(await page.screenshot(animations="disabled"))) as screenshot:
      pixels = screenshot.convert("RGB")
    result = (source, await page.content(), await page.locator("body").aria_snapshot(), pixels, geometry)
    if run_dir is not None:
      await recorder.capture_page_state(page, FocusedStateSpec(
        benchmark_state_id="CO-S005", focused_state_name="review-quantity-editor",
        parent_focused_state_name="review", transition_text=f"activate {action['accessible_name']}",
        transition_trigger=action, action_path=["complete checkout to review with two items", f"activate {action['accessible_name']}"],
        key_validated_selectors=['[data-testid="review-quantity-editor"]'],
      ))
      recorder.write_run_artifacts()
      edges = json.loads((run_dir / "transitions.json").read_text(encoding="utf-8"))
      assert len(edges) == 1
      assert (edges[0]["from"], edges[0]["to"]) == ("state_0000", "state_0001")
      assert edges[0]["action"]["primary_trigger"] == action
    increase = dialog.get_by_role("button", name="Increase quantity")
    decrease = dialog.get_by_role("button", name="Decrease quantity")
    await expect(decrease).to_be_disabled()
    await increase.click()
    await increase.click()
    await expect(increase).to_be_disabled()
    await expect(dialog.get_by_test_id("review-quantity-draft")).to_have_text("3")
    await expect(dialog.get_by_role("heading", level=2)).to_have_text(heading)
    await expect(dialog).to_have_accessible_name(heading)
    await expect(page.get_by_test_id("cart-summary-total")).to_have_text("$55.00")
    await dialog.get_by_role("button", name="Cancel").click()
    await expect(dialog).to_have_count(0)
    await expect(trigger).to_be_focused()
    await expect(page.get_by_test_id("cart-summary-total")).to_have_text("$55.00")
    await trigger.click()
    await increase.click()
    await page.keyboard.press("Escape")
    await expect(dialog).to_have_count(0)
    await expect(trigger).to_be_focused()
    await trigger.click()
    await expect(dialog.get_by_test_id("review-quantity-draft")).to_have_text("1")
    await increase.click()
    await dialog.get_by_role("button", name="Save").click()
    await expect(dialog).to_have_count(0)
    await expect(trigger).to_be_focused()
    other_id = "prod-notebook-set" if product_id == "prod-desk-lamp" else "prod-desk-lamp"
    await expect(page.get_by_test_id(f"review-order-quantity-value-{product_id}")).to_have_text("2")
    await expect(page.get_by_test_id(f"review-order-quantity-value-{other_id}")).to_have_text("1")
    await expect(page.get_by_test_id("review-order-line-total-prod-desk-lamp")).to_have_text(
      "$64.00" if product_id == "prod-desk-lamp" else "$32.00")
    await expect(page.get_by_test_id("review-order-line-total-prod-notebook-set")).to_have_text(
      "$36.00" if product_id == "prod-notebook-set" else "$18.00")
    await expect(page.get_by_test_id("cart-summary-total")).to_have_text(
      "$87.00" if product_id == "prod-desk-lamp" else "$73.00")
    await expect(page.get_by_test_id("review-payment-card")).to_have_text("Card ending in 4242")
    await expect(page.get_by_test_id("review-shipping-full-name")).to_have_text("Jordan Lee")
    await trigger.click()
    await expect(dialog.get_by_test_id("review-quantity-draft")).to_have_text("2")
    await expect(dialog.get_by_role("heading", level=2)).to_have_text(f"Edit {selected} quantity")
    await decrease.click()
    await dialog.get_by_role("button", name="Save").click()
    await expect(page.get_by_test_id("cart-summary-total")).to_have_text("$55.00")
    return result

  def run(profile, selected, product_id, heading, run_dir=None):
    return asyncio.run(_with_checkout_page(
      lambda page: exercise(page, selected=selected, product_id=product_id,
                            heading=heading, run_dir=run_dir), profile=profile))

  clean = run(None, "Desk lamp", "prod-desk-lamp", "Edit Desk lamp quantity", tmp_path / "clean")
  seeded = run("checkout-co-sem-141", "Desk lamp", "prod-desk-lamp",
               "Edit Notebook set quantity", tmp_path / "seeded")
  other = run(None, "Notebook set", "prod-notebook-set", "Edit Notebook set quantity")
  seeded_other = run("checkout-co-sem-141", "Notebook set", "prod-notebook-set",
                     "Edit Notebook set quantity")
  assert clean[0] == seeded[0] == other[0] == seeded_other[0]
  differences, _, errors = compare_dom(clean[1], seeded[1])
  assert not errors
  assert [difference.to_dict() for difference in differences] == [{
    "path": "testid:review-quantity-editor-heading>#text[0]", "kind": "text",
    "field": "value", "clean": "Edit Desk lamp quantity", "seeded": "Edit Notebook set quantity",
  }]
  assert seeded[2] == clean[2].replace(
    'dialog "Edit Desk lamp quantity"', 'dialog "Edit Notebook set quantity"').replace(
    'heading "Edit Desk lamp quantity"', 'heading "Edit Notebook set quantity"')
  assert seeded[1:3] == other[1:3] == seeded_other[1:3]
  assert seeded[4] == other[4] == seeded_other[4]
  # Compare every rendered pixel in the editor and order region. Unrelated
  # controls elsewhere can have minor browser rasterization differences.
  for region in seeded[4]["regions"]:
    x, y = region["x"], region["y"]
    box = (max(0, int(x)), max(0, int(y)),
           min(VIEWPORT["width"], int(x + region["width"] + 1)),
           min(VIEWPORT["height"], int(y + region["height"] + 1)))
    assert ImageChops.difference(seeded[3].crop(box), other[3].crop(box)).getbbox() is None
    assert ImageChops.difference(other[3].crop(box), seeded_other[3].crop(box)).getbbox() is None


SYNTHETIC_VISA = "4242424242424242"
SYNTHETIC_MASTERCARD = "5555555555594242"


def test_co_sem_142_submitted_payment_retains_only_summary():
  probe = """
import { getSubmittedPayment } from './src/state/paymentSummary.js';
const numbers = JSON.parse(process.argv[1]);
console.log(JSON.stringify(numbers.map(cardNumber => getSubmittedPayment({
  cardholder: ' Jordan Lee ', cardNumber, expiry: ' 12/30 ', securityCode: '123'
}))));
"""
  cases = [
    (SYNTHETIC_VISA, "Visa", "4242"),
    (SYNTHETIC_MASTERCARD, "Mastercard", "4242"),
    ("4242 4242 4242 4242", "Visa", "4242"),
    ("2221-0000-0000-4242", "Mastercard", "4242"),
    ("2720000000004242", "Mastercard", "4242"),
    ("2721000000004242", None, "4242"),
    ("9999999999994242", None, "4242"),
    ("4", None, "4"),
    ("invalid 4242424242424242", None, "4242"),
  ]
  result = subprocess.run(
    ["node", "--input-type=module", "-e", probe, json.dumps([number for number, _, _ in cases])],
    cwd=CHECKOUT_DIR, capture_output=True, text=True, check=True,
  )
  assert json.loads(result.stdout) == [
    {"cardholder": "Jordan Lee", "cardLastFour": last_four, "expiry": "12/30", "cardBrand": brand}
    for _, brand, last_four in cases
  ]


def test_co_sem_142_registration():
  registry = load_benchmark_registry(REPO_ROOT / "benchmarks/registry/benchmark-case-registry.json")
  variant = next(item for item in registry["variants"] if item["variant_id"] == "co-sem-142")
  assert variant["profile"] == "checkout-co-sem-142"
  assert variant["candidate_type"] == "heading-not-descriptive"
  assert variant["graph_context_needed"] == "required"
  assert variant["transition_direction"] == "backward"
  assert variant["expected_incoming_transition"]["source_benchmark_state_ids"] == ["CO-S004"]
  assert variant["expected_incoming_transition"]["action"]["accessible_name"] == "Continue to review"
  assert variant["expected_state"] == {"benchmark_state_ids": ["CO-S005"], "routes": ["/checkout/review"]}
  assert variant["mutation_targets"] == [{
    "subject": "checkout.review.paymentMethod.visaHeading", "mutation_property": "visible_text",
  }]
  with (REPO_ROOT / "benchmarks/case-tracker.csv").open(encoding="utf-8-sig", newline="") as handle:
    rows = [row for row in csv.DictReader(handle) if row["case_id"] == "co-sem-142"]
  assert len(rows) == 1 and rows[0]["status"] == "implemented"
  assert "transition-direction: backward" in rows[0]["notes"]


def test_co_sem_142_card_brand_backward_dependency(tmp_path):
  async def exercise(page, *, number, heading, run_dir=None):
    await _complete_checkout_to_payment(page)
    await _fill_testid_values(page, {**VALID_PAYMENT_VALUES, "payment-card-number": number})
    for test_id, value in {**VALID_PAYMENT_VALUES, "payment-card-number": number}.items():
      await expect(page.get_by_test_id(test_id)).to_have_value(value)
    await expect(page.locator("#payment-form-heading")).to_have_text("Payment method")
    source = await page.content()
    selector = '[data-testid="continue-to-review"]'
    if run_dir is not None:
      recorder = FocusedRunRecorder(
        run_dir=run_dir, app_name="checkout-flow", benchmark_name="checkout-flow",
        source_script="tests/test_checkout_table_headers.py",
      )
      await recorder.capture_page_state(page, FocusedStateSpec(
        benchmark_state_id="CO-S004", focused_state_name="payment-populated",
        action_path=["complete address", "fill synthetic payment form"],
        key_validated_selectors=['[data-testid="payment-card-number"]', selector],
      ))
      source_context = json.loads((run_dir / "states/state_0000/accessibility_context.json").read_text("utf-8"))
      card = next(control for control in source_context["form_controls"] if control.get("name") == "cardNumber")
      assert card["current_value"] == number
      assert number in (run_dir / "states/state_0000/dom.html").read_text("utf-8")
    target = page.locator(selector)
    action = await capture_focused_transition_trigger(target, action_type="click", selector=selector)
    assert action["accessible_name"] == "Continue to review"
    await target.click()
    await page.wait_for_url("**/checkout/review")
    summary = page.get_by_test_id("review-payment-summary")
    await expect(summary.get_by_role("heading", level=2)).to_have_text(heading)
    await expect(summary).to_have_accessible_name(heading)
    await expect(page.get_by_test_id("review-payment-card")).to_have_text("Card ending in 4242")
    await expect(page.get_by_test_id("review-payment-cardholder")).to_have_text("Jordan Lee")
    await expect(page.get_by_test_id("review-payment-expiry")).to_have_text("12/30")
    await expect(page.get_by_test_id("payment-card-number")).to_have_count(0)
    await expect(page.get_by_test_id("payment-security-code")).to_have_count(0)
    await expect(page.get_by_test_id("cart-summary-total")).to_have_text("$37.00")
    await expect(page.get_by_test_id("review-shipping-full-name")).to_have_text("Jordan Lee")
    await expect(page.get_by_test_id("review-place-order")).to_be_enabled()
    await expect(page.locator("main > .route-heading h1")).to_be_focused()
    html = await page.content()
    ax = await page.locator("body").aria_snapshot()
    assert number not in html and number not in ax
    await page.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
    with Image.open(io.BytesIO(await page.screenshot(full_page=True, animations="disabled"))) as screenshot:
      pixels = screenshot.convert("RGB")
    if run_dir is not None:
      await recorder.capture_page_state(page, FocusedStateSpec(
        benchmark_state_id="CO-S005", focused_state_name="review",
        parent_focused_state_name="payment-populated", transition_text="activate Continue to review",
        transition_trigger=action, action_path=["complete address", "fill synthetic payment form", "activate Continue to review"],
        key_validated_selectors=['[data-testid="review-payment-summary"]'],
      ))
      recorder.write_run_artifacts()
      edges = json.loads((run_dir / "transitions.json").read_text("utf-8"))
      assert len(edges) == 1 and (edges[0]["from"], edges[0]["to"]) == ("state_0000", "state_0001")
      assert edges[0]["action"]["primary_trigger"] == action
      for filename in ("dom.html", "aria_snapshot.json", "accessibility_context.json"):
        assert number not in (run_dir / "states/state_0001" / filename).read_text("utf-8")
    # Quantity editing remains correct in this profile and does not change the payment summary.
    edit = page.get_by_test_id("review-edit-quantity-prod-desk-lamp")
    await edit.click()
    editor = page.get_by_test_id("review-quantity-editor")
    await expect(editor).to_have_accessible_name("Edit Desk lamp quantity")
    await editor.get_by_role("button", name="Increase quantity").click()
    await editor.get_by_role("button", name="Save").click()
    await expect(page.get_by_test_id("cart-summary-total")).to_have_text("$69.00")
    await expect(summary).to_have_accessible_name(heading)
    return source, html, ax, pixels

  def run(profile, number, heading, run_dir=None):
    return asyncio.run(_with_checkout_page(
      lambda page: exercise(page, number=number, heading=heading, run_dir=run_dir),
      profile=profile))

  clean = run(None, SYNTHETIC_VISA, "Payment method: Visa", tmp_path / "clean")
  seeded = run("checkout-co-sem-142", SYNTHETIC_VISA, "Payment method: Mastercard", tmp_path / "seeded")
  other = run(None, SYNTHETIC_MASTERCARD, "Payment method: Mastercard")
  seeded_other = run("checkout-co-sem-142", SYNTHETIC_MASTERCARD, "Payment method: Mastercard")
  unknown = "9999999999994242"
  clean_unknown = run(None, unknown, "Payment method")
  seeded_unknown = run("checkout-co-sem-142", unknown, "Payment method")
  assert clean[0] == seeded[0]
  differences, _, errors = compare_dom(clean[1], seeded[1])
  assert not errors
  assert [difference.to_dict() for difference in differences] == [{
    "path": "testid:review-payment-heading>#text[0]", "kind": "text",
    "field": "value", "clean": "Payment method: Visa", "seeded": "Payment method: Mastercard",
  }]
  assert seeded[2] == clean[2].replace(
    'region "Payment method: Visa"', 'region "Payment method: Mastercard"').replace(
    'heading "Payment method: Visa"', 'heading "Payment method: Mastercard"')
  assert seeded[1:3] == other[1:3] == seeded_other[1:3]
  assert clean_unknown[:3] == seeded_unknown[:3]
  assert ImageChops.difference(seeded[3], other[3]).getbbox() is None
  assert ImageChops.difference(other[3], seeded_other[3]).getbbox() is None
