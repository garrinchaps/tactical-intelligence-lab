/**
 * Rodada 34: a escolha do usuário feita assim que a lista aparece era desfeita. O efeito que acerta a partida (LabPanels)
 * guarda o valor da renderização em que nasceu (nenhuma escolha) e só roda DEPOIS de a tela ser pintada; uma troca nesse
 * intervalo ficava na fila antes dele, e o "1" do efeito vencia o "2" do usuário. No CI aparecia como falha sorteada de
 * "partida escolhida que sai da lista" (expected '1' to be '2'). Aqui a ordem é forçada: o seletor é trocado no microtask
 * em que entra no DOM, sempre antes dos efeitos.
 */
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, expect, it } from "vitest";
import { LabAssistant } from "../LabPanels";
import { fakeMatches } from "./fakeApi";

const env = globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean };
let box: HTMLElement;
let root: Root;
let before: boolean | undefined;

beforeEach(() => {
  before = env.IS_REACT_ACT_ENVIRONMENT;
  env.IS_REACT_ACT_ENVIRONMENT = false;            // como no navegador: sem o act, que esvazia os efeitos na hora
  box = document.createElement("div");
  document.body.append(box);
  root = createRoot(box);
});
afterEach(() => {
  root.unmount();
  box.remove();
  env.IS_REACT_ACT_ENVIRONMENT = before;
});

const list = (first: number, n: number) => fakeMatches(first, n).map((m) => ({ ...m, attribution: null }));
const settle = () => new Promise((ok) => setTimeout(ok, 60));
const select = () => box.querySelector("select") as HTMLSelectElement;

function pick(value: string) {
  select().value = value;
  select().dispatchEvent(new Event("change", { bubbles: true }));
}

/** Roda `then` no microtask em que `ready` passa a valer no DOM (antes dos efeitos da mesma renderização). */
function onDom(ready: () => boolean, then: () => void): Promise<void> {
  return new Promise((ok) => {
    const o = new MutationObserver(() => {
      if (!ready()) return;
      o.disconnect();
      then();
      ok();
    });
    o.observe(box, { childList: true, subtree: true, characterData: true, attributes: true });
  });
}

it("TIL-REACT-106: a escolha feita assim que a lista aparece não é desfeita", async () => {
  const done = onDom(() => !!select(), () => pick("2"));
  root.render(<LabAssistant matches={list(1, 3)} />);
  await done;
  await settle();
  expect(select().value).toBe("2");
});

it("TIL-REACT-106: a escolha feita logo depois de o filtro mudar vale, sem aviso de que a partida saiu da lista", async () => {
  root.render(<LabAssistant matches={list(1, 3)} />);
  await settle();
  pick("2");
  await settle();
  const done = onDom(() => !!box.querySelector('option[value="501"]'), () => pick("501"));
  root.render(<LabAssistant matches={list(500, 2)} />);
  await done;
  await settle();
  expect(select().value).toBe("501");
  expect(box.textContent).not.toContain("saiu da lista");
});
