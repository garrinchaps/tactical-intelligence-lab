/**
 * Validadores pequenos, escritos à mão, para as respostas JSON da API (TIL-REACT-106).
 *
 * Regra da casa: campo ausente NÃO vira zero. Campo opcional ausente vira `null`/`undefined` e a tela diz
 * "não informado". Campo obrigatório com tipo errado lança ContractError com o caminho (ex.: items[3].home_score).
 */
export class ContractError extends Error {
  readonly path: string;
  constructor(path: string, expected: string) {
    super(`Campo ${path}: esperado ${expected}.`);
    this.name = "ContractError";
    this.path = path;
  }
}

type Obj = Record<string, unknown>;

export function obj(v: unknown, path: string): Obj {
  if (v === null || typeof v !== "object" || Array.isArray(v)) throw new ContractError(path, "objeto");
  return v as Obj;
}

export function str(o: Obj, key: string, path: string): string {
  const v = o[key];
  if (typeof v !== "string") throw new ContractError(`${path}.${key}`, "texto");
  return v;
}

export function optStr(o: Obj, key: string, path: string): string | null {
  const v = o[key];
  if (v === undefined || v === null) return null;
  if (typeof v !== "string") throw new ContractError(`${path}.${key}`, "texto ou nulo");
  return v;
}

export function num(o: Obj, key: string, path: string): number {
  const v = o[key];
  if (typeof v !== "number" || !Number.isFinite(v)) throw new ContractError(`${path}.${key}`, "número");
  return v;
}

/** Número que pode faltar: ausente/nulo = null (nunca 0). */
export function optNum(o: Obj, key: string, path: string): number | null {
  const v = o[key];
  if (v === undefined || v === null) return null;
  if (typeof v !== "number" || !Number.isFinite(v)) throw new ContractError(`${path}.${key}`, "número ou nulo");
  return v;
}

export function bool(o: Obj, key: string, path: string): boolean {
  const v = o[key];
  if (typeof v !== "boolean") throw new ContractError(`${path}.${key}`, "verdadeiro/falso");
  return v;
}

export function arr(o: Obj, key: string, path: string): unknown[] {
  const v = o[key];
  if (!Array.isArray(v)) throw new ContractError(`${path}.${key}`, "lista");
  return v;
}

export function strArr(o: Obj, key: string, path: string): string[] {
  return arr(o, key, path).map((x, i) => {
    if (typeof x !== "string") throw new ContractError(`${path}.${key}[${i}]`, "texto");
    return x;
  });
}

/** Lista de textos opcional: ausente = lista vazia + marcador de "não informado" fica com o chamador. */
export function optStrArr(o: Obj, key: string, path: string): string[] | null {
  if (o[key] === undefined || o[key] === null) return null;
  return strArr(o, key, path);
}

export function idNum(o: Obj, key: string, path: string): number {
  const v = num(o, key, path);
  if (!Number.isInteger(v)) throw new ContractError(`${path}.${key}`, "número inteiro");
  return v;
}
