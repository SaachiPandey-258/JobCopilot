export default function HomePage() {
  return (
    <main className="mx-auto flex min-h-screen max-w-4xl flex-col items-center justify-center px-6 py-16 text-center">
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
    </main>
  );
}
