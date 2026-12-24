function inferCardBrand(input, digits) {
  // This is a display hint for the simulated checkout, not card validation.
  if (!/^[\d\s-]+$/.test(input)) {
    return null;
  }
  if (/^4(?:\d{12}|\d{15}|\d{18})$/.test(digits)) {
    return "Visa";
  }
  const prefix = Number(digits.slice(0, 4));
  if (digits.length === 16 && (/^5[1-5]/.test(digits) || (prefix >= 2221 && prefix <= 2720))) {
    return "Mastercard";
  }
  return null;
}

export function getSubmittedPayment(values) {
  const digits = values.cardNumber.replace(/\D/g, "");
  return {
    cardholder: values.cardholder.trim(),
    cardLastFour: digits.slice(-4),
    expiry: values.expiry.trim(),
    cardBrand: inferCardBrand(values.cardNumber, digits),
  };
}
