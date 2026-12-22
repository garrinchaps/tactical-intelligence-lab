import { useCallback, useEffect, useRef, useState } from "react";
import { isAborted } from "./http";
import { checkHealth, healthLabel, nextPollDelay, type HealthState } from "./health";

/** Selo do topo: processo vivo × base pronta × fora do ar, com "tentar de novo" (TIL-REACT-104). */
export function HealthBadge({ onChange }: { onChange?: (h: HealthState) => void }) {
  const [health, setHealth] = useState<HealthState>({ state: "checking" });
  const failures = useRef(0);
  const timer = useRef<number | null>(null);
  const controller = useRef<AbortController | null>(null);
  const onChangeRef = useRef(onChange);
  onChangeRef.current = onChange;

  const run = useCallback(async () => {
    if (timer.current !== null) window.clearTimeout(timer.current);
    controller.current?.abort();
    const c = new AbortController();
    controller.current = c;
    setHealth({ state: "checking" });
    try {
      const h = await checkHealth(c.signal);
      if (c.signal.aborted) return;
      failures.current = h.state === "ready" ? 0 : failures.current + 1;
      setHealth(h);
      onChangeRef.current?.(h);
      timer.current = window.setTimeout(() => void run(), nextPollDelay(h, failures.current));
    } catch (err) {
      if (!isAborted(err)) throw err;
    }
  }, []);

  useEffect(() => {
    void run();
    return () => {
      controller.current?.abort();
      if (timer.current !== null) window.clearTimeout(timer.current);
    };
  }, [run]);

  const label = healthLabel(health);
  return (
    <div className={`status status-${label.tone}`}>
      <span role="status" aria-live="polite" title={label.long}>
        <i aria-hidden="true" />
        {label.short}
      </span>
      {health.state !== "ready" && health.state !== "checking" && (
        <>
          <small className="status-detail">{label.long}</small>
          <button type="button" className="retry" onClick={() => { failures.current = 0; void run(); }}>Tentar de novo</button>
        </>
      )}
    </div>
  );
}
