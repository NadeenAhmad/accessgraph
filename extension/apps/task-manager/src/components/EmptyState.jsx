const EMPTY_COPY = {
  all: {
    title: "No tasks yet",
    description: "Create a task to start the benchmark workflow.",
  },
  active: {
    title: "No active tasks",
    description: "Active tasks will appear here when they are not completed.",
  },
  completed: {
    title: "No completed tasks",
    description: "Completed tasks will appear here after they are marked done.",
  },
};

const COMPLETED_EMPTY_ILLUSTRATION_SRC =
  "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='96' height='72' viewBox='0 0 96 72'%3E%3Crect width='96' height='72' rx='12' fill='%23e5f2ec'/%3E%3Crect x='23' y='18' width='50' height='36' rx='6' fill='%23ffffff' stroke='%239fb0aa' stroke-width='2'/%3E%3Cpath d='M34 36l8 8 20-22' fill='none' stroke='%2324483b' stroke-width='5' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E";

export function EmptyState({
  filterId,
  titleOverride,
  descriptionOverride,
  illustrationAlt,
  illustrationSrc,
}) {
  const copy = EMPTY_COPY[filterId] ?? EMPTY_COPY.all;
  const title = titleOverride ?? copy.title;

  return (
    <div className="empty-state" data-testid="empty-state">
      {illustrationAlt ? (
        <img
          className="empty-state-illustration"
          src={illustrationSrc ?? COMPLETED_EMPTY_ILLUSTRATION_SRC}
          alt={illustrationAlt}
          data-testid="empty-state-illustration"
        />
      ) : null}
      <h3 tabIndex="-1" data-testid="empty-state-heading">
        {title}
      </h3>
      <p>{descriptionOverride ?? copy.description}</p>
    </div>
  );
}
