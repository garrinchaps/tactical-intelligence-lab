/**
 * Camada de rede do React (TIL-REACT-106).
 *
 * Todo pedido passa por aqui: tem tempo-limite, pode ser cancelado (AbortController), leva um código de pedido
 * (X-Request-ID) e devolve erros com TIPO — o componente decide a mensagem sem confundir "a API caiu" com
 * "a lista veio vazia". A resposta JSON é sempre validada em tempo de execução (ver validate.ts): formato
 * inesperado vira erro de contrato, nunca um valor inventado.
 */
import { ContractError } from "./validate";

export type ApiErrorKind =
  | "timeout"
  | "aborted"
  | "network"
  | "unauthorized"
  | "rate_limited"
  | "unavailable"
  | "not_found"
  | "http"
  | "contract";

export class ApiError extends Error {
  readonly kind: ApiErrorKind;
  readonly status: number | null;
  readonly requestId: string;
  readonly detail: string | null;

  constructor(kind: ApiErrorKind, message: string, opts: { status?: number | null; requestId: string; detail?: string | null }) {
    super(message);
    this.name = "ApiError";
    this.kind = kind;
    this.status = opts.status ?? null;
    this.requestId = opts.requestId;
    this.detail = opts.detail ?? null;
  }
}

export const DEFAULT_TIMEOUT_MS = 15_000;

const API_URL = ((import.meta.env?.VITE_API_URL as string | undefined) ?? "").replace(/\/$/, "");

export function apiUrl(path: string): string {
  return `${API_URL}${path}`;
}

export function newRequestId(): string {
  const c = (globalThis as { crypto?: Crypto }).crypto;
  if (c && typeof c.randomUUID === "function") return c.randomUUID().slice(0, 8);
  return Math.random().toString(16).slice(2, 10);
}

export type RequestOptions = {
  method?: "GET" | "POST";
  body?: unknown;
  signal?: AbortSignal;
  timeoutMs?: number;
};

function kindForStatus(status: number): ApiErrorKind {
  if (status === 401 || status === 403) return "unauthorized";
  if (status === 429) return "rate_limited";
  if (status === 404) return "not_found";
  if (status === 502 || status === 503 || status === 504) return "unavailable";
  return "http";
}

const STATUS_TEXT: Record<ApiErrorKind, string> = {
  timeout: "A API demorou demais para responder.",
  aborted: "Pedido cancelado.",
  network: "Sem conexão com a API.",
  unauthorized: "Acesso não autorizado: entre com a sua conta.",
  rate_limited: "Muitos pedidos seguidos: espere um minuto e tente de novo.",
  unavailable: "Serviço indisponível no momento.",
  not_found: "Não encontrado.",
  http: "A API recusou o pedido.",
  contract: "A API respondeu num formato inesperado (erro de contrato).",
};

async function readDetail(response: Response): Promise<string | null> {
  try {
    const data: unknown = await response.json();
    if (data && typeof data === "object" && "detail" in data) {
      const d = (data as { detail: unknown }).detail;
      if (typeof d === "string") return d;
    }
  } catch {
    /* corpo sem JSON: sem detalhe */
  }
  return null;
}

/** GET/POST com tempo-limite + cancelamento + validação. `parse` recebe o JSON cru e devolve o tipo conferido. */
export async function requestJson<T>(path: string, parse: (raw: unknown) => T, opts: RequestOptions = {}): Promise<T> {
  const requestId = newRequestId();
  const timeoutMs = opts.timeoutMs ?? DEFAULT_TIMEOUT_MS;
  const controller = new AbortController();
  let timedOut = false;
  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);
  const onOuterAbort = () => controller.abort();
  if (opts.signal) {
    if (opts.signal.aborted) controller.abort();
    else opts.signal.addEventListener("abort", onOuterAbort, { once: true });
  }
  const headers: Record<string, string> = { Accept: "application/json", "X-Request-ID": requestId };
  if (opts.body !== undefined) headers["Content-Type"] = "application/json";
  try {
    let response: Response;
    try {
      response = await fetch(apiUrl(path), {
        method: opts.method ?? "GET",
        headers,
        body: opts.body === undefined ? undefined : JSON.stringify(opts.body),
        cache: "no-store",
        signal: controller.signal,
      });
    } catch (err) {
      if (timedOut) throw new ApiError("timeout", `${STATUS_TEXT.timeout} (limite de ${Math.round(timeoutMs / 1000)} s)`, { requestId });
      if (controller.signal.aborted) throw new ApiError("aborted", STATUS_TEXT.aborted, { requestId });
      throw new ApiError("network", STATUS_TEXT.network, { requestId, detail: err instanceof Error ? err.message : null });
    }
    if (!response.ok) {
      const kind = kindForStatus(response.status);
      const detail = await readDetail(response);
      throw new ApiError(kind, STATUS_TEXT[kind], { status: response.status, requestId, detail });
    }
    let raw: unknown;
    try {
      raw = await response.json();
    } catch {
      if (timedOut) throw new ApiError("timeout", STATUS_TEXT.timeout, { requestId });
      if (controller.signal.aborted) throw new ApiError("aborted", STATUS_TEXT.aborted, { requestId });
      throw new ApiError("contract", `${STATUS_TEXT.contract} Corpo não é JSON.`, { status: response.status, requestId });
    }
    try {
      return parse(raw);
    } catch (err) {
      if (err instanceof ContractError) {
        throw new ApiError("contract", `${STATUS_TEXT.contract} ${err.message}`, { status: response.status, requestId, detail: err.path });
      }
      throw err;
    }
  } finally {
    clearTimeout(timer);
    opts.signal?.removeEventListener("abort", onOuterAbort);
  }
}

export function isAborted(err: unknown): boolean {
  return err instanceof ApiError && err.kind === "aborted";
}

/** Mensagem para a tela: o que houve + código do pedido (para cruzar com o registro do servidor, se houver). */
export function describeError(err: unknown, what: string): string {
  if (err instanceof ApiError) {
    const status = err.status ? ` · HTTP ${err.status}` : "";
    return `${what}: ${err.message} (pedido ${err.requestId}${status})`;
  }
  return `${what}: erro inesperado.`;
}
