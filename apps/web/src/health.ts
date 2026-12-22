/**
 * Indicador de saúde composto (TIL-REACT-104): /healthz diz só que o PROCESSO respondeu (liveness);
 * /readyz diz se a BASE está pronta. "API online" só aparece quando os dois respondem.
 */
import { ApiError, requestJson } from "./http";
import { obj, optStr, str } from "./validate";

export type HealthState =
  | { state: "checking" }
  | { state: "ready"; datasetVersion: string | null; checkedAt: number }
  | { state: "degraded"; reason: "database_unavailable" | "database_not_ready" | "readiness_timeout" | "readiness_contract" | "readiness_error"; checkedAt: number; requestId: string | null }
  | { state: "offline"; reason: ApiError["kind"] | "unknown"; checkedAt: number; requestId: string | null };

export const HEALTH_TIMEOUT_MS = 5_000;

function parseLive(raw: unknown): true {
  const o = obj(raw, "healthz");
  if (str(o, "status", "healthz") !== "ok") throw new ApiError("unavailable", "Processo respondeu sem 'ok'.", { requestId: "-" });
  return true;
}

function parseReady(raw: unknown): { datasetVersion: string | null } {
  const o = obj(raw, "readyz");
  const status = str(o, "status", "readyz");
  if (status !== "ready" && status !== "ok") throw new ApiError("unavailable", "Base não está pronta.", { requestId: "-", detail: status });
  return { datasetVersion: optStr(o, "dataset_version", "readyz") ?? optStr(o, "version", "readyz") };
}

export async function checkHealth(signal?: AbortSignal, timeoutMs = HEALTH_TIMEOUT_MS): Promise<HealthState> {
  const now = () => Date.now();
  try {
    await requestJson("/healthz", parseLive, { signal, timeoutMs });
  } catch (err) {
    if (err instanceof ApiError && err.kind === "aborted") throw err;
    return { state: "offline", reason: err instanceof ApiError ? err.kind : "unknown", checkedAt: now(), requestId: err instanceof ApiError ? err.requestId : null };
  }
  try {
    const r = await requestJson("/readyz", parseReady, { signal, timeoutMs });
    return { state: "ready", datasetVersion: r.datasetVersion, checkedAt: now() };
  } catch (err) {
    if (err instanceof ApiError && err.kind === "aborted") throw err;
    const requestId = err instanceof ApiError ? err.requestId : null;
    if (err instanceof ApiError) {
      if (err.detail === "database_unavailable") return { state: "degraded", reason: "database_unavailable", checkedAt: now(), requestId };
      if (err.detail === "database_not_ready") return { state: "degraded", reason: "database_not_ready", checkedAt: now(), requestId };
      if (err.kind === "timeout") return { state: "degraded", reason: "readiness_timeout", checkedAt: now(), requestId };
      if (err.kind === "contract") return { state: "degraded", reason: "readiness_contract", checkedAt: now(), requestId };
    }
    return { state: "degraded", reason: "readiness_error", checkedAt: now(), requestId };
  }
}

export function healthLabel(h: HealthState): { short: string; long: string; tone: "checking" | "online" | "partial" | "offline" } {
  switch (h.state) {
    case "checking":
      return { short: "Verificando API…", long: "Conferindo o processo e a base.", tone: "checking" };
    case "ready":
      return {
        short: "API online · base pronta",
        long: h.datasetVersion ? `Processo ativo e base pronta (versão ${h.datasetVersion}).` : "Processo ativo e base pronta.",
        tone: "online",
      };
    case "degraded": {
      const why = {
        database_unavailable: "a base de dados não está no servidor (ainda baixando ou ausente)",
        database_not_ready: "a base não passou na conferência de integridade",
        readiness_timeout: "a conferência da base não respondeu a tempo",
        readiness_contract: "a conferência da base respondeu num formato inesperado",
        readiness_error: "a conferência da base falhou",
      }[h.reason];
      return { short: "API ativa · base indisponível", long: `O processo respondeu, mas ${why}. Partidas e IA podem falhar.`, tone: "partial" };
    }
    case "offline": {
      const why = h.reason === "timeout" ? "não respondeu em 5 s" : h.reason === "network" ? "não foi possível conectar" : "respondeu com erro";
      return { short: "API fora do ar", long: `A API ${why}.`, tone: "offline" };
    }
  }
}

/** Próxima sondagem: 30 s com tudo bem; com falha dobra até 5 min (sem martelar um servidor caído). */
export function nextPollDelay(h: HealthState, failures: number): number {
  if (h.state === "ready" || h.state === "checking") return 30_000;
  return Math.min(30_000 * 2 ** Math.max(0, failures - 1), 300_000);
}
