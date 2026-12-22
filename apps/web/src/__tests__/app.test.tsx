/**
 * Testes de tela (TIL-REACT-108) sobre o App inteiro, com a API falsa. Escritos para falhar na casca anterior
 * (limit=30 fixo, "API online" só pelo /healthz, fuzzy no carregamento, erro de modelos = "0 catalogados").
 */
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import { fakeMatches, installFakeApi, json, type Handler } from "./fakeApi";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

const MODELS = {
  items: [{
    id: "m1", name: "Modelo de teste", pillar: "ML", task: "classificação", status: "implementado-experimental",
    implementation: "src/x.py", inputs: ["xG", "distância"], outputs: ["probabilidade"], metrics: ["AUC"],
    limitations: ["Primeira limitação.", "Segunda limitação.", "Terceira limitação."], version: "v3",
  }],
};

function routes(over: Record<string, Handler> = {}): Record<string, Handler> {
  return {
    "/healthz": () => json({ status: "ok" }),
    "/readyz": () => json({ status: "ready" }),
    "/api/v1/matches": () => json({ items: fakeMatches(1, 30), limit: 30, offset: 0 }),
    "/api/v1/models": () => json(MODELS),
    "/api/v1/ai/fuzzy/player": () => json({ model: "m", score: 50, is_probability: false, activated_rules: [], explanation: "e" }),
    "/api/v1/ai/fuzzy/pressure": () => json({ model: "m", pressure_index: 50, is_probability: false, rule_weights: {}, explanation: "e" }),
    ...over,
  };
}

const matchCards = () => document.querySelectorAll(".match-list .match");

describe("App", () => {
  it("TIL-REACT-103: 'Carregar mais' busca a próxima página por offset quando a API não tem cursor", async () => {
    const api = installFakeApi(routes({
      "/api/v1/matches": (c) => {
        const off = Number(c.url.searchParams.get("offset") ?? 0);
        return json({ items: off === 0 ? fakeMatches(1, 30) : fakeMatches(31, 12), limit: 30, offset: off });
      },
    }));
    render(<App />);
    await waitFor(() => expect(matchCards()).toHaveLength(30));
    fireEvent.click(screen.getByRole("button", { name: /carregar mais/i }));
    await waitFor(() => expect(matchCards()).toHaveLength(42));
    const pages = api.callsTo("/api/v1/matches");
    expect(pages[1].url.searchParams.get("offset")).toBe("30");
    expect(screen.queryByRole("button", { name: /carregar mais/i })).toBeNull();
    expect(screen.getByText(/fim da lista/i)).toBeTruthy();
  });

  it("TIL-REACT-103: usa next_cursor/has_more quando a API devolver", async () => {
    const api = installFakeApi(routes({
      "/api/v1/matches": (c) => c.url.searchParams.get("cursor") === "pg2"
        ? json({ items: fakeMatches(31, 30), next_cursor: null, has_more: false })
        : json({ items: fakeMatches(1, 30), next_cursor: "pg2", has_more: true }),
    }));
    render(<App />);
    await waitFor(() => expect(matchCards()).toHaveLength(30));
    fireEvent.click(screen.getByRole("button", { name: /carregar mais/i }));
    await waitFor(() => expect(matchCards()).toHaveLength(60));
    const second = api.callsTo("/api/v1/matches")[1];
    expect(second.url.searchParams.get("cursor")).toBe("pg2");
    expect(second.url.searchParams.get("offset")).toBeNull();
  });

  it("TIL-REACT-103: busca por texto vai para a API; se ela ignorar, filtra só o carregado e avisa", async () => {
    const api = installFakeApi(routes({
      "/api/v1/matches": () => json({ items: [...fakeMatches(1, 2), ...fakeMatches(3, 1, { home_team_name: "Grêmio" })] }),
    }));
    render(<App />);
    await waitFor(() => expect(matchCards()).toHaveLength(3));
    fireEvent.change(screen.getByPlaceholderText(/time, competição/i), { target: { value: "gremio" } });
    fireEvent.click(screen.getByRole("button", { name: "Buscar" }));
    await waitFor(() => expect(matchCards()).toHaveLength(1));
    expect(api.callsTo("/api/v1/matches").at(-1)!.url.searchParams.get("q")).toBe("gremio");
    expect(screen.getByText(/ainda não filtra por texto/i)).toBeTruthy();
  });

  it("TIL-REACT-104: processo vivo com base ausente NÃO aparece como 'API online'", async () => {
    const api = installFakeApi(routes({ "/readyz": () => json({ detail: "database_unavailable" }, 503) }));
    render(<App />);
    await waitFor(() => expect(screen.getByText("API ativa · base indisponível")).toBeTruthy());
    expect(screen.queryByText(/^API online/)).toBeNull();
    const before = api.callsTo("/readyz").length;
    fireEvent.click(within(document.querySelector(".topbar") as HTMLElement).getByRole("button", { name: /tentar de novo/i }));
    await waitFor(() => expect(api.callsTo("/readyz").length).toBeGreaterThan(before));
  });

  it("TIL-REACT-104: tudo pronto = 'API online · base pronta'", async () => {
    installFakeApi(routes());
    render(<App />);
    await waitFor(() => expect(screen.getByText("API online · base pronta")).toBeTruthy());
  });

  it("TIL-REACT-105: a demonstração fuzzy não roda no carregamento; só quando pedida", async () => {
    const api = installFakeApi(routes());
    render(<App />);
    await waitFor(() => expect(matchCards()).toHaveLength(30));
    expect(api.callsTo("/api/v1/ai/fuzzy/player")).toHaveLength(0);
    expect(api.callsTo("/api/v1/ai/fuzzy/pressure")).toHaveLength(0);
    expect(screen.getAllByText(/DEMONSTRAÇÃO · entradas fixas/).length).toBe(1);
    fireEvent.click(screen.getByRole("button", { name: /rodar o exemplo fixo/i }));
    await waitFor(() => expect(api.callsTo("/api/v1/ai/fuzzy/player")).toHaveLength(1));
  });

  it("TIL-REACT-106: erro no catálogo de modelos não vira '0 catalogados'", async () => {
    installFakeApi(routes({ "/api/v1/models": () => json({ detail: "x" }, 503) }));
    render(<App />);
    await waitFor(() => expect(screen.getByTestId("model-count").textContent).toBe("catálogo indisponível"));
    expect(screen.queryByText(/0 catalogados/)).toBeNull();
    expect(screen.getByText(/Catálogo de modelos: Serviço indisponível/)).toBeTruthy();
  });

  it("TIL-REACT-106: partidas com JSON fora do contrato = erro de contrato com 'tentar de novo'", async () => {
    let bad = true;
    installFakeApi(routes({
      "/api/v1/matches": () => (bad ? json({ items: [{ match_id: "x" }] }) : json({ items: fakeMatches(1, 2) })),
    }));
    render(<App />);
    await waitFor(() => expect(screen.getByText(/formato inesperado/)).toBeTruthy());
    bad = false;
    fireEvent.click(within(screen.getByText(/formato inesperado/).closest(".error") as HTMLElement).getByRole("button", { name: /tentar de novo/i }));
    await waitFor(() => expect(matchCards()).toHaveLength(2));
  });

  it("TIL-REACT-106: troca rápida de filtro cancela o pedido anterior (não mistura listas)", async () => {
    const api = installFakeApi(routes({
      "/api/v1/matches": (c) => (c.url.searchParams.get("data_level") === "EVENTS"
        ? json({ items: fakeMatches(900, 1, { data_level: "EVENTS" }) })
        : "hang"),
    }));
    render(<App />);
    fireEvent.change(screen.getByLabelText("Profundidade dos dados"), { target: { value: "EVENTS" } });
    await waitFor(() => expect(matchCards()).toHaveLength(1));
    expect(api.callsTo("/api/v1/matches")).toHaveLength(2);
  });

  it("TIL-REACT-106: partida escolhida que sai da lista é trocada com aviso", async () => {
    installFakeApi(routes({
      "/api/v1/matches": (c) => (c.url.searchParams.get("data_level") === "EVENTS"
        ? json({ items: fakeMatches(500, 2, { data_level: "EVENTS" }) })
        : json({ items: fakeMatches(1, 3) })),
    }));
    render(<App />);
    const select = await screen.findByLabelText("Partida para analisar") as HTMLSelectElement;
    fireEvent.change(select, { target: { value: "2" } });
    expect(select.value).toBe("2");
    fireEvent.change(screen.getByLabelText("Profundidade dos dados"), { target: { value: "EVENTS" } });
    await waitFor(() => expect((screen.getByLabelText("Partida para analisar") as HTMLSelectElement).value).toBe("500"));
    expect(screen.getByText(/saiu da lista com o filtro atual/)).toBeTruthy();
  });

  it("TIL-REACT-106: n_facts nulo aparece como 'não informado'", async () => {
    installFakeApi(routes({
      "/api/v1/ai/lab/ask": () => json({ markdown: "Resposta.", engine: "lab_brain:gols", n_facts: null, facts: [] }),
    }));
    render(<App />);
    await screen.findByLabelText("Partida para analisar");
    fireEvent.click(screen.getByRole("button", { name: "Quem mais criou chances?" }));
    await waitFor(() => expect(screen.getByText(/fatos lidos: não informado/)).toBeTruthy());
    expect(screen.queryByText(/0 fatos/)).toBeNull();
  });

  it("TIL-REACT-106: POST da IA não é duplicado enquanto um está em andamento", async () => {
    const api = installFakeApi(routes({ "/api/v1/ai/lab/ask": () => "hang" }));
    render(<App />);
    await screen.findByLabelText("Partida para analisar");
    const chip = screen.getByRole("button", { name: "Quem mais criou chances?" });
    fireEvent.click(chip);
    fireEvent.click(chip);
    fireEvent.click(screen.getByRole("button", { name: /relatório completo/i }));
    await act(async () => { await Promise.resolve(); });
    expect(api.callsTo("/api/v1/ai/lab/ask")).toHaveLength(1);
    expect(api.callsTo("/api/v1/matches/1/report")).toHaveLength(0);
  });

  it("TIL-REACT-107: crédito da fonte na partida e ficha do modelo com versão, status, entradas, saídas e TODAS as limitações", async () => {
    installFakeApi(routes({
      "/api/v1/matches": () => json({ items: fakeMatches(1, 1, { data_source: "wyscout", attribution: "Wyscout Public Dataset, CC BY 4.0" }) }),
    }));
    render(<App />);
    await waitFor(() => expect(screen.getByText("Wyscout Public Dataset, CC BY 4.0")).toBeTruthy());
    expect(screen.getByText(/Fonte: wyscout/)).toBeTruthy();
    await waitFor(() => expect(screen.getByText("Modelo de teste")).toBeTruthy());
    const card = screen.getByText("Modelo de teste").closest("article") as HTMLElement;
    expect(within(card).getByText("Experimental")).toBeTruthy();
    expect(card.textContent).toContain("versão v3");
    expect(card.textContent).toContain("Entradas: xG, distância");
    expect(card.textContent).toContain("Saídas: probabilidade");
    for (const l of MODELS.items[0].limitations) expect(within(card).getByText(l)).toBeTruthy();
  });
});
