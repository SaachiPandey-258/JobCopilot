import Link from "next/link";

export default function HomePage() {
  return (
    <main id="main-content" tabIndex={-1} className="mx-auto flex min-h-[55vh] max-w-4xl flex-col items-center justify-center px-6 py-16 text-center">
      <span className="mb-4 rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold uppercase tracking-wider text-indigo-700">
        Internships Only · Human-in-the-Loop
      </span>
      <h1 className="text-4xl font-bold tracking-tight text-slate-900 sm:text-5xl">
        JobCopilot
      </h1>
      <p className="mt-4 max-w-2xl text-lg text-slate-600">
        Your internship search copilot: structured matching, role-specific
        resumes, kanban tracking, and grounded fit explanations — you always
        decide and apply.
      </p>
      <div className="mt-8 flex items-center gap-4">
        <Link
          href="/signup"
          className="rounded-lg bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700"
        >
          Get started
        </Link>
        <Link
          href="/login"
          className="rounded-lg border border-slate-300 bg-white px-5 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50"
        >
          Sign in
        </Link>
      </div>
    </main>
  );
}
