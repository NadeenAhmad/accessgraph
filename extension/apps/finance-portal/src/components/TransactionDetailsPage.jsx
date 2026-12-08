import { formatDate, formatSignedAmount, getPendingTransaction } from "../data/fixtures.js";
import { AppLink } from "./AppLink.jsx";

export function TransactionDetailsPage({ onNavigate, transactionId }) {
  const transaction = getPendingTransaction(transactionId);

  if (!transaction) {
    return (
      <div className="page transaction-details-page">
        <h1 tabIndex={-1}>Transaction details</h1>
        <p>This transaction could not be found.</p>
      </div>
    );
  }

  return (
    <div className="page transaction-details-page">
      <h1 tabIndex={-1}>{transaction.description}</h1>
      <dl className="summary" data-testid="transaction-details">
        <div><dt>Date</dt><dd data-testid="detail-date">{formatDate(transaction.date)}</dd></div>
        <div><dt>Amount</dt><dd data-testid="detail-amount">{formatSignedAmount(transaction.amount)} euros</dd></div>
        <div><dt>Category</dt><dd>{transaction.category}</dd></div>
        <div><dt>Status</dt><dd>Pending</dd></div>
      </dl>
      <p>
        <AppLink to="/transactions?account=everyday" onNavigate={onNavigate} data-testid="back-to-transactions">
          Back to transactions
        </AppLink>
      </p>
    </div>
  );
}
