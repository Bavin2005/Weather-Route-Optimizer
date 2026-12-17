import type { Place, PlanRequest, PlanResponse } from "./types";

export class ApiError extends Error {}

async function parse<T>(resp: Response): Promise<T> {
  const body = await resp.json().catch(() => null);
  if (!resp.ok) throw new ApiError(describeError(body, resp.status));
  return body as T;
}

/** Turn a DRF error body ({detail} or {field: [msgs]}) into one readable line. */
function describeError(body: unknown, status: number): string {
  if (body && typeof body === "object") {
    const b = body as Record<string, unknown>;
    if (typeof b.detail === "string") return b.detail;
    const parts = Object.entries(b).map(([field, msg]) => {
      const text = Array.isArray(msg) ? msg.join(" ") : typeof msg === "object" ? JSON.stringify(msg) : String(msg);
      return `${field.replace(/_/g, " ")}: ${text}`;
    });
    if (parts.length) return parts.join(" | ");
  }
  return `Request failed (${status}).`;
}

export async function searchPlaces(q: string, signal?: AbortSignal): Promise<Place[]> {
  return parse(await fetch(`/api/geocode?q=${encodeURIComponent(q)}`, { signal }));
}

export async function planTrip(req: PlanRequest, signal?: AbortSignal): Promise<PlanResponse> {
  return parse(
    await fetch("/api/plan", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(req),
      signal,
    }),
  );
}
