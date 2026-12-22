function subject(id, testId, description, validationTarget = testId) {
  if (Array.isArray(validationTarget)) {
    return Object.freeze({
      id,
      testId,
      description,
      validationTargetTestIds: Object.freeze([...validationTarget]),
    });
  }
  return Object.freeze({ id, testId, description, validationTargetTestId: validationTarget });
}

function documentSubject(id, description) {
  return Object.freeze({
    id,
    testId: "task-manager-app",
    description,
    validationTargetDomPath: "document>html[0]",
  });
}

export const TASK_MANAGER_SUBJECTS = Object.freeze({
  document: documentSubject(
    "taskManager.document",
    "Task Manager document root.",
  ),
  createSuccessPage: subject(
    "taskManager.createSuccessPage",
    "task-manager-app",
    "All tasks page after a task is created.",
    "document-title",
  ),
  createDialog: Object.freeze({
    saveButton: subject(
      "taskManager.createDialog.saveButton",
      "create-task-dialog-save",
      "Submit button in the Create task dialog.",
    ),
    titleError: subject(
      "taskManager.createDialog.titleError",
      "create-task-dialog-title-error",
      "Required-title validation message in the Create task dialog.",
    ),
  }),
  editDialog: Object.freeze({
    heading: subject(
      "taskManager.editDialog.heading",
      "edit-task-dialog-title",
      "Heading in the existing-task Edit dialog.",
    ),
    titleFieldLabel: subject(
      "taskManager.editDialog.titleFieldLabel",
      "edit-task-dialog-title-label",
      "Label for the existing task title field in the Edit dialog.",
    ),
  }),
  deleteDialog: Object.freeze({
    heading: subject(
      "taskManager.deleteDialog.heading",
      "delete-task-dialog-title",
      "Heading in the task-specific Delete dialog.",
    ),
    confirmButton: subject(
      "taskManager.deleteDialog.confirmButton",
      "delete-task-dialog-confirm",
      "Confirmation button in the task-specific Delete dialog.",
    ),
  }),
  filters: Object.freeze({
    navigation: subject(
      "taskManager.filters.navigation",
      "filter-nav",
      "Navigation landmark containing the task-filter links.",
    ),
    activeLink: subject(
      "taskManager.filters.activeLink",
      "filter-active",
      "Navigation link for the Active tasks view.",
    ),
    currentPageIndicator: subject(
      "taskManager.filters.currentPageIndicator",
      "filter-nav",
      "Current-page semantics for the task-filter navigation.",
      ["filter-active", "filter-completed"],
    ),
  }),
  tasks: Object.freeze({
    allPanel: subject(
      "taskManager.tasks.allPanel",
      "task-view-all",
      "Named region containing the All tasks view.",
    ),
    outlineSlidesCompletionCheckbox: subject(
      "taskManager.tasks.outlineSlidesCompletionCheckbox",
      "task-complete-task-outline-slides",
      "Completion checkbox for the Prepare slide outline task.",
    ),
    activePanel: subject(
      "taskManager.tasks.activePanel",
      "task-view-active",
      "Named region containing the Active tasks view.",
    ),
    outlineSlidesPriorityIcon: subject(
      "taskManager.tasks.outlineSlidesPriorityIcon",
      "task-priority-icon-task-outline-slides",
      "Priority illustration beside the Prepare slide outline task.",
      [
        "task-priority-icon-task-outline-slides",
        "task-task-outline-slides",
      ],
    ),
  }),
  completed: Object.freeze({
    emptyPage: subject(
      "taskManager.completed.emptyPage",
      "empty-state",
      "Completed tasks page after the final completed task is deleted.",
      "document-title",
    ),
    emptyHeading: subject(
      "taskManager.completed.emptyHeading",
      "empty-state-heading",
      "Heading in the completed-tasks empty state.",
    ),
    emptyIllustration: subject(
      "taskManager.completed.emptyIllustration",
      "empty-state-illustration",
      "Illustration in the completed-tasks empty state.",
    ),
  }),
});

export const TASK_MANAGER_SUBJECT_LIST = Object.freeze([
  TASK_MANAGER_SUBJECTS.document,
  TASK_MANAGER_SUBJECTS.createSuccessPage,
  TASK_MANAGER_SUBJECTS.createDialog.saveButton,
  TASK_MANAGER_SUBJECTS.createDialog.titleError,
  TASK_MANAGER_SUBJECTS.editDialog.heading,
  TASK_MANAGER_SUBJECTS.editDialog.titleFieldLabel,
  TASK_MANAGER_SUBJECTS.deleteDialog.heading,
  TASK_MANAGER_SUBJECTS.deleteDialog.confirmButton,
  TASK_MANAGER_SUBJECTS.filters.navigation,
  TASK_MANAGER_SUBJECTS.filters.activeLink,
  TASK_MANAGER_SUBJECTS.filters.currentPageIndicator,
  TASK_MANAGER_SUBJECTS.tasks.allPanel,
  TASK_MANAGER_SUBJECTS.tasks.outlineSlidesCompletionCheckbox,
  TASK_MANAGER_SUBJECTS.tasks.activePanel,
  TASK_MANAGER_SUBJECTS.tasks.outlineSlidesPriorityIcon,
  TASK_MANAGER_SUBJECTS.completed.emptyPage,
  TASK_MANAGER_SUBJECTS.completed.emptyHeading,
  TASK_MANAGER_SUBJECTS.completed.emptyIllustration,
]);

export const TASK_MANAGER_SUBJECT_BY_ID = Object.freeze(
  Object.fromEntries(TASK_MANAGER_SUBJECT_LIST.map((item) => [item.id, item])),
);
