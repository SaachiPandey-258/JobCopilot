"use client";
import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Button, EmptyState, ErrorState, Input, LoadingState } from "@/components/ui";
import {
  ApiError,
  deleteResume,
  EntryKind,
  getMe,
  listResumes,
  makeDefaultResume,
  ParsedResume,
  Resume,
  ResumeEntry,
  saveResume,
  uploadResume,
} from "@/lib/api";

const SECTIONS: { kind: EntryKind; title: string }[] = [
  { kind: "experience", title: "Experience" },
  { kind: "project", title: "Projects" },
  { kind: "education", title: "Education" },
  { kind: "certification", title: "Certifications" },
];

function entriesOf(resume: Resume): ResumeEntry[] {
  return resume.parsed.entries ?? [];
}

export default function ResumesPage() {
  const router = useRouter();
  const [resumes, setResumes] = useState<Resume[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState("");
  const [newSkill, setNewSkill] = useState("");
  const [editing, setEditing] = useState<number | null>(null);
  const [draft, setDraft] = useState({ title: "", dates: "", bullets: "" });

  useEffect(() => {
    let active = true;
    Promise.all([getMe(), listResumes()])
      .then(([, list]) => {
        if (!active) return;
        const safe = Array.isArray(list) ? list : [];
        setResumes(safe);
        setSelectedId(safe.find(r => r.is_default)?.id ?? safe[0]?.id ?? null);
        setLoading(false);
      })
      .catch(err => {
        if (!active) return;
        if (err instanceof ApiError && err.status === 401) router.replace("/login");
        else { setLoadError("We couldn’t load your resumes. Please try again."); setLoading(false); }
      });
    return () => { active = false; };
  }, [router, attempt]);

  const selected = resumes.find(r => r.id === selectedId) ?? null;

  function replace(updated: Resume) {
    setResumes(list => list.map(r => (r.id === updated.id ? updated : r)));
  }

  async function handleUpload(event: FormEvent) {
    event.preventDefault();
    if (!file) { setError("Choose a PDF or DOCX file first."); return; }
    setError(""); setSaved(""); setUploading(true);
    try {
      const created = await uploadResume(file, "");
      setResumes(list => [created, ...list.map(r => (created.is_default ? { ...r, is_default: false } : r))]);
      setSelectedId(created.id);
      setFile(null);
      setSaved("Ready to use.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "That upload didn’t work. Please try again.");
    } finally {
      setUploading(false);
    }
  }

  async function persist(resume: Resume, parsed: ParsedResume, label = resume.label) {
    setError(""); setSaved("");
    try {
      const updated = await saveResume(resume.id, { label, parsed });
      replace(updated);
      setSaved("Saved.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "We couldn’t save that. Please try again.");
    }
  }

  async function removeSkill(skill: string) {
    if (!selected) return;
    await persist(selected, { ...selected.parsed, skills: selected.parsed.skills.filter(s => s !== skill) });
  }

  async function addSkill(event: FormEvent) {
    event.preventDefault();
    const value = newSkill.trim();
    if (!selected || !value) return;
    setNewSkill("");
    await persist(selected, { ...selected.parsed, skills: [...selected.parsed.skills, value] });
  }

  function startEdit(index: number, entry: ResumeEntry) {
    setEditing(index);
    setDraft({ title: entry.title, dates: entry.dates, bullets: entry.bullets.join("\n") });
  }

  async function saveEntry(index: number) {
    if (!selected) return;
    const entries = entriesOf(selected).map((entry, i) => i === index
      ? { ...entry, title: draft.title.trim(), dates: draft.dates.trim(),
          bullets: draft.bullets.split("\n").map(b => b.trim()).filter(Boolean) }
      : entry);
    setEditing(null);
    await persist(selected, { ...selected.parsed, entries });
  }

  async function removeEntry(index: number) {
    if (!selected) return;
    setEditing(null);
    await persist(selected, { ...selected.parsed, entries: entriesOf(selected).filter((_, i) => i !== index) });
  }

  async function makeDefault(resume: Resume) {
    setError(""); setSaved("");
    try {
      await makeDefaultResume(resume.id);
      setResumes(list => list.map(r => ({ ...r, is_default: r.id === resume.id })));
    } catch {
      setError("We couldn’t change your default resume. Please try again.");
    }
  }

  async function remove(resume: Resume) {
    setError(""); setSaved("");
    try {
      await deleteResume(resume.id);
      const next = await listResumes();
      setResumes(next);
      setSelectedId(next.find(r => r.is_default)?.id ?? next[0]?.id ?? null);
    } catch {
      setError("We couldn’t delete that resume. Please try again.");
    }
  }

  if (loadError) return <main id="main-content" tabIndex={-1}><ErrorState message={loadError} onRetry={() => { setLoadError(""); setLoading(true); setAttempt(n => n + 1); }} /></main>;
  if (loading) return <main id="main-content" tabIndex={-1}><LoadingState label="Loading resumes…" /></main>;

  return (
    <main id="main-content" tabIndex={-1} className="browse-page">
      <div className="page-heading"><h1>Resumes</h1><p>Upload a resume and it is ready to use straight away.</p></div>

      <form className="resume-upload" onSubmit={handleUpload}>
        <label className="sr-only" htmlFor="resume-file">Resume file (PDF or DOCX)</label>
        <Input id="resume-file" type="file" accept=".pdf,.docx" onChange={event => setFile(event.target.files?.[0] ?? null)} />
        <Button type="submit" className="primary-button" disabled={uploading}>{uploading ? "Reading…" : "Upload"}</Button>
        {saved && <span className="resume-saved" role="status">{saved}</span>}
      </form>
      <p className="resume-note">Your file is read once and then discarded. Only the text we find is kept, and only you can see it.</p>
      {error && <p role="alert">{error}</p>}

      {resumes.length === 0 && <EmptyState>No resume yet. Upload one above to check how well you fit an internship.</EmptyState>}

      {selected && <div className="resume-layout">
        <aside aria-label="Your resumes">
          <ul className="resume-list">
            {resumes.map(resume => <li key={resume.id}>
              <button type="button" className="resume-pick" aria-current={resume.id === selected.id} onClick={() => { setSelectedId(resume.id); setEditing(null); setSaved(""); }}>
                {resume.label}
                {resume.is_default && <small>Default</small>}
              </button>
            </li>)}
          </ul>
        </aside>

        <section aria-label={`Resume: ${selected.label}`}>
          <div className="resume-head">
            <h2>{selected.label}</h2>
            <div className="resume-actions">
              {selected.is_default
                ? <span>Default resume</span>
                : <button type="button" className="text-button" onClick={() => void makeDefault(selected)}>Make default</button>}
              <button type="button" className="text-button" onClick={() => void remove(selected)} aria-label={`Delete ${selected.label}`}>Delete</button>
            </div>
          </div>

          <div className="resume-section">
            <h3>Skills</h3>
            <div className="chip-row">
              {selected.parsed.skills.map(skill => <span className="chip" key={skill}>{skill}
                <button type="button" aria-label={`Remove ${skill}`} onClick={() => void removeSkill(skill)}>×</button></span>)}
              <form onSubmit={event => void addSkill(event)}>
                <label className="sr-only" htmlFor="add-skill">Add a skill</label>
                <input id="add-skill" className="chip-add" placeholder="Add a skill" value={newSkill} onChange={event => setNewSkill(event.target.value)} />
              </form>
            </div>
          </div>

          {SECTIONS.map(section => {
            const cards = entriesOf(selected).map((entry, index) => ({ entry, index })).filter(c => c.entry.kind === section.kind);
            if (cards.length === 0) return null;
            return <div className="resume-section" key={section.kind}>
              <h3>{section.title}</h3>
              {cards.map(({ entry, index }) => <article className="entry-card" key={index}>
                {editing === index ? <form className="entry-form" onSubmit={event => { event.preventDefault(); void saveEntry(index); }}>
                  <label>Title<input value={draft.title} onChange={event => setDraft({ ...draft, title: event.target.value })} /></label>
                  <label>Dates<input value={draft.dates} onChange={event => setDraft({ ...draft, dates: event.target.value })} /></label>
                  <label>Details, one per line<textarea value={draft.bullets} onChange={event => setDraft({ ...draft, bullets: event.target.value })} /></label>
                  <div className="form-actions">
                    <Button type="submit" className="primary-button">Save</Button>
                    <button type="button" className="text-button" onClick={() => setEditing(null)}>Cancel</button>
                  </div>
                </form> : <>
                  <div className="entry-top"><p className="entry-title">{entry.title || section.title}</p>{entry.dates && <span className="entry-dates">{entry.dates}</span>}</div>
                  {entry.bullets.length > 0 && <ul>{entry.bullets.map((bullet, i) => <li key={i}>{bullet}</li>)}</ul>}
                  <div className="entry-actions">
                    <button type="button" className="text-button" onClick={() => startEdit(index, entry)}>Edit</button>
                    <button type="button" className="text-button" onClick={() => void removeEntry(index)} aria-label={`Remove ${entry.title || section.title}`}>Remove</button>
                  </div>
                </>}
              </article>)}
            </div>;
          })}
        </section>
      </div>}
    </main>
  );
}
