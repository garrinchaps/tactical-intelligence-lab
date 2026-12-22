import { describe, expect, it } from "vitest";
import {
  buildMatchesParams, factsLabel, localMatchFilter, modelStatusLabel, parseLabAnswer, parseMatch, parseMatchPage,
  parseModels, PAGE_SIZE,
} from "../api";
import { ContractError } from "../validate";
import { fakeMatch, fakeMatches } from "./fakeApi";

describe("validação das respostas JSON", () => {
  it("partida válida: placar ausente fica nulo (nunca vira 0) e o crédito da fonte é lido", () => {
    const m = parseMatch(fakeMatch(7, { home_score: null, away_score: null, attribution: "Wyscout CC BY 4.0" }));
    expect(m.home_score).toBeNull();
    expect(m.away_score).toBeNull();
    expect(m.attribution).toBe("Wyscout CC BY 4.0");
  });

  it("partida sem attribution: crédito nulo (a fonte não pede)", () => {
    expect(parseMatch(fakeMatch(1)).attribution).toBeNull();
  });

  it("tipo errado vira erro de contrato com o caminho do campo", () => {
    expect(() => parseMatch(fakeMatch(1, { home_score: "2" }), "items[3]")).toThrow(ContractError);
    try {
      parseMatch(fakeMatch(1, { home_score: "2" }), "items[3]");
    } catch (e) {
      expect((e as ContractError).path).toBe("items[3].home_score");
    }
    expect(() => parseMatch({ match_id: 1 })).toThrow(/home_team_name/);
    expect(() => parseMatch(fakeMatch(1.5 as number))).toThrow(/inteiro/);
  });

  it("catálogo de modelos: lista ausente fica 'não informado' (null), não lista vazia", () => {
    const [m] = parseModels({ items: [{ id: "a", name: "A", pillar: "P", task: "T", status: "implementado" }] });
    expect(m.limitations).toBeNull();
    expect(m.version).toBeNull();
    expect(() => parseModels({ itens: [] })).toThrow(ContractError);
  });

  it("n_facts nulo = 'não informado', nunca '0 fatos'", () => {
    const a = parseLabAnswer({ markdown: "ok", engine: "lab_brain:x", n_facts: null, facts: [] });
    expect(a.n_facts).toBeNull();
    expect(factsLabel(a.n_facts)).toBe("fatos lidos: não informado");
    expect(factsLabel(0)).toBe("0 fatos lidos");
    expect(factsLabel(1)).toBe("1 fato lido");
    expect(parseLabAnswer({ markdown: "ok", engine: "e" }).n_facts).toBeNull();
  });

  it("status do modelo em linguagem da tela; desconhecido aparece como veio", () => {
    expect(modelStatusLabel("implementado-experimental")).toBe("Experimental");
    expect(modelStatusLabel("descontinuado")).toBe("Descontinuado");
    expect(modelStatusLabel("qualquer-coisa")).toBe("qualquer-coisa");
  });
});

describe("paginação do catálogo", () => {
  it("monta os parâmetros: cursor tem prioridade sobre offset; limite respeita o teto da API", () => {
    expect(buildMatchesParams({ limit: 500 }).get("limit")).toBe("100");
    const withCursor = buildMatchesParams({ cursor: "abc", offset: 30, q: " Grêmio " });
    expect(withCursor.get("cursor")).toBe("abc");
    expect(withCursor.get("offset")).toBeNull();
    expect(withCursor.get("q")).toBe("Grêmio");
    expect(buildMatchesParams({ offset: 30, level: "EVENTS" }).toString()).toBe("limit=30&data_level=EVENTS&offset=30");
  });

  it("API com next_cursor/has_more: usa o que ela disse", () => {
    const p = parseMatchPage({ items: fakeMatches(1, 3), next_cursor: "c2", has_more: true }, { limit: 3 });
    expect(p.pagination).toBe("cursor");
    expect(p.nextCursor).toBe("c2");
    expect(p.hasMore).toBe(true);
    expect(p.hasMoreSource).toBe("api");
    const end = parseMatchPage({ items: fakeMatches(4, 3), next_cursor: null, has_more: false }, { limit: 3, cursor: "c2", offset: 3 });
    expect(end.hasMore).toBe(false);
  });

  it("API antiga (só limit/offset): deduz 'há mais' pelo tamanho da página e segue por offset", () => {
    const full = parseMatchPage({ items: fakeMatches(1, PAGE_SIZE), limit: PAGE_SIZE, offset: 0 }, { limit: PAGE_SIZE });
    expect(full.pagination).toBe("offset");
    expect(full.hasMore).toBe(true);
    expect(full.hasMoreSource).toBe("inferred");
    expect(full.nextOffset).toBe(PAGE_SIZE);
    const short = parseMatchPage({ items: fakeMatches(31, 5) }, { limit: PAGE_SIZE, offset: PAGE_SIZE });
    expect(short.hasMore).toBe(false);
    expect(short.nextOffset).toBe(35);
  });

  it("texto: confirmado pela API, ignorado pela API ou não pedido", () => {
    expect(parseMatchPage({ items: [] }, {}).searchApplied).toBeNull();
    expect(parseMatchPage({ items: [], q: "gremio" }, { q: "Gremio" }).searchApplied).toBe(true);
    expect(parseMatchPage({ items: [], filters: { q: "gremio" } }, { q: "gremio" }).searchApplied).toBe(true);
    expect(parseMatchPage({ items: [] }, { q: "gremio" }).searchApplied).toBe(false);
  });

  it("next_cursor com tipo errado = erro de contrato", () => {
    expect(() => parseMatchPage({ items: [], next_cursor: 12 }, {})).toThrow(ContractError);
    expect(() => parseMatchPage({ items: [], has_more: "sim" }, {})).toThrow(ContractError);
  });

  it("filtro local ignora acentos e maiúsculas", () => {
    const items = [parseMatch(fakeMatch(1, { home_team_name: "Grêmio" })), parseMatch(fakeMatch(2))];
    expect(localMatchFilter(items, "gremio").map((m) => m.match_id)).toEqual([1]);
    expect(localMatchFilter(items, "")).toHaveLength(2);
  });
});
