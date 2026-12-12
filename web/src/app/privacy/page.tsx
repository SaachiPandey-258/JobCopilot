import Link from "next/link";

export const metadata = { title: "Privacy · JobCopilot" };

export default function PrivacyPage() {
  return (
    <main id="main-content" tabIndex={-1} className="privacy-page">
      <h1>Privacy</h1>
      <p>JobCopilot keeps only what it needs to find internships for you and track your applications.</p>
      <h2>What we keep</h2>
      <ul>
        <li>Your name, email and sign-in details (passwords are stored as one-way hashes).</li>
        <li>Your search preferences.</li>
        <li>The text we read from your resumes. The uploaded file itself is thrown away right after it is read.</li>
        <li>Your saved internships, notes and application tracker.</li>
      </ul>
      <h2>What we do not do</h2>
      <ul>
        <li>We never apply for you and never email anyone for you.</li>
        <li>We do not sell your data or show adverts.</li>
        <li>We do not write your resume text to our logs.</li>
      </ul>
      <h2>Writing help</h2>
      <p>
        When AI writing is switched on, a short excerpt of your resume is sent to a hosted AI service to write a note.
        Your name, email, phone number, address and links are removed first. Free AI services may use what they receive under their own terms.
        If AI is off or unavailable, notes are built on our own server.
      </p>
      <h2>Your control</h2>
      <p>
        In <Link href="/settings">Settings</Link> you can download everything we keep about you, or delete your account.
        Deleting removes your account, resumes, saved internships and applications for good.
      </p>
    </main>
  );
}
