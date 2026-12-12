# JobCopilot UI audit · U0

13 December 2026 · `ui-redesign` · tested revision `1ce78ee`

The dashboard hides navigation at phone and tablet widths. Two failed actions give no recovery guidance, and two preference screens send signed-in users to login during an outage. These are the first issues to address. No UI or API changes were made. Large careers websites provide general layout inspiration only.

## Evidence and limits

- Ran the existing local Next.js app and confirmed database readiness. Used a new synthetic account, real stored postings and a synthetic DOCX. A temporary loopback proxy and a second API instance using the same local database with `LLM_PROVIDER=rules_only` allowed repeatable HTTP 503 tests and fallback drafting. No external application was submitted.
- Local `make check` passed including 108 API and 10 web tests and the production build. The build disrupted the dev server on port 3000. After restoring it, `make e2e` reached all four tests but macOS denied Chromium's Mach port registration before test bodies ran. [Actions on this exact base revision](https://github.com/SaachiPandey-258/JobCopilot/actions/runs/49021698499) passed the Playwright step. Local E2E remains unverified.
- The following observations replace the 30 hypotheses from the supplied source review. Measurements use CSS pixels in the in-app browser. Keyboard checks were selective. No formal accessibility conformance assessment, live Google authentication, hosted generation, external job submission or drag-and-drop test was performed.

## Shared layout and dashboard · U1

| Finding | Browser result and follow-up |
|---|---|
| Navigation | Only the dashboard exposes all four destinations. Settings and resumes have a back link, while feed and tracker link to each other and Dashboard. Keep primary navigation available across signed-in routes. |
| Mobile navigation | With the test email, the dashboard document measures 850px at both 390 and 768. At 390 the tracker link is cut off and Settings and Sign out are offscreen. No menu toggle. Test long addresses at both widths. |
| Skip link | No skip link on any of the nine routes. Add a keyboard destination for main content. |
| Footer | No shared footer. A design choice to revisit, with no demonstrated task failure. |
| Pending and error patterns | Resumes shows “Loading resumes...” while the feed initially reports no results. Distinguish loading, failure and successful empty responses. |
| Dashboard header | The Internships badge appears alongside an Internships link even on Dashboard. No current-page marker or profile menu. |
| Sign out | A 503 left the dashboard and active button in place without an app error or retry guidance. Success redirected to login. No persistent busy state observed. |
| Keyboard and focus | Empty signup focused Full name, Tab reached Password on login, Enter submitted login and activated tracker reorder. Focus treatments vary. No general keyboard failure established. Check rings, contrast and focus restoration in U1/U4. |

## Entry and preferences · U4

| Finding | Browser result and follow-up |
|---|---|
| Landing hero | Get started opened signup. Sign in is present. No search field or three-step explainer. |
| Google sign-in | Both screens link to the same endpoint. With Google disabled, clicking through returned raw JSON saying Google sign-in is not configured (503). Explain availability before navigation. |
| Auth forms | Signup with an example.com address reached onboarding. Invalid login showed “Invalid email or password” and a valid retry succeeded. **New defect** — signup with an example.test address displayed `[object Object]`. Transform structured validation details into field messages. |
| Initial load errors | Returning 503 for onboarding metadata redirected both settings and onboarding to login. The existing session still opened tracker. Reserve login redirects for authentication failures. |
| Preference controls | Empty submission requested a skill. Searching py, choosing Python, Backend and Mumbai and saving populated Dashboard. Removing Mumbai and enabling relocation persisted. Both screens share a similar long form and fit 390px. Density is a design concern. |

## Internship feed · U2 and U3

| Finding | Browser result and follow-up |
|---|---|
| Search | No keyword, title or company search on a populated feed. |
| Filters | Saved only and Include hidden are the job filters. Saved only narrowed results to the saved role. Hide and Unhide were reachable. Location, role, stipend and remote preferences live elsewhere. |
| Sort, count and paging | No sort, result total or pagination control observed. The populated page reached 17,980px tall at 390px. |
| Details | View posting points outside the app. No internal full-description view. Keep external navigation explicit. |
| Dates and work mode | Cards showed location and stipend information without dedicated publication, deadline, duration or remote fields. The sample cannot establish which values were populated upstream. |
| First load | “No internships match these filters yet” appeared before Backend Interns and other results loaded. Reproduce with a delayed successful request. |
| Retrieval selector | Hybrid, Keyword and Dense lack plain-language explanations. Keyword retrieval worked. |
| Evidence | Raw posting citations, scores and source identifiers are visible. **Correction** — unsupported requirements already say “No supporting resume evidence found.” Improve scanning and source readability. |
| Resume selection | Evidence could be requested with the draft selector still on “Choose reviewed resume”. The client omits resume ID. [API selection](../api/app/retrieval/selection.py) uses the reviewed default then newest reviewed resume. Tested one mapped resume. Multiple-resume divergence remains a risk. |
| Draft review | Draft disabled before review. After choosing Backend demo, editing a grounded excerpt and attaching it, the edited text persisted in tracker. Review is explicit already. Citation IDs remain difficult to interpret. |
| Fallback | Rules-only generation displayed “extractive fallback” and “LLM provider is disabled”. Explain that the text came from reviewed resume excerpts. |
| Mark applied | Immediately updated the tracker. After login the Applied column contained both test roles. A warning already explains that nothing is submitted. Label the action as recording an external application. |

## Resumes and tracker · U4

| Finding | Browser result and follow-up |
|---|---|
| Delete | No confirmation. A simulated DELETE failure kept the resume and the previous mapping success notice without an app error. Clear stale success and provide recovery. |
| Upload | The heading specifies PDF or DOCX, but the picker had no accept restriction. A TXT file reached Parsing before the server rejected it clearly. DOCX parsed successfully. |
| Review | Label, summary, skills and multiline sections appeared in one editor. Saving produced three evidence items and default mapping saved. No page overflow at tested widths. Density is subjective. |
| Board responsiveness | At 390px the seven columns occupy 1,892px inside a 350px scroll region. The document itself fits. Keyboard reorder worked. Preserve that option in a compact layout. |
| Manual entry and movement | Filled title, company, location, deadline, URL and notes. Added to Saved, used Enter on Move up, then forced a move failure. The card stayed in Saved with an alert. Retrying Applied persisted after refresh. Status choices are limited per card. |
| Load failure and empty state | **Correction** — a failed cards request left an alert and board region without the seven columns or summary. No retry control. This differs from the loaded board with empty columns. A wholly empty successful board was not compared. |

## Screenshots

Full pages except Dashboard, which uses the visible viewport to preserve clipping. Height was 900px before full-page expansion. Error images use synthetic inputs or injected failures.

| Screen | 390px | 768px | 1280px |
|---|---|---|---|
| home | [390](u0/home-390.jpg) | [768](u0/home-768.jpg) | [1280](u0/home-1280.jpg) |
| signup | [390](u0/signup-390.jpg) | [768](u0/signup-768.jpg) | [1280](u0/signup-1280.jpg) |
| signup-error | [390](u0/signup-error-390.jpg) | [768](u0/signup-error-768.jpg) | [1280](u0/signup-error-1280.jpg) |
| login | [390](u0/login-390.jpg) | [768](u0/login-768.jpg) | [1280](u0/login-1280.jpg) |
| onboarding | [390](u0/onboarding-390.jpg) | [768](u0/onboarding-768.jpg) | [1280](u0/onboarding-1280.jpg) |
| dashboard | [390](u0/dashboard-390.jpg) | [768](u0/dashboard-768.jpg) | [1280](u0/dashboard-1280.jpg) |
| settings | [390](u0/settings-390.jpg) | [768](u0/settings-768.jpg) | [1280](u0/settings-1280.jpg) |
| internships | [390](u0/internships-390.jpg) | [768](u0/internships-768.jpg) | [1280](u0/internships-1280.jpg) |
| evidence | [390](u0/evidence-390.jpg) | [768](u0/evidence-768.jpg) | [1280](u0/evidence-1280.jpg) |
| resumes-empty | [390](u0/resumes-empty-390.jpg) | [768](u0/resumes-empty-768.jpg) | [1280](u0/resumes-empty-1280.jpg) |
| resumes | [390](u0/resumes-390.jpg) | [768](u0/resumes-768.jpg) | [1280](u0/resumes-1280.jpg) |
| tracker | [390](u0/tracker-390.jpg) | [768](u0/tracker-768.jpg) | [1280](u0/tracker-1280.jpg) |
| tracker-error | [390](u0/tracker-error-390.jpg) | [768](u0/tracker-error-768.jpg) | [1280](u0/tracker-error-1280.jpg) |

## U1 verification · 13 December 2026

Shared shell now appears on all nine routes with a text wordmark, signed-out Log in and Sign up, authenticated profile controls, active destination links, footer and skip link. Desktop navigation collapses at 768px and below. Escape closes the innermost open panel and returns focus to its trigger. Shared focus styling covers links, buttons and form controls.

The former 850px dashboard overflow was absent at 1280px, 768px and the 390px usability check. The desktop Kanban remains intact with an internal horizontal scroll region.

Signup validation details are converted into readable field messages. The feed shows a distinct loading state before it can show empty results. Both have Vitest and Playwright regression coverage. Sign-out has pending, failure and retry feedback. Shared loading, error and empty components replace page-level states, including retryable preference-loading errors instead of redirects on non-401 failures.

The source findings above remain the U0 record. Search, sorting, details, evidence wording and the remaining U2–U4 tasks have not been redesigned in U1.

### U1 review images

Full pages at a 900px initial viewport height. All content uses synthetic account data. Navbar and footer are included in each page image. The expanded tablet menu has a separate image. One phone image checks an open menu and profile without document overflow.

| Page | 1280px | 768px |
|---|---|---|
| home | [Desktop](u1/home-1280.jpg) | [Tablet](u1/home-768.jpg) |
| signup | [Desktop](u1/signup-1280.jpg) | [Tablet](u1/signup-768.jpg) |
| login | [Desktop](u1/login-1280.jpg) | [Tablet](u1/login-768.jpg) |
| onboarding | [Desktop](u1/onboarding-1280.jpg) | [Tablet](u1/onboarding-768.jpg) |
| dashboard | [Desktop](u1/dashboard-1280.jpg) | [Tablet](u1/dashboard-768.jpg) |
| settings | [Desktop](u1/settings-1280.jpg) | [Tablet](u1/settings-768.jpg) |
| resumes | [Desktop](u1/resumes-1280.jpg) | [Tablet](u1/resumes-768.jpg) |
| tracker | [Desktop](u1/tracker-1280.jpg) | [Tablet](u1/tracker-768.jpg) |
| internships | [Desktop](u1/internships-1280.jpg) | [Tablet](u1/internships-768.jpg) |

[Expanded tablet navigation](u1/navigation-768.jpg) · [390px usability check](u1/no-breakage-390.jpg)

## R1 · Shell, home and internship browsing

R1 replaces the earlier U2–U4 design plan. The sticky shared navbar, avatar dropdown and neutral surfaces now apply across routes. Removed duplicate Dashboard and Application tracker header links. Home shows search, six compact matches, a tracker summary and an upload prompt when no resume exists. Internship cards contain only role, company, location, stipend, duration, match percentage and Save/Hide icons. Card activation opens the existing detail workflows, with keyboard focus management, behind a click. No technical ranking reasons, source badges or IDs appear on the cards.

The detail rubric and one-click note redesign are R2. Automatic resume usage and structured editing, including the removal of the backend review gate, remain R3. Those stages have not been started.

### Exact empty-feed diagnosis

Read-only inspection of the local development database on 13 December 2026 found 540 stored postings, of which 24 were classified as internships. For the account with Product Management, Mumbai and a ₹15,000 minimum, remote and relocation were disabled and undisclosed stipends were allowed.

- The old location rule admitted only two Mumbai internships, Sales Operations (Intern) and HR Recruitment (Intern). Both were already hidden by that account. Consequently the old default feed returned zero.
- None of the 24 internships had a disclosed stipend or numeric amount. The ₹15,000 preference did not exclude them because unknown stipends were allowed.
- Product Management influenced semantic ranking. It was not an exact title filter. Two available internship titles contained “Product”, both outside Mumbai.

R1 preserves Hide and ranks across locations and stipends. It shows how many rows are outside the saved preferences and offers a preferred-only view with one-click restoration. The hidden count has its own Show hidden control. Selecting an explicit stipend filter explains that only stated amounts can meet it. With ₹15,000 explicitly selected in the browser, the current dataset correctly reports that stipend excludes 24 of 24, with Relax filters.

A synthetic account set to Product Management, Mumbai, no remote and ₹15,000 returned 24 internships, with 22 outside location preferences. Existing user preferences, hidden actions and tracker data were not altered.

### Screenshots

Screenshots use the real local posting dataset and a synthetic account through a temporary loopback API with hosted generation disabled. Full pages have a 900px initial viewport height. There was no document overflow at either primary width or the 390px usability check.

| View | 1280px | 768px |
|---|---|---|
| home | [Desktop](r1/home-1280.jpg) | [Tablet](r1/home-768.jpg) |
| internships | [Desktop](r1/internships-1280.jpg) | [Tablet](r1/internships-768.jpg) |
| empty-filter | [Desktop](r1/empty-filter-1280.jpg) | [Tablet](r1/empty-filter-768.jpg) |
| tracker | [Desktop](r1/tracker-1280.jpg) | [Tablet](r1/tracker-768.jpg) |
| resumes | [Desktop](r1/resumes-1280.jpg) | [Tablet](r1/resumes-768.jpg) |
| settings | [Desktop](r1/settings-1280.jpg) | [Tablet](r1/settings-768.jpg) |

[Expanded tablet menu](r1/navigation-768.jpg) · [390px usability check](r1/no-breakage-390.jpg)
