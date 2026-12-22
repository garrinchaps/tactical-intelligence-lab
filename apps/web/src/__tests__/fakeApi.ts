/** API falsa para os testes: roteia por caminho e guarda cada pedido feito. Nenhum dado real. */
import { vi } from "vitest";

export type Call = { url: URL; method: string; headers: Record<string, string>; body: unknown };
export type Handler = (call: Call) => Response | Promise<Response> | "hang";

export function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

export function installFakeApi(routes: Record<string, Handler>) {
  const calls: Call[] = [];
  const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), "http://til.test");
    const call: Call = {
      url,
      method: init?.method ?? "GET",
      headers: (init?.headers ?? {}) as Record<string, string>,
      body: typeof init?.body === "string" ? JSON.parse(init.body) : undefined,
    };
    calls.push(call);
    const handler = routes[url.pathname];
    if (!handler) return Promise.resolve(json({ detail: "rota sem mock" }, 404));
    const out = handler(call);
    if (out === "hang") {
      return new Promise<Response>((_, reject) => {
        init?.signal?.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
      });
    }
    return Promise.resolve(out);
  });
  vi.stubGlobal("fetch", fetchMock);
  return { calls, fetchMock, callsTo: (path: string) => calls.filter((c) => c.url.pathname === path) };
}

export function fakeMatch(id: number, extra: Record<string, unknown> = {}) {
  return {
    match_id: id,
    competition_name: "Liga Fictícia",
    season_name: "2026",
    match_date: "2026-12-01",
    home_team_name: `Mandante ${id}`,
    away_team_name: `Visitante ${id}`,
    home_score: 1,
    away_score: 0,
    data_level: "BOXSCORE",
    data_source: "openfootball",
    ...extra,
  };
}

export function fakeMatches(from: number, n: number, extra: Record<string, unknown> = {}) {
  return Array.from({ length: n }, (_, i) => fakeMatch(from + i, extra));
}
