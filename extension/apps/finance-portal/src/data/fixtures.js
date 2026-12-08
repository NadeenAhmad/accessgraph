// Fixed, fictional data for the Fennick Bank benchmark app. No randomness.

export const BANK_NAME = "Fennick Bank";

export const ACCOUNTS = Object.freeze([
  Object.freeze({
    id: "everyday",
    name: "Everyday account",
    ending: "4567",
    balance: 600,
  }),
  Object.freeze({
    id: "savings",
    name: "Savings account",
    ending: "8812",
    balance: 2450,
  }),
]);

export function getAccount(accountId) {
  return ACCOUNTS.find((account) => account.id === accountId) ?? null;
}

function tx(id, date, description, category, amount) {
  return Object.freeze({ id, date, description, category, amount });
}

export const COMPLETED_TRANSACTIONS = Object.freeze({
  everyday: Object.freeze([
    tx("e30", "2026-03-30", "Coffee at Bean There", "Eating out", -3.8),
    tx("e29", "2026-03-29", "Supermarket Krone", "Groceries", -54.2),
    tx("e28", "2026-03-28", "Salary Halvorsen GmbH", "Income", 2650),
    tx("e27", "2026-03-27", "City Transit monthly pass", "Transport", -49),
    tx("e26", "2026-03-26", "Coffee at Bean There", "Eating out", -4.1),
    tx("e25", "2026-03-25", "Electricity Stadtwerke", "Utilities", -72.4),
    tx("e24", "2026-03-24", "Bookshop Seitenweise", "Shopping", -18.9),
    tx("e23", "2026-03-23", "Supermarket Krone", "Groceries", -38.75),
    tx("e22", "2026-03-22", "Rent Lindenhof", "Housing", -820),
    tx("e21", "2026-03-21", "Pharmacy Adler", "Health", -12.3),
    tx("e20", "2026-03-20", "Train ticket Stuttgart to Ulm", "Travel", -24.9),
    tx("e19", "2026-03-19", "Restaurant Olive", "Eating out", -36.5),
    tx("e18", "2026-03-18", "Supermarket Krone", "Groceries", -61.1),
    tx("e17", "2026-03-17", "Mobile phone Telnet", "Utilities", -19.99),
    tx("e16", "2026-03-16", "Coffee at Bean There", "Eating out", -3.6),
    tx("e15", "2026-03-15", "Refund Sportwelt", "Shopping", 29.95),
    tx("e14", "2026-03-14", "Cinema Lichtspiel", "Entertainment", -11.5),
    tx("e13", "2026-03-13", "Bakery Sonnenkorn", "Groceries", -6.4),
    tx("e12", "2026-03-12", "Fuel station Nord", "Transport", -58.3),
    tx("e11", "2026-03-11", "Gym Kraftwerk", "Health", -29),
    tx("e10", "2026-03-10", "Supermarket Krone", "Groceries", -47.85),
    tx("e09", "2026-03-09", "Streaming Filmkiste", "Entertainment", -9.99),
    tx("e08", "2026-03-08", "Hardware store Werkbank", "Shopping", -23.4),
    tx("e07", "2026-03-07", "Interest payment", "Income", 1.25),
    tx("e06", "2026-03-06", "Restaurant Olive", "Eating out", -28),
    tx("e05", "2026-03-05", "Water Stadtwerke", "Utilities", -21.6),
    tx("e04", "2026-03-04", "Supermarket Krone", "Groceries", -52.15),
    tx("e03", "2026-03-03", "Taxi Rapid", "Transport", -16.2),
    tx("e02", "2026-03-02", "Flower shop Bluete", "Shopping", -14),
    tx("e01", "2026-03-01", "Transfer from savings", "Income", 150),
  ]),
  savings: Object.freeze([
    tx("s06", "2026-03-31", "Interest payment", "Income", 4.1),
    tx("s05", "2026-03-15", "Monthly saving", "Savings", 250),
    tx("s04", "2026-03-01", "Transfer to everyday account", "Transfer", -150),
    tx("s03", "2026-02-28", "Interest payment", "Income", 3.95),
    tx("s02", "2026-02-15", "Monthly saving", "Savings", 200),
    tx("s01", "2026-01-15", "Monthly saving", "Savings", 200),
  ]),
});

export const PENDING_TRANSACTIONS = Object.freeze({
  everyday: Object.freeze([
    tx("p02", "2026-03-31", "Coffee Corner", "Eating out", -4.5),
    tx("p01", "2026-03-30", "Bakery Lane", "Groceries", -6.2),
  ]),
  savings: Object.freeze([]),
});

export function getPendingTransaction(transactionId) {
  return Object.values(PENDING_TRANSACTIONS).flat().find((row) => row.id === transactionId) ?? null;
}

export const FAILED_TRANSACTIONS = Object.freeze({
  everyday: Object.freeze([
    tx("f01", "2026-03-29", "Transfer to L. Brandt", "Transfer", -120),
  ]),
  savings: Object.freeze([]),
});

export const REGULAR_PAYMENTS = Object.freeze([
  Object.freeze({ id: "rent", label: "Rent", payee: "Lindenhof", account: "40011223", amount: "820" }),
  Object.freeze({ id: "gym", label: "Gym membership", payee: "Kraftwerk", account: "55667788", amount: "29" }),
]);

export function getRegularPayment(paymentId) {
  return REGULAR_PAYMENTS.find((payment) => payment.id === paymentId) ?? null;
}

export const TRANSACTIONS_PER_PAGE = 10;
export const SIMULATED_LOAD_MS = 300;

export const SPENDING_VIEWS = Object.freeze({
  monthly: Object.freeze({
    caption: "This month",
    image: "/images/spending-month.svg",
    alt: "Spending by category; Groceries is the largest share at 40 percent.",
    legend: Object.freeze([
      ["Groceries", 40],
      ["Transport", 20],
      ["Eating out", 15],
      ["Utilities", 15],
      ["Travel", 10],
    ]),
  }),
  yearly: Object.freeze({
    caption: "This year",
    image: "/images/spending-year.svg",
    alt: "Spending by category this year; Groceries is the largest share at 35 percent.",
    legend: Object.freeze([
      ["Groceries", 35],
      ["Transport", 20],
      ["Travel", 20],
      ["Utilities", 15],
      ["Eating out", 10],
    ]),
  }),
});

export const STATEMENT_MONTHS = Object.freeze([
  Object.freeze({ key: "jan", name: "January", number: "01" }),
  Object.freeze({ key: "feb", name: "February", number: "02" }),
  Object.freeze({ key: "mar", name: "March", number: "03" }),
]);

export const STATEMENT_SUMMARY = Object.freeze({
  everyday: Object.freeze({
    jan: Object.freeze({ in: "2,400.00", out: "1,950.30" }),
    feb: Object.freeze({ in: "2,400.00", out: "2,105.75" }),
    mar: Object.freeze({ in: "2,831.20", out: "1,622.12" }),
  }),
  savings: Object.freeze({
    jan: Object.freeze({ in: "200.00", out: "0.00" }),
    feb: Object.freeze({ in: "203.95", out: "40.00" }),
    mar: Object.freeze({ in: "254.10", out: "150.00" }),
  }),
});

export const STATEMENT_DOWNLOADS = Object.freeze([
  Object.freeze({ month: "January", number: "01" }),
  Object.freeze({ month: "February", number: "02" }),
  Object.freeze({ month: "March", number: "03" }),
  Object.freeze({ month: "April", number: "04" }),
]);

export const TRANSFER_REFERENCE = "FB-2026-000481";

export function formatEuros(value) {
  return Math.abs(value).toLocaleString("en-GB", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

export function formatSignedAmount(value) {
  return `${value < 0 ? "-" : "+"}${formatEuros(value)}`;
}

export function formatDate(isoDate) {
  const [year, month, day] = isoDate.split("-").map(Number);
  const months = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
  ];
  return `${day} ${months[month - 1]} ${year}`;
}
