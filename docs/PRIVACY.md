# Privacy Policy & Data Handling (`PRIVACY.md`)

JobCopilot is designed with **privacy by design** for internship seekers.

## Core Principles
1. **Minimum Data Collection:** We collect only what is needed to match internships and track applications (account info, preferences, parsed resume text/structure, and application tracker state).
2. **Original Resume Files Discarded:** Uploaded PDF and DOCX files are parsed in memory/temporary storage and **immediately deleted** after text extraction. Only the parsed text and structured `evidence_items` are retained.
3. **No Resume Text in Logs:** Application logs emit structured metadata (`request_id`, status codes, timings) and never log resume contents or personal identifiers.
4. **PII Redaction Before External LLMs:** Before any text is sent to a hosted free-tier LLM (in M3+), personal identifiers (name, email, phone, address, personal links) are redacted. A rules-only mode is also supported so zero data leaves the server.
5. **User Control & Deletion:** In Settings a user can download everything we keep (`GET /account/export`) and permanently delete the account with all resumes, evidence, saved internships and applications (`DELETE /account`, CSRF-protected, needs the word DELETE typed). A plain-language note is at `/privacy`.
6. **Third-Party Free-Tier Disclosure:** Hosted free-tier LLM providers may use inputs for product improvement depending on their current terms; this is disclosed in onboarding and documented here once configured.
