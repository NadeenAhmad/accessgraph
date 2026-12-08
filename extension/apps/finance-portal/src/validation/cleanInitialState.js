import { FINANCE_CLEAN_PROFILE } from "../benchmark/profiles.js";

export const FINANCE_CLEAN_INITIAL_STATE_GLOBAL =
  "__ACCESSGRAPH_FINANCE_PORTAL_CLEAN_INITIAL_STATE__";
export const FINANCE_RESOLVED_CLEAN_INITIAL_STATE_GLOBAL =
  "__ACCESSGRAPH_FINANCE_PORTAL_RESOLVED_CLEAN_INITIAL_STATE__";

const SUPPORTED_ROUTE = "/statements";
const SUPPORTED_SAVINGS_VIEW = "older-only";

function requireExactKeys(value, expected, label) {
  if (value === null || typeof value !== "object" || Array.isArray(value)) {
    throw new Error(`${label} must be an object`);
  }
  const actual = Object.keys(value).sort();
  const wanted = [...expected].sort();
  if (actual.length !== wanted.length || actual.some((key, index) => key !== wanted[index])) {
    throw new Error(`${label} must contain exactly: ${wanted.join(", ")}`);
  }
}

export function getRequestedFinanceCleanInitialState() {
  if (typeof window === "undefined") {
    return null;
  }
  return window[FINANCE_CLEAN_INITIAL_STATE_GLOBAL] ?? null;
}

export function resolveFinanceCleanInitialState(
  profileId,
  requested = getRequestedFinanceCleanInitialState(),
) {
  if (requested === null || requested === undefined) {
    return null;
  }
  if (profileId !== FINANCE_CLEAN_PROFILE) {
    throw new Error("Finance clean initial state requires the finance-portal-clean profile");
  }

  requireExactKeys(requested, ["route", "statements"], "Finance clean initial state");
  if (requested.route !== SUPPORTED_ROUTE) {
    throw new Error(`Unsupported Finance clean initial-state route: ${String(requested.route)}`);
  }
  requireExactKeys(requested.statements, ["savingsView"], "Statements clean initial state");
  if (requested.statements.savingsView !== SUPPORTED_SAVINGS_VIEW) {
    throw new Error(
      `Unsupported Statements savings view: ${String(requested.statements.savingsView)}`,
    );
  }

  return Object.freeze({
    route: SUPPORTED_ROUTE,
    statements: Object.freeze({ savingsView: SUPPORTED_SAVINGS_VIEW }),
  });
}

export function publishResolvedFinanceCleanInitialState(value) {
  if (typeof window !== "undefined") {
    window[FINANCE_RESOLVED_CLEAN_INITIAL_STATE_GLOBAL] = value;
  }
}
