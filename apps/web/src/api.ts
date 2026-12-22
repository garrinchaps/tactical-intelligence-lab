/**
 * Cliente da API do laboratório. Cada função valida a resposta em tempo de execução (validate.ts) e aceita um
 * AbortSignal; erros chegam tipados (http.ts → ApiError).
 */
import { requestJson, type RequestOptions } from "./http";
import {
  arr, bool, ContractError, idNum, num, obj, optNum, optStr, optStrArr, str, strArr,
} from "./validate";

// ───────────────────────────── Partidas ─────────────────────────────

export type Match = {
  match_id: number;
  competition_name: string | null;
  season_name: string | null;
  match_date: string | null;
  home_team_name: string;
  away_team_name: string;
  home_score: number | null;
  away_score: number | null;
  data_level: string | null;
  data_source: string | null;
  /** Crédito exigido pela licença da fonte (ex.: Wyscout CC BY 4.0). Ausente = a fonte não pede crédito. */
  attribution: string | null;
};

export function parseMatch(raw: unknown, path = "match"): Match {
  const o = obj(raw, path);
  return {
    match_id: idNum(o, "match_id", path),
    competition_name: optStr(o, "competition_name", path),
    season_name: optStr(o, "season_name", path),
    match_date: optStr(o, "match_date", path),
    home_team_name: str(o, "home_team_name", path),
    away_team_name: str(o, "away_team_name", path),
    home_score: optNum(o, "home_score", path),
    away_score: optNum(o, "away_score", path),
    data_level: optStr(o, "data_level", path),
    data_source: optStr(o, "data_source", path),
    attribution: optStr(o, "attribution", path),
  };
}

export const PAGE_SIZE = 30;
export const MAX_PAGE_SIZE = 100;   // teto da API (Query le=100)
export const MAX_OFFSET = 1_000_000; // teto da API (Query le=1.000.000)

export type MatchQuery = {
  level?: string;
  /** Texto livre (time, competição…). Só vale se a API confirmar que filtrou — ver MatchPage.searchApplied. */
  q?: string;
  limit?: number;
  /** Página seguinte por cursor, quando a API devolver next_cursor. */
  cursor?: string | null;
  /** Quantas partidas já foram carregadas. Vai como `offset` só quando não há cursor (plano B). */
  offset?: number;
};

export type MatchPage = {
  items: Match[];
  /** Cursor da próxima página (null = a API não usa cursor ou acabou). */
  nextCursor: string | null;
  /** Offset da próxima página no modo offset. */
  nextOffset: number;
  hasMore: boolean;
  /** Como o "há mais" foi decidido: a API disse (has_more/next_cursor) ou foi deduzido pelo tamanho da página. */
  hasMoreSource: "api" | "inferred";
  pagination: "cursor" | "offset";
  /** null = nenhum texto pedido; true = a API confirmou o filtro; false = a API ignorou o texto. */
  searchApplied: boolean | null;
  licenseMode: string | null;
};

export function buildMatchesParams(query: MatchQuery): URLSearchParams {
  const limit = Math.min(Math.max(1, Math.trunc(query.limit ?? PAGE_SIZE)), MAX_PAGE_SIZE);
  const params = new URLSearchParams({ limit: String(limit) });
  if (query.level) params.set("data_level", query.level);
  const q = query.q?.trim();
  if (q) params.set("q", q);
  if (query.cursor) params.set("cursor", query.cursor);
  else if (query.offset && query.offset > 0) params.set("offset", String(Math.min(query.offset, MAX_OFFSET)));
  return params;
}

function echoedQuery(o: Record<string, unknown>): string | null {
  if (typeof o.q === "string") return o.q;
  const f = o.filters;
  if (f && typeof f === "object" && !Array.isArray(f)) {
    const fo = f as Record<string, unknown>;
    if (typeof fo.q === "string") return fo.q;
    if (typeof fo.text === "string") return fo.text;
  }
  return null;
}

/** Interpreta a página: usa next_cursor/has_more quando vierem; senão cai para offset (aditivo, sem quebrar). */
export function parseMatchPage(raw: unknown, query: MatchQuery): MatchPage {
  const o = obj(raw, "resposta");
  const items = arr(o, "items", "resposta").map((it, i) => parseMatch(it, `resposta.items[${i}]`));
  const limit = Math.min(Math.max(1, Math.trunc(query.limit ?? PAGE_SIZE)), MAX_PAGE_SIZE);
  const sentOffset = query.offset ?? 0; // o cliente passa sempre quantas já carregou (vale nos dois modos)
  const nextCursorRaw = o.next_cursor;
  if (nextCursorRaw !== undefined && nextCursorRaw !== null && typeof nextCursorRaw !== "string") {
    throw new ContractError("resposta.next_cursor", "texto ou nulo");
  }
  const nextCursor = typeof nextCursorRaw === "string" && nextCursorRaw ? nextCursorRaw : null;
  const apiHasMore = o.has_more === undefined || o.has_more === null ? null : bool(o, "has_more", "resposta");
  const cursorMode = "next_cursor" in o || query.cursor != null;
  let hasMore: boolean;
  let hasMoreSource: MatchPage["hasMoreSource"];
  if (apiHasMore !== null) {
    hasMore = apiHasMore;
    hasMoreSource = "api";
  } else if (cursorMode) {
    hasMore = nextCursor !== null;
    hasMoreSource = "api";
  } else {
    hasMore = items.length >= limit && sentOffset + items.length < MAX_OFFSET;
    hasMoreSource = "inferred";
  }
  if (cursorMode && hasMore && nextCursor === null) {
    // has_more=true sem cursor: só dá para seguir por offset
    hasMore = sentOffset + items.length < MAX_OFFSET;
  }
  const q = query.q?.trim() ?? "";
  let searchApplied: boolean | null = null;
  if (q) {
    const echo = echoedQuery(o);
    searchApplied = echo !== null && echo.trim().toLowerCase() === q.toLowerCase();
  }
  return {
    items,
    nextCursor,
    nextOffset: sentOffset + items.length,
    hasMore,
    hasMoreSource,
    pagination: nextCursor !== null ? "cursor" : "offset",
    searchApplied,
    licenseMode: optStr(o, "license_mode", "resposta"),
  };
}

export function fetchMatchesPage(query: MatchQuery, opts: Pick<RequestOptions, "signal" | "timeoutMs"> = {}): Promise<MatchPage> {
  return requestJson(`/api/v1/matches?${buildMatchesParams(query)}`, (raw) => parseMatchPage(raw, query), opts);
}

/** Filtro local quando a API não confirmou o texto: só sobre as partidas já carregadas (a tela avisa). */
export function localMatchFilter(items: Match[], q: string): Match[] {
  const norm = (s: string | null) =>
    (s ?? "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  const terms = norm(q).split(/\s+/).filter(Boolean);
  if (!terms.length) return items;
  return items.filter((m) => {
    const hay = norm([m.home_team_name, m.away_team_name, m.competition_name, m.season_name, String(m.match_id)].join(" "));
    return terms.every((t) => hay.includes(t));
  });
}

// ───────────────────────────── Modelos ─────────────────────────────

export type ModelCard = {
  id: string;
  name: string;
  pillar: string;
  task: string;
  status: string;
  implementation: string | null;
  inputs: string[] | null;
  outputs: string[] | null;
  metrics: string[] | null;
  limitations: string[] | null;
  version: string | null;
};

export function parseModelCard(raw: unknown, path = "modelo"): ModelCard {
  const o = obj(raw, path);
  return {
    id: str(o, "id", path),
    name: str(o, "name", path),
    pillar: str(o, "pillar", path),
    task: str(o, "task", path),
    status: str(o, "status", path),
    implementation: optStr(o, "implementation", path),
    inputs: optStrArr(o, "inputs", path),
    outputs: optStrArr(o, "outputs", path),
    metrics: optStrArr(o, "metrics", path),
    limitations: optStrArr(o, "limitations", path),
    version: optStr(o, "version", path),
  };
}

export function parseModels(raw: unknown): ModelCard[] {
  const o = obj(raw, "resposta");
  return arr(o, "items", "resposta").map((it, i) => parseModelCard(it, `resposta.items[${i}]`));
}

export function fetchModels(opts: Pick<RequestOptions, "signal" | "timeoutMs"> = {}): Promise<ModelCard[]> {
  return requestJson("/api/v1/models", parseModels, opts);
}

/** Status do catálogo em linguagem da tela. Status desconhecido aparece como veio, nunca como "aprovado". */
export function modelStatusLabel(status: string): string {
  const s = status.toLowerCase();
  if (s.includes("descontinu")) return "Descontinuado";
  if (s.includes("experimental")) return "Experimental";
  if (s.includes("sem-dados") || s.includes("sem dados")) return "Sem dados suficientes";
  if (s.includes("nao-avaliado") || s.includes("não avaliado") || s.includes("nao avaliado")) return "Não avaliado";
  if (s.includes("aprovado")) return "Aprovado";
  if (s.includes("treinável") || s.includes("treinavel")) return "Implementado · treinável";
  if (s === "implementado") return "Implementado";
  return status;
}

// ───────────────────────────── Fuzzy (demonstração) ─────────────────────────────

export type FuzzyPlayerResult = {
  model: string;
  score: number;
  is_probability: boolean;
  activated_rules: Array<{ rule: string; strength: number; then: string }>;
  explanation: string;
};

export type FuzzyPressureResult = {
  model: string;
  pressure_index: number;
  is_probability: boolean;
  rule_weights: Record<string, number>;
  explanation: string;
};

export function parseFuzzyPlayer(raw: unknown): FuzzyPlayerResult {
  const o = obj(raw, "fuzzy");
  return {
    model: str(o, "model", "fuzzy"),
    score: num(o, "score", "fuzzy"),
    is_probability: bool(o, "is_probability", "fuzzy"),
    activated_rules: arr(o, "activated_rules", "fuzzy").map((r, i) => {
      const p = `fuzzy.activated_rules[${i}]`;
      const ro = obj(r, p);
      return { rule: str(ro, "rule", p), strength: num(ro, "strength", p), then: str(ro, "then", p) };
    }),
    explanation: str(o, "explanation", "fuzzy"),
  };
}

export function parseFuzzyPressure(raw: unknown): FuzzyPressureResult {
  const o = obj(raw, "pressao");
  const w = obj(o.rule_weights, "pressao.rule_weights");
  const weights: Record<string, number> = {};
  for (const [k, v] of Object.entries(w)) {
    if (typeof v !== "number" || !Number.isFinite(v)) throw new ContractError(`pressao.rule_weights.${k}`, "número");
    weights[k] = v;
  }
  return {
    model: str(o, "model", "pressao"),
    pressure_index: num(o, "pressure_index", "pressao"),
    is_probability: bool(o, "is_probability", "pressao"),
    rule_weights: weights,
    explanation: str(o, "explanation", "pressao"),
  };
}

export function evaluateFuzzyPlayer(defensiveIntensity: number, passAccuracy: number, opts: Pick<RequestOptions, "signal"> = {}): Promise<FuzzyPlayerResult> {
  return requestJson("/api/v1/ai/fuzzy/player", parseFuzzyPlayer, {
    ...opts, method: "POST", body: { defensive_intensity: defensiveIntensity, pass_accuracy: passAccuracy },
  });
}

export function evaluateFuzzyPressure(
  possessionPct: number, territorialEntries: number, shots: number, minute: number,
  opts: Pick<RequestOptions, "signal"> = {},
): Promise<FuzzyPressureResult> {
  return requestJson("/api/v1/ai/fuzzy/pressure", parseFuzzyPressure, {
    ...opts, method: "POST",
    body: { possession_pct: possessionPct, territorial_entries: territorialEntries, shots, minute },
  });
}

// ───────────────────────────── IA do laboratório ─────────────────────────────

export type LabAnswer = {
  markdown: string;
  engine: string;
  /** null = a rota não instrumentou a contagem ("não informado"); nunca mostrar como "0 fatos". */
  n_facts: number | null;
  facts: Array<{ key: string; team: string | null; player: string | null; score: number | null }>;
  /** "nao_instrumentado" = o motor não informa quantos fatos leu. */
  facts_status?: string;
  /** Estado da conferência dos números (nao_aplicavel, sem_evidencia, conferido, parcial, degradado, falhou). */
  guard_status?: string;
};

export function parseLabAnswer(raw: unknown): LabAnswer {
  const o = obj(raw, "resposta");
  const facts = o.facts === undefined || o.facts === null ? [] : arr(o, "facts", "resposta").map((f, i) => {
    const p = `resposta.facts[${i}]`;
    const fo = obj(f, p);
    return { key: str(fo, "key", p), team: optStr(fo, "team", p), player: optStr(fo, "player", p), score: optNum(fo, "score", p) };
  });
  return {
    markdown: str(o, "markdown", "resposta"),
    engine: str(o, "engine", "resposta"),
    n_facts: optNum(o, "n_facts", "resposta"),
    facts,
    facts_status: optStr(o, "facts_status", "resposta") ?? undefined,
    guard_status: optStr(o, "guard_status", "resposta") ?? undefined,
  };
}

export function factsLabel(n: number | null): string {
  if (n === null) return "fatos lidos: não informado";
  return `${n} ${n === 1 ? "fato lido" : "fatos lidos"}`;
}

export type LabReport = {
  foco: string;
  rival: string;
  nivel: string;
  n_fatos: number | null;
  versao: number | null;
  plano: string[];
  secoes: Array<{ titulo: string; linhas: string[]; leitura: string | null }>;
  inversoes: Record<string, { total: number; sem_reacao: number; lado_mais_fragil: string | null }>;
  limites: string[];
};

export function parseLabReport(raw: unknown): LabReport {
  const p = "relatorio";
  const o = obj(raw, p);
  const inv: LabReport["inversoes"] = {};
  if (o.inversoes !== undefined && o.inversoes !== null) {
    for (const [team, e] of Object.entries(obj(o.inversoes, `${p}.inversoes`))) {
      const ep = `${p}.inversoes.${team}`;
      const eo = obj(e, ep);
      inv[team] = { total: num(eo, "total", ep), sem_reacao: num(eo, "sem_reacao", ep), lado_mais_fragil: optStr(eo, "lado_mais_fragil", ep) };
    }
  }
  return {
    foco: str(o, "foco", p),
    rival: str(o, "rival", p),
    nivel: str(o, "nivel", p),
    n_fatos: optNum(o, "n_fatos", p),
    versao: optNum(o, "versao", p),
    plano: strArr(o, "plano", p),
    secoes: arr(o, "secoes", p).map((s, i) => {
      const sp = `${p}.secoes[${i}]`;
      const so = obj(s, sp);
      return { titulo: str(so, "titulo", sp), linhas: strArr(so, "linhas", sp), leitura: optStr(so, "leitura", sp) };
    }),
    inversoes: inv,
    limites: optStrArr(o, "limites", p) ?? [],
  };
}

export function askLab(matchId: number, question: string, opts: Pick<RequestOptions, "signal"> = {}): Promise<LabAnswer> {
  return requestJson("/api/v1/ai/lab/ask", parseLabAnswer, {
    ...opts, method: "POST", body: { match_id: matchId, question }, timeoutMs: 60_000,
  });
}

export function fetchReport(matchId: number, opts: Pick<RequestOptions, "signal"> = {}): Promise<LabReport> {
  return requestJson(`/api/v1/matches/${encodeURIComponent(String(matchId))}/report`, parseLabReport, { ...opts, timeoutMs: 60_000 });
}

// ───────────────────────────── Algoritmo genético (demonstração) ─────────────────────────────

export type GeneticSlot = { vaga: number; papel_pt: string; jogador: string; encaixe: number | null; bonus: number | null };
export type GeneticResult = {
  aptidao: number;
  aptidao_base: number;
  ganho: number;
  /** Só a parte nota × encaixe (a mesma conta do húngaro), quando a API devolver. */
  so_nota_encaixe: number | null;
  so_nota_encaixe_base: number | null;
  formacao: string;
  xi: GeneticSlot[];
  mudancas: Array<[string, string, string]>;
  historico: number[];
};

export function parseGenetic(raw: unknown): GeneticResult {
  const p = "genetico";
  const o = obj(raw, p);
  return {
    aptidao: num(o, "aptidao", p),
    aptidao_base: num(o, "aptidao_base", p),
    ganho: num(o, "ganho", p),
    so_nota_encaixe: optNum(o, "so_nota_encaixe", p),
    so_nota_encaixe_base: optNum(o, "so_nota_encaixe_base", p),
    formacao: str(o, "formacao", p),
    xi: arr(o, "xi", p).map((s, i) => {
      const sp = `${p}.xi[${i}]`;
      const so = obj(s, sp);
      return { vaga: num(so, "vaga", sp), papel_pt: str(so, "papel_pt", sp), jogador: str(so, "jogador", sp), encaixe: optNum(so, "encaixe", sp), bonus: optNum(so, "bonus", sp) };
    }),
    mudancas: arr(o, "mudancas", p).map((m, i) => {
      if (!Array.isArray(m) || m.length !== 3 || !m.every((x) => typeof x === "string")) {
        throw new ContractError(`${p}.mudancas[${i}]`, "trio de textos");
      }
      return [m[0], m[1], m[2]] as [string, string, string];
    }),
    historico: o.historico === undefined || o.historico === null ? [] : arr(o, "historico", p).map((x, i) => {
      if (typeof x !== "number" || !Number.isFinite(x)) throw new ContractError(`${p}.historico[${i}]`, "número");
      return x;
    }),
  };
}

export function runGenetic(body: unknown, opts: Pick<RequestOptions, "signal"> = {}): Promise<GeneticResult> {
  return requestJson("/api/v1/ai/genetic/lineup", parseGenetic, { ...opts, method: "POST", body, timeoutMs: 60_000 });
}
