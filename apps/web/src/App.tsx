import { useEffect, useState } from "react";
import {
  evaluateFuzzyPlayer,
  evaluateFuzzyPressure,
  checkApiHealth,
  fetchMatches,
  fetchModels,
  type FuzzyPlayerResult,
  type FuzzyPressureResult,
  type Match,
  type ModelCard,
} from "./api";
import { GeneticPanel, LabAssistant } from "./LabPanels";

const levels = [
  { value: "", label: "Todas as partidas" },
  { value: "EVENTS", label: "Com eventos" },
  { value: "BOXSCORE", label: "Com estatísticas" },
  { value: "RESULT", label: "Apenas placar" },
];

export function App() {
  const [level, setLevel] = useState("");
  const [matches, setMatches] = useState<Match[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [apiStatus, setApiStatus] = useState<"checking" | "online" | "offline">("checking");
  const [models, setModels] = useState<ModelCard[]>([]);
  const [playerRating, setPlayerRating] = useState<FuzzyPlayerResult | null>(null);
  const [pressure, setPressure] = useState<FuzzyPressureResult | null>(null);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    fetchMatches(level)
      .then((items) => active && setMatches(items))
      .catch((reason: unknown) => active && setError(reason instanceof Error ? reason.message : "Erro inesperado."))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [level]);

  useEffect(() => {
    let active = true;
    const check = async () => {
      try {
        const healthy = await checkApiHealth();
        if (active) setApiStatus(healthy ? "online" : "offline");
      } catch {
        if (active) setApiStatus("offline");
      }
    };

    void check();
    const intervalId = window.setInterval(() => void check(), 30_000);
    return () => {
      active = false;
      window.clearInterval(intervalId);
    };
  }, []);

  useEffect(() => {
    fetchModels().then(setModels).catch(() => setModels([]));
  }, []);

  useEffect(() => {
    Promise.all([
      evaluateFuzzyPlayer(75, 85),
      evaluateFuzzyPressure(65, 70, 50, 45),
    ]).then(([player, matchPressure]) => {
      setPlayerRating(player);
      setPressure(matchPressure);
    }).catch(() => {
      setPlayerRating(null);
      setPressure(null);
    });
  }, []);

  return (
    <main className="shell">
      <header className="topbar">
        <div>
          <span className="eyebrow">INTELLIGENCE PLATFORM</span>
          <h1>Tactical Intelligence Lab</h1>
        </div>
        <span className={`status status-${apiStatus}`} role="status" aria-live="polite">
          <i aria-hidden="true" />
          {apiStatus === "online" ? "API online" : apiStatus === "offline" ? "API indisponível" : "Verificando API…"}
        </span>
      </header>
      <section className="hero">
        <div>
          <span className="eyebrow">MATCH CENTER</span>
          <h2>Leia o jogo com contexto.</h2>
          <p>Resultados, eventos e estatísticas em uma camada de inteligência preparada para scouting.</p>
        </div>
        <div className="hero-mark">TIL<span>01</span></div>
      </section>
      <section className="toolbar" aria-label="Filtros de partidas">
        <label htmlFor="level">Profundidade dos dados</label>
        <select id="level" value={level} onChange={(event) => setLevel(event.target.value)}>
          {levels.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
        </select>
      </section>
      <LabAssistant matches={matches} />
      <GeneticPanel />
      <section className="panel" aria-busy={loading}>
        <div className="panel-heading"><div><span className="eyebrow">RECENTES</span><h3>Partidas disponíveis</h3></div><span className="count">{matches.length} carregadas</span></div>
        {loading && <p className="muted" role="status" aria-live="polite">Carregando catálogo…</p>}
        {error && <p className="error" role="alert">{error} Verifique se a API está disponível.</p>}
        {!loading && !error && matches.length === 0 && <p className="muted empty-state" role="status">Nenhuma partida encontrada para este filtro.</p>}
        {!loading && !error && matches.length > 0 && <div className="match-list">{matches.map((match) => (
          <article className="match" key={match.match_id}>
            <div><span className="competition">{match.competition_name} · {match.season_name}</span><strong>{match.home_team_name}</strong><strong>{match.away_team_name}</strong></div>
            <div className="score"><b>{match.home_score ?? "–"} : {match.away_score ?? "–"}</b><span>{match.data_level ?? "SEM NÍVEL"}</span></div>
          </article>
        ))}</div>}
      </section>
      <section className="panel model-panel">
        <div className="panel-heading"><div><span className="eyebrow">AI LAB</span><h3>Modelos e limitações</h3></div><span className="count">{models.length} catalogados</span></div>
        <div className="model-grid">{models.map((model) => (
          <article className="model-card" key={model.id}>
            <span className="eyebrow">{model.pillar}</span>
            <h4>{model.name}</h4>
            <p>{model.task} · {model.status}</p>
            <small>Métricas: {model.metrics.join(", ")}</small>
            <small>Limitação: {model.limitations[0]}</small>
          </article>
        ))}</div>
      </section>
      <section className="panel fuzzy-panel">
        <div className="panel-heading">
          <div><span className="eyebrow">EXPLICABILIDADE · DEMONSTRAÇÃO</span><h3>Cenários fuzzy ilustrativos</h3></div>
          <span className="count">Entradas fixas · não vinculadas a uma partida</span>
        </div>
        <p className="muted">Estes resultados demonstram o funcionamento do modelo com parâmetros fixos. Não representam a avaliação de um jogador nem a pressão de uma partida selecionada.</p>
        <div className="fuzzy-grid">
          <article className="fuzzy-card">
            <span className="eyebrow">EXEMPLO FIXO · RATING FUZZY</span>
            <strong>{playerRating ? `Exemplo: ${playerRating.score.toFixed(1)} / 100` : "–"}</strong>
            <p>Entradas ilustrativas: intensidade defensiva 75; precisão de passe 85.</p>
            <p>{playerRating?.explanation ?? "Aguardando API…"}</p>
            <small>{playerRating?.activated_rules.length ?? 0} regras ativadas</small>
          </article>
          <article className="fuzzy-card">
            <span className="eyebrow">EXEMPLO FIXO · PRESSÃO TERRITORIAL</span>
            <strong>{pressure ? `Exemplo: ${pressure.pressure_index.toFixed(1)} / 100` : "–"}</strong>
            <p>Entradas ilustrativas: posse 65%; entradas territoriais 70; finalizações 50; minuto 45.</p>
            <p>{pressure?.explanation ?? "Aguardando API…"}</p>
            <small>{pressure ? `${Object.keys(pressure.rule_weights).length} pesos de regras` : ""}</small>
          </article>
        </div>
      </section>
      <footer>Dados servidos pelo Tactical Intelligence Data Hub · fontes e licenças preservadas por manifesto.</footer>
    </main>
  );
}
