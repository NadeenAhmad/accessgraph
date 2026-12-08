import { getBookingEffect } from "../benchmark/effects.js";
import { BOOKING_SUBJECTS } from "../benchmark/subjects.js";
import { BOOKING_ROUTES } from "../utils/routes.js";
import { WorkflowLink } from "./WorkflowLink.jsx";

const BOOKING_STEPS = [
  {
    id: "services",
    label: "Service",
    path: BOOKING_ROUTES.services,
  },
  {
    id: "schedule",
    label: "Schedule",
    path: BOOKING_ROUTES.schedule,
  },
  {
    id: "details",
    label: "Details",
    path: BOOKING_ROUTES.details,
  },
  {
    id: "review",
    label: "Review",
    path: BOOKING_ROUTES.review,
  },
  {
    id: "confirmation",
    label: "Confirmation",
    path: BOOKING_ROUTES.confirmation,
  },
];

export function StepProgress({
  benchmarkEffects = {},
  currentStep,
  stepStates,
  onNavigate,
  allowNavigation = true,
}) {
  const accessibleName = getBookingEffect(
    benchmarkEffects,
    BOOKING_SUBJECTS.progress.navigation.id,
    "accessibleName",
    "Booking progress",
  );

  return (
    <nav
      className="step-progress"
      aria-label={accessibleName}
      data-testid="booking-progress"
    >
      <h2>Booking progress</h2>
      <ol>
        {BOOKING_STEPS.map((step) => {
          const isCurrent = step.id === currentStep;
          const stepState = stepStates[step.id];
          const stateLabel = getStateLabel(stepState);
          const isReachable =
            allowNavigation &&
            (stepState === "completed" || stepState === "available");
          const ariaCurrent = getBookingEffect(
            benchmarkEffects,
            BOOKING_SUBJECTS.progress[step.id].id,
            "ariaCurrent",
            isCurrent ? "step" : undefined,
          );

          return (
            <li
              key={step.id}
              className={`progress-step is-${stepState}`}
              aria-current={ariaCurrent}
              data-state={stepState}
              data-testid={`booking-progress-${step.id}`}
            >
              {isReachable ? (
                <WorkflowLink
                  className="progress-link"
                  to={step.path}
                  onNavigate={onNavigate}
                >
                  <span className="progress-label">{step.label}</span>
                </WorkflowLink>
              ) : (
                <span className="progress-label">{step.label}</span>
              )}
              <span className="progress-state">{stateLabel}</span>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}

function getStateLabel(stepState) {
  if (stepState === "current") {
    return "Current step";
  }

  if (stepState === "completed") {
    return "Completed";
  }

  if (stepState === "available") {
    return "Available";
  }

  return "Not available";
}
