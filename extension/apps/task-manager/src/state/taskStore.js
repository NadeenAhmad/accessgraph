import { CREATED_TASK_DEFAULTS } from "../data/fixtures.js";

export function getTaskCounts(tasks) {
  const completed = tasks.filter((task) => task.completed).length;
  const active = tasks.length - completed;

  return {
    total: tasks.length,
    active,
    completed,
  };
}

export function getVisibleTasks(tasks, filterId) {
  if (filterId === "active") {
    return tasks.filter((task) => !task.completed);
  }

  if (filterId === "completed") {
    return tasks.filter((task) => task.completed);
  }

  return tasks;
}

export function toggleTaskCompletion(tasks, taskId) {
  return tasks.map((task) =>
    task.id === taskId ? { ...task, completed: !task.completed } : task,
  );
}

export function deleteTask(tasks, taskId) {
  return tasks.filter((task) => task.id !== taskId);
}

export function buildCreatedTask(tasks, title) {
  return {
    id: getNextCreatedTaskId(tasks),
    title: title.trim(),
    ...CREATED_TASK_DEFAULTS,
  };
}

function getNextCreatedTaskId(tasks) {
  const nextNumber =
    tasks.reduce((currentMax, task) => {
      const match = /^task-created-(\d+)$/.exec(task.id);

      if (!match) {
        return currentMax;
      }

      return Math.max(currentMax, Number(match[1]));
    }, 0) + 1;

  return `task-created-${nextNumber}`;
}
