import { useEffect, useRef } from "react";
import { trapDialogTabKey } from "../utils/dialogFocus.js";
import {
  TASK_MANAGER_SEMANTIC_VARIANTS,
  hasActiveSemanticSeed,
} from "../utils/semanticVariants.js";

export function DeleteDialog({
  activeSemanticSeeds = [],
  confirmButtonLabelOverride,
  headingOverride,
  task,
  onCancel,
  onConfirm,
}) {
  const dialogRef = useRef(null);
  const cancelButtonRef = useRef(null);
  const titleId = "delete-task-dialog-title";
  const descriptionId = "delete-task-dialog-description";
  const usesHistoricalLabelMutation = hasActiveSemanticSeed(
    activeSemanticSeeds,
    TASK_MANAGER_SEMANTIC_VARIANTS.deleteConfirmLabelSaveChanges,
  );
  const usesGenericLabelOverride =
    confirmButtonLabelOverride !== undefined && !usesHistoricalLabelMutation;
  const confirmButtonAriaLabel = usesGenericLabelOverride
    ? undefined
    : getConfirmButtonAriaLabel(activeSemanticSeeds);
  const confirmButtonLabel = usesGenericLabelOverride
    ? confirmButtonLabelOverride
    : getConfirmButtonLabel(activeSemanticSeeds);

  useEffect(() => {
    const dialog = dialogRef.current;

    if (!dialog) {
      return undefined;
    }

    if (!dialog.open) {
      dialog.showModal();
    }

    window.setTimeout(() => {
      cancelButtonRef.current?.focus();
    }, 0);

    return () => {
      if (dialog.open) {
        dialog.close();
      }
    };
  }, [task.id]);

  function handleCancel(event) {
    event.preventDefault();
    onCancel();
  }

  function handleKeyDown(event) {
    trapDialogTabKey(event, dialogRef.current);
  }

  return (
    <dialog
      ref={dialogRef}
      id="delete-task-dialog"
      className="task-dialog"
      aria-labelledby={titleId}
      aria-describedby={descriptionId}
      aria-modal="true"
      data-testid="delete-task-dialog"
      onCancel={handleCancel}
      onKeyDown={handleKeyDown}
    >
      <div className="dialog-header">
        <h2 id={titleId} data-testid="delete-task-dialog-title">
          {headingOverride ?? `Delete ${task.title}?`}
        </h2>
      </div>

      <div className="dialog-body">
        <p id={descriptionId}>
          This task will be removed from your task list.
        </p>
      </div>

      <div className="dialog-actions">
        <button
          ref={cancelButtonRef}
          type="button"
          data-testid="delete-task-dialog-cancel"
          onClick={onCancel}
        >
          Cancel
        </button>
        <button
          type="button"
          aria-label={confirmButtonAriaLabel}
          data-testid="delete-task-dialog-confirm"
          onClick={() => onConfirm(task.id)}
        >
          {confirmButtonLabel}
        </button>
      </div>
    </dialog>
  );
}

function getConfirmButtonLabel(activeSemanticSeeds) {
  if (
    hasActiveSemanticSeed(
      activeSemanticSeeds,
      TASK_MANAGER_SEMANTIC_VARIANTS.deleteConfirmLabelSaveChanges,
    )
  ) {
    return "Save changes";
  }

  return "Delete";
}

function getConfirmButtonAriaLabel(activeSemanticSeeds) {
  if (
    hasActiveSemanticSeed(
      activeSemanticSeeds,
      TASK_MANAGER_SEMANTIC_VARIANTS.deleteConfirmLabelSaveChanges,
    )
  ) {
    return "Save changes";
  }

  if (
    hasActiveSemanticSeed(
      activeSemanticSeeds,
      TASK_MANAGER_SEMANTIC_VARIANTS.deleteConfirmNameSave,
    )
  ) {
    return "Save task";
  }

  return undefined;
}
