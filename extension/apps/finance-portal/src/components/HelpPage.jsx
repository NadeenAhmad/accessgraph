import { getFinanceEffect } from "../benchmark/effects.js";
import { FINANCE_SUBJECTS } from "../benchmark/subjects.js";

const S = FINANCE_SUBJECTS.help;

const INSURANCE_PARTNER_URL = "https://insurance.fennick-partner.example/";

export function HelpPage({ benchmarkEffects, onNavigate }) {
  const effect = (subject, property, cleanValue) =>
    getFinanceEffect(benchmarkEffects, subject.id, property, cleanValue);

  return (
    <div className="page help-page">
      <h1 tabIndex={-1}>Help and support</h1>

      <section aria-labelledby="tutorial-heading" data-testid="tutorial-section">
        <h2 id="tutorial-heading">Video: How to send a transfer</h2>
        <video
          controls
          preload="metadata"
          width="480"
          aria-label="How to send a transfer"
          src="/media/transfer-tutorial.mp4"
          data-testid={S.tutorialCaptions.testId}
        >
          <track
            kind="captions"
            srcLang="en"
            label="English"
            src={effect(S.tutorialCaptions, "trackSrc", "/media/transfer-tutorial.en.vtt")}
            default
          />
        </video>
      </section>

      <section aria-labelledby="branch-heading">
        <h2 id="branch-heading">Visit a branch</h2>
        <figure className="map">
          <img
            src="/images/branch-map.svg"
            alt={effect(S.branchMap, "alt", "Map showing the branch at Königstraße 10")}
            width="360"
            height="240"
            data-testid={S.branchMap.testId}
          />
        </figure>
        <address data-testid="branch-address">
          Fennick Bank Stuttgart<br />
          Königstraße 10<br />
          70173 Stuttgart
        </address>
        <p>Open Monday to Friday, 9:00 to 17:00.</p>
      </section>

      <section aria-labelledby="arabic-heading">
        <h2 id="arabic-heading">Support in Arabic</h2>
        <p>Our support team also speaks Arabic. The following notice is in Arabic.</p>
        <p
          lang={effect(S.arabicNotice, "lang", "ar")}
          dir="rtl"
          data-testid={S.arabicNotice.testId}
        >
          يمكنكم التحدث مع فريق خدمة العملاء باللغة العربية من الاثنين إلى الجمعة، من الساعة التاسعة صباحاً حتى الساعة الخامسة مساءً.
        </p>
      </section>

      <section aria-labelledby="hours-notice-heading">
        <h2 id="hours-notice-heading">New opening hours</h2>
        <p lang={effect(S.englishNotice, "lang", "en")} data-testid={S.englishNotice.testId}>
          From 1 April 2026, our branches are open from 9:00 to 17:00 on weekdays
          and are closed on Saturdays.
        </p>
        <p lang={effect(S.frenchNotice, "lang", "fr")} data-testid={S.frenchNotice.testId}>
          À partir du 1er avril 2026, nos agences sont ouvertes de 9 h à 17 h en
          semaine et sont fermées le samedi.
        </p>
      </section>

      <section aria-labelledby="insurance-heading">
        <h2 id="insurance-heading">Insurance</h2>
        <p>Travel and home insurance for Fennick customers is provided by our partner.</p>
        <p>
          <a
            href={INSURANCE_PARTNER_URL}
            onClick={(event) => {
              // Clean behavior: a normal external link. A configured in-app target overrides it.
              const inAppTarget = effect(S.insurancePartnerLink, "activationTarget", null);
              if (inAppTarget) {
                event.preventDefault();
                onNavigate(inAppTarget);
              }
            }}
            data-testid={S.insurancePartnerLink.testId}
          >
            Visit our insurance partner (opens partner site)
          </a>
        </p>
      </section>

      <section aria-labelledby="contact-heading">
        <h2 id="contact-heading">Contact us</h2>
        <p>Call 0711 555 0100, Monday to Friday, 8:00 to 20:00.</p>
      </section>
    </div>
  );
}
