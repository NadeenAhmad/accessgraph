import { useEffect, useMemo, useRef, useState } from "react";
import { INITIAL_TASKS } from "./data/fixtures.js";
import {
  getTaskManagerEffect,
  resolveTaskManagerEffects,
  selectTaskManagerBenchmarkSeedIds,
  TASK_MANAGER_SUBJECTS,
} from "./benchmark/effects.js";
import { DeleteDialog } from "./components/DeleteDialog.jsx";
import { FilterNav } from "./components/FilterNav.jsx";
import { TaskDialog } from "./components/TaskDialog.jsx";
import { TaskList } from "./components/TaskList.jsx";
import { StatusRegion } from "./components/StatusRegion.jsx";
import {
  buildCreatedTask,
  deleteTask,
  getTaskCounts,
  getVisibleTasks,
  toggleTaskCompletion,
} from "./state/taskStore.js";
import { getFilterId, normalizeRoute, TASK_ROUTES } from "./utils/routes.js";
import {
  TASK_MANAGER_SEMANTIC_VARIANTS,
  getActiveSemanticSeeds,
  hasActiveSemanticSeed,
} from "./utils/semanticVariants.js";

const COLOR_ONLY_STATUS_TASK_ID = "task-outline-slides";
const COMPLETED_EMPTY_CHECKLIST_ILLUSTRATION_SRC =
  "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='96' height='72' viewBox='0 0 96 72'%3E%3Cpath d='M26 6h34l12 12v48H26z' fill='%23ffffff' stroke='%2324483b' stroke-width='2' stroke-linejoin='round'/%3E%3Cpath d='M60 6v12h12' fill='%23e5f2ec' stroke='%2324483b' stroke-width='2' stroke-linejoin='round'/%3E%3Ctext x='48' y='27' text-anchor='middle' font-family='Arial' font-size='13' font-weight='700' fill='%2324483b'%3EDONE%3C/text%3E%3Crect x='34' y='36' width='8' height='8' rx='1' fill='none' stroke='%237f968d' stroke-width='2'/%3E%3Cpath d='M35 40l3 3 6-8' fill='none' stroke='%2324483b' stroke-width='3' stroke-linecap='round' stroke-linejoin='round'/%3E%3Cpath d='M49 40h13' stroke='%237f968d' stroke-width='3' stroke-linecap='round'/%3E%3Crect x='34' y='52' width='8' height='8' rx='1' fill='none' stroke='%237f968d' stroke-width='2'/%3E%3Cpath d='M35 56l3 3 6-8' fill='none' stroke='%2324483b' stroke-width='3' stroke-linecap='round' stroke-linejoin='round'/%3E%3Cpath d='M49 56h13' stroke='%237f968d' stroke-width='3' stroke-linecap='round'/%3E%3C/svg%3E";
const COMPLETED_EMPTY_SPANISH_COPY = Object.freeze({
  eyebrow: "Contenido de prueba para AccessGraph",
  appName: "Gestor de tareas",
  summaryLabel: "Resumen de tareas",
  summaryTerms: Object.freeze({
    total: "Total",
    active: "Activas",
    completed: "Completadas",
  }),
  filterNavLabel: "Filtros de tareas",
  filterLabels: Object.freeze({
    all: "Todas",
    active: "Activas",
    completed: "Completadas",
  }),
  viewHeading: "Tareas completadas",
  visibleCount: "0 tareas completadas visibles",
  createTask: "Crear tarea",
  emptyHeading: "No hay tareas completadas",
  emptyDescription:
    "Cree una tarea para organizar su trabajo y revisar el contenido completado.",
  illustrationAlt: "Ilustración de tareas completadas",
  deletedStatus: "Tarea eliminada.",
  documentTitle: "Tareas completadas | Task Manager Benchmark",
});

function getCurrentPath() {
  return normalizeRoute(window.location.pathname);
}

function normalizeBrowserPath() {
  const normalizedPath = getCurrentPath();

  if (window.location.pathname !== normalizedPath) {
    window.history.replaceState({}, "", normalizedPath);
  }

  return normalizedPath;
}

function buildCompletionStatus(activeSemanticSeeds, task, nextCompleted) {
  if (
    nextCompleted &&
    task.id === COLOR_ONLY_STATUS_TASK_ID &&
    hasActiveSemanticSeed(
      activeSemanticSeeds,
      TASK_MANAGER_SEMANTIC_VARIANTS.completionStatusColorOnly,
    )
  ) {
    return {
      message: "Task status",
      statusKind: "complete",
    };
  }

  return {
    message: nextCompleted
      ? `${task.title} marked complete.`
      : `${task.title} marked active.`,
    statusKind: "",
  };
}

function getCreateTaskButtonAriaLabel(
  activeSemanticSeeds,
  filterId,
  visibleTaskCount,
) {
  if (
    filterId === "completed" &&
    visibleTaskCount === 0 &&
    hasActiveSemanticSeed(
      activeSemanticSeeds,
      TASK_MANAGER_SEMANTIC_VARIANTS.emptyStateActionNameMismatch,
    )
  ) {
    return "Delete task";
  }

  return undefined;
}

function getFilterLinkAriaLabels(
  activeSemanticSeeds,
  filterId,
  visibleTaskCount,
  activeLinkAccessibleName,
) {
  const labels = activeLinkAccessibleName
    ? { active: activeLinkAccessibleName }
    : {};
  if (
    filterId === "active" &&
    visibleTaskCount === 1 &&
    hasActiveSemanticSeed(
      activeSemanticSeeds,
      TASK_MANAGER_SEMANTIC_VARIANTS.completedFilterNameActive,
    )
  ) {
    labels.completed = "Active tasks";
  }

  return labels;
}

function getFilterLinkTabIndexes(activeSemanticSeeds, filterId, visibleTaskCount) {
  if (
    filterId === "active" &&
    visibleTaskCount === 1 &&
    hasActiveSemanticSeed(
      activeSemanticSeeds,
      TASK_MANAGER_SEMANTIC_VARIANTS.completedFilterPositiveTabindex,
    )
  ) {
    return { completed: 1 };
  }

  return {};
}

function getEmptyStateTitleOverride(
  activeSemanticSeeds,
  filterId,
  visibleTaskCount,
  activeDialog,
  benchmarkTitle,
) {
  if (
    filterId === "completed" &&
    visibleTaskCount === 0 &&
    !activeDialog &&
    hasActiveSemanticSeed(
      activeSemanticSeeds,
      TASK_MANAGER_SEMANTIC_VARIANTS.completedEmptyContentLangEs,
    )
  ) {
    return COMPLETED_EMPTY_SPANISH_COPY.emptyHeading;
  }

  if (
    filterId === "completed" &&
    visibleTaskCount === 0 &&
    !activeDialog &&
    benchmarkTitle !== undefined
  ) {
    return benchmarkTitle;
  }

  return undefined;
}

function getEmptyStateDescriptionOverride(
  activeSemanticSeeds,
  filterId,
  visibleTaskCount,
  activeDialog,
) {
  if (
    filterId === "completed" &&
    visibleTaskCount === 0 &&
    !activeDialog &&
    hasActiveSemanticSeed(
      activeSemanticSeeds,
      TASK_MANAGER_SEMANTIC_VARIANTS.completedEmptyContentLangEs,
    )
  ) {
    return COMPLETED_EMPTY_SPANISH_COPY.emptyDescription;
  }

  return undefined;
}

function getEmptyStateIllustrationAlt(
  activeSemanticSeeds,
  filterId,
  visibleTaskCount,
  activeDialog,
  benchmarkIllustrationAlt,
) {
  if (filterId !== "completed" || visibleTaskCount !== 0 || activeDialog) {
    return undefined;
  }

  if (
    hasActiveSemanticSeed(
      activeSemanticSeeds,
      TASK_MANAGER_SEMANTIC_VARIANTS.completedEmptyContentLangEs,
    )
  ) {
    return COMPLETED_EMPTY_SPANISH_COPY.illustrationAlt;
  }

  if (
    hasActiveSemanticSeed(
      activeSemanticSeeds,
      TASK_MANAGER_SEMANTIC_VARIANTS.completedEmptyIllustrationAltShoppingCart,
    )
  ) {
    return "Shopping cart illustration";
  }

  if (benchmarkIllustrationAlt !== undefined) {
    return benchmarkIllustrationAlt;
  }

  return "Completed tasks illustration";
}

function getEmptyStateIllustrationSrc(
  activeSemanticSeeds,
  filterId,
  visibleTaskCount,
  activeDialog,
) {
  if (
    filterId === "completed" &&
    visibleTaskCount === 0 &&
    !activeDialog &&
    hasActiveSemanticSeed(
      activeSemanticSeeds,
      TASK_MANAGER_SEMANTIC_VARIANTS.completedEmptyIllustrationAltShoppingCart,
    )
  ) {
    return COMPLETED_EMPTY_CHECKLIST_ILLUSTRATION_SRC;
  }

  return undefined;
}

function getDocumentTitle(activeSemanticSeeds, filterId, tasks, activeDialog) {
  if (
    activeDialog?.type === "delete" &&
    activeDialog.taskId === "task-archive-notes" &&
    hasActiveSemanticSeed(
      activeSemanticSeeds,
      TASK_MANAGER_SEMANTIC_VARIANTS.deleteDialogTitleGenericAppShell,
    )
  ) {
    return "Task Manager Benchmark";
  }

  if (
    filterId === "completed" &&
    !activeDialog &&
    isCompletedEmptyAfterArchiveDelete(tasks) &&
    hasActiveSemanticSeed(
      activeSemanticSeeds,
      TASK_MANAGER_SEMANTIC_VARIANTS.completedEmptyContentLangEs,
    )
  ) {
    return COMPLETED_EMPTY_SPANISH_COPY.documentTitle;
  }

  if (
    filterId === "completed" &&
    !activeDialog &&
    isCompletedEmptyAfterArchiveDelete(tasks) &&
    hasActiveSemanticSeed(
      activeSemanticSeeds,
      TASK_MANAGER_SEMANTIC_VARIANTS.completedEmptyTitleStaleDeleteArchiveNotes,
    )
  ) {
    return "Delete Archive crawl notes | Task Manager Benchmark";
  }

  if (
    filterId === "all" &&
    !activeDialog &&
    tasks.some((task) => task.id === "task-created-1") &&
    hasActiveSemanticSeed(
      activeSemanticSeeds,
      TASK_MANAGER_SEMANTIC_VARIANTS.allCreatedTitleStaleCompleted,
    )
  ) {
    return "Completed tasks | Task Manager Benchmark";
  }

  if (filterId === "active") {
    return "Active tasks | Task Manager Benchmark";
  }

  if (filterId === "completed") {
    return "Completed tasks | Task Manager Benchmark";
  }

  return "All tasks | Task Manager Benchmark";
}

function getTaskSummaryRole(activeSemanticSeeds, filterId, tasks, activeDialog) {
  if (
    filterId === "all" &&
    !activeDialog &&
    tasks.some((task) => task.id === "task-created-1") &&
    hasActiveSemanticSeed(
      activeSemanticSeeds,
      TASK_MANAGER_SEMANTIC_VARIANTS.summaryRoleSearch,
    )
  ) {
    return "search";
  }

  if (
    filterId === "all" &&
    !activeDialog &&
    tasks.some((task) => task.id === "task-created-1") &&
    hasActiveSemanticSeed(
      activeSemanticSeeds,
      TASK_MANAGER_SEMANTIC_VARIANTS.createdTaskSummaryNavigationRole,
    )
  ) {
    return "navigation";
  }

  return undefined;
}

function getTaskPanelAriaLabel(
  activeSemanticSeeds,
  filterId,
  statusKind,
  activeDialog,
  benchmarkAccessibleName,
) {
  if (filterId === "active" && !activeDialog && benchmarkAccessibleName) {
    return benchmarkAccessibleName;
  }

  if (
    filterId === "active" &&
    !activeDialog &&
    hasActiveSemanticSeed(
      activeSemanticSeeds,
      TASK_MANAGER_SEMANTIC_VARIANTS.activePanelCorrectName,
    )
  ) {
    return "Active tasks";
  }

  if (
    filterId === "active" &&
    statusKind === "complete" &&
    !activeDialog &&
    hasActiveSemanticSeed(
      activeSemanticSeeds,
      TASK_MANAGER_SEMANTIC_VARIANTS.activeCompletionRegionNameCompletedTasks,
    )
  ) {
    return "Completed tasks";
  }

  return undefined;
}

function getFilterNavAriaLabel(benchmarkAccessibleName) {
  return benchmarkAccessibleName ?? "Task filters";
}

function getDocumentLanguage(filterId, activeDialog, seededLanguage) {
  return filterId === "all" && !activeDialog ? seededLanguage : "en";
}

function isCompletedEmptyAfterArchiveDelete(tasks) {
  return (
    !tasks.some((task) => task.id === "task-archive-notes") &&
    !tasks.some((task) => task.completed)
  );
}

export default function App() {
  const [tasks, setTasks] = useState(INITIAL_TASKS);
  const [currentPath, setCurrentPath] = useState(normalizeBrowserPath);
  const [statusMessage, setStatusMessage] = useState("");
  const [statusKind, setStatusKind] = useState("");
  const [activeDialog, setActiveDialog] = useState(null);
  const [pendingFocusTarget, setPendingFocusTarget] = useState(null);
  const [activeSemanticSeeds] = useState(getActiveSemanticSeeds);
  const returnFocusRef = useRef(null);

  const filterId = getFilterId(currentPath);
  const resolvedBenchmarkEffects = resolveTaskManagerEffects(
    selectTaskManagerBenchmarkSeedIds(activeSemanticSeeds),
  );
  const canToggleCompletion = filterId !== "completed";
  const counts = useMemo(() => getTaskCounts(tasks), [tasks]);
  const visibleTasks = useMemo(
    () => getVisibleTasks(tasks, filterId),
    [tasks, filterId],
  );
  const colorOnlyStatusTask = tasks.find(
    (task) => task.id === COLOR_ONLY_STATUS_TASK_ID,
  );
  const showColorOnlyStatusCard =
    filterId === "active" &&
    Boolean(colorOnlyStatusTask) &&
    hasActiveSemanticSeed(
      activeSemanticSeeds,
      TASK_MANAGER_SEMANTIC_VARIANTS.completionStatusColorOnly,
    );
  const renderedVisibleTasks = showColorOnlyStatusCard
    ? visibleTasks.filter((task) => task.id !== COLOR_ONLY_STATUS_TASK_ID)
    : visibleTasks;
  const displayedCounts =
    showColorOnlyStatusCard && colorOnlyStatusTask.completed
      ? {
          ...counts,
          active: counts.active + 1,
          completed: counts.completed - 1,
        }
      : counts;
  const displayedVisibleTaskCount = showColorOnlyStatusCard
    ? renderedVisibleTasks.length + 1
    : visibleTasks.length;
  const createTaskButtonAriaLabel = getCreateTaskButtonAriaLabel(
    activeSemanticSeeds,
    filterId,
    visibleTasks.length,
  );
  const activeFilterAccessibleName =
    filterId === "active"
      ? getTaskManagerEffect(
          resolvedBenchmarkEffects,
          TASK_MANAGER_SUBJECTS.filters.activeLink.id,
          "accessibleName",
        )
      : undefined;
  const filterLinkAriaLabels = getFilterLinkAriaLabels(
    activeSemanticSeeds,
    filterId,
    visibleTasks.length,
    activeFilterAccessibleName,
  );
  const filterLinkTabIndexes = getFilterLinkTabIndexes(
    activeSemanticSeeds,
    filterId,
    visibleTasks.length,
  );
  const emptyStateTitleOverride = getEmptyStateTitleOverride(
    activeSemanticSeeds,
    filterId,
    visibleTasks.length,
    activeDialog,
    getTaskManagerEffect(
      resolvedBenchmarkEffects,
      TASK_MANAGER_SUBJECTS.completed.emptyHeading.id,
      "textContent",
    ),
  );
  const emptyStateDescriptionOverride = getEmptyStateDescriptionOverride(
    activeSemanticSeeds,
    filterId,
    visibleTasks.length,
    activeDialog,
  );
  const emptyStateIllustrationAlt = getEmptyStateIllustrationAlt(
    activeSemanticSeeds,
    filterId,
    visibleTasks.length,
    activeDialog,
    getTaskManagerEffect(
      resolvedBenchmarkEffects,
      TASK_MANAGER_SUBJECTS.completed.emptyIllustration.id,
      "alt",
    ),
  );
  const emptyStateIllustrationSrc = getEmptyStateIllustrationSrc(
    activeSemanticSeeds,
    filterId,
    visibleTasks.length,
    activeDialog,
  );
  const activeDialogTask = activeDialog?.taskId
    ? tasks.find((task) => task.id === activeDialog.taskId)
    : null;
  const usesSpanishCompletedEmptyState =
    filterId === "completed" &&
    !activeDialog &&
    isCompletedEmptyAfterArchiveDelete(tasks) &&
    hasActiveSemanticSeed(
      activeSemanticSeeds,
      TASK_MANAGER_SEMANTIC_VARIANTS.completedEmptyContentLangEs,
    );
  const cleanDocumentTitle = getDocumentTitle(
    activeSemanticSeeds,
    filterId,
    tasks,
    activeDialog,
  );
  const benchmarkCreateSuccessTitle = getTaskManagerEffect(
    resolvedBenchmarkEffects,
    TASK_MANAGER_SUBJECTS.createSuccessPage.id,
    "documentTitle",
  );
  const benchmarkCompletedEmptyTitle = getTaskManagerEffect(
    resolvedBenchmarkEffects,
    TASK_MANAGER_SUBJECTS.completed.emptyPage.id,
    "documentTitle",
  );
  const benchmarkDeleteConfirmButtonLabel = getTaskManagerEffect(
    resolvedBenchmarkEffects,
    TASK_MANAGER_SUBJECTS.deleteDialog.confirmButton.id,
    "labelText",
  );
  let documentTitle = cleanDocumentTitle;
  if (
    filterId === "all" &&
    !activeDialog &&
    tasks.some((task) => task.id === "task-created-1") &&
    benchmarkCreateSuccessTitle !== undefined
  ) {
    documentTitle = benchmarkCreateSuccessTitle;
  } else if (
    filterId === "completed" &&
    !activeDialog &&
    isCompletedEmptyAfterArchiveDelete(tasks) &&
    benchmarkCompletedEmptyTitle !== undefined
  ) {
    documentTitle = benchmarkCompletedEmptyTitle;
  }
  const documentLanguage = getDocumentLanguage(
    filterId,
    activeDialog,
    getTaskManagerEffect(
      resolvedBenchmarkEffects,
      TASK_MANAGER_SUBJECTS.document.id,
      "lang",
      "en",
    ),
  );
  const taskSummaryRole = getTaskSummaryRole(
    activeSemanticSeeds,
    filterId,
    tasks,
    activeDialog,
  );
  const taskPanelAriaLabel = getTaskPanelAriaLabel(
    activeSemanticSeeds,
    filterId,
    statusKind,
    activeDialog,
    getTaskManagerEffect(
      resolvedBenchmarkEffects,
      TASK_MANAGER_SUBJECTS.tasks.activePanel.id,
      "accessibleName",
    ),
  );
  const benchmarkAllPanelRole = getTaskManagerEffect(
    resolvedBenchmarkEffects,
    TASK_MANAGER_SUBJECTS.tasks.allPanel.id,
    "role",
  );
  const taskPanelRole =
    filterId === "all" &&
    !activeDialog &&
    tasks.some((task) => task.id === "task-created-1")
      ? benchmarkAllPanelRole
      : undefined;
  const filterNavAriaLabel = usesSpanishCompletedEmptyState
    ? COMPLETED_EMPTY_SPANISH_COPY.filterNavLabel
    : getFilterNavAriaLabel(
        getTaskManagerEffect(
          resolvedBenchmarkEffects,
          TASK_MANAGER_SUBJECTS.filters.navigation.id,
          "accessibleName",
        ),
      );
  const ariaCurrentFilterId = getTaskManagerEffect(
    resolvedBenchmarkEffects,
    TASK_MANAGER_SUBJECTS.filters.currentPageIndicator.id,
    "ariaCurrentFilterId",
  );
  const outlineSlidesPriorityIconAlt = getTaskManagerEffect(
    resolvedBenchmarkEffects,
    TASK_MANAGER_SUBJECTS.tasks.outlineSlidesPriorityIcon.id,
    "alt",
  );
  const outlineSlidesCompletionCheckboxName = getTaskManagerEffect(
    resolvedBenchmarkEffects,
    TASK_MANAGER_SUBJECTS.tasks.outlineSlidesCompletionCheckbox.id,
    "accessibleName",
  );

  useEffect(() => {
    function handlePopState() {
      setCurrentPath(getCurrentPath());
    }

    window.addEventListener("popstate", handlePopState);

    return () => {
      window.removeEventListener("popstate", handlePopState);
    };
  }, []);

  useEffect(() => {
    document.title = documentTitle;
  }, [documentTitle]);

  useEffect(() => {
    document.documentElement.setAttribute("lang", documentLanguage);
  }, [documentLanguage]);

  useEffect(() => {
    if (!pendingFocusTarget) {
      return;
    }

    const selector = getFocusTargetSelector(pendingFocusTarget);
    const focusTarget = selector ? document.querySelector(selector) : null;

    if (focusTarget instanceof HTMLElement) {
      focusTarget.focus({ preventScroll: true });
      setPendingFocusTarget(null);
    }
  }, [pendingFocusTarget, visibleTasks]);

  function handleNavigate(path) {
    const nextPath = normalizeRoute(path);
    window.history.pushState({}, "", nextPath);
    setCurrentPath(nextPath);
  }

  function handleToggleCompletion(taskId) {
    const task = tasks.find((item) => item.id === taskId);
    if (!task) {
      return;
    }

    const usesPersistentColorOnlyStatus =
      filterId === "active" &&
      task.id === COLOR_ONLY_STATUS_TASK_ID &&
      hasActiveSemanticSeed(
        activeSemanticSeeds,
        TASK_MANAGER_SEMANTIC_VARIANTS.completionStatusColorOnly,
      );

    if (
      filterId === "active" &&
      !task.completed &&
      !usesPersistentColorOnlyStatus
    ) {
      setPendingFocusTarget(getActiveCompletionFocusTarget(visibleTasks, taskId));
    }

    const completionStatus = buildCompletionStatus(
      activeSemanticSeeds,
      task,
      !task.completed,
    );
    setStatusMessage(completionStatus.message);
    setStatusKind(completionStatus.statusKind);
    setTasks((currentTasks) => toggleTaskCompletion(currentTasks, taskId));
  }

  function handleCreateTask(formData) {
    const newTask = buildCreatedTask(tasks, formData.title);

    setTasks((currentTasks) => [...currentTasks, newTask]);
    setStatusMessage(`${newTask.title} created.`);
    setStatusKind("");

    if (filterId === "completed") {
      window.history.pushState({}, "", TASK_ROUTES.all);
      setCurrentPath(TASK_ROUTES.all);
    }

    closeDialog({ returnFocus: false });
    setPendingFocusTarget({ type: "task-row", taskId: newTask.id });
  }

  function handleDeleteTask(taskId) {
    const task = tasks.find((item) => item.id === taskId);
    if (!task) {
      return;
    }

    const remainingVisibleTasks = visibleTasks.filter((item) => item.id !== taskId);

    setTasks((currentTasks) => deleteTask(currentTasks, taskId));
    const usesSpanishCompletedEmptyState =
      filterId === "completed" &&
      remainingVisibleTasks.length === 0 &&
      hasActiveSemanticSeed(
        activeSemanticSeeds,
        TASK_MANAGER_SEMANTIC_VARIANTS.completedEmptyContentLangEs,
      );

    setStatusMessage(
      usesSpanishCompletedEmptyState
        ? COMPLETED_EMPTY_SPANISH_COPY.deletedStatus
        : `${task.title} deleted.`,
    );
    setStatusKind("");
    closeDialog({ returnFocus: false });
    setPendingFocusTarget(
      remainingVisibleTasks.length === 0
        ? { type: "empty-state-heading" }
        : { type: "create-button" },
    );
  }

  function openDialog(nextDialog, returnFocusElement) {
    returnFocusRef.current = returnFocusElement;
    setActiveDialog(nextDialog);
  }

  function closeDialog({ returnFocus = true } = {}) {
    const returnFocusElement = returnFocusRef.current;

    setActiveDialog(null);
    returnFocusRef.current = null;

    if (!returnFocus) {
      return;
    }

    window.setTimeout(() => {
      if (returnFocusElement?.isConnected) {
        returnFocusElement.focus();
      }
    }, 0);
  }

  return (
    <div className="app-shell" data-testid="task-manager-app">
      <header className="app-header">
        <div>
          <p className="eyebrow">
            {usesSpanishCompletedEmptyState
              ? COMPLETED_EMPTY_SPANISH_COPY.eyebrow
              : "AccessGraph local SPA benchmark"}
          </p>
          <h1>
            {usesSpanishCompletedEmptyState
              ? COMPLETED_EMPTY_SPANISH_COPY.appName
              : "Task Manager"}
          </h1>
        </div>
        <dl
          className="summary-counts"
          aria-label={
            usesSpanishCompletedEmptyState
              ? COMPLETED_EMPTY_SPANISH_COPY.summaryLabel
              : "Task summary"
          }
          role={taskSummaryRole}
        >
          <div>
            <dt>
              {usesSpanishCompletedEmptyState
                ? COMPLETED_EMPTY_SPANISH_COPY.summaryTerms.total
                : "Total"}
            </dt>
            <dd data-testid="summary-total">{displayedCounts.total}</dd>
          </div>
          <div>
            <dt>
              {usesSpanishCompletedEmptyState
                ? COMPLETED_EMPTY_SPANISH_COPY.summaryTerms.active
                : "Active"}
            </dt>
            <dd data-testid="summary-active">{displayedCounts.active}</dd>
          </div>
          <div>
            <dt>
              {usesSpanishCompletedEmptyState
                ? COMPLETED_EMPTY_SPANISH_COPY.summaryTerms.completed
                : "Completed"}
            </dt>
            <dd data-testid="summary-completed">{displayedCounts.completed}</dd>
          </div>
        </dl>
      </header>

      <FilterNav
        ariaLabel={filterNavAriaLabel}
        ariaCurrentFilterId={ariaCurrentFilterId}
        ariaLabelsByFilterId={filterLinkAriaLabels}
        labelsByFilterId={
          usesSpanishCompletedEmptyState
            ? COMPLETED_EMPTY_SPANISH_COPY.filterLabels
            : undefined
        }
        tabIndexesByFilterId={filterLinkTabIndexes}
        currentPath={currentPath}
        onNavigate={handleNavigate}
      />

      <main className="main-content">
        <section
          className="task-panel"
          role={taskPanelRole}
          aria-label={taskPanelAriaLabel}
          aria-labelledby={taskPanelAriaLabel ? undefined : "task-view-heading"}
          data-testid={`task-view-${filterId}`}
        >
          <div className="task-panel-header">
            <div>
              <h2 id="task-view-heading">
                {usesSpanishCompletedEmptyState
                  ? COMPLETED_EMPTY_SPANISH_COPY.viewHeading
                  : getViewHeading(filterId)}
              </h2>
              <p className="view-summary" data-testid="visible-task-count">
                {usesSpanishCompletedEmptyState
                  ? COMPLETED_EMPTY_SPANISH_COPY.visibleCount
                  : getVisibleCountLabel(displayedVisibleTaskCount, filterId)}
              </p>
            </div>
            <button
              type="button"
              className="primary-action"
              aria-label={createTaskButtonAriaLabel}
              data-testid="create-task-button"
              onClick={(event) =>
                openDialog({ type: "create" }, event.currentTarget)
              }
            >
              {usesSpanishCompletedEmptyState
                ? COMPLETED_EMPTY_SPANISH_COPY.createTask
                : "Create task"}
            </button>
          </div>

          {showColorOnlyStatusCard ? (
            <SeededColorStatusTaskCard
              task={colorOnlyStatusTask}
              statusKind={statusKind}
              onToggleCompletion={handleToggleCompletion}
            />
          ) : null}

          <TaskList
            filterId={filterId}
            tasks={renderedVisibleTasks}
            emptyStateTitleOverride={emptyStateTitleOverride}
            emptyStateDescriptionOverride={emptyStateDescriptionOverride}
            emptyStateIllustrationAlt={emptyStateIllustrationAlt}
            emptyStateIllustrationSrc={emptyStateIllustrationSrc}
            activeSemanticSeeds={activeSemanticSeeds}
            outlineSlidesPriorityIconAlt={outlineSlidesPriorityIconAlt}
            outlineSlidesCompletionCheckboxName={outlineSlidesCompletionCheckboxName}
            canToggleCompletion={canToggleCompletion}
            onOpenEdit={(taskId, returnFocusElement) =>
              openDialog({ type: "edit", taskId }, returnFocusElement)
            }
            onOpenDelete={(taskId, returnFocusElement) =>
              openDialog({ type: "delete", taskId }, returnFocusElement)
            }
            onToggleCompletion={handleToggleCompletion}
          />
        </section>
      </main>

      {showColorOnlyStatusCard ? null : (
        <StatusRegion message={statusMessage} statusKind={statusKind} />
      )}

      {activeDialog?.type === "create" ? (
        <TaskDialog
          mode="create"
          activeSemanticSeeds={activeSemanticSeeds}
          onCancel={closeDialog}
          onCreate={handleCreateTask}
        />
      ) : null}
      {activeDialog?.type === "edit" && activeDialogTask ? (
        <TaskDialog
          mode="edit"
          task={activeDialogTask}
          activeSemanticSeeds={activeSemanticSeeds}
          onCancel={closeDialog}
        />
      ) : null}
      {activeDialog?.type === "delete" && activeDialogTask ? (
        <DeleteDialog
          activeSemanticSeeds={activeSemanticSeeds}
          confirmButtonLabelOverride={benchmarkDeleteConfirmButtonLabel}
          headingOverride={
            filterId !== "completed" && activeDialogTask.id === "task-review-copy"
              ? getTaskManagerEffect(
                  resolvedBenchmarkEffects,
                  TASK_MANAGER_SUBJECTS.deleteDialog.heading.id,
                  "textContent",
                )
              : undefined
          }
          task={activeDialogTask}
          onCancel={closeDialog}
          onConfirm={handleDeleteTask}
        />
      ) : null}
    </div>
  );
}

function SeededColorStatusTaskCard({
  task,
  statusKind,
  onToggleCompletion,
}) {
  return (
    <div
      className="seeded-color-status-task"
      data-testid={`task-${task.id}`}
    >
      <label className="completion-control">
        <input
          type="checkbox"
          checked={false}
          aria-label={`Mark ${task.title} complete`}
          data-testid={`task-complete-${task.id}`}
          onChange={() => onToggleCompletion(task.id)}
        />
        <span aria-hidden="true" />
      </label>
      <div className="seeded-color-status-content">
        <h3 data-testid={`task-title-${task.id}`}>{task.title}</h3>
        <StatusRegion message="Task status" statusKind={statusKind} />
      </div>
    </div>
  );
}

function getActiveCompletionFocusTarget(visibleTasks, completedTaskId) {
  const completedTaskIndex = visibleTasks.findIndex(
    (task) => task.id === completedTaskId,
  );
  const remainingTasks = visibleTasks.filter(
    (task) => task.id !== completedTaskId,
  );

  if (remainingTasks.length === 0) {
    return { type: "create-button" };
  }

  const nextTaskIndex =
    completedTaskIndex < 0
      ? 0
      : Math.min(completedTaskIndex, remainingTasks.length - 1);

  return {
    type: "completion-checkbox",
    taskId: remainingTasks[nextTaskIndex].id,
  };
}

function getFocusTargetSelector(target) {
  if (target.type === "task-row") {
    return `[data-testid="task-${target.taskId}"]`;
  }

  if (target.type === "completion-checkbox") {
    return `[data-testid="task-complete-${target.taskId}"]`;
  }

  if (target.type === "create-button") {
    return '[data-testid="create-task-button"]';
  }

  if (target.type === "empty-state-heading") {
    return '[data-testid="empty-state-heading"]';
  }

  return null;
}

function getViewHeading(filterId) {
  if (filterId === "active") {
    return "Active tasks";
  }

  if (filterId === "completed") {
    return "Completed tasks";
  }

  return "All tasks";
}

function getVisibleCountLabel(count, filterId) {
  const label =
    filterId === "active"
      ? "active"
      : filterId === "completed"
        ? "completed"
        : "total";

  return `${count} ${label} ${count === 1 ? "task" : "tasks"} visible`;
}
