import { getFinanceEffect } from "../benchmark/effects.js";
import { FINANCE_SUBJECTS } from "../benchmark/subjects.js";
import { AppLink } from "./AppLink.jsx";

const NAV_ITEMS = [
  { routeId: "accounts", to: "/accounts", label: { en: "Accounts", de: "Konten" } },
  { routeId: "transactions", to: "/transactions?account=everyday", label: { en: "Transactions", de: "Umsätze" } },
  { routeId: "transfer", to: "/transfer", label: { en: "Transfer", de: "Überweisung" } },
  { routeId: "statements", to: "/statements", label: { en: "Statements", de: "Kontoauszüge" } },
  { routeId: "profile", to: "/profile", label: { en: "Profile", de: "Profil" } },
  { routeId: "help", to: "/help", label: { en: "Help", de: "Hilfe" } },
];

const SECTION_FOR_ROUTE = {
  transferReview: "transfer",
  transferSent: "transfer",
  transactionDetails: "transactions",
};

export function AppHeader({ benchmarkEffects, routeId, displayLanguage, onNavigate }) {
  const navName = getFinanceEffect(
    benchmarkEffects,
    FINANCE_SUBJECTS.navigation.primary.id,
    "accessibleName",
    displayLanguage === "de" ? "Hauptmenü" : "Main",
  );
  const activeSection = SECTION_FOR_ROUTE[routeId] ?? routeId;

  return (
    <header className="app-header">
      <a className="skip-link" href="#main-content">
        {displayLanguage === "de" ? "Zum Inhalt springen" : "Skip to main content"}
      </a>
      <p className="brand">
        <AppLink to="/accounts" onNavigate={onNavigate} data-testid="brand-link">
          Fennick Bank
        </AppLink>
      </p>
      <nav aria-label={navName} data-testid={FINANCE_SUBJECTS.navigation.primary.testId}>
        <ul className="nav-list">
          {NAV_ITEMS.map((item) => (
            <li key={item.routeId}>
              <AppLink
                to={item.to}
                onNavigate={onNavigate}
                aria-current={activeSection === item.routeId ? "page" : undefined}
                data-testid={`nav-${item.routeId}`}
              >
                {item.label[displayLanguage] ?? item.label.en}
              </AppLink>
            </li>
          ))}
        </ul>
      </nav>
    </header>
  );
}
