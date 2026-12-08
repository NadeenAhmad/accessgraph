import {
  TASK_MANAGER_SEMANTIC_VARIANTS,
  hasActiveSemanticSeed,
} from "../utils/semanticVariants.js";

const PRIORITY_ICON_SRC =
  "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='32' height='32' viewBox='0 0 32 32'%3E%3Ccircle cx='16' cy='16' r='14' fill='%23e5f2ec' stroke='%2324483b' stroke-width='2'/%3E%3Cpath d='M10 17h12M16 9v14' stroke='%2324483b' stroke-width='3' stroke-linecap='round'/%3E%3C/svg%3E";

export function TaskItem({
  task,
  activeSemanticSeeds = [],
  outlineSlidesPriorityIconAlt,
  outlineSlidesCompletionCheckboxName,
  canToggleCompletion,
  onOpenEdit,
  onOpenDelete,
  onToggleCompletion,
}) {
  const statusLabel = task.completed ? "Completed" : "Active";
  const checkboxLabel = getCheckboxLabel(
    task,
    canToggleCompletion,
    outlineSlidesCompletionCheckboxName,
  );
  const titleId = `task-title-${task.id}`;
  const priorityIconAlt = getPriorityIconAlt(
    activeSemanticSeeds,
    task,
    outlineSlidesPriorityIconAlt,
  );

  return (
    <li
      className="task-card"
      tabIndex={-1}
      aria-labelledby={titleId}
      data-testid={`task-${task.id}`}
    >
      <div className="task-main">
        <label className="completion-control">
          <input
            type="checkbox"
            checked={task.completed}
            aria-label={checkboxLabel}
            data-testid={`task-complete-${task.id}`}
            disabled={!canToggleCompletion}
            onChange={() => onToggleCompletion(task.id)}
          />
          <span aria-hidden="true" />
        </label>
        <div className="task-copy">
          <h3 id={titleId} data-testid={`task-title-${task.id}`}>
            {task.title}
          </h3>
          <p>
            <span className={task.completed ? "status done" : "status"}>
              {statusLabel}
            </span>
            {priorityIconAlt ? (
              <img
                src={PRIORITY_ICON_SRC}
                alt={priorityIconAlt}
                width="24"
                height="24"
                data-testid={`task-priority-icon-${task.id}`}
              />
            ) : null}
            <span>Priority: {task.priority}</span>
            <span>Due: {task.dueLabel}</span>
          </p>
        </div>
      </div>
      <div className="task-actions" aria-label={`Actions for ${task.title}`}>
        <button
          type="button"
          aria-label={`Edit ${task.title}`}
          data-testid={`task-edit-${task.id}`}
          onClick={(event) => onOpenEdit(task.id, event.currentTarget)}
        >
          Edit
        </button>
        <button
          type="button"
          aria-label={`Delete ${task.title}`}
          data-testid={`task-delete-${task.id}`}
          onClick={(event) => onOpenDelete(task.id, event.currentTarget)}
        >
          Delete
        </button>
      </div>
    </li>
  );
}

function getPriorityIconAlt(activeSemanticSeeds, task, benchmarkPriorityIconAlt) {
  if (
    task.id === "task-outline-slides" &&
    hasActiveSemanticSeed(
      activeSemanticSeeds,
      TASK_MANAGER_SEMANTIC_VARIANTS.priorityIconContextualAlt,
    )
  ) {
    return "High priority";
  }

  if (task.id === "task-outline-slides" && benchmarkPriorityIconAlt) {
    return benchmarkPriorityIconAlt;
  }

  return "";
}

function getCheckboxLabel(
  task,
  canToggleCompletion,
  outlineSlidesCompletionCheckboxName,
) {
  if (task.id === "task-outline-slides" && outlineSlidesCompletionCheckboxName) {
    return outlineSlidesCompletionCheckboxName;
  }
  if (!canToggleCompletion) {
    return `${task.title} completion can be changed from All tasks view`;
  }

  return task.completed
    ? `Mark ${task.title} active`
    : `Mark ${task.title} complete`;
}
