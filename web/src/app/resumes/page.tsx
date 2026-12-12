"use client";
import { Button, Input } from "@/components/ui";

import Link from "next/link";
import { LoadingState, ErrorState, EmptyState } from "@/components/ui";
import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";
import {
  ApiError,
  deleteResume,
  getMe,
  getPreferences,
  getRoleMapping,
  listResumes,
  Resume,
  reviewResume,
  RoleMappingEntry,
  updateRoleMapping,
  uploadResume,
} from "@/lib/api";

export default function ResumesPage() {
  const router = useRouter();
  const [loadError, setLoadError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const retry = () => { setLoadError(""); setLoading(true); setAttempt(n => n + 1); };
  const [resumes, setResumes] = useState<Resume[]>([]);
  const [roles, setRoles] = useState<string[]>([]);
  const [defaultResumeId, setDefaultResumeId] = useState<string>("");
  const [roleMap, setRoleMap] = useState<Record<string, string>>({});

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [editLabel, setEditLabel] = useState("");
  const [editSummary, setEditSummary] = useState("");
  const [editSkills, setEditSkills] = useState("");
  const [editEducation, setEditEducation] = useState("");
  const [editExperience, setEditExperience] = useState("");
  const [editProjects, setEditProjects] = useState("");
  const [editLinks, setEditLinks] = useState("");

  const [uploadLabel, setUploadLabel] = useState("");
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [savingReview, setSavingReview] = useState(false);
  const [savingMap, setSavingMap] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  function loadEditor(resume: Resume) {
    setSelectedId(resume.id);
    setEditLabel(resume.label);
    setEditSummary(resume.parsed.summary);
    setEditSkills(resume.parsed.skills.join(", "));
    setEditEducation(resume.parsed.education.join("\n"));
    setEditExperience(resume.parsed.experience.join("\n"));
    setEditProjects(resume.parsed.projects.join("\n"));
    setEditLinks(resume.parsed.links.join("\n"));
  }

  useEffect(() => {
    let active = true;
    Promise.all([getMe(), listResumes(), getPreferences(), getRoleMapping()])
      .then(([, resList, prefs, mapping]) => {
        if (!active) return;
        const safeList = Array.isArray(resList) ? resList : [];
        setResumes(safeList);
        setRoles(Array.isArray(prefs?.roles) ? prefs.roles : []);
        setDefaultResumeId(mapping?.default_resume_id ?? safeList[0]?.id ?? "");
        const mapObj: Record<string, string> = {};
        for (const entry of mapping?.mappings ?? []) {
          mapObj[entry.role] = entry.resume_id;
        }
        setRoleMap(mapObj);
        if (safeList.length > 0) {
          loadEditor(safeList[0]);
        }
        setLoading(false);
      })
      .catch((err) => {
        if (!active) return;
        if (err instanceof ApiError && err.status === 401) router.replace("/login");
        else { setLoadError("We couldn’t load this page. Please try again."); setLoading(false); }
      });
    return () => {
      active = false;
    };
  }, [router, attempt]);

  async function handleUpload(e: FormEvent) {
    e.preventDefault();
    if (!uploadFile) {
      setError("Please select a PDF or DOCX file.");
      return;
    }
    setError(null);
    setNotice(null);
    setUploading(true);
    try {
      const created = await uploadResume(uploadFile, uploadLabel);
      setResumes([created, ...resumes]);
      if (!defaultResumeId) setDefaultResumeId(created.id);
      loadEditor(created);
      setUploadFile(null);
      setUploadLabel("");
      setNotice("Resume parsed! Please review and save to generate evidence items.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  }

  async function handleSaveReview(e: FormEvent) {
    e.preventDefault();
    if (!selectedId) return;
    setError(null);
    setNotice(null);
    setSavingReview(true);
    const splitLines = (v: string) =>
      v
        .split("\n")
        .map((s) => s.trim())
        .filter(Boolean);
    const splitSkills = editSkills
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);

    try {
      const updated = await reviewResume(selectedId, {
        label: editLabel,
        parsed: {
          summary: editSummary.trim(),
          skills: splitSkills,
          education: splitLines(editEducation),
          experience: splitLines(editExperience),
          projects: splitLines(editProjects),
          links: splitLines(editLinks),
        },
      });
      setResumes(resumes.map((r) => (r.id === updated.id ? updated : r)));
      loadEditor(updated);
      setNotice("Review saved and grounded evidence items updated.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save review.");
    } finally {
      setSavingReview(false);
    }
  }

  async function handleDelete(id: string) {
    setError(null);
    await deleteResume(id);
    const remaining = resumes.filter((r) => r.id !== id);
    setResumes(remaining);
    if (selectedId === id) {
      if (remaining.length > 0) loadEditor(remaining[0]);
      else setSelectedId(null);
    }
  }

  async function handleSaveMapping(e: FormEvent) {
    e.preventDefault();
    if (!defaultResumeId) {
      setError("Please select a default resume.");
      return;
    }
    setError(null);
    setNotice(null);
    setSavingMap(true);
    const entries: RoleMappingEntry[] = Object.entries(roleMap)
      .filter(([, rid]) => Boolean(rid))
      .map(([role, resume_id]) => ({ role, resume_id }));
    try {
      await updateRoleMapping({ default_resume_id: defaultResumeId, mappings: entries });
      setNotice("Role-to-resume mapping saved.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save role mapping.");
    } finally {
      setSavingMap(false);
    }
  }

  if (loadError) return <main id="main-content" tabIndex={-1}><ErrorState message={loadError} onRetry={retry} /></main>;

  if (loading) {
    return (
      <main id="main-content" tabIndex={-1} className="flex min-h-[55vh] items-center justify-center">
        <LoadingState label="Loading resumes..." />
      </main>
    );
  }

  const selectedResume = resumes.find((r) => r.id === selectedId) ?? null;

  return (
    <main id="main-content" tabIndex={-1} className="mx-auto max-w-5xl space-y-8 px-6 py-10">
      <div className="flex items-center justify-between">
        <div>
          <Link href="/app" className="text-sm font-medium text-indigo-600 hover:underline">
            ← Back to dashboard
          </Link>
          <h1 className="mt-2 text-2xl font-bold text-slate-900">Resumes & Role Mapping</h1>
        </div>
      </div>

      {error && <ErrorState message={error} onRetry={retry} />}
      {notice && (
        <div
          role="status"
          className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800"
        >
          {notice}
        </div>
      )}

      {/* Upload Box */}
      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <h2 className="text-lg font-semibold text-slate-900">Upload resume (PDF or DOCX)</h2>
        <p className="mt-1 text-xs text-slate-500">
          Privacy notice: your original file is processed in memory and discarded immediately
          after parsing. Only parsed text and structured sections are stored.
        </p>
        <form onSubmit={handleUpload} className="mt-4 grid gap-4 sm:grid-cols-3">
          <Input
            type="text"
            aria-label="Resume label"
            placeholder="Label (e.g. Backend Resume)"
            value={uploadLabel}
            onChange={(e) => setUploadLabel(e.target.value)}
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
          <Input
            type="file"
            aria-label="Resume file"
            accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            onChange={(e) => setUploadFile(e.target.files?.[0] ?? null)}
            className="text-sm text-slate-600 file:mr-3 file:rounded-lg file:border-0 file:bg-indigo-50 file:px-3 file:py-2 file:text-xs file:font-semibold file:text-indigo-700"
          />
          <Button
            type="submit"
            disabled={uploading}
            className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
          >
            {uploading ? "Parsing..." : "Upload & parse"}
          </Button>
        </form>
      </section>

      {resumes.length === 0 && <EmptyState>Upload a resume to review your experience and skills.</EmptyState>}
      {/* Resumes list + Review Editor */}
      {resumes.length > 0 && (
        <div className="grid gap-6 lg:grid-cols-3">
          <aside className="space-y-3">
            <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-500">
              Your resumes
            </h2>
            {resumes.map((r) => (
              <div
                key={r.id}
                className={`rounded-xl border p-4 ${
                  r.id === selectedId
                    ? "border-indigo-500 bg-indigo-50/40"
                    : "border-slate-200 bg-white"
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <Button
                    type="button"
                    onClick={() => loadEditor(r)}
                    className="text-left font-medium text-slate-900 hover:underline"
                  >
                    {r.label}
                  </Button>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                      r.status === "reviewed"
                        ? "bg-emerald-100 text-emerald-800"
                        : "bg-amber-100 text-amber-800"
                    }`}
                  >
                    {r.status === "reviewed" ? "Reviewed" : "Needs review"}
                  </span>
                </div>
                <p className="mt-1 text-xs text-slate-500">
                  {r.evidence_items.length} evidence items · {r.parse_method}
                </p>
                <Button
                  type="button"
                  onClick={() => handleDelete(r.id)}
                  className="mt-2 text-xs text-red-600 hover:underline"
                >
                  Delete
                </Button>
              </div>
            ))}
          </aside>

          {selectedResume && (
            <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm lg:col-span-2">
              <h2 className="text-lg font-semibold text-slate-900">
                Review & edit parsed resume
              </h2>
              <form onSubmit={handleSaveReview} className="mt-4 space-y-4">
                <div>
                  <label className="block text-xs font-semibold text-slate-700">Label</label>
                  <Input
                    type="text"
                    required
                    value={editLabel}
                    onChange={(e) => setEditLabel(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700">Summary</label>
                  <textarea
                    rows={2}
                    value={editSummary}
                    onChange={(e) => setEditSummary(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700">
                    Skills (comma-separated, normalized on save)
                  </label>
                  <Input
                    type="text"
                    value={editSkills}
                    onChange={(e) => setEditSkills(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700">
                    Experience (one item per line)
                  </label>
                  <textarea
                    rows={4}
                    value={editExperience}
                    onChange={(e) => setEditExperience(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700">
                    Projects (one item per line)
                  </label>
                  <textarea
                    rows={4}
                    value={editProjects}
                    onChange={(e) => setEditProjects(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700">
                    Education (one item per line)
                  </label>
                  <textarea
                    rows={2}
                    value={editEducation}
                    onChange={(e) => setEditEducation(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <Button
                  type="submit"
                  disabled={savingReview}
                  className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
                >
                  {savingReview ? "Saving..." : "Save review & generate evidence"}
                </Button>
              </form>
            </section>
          )}
        </div>
      )}

      {/* Role-to-Resume Mapping */}
      {resumes.length > 0 && (
        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="text-lg font-semibold text-slate-900">Role-to-resume mapping</h2>
          <p className="mt-1 text-xs text-slate-500">
            Mark one default resume for any role without a specific assignment.
          </p>
          <form onSubmit={handleSaveMapping} className="mt-4 space-y-4">
            <div className="grid items-center gap-2 sm:grid-cols-2">
              <label htmlFor="default-resume" className="text-sm font-medium text-slate-800">
                Default resume (fallback)
              </label>
              <select
                id="default-resume"
                value={defaultResumeId}
                onChange={(e) => setDefaultResumeId(e.target.value)}
                className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
              >
                {resumes.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.label}
                  </option>
                ))}
              </select>
            </div>

            {roles.map((role) => (
              <div key={role} className="grid items-center gap-2 sm:grid-cols-2">
                <label htmlFor={`role-${role}`} className="text-sm text-slate-700">
                  {role}
                </label>
                <select
                  id={`role-${role}`}
                  value={roleMap[role] ?? ""}
                  onChange={(e) => setRoleMap({ ...roleMap, [role]: e.target.value })}
                  className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                >
                  <option value="">Use default resume</option>
                  {resumes.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.label}
                    </option>
                  ))}
                </select>
              </div>
            ))}

            <Button
              type="submit"
              disabled={savingMap}
              className="rounded-lg border border-indigo-600 px-4 py-2 text-sm font-semibold text-indigo-600 hover:bg-indigo-50 disabled:opacity-50"
            >
              {savingMap ? "Saving..." : "Save role mapping"}
            </Button>
          </form>
        </section>
      )}
    </main>
  );
}
