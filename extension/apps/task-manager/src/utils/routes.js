export const TASK_ROUTES = {
  all: "/tasks",
  active: "/tasks/active",
  completed: "/tasks/completed",
};

export const FILTERS = [
  {
    id: "all",
    label: "All",
    path: TASK_ROUTES.all,
    testId: "filter-all",
  },
  {
    id: "active",
    label: "Active",
    path: TASK_ROUTES.active,
    testId: "filter-active",
  },
  {
    id: "completed",
    label: "Completed",
    path: TASK_ROUTES.completed,
    testId: "filter-completed",
  },
];

export function normalizeRoute(pathname) {
  if (pathname === TASK_ROUTES.active || pathname === TASK_ROUTES.completed) {
    return pathname;
  }

  return TASK_ROUTES.all;
}

export function getFilterId(pathname) {
  const route = normalizeRoute(pathname);

  if (route === TASK_ROUTES.active) {
    return "active";
  }

  if (route === TASK_ROUTES.completed) {
    return "completed";
  }

  return "all";
}
