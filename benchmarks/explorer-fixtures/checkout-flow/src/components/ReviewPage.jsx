import { useEffect, useRef, useState } from "react";
import { CartSummary } from "./CartSummary.jsx";
import { CheckoutProgress } from "./CheckoutProgress.jsx";
import { MAX_QUANTITY } from "../data/fixtures.js";
import {
  CHECKOUT_HEADING_TARGETS,
  getHeadingTextOverride,
} from "../benchmark/effects/headingEffects.js";
import {
  CHECKOUT_REVIEW_TABLE_TARGETS,
  getReviewTableHeaderAssociationOverride,
  resolveReviewEffects,
} from "../benchmark/effects/reviewEffects.js";
import { formatCurrency, getCartLineItems } from "../state/cartStore.js";

const REVIEW_ORDER_CELL_TARGETS_BY_PRODUCT_ID = Object.freeze({
  "prod-desk-lamp": Object.freeze({
    quantity: CHECKOUT_REVIEW_TABLE_TARGETS.deskLampQuantityCell,
    lineTotal: CHECKOUT_REVIEW_TABLE_TARGETS.deskLampLineTotalCell,
  }),
  "prod-notebook-set": Object.freeze({
    lineTotal: CHECKOUT_REVIEW_TABLE_TARGETS.notebookSetLineTotalCell,
  }),
});

export function ReviewPage({
  cartItems,
  activeSeeds = [],
  headingEffects,
  caseFeatures = {},
  onUpdateQuantity,
  submittedAddress,
  submittedPayment,
  onReturnToAddress,
  onReturnToPayment,
}) {
  const lineItems = getCartLineItems(cartItems);
  const reviewEffects = resolveReviewEffects(activeSeeds);
  const [quantityEdit, setQuantityEdit] = useState(null);
  const editingItem = lineItems.find((item) => item.id === quantityEdit?.productId);

  function openQuantityEditor(item) {
    const notebook = lineItems.find((line) => line.id === "prod-notebook-set");
    const eligible = lineItems.length === 2
      && item.id === "prod-desk-lamp"
      && notebook?.quantity === item.quantity;
    setQuantityEdit({
      productId: item.id,
      headingOverride: eligible
        ? getHeadingTextOverride(headingEffects, CHECKOUT_HEADING_TARGETS.reviewDeskLampQuantityHeading)
        : undefined,
    });
  }

  if (!submittedAddress) {
    return (
      <div className="checkout-step-route">
        <CheckoutProgress currentStep="review" />
        <div className="route-layout route-layout-with-aside">
          <section className="review-section" aria-labelledby="review-address-missing-heading">
            <div className="section-heading">
              <h2 id="review-address-missing-heading">Shipping address needed</h2>
              <p>Enter a shipping address before reviewing your order.</p>
            </div>
            <button
              type="button"
              className="primary-action"
              data-testid="review-return-to-address"
              onClick={onReturnToAddress}
            >
              Enter shipping address
            </button>
          </section>
          <aside className="route-aside" aria-label="Order totals">
            <CartSummary cartItems={cartItems} />
          </aside>
        </div>
      </div>
    );
  }

  if (!submittedPayment) {
    return (
      <div className="checkout-step-route">
        <CheckoutProgress currentStep="review" />
        <div className="route-layout route-layout-with-aside">
          <section className="review-section" aria-labelledby="review-payment-missing-heading">
            <div className="section-heading">
              <h2 id="review-payment-missing-heading">Payment method needed</h2>
              <p>Add payment details before reviewing your order.</p>
            </div>
            <button
              type="button"
              className="primary-action"
              data-testid="review-return-to-payment"
              onClick={onReturnToPayment}
            >
              Enter payment method
            </button>
          </section>
          <aside className="route-aside" aria-label="Order totals">
            <CartSummary cartItems={cartItems} />
          </aside>
        </div>
      </div>
    );
  }

  const ReviewContent = reviewEffects.reviewContentElement ?? "div";
  const deliveryInstructions = submittedAddress.deliveryInstructions?.trim();
  const cardBrand = caseFeatures.cardType ? submittedPayment.cardBrand : null;
  const paymentHeading = cardBrand
    ? `Payment method: ${cardBrand}`
    : "Payment method";
  const paymentHeadingOverride = cardBrand === "Visa"
    ? getHeadingTextOverride(headingEffects, CHECKOUT_HEADING_TARGETS.reviewVisaPaymentHeading)
    : undefined;

  return (
    <ReviewContent
      className="checkout-step-route"
      aria-label={reviewEffects.reviewContentLabel}
      data-testid="checkout-review-content"
    >
      <CheckoutProgress currentStep="review" />

      <div className="route-layout route-layout-with-aside">
        <div className="review-main">
          <section
            className="review-section"
            aria-labelledby="review-shipping-heading"
            data-testid="review-shipping-summary"
          >
            <div className="section-heading">
              <h2 id="review-shipping-heading">Shipping address</h2>
              <p>Review the submitted shipping details.</p>
            </div>

            <address className="summary-lines">
              <span data-testid="review-shipping-full-name">
                {submittedAddress.fullName}
              </span>
              <span data-testid="review-shipping-email">{submittedAddress.email}</span>
              <span data-testid="review-shipping-street">
                {submittedAddress.streetAddress}
              </span>
              <span>
                <span data-testid="review-shipping-city">{submittedAddress.city}</span>
                {", "}
                <span data-testid="review-shipping-state">{submittedAddress.state}</span>
                {" "}
                <span data-testid="review-shipping-postal-code">
                  {submittedAddress.postalCode}
                </span>
              </span>
              <span data-testid="review-shipping-country">
                {submittedAddress.country}
              </span>
            </address>
            {deliveryInstructions ? (
              <dl className="summary-dl review-delivery-instructions">
                <div>
                  <dt>Delivery instructions</dt>
                  <dd data-testid="review-shipping-delivery-instructions">
                    {deliveryInstructions}
                  </dd>
                </div>
              </dl>
            ) : null}
          </section>

          <section
            className="review-section"
            aria-labelledby="review-payment-heading"
            data-testid="review-payment-summary"
          >
            <div className="section-heading">
              <h2
                id="review-payment-heading"
                data-testid={caseFeatures.cardType ? "review-payment-heading" : undefined}
              >
                {paymentHeadingOverride ?? paymentHeading}
              </h2>
              <p>Card information is shown as a short review summary.</p>
            </div>
            <dl className="summary-dl">
              <div>
                <dt>Cardholder</dt>
                <dd data-testid="review-payment-cardholder">
                  {submittedPayment.cardholder}
                </dd>
              </div>
              <div>
                <dt>Card</dt>
                <dd data-testid="review-payment-card">
                  Card ending in {submittedPayment.cardLastFour}
                </dd>
              </div>
              <div>
                <dt>Expiry</dt>
                <dd data-testid="review-payment-expiry">{submittedPayment.expiry}</dd>
              </div>
            </dl>
          </section>

          <section
            className="review-section"
            aria-labelledby="review-order-heading"
            data-testid="review-order-summary"
          >
            <div className="section-heading">
              <h2 id="review-order-heading">Order items</h2>
              <p>Confirm the products included in this checkout.</p>
            </div>

            <table className="review-order-table" data-testid="review-order-table">
              <caption>Product quantities and totals</caption>
              <thead>
                <tr>
                  <th id="review-item-header" scope="col">
                    Item
                  </th>
                  <th id="review-quantity-header" scope="col">
                    Quantity
                  </th>
                  <th id="review-line-total-header" scope="col">
                    Line total
                  </th>
                </tr>
              </thead>
              <tbody>
                {lineItems.map((item) => (
                  <ReviewOrderRow
                    item={item}
                    key={item.id}
                    reviewEffects={reviewEffects}
                    onEdit={caseFeatures.reviewQuantityEditor ? () => openQuantityEditor(item) : undefined}
                  />
                ))}
              </tbody>
            </table>
          </section>
        </div>

        <aside className="route-aside" aria-label="Order totals">
          <CartSummary cartItems={cartItems} />
          <button
            type="button"
            className="primary-action checkout-action"
            data-testid="review-place-order"
          >
            Place order
          </button>
        </aside>
      </div>
      {editingItem ? (
        <QuantityEditor
          item={editingItem}
          headingOverride={quantityEdit.headingOverride}
          onCancel={() => setQuantityEdit(null)}
          onSave={(quantity) => {
            onUpdateQuantity(editingItem.id, quantity);
            setQuantityEdit(null);
          }}
        />
      ) : null}
    </ReviewContent>
  );
}

function QuantityEditor({ item, headingOverride, onCancel, onSave }) {
  const [quantity, setQuantity] = useState(item.quantity);
  const dialogRef = useRef(null);
  const cancelRef = useRef(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    dialog.showModal();
    cancelRef.current.focus();
    return () => {
      if (dialog.open) dialog.close();
    };
  }, []);

  function close(callback) {
    dialogRef.current.close();
    callback();
  }

  return (
    <dialog
      ref={dialogRef}
      className="review-quantity-dialog"
      data-testid="review-quantity-editor"
      aria-labelledby="review-quantity-editor-heading"
      onCancel={(event) => {
        event.preventDefault();
        close(onCancel);
      }}
    >
      <h2 id="review-quantity-editor-heading" data-testid="review-quantity-editor-heading">
        {headingOverride ?? `Edit ${item.name} quantity`}
      </h2>
      <div className="review-quantity-row">
        <span id="review-quantity-editor-label">Quantity</span>
        <div className="quantity-controls" role="group" aria-labelledby="review-quantity-editor-label">
          <button type="button" className="quantity-button" aria-label="Decrease quantity"
            disabled={quantity <= 1} onClick={() => setQuantity((value) => Math.max(1, value - 1))}>
            -
          </button>
          <output className="quantity-output" aria-label="Quantity" data-testid="review-quantity-draft">
            {quantity}
          </output>
          <button type="button" className="quantity-button" aria-label="Increase quantity"
            disabled={quantity >= MAX_QUANTITY} onClick={() => setQuantity((value) => Math.min(MAX_QUANTITY, value + 1))}>
            +
          </button>
        </div>
      </div>
      <div className="dialog-actions">
        <button ref={cancelRef} type="button" className="secondary-action" onClick={() => close(onCancel)}>Cancel</button>
        <button type="button" className="primary-action" onClick={() => close(() => onSave(quantity))}>
          Save
        </button>
      </div>
    </dialog>
  );
}

function ReviewOrderRow({ item, reviewEffects, onEdit }) {
  const rowHeaderId = `review-item-header-${item.id}`;
  const cellTargets = REVIEW_ORDER_CELL_TARGETS_BY_PRODUCT_ID[item.id] ?? {};
  const quantityHeaders = getEffectiveReviewCellHeaders(
    reviewEffects,
    cellTargets.quantity,
    [rowHeaderId, "review-quantity-header"],
  );
  const lineTotalHeaders = getEffectiveReviewCellHeaders(
    reviewEffects,
    cellTargets.lineTotal,
    [rowHeaderId, "review-line-total-header"],
  );

  return (
    <tr data-testid={`review-order-item-${item.id}`}>
      <th
        className="review-order-item-header"
        id={rowHeaderId}
        scope="row"
      >
        <span className="review-order-item-header-content">
          {item.imageSrc ? (
            <img
              className="review-product-image"
              src={item.imageSrc}
              alt={item.imageAlt}
              width="64"
              height="64"
              data-testid={`review-product-image-${item.id}`}
            />
          ) : null}
          <span className="review-order-item-name">{item.name}</span>
        </span>
      </th>
      <td
        className="review-order-number"
        headers={quantityHeaders}
        data-testid={`review-order-quantity-${item.id}`}
      >
        {onEdit ? (
          <>
            <span data-testid={`review-order-quantity-value-${item.id}`}>{item.quantity}</span>{" "}
            <button
              type="button"
              className="secondary-action review-quantity-edit"
              data-testid={`review-edit-quantity-${item.id}`}
              aria-label={`Edit ${item.name} quantity`}
              onClick={onEdit}
            >
              Edit
            </button>
          </>
        ) : (
          item.quantity
        )}
      </td>
      <td
        className="review-order-number"
        headers={lineTotalHeaders}
        data-testid={`review-order-line-total-${item.id}`}
      >
        {formatCurrency(item.lineTotalCents)}
      </td>
    </tr>
  );
}

function getEffectiveReviewCellHeaders(reviewEffects, targetId, normalHeaderIds) {
  const overrideHeaderIds = targetId
    ? getReviewTableHeaderAssociationOverride(reviewEffects, targetId)
    : undefined;
  const headerIds = overrideHeaderIds ?? normalHeaderIds;

  return headerIds.join(" ");
}
