import { afterEach, describe, expect, it, vi } from "vitest";
import { fetchModels } from "../api";
import { ApiError, describeError, requestJson } from "../http";
import { checkHealth, healthLabel, nextPollDelay } from "../health";
import { installFakeApi, json } from "./fakeApi";

afterEach(() => vi.unstubAllGlobals());

async function errorOf(p: Promise<unknown>): Promise<ApiError> {
  try {
    await p;
  } catch (e) {
    if (e instanceof ApiError) return e;
    throw e;
  }
  throw new Error("esperava erro");
}

describe("requisições: tempo-limite, cancelamento e tipos de erro", () => {
  it("tempo-limite vira 'timeout' (não 'sem conexão')", async () => {
    installFakeApi({ "/lento": () => "hang" });
    const e = await errorOf(requestJson("/lento", (r) => r, { timeoutMs: 20 }));
    expect(e.kind).toBe("timeout");
  });

  it("cancelamento por quem pediu vira 'aborted'", async () => {
    installFakeApi({ "/lento": () => "hang" });
    const c = new AbortController();
    const p = requestJson("/lento", (r) => r, { signal: c.signal, timeoutMs: 5_000 });
    c.abort();
    expect((await errorOf(p)).kind).toBe("aborted");
  });

  it("falha de rede vira 'network'", async () => {
    vi.stubGlobal("fetch", vi.fn(() => Promise.reject(new TypeError("Failed to fetch"))));
    expect((await errorOf(requestJson("/x", (r) => r))).kind).toBe("network");
  });

  it.each([
    [401, "unauthorized"], [403, "unauthorized"], [429, "rate_limited"], [503, "unavailable"], [404, "not_found"], [500, "http"],
  ])("HTTP %i → %s", async (status, kind) => {
    installFakeApi({ "/x": () => json({ detail: "motivo" }, status) });
    const e = await errorOf(requestJson("/x", (r) => r));
    expect(e.kind).toBe(kind);
    expect(e.status).toBe(status);
    expect(e.detail).toBe("motivo");
  });

  it("corpo que não é JSON e JSON incompleto viram erro de contrato", async () => {
    installFakeApi({
      "/texto": () => new Response("<html>", { status: 200 }),
      "/api/v1/models": () => json({ items: [{ id: "a" }] }),
    });
    expect((await errorOf(requestJson("/texto", (r) => r))).kind).toBe("contract");
    const e = await errorOf(fetchModels());
    expect(e.kind).toBe("contract");
    expect(e.detail).toBe("resposta.items[0].name");
  });

  it("todo pedido leva um código (X-Request-ID) que aparece na mensagem de erro", async () => {
    const api = installFakeApi({ "/x": () => json({}, 503) });
    const e = await errorOf(requestJson("/x", (r) => r));
    const sent = api.calls[0].headers["X-Request-ID"];
    expect(sent).toMatch(/^[0-9a-f-]{8}$/);
    expect(describeError(e, "Partidas")).toContain(`pedido ${sent}`);
    expect(describeError(e, "Partidas")).toContain("HTTP 503");
  });
});

describe("saúde: processo × base", () => {
  it("processo e base prontos = online", async () => {
    installFakeApi({ "/healthz": () => json({ status: "ok" }), "/readyz": () => json({ status: "ready" }) });
    const h = await checkHealth();
    expect(h.state).toBe("ready");
    expect(healthLabel(h).short).toBe("API online · base pronta");
  });

  it("processo vivo e base ausente = 'base indisponível', nunca 'online'", async () => {
    installFakeApi({ "/healthz": () => json({ status: "ok" }), "/readyz": () => json({ detail: "database_unavailable" }, 503) });
    const h = await checkHealth();
    expect(h).toMatchObject({ state: "degraded", reason: "database_unavailable" });
    expect(healthLabel(h).short).toBe("API ativa · base indisponível");
    expect(healthLabel(h).long).toContain("ainda baixando ou ausente");
  });

  it("base corrompida (quick_check) = degradado com motivo próprio", async () => {
    installFakeApi({ "/healthz": () => json({ status: "ok" }), "/readyz": () => json({ detail: "database_not_ready" }, 503) });
    expect(await checkHealth()).toMatchObject({ state: "degraded", reason: "database_not_ready" });
  });

  it("conferência da base demorada = degradado por tempo, não 'fora do ar'", async () => {
    installFakeApi({ "/healthz": () => json({ status: "ok" }), "/readyz": () => "hang" });
    expect(await checkHealth(undefined, 20)).toMatchObject({ state: "degraded", reason: "readiness_timeout" });
  });

  it("processo não responde = fora do ar (e não consulta /readyz)", async () => {
    const api = installFakeApi({ "/healthz": () => "hang", "/readyz": () => json({ status: "ready" }) });
    const h = await checkHealth(undefined, 20);
    expect(h).toMatchObject({ state: "offline", reason: "timeout" });
    expect(healthLabel(h).short).toBe("API fora do ar");
    expect(api.callsTo("/readyz")).toHaveLength(0);
  });

  it("sondagem recua quando falha (30 s → até 5 min)", () => {
    const off = { state: "offline", reason: "network", checkedAt: 0, requestId: null } as const;
    expect(nextPollDelay({ state: "ready", datasetVersion: null, checkedAt: 0 }, 0)).toBe(30_000);
    expect(nextPollDelay(off, 1)).toBe(30_000);
    expect(nextPollDelay(off, 2)).toBe(60_000);
    expect(nextPollDelay(off, 10)).toBe(300_000);
  });
});
