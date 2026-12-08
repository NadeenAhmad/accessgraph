import { useEffect, useRef, useState } from "react";
import { getFinanceEffect } from "../benchmark/effects.js";
import { FINANCE_SUBJECTS } from "../benchmark/subjects.js";
import { ACCOUNTS, SPENDING_VIEWS, formatEuros } from "../data/fixtures.js";
import { AppLink } from "./AppLink.jsx";

const S = FINANCE_SUBJECTS.accounts;

const VIEW_OPTIONS = [
  ["monthly", "Monthly"],
  ["yearly", "Yearly"],
];

const CARD_RESULTS = {
  frozen: {
    status: "Card frozen",
    note: "Payments with this card are paused. You can unfreeze it at any time.",
  },
  cancelled: {
    status: "Card cancelled",
    note: "Card cancelled, a replacement card has been ordered.",
  },
};

export function AccountsPage({ benchmarkEffects, onNavigate }) {
  const [view, setView] = useState("monthly");
  const [cardState, setCardState] = useState("active");

  const effect = (subject, property, cleanValue) =>
    getFinanceEffect(benchmarkEffects, subject.id, property, cleanValue);

  const sectionsNavName = effect(
    FINANCE_SUBJECTS.navigation.accountSections,
    "accessibleName",
    "Account sections",
  );
  const offersName = effect(S.offersRegion, "accessibleName", "Offers");
  const spendingHeading = effect(S.spendingHeading, "text", "Spending by category");
  const incomeHeading = effect(S.incomeHeading, "text", "Income by month");
  // The view shown for each selected option; clean behavior shows the selected view.
  const yearlyResultView = effect(S.viewYearly, "resultView", "yearly");
  const shownView = view === "yearly" ? yearlyResultView : view;
  // Which option is exposed as checked. Clean: the current selection.
  const checkedView =
    effect(S.viewSwitch, "ariaCheckedSource", "currentSelection") === "initialSelection"
      ? "monthly"
      : view;
  const spending = SPENDING_VIEWS[shownView];
  const spendingAlt = shownView === "monthly"
    ? effect(S.spendingChart, "alt", spending.alt)
    : effect(S.spendingChart, "yearlyAlt", spending.alt);
  const progressValue = effect(S.savingsProgress, "ariaValueNow", 75);
  const freezeResult = effect(S.freezeCard, "activationResult", "frozen");

  return (
    <div className="page accounts-page">
      <h1 tabIndex={-1}>Accounts overview</h1>

      <nav
        aria-label={sectionsNavName}
        className="sub-nav"
        data-testid={FINANCE_SUBJECTS.navigation.accountSections.testId}
      >
        <ul>
          <li><a href="#your-accounts">Your accounts</a></li>
          <li><a href="#spending">Spending</a></li>
          <li><a href="#income">Income</a></li>
          <li><a href="#savings-goal">Savings goal</a></li>
          <li><a href="#card">Card</a></li>
          <li>
            <AppLink
              to="/statements"
              activationTarget={effect(S.sectionsStatementsLink, "activationTarget", "/statements")}
              onNavigate={onNavigate}
              data-testid={S.sectionsStatementsLink.testId}
            >
              Statements
            </AppLink>
          </li>
        </ul>
      </nav>

      <section id="your-accounts" aria-labelledby="your-accounts-heading">
        <h2 id="your-accounts-heading">Your accounts</h2>
        <ul className="account-list">
          {ACCOUNTS.map((account) => (
            <li key={account.id} className="account-card" data-testid={`account-${account.id}`}>
              <h3>{account.name}</h3>
              <p>Account ending {account.ending}</p>
              <p className="balance">{formatEuros(account.balance)} euros available</p>
              <AppLink
                to={`/transactions?account=${account.id}`}
                onNavigate={onNavigate}
              >
                View {account.name.toLowerCase()} transactions
              </AppLink>
            </li>
          ))}
        </ul>
        <AccountActions renameOpensDialog={effect(S.renameAction, "opensDialog", "rename")} />
      </section>

      <section aria-label={offersName} className="offers" data-testid={S.offersRegion.testId}>
        <h2>Cashback and savings offers</h2>
        <ul>
          <li>
            <strong>5 percent cashback</strong> at partner supermarkets when you
            pay with your Fennick debit card until 30 April 2026.
          </li>
          <li>
            <strong>2.5 percent bonus interest</strong> for three months when you
            open a new savings goal.
          </li>
        </ul>
      </section>

      <section id="spending" aria-labelledby="spending-heading">
        <h2 id="spending-heading" data-testid={S.spendingHeading.testId}>{spendingHeading}</h2>
        <div className="view-switch">
          <span id="view-switch-label">View</span>
          {/* Segmented control: a custom radio group with roving focus. */}
          <div
            role="radiogroup"
            aria-labelledby="view-switch-label"
            className="segmented"
            data-testid={S.viewSwitch.testId}
          >
            {VIEW_OPTIONS.map(([value, label], index) => (
              <button
                key={value}
                type="button"
                role="radio"
                aria-checked={checkedView === value}
                className={view === value ? "is-selected" : undefined}
                tabIndex={view === value ? 0 : -1}
                aria-controls="spending-chart"
                onClick={() => setView(value)}
                onKeyDown={(event) => {
                  const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[event.key];
                  if (!step) return;
                  event.preventDefault();
                  const next = VIEW_OPTIONS[(index + step + VIEW_OPTIONS.length) % VIEW_OPTIONS.length][0];
                  setView(next);
                  event.currentTarget.parentElement.querySelector(`[data-testid="view-${next}"]`)?.focus();
                }}
                data-testid={`view-${value}`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
        <figure id="spending-chart" className="chart" data-testid="spending-chart">
          <img
            src={spending.image}
            alt={spendingAlt}
            width="240"
            height="240"
            data-testid={S.spendingChart.testId}
          />
          <figcaption data-testid="spending-chart-caption">{spending.caption}</figcaption>
          <ul className="chart-legend" data-testid="spending-legend">
            {spending.legend.map(([category, percent]) => (
              <li key={category}>{category}: {percent} percent</li>
            ))}
          </ul>
        </figure>
      </section>

      <section id="income" aria-labelledby="income-heading">
        <h2 id="income-heading" data-testid={S.incomeHeading.testId}>{incomeHeading}</h2>
        <figure className="chart">
          <img
            src="/images/income-by-month.svg"
            alt={effect(S.incomeChart, "alt", "Income by month; March is highest at 2,831 euros.")}
            width="320"
            height="200"
            data-testid={S.incomeChart.testId}
          />
          <figcaption>January to March 2026</figcaption>
        </figure>
      </section>

      <section id="savings-goal" aria-labelledby="savings-goal-heading">
        <h2 id="savings-goal-heading">Savings goal</h2>
        <p id="savings-goal-name">Holiday fund</p>
        <div
          role="progressbar"
          aria-labelledby="savings-goal-name"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={progressValue}
          aria-valuetext="750 of 1,000 euros"
          className="progress"
          data-testid={S.savingsProgress.testId}
        >
          <span className="progress-fill" style={{ width: "75%" }} />
        </div>
        <p data-testid="savings-goal-text">750 of 1,000 euros (75 percent)</p>
      </section>

      <section id="card" aria-labelledby="card-heading">
        <h2 id="card-heading">Debit card</h2>
        <p>Visa debit card ending 4821</p>
        {cardState === "active" ? (
          <>
            <p data-testid="card-status">Status: Active</p>
            <button
              type="button"
              onClick={() => setCardState(freezeResult)}
              data-testid={S.freezeCard.testId}
            >
              Freeze card
            </button>
          </>
        ) : (
          <div data-testid="card-result">
            <p role="status" data-testid="card-status">{CARD_RESULTS[cardState].status}</p>
            <p>{CARD_RESULTS[cardState].note}</p>
            {cardState === "frozen" ? (
              <button type="button" onClick={() => setCardState("active")} data-testid="unfreeze-card">
                Unfreeze card
              </button>
            ) : null}
          </div>
        )}
      </section>
    </div>
  );
}

function AccountActions({ renameOpensDialog }) {
  const [open, setOpen] = useState(false);
  const [dialog, setDialog] = useState(null);
  const [status, setStatus] = useState("");
  const buttonRef = useRef(null);
  const firstItemRef = useRef(null);
  const dialogRef = useRef(null);

  useEffect(() => {
    if (open) firstItemRef.current?.focus();
  }, [open]);

  useEffect(() => {
    if (dialog) dialogRef.current?.querySelector("input, button")?.focus();
  }, [dialog]);

  function choose(nextDialog) {
    setOpen(false);
    setDialog(nextDialog);
  }

  function closeDialog(message = "") {
    setDialog(null);
    setStatus(message);
    buttonRef.current?.focus();
  }

  function itemProps(nextDialog, testId) {
    return {
      role: "menuitem",
      tabIndex: -1,
      onClick: () => choose(nextDialog),
      onKeyDown: (event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          choose(nextDialog);
        } else if (event.key === "Escape") {
          setOpen(false);
          buttonRef.current?.focus();
        }
      },
      "data-testid": testId,
    };
  }

  return (
    <div className="menu-wrapper" data-testid="account-actions">
      <button
        type="button"
        ref={buttonRef}
        id="account-actions-button"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls="account-actions-menu"
        onClick={() => setOpen((value) => !value)}
        data-testid="account-actions-button"
      >
        More actions
      </button>
      <ul id="account-actions-menu" role="menu" aria-labelledby="account-actions-button" hidden={!open}>
        <li ref={firstItemRef} {...itemProps(renameOpensDialog, "action-rename")}>Rename account</li>
        <li {...itemProps("close", "action-close")}>Close account</li>
      </ul>
      {dialog === "rename" ? (
        <div role="dialog" aria-modal="true" aria-labelledby="rename-title" ref={dialogRef} className="dialog" data-testid="rename-dialog">
          <h2 id="rename-title">Rename account</h2>
          <label htmlFor="account-name">Account name</label>
          <input id="account-name" type="text" defaultValue="Everyday account" />
          <button type="button" onClick={() => closeDialog("Account name saved.")}>Save name</button>
          <button type="button" onClick={() => closeDialog()}>Cancel</button>
        </div>
      ) : null}
      {dialog === "close" ? (
        <div role="dialog" aria-modal="true" aria-labelledby="close-title" ref={dialogRef} className="dialog" data-testid="close-dialog">
          <h2 id="close-title">Close account?</h2>
          <p>Closing your Everyday account is permanent. Move your money first.</p>
          <button type="button" onClick={() => closeDialog("Account closure requested.")}>Close account</button>
          <button type="button" onClick={() => closeDialog()}>Cancel</button>
        </div>
      ) : null}
      <p role="status" data-testid="account-actions-status">{status}</p>
    </div>
  );
}
