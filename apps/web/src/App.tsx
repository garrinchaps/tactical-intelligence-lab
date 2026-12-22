import { useState } from "react";
import type { Match } from "./api";
import { FuzzyDemo } from "./FuzzyDemo";
import { HealthBadge } from "./HealthBadge";
import { GeneticPanel, LabAssistant } from "./LabPanels";
import { MatchBrowser } from "./MatchBrowser";
import { ModelCatalog } from "./ModelCatalog";

export function App() {
  const [matches, setMatches] = useState<Match[]>([]);

  return (
    <main className="shell">
      <header className="topbar">
        <div>
          <span className="eyebrow">INTELLIGENCE PLATFORM</span>
          <h1>Tactical Intelligence Lab</h1>
        </div>
        <HealthBadge />
      </header>
      <section className="hero">
        <div>
          <span className="eyebrow">MATCH CENTER</span>
          <h2>Leia o jogo com contexto.</h2>
          <p>Resultados, eventos e estatísticas em uma camada de inteligência preparada para scouting.</p>
        </div>
        <div className="hero-mark">TIL<span>01</span></div>
      </section>
      <MatchBrowser onItemsChange={setMatches} />
      <LabAssistant matches={matches} />
      <GeneticPanel />
      <ModelCatalog />
      <FuzzyDemo />
      <footer>Dados servidos pelo Tactical Intelligence Data Hub · fontes e licenças preservadas por manifesto.</footer>
    </main>
  );
}
