"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Internship, listInternships } from "@/lib/api";

export default function InternshipsPage() {
  const [postings, setPostings] = useState<Internship[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    listInternships()
      .then(setPostings)
      .catch((err: Error) => setError(err.message));
  }, []);

  return (
    <main className="mx-auto min-h-screen max-w-5xl px-6 py-10">
      <div className="mb-6 flex items-center justify-between">
        <div>
          <p className="text-sm font-semibold text-indigo-600">M4</p>
          <h1 className="text-2xl font-bold text-slate-900">Internships</h1>
        </div>
        <Link href="/app" className="text-sm font-medium text-slate-700 hover:text-indigo-600">
          Dashboard
        </Link>
      </div>
      {error && <p className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</p>}
      {postings.length === 0 && !error && (
        <p className="rounded-xl border border-dashed border-slate-300 p-8 text-center text-sm text-slate-500">
          No internships ingested yet.
        </p>
      )}
      <div className="grid gap-4">
        {postings.map((posting) => (
          <article key={posting.id} className="rounded-xl border border-slate-200 bg-white p-5">
            <div className="flex items-start justify-between gap-4">
              <div>
                <h2 className="font-semibold text-slate-900">{posting.title}</h2>
                <p className="mt-1 text-sm text-slate-600">
                  {posting.company} · {posting.location}
                </p>
              </div>
              <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs text-slate-600">
                {posting.source}
              </span>
            </div>
            {posting.skills.length > 0 && (
              <p className="mt-3 text-xs text-slate-500">Skills: {posting.skills.join(", ")}</p>
            )}
            <p className="mt-3 text-sm text-slate-700">
              {posting.stipend_disclosed
                ? `₹${posting.stipend_inr_month?.toLocaleString("en-IN")}/month`
                : "Stipend not disclosed"}
            </p>
            {posting.url && (
              <a
                href={posting.url}
                target="_blank"
                rel="noreferrer"
                className="mt-4 inline-block text-sm font-medium text-indigo-600"
              >
                View posting
              </a>
            )}
          </article>
        ))}
      </div>
    </main>
  );
}
