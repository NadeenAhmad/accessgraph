import {
  TASK_MANAGER_BENCHMARK_SEEDS,
  TASK_MANAGER_BENCHMARK_SEED_IDS,
  resolveTaskManagerSeedIds,
  selectTaskManagerBenchmarkSeedIds,
} from "./seeds.js";
import {
  TASK_MANAGER_SUBJECT_LIST,
  TASK_MANAGER_SUBJECTS,
} from "./subjects.js";

export const TASK_MANAGER_EFFECTS = Object.freeze([
  Object.freeze({
    seedId: TASK_MANAGER_BENCHMARK_SEEDS.allRouteDocumentLangFr,
    subjectId: TASK_MANAGER_SUBJECTS.document.id,
    property: "lang",
    value: "fr",
  }),
  Object.freeze({
    seedId: TASK_MANAGER_BENCHMARK_SEEDS.createSuccessTitleCompleted,
    subjectId: TASK_MANAGER_SUBJECTS.createSuccessPage.id,
    property: "documentTitle",
    value: "Completed tasks | Task Manager Benchmark",
  }),
  Object.freeze({
    seedId: TASK_MANAGER_BENCHMARK_SEEDS.completedEmptyTitleDeleteTask,
    subjectId: TASK_MANAGER_SUBJECTS.completed.emptyPage.id,
    property: "documentTitle",
    value: "Delete Archive crawl notes | Task Manager Benchmark",
  }),
  Object.freeze({
    seedId: TASK_MANAGER_BENCHMARK_SEEDS.allTasksPanelRoleSearch,
    subjectId: TASK_MANAGER_SUBJECTS.tasks.allPanel.id,
    property: "role",
    value: "search",
  }),
  Object.freeze({
    seedId: TASK_MANAGER_BENCHMARK_SEEDS.createDialogSaveNameDelete,
    subjectId: TASK_MANAGER_SUBJECTS.createDialog.saveButton.id,
    property: "accessibleName",
    value: "Delete task",
  }),
  Object.freeze({
    seedId: TASK_MANAGER_BENCHMARK_SEEDS.activeFilterNameCompleted,
    subjectId: TASK_MANAGER_SUBJECTS.filters.activeLink.id,
    property: "accessibleName",
    value: "Completed tasks",
  }),
  Object.freeze({
    seedId: TASK_MANAGER_BENCHMARK_SEEDS.activePanelNameCompleted,
    subjectId: TASK_MANAGER_SUBJECTS.tasks.activePanel.id,
    property: "accessibleName",
    value: "Completed tasks",
  }),
  Object.freeze({
    seedId: TASK_MANAGER_BENCHMARK_SEEDS.completedEmptyIllustrationAltActive,
    subjectId: TASK_MANAGER_SUBJECTS.completed.emptyIllustration.id,
    property: "alt",
    value: "No active tasks illustration",
  }),
  Object.freeze({
    seedId: TASK_MANAGER_BENCHMARK_SEEDS.completedEmptyHeadingActive,
    subjectId: TASK_MANAGER_SUBJECTS.completed.emptyHeading.id,
    property: "textContent",
    value: "No active tasks",
  }),
  Object.freeze({
    seedId: TASK_MANAGER_BENCHMARK_SEEDS.editDialogHeadingCreate,
    subjectId: TASK_MANAGER_SUBJECTS.editDialog.heading.id,
    property: "textContent",
    value: "Create task",
  }),
  Object.freeze({
    seedId: TASK_MANAGER_BENCHMARK_SEEDS.outlineSlidesPriorityIconAltShoppingCart,
    subjectId: TASK_MANAGER_SUBJECTS.tasks.outlineSlidesPriorityIcon.id,
    property: "alt",
    value: "Shopping cart illustration",
  }),
  Object.freeze({
    seedId: TASK_MANAGER_BENCHMARK_SEEDS.createDialogTitleErrorEmail,
    subjectId: TASK_MANAGER_SUBJECTS.createDialog.titleError.id,
    property: "textContent",
    value: "Enter a valid email address.",
  }),
  Object.freeze({
    seedId: TASK_MANAGER_BENCHMARK_SEEDS.filterNavigationNameCompleted,
    subjectId: TASK_MANAGER_SUBJECTS.filters.navigation.id,
    property: "accessibleName",
    value: "Completed tasks",
  }),
  Object.freeze({
    seedId: TASK_MANAGER_BENCHMARK_SEEDS.outlineSlidesCompletionCheckboxNameDelete,
    subjectId: TASK_MANAGER_SUBJECTS.tasks.outlineSlidesCompletionCheckbox.id,
    property: "accessibleName",
    value: "Delete Prepare slide outline",
  }),
  Object.freeze({
    seedId: TASK_MANAGER_BENCHMARK_SEEDS.activeViewCurrentPageCompleted,
    subjectId: TASK_MANAGER_SUBJECTS.filters.currentPageIndicator.id,
    property: "ariaCurrentFilterId",
    value: "completed",
  }),
  Object.freeze({
    seedId: TASK_MANAGER_BENCHMARK_SEEDS.editDialogTitleLabelNew,
    subjectId: TASK_MANAGER_SUBJECTS.editDialog.titleFieldLabel.id,
    property: "labelText",
    value: "New task title",
  }),
  Object.freeze({
    seedId: TASK_MANAGER_BENCHMARK_SEEDS.deleteDialogConfirmLabelSaveChanges,
    subjectId: TASK_MANAGER_SUBJECTS.deleteDialog.confirmButton.id,
    property: "labelText",
    value: "Save changes",
  }),
  Object.freeze({
    seedId: TASK_MANAGER_BENCHMARK_SEEDS.deleteDialogHeadingWrongTask,
    subjectId: TASK_MANAGER_SUBJECTS.deleteDialog.heading.id,
    property: "textContent",
    value: "Delete Prepare slide outline?",
  }),
]);

export function resolveTaskManagerEffects(
  seedIds,
  effects = TASK_MANAGER_EFFECTS,
  subjects = TASK_MANAGER_SUBJECT_LIST,
  knownSeedIds = TASK_MANAGER_BENCHMARK_SEED_IDS,
) {
  const activeSeedIds = resolveTaskManagerSeedIds(seedIds, knownSeedIds);
  const knownSeeds = new Set(knownSeedIds);
  const knownSubjects = new Set(subjects.map((item) => item.id));
  const activeSeeds = new Set(activeSeedIds);
  const resolved = {};
  const claims = new Set();

  effects.forEach((effect, index) => {
    validateEffect(effect, index, knownSeeds, knownSubjects);
    if (!activeSeeds.has(effect.seedId)) {
      return;
    }
    const claim = `${effect.subjectId}\u0000${effect.property}`;
    if (claims.has(claim)) {
      throw new Error(
        `Duplicate Task Manager effect for ${effect.subjectId}.${effect.property}`,
      );
    }
    claims.add(claim);
    resolved[effect.subjectId] ??= {};
    resolved[effect.subjectId][effect.property] = effect.value;
  });

  Object.values(resolved).forEach(Object.freeze);
  return Object.freeze(resolved);
}

export function getTaskManagerEffect(
  resolvedEffects,
  subjectId,
  property,
  cleanValue = undefined,
) {
  const subjectEffects = resolvedEffects?.[subjectId];
  return subjectEffects && Object.prototype.hasOwnProperty.call(subjectEffects, property)
    ? subjectEffects[property]
    : cleanValue;
}

function validateEffect(effect, index, knownSeeds, knownSubjects) {
  if (!effect || typeof effect !== "object" || Array.isArray(effect)) {
    throw new Error(`Task Manager effect at index ${index} must be an object.`);
  }
  for (const field of ["seedId", "subjectId", "property"]) {
    if (typeof effect[field] !== "string" || effect[field].length === 0) {
      throw new Error(`Task Manager effect at index ${index} has invalid ${field}.`);
    }
  }
  if (effect.value === undefined) {
    throw new Error(`Task Manager effect at index ${index} has undefined value.`);
  }
  if (!knownSeeds.has(effect.seedId)) {
    throw new Error(`Unknown Task Manager benchmark seed: ${effect.seedId}`);
  }
  if (!knownSubjects.has(effect.subjectId)) {
    throw new Error(`Unknown Task Manager subject: ${effect.subjectId}`);
  }
}

export {
  TASK_MANAGER_BENCHMARK_SEEDS,
  TASK_MANAGER_BENCHMARK_SEED_IDS,
  selectTaskManagerBenchmarkSeedIds,
  TASK_MANAGER_SUBJECTS,
};
