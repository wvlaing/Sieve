// Shapes of what backend/web/server.py sends.

export type Job = {
  ats: string;
  company: string;
  title: string;
  url: string | null;
  location: string;
  workplace: string | null;
  posted: string;
};

export type Status = {
  running: boolean;
  done: number;
  total: number;
  error: string | null;
  last_run: string | null;
  last_new: number | null;
  last_failed: number;
};

// The gear's settings, saved on the server. max_* are the most each may be set to.
export type Settings = {
  days_shown: number; // show jobs this many days old and newer
  page_size: number; // jobs per page
  max_days: number;
  max_page_size: number;
};

export type FilterRow = { applies_to: string; type: string; keyword: string };

export type FiltersResponse = {
  rows: FilterRow[];
  companies: string[];
  kept?: number; // only after an edit: how many jobs pass the filters now
};

// Every saved job lands in exactly one of too_old, non_us, filtered or eligible,
// so found = too_old + non_us + filtered + eligible.
export type Company = {
  name: string;
  ats: string;
  found: number; // jobs saved
  too_old: number; // older than max_age_days
  non_us: number; // dropped in cleanup: outside the US
  filtered: number; // dropped in cleanup (contract, intern...) or by your filters
  eligible: number; // what the Jobs tab can show
  enabled: boolean; // false = hidden from Home
  seconds: number | null; // how long its last pull took, null = not timed yet
};

export type CompaniesResponse = {
  max_age_days: number; // the "+N days" column
  companies: Company[];
};

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const res = await fetch(url, options);
  let body: unknown = null;
  try {
    body = await res.json();
  } catch {
    /* no JSON body */
  }
  if (!res.ok) {
    const message = (body as { error?: string } | null)?.error;
    throw new Error(message || "HTTP " + res.status);
  }
  return body as T;
}

export const getJSON = <T>(url: string) => request<T>(url);

export const postJSON = <T>(url: string, data?: object) =>
  request<T>(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data ?? {})
  });
