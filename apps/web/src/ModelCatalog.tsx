import { useEffect, useState } from "react";
import { fetchModels, modelStatusLabel, type ModelCard } from "./api";
import { describeError, isAborted } from "./http";

function List({ label, items }: { label: string; items: string[] | null }) {
  if (items === null) return <small><b>{label}:</b> não informado</small>;
  if (items.length === 0) return <small><b>{label}:</b> nenhuma declarada</small>;
  return <small><b>{label}:</b> {items.join(", ")}</small>;
}

/** Fichas dos modelos com versão, status, entradas, saídas, métricas e TODAS as limitações (TIL-REACT-107). */
export function ModelCatalog() {
  const [models, setModels] = useState<ModelCard[] | null>(null);
  const [error, setError] = useState("");
  const [reload, setReload] = useState(0);

  useEffect(() => {
    const c = new AbortController();
    setModels(null);
    setError("");
    fetchModels({ signal: c.signal })
      .then((m) => !c.signal.aborted && setModels(m))
      .catch((err: unknown) => { if (!isAborted(err) && !c.signal.aborted) setError(describeError(err, "Catálogo de modelos")); });
    return () => c.abort();
  }, [reload]);

  const count = error ? "catálogo indisponível" : models === null ? "carregando…" : `${models.length} catalogados`;
  return (
    <section className="panel model-panel" aria-busy={models === null && !error}>
      <div className="panel-heading"><div><span className="eyebrow">AI LAB</span><h3>Modelos e limitações</h3></div><span className="count" data-testid="model-count">{count}</span></div>
      {error && (
        <div className="error" role="alert"><p>{error}</p><button type="button" className="retry" onClick={() => setReload((k) => k + 1)}>Tentar de novo</button></div>
      )}
      {models !== null && models.length === 0 && <p className="muted empty-state">A API respondeu com o catálogo vazio.</p>}
      {models !== null && models.length > 0 && (
        <div className="model-grid">{models.map((model) => (
          <article className="model-card" key={model.id}>
            <span className="eyebrow">{model.pillar}</span>
            <h4>{model.name}</h4>
            <p>{model.task}</p>
            <p><span className="badge">{modelStatusLabel(model.status)}</span> · versão {model.version && model.version !== "unversioned" ? model.version : "sem versão registrada"}</p>
            {model.implementation && <small><b>Código:</b> {model.implementation}</small>}
            <List label="Entradas" items={model.inputs} />
            <List label="Saídas" items={model.outputs} />
            <List label="Métricas" items={model.metrics} />
            {model.limitations === null ? <small><b>Limitações:</b> não informado</small> : (
              <details className="limitations">
                <summary>{model.limitations.length} {model.limitations.length === 1 ? "limitação" : "limitações"}</summary>
                <ul>{model.limitations.map((l, i) => <li key={i}>{l}</li>)}</ul>
              </details>
            )}
          </article>
        ))}</div>
      )}
    </section>
  );
}
