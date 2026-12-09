import type { Metadata } from "next";
import LegalPage, { CONTACT_EMAIL } from "@/components/LegalPage";

export const metadata: Metadata = { title: "Privacy - JobPilot" };

export default function Privacy() {
  return (
    <LegalPage title="Privacy Policy" updated="9 December 2026">
      <p>
        JobPilot is a personal project that helps you manage a job search from your Gmail inbox. This page explains
        what it accesses, what it stores, and how to delete it.
      </p>

      <section>
        <h2>What JobPilot accesses</h2>
        <ul>
          <li>
            <strong>Gmail (read):</strong> recent emails, to find ones about job applications (confirmations,
            interviews, assessments, offers, rejections, recruiter messages).
          </li>
          <li>
            <strong>Gmail (compose):</strong> to save reply and follow-up drafts in your Gmail, and to send a follow-up
            only if you turn on auto-send.
          </li>
          <li>Your Google account email address, to identify your account.</li>
        </ul>
      </section>

      <section>
        <h2>What is stored</h2>
        <ul>
          <li>Your Google access tokens, encrypted.</li>
          <li>
            For each email checked: sender, subject, date, a short snippet and its category. Full email bodies are not
            stored.
          </li>
          <li>Your applications, statuses, contacts, events, settings and the resume you upload.</li>
          <li>AI usage counts (number of calls and tokens), to keep costs in check.</li>
        </ul>
        <p className="mt-2">
          Emails that a free filter marks as unrelated to jobs (receipts, codes, newsletters) are never sent to the AI.
        </p>
      </section>

      <section>
        <h2>AI processing</h2>
        <p>
          The text of job-related emails, your resume and job descriptions are sent to an AI provider (OpenAI or
          Anthropic, via their API) only to sort emails and write drafts, follow-ups and cover letters. JobPilot does
          not use your data to train AI models.
        </p>
      </section>

      <section>
        <h2>Google API data</h2>
        <p>
          JobPilot&apos;s use and transfer of information received from Google APIs adheres to the{" "}
          <a className="text-indigo-600 underline" href="https://developers.google.com/terms/api-services-user-data-policy">
            Google API Services User Data Policy
          </a>
          , including the Limited Use requirements. Your data is used only to provide JobPilot&apos;s features to you,
          is not sold, and is not used for advertising.
        </p>
      </section>

      <section>
        <h2>Sharing</h2>
        <p>
          Data is only shared with the services needed to run JobPilot: the hosting and database providers, the AI
          provider above, and (when a follow-up needs a company&apos;s careers address) a company name is looked up with
          Hunter.io.
        </p>
      </section>

      <section>
        <h2>Deleting your data</h2>
        <p>
          In Settings, choose <strong>Delete account</strong>. This permanently deletes everything JobPilot stores about
          you and revokes its access to your Gmail. You can also remove access any time at{" "}
          <a className="text-indigo-600 underline" href="https://myaccount.google.com/permissions">
            myaccount.google.com/permissions
          </a>
          .
        </p>
      </section>

      <section>
        <h2>Contact</h2>
        <p>Questions or requests: contact {CONTACT_EMAIL}.</p>
      </section>
    </LegalPage>
  );
}
