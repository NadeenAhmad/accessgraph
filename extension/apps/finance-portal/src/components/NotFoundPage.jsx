import { AppLink } from "./AppLink.jsx";

export function NotFoundPage({ onNavigate }) {
  return (
    <div className="page not-found-page">
      <h1 tabIndex={-1}>Page not found</h1>
      <p>
        We could not find the page you asked for. Check the web address, or go
        back to your accounts.
      </p>
      <p>
        <AppLink to="/accounts" onNavigate={onNavigate} data-testid="not-found-home">
          Go to accounts overview
        </AppLink>
      </p>
    </div>
  );
}
