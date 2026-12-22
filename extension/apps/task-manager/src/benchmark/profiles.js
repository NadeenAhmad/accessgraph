import {
  TASK_MANAGER_BENCHMARK_SEEDS,
  TASK_MANAGER_BENCHMARK_SEED_IDS,
  resolveTaskManagerSeedIds,
} from "./seeds.js";

export const TASK_MANAGER_CLEAN_PROFILE = null;
export const TASK_MANAGER_TM_SEM_101_PROFILE = "task-manager-tm-sem-101";
export const TASK_MANAGER_TM_SEM_102_PROFILE = "task-manager-tm-sem-102";
export const TASK_MANAGER_TM_SEM_010_PROFILE = "task-manager-tm-sem-010";
export const TASK_MANAGER_TM_SEM_107_PROFILE = "task-manager-tm-sem-107";
export const TASK_MANAGER_TM_SEM_109_PROFILE = "task-manager-tm-sem-109";
export const TASK_MANAGER_TM_SEM_103_PROFILE = "task-manager-tm-sem-103";
export const TASK_MANAGER_TM_SEM_112_PROFILE = "task-manager-tm-sem-112";
export const TASK_MANAGER_TM_SEM_014_PROFILE = "task-manager-tm-sem-014";
export const TASK_MANAGER_TM_SEM_113_PROFILE = "task-manager-tm-sem-113";
export const TASK_MANAGER_TM_SEM_005_PROFILE = "task-manager-tm-sem-005";
export const TASK_MANAGER_TM_SEM_104_PROFILE = "task-manager-tm-sem-104";
export const TASK_MANAGER_TM_SEM_110_PROFILE = "task-manager-tm-sem-110";
export const TASK_MANAGER_TM_SEM_111_PROFILE = "task-manager-tm-sem-111";
export const TASK_MANAGER_TM_SEM_004_PROFILE = "task-manager-tm-sem-004";
export const TASK_MANAGER_TM_SEM_006_PROFILE = "task-manager-tm-sem-006";
export const TASK_MANAGER_TM_SEM_114_PROFILE = "task-manager-tm-sem-114";
export const TASK_MANAGER_TM_SEM_015_PROFILE = "task-manager-tm-sem-015";
export const TASK_MANAGER_TM_SEM_115_PROFILE = "task-manager-tm-sem-115";

export const TASK_MANAGER_PROFILES = Object.freeze({
  [TASK_MANAGER_TM_SEM_101_PROFILE]: Object.freeze([
    TASK_MANAGER_BENCHMARK_SEEDS.createDialogSaveNameDelete,
  ]),
  [TASK_MANAGER_TM_SEM_102_PROFILE]: Object.freeze([
    TASK_MANAGER_BENCHMARK_SEEDS.activeFilterNameCompleted,
  ]),
  [TASK_MANAGER_TM_SEM_010_PROFILE]: Object.freeze([
    TASK_MANAGER_BENCHMARK_SEEDS.completedEmptyIllustrationAltActive,
  ]),
  [TASK_MANAGER_TM_SEM_107_PROFILE]: Object.freeze([
    TASK_MANAGER_BENCHMARK_SEEDS.allRouteDocumentLangFr,
  ]),
  [TASK_MANAGER_TM_SEM_109_PROFILE]: Object.freeze([
    TASK_MANAGER_BENCHMARK_SEEDS.activePanelNameCompleted,
  ]),
  [TASK_MANAGER_TM_SEM_103_PROFILE]: Object.freeze([
    TASK_MANAGER_BENCHMARK_SEEDS.outlineSlidesPriorityIconAltShoppingCart,
  ]),
  [TASK_MANAGER_TM_SEM_112_PROFILE]: Object.freeze([
    TASK_MANAGER_BENCHMARK_SEEDS.createDialogTitleErrorEmail,
  ]),
  [TASK_MANAGER_TM_SEM_014_PROFILE]: Object.freeze([
    TASK_MANAGER_BENCHMARK_SEEDS.filterNavigationNameCompleted,
  ]),
  [TASK_MANAGER_TM_SEM_113_PROFILE]: Object.freeze([
    TASK_MANAGER_BENCHMARK_SEEDS.outlineSlidesCompletionCheckboxNameDelete,
  ]),
  [TASK_MANAGER_TM_SEM_005_PROFILE]: Object.freeze([
    TASK_MANAGER_BENCHMARK_SEEDS.completedEmptyHeadingActive,
  ]),
  [TASK_MANAGER_TM_SEM_104_PROFILE]: Object.freeze([
    TASK_MANAGER_BENCHMARK_SEEDS.editDialogHeadingCreate,
  ]),
  [TASK_MANAGER_TM_SEM_110_PROFILE]: Object.freeze([
    TASK_MANAGER_BENCHMARK_SEEDS.activeViewCurrentPageCompleted,
  ]),
  [TASK_MANAGER_TM_SEM_111_PROFILE]: Object.freeze([
    TASK_MANAGER_BENCHMARK_SEEDS.editDialogTitleLabelNew,
  ]),
  [TASK_MANAGER_TM_SEM_004_PROFILE]: Object.freeze([
    TASK_MANAGER_BENCHMARK_SEEDS.createSuccessTitleCompleted,
  ]),
  [TASK_MANAGER_TM_SEM_006_PROFILE]: Object.freeze([
    TASK_MANAGER_BENCHMARK_SEEDS.completedEmptyTitleDeleteTask,
  ]),
  [TASK_MANAGER_TM_SEM_114_PROFILE]: Object.freeze([
    TASK_MANAGER_BENCHMARK_SEEDS.allTasksPanelRoleSearch,
  ]),
  [TASK_MANAGER_TM_SEM_015_PROFILE]: Object.freeze([
    TASK_MANAGER_BENCHMARK_SEEDS.deleteDialogConfirmLabelSaveChanges,
  ]),
  [TASK_MANAGER_TM_SEM_115_PROFILE]: Object.freeze([
    TASK_MANAGER_BENCHMARK_SEEDS.deleteDialogHeadingWrongTask,
  ]),
});

export function isTaskManagerDevelopmentProfile(profileId) {
  return (
    profileId === TASK_MANAGER_CLEAN_PROFILE ||
    (typeof profileId === "string" &&
      Object.prototype.hasOwnProperty.call(TASK_MANAGER_PROFILES, profileId))
  );
}

export function resolveTaskManagerProfile(
  profileId,
  profiles = TASK_MANAGER_PROFILES,
  knownSeedIds = TASK_MANAGER_BENCHMARK_SEED_IDS,
) {
  if (profileId === TASK_MANAGER_CLEAN_PROFILE) {
    return Object.freeze([]);
  }
  if (
    typeof profileId !== "string" ||
    !Object.prototype.hasOwnProperty.call(profiles, profileId)
  ) {
    throw new Error(`Unknown Task Manager benchmark profile: ${String(profileId)}`);
  }
  return resolveTaskManagerSeedIds(profiles[profileId], knownSeedIds);
}
