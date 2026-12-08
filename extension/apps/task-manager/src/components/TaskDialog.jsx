import { useEffect, useRef, useState } from "react";
import {
  getTaskManagerEffect,
  resolveTaskManagerEffects,
  selectTaskManagerBenchmarkSeedIds,
  TASK_MANAGER_SUBJECTS,
} from "../benchmark/effects.js";
import { CREATED_TASK_DEFAULTS } from "../data/fixtures.js";
import { trapDialogTabKey } from "../utils/dialogFocus.js";
import {
  TASK_MANAGER_SEMANTIC_VARIANTS,
  hasActiveSemanticSeed,
} from "../utils/semanticVariants.js";

const TITLE_REQUIRED_ERROR = "Enter a task title.";

export function TaskDialog({
  mode,
  task,
  activeSemanticSeeds = [],
  onCancel,
  onCreate,
}) {
  const dialogRef = useRef(null);
  const initialFocusRef = useRef(null);
  const isEdit = mode === "edit";
  const idSuffix = isEdit ? task.id : "create";
  const titleId = `${mode}-task-dialog-title-${idSuffix}`;
  const descriptionId = `${mode}-task-dialog-description-${idSuffix}`;
  const titleFieldId = `${mode}-task-title-field-${idSuffix}`;
  const titleErrorId = "create-task-title-error";
  const resolvedEffects = resolveTaskManagerEffects(
    selectTaskManagerBenchmarkSeedIds(activeSemanticSeeds),
  );
  const cleanTitle = isEdit ? `Edit ${task.title}` : "Create task";
  const title = isEdit
    ? getTaskManagerEffect(
        resolvedEffects,
        TASK_MANAGER_SUBJECTS.editDialog.heading.id,
        "textContent",
        cleanTitle,
      )
    : cleanTitle;
  const titleFieldLabel = isEdit
    ? getTaskManagerEffect(
        resolvedEffects,
        TASK_MANAGER_SUBJECTS.editDialog.titleFieldLabel.id,
        "labelText",
        "Task title",
      )
    : "Task title";
  const description = getDialogDescription(isEdit, task);
  const createSaveAriaLabel = isEdit
    ? undefined
    : getTaskManagerEffect(
        resolvedEffects,
        TASK_MANAGER_SUBJECTS.createDialog.saveButton.id,
        "accessibleName",
      );
  const createTitleRequiredError = isEdit
    ? TITLE_REQUIRED_ERROR
    : getTaskManagerEffect(
        resolvedEffects,
        TASK_MANAGER_SUBJECTS.createDialog.titleError.id,
        "textContent",
        TITLE_REQUIRED_ERROR,
      );
  const showCreateDialogSpanishHelp =
    !isEdit &&
    hasActiveSemanticSeed(
      activeSemanticSeeds,
      TASK_MANAGER_SEMANTIC_VARIANTS.createDialogHelpMissingLangEs,
    );
  const useCreatePriorityPositiveTabindex =
    !isEdit &&
    hasActiveSemanticSeed(
      activeSemanticSeeds,
      TASK_MANAGER_SEMANTIC_VARIANTS.createDialogPriorityPositiveTabindex,
    );
  const [titleValue, setTitleValue] = useState(isEdit ? task.title : "");
  const [titleError, setTitleError] = useState("");

  useEffect(() => {
    const dialog = dialogRef.current;

    if (!dialog) {
      return undefined;
    }

    if (!dialog.open) {
      dialog.showModal();
    }

    window.setTimeout(() => {
      initialFocusRef.current?.focus();
    }, 0);

    return () => {
      if (dialog.open) {
        dialog.close();
      }
    };
  }, [mode, task?.id]);

  useEffect(() => {
    setTitleValue(isEdit ? task.title : "");
    setTitleError("");
  }, [isEdit, task?.id, task?.title]);

  function handleCancel(event) {
    event.preventDefault();
    onCancel();
  }

  function handleKeyDown(event) {
    trapDialogTabKey(event, dialogRef.current);
  }

  function handleTitleChange(event) {
    setTitleValue(event.target.value);

    if (titleError) {
      setTitleError("");
    }
  }

  function handleSubmit(event) {
    event.preventDefault();

    if (isEdit) {
      return;
    }

    const trimmedTitle = titleValue.trim();

    if (!trimmedTitle) {
      setTitleError(createTitleRequiredError);

      window.setTimeout(() => {
        initialFocusRef.current?.focus();
      }, 0);

      return;
    }

    onCreate({ title: trimmedTitle });
  }

  return (
    <dialog
      ref={dialogRef}
      className="task-dialog"
      aria-labelledby={titleId}
      aria-describedby={descriptionId}
      aria-modal="true"
      data-testid={`${mode}-task-dialog`}
      onCancel={handleCancel}
      onKeyDown={handleKeyDown}
    >
      <div className="dialog-header">
        <h2 id={titleId} data-testid={`${mode}-task-dialog-title`}>
          {title}
        </h2>
      </div>

      <form onSubmit={handleSubmit} noValidate>
        <div className="dialog-body">
          <p id={descriptionId}>{description}</p>
          {showCreateDialogSpanishHelp ? (
            <p className="field-note" data-testid="create-task-dialog-help">
              Para organizar su trabajo, escriba el titulo de la tarea antes de guardar.
            </p>
          ) : null}
          <label className="field" htmlFor={titleFieldId}>
            <span data-testid={`${mode}-task-dialog-title-label`}>
              {titleFieldLabel}
            </span>
            <input
              ref={initialFocusRef}
              id={titleFieldId}
              type="text"
              value={titleValue}
              readOnly={isEdit}
              aria-describedby={!isEdit && titleError ? titleErrorId : undefined}
              aria-errormessage={!isEdit && titleError ? titleErrorId : undefined}
              aria-invalid={!isEdit && titleError ? "true" : undefined}
              aria-required={!isEdit ? "true" : undefined}
              tabIndex={useCreatePriorityPositiveTabindex ? -1 : undefined}
              data-testid={`${mode}-task-dialog-title-field`}
              onChange={handleTitleChange}
            />
          </label>
          {!isEdit && titleError ? (
            <p
              id={titleErrorId}
              className="field-error"
              data-testid="create-task-dialog-title-error"
            >
              {titleError}
            </p>
          ) : null}
          <label className="field">
            <span>Priority</span>
            <input
              type="text"
              value={isEdit ? task.priority : CREATED_TASK_DEFAULTS.priority}
              readOnly
              tabIndex={useCreatePriorityPositiveTabindex ? 1 : undefined}
              data-testid={`${mode}-task-dialog-priority-field`}
            />
          </label>
          {!isEdit ? (
            <p className="field-note" data-testid="create-task-dialog-due-note">
              Due: {CREATED_TASK_DEFAULTS.dueLabel}
            </p>
          ) : null}
        </div>

        <div className="dialog-actions">
          <button
            type="button"
            data-testid={`${mode}-task-dialog-cancel`}
            onClick={onCancel}
          >
            Cancel
          </button>
          {isEdit ? (
            <button
              type="button"
              data-testid="edit-task-dialog-save-disabled"
              disabled
            >
              Save
            </button>
          ) : (
            <button
              type="submit"
              aria-label={createSaveAriaLabel}
              data-testid="create-task-dialog-save"
            >
              Save
            </button>
          )}
        </div>
      </form>
    </dialog>
  );
}

function getDialogDescription(isEdit, task) {
  return isEdit
    ? `Task selected: ${task.title}.`
    : `Task details for a new active item. Priority defaults to ${CREATED_TASK_DEFAULTS.priority}.`;
}
