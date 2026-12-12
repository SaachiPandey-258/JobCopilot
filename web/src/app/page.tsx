import Link from "next/link";

export default function HomePage() {
  return (
    <main id="main-content" tabIndex={-1} className="mx-auto flex min-h-[55vh] max-w-4xl flex-col items-center justify-center px-6 py-16 text-center">
      <h1 className="text-4xl font-bold tracking-tight text-slate-900 sm:text-5xl">
        JobCopilot
      </h1>
      <p className="mt-4 max-w-2xl text-lg text-slate-600">
        Your internship search copilot: matching, resume checks and an
        application tracker. You decide and apply.
      </p>
      <div className="mt-8 flex items-center gap-4">
        <Link
          href="/signup"
          className="home-cta home-cta-primary"
        >
          Get started
        </Link>
        <Link
          href="/login"
          className="home-cta"
        >
          Sign in
        </Link>
      </div>
    </main>
  );
}
