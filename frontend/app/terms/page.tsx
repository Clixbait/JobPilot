import type { Metadata } from "next";
import LegalPage, { CONTACT_EMAIL } from "@/components/LegalPage";

export const metadata: Metadata = { title: "Terms - JobPilot" };

export default function Terms() {
  return (
    <LegalPage title="Terms of Use" updated="9 December 2026">
      <p>JobPilot is a free, invite-only personal project, provided as-is while it&apos;s in beta.</p>
      <section>
        <h2>Using JobPilot</h2>
        <ul>
          <li>
            You&apos;re responsible for the emails sent from your account. Review drafts before sending, and only turn on
            auto-send if you&apos;re comfortable with it.
          </li>
          <li>AI-written text can be wrong. Check names, dates and details before anything goes to an employer.</li>
          <li>Don&apos;t use JobPilot to send spam or bulk unsolicited email.</li>
        </ul>
      </section>
      <section>
        <h2>No guarantees</h2>
        <p>
          JobPilot may miss or misclassify emails, may be unavailable at times, and features may change. Don&apos;t rely
          on it as your only record of interviews or deadlines. Usage limits apply to keep the service running.
        </p>
      </section>
      <section>
        <h2>Ending your use</h2>
        <p>You can delete your account at any time from Settings. Access can be removed if JobPilot is misused.</p>
      </section>
      <section>
        <h2>Contact</h2>
        <p>Contact {CONTACT_EMAIL} with any questions.</p>
      </section>
    </LegalPage>
  );
}
