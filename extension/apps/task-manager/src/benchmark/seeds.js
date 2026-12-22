export const TASK_MANAGER_BENCHMARK_SEEDS = Object.freeze({
  createDialogSaveNameDelete: "tm-sem-101",
  activeFilterNameCompleted: "tm-sem-102",
  completedEmptyIllustrationAltActive: "tm-sem-010",
  allRouteDocumentLangFr: "tm-sem-107",
  activePanelNameCompleted: "tm-sem-109",
  outlineSlidesPriorityIconAltShoppingCart: "tm-sem-103",
  createDialogTitleErrorEmail: "tm-sem-112",
  filterNavigationNameCompleted: "tm-sem-014",
  outlineSlidesCompletionCheckboxNameDelete: "tm-sem-113",
  completedEmptyHeadingActive: "tm-sem-005",
  editDialogHeadingCreate: "tm-sem-104",
  activeViewCurrentPageCompleted: "tm-sem-110",
  editDialogTitleLabelNew: "tm-sem-111",
  createSuccessTitleCompleted: "tm-sem-004",
  completedEmptyTitleDeleteTask: "tm-sem-006",
  allTasksPanelRoleSearch: "tm-sem-114",
  deleteDialogConfirmLabelSaveChanges: "tm-sem-015",
  deleteDialogHeadingWrongTask: "tm-sem-115",
});

export const TASK_MANAGER_BENCHMARK_SEED_IDS = Object.freeze(
  Object.values(TASK_MANAGER_BENCHMARK_SEEDS),
);

const HISTORICAL_SEED_ALIASES = Object.freeze({
  "tm-sem-101-create-dialog-save-name-delete":
    TASK_MANAGER_BENCHMARK_SEEDS.createDialogSaveNameDelete,
  "tm-sem-102-active-filter-name-completed":
    TASK_MANAGER_BENCHMARK_SEEDS.activeFilterNameCompleted,
  "tm-sem-010-completed-empty-illustration-alt-calendar":
    TASK_MANAGER_BENCHMARK_SEEDS.completedEmptyIllustrationAltActive,
  "tm-sem-107-all-route-document-lang-fr":
    TASK_MANAGER_BENCHMARK_SEEDS.allRouteDocumentLangFr,
  "tm-sem-109-active-panel-name-completed-tasks":
    TASK_MANAGER_BENCHMARK_SEEDS.activePanelNameCompleted,
  "tm-sem-103-task-priority-icon-alt-shopping-cart":
    TASK_MANAGER_BENCHMARK_SEEDS.outlineSlidesPriorityIconAltShoppingCart,
  "tm-sem-014-filter-nav-landmark-name-completed-tasks":
    TASK_MANAGER_BENCHMARK_SEEDS.filterNavigationNameCompleted,
  "tm-sem-005-completed-empty-heading-active-tasks":
    TASK_MANAGER_BENCHMARK_SEEDS.completedEmptyHeadingActive,
  "tm-sem-104-edit-dialog-heading-create-task":
    TASK_MANAGER_BENCHMARK_SEEDS.editDialogHeadingCreate,
  "tm-sem-004-all-created-title-stale-completed":
    TASK_MANAGER_BENCHMARK_SEEDS.createSuccessTitleCompleted,
  "tm-sem-006-completed-empty-title-stale-delete-archive-notes":
    TASK_MANAGER_BENCHMARK_SEEDS.completedEmptyTitleDeleteTask,
  "tm-sem-015-delete-dialog-confirm-label-save-changes":
    TASK_MANAGER_BENCHMARK_SEEDS.deleteDialogConfirmLabelSaveChanges,
});

export function selectTaskManagerBenchmarkSeedIds(activeSeedIds) {
  if (!Array.isArray(activeSeedIds)) {
    throw new Error("Task Manager active seed list must be an array.");
  }
  const selected = [];
  const seen = new Set();
  for (const activeSeedId of activeSeedIds) {
    const benchmarkSeedId =
      HISTORICAL_SEED_ALIASES[activeSeedId] ?? activeSeedId;
    if (
      TASK_MANAGER_BENCHMARK_SEED_IDS.includes(benchmarkSeedId) &&
      !seen.has(benchmarkSeedId)
    ) {
      selected.push(benchmarkSeedId);
      seen.add(benchmarkSeedId);
    }
  }
  return Object.freeze(selected);
}

export function resolveTaskManagerSeedIds(
  requestedSeedIds,
  knownSeedIds = TASK_MANAGER_BENCHMARK_SEED_IDS,
) {
  validateSeedIds(knownSeedIds, "Task Manager seed catalogue");
  validateSeedIds(requestedSeedIds, "Task Manager profile seed list");
  const knownSeeds = new Set(knownSeedIds);
  for (const seedId of requestedSeedIds) {
    if (!knownSeeds.has(seedId)) {
      throw new Error(`Unknown Task Manager benchmark seed: ${seedId}`);
    }
  }
  return Object.freeze([...requestedSeedIds]);
}

function validateSeedIds(seedIds, label) {
  if (!Array.isArray(seedIds)) {
    throw new Error(`${label} must be an array.`);
  }
  const seen = new Set();
  for (const seedId of seedIds) {
    if (typeof seedId !== "string" || seedId.length === 0) {
      throw new Error(`${label} contains an invalid seed ID.`);
    }
    if (seen.has(seedId)) {
      throw new Error(`${label} contains duplicate seed ID: ${seedId}`);
    }
    seen.add(seedId);
  }
}
