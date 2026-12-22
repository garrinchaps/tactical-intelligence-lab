import { useEffect, useRef, useState } from "react";
import { evaluateFuzzyPlayer, evaluateFuzzyPressure, type FuzzyPlayerResult, type FuzzyPressureResult } from "./api";
import { describeError, isAborted } from "./http";

/** Entradas FIXAS da demonstração — mostradas na tela antes de rodar (TIL-REACT-105). */
export const FUZZY_DEMO_INPUTS = {
  player: { defensiveIntensity: 75, passAccuracy: 85 },
  pressure: { possessionPct: 65, territorialEntries: 70, shots: 50, minute: 45 },
} as const;

/**
 * Demonstração fuzzy: NÃO roda no carregamento da página; só quando a pessoa pede.
 * Os valores são fixos e não vêm de nenhuma partida — a faixa DEMONSTRAÇÃO diz isso.
 */
export function FuzzyDemo() {
  const [player, setPlayer] = useState<FuzzyPlayerResult | null>(null);
  const [pressure, setPressure] = useState<FuzzyPressureResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const controller = useRef<AbortController | null>(null);
  useEffect(() => () => controller.current?.abort(), []);

  async function run() {
    if (busy) return;
    controller.current?.abort();
    const c = new AbortController();
    controller.current = c;
    setBusy(true);
    setError("");
    try {
      const { player: p, pressure: pr } = FUZZY_DEMO_INPUTS;
      const [a, b] = await Promise.all([
        evaluateFuzzyPlayer(p.defensiveIntensity, p.passAccuracy, { signal: c.signal }),
        evaluateFuzzyPressure(pr.possessionPct, pr.territorialEntries, pr.shots, pr.minute, { signal: c.signal }),
      ]);
      if (c.signal.aborted) return;
      setPlayer(a);
      setPressure(b);
    } catch (err) {
      if (!isAborted(err) && !c.signal.aborted) setError(describeError(err, "Demonstração fuzzy"));
    } finally {
      if (!c.signal.aborted) setBusy(false);
    }
  }

  const { player: p, pressure: pr } = FUZZY_DEMO_INPUTS;
  return (
    <section className="panel fuzzy-panel demo" aria-label="Demonstração fuzzy">
      <div className="demo-banner" role="note">DEMONSTRAÇÃO · entradas fixas, não vêm de nenhuma partida nem de nenhum jogador</div>
      <div className="panel-heading">
        <div><span className="eyebrow">EXPLICABILIDADE · DEMONSTRAÇÃO</span><h3>Cenários fuzzy ilustrativos</h3></div>
        <span className="count">Roda só quando você pede</span>
      </div>
      <p className="muted">Mostra como as regras fuzzy funcionam com valores escolhidos à mão. Não é a avaliação de um jogador nem a pressão de uma partida.</p>
      <button type="button" onClick={() => void run()} disabled={busy}>{busy ? "Calculando…" : "▶ Rodar o exemplo fixo"}</button>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="fuzzy-grid">
        <article className="fuzzy-card">
          <span className="eyebrow">EXEMPLO FIXO · RATING FUZZY</span>
          <strong>{player ? `Exemplo: ${player.score.toFixed(1)} / 100` : "–"}</strong>
          <p>Entradas ilustrativas: intensidade defensiva {p.defensiveIntensity}; precisão de passe {p.passAccuracy}.</p>
          <p>{player?.explanation ?? "Ainda não rodado."}</p>
          {player && <small>{player.activated_rules.length} regras ativadas</small>}
        </article>
        <article className="fuzzy-card">
          <span className="eyebrow">EXEMPLO FIXO · PRESSÃO TERRITORIAL</span>
          <strong>{pressure ? `Exemplo: ${pressure.pressure_index.toFixed(1)} / 100` : "–"}</strong>
          <p>Entradas ilustrativas: posse {pr.possessionPct}%; entradas territoriais {pr.territorialEntries}; finalizações {pr.shots}; minuto {pr.minute}.</p>
          <p>{pressure?.explanation ?? "Ainda não rodado."}</p>
          {pressure && <small>{Object.keys(pressure.rule_weights).length} pesos de regras</small>}
        </article>
      </div>
    </section>
  );
}
