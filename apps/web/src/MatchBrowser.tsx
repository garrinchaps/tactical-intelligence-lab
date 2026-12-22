import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { fetchMatchesPage, localMatchFilter, PAGE_SIZE, type Match, type MatchPage } from "./api";
import { ApiError, describeError, isAborted } from "./http";

const levels = [
  { value: "", label: "Todas as partidas" },
  { value: "EVENTS", label: "Com eventos" },
  { value: "BOXSCORE", label: "Com estatísticas" },
  { value: "RESULT", label: "Apenas placar" },
];

type Status = "loading" | "loading-more" | "ok" | "error";

/**
 * Catálogo de partidas com paginação (TIL-REACT-103) e estados distintos (TIL-REACT-106).
 * Usa next_cursor/has_more quando a API devolver; senão segue por offset. Texto: só confia no filtro
 * se a API confirmar; se ignorar, filtra apenas o que já foi carregado e avisa.
 */
export function MatchBrowser({ onItemsChange }: { onItemsChange?: (items: Match[]) => void }) {
  const [level, setLevel] = useState("");
  const [draft, setDraft] = useState("");
  const [q, setQ] = useState("");
  const [items, setItems] = useState<Match[]>([]);
  const [page, setPage] = useState<MatchPage | null>(null);
  const [status, setStatus] = useState<Status>("loading");
  const [error, setError] = useState<{ text: string; kind: ApiError["kind"] | null } | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const controller = useRef<AbortController | null>(null);
  const onItemsRef = useRef(onItemsChange);
  useEffect(() => { onItemsRef.current = onItemsChange; }, [onItemsChange]);

  // primeira página: refeita a cada troca de filtro; a anterior é cancelada
  useEffect(() => {
    controller.current?.abort();
    const c = new AbortController();
    controller.current = c;
    setStatus("loading");
    setError(null);
    setItems([]);
    setPage(null);
    fetchMatchesPage({ level, q, limit: PAGE_SIZE }, { signal: c.signal })
      .then((p) => {
        if (c.signal.aborted) return;
        setItems(p.items);
        setPage(p);
        setStatus("ok");
      })
      .catch((err: unknown) => {
        if (isAborted(err) || c.signal.aborted) return;
        setError({ text: describeError(err, "Partidas"), kind: err instanceof ApiError ? err.kind : null });
        setStatus("error");
      });
    return () => c.abort();
  }, [level, q, reloadKey]);

  const loadMore = useCallback(() => {
    if (!page || !page.hasMore || status !== "ok") return;
    const c = new AbortController();
    controller.current = c;
    setStatus("loading-more");
    setError(null);
    fetchMatchesPage({ level, q, limit: PAGE_SIZE, cursor: page.nextCursor, offset: items.length }, { signal: c.signal })
      .then((p) => {
        if (c.signal.aborted) return;
        setItems((prev) => {
          const seen = new Set(prev.map((m) => m.match_id));
          return [...prev, ...p.items.filter((m) => !seen.has(m.match_id))];
        });
        setPage(p);
        setStatus("ok");
      })
      .catch((err: unknown) => {
        if (isAborted(err) || c.signal.aborted) return;
        setError({ text: describeError(err, "Mais partidas"), kind: err instanceof ApiError ? err.kind : null });
        setStatus("ok"); // mantém o que já veio; o erro aparece embaixo com "tentar de novo"
      });
  }, [page, status, level, q, items.length]);

  const searchIgnored = page?.searchApplied === false;
  const shown = useMemo(() => (searchIgnored && q ? localMatchFilter(items, q) : items), [searchIgnored, q, items]);
  useEffect(() => { onItemsRef.current?.(shown); }, [shown]);

  const loading = status === "loading";
  return (
    <>
      <section className="toolbar" aria-label="Filtros de partidas">
        <label htmlFor="level">Profundidade dos dados</label>
        <select id="level" value={level} onChange={(event) => setLevel(event.target.value)}>
          {levels.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
        </select>
        <form className="search" role="search" onSubmit={(e) => { e.preventDefault(); setQ(draft.trim()); }}>
          <label htmlFor="match-search" className="sr-only">Buscar partida</label>
          <input id="match-search" value={draft} onChange={(e) => setDraft(e.target.value)} placeholder="Time, competição ou temporada" />
          <button type="submit">Buscar</button>
          {q && <button type="button" className="ghost" onClick={() => { setDraft(""); setQ(""); }}>Limpar</button>}
        </form>
      </section>
      <section className="panel" aria-busy={loading || status === "loading-more"}>
        <div className="panel-heading">
          <div><span className="eyebrow">RECENTES</span><h3>Partidas disponíveis</h3></div>
          <span className="count" data-testid="match-count">
            {loading ? "carregando…" : `${shown.length} na tela${page?.hasMore ? " · há mais" : ""}`}
          </span>
        </div>
        {searchIgnored && q && (
          <p className="notice" role="note">A API ainda não filtra por texto: a busca “{q}” vale só para as {items.length} partidas já carregadas. Carregue mais para procurar adiante.</p>
        )}
        {loading && <p className="muted" role="status" aria-live="polite">Carregando catálogo…</p>}
        {status === "error" && error && (
          <div className="error" role="alert">
            <p>{error.text}</p>
            <button type="button" className="retry" onClick={() => setReloadKey((k) => k + 1)}>Tentar de novo</button>
          </div>
        )}
        {!loading && status !== "error" && shown.length === 0 && (
          <p className="muted empty-state" role="status">
            {q ? `Nenhuma partida encontrada para “${q}” neste filtro.` : "Nenhuma partida encontrada para este filtro."}
          </p>
        )}
        {shown.length > 0 && (
          <div className="match-list">{shown.map((match) => <MatchRow key={match.match_id} match={match} />)}</div>
        )}
        {status !== "error" && error && (
          <div className="error" role="alert">
            <p>{error.text}</p>
            <button type="button" className="retry" onClick={loadMore}>Tentar de novo</button>
          </div>
        )}
        {page?.hasMore && !error && (
          <button type="button" className="load-more" onClick={loadMore} disabled={status === "loading-more"}>
            {status === "loading-more" ? "Carregando…" : "Carregar mais partidas"}
          </button>
        )}
        {page && !page.hasMore && items.length > 0 && <p className="muted end-of-list">Fim da lista para este filtro.</p>}
        {page?.hasMoreSource === "inferred" && page.hasMore && (
          <small className="muted">“Há mais” deduzido pelo tamanho da página: a última página pode vir vazia.</small>
        )}
      </section>
    </>
  );
}

function MatchRow({ match }: { match: Match }) {
  const header = [match.competition_name, match.season_name].filter(Boolean).join(" · ") || "Competição não informada";
  return (
    <article className="match">
      <div>
        <span className="competition">{header}{match.match_date ? ` · ${match.match_date}` : ""}</span>
        <strong>{match.home_team_name}</strong>
        <strong>{match.away_team_name}</strong>
        <small className="source">
          Fonte: {match.data_source ?? "não informada"}
          {match.attribution && <> · Crédito: <span className="attribution">{match.attribution}</span></>}
        </small>
      </div>
      <div className="score"><b>{match.home_score ?? "–"} : {match.away_score ?? "–"}</b><span>{match.data_level ?? "SEM NÍVEL"}</span></div>
    </article>
  );
}
