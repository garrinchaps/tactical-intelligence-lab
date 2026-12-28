import { useEffect, useMemo, useRef, useState } from "react";
import { askLab, factsLabel, fetchReport, runGenetic, type GeneticResult, type LabAnswer, type LabReport, type Match } from "./api";
import { describeError, isAborted } from "./http";

/** Markdown mínimo da IA (negrito, títulos e listas) sem bibliotecas e sem HTML vindo da API. */
function Md({ text }: { text: string }) {
  const bold = (s: string, k: string) =>
    s.split(/(\*\*[^*]+\*\*)/g).map((part, i) =>
      part.startsWith("**") ? <strong key={`${k}-${i}`}>{part.slice(2, -2)}</strong> : <span key={`${k}-${i}`}>{part}</span>);
  return (
    <div className="md">
      {text.split("\n").filter((l) => l.trim()).map((l, i) =>
        l.startsWith("- ") ? <p className="md-li" key={i}>• {bold(l.slice(2), String(i))}</p>
          : l.startsWith("#") ? <h4 key={i}>{l.replace(/^#+\s*/, "")}</h4>
          : <p key={i}>{bold(l, String(i))}</p>)}
    </div>
  );
}

const EXAMPLES = ["Como explorar o adversário?", "Quem mais criou chances?", "Como o rival reagiu às inversões de jogo?"];

function matchLabel(m: Match): string {
  return `${m.match_date ?? "data não informada"} · ${m.home_team_name} ${m.home_score ?? "–"}×${m.away_score ?? "–"} ${m.away_team_name}`;
}

/**
 * A partida escolhida continua válida depois de trocar o filtro? Se saiu da lista, volta para a primeira
 * disponível e explica (TIL-REACT-106). Função pura para teste.
 */
export function reconcileMatch(selected: number | null, available: Match[]): { id: number | null; reset: Match | null } {
  if (available.length === 0) return { id: null, reset: null };
  if (selected === null) return { id: available[0].match_id, reset: null };
  if (available.some((m) => m.match_id === selected)) return { id: selected, reset: null };
  return { id: available[0].match_id, reset: available[0] };
}

export function LabAssistant({ matches }: { matches: Match[] }) {
  const analyzable = useMemo(() => matches.filter((m) => m.data_level === "EVENTS" || m.data_level === "BOXSCORE"), [matches]);
  const [matchId, setMatchIdState] = useState<number | null>(null);
  // A escolha mais recente, lida pelo efeito abaixo. O efeito roda depois da pintura e guarda o valor da renderização em
  // que nasceu: sem isto, uma troca feita nesse intervalo era desfeita pela 1ª partida da lista.
  const chosen = useRef<number | null>(null);
  const setMatchId = (id: number | null) => { chosen.current = id; setMatchIdState(id); };
  const [notice, setNotice] = useState("");
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState<LabAnswer | null>(null);
  const [report, setReport] = useState<LabReport | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const controller = useRef<AbortController | null>(null);
  useEffect(() => () => controller.current?.abort(), []);

  useEffect(() => {
    const now = chosen.current;
    const r = reconcileMatch(now, analyzable);
    if (r.id !== now) {
      if (now !== null && r.reset) {
        setNotice(`A partida escolhida saiu da lista com o filtro atual; voltei para ${matchLabel(r.reset)}.`);
        controller.current?.abort();
        setAnswer(null);
        setReport(null);
        setBusy(false);
      } else if (r.id === null && now !== null) {
        setNotice("A partida escolhida saiu da lista com o filtro atual.");
        setAnswer(null);
        setReport(null);
      }
      setMatchId(r.id);
    }
  }, [analyzable]);

  // enquanto o efeito acima não preencheu matchId, vale a 1ª partida analisável (clique cedo não se perde)
  const current = matchId ?? reconcileMatch(null, analyzable).id;

  async function call<T>(fn: (signal: AbortSignal) => Promise<T>, done: (v: T) => void, what: string) {
    if (busy || current === null) return;           // sem POST duplicado enquanto um está em andamento
    const c = new AbortController();
    controller.current = c;
    setBusy(true); setError("");
    try { const v = await fn(c.signal); if (!c.signal.aborted) done(v); }
    catch (e) { if (!isAborted(e) && !c.signal.aborted) setError(describeError(e, what)); }
    finally { if (controller.current === c) setBusy(false); }
  }
  function ask(q: string) {
    if (!q.trim() || current === null) return;
    setQuestion(q);
    void call((signal) => askLab(current, q, { signal }), setAnswer, "Pergunta");
  }
  function loadReport() {
    if (current === null) return;
    void call((signal) => fetchReport(current, { signal }), setReport, "Relatório");
  }

  return (
    <section className="panel lab-panel">
      <div className="panel-heading">
        <div><span className="eyebrow">IA DO LABORATÓRIO</span><h3>Pergunte sobre o jogo</h3></div>
        <span className="count">nossa IA · aprende com avaliações</span>
      </div>
      {notice && <p className="notice" role="status">{notice}</p>}
      {analyzable.length === 0 ? <p className="muted">Nenhuma partida com estatísticas ou eventos na lista carregada. Escolha "Com estatísticas" ou "Com eventos" no filtro acima.</p> : (
        <>
          <div className="lab-row">
            <label htmlFor="lab-match" className="sr-only">Partida para analisar</label>
            <select id="lab-match" value={current ?? ""} onChange={(e) => { controller.current?.abort(); setBusy(false); setMatchId(Number(e.target.value)); setNotice(""); setAnswer(null); setReport(null); }}>
              {analyzable.map((m) => <option key={m.match_id} value={m.match_id}>{matchLabel(m)}</option>)}
            </select>
            <button type="button" className="ghost" onClick={loadReport} disabled={busy}>📑 Relatório completo</button>
          </div>
          <form className="lab-row" onSubmit={(e) => { e.preventDefault(); ask(question); }}>
            <label htmlFor="lab-q" className="sr-only">Pergunta</label>
            <input id="lab-q" value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="Ex.: como explorar o adversário?" />
            <button type="submit" disabled={busy}>{busy ? "Analisando…" : "Perguntar"}</button>
          </form>
          <div className="chips">{EXAMPLES.map((q) => <button type="button" key={q} className="chip" disabled={busy} onClick={() => ask(q)}>{q}</button>)}</div>
          {error && <p className="error" role="alert">{error}</p>}
          {answer && <article className="lab-answer"><small>{answer.engine} · {factsLabel(answer.n_facts)}</small><Md text={answer.markdown} /></article>}
          {report && (
            <article className="lab-answer">
              <small>Relatório · {report.nivel} · {factsLabel(report.n_fatos)} · seletor {report.versao === null ? "versão não informada" : `v${String(report.versao).padStart(3, "0")}`}</small>
              <h4>🎯 Plano para {report.foco} x {report.rival}</h4>
              {report.plano.map((p, i) => <p className="md-li" key={i}>• {p}</p>)}
              <div className="report-grid">{report.secoes.map((s) => (
                <div key={s.titulo}><h4>{s.titulo}</h4>{s.linhas.map((l, i) => <Md key={i} text={l} />)}{s.leitura && <small>Leitura: {s.leitura}</small>}</div>
              ))}</div>
              {Object.entries(report.inversoes).map(([team, e]) => (
                <p key={team}>🔁 <strong>{team}</strong>: {e.total} inversões sofridas, {e.sem_reacao} sem ninguém na bola em 5 s{e.lado_mais_fragil ? `; lado mais frágil: ${e.lado_mais_fragil}` : ""}.</p>
              ))}
              {report.limites.length > 0 && <small>{report.limites.join(" ")}</small>}
            </article>
          )}
        </>
      )}
    </section>
  );
}

const SAMPLE = [
  ["Goleiro A", "GK", 70], ["Goleiro B", "GK", 58], ["Zagueiro A", "CB", 72], ["Zagueiro B", "CB", 68], ["Zagueiro C", "CB", 60],
  ["Lateral E", "LB", 66], ["Lateral D", "RB", 65], ["Volante", "DM", 70], ["Meia A", "CM", 71], ["Meia B", "CM", 64],
  ["Meia-atacante", "AM", 69], ["Ponta E", "LW", 73], ["Ponta D (driblador)", "RW", 66], ["Ponta D", "RW", 70],
  ["Centroavante (alto)", "ST", 68], ["Centroavante", "ST", 72],
].map(([nome, papel, nota]) => ({ nome, papel, nota, drible: nome === "Ponta D (driblador)" ? 0.95 : 0.4, aereo: String(nome).includes("alto") ? 0.95 : 0.4 }));

export const GENETIC_DEMO = { formation: "4-3-3", seed: 42, generations: 150 } as const;

export function GeneticPanel() {
  const [res, setRes] = useState<GeneticResult | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const controller = useRef<AbortController | null>(null);
  useEffect(() => () => controller.current?.abort(), []);
  async function run() {
    if (busy) return;                                  // não duplica o POST
    const c = new AbortController();
    controller.current = c;
    setBusy(true);
    setError("");
    try {
      const r = await runGenetic({ players: SAMPLE, ...GENETIC_DEMO, findings: [
        { titulo: "Lateral-esquerdo rival é muito driblado", lado: "esquerda", gravidade: 95 },
        { titulo: "Zagueiro baixo: rival (176 cm)", lado: null, gravidade: 85 }] }, { signal: c.signal });
      if (!c.signal.aborted) setRes(r);
    } catch (e) { if (!isAborted(e) && !c.signal.aborted) setError(describeError(e, "Simulação genética")); }
    finally { if (!c.signal.aborted) setBusy(false); }
  }
  return (
    <section className="panel demo" aria-label="Demonstração do algoritmo genético">
      <div className="demo-banner" role="note">DEMONSTRAÇÃO · elenco e fragilidades fictícios · não é recomendação de escalação</div>
      <div className="panel-heading">
        <div><span className="eyebrow">COMPUTAÇÃO EVOLUCIONÁRIA · DEMONSTRAÇÃO</span><h3>Simulação de escalação com elenco fictício</h3></div>
        <span className="count">Elenco e observações sintéticos</span>
      </div>
      <p className="muted">Demonstração isolada do algoritmo: jogadores, notas e fragilidades do adversário são fictícios e fixos. O resultado não representa um clube, elenco, Scout ou partida real e não deve ser usado como recomendação de escalação.</p>
      <p className="muted">Parâmetros: formação {GENETIC_DEMO.formation} · semente {GENETIC_DEMO.seed} · {GENETIC_DEMO.generations} gerações · {SAMPLE.length} jogadores fictícios · 2 fragilidades fictícias do rival.</p>
      <button type="button" onClick={() => void run()} disabled={busy}>{busy ? "Simulando…" : `🧬 Simular exemplo · ${GENETIC_DEMO.generations} gerações`}</button>
      {error && <p className="error" role="alert">{error}</p>}
      {res && (
        <div className="lab-answer">
          <p><strong>Resultado ilustrativo (dados fictícios) — aptidão:</strong> {res.aptidao} (melhor XI húngaro: {res.aptidao_base}, diferença {res.ganho >= 0 ? "+" : ""}{res.ganho})</p>
          <p className="muted">Comparação desigual por construção: o XI húngaro foi escolhido só por nota × encaixe (sem os bônus pelas fragilidades do rival), e o genético maximiza a aptidão completa (nota × encaixe + bônus). Que o genético ganhe nessa conta é esperado — não prova que a escalação dele é melhor em campo.</p>
          {res.so_nota_encaixe !== null && res.so_nota_encaixe_base !== null && (
            <p className="muted">Só nota × encaixe (a conta do húngaro): genético {res.so_nota_encaixe} · húngaro {res.so_nota_encaixe_base}.</p>
          )}
          {res.mudancas.map(([papel, de, para], i) => <p className="md-li" key={i}>• {papel}: sai {de}, entra <strong>{para}</strong></p>)}
          <div className="ga-grid">{res.xi.map((s) => (
            <div key={s.vaga} className="ga-slot"><small>{s.papel_pt}</small><strong>{s.jogador}</strong><small>encaixe {s.encaixe ?? "—"} · bônus {s.bonus ?? "—"}</small></div>
          ))}</div>
        </div>
      )}
    </section>
  );
}
