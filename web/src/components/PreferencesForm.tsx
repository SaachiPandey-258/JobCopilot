"use client";

import { FormEvent, useMemo, useState } from "react";
import { OnboardingMetadata, Preferences } from "@/lib/api";

interface PreferencesFormProps {
  metadata: OnboardingMetadata;
  initial: Preferences;
  submitLabel: string;
  onSubmit: (payload: Omit<Preferences, "onboarding_completed" | "updated_at">) => Promise<void>;
}

export function PreferencesForm({
  metadata,
  initial,
  submitLabel,
  onSubmit,
}: PreferencesFormProps) {
  const [skills, setSkills] = useState<string[]>(initial.skills);
  const [skillQuery, setSkillQuery] = useState("");
  const [roles, setRoles] = useState<string[]>(initial.roles);
  const [locations, setLocations] = useState<string[]>(initial.locations);
  const [customLocation, setCustomLocation] = useState("");
  const [openToRemote, setOpenToRemote] = useState(initial.open_to_remote);
  const [openToRelocate, setOpenToRelocate] = useState(initial.open_to_relocate);
  const [minStipend, setMinStipend] = useState(initial.min_stipend_inr_month);
  const [includeUndisclosed, setIncludeUndisclosed] = useState(
    initial.include_undisclosed_stipend,
  );
  const [graduationYear, setGraduationYear] = useState<string>(
    initial.graduation_year ? String(initial.graduation_year) : "",
  );
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const filteredSkills = useMemo(() => {
    const q = skillQuery.trim().toLowerCase();
    const selectedSet = new Set(skills.map((s) => s.toLowerCase()));
    const matches = metadata.skills.filter((entry) => {
      if (selectedSet.has(entry.name.toLowerCase())) return false;
      if (!q) return true;
      return (
        entry.name.toLowerCase().includes(q) ||
        entry.aliases.some((a) => a.toLowerCase().includes(q))
      );
    });
    return matches.slice(0, 12);
  }, [metadata.skills, skillQuery, skills]);

  function addSkill(name: string) {
    const cleaned = name.trim();
    if (!cleaned) return;
    if (!skills.some((s) => s.toLowerCase() === cleaned.toLowerCase())) {
      setSkills([...skills, cleaned]);
    }
    setSkillQuery("");
  }

  function removeSkill(name: string) {
    setSkills(skills.filter((s) => s !== name));
  }

  function toggleRole(role: string) {
    setRoles((prev) =>
      prev.includes(role) ? prev.filter((r) => r !== role) : [...prev, role],
    );
  }

  function toggleLocation(loc: string) {
    setLocations((prev) =>
      prev.includes(loc) ? prev.filter((l) => l !== loc) : [...prev, loc],
    );
  }

  function addCustomLocation() {
    const cleaned = customLocation.trim();
    if (!cleaned) return;
    if (!locations.includes(cleaned)) {
      setLocations([...locations, cleaned]);
    }
    setCustomLocation("");
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (skills.length === 0) {
      setError("Please select at least one skill.");
      return;
    }
    if (roles.length === 0) {
      setError("Please select at least one target role.");
      return;
    }
    if (locations.length === 0 && !openToRemote) {
      setError("Please select at least one location or enable Open to Remote.");
      return;
    }

    setSaving(true);
    try {
      await onSubmit({
        skills,
        roles,
        locations,
        open_to_remote: openToRemote,
        open_to_relocate: openToRelocate,
        min_stipend_inr_month: Number(minStipend) || 0,
        include_undisclosed_stipend: includeUndisclosed,
        graduation_year: graduationYear ? Number(graduationYear) : null,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save preferences.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-8">
      {error && (
        <div
          role="alert"
          className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
        >
          {error}
        </div>
      )}

      {/* 1. Skills */}
      <section>
        <h2 className="text-base font-semibold text-slate-900">1. Skills</h2>
        <p className="mt-1 text-xs text-slate-500">
          Search from our vocabulary (e.g. &ldquo;JS&rdquo; or &ldquo;Python&rdquo;) or add a custom skill.
        </p>

        <div className="mt-3 flex flex-wrap gap-2">
          {skills.map((skill) => (
            <span
              key={skill}
              className="inline-flex items-center gap-1.5 rounded-full bg-indigo-50 px-3 py-1 text-xs font-medium text-indigo-700"
            >
              {skill}
              <button
                type="button"
                aria-label={`Remove ${skill}`}
                onClick={() => removeSkill(skill)}
                className="text-indigo-500 hover:text-indigo-900"
              >
                ×
              </button>
            </span>
          ))}
        </div>

        <div className="mt-3 flex gap-2">
          <input
            type="text"
            aria-label="Search skills"
            placeholder="Type a skill (e.g. Python, JS, Figma)..."
            value={skillQuery}
            onChange={(e) => setSkillQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                if (filteredSkills.length > 0) {
                  addSkill(filteredSkills[0].name);
                } else if (skillQuery.trim()) {
                  addSkill(skillQuery);
                }
              }
            }}
            className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
          />
          {skillQuery.trim() && (
            <button
              type="button"
              onClick={() => addSkill(skillQuery)}
              className="rounded-lg border border-slate-300 px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Add &ldquo;{skillQuery.trim()}&rdquo;
            </button>
          )}
        </div>

        <div className="mt-2 flex flex-wrap gap-1.5">
          {filteredSkills.map((entry) => (
            <button
              key={entry.name}
              type="button"
              onClick={() => addSkill(entry.name)}
              className="rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs text-slate-700 hover:border-indigo-300 hover:bg-indigo-50"
            >
              + {entry.name}
            </button>
          ))}
        </div>
      </section>

      {/* 2. Target Roles */}
      <section>
        <h2 className="text-base font-semibold text-slate-900">2. Target roles</h2>
        <p className="mt-1 text-xs text-slate-500">
          Select the internship tracks you are applying for.
        </p>
        <div className="mt-3 flex flex-wrap gap-2">
          {metadata.roles.map((role) => {
            const active = roles.includes(role);
            return (
              <button
                key={role}
                type="button"
                aria-pressed={active}
                onClick={() => toggleRole(role)}
                className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                  active
                    ? "border-indigo-600 bg-indigo-600 text-white"
                    : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
                }`}
              >
                {role}
              </button>
            );
          })}
        </div>
      </section>

      {/* 3. Locations */}
      <section>
        <h2 className="text-base font-semibold text-slate-900">3. Locations</h2>
        <div className="mt-3 flex flex-wrap gap-2">
          {metadata.locations.map((loc) => {
            const active = locations.includes(loc);
            return (
              <button
                key={loc}
                type="button"
                aria-pressed={active}
                onClick={() => toggleLocation(loc)}
                className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                  active
                    ? "border-indigo-600 bg-indigo-600 text-white"
                    : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
                }`}
              >
                {loc}
              </button>
            );
          })}
        </div>

        <div className="mt-3 flex gap-2">
          <input
            type="text"
            aria-label="Add custom city"
            placeholder="Add another city..."
            value={customLocation}
            onChange={(e) => setCustomLocation(e.target.value)}
            className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
          />
          <button
            type="button"
            onClick={addCustomLocation}
            className="rounded-lg border border-slate-300 px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Add city
          </button>
        </div>

        <div className="mt-4 flex flex-wrap gap-6">
          <label className="flex items-center gap-2 text-sm text-slate-700">
            <input
              type="checkbox"
              checked={openToRemote}
              onChange={(e) => setOpenToRemote(e.target.checked)}
              className="h-4 w-4 rounded border-slate-300 text-indigo-600"
            />
            Open to Remote
          </label>
          <label className="flex items-center gap-2 text-sm text-slate-700">
            <input
              type="checkbox"
              checked={openToRelocate}
              onChange={(e) => setOpenToRelocate(e.target.checked)}
              className="h-4 w-4 rounded border-slate-300 text-indigo-600"
            />
            Open to Relocate
          </label>
        </div>
      </section>

      {/* 4. Stipend & Graduation Year */}
      <section className="grid gap-4 sm:grid-cols-2">
        <div>
          <label
            htmlFor="min-stipend"
            className="block text-sm font-semibold text-slate-900"
          >
            Minimum monthly stipend (INR)
          </label>
          <input
            id="min-stipend"
            type="number"
            min={0}
            max={500000}
            step={1000}
            value={minStipend}
            onChange={(e) => setMinStipend(Number(e.target.value))}
            className="mt-1.5 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
          />
          <label className="mt-2.5 flex items-center gap-2 text-xs text-slate-600">
            <input
              type="checkbox"
              checked={includeUndisclosed}
              onChange={(e) => setIncludeUndisclosed(e.target.checked)}
              className="h-4 w-4 rounded border-slate-300 text-indigo-600"
            />
            Include listings with undisclosed stipend
          </label>
        </div>

        <div>
          <label
            htmlFor="grad-year"
            className="block text-sm font-semibold text-slate-900"
          >
            Graduation year (optional)
          </label>
          <input
            id="grad-year"
            type="number"
            min={2020}
            max={2035}
            placeholder="e.g. 2027"
            value={graduationYear}
            onChange={(e) => setGraduationYear(e.target.value)}
            className="mt-1.5 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
          />
        </div>
      </section>

      <button
        type="submit"
        disabled={saving}
        className="w-full rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
      >
        {saving ? "Saving..." : submitLabel}
      </button>
    </form>
  );
}
