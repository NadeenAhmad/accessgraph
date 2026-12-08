import { getBookingEffect } from "../benchmark/effects.js";
import { BOOKING_SUBJECTS } from "../benchmark/subjects.js";
import { BOOKING_ROUTES } from "../utils/routes.js";
import { WorkflowLink } from "./WorkflowLink.jsx";

export function AppHeader({ benchmarkEffects = {}, currentPath, onNavigate }) {
  const navigationName = getBookingEffect(
    benchmarkEffects,
    BOOKING_SUBJECTS.navigation.general.id,
    "accessibleName",
    "General navigation",
  );

  return (
    <header className="app-header">
      <div>
        <p className="eyebrow">AccessGraph local SPA benchmark</p>
        <p className="app-name">Booking Scheduler</p>
      </div>

      <nav
        className="global-nav"
        aria-label={navigationName}
        data-testid={BOOKING_SUBJECTS.navigation.general.testId}
      >
        <WorkflowLink
          to={BOOKING_ROUTES.help}
          onNavigate={onNavigate}
          aria-current={currentPath === BOOKING_ROUTES.help ? "page" : undefined}
        >
          Help &amp; policies
        </WorkflowLink>
      </nav>
    </header>
  );
}
