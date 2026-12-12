const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "/api";

export interface UserProfile {
  id: string;
  email: string;
  name: string;
  has_password: boolean;
  has_google: boolean;
  onboarding_completed: boolean;
  created_at: string;
}

export interface SkillEntry {
  name: string;
  aliases: string[];
}

export interface OnboardingMetadata {
  skills: SkillEntry[];
  roles: string[];
  locations: string[];
}

export interface Preferences {
  skills: string[];
  roles: string[];
  locations: string[];
  open_to_remote: boolean;
  open_to_relocate: boolean;
  min_stipend_inr_month: number;
  include_undisclosed_stipend: boolean;
  graduation_year: number | null;
  onboarding_completed?: boolean;
  updated_at?: string | null;
}

export type EntryKind = "experience" | "project" | "education" | "certification";

export interface ResumeEntry {
  kind: EntryKind;
  title: string;
  dates: string;
  bullets: string[];
}

export interface ParsedResume {
  summary: string;
  education: string[];
  skills: string[];
  experience: string[];
  projects: string[];
  links: string[];
  certifications?: string[];
  entries?: ResumeEntry[];
}

export interface EvidenceItem {
  id: string;
  kind: string;
  title: string;
  text: string;
}

export interface Resume {
  id: string;
  label: string;
  parsed: ParsedResume;
  status: string;
  is_default?: boolean;
  parse_method: string;
  created_at: string;
  evidence_items: EvidenceItem[];
}

export interface Internship {
  id: string;
  source: string;
  company: string;
  title: string;
  location: string;
  description: string;
  skills: string[];
  requirements: string[];
  stipend_inr_month: number | null;
  stipend_disclosed: boolean;
  remote: boolean;
  duration: string | null;
  deadline: string | null;
  url: string;
  published_at: string | null;
  is_internship: boolean;
  matches_preferences?: boolean;
  match_score: number;
  skill_overlap: number;
  embedding_similarity: number;
  matched_skills: string[];
  match_reasons: string[];
  saved: boolean;
  hidden: boolean;
  feedback: "relevant" | "not_relevant" | null;
  tracker_status: TrackerStatus | null;
}

export type RetrievalStrategy = "keyword" | "dense" | "hybrid";

export interface EvidenceHit {
  source_chunk_id: string;
  evidence_item_id: string | null;
  source: string;
  section_label: string;
  text: string;
  score: number;
}

export interface RequirementEvidence {
  requirement: string;
  posting_source_chunk_id: string | null;
  evidence: EvidenceHit[];
}

export interface EvidenceResponse {
  internship_id: string;
  resume_id: string;
  strategy: RetrievalStrategy;
  requirements: RequirementEvidence[];
}

export interface DraftClaim {
  requirement: string | null;
  text: string;
  source_chunk_ids: string[];
}

export interface DraftEvidenceSource {
  source_chunk_id: string;
  section_label: string;
  text: string;
  score: number;
  requirement: string;
}

export interface AgentDraft {
  draft_id: string;
  internship_id: string;
  resume_id: string;
  fit_claims: DraftClaim[];
  resume_emphasis: DraftClaim[];
  evidence: DraftEvidenceSource[];
  flagged_claims: { text: string; reason: string }[];
  covered_requirements: string[];
  requirement_coverage: number | null;
  used_fallback: boolean;
  fallback_reason: string | null;
  cache_hit: boolean;
  steps: number;
  estimated_tokens: number;
}

export interface FitRequirement {
  key: string;
  label: string;
  tier: "required" | "preferred" | "eligibility";
  status: "covered" | "missing";
  support: string | null;
}

export interface FitResumeOption {
  id: string;
  label: string;
}

export interface FitCheck {
  internship_id: string;
  resume: FitResumeOption;
  resumes: FitResumeOption[];
  chosen_automatically: boolean;
  score: number | null;
  summary: string;
  breakdown: { label: string; detail: string }[];
  requirements: FitRequirement[];
  flagged: { key: string; label: string }[];
  suggestions: string[];
  disclaimer: string;
}

export interface FitNote {
  note: string;
  message: string | null;
  cache_hit: boolean;
}

export type TrackerStatus =
  | "Saved"
  | "Applied"
  | "Online Assessment"
  | "Interview"
  | "Offer"
  | "Rejected"
  | "Withdrawn";

export interface TrackerCard {
  id: string;
  internship_id: string | null;
  title: string;
  company: string;
  location: string;
  deadline: string | null;
  url: string | null;
  status: TrackerStatus;
  position: number;
  notes: string | null;
  resume_id: string | null;
  applied_at: string | null;
  next_step_at: string | null;
  fit_note_claims: DraftClaim[] | null;
  resume_emphasis: DraftClaim[] | null;
  draft_reviewed_at: string | null;
  created_at: string;
  updated_at: string;
  allowed_transitions: TrackerStatus[];
}

export interface TrackerConfig {
  statuses: TrackerStatus[];
  transitions: Record<TrackerStatus, TrackerStatus[]>;
}

export interface TrackerSummary {
  counts: Record<TrackerStatus, number>;
  funnel: { stage: string; count: number }[];
}

export interface TrackerCardInput {
  title: string;
  company: string;
  location: string;
  deadline?: string | null;
  url?: string | null;
  status?: TrackerStatus;
  notes?: string | null;
  resume_id?: string | null;
  applied_at?: string | null;
  next_step_at?: string | null;
}

export interface TrackerCardPatch {
  title?: string;
  company?: string;
  location?: string;
  deadline?: string | null;
  url?: string | null;
  status?: TrackerStatus;
  position?: number;
  notes?: string | null;
  resume_id?: string | null;
  applied_at?: string | null;
  next_step_at?: string | null;
}

export interface AuthResponse {
  user: UserProfile;
  csrf_token: string;
}

export class ApiError extends Error {
  status: number;
  retryAfter?: number;

  constructor(status: number, message: string, retryAfter?: number) {
    super(message);
    this.status = status;
    this.retryAfter = retryAfter;
  }
}

export function getCsrfCookie(): string | null {
  if (typeof document === "undefined") return null;
  const match = document.cookie
    .split("; ")
    .find((row) => row.startsWith("jc_csrf="));
  return match ? decodeURIComponent(match.split("=")[1] ?? "") : null;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const method = (init.method ?? "GET").toUpperCase();
  const headers = new Headers(init.headers);
  if (!headers.has("Content-Type") && init.body && !(init.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
    const csrf = getCsrfCookie();
    if (csrf) {
      headers.set("X-CSRF-Token", csrf);
    }
  }

  const res = await fetch(`${API_URL}${path}`, {
    ...init,
    method,
    headers,
    credentials: "include",
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = (await res.json()) as { detail?: unknown };
      if (typeof body.detail === "string" && body.detail.trim()) detail = body.detail;
      else if (Array.isArray(body.detail)) {
        const messages = body.detail.flatMap((item: unknown) => {
          if (!item || typeof item !== "object" || !("msg" in item) || typeof item.msg !== "string") return [];
          const field = "loc" in item && Array.isArray(item.loc) ? item.loc.filter(x => x !== "body").join(".") : "";
          return [field ? `${field}: ${item.msg}` : item.msg];
        });
        if (messages.length) detail = messages.join(" ");
      }
    } catch {
      // ignore non-JSON error bodies
    }
    const retryHeader = res.headers.get("Retry-After");
    const retryAfter = retryHeader ? Number(retryHeader) : undefined;
    throw new ApiError(res.status, detail, retryAfter);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

export function googleLoginUrl(): string {
  return `${API_URL}/auth/google/login`;
}

export async function signup(payload: {
  name: string;
  email: string;
  password: string;
}): Promise<AuthResponse> {
  return request<AuthResponse>("/auth/signup", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function login(payload: {
  email: string;
  password: string;
}): Promise<AuthResponse> {
  return request<AuthResponse>("/auth/login", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function logout(): Promise<void> {
  return request<void>("/auth/logout", { method: "POST" });
}

export async function exportMyData(): Promise<unknown> {
  return request<unknown>("/account/export", { method: "GET" });
}

export async function deleteMyAccount(): Promise<void> {
  return request<void>("/account", { method: "DELETE", body: JSON.stringify({ confirm: "DELETE" }) });
}

export async function getMe(): Promise<UserProfile> {
  return request<UserProfile>("/me", { method: "GET" });
}

export async function getOnboardingMetadata(): Promise<OnboardingMetadata> {
  return request<OnboardingMetadata>("/onboarding/metadata", { method: "GET" });
}

export async function getPreferences(): Promise<Preferences> {
  return request<Preferences>("/onboarding/preferences", { method: "GET" });
}

export async function savePreferences(
  payload: Omit<Preferences, "onboarding_completed" | "updated_at">,
): Promise<Preferences> {
  return request<Preferences>("/onboarding/preferences", {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function listResumes(): Promise<Resume[]> {
  return request<Resume[]>("/resumes", { method: "GET" });
}

export async function uploadResume(file: File, label: string): Promise<Resume> {
  const form = new FormData();
  form.append("file", file);
  form.append("label", label);
  return request<Resume>("/resumes/upload", {
    method: "POST",
    body: form,
  });
}

export async function saveResume(
  id: string,
  payload: { label: string; parsed: ParsedResume },
): Promise<Resume> {
  return request<Resume>(`/resumes/${id}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function makeDefaultResume(id: string): Promise<Resume> {
  return request<Resume>(`/resumes/${id}/default`, { method: "PUT" });
}

export async function deleteResume(id: string): Promise<void> {
  return request<void>(`/resumes/${id}`, { method: "DELETE" });
}

export async function listInternships(options: {
  savedOnly?: boolean;
  includeHidden?: boolean;
} = {}): Promise<Internship[]> {
  const query = new URLSearchParams();
  if (options.savedOnly) query.set("saved_only", "true");
  if (options.includeHidden) query.set("include_hidden", "true");
  const queryString = query.toString();
  const suffix = queryString ? `?${queryString}` : "";
  return request<Internship[]>(`/internships${suffix}`, { method: "GET" });
}

export async function getInternshipEvidence(
  internshipId: string,
  strategy: RetrievalStrategy = "hybrid",
): Promise<EvidenceResponse> {
  return request<EvidenceResponse>("/retrieval/evidence", {
    method: "POST",
    body: JSON.stringify({ internship_id: internshipId, strategy }),
  });
}

export async function generateAgentDraft(payload: {
  internship_id: string;
  resume_id: string;
  strategy?: RetrievalStrategy;
}): Promise<AgentDraft> {
  return request<AgentDraft>("/agent/drafts/generate", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function attachAgentDraft(
  draftId: string,
  payload: {
    tracker_card_id: string;
    reviewed: true;
    fit_claims: DraftClaim[];
    resume_emphasis: DraftClaim[];
  },
): Promise<TrackerCard> {
  return request<TrackerCard>(
    `/agent/drafts/${encodeURIComponent(draftId)}/attach`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

export async function checkResume(internshipId: string, resumeId?: string): Promise<FitCheck> {
  return request<FitCheck>("/fit/check", {
    method: "POST",
    body: JSON.stringify({ internship_id: internshipId, ...(resumeId ? { resume_id: resumeId } : {}) }),
  });
}

export async function flagRequirement(
  internshipId: string,
  requirementKey: string,
  wrong: boolean,
  resumeId?: string,
): Promise<FitCheck> {
  return request<FitCheck>("/fit/feedback", {
    method: "POST",
    body: JSON.stringify({
      internship_id: internshipId,
      requirement_key: requirementKey,
      wrong,
      ...(resumeId ? { resume_id: resumeId } : {}),
    }),
  });
}

export async function writeShortNote(internshipId: string, resumeId?: string): Promise<FitNote> {
  return request<FitNote>("/fit/note", {
    method: "POST",
    body: JSON.stringify({ internship_id: internshipId, ...(resumeId ? { resume_id: resumeId } : {}) }),
  });
}

export async function updateInternshipAction(
  internshipId: string,
  payload: {
    saved?: boolean;
    hidden?: boolean;
    feedback?: "relevant" | "not_relevant" | null;
  },
): Promise<Pick<Internship, "saved" | "hidden" | "feedback">> {
  return request(`/internships/${encodeURIComponent(internshipId)}/actions`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function getTrackerConfig(): Promise<TrackerConfig> {
  return request<TrackerConfig>("/tracker/config", { method: "GET" });
}

export async function listTrackerCards(): Promise<TrackerCard[]> {
  return request<TrackerCard[]>("/tracker/cards", { method: "GET" });
}

export async function getTrackerSummary(): Promise<TrackerSummary> {
  return request<TrackerSummary>("/tracker/summary", { method: "GET" });
}

export async function createTrackerCard(payload: TrackerCardInput): Promise<TrackerCard> {
  return request<TrackerCard>("/tracker/cards", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function createTrackerCardFromInternship(
  internshipId: string,
  status: "Saved" | "Applied",
): Promise<TrackerCard> {
  return request<TrackerCard>(`/tracker/from-internship/${encodeURIComponent(internshipId)}`, {
    method: "POST",
    body: JSON.stringify({ status }),
  });
}

export async function updateTrackerCard(
  cardId: string,
  payload: TrackerCardPatch,
): Promise<TrackerCard> {
  return request<TrackerCard>(`/tracker/cards/${encodeURIComponent(cardId)}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function getTrackerCardHistory(
  cardId: string,
): Promise<{ id: string; from_status: TrackerStatus | null; to_status: TrackerStatus; changed_at: string }[]> {
  return request(`/tracker/cards/${encodeURIComponent(cardId)}/history`, { method: "GET" });
}
