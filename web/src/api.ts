export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

async function failure(response: Response) {
  if (response.status === 401 && !/[/]auth[/](me|login)$/.test(response.url)) {
    window.dispatchEvent(new Event("expired"));
  }
  const body = await response.json().catch(() => ({}));
  throw new ApiError(response.status, typeof body.detail === "string" ? body.detail : "Check your entries and try again.");
}

export async function get<T = any>(path: string): Promise<T> {
  const r = await fetch(path);
  if (!r.ok) await failure(r);
  return r.json();
}

export async function post<T = any>(path: string, body?: any): Promise<T> {
  const r = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!r.ok) await failure(r);
  return r.json();
}

export async function postForm<T = any>(path: string, form: FormData): Promise<T> {
  const r = await fetch(path, { method: "POST", body: form });
  if (!r.ok) await failure(r);
  return r.json();
}

export async function patch<T = any>(path: string, body: any): Promise<T> {
  const r = await fetch(path, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!r.ok) await failure(r);
  return r.json();
}

export function simTime(iso?: string): string {
  if (!iso) return "";
  const d = new Date(iso + "Z");
  return d.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", hour12: false, timeZone: "Asia/Kolkata" });
}

export function simDate(iso?: string): string {
  if (!iso) return "";
  const d = new Date(iso + "Z");
  return d.toLocaleDateString("en-IN", { day: "numeric", month: "short", timeZone: "Asia/Kolkata" });
}

export function simDay(iso?: string): string {
  if (!iso) return "";
  return new Date(iso + "Z").toLocaleDateString("en-IN", { weekday: "short", timeZone: "Asia/Kolkata" });
}
