import {
  FINANCE_BENCHMARK_SEEDS,
  FINANCE_BENCHMARK_SEED_IDS,
  resolveFinanceSeedIds,
} from "./seeds.js";

export const FINANCE_PROFILE_GLOBAL = "__ACCESSGRAPH_FINANCE_PORTAL_PROFILE__";
export const FINANCE_CLEAN_PROFILE = "finance-portal-clean";

// Every case profile is "finance-portal-<seed id>" and activates exactly that seed.
export const FINANCE_PROFILES = Object.freeze({
  [FINANCE_CLEAN_PROFILE]: Object.freeze([]),
  ...Object.fromEntries(
    Object.values(FINANCE_BENCHMARK_SEEDS).map((seedId) => [
      `finance-portal-${seedId}`,
      Object.freeze([seedId]),
    ]),
  ),
});

export function resolveFinanceProfile(
  profileId = getConfiguredFinanceProfileId(),
  profiles = FINANCE_PROFILES,
  knownSeedIds = FINANCE_BENCHMARK_SEED_IDS,
) {
  if (profileId === null || profileId === undefined || profileId === "") {
    return Object.freeze([]);
  }

  if (
    typeof profileId !== "string" ||
    !Object.prototype.hasOwnProperty.call(profiles, profileId)
  ) {
    throw new Error(`Unknown Finance benchmark profile: ${String(profileId)}`);
  }

  return resolveFinanceSeedIds(profiles[profileId], knownSeedIds);
}

export function getConfiguredFinanceProfileId() {
  if (
    typeof window === "undefined" ||
    typeof window[FINANCE_PROFILE_GLOBAL] !== "string"
  ) {
    return "";
  }

  return window[FINANCE_PROFILE_GLOBAL];
}
