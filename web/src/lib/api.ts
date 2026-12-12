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
  if (!headers.has("Content-Type") && init.body) {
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
      const body = (await res.json()) as { detail?: string };
      if (body.detail) detail = body.detail;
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
