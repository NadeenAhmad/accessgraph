import { FILTERS } from "../utils/routes.js";

export function FilterNav({
  ariaLabel = "Task filters",
  ariaCurrentFilterId,
  ariaLabelsByFilterId = {},
  labelsByFilterId = {},
  tabIndexesByFilterId = {},
  currentPath,
  onNavigate,
}) {
  return (
    <nav className="filter-nav" aria-label={ariaLabel} data-testid="filter-nav">
      <ul>
        {FILTERS.map((filter) => {
          const isVisuallyCurrent = filter.path === currentPath;
          const isAriaCurrent = ariaCurrentFilterId === undefined
            ? isVisuallyCurrent
            : filter.id === ariaCurrentFilterId;

          return (
            <li key={filter.id}>
              <a
                href={filter.path}
                aria-label={ariaLabelsByFilterId[filter.id]}
                aria-current={isAriaCurrent ? "page" : undefined}
                tabIndex={tabIndexesByFilterId[filter.id]}
                className={isVisuallyCurrent ? "filter-link active" : "filter-link"}
                data-testid={filter.testId}
                onClick={(event) => {
                  event.preventDefault();
                  onNavigate(filter.path);
                }}
              >
                {labelsByFilterId[filter.id] ?? filter.label}
              </a>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
