import {
  isTaskManagerDevelopmentProfile,
  resolveTaskManagerProfile,
} from "../benchmark/profiles.js";

export const SEMANTIC_PROFILE_GLOBAL = "__ACCESSGRAPH_SEMANTIC_PROFILE__";
export const ACTIVE_SEMANTIC_SEEDS_GLOBAL = "__ACCESSGRAPH_ACTIVE_SEMANTIC_SEEDS__";

export const TASK_MANAGER_SEMANTIC_VARIANTS = Object.freeze({
  deleteConfirmNameSave: "tm-sem-001-delete-confirm-name-save",
  emptyStateActionNameMismatch: "tm-sem-002-empty-state-action-name-mismatch",
  completedFilterNameActive: "tm-sem-003-completed-filter-name-active",
  allCreatedTitleStaleCompleted: "tm-sem-004-all-created-title-stale-completed",
  completedEmptyHeadingActiveTasks: "tm-sem-005-completed-empty-heading-active-tasks",
  completedEmptyTitleStaleDeleteArchiveNotes:
    "tm-sem-006-completed-empty-title-stale-delete-archive-notes",
  completionStatusColorOnly: "tm-sem-007-completion-status-color-only",
  completedFilterPositiveTabindex:
    "tm-sem-008-completed-filter-positive-tabindex",
  createdTaskSummaryNavigationRole:
    "tm-sem-009-created-task-summary-navigation-role",
  completedEmptyIllustrationAltCalendar:
    "tm-sem-010-completed-empty-illustration-alt-calendar",
  completedEmptyIllustrationAltShoppingCart:
    "tm-sem-011-completed-empty-illustration-alt-shopping-cart",
  deleteDialogTitleGenericAppShell:
    "tm-sem-012-delete-dialog-title-generic-app-shell",
  activeCompletionRegionNameCompletedTasks:
    "tm-sem-013-active-completion-region-name-completed-tasks",
  filterNavLandmarkNameCompletedTasks:
    "tm-sem-014-filter-nav-landmark-name-completed-tasks",
  deleteConfirmLabelSaveChanges:
    "tm-sem-015-delete-dialog-confirm-label-save-changes",
  completedEmptyContentLangEs:
    "tm-sem-016-completed-empty-content-lang-es",
  createDialogSaveNameDelete:
    "tm-sem-101-create-dialog-save-name-delete",
  activeFilterNameCompleted:
    "tm-sem-102-active-filter-name-completed",
  taskPriorityIconAltShoppingCart:
    "tm-sem-103-task-priority-icon-alt-shopping-cart",
  editDialogHeadingCreateTask:
    "tm-sem-104-edit-dialog-heading-create-task",
  summaryRoleSearch:
    "tm-sem-105-summary-role-search",
  createDialogPriorityPositiveTabindex:
    "tm-sem-106-create-dialog-priority-positive-tabindex",
  allRouteDocumentLangFr:
    "tm-sem-107-all-route-document-lang-fr",
  createDialogHelpMissingLangEs:
    "tm-sem-108-create-dialog-help-missing-lang-es",
  activePanelNameCompletedTasks:
    "tm-sem-109-active-panel-name-completed-tasks",
  priorityIconContextualAlt:
    "tm-ctrl-101-priority-icon-contextual-alt",
  activePanelCorrectName:
    "tm-ctrl-102-active-panel-correct-name",
});

// Profile roles: evaluationV1 is final thesis evaluation, evaluationControlsV1
// is control material, and the rest are historical calibration/regression aids.
export const TASK_MANAGER_SEMANTIC_PROFILES = Object.freeze({
  semanticEvalV1: "task-manager-semantic-eval-v1",
  semanticEvalV2: "task-manager-semantic-eval-v2",
  semanticEvalV3: "task-manager-semantic-eval-v3",
  semanticEvalV4: "task-manager-semantic-eval-v4",
  buttonLabelPurposeV1: "task-manager-button-label-purpose-v1",
  langMismatchReverseV1: "task-manager-lang-mismatch-reverse-v1",
  evaluationV1: "task-manager-evaluation-v1",
  evaluationControlsV1: "task-manager-evaluation-controls-v1",
  tm010EvaluationV1: "task-manager-tm010-evaluation-v1",
});

const SEMANTIC_EVAL_V1_SEEDS = Object.freeze([
  TASK_MANAGER_SEMANTIC_VARIANTS.deleteConfirmNameSave,
  TASK_MANAGER_SEMANTIC_VARIANTS.emptyStateActionNameMismatch,
  TASK_MANAGER_SEMANTIC_VARIANTS.completedFilterNameActive,
  TASK_MANAGER_SEMANTIC_VARIANTS.allCreatedTitleStaleCompleted,
  TASK_MANAGER_SEMANTIC_VARIANTS.completedEmptyHeadingActiveTasks,
  TASK_MANAGER_SEMANTIC_VARIANTS.completedEmptyTitleStaleDeleteArchiveNotes,
  TASK_MANAGER_SEMANTIC_VARIANTS.completionStatusColorOnly,
  TASK_MANAGER_SEMANTIC_VARIANTS.completedFilterPositiveTabindex,
  TASK_MANAGER_SEMANTIC_VARIANTS.createdTaskSummaryNavigationRole,
  TASK_MANAGER_SEMANTIC_VARIANTS.completedEmptyIllustrationAltCalendar,
]);

const SEMANTIC_EVAL_V2_SEEDS = Object.freeze([
  TASK_MANAGER_SEMANTIC_VARIANTS.deleteConfirmNameSave,
  TASK_MANAGER_SEMANTIC_VARIANTS.emptyStateActionNameMismatch,
  TASK_MANAGER_SEMANTIC_VARIANTS.completedFilterNameActive,
  TASK_MANAGER_SEMANTIC_VARIANTS.allCreatedTitleStaleCompleted,
  TASK_MANAGER_SEMANTIC_VARIANTS.completedEmptyHeadingActiveTasks,
  TASK_MANAGER_SEMANTIC_VARIANTS.completedEmptyTitleStaleDeleteArchiveNotes,
  TASK_MANAGER_SEMANTIC_VARIANTS.completionStatusColorOnly,
  TASK_MANAGER_SEMANTIC_VARIANTS.completedFilterPositiveTabindex,
  TASK_MANAGER_SEMANTIC_VARIANTS.createdTaskSummaryNavigationRole,
  TASK_MANAGER_SEMANTIC_VARIANTS.completedEmptyIllustrationAltShoppingCart,
]);

const SEMANTIC_EVAL_V3_SEEDS = Object.freeze([
  ...SEMANTIC_EVAL_V2_SEEDS,
  TASK_MANAGER_SEMANTIC_VARIANTS.deleteDialogTitleGenericAppShell,
]);

const PROFILE_SEED_IDS = Object.freeze({
  [TASK_MANAGER_SEMANTIC_PROFILES.semanticEvalV1]: SEMANTIC_EVAL_V1_SEEDS,
  [TASK_MANAGER_SEMANTIC_PROFILES.semanticEvalV2]: SEMANTIC_EVAL_V2_SEEDS,
  [TASK_MANAGER_SEMANTIC_PROFILES.semanticEvalV3]: SEMANTIC_EVAL_V3_SEEDS,
  [TASK_MANAGER_SEMANTIC_PROFILES.semanticEvalV4]: Object.freeze([
    ...SEMANTIC_EVAL_V3_SEEDS,
    TASK_MANAGER_SEMANTIC_VARIANTS.activeCompletionRegionNameCompletedTasks,
    TASK_MANAGER_SEMANTIC_VARIANTS.filterNavLandmarkNameCompletedTasks,
  ]),
  [TASK_MANAGER_SEMANTIC_PROFILES.buttonLabelPurposeV1]: Object.freeze([
    TASK_MANAGER_SEMANTIC_VARIANTS.deleteConfirmLabelSaveChanges,
  ]),
  [TASK_MANAGER_SEMANTIC_PROFILES.langMismatchReverseV1]: Object.freeze([
    TASK_MANAGER_SEMANTIC_VARIANTS.completedEmptyContentLangEs,
  ]),
  [TASK_MANAGER_SEMANTIC_PROFILES.evaluationV1]: Object.freeze([
    TASK_MANAGER_SEMANTIC_VARIANTS.completedEmptyIllustrationAltCalendar,
    TASK_MANAGER_SEMANTIC_VARIANTS.createDialogSaveNameDelete,
    TASK_MANAGER_SEMANTIC_VARIANTS.activeFilterNameCompleted,
    TASK_MANAGER_SEMANTIC_VARIANTS.taskPriorityIconAltShoppingCart,
    TASK_MANAGER_SEMANTIC_VARIANTS.summaryRoleSearch,
    TASK_MANAGER_SEMANTIC_VARIANTS.createDialogPriorityPositiveTabindex,
    TASK_MANAGER_SEMANTIC_VARIANTS.allRouteDocumentLangFr,
    TASK_MANAGER_SEMANTIC_VARIANTS.createDialogHelpMissingLangEs,
    TASK_MANAGER_SEMANTIC_VARIANTS.activePanelNameCompletedTasks,
  ]),
  [TASK_MANAGER_SEMANTIC_PROFILES.evaluationControlsV1]: Object.freeze([
    TASK_MANAGER_SEMANTIC_VARIANTS.priorityIconContextualAlt,
    TASK_MANAGER_SEMANTIC_VARIANTS.activePanelCorrectName,
  ]),
  [TASK_MANAGER_SEMANTIC_PROFILES.tm010EvaluationV1]: Object.freeze([
    TASK_MANAGER_SEMANTIC_VARIANTS.completedEmptyIllustrationAltCalendar,
  ]),
});

const SUPPORTED_PROFILES = new Set(Object.values(TASK_MANAGER_SEMANTIC_PROFILES));

export function getActiveSemanticSeeds() {
  const injectedProfile = window[SEMANTIC_PROFILE_GLOBAL] ?? null;
  if (isTaskManagerDevelopmentProfile(injectedProfile)) {
    return publishActiveSemanticSeeds(resolveTaskManagerProfile(injectedProfile));
  }
  const profile = getInjectedHistoricalSemanticProfile(injectedProfile);
  return publishActiveSemanticSeeds(PROFILE_SEED_IDS[profile] ?? []);
}

export function hasActiveSemanticSeed(activeSemanticSeeds, seedId) {
  return Array.isArray(activeSemanticSeeds) && activeSemanticSeeds.includes(seedId);
}

function getInjectedHistoricalSemanticProfile(profile) {
  return SUPPORTED_PROFILES.has(profile) ? profile : null;
}

function publishActiveSemanticSeeds(seedIds) {
  const resolved = Object.freeze([...seedIds]);
  const existing = Object.getOwnPropertyDescriptor(
    window,
    ACTIVE_SEMANTIC_SEEDS_GLOBAL,
  );
  if (existing !== undefined) {
    const existingValue = existing.value;
    const equivalent =
      existing.configurable === false &&
      existing.writable === false &&
      existing.enumerable === true &&
      Array.isArray(existingValue) &&
      Object.isFrozen(existingValue) &&
      existingValue.length === resolved.length &&
      existingValue.every((seedId, index) => seedId === resolved[index]);
    if (!equivalent) {
      throw new Error("Task Manager active seeds were already published differently.");
    }
    return existingValue;
  }
  Object.defineProperty(window, ACTIVE_SEMANTIC_SEEDS_GLOBAL, {
    value: resolved,
    writable: false,
    configurable: false,
    enumerable: true,
  });
  return resolved;
}
