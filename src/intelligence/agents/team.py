"""Etapas de conferência: oito ETAPAS determinísticas em Python, executadas em sequência no mesmo processo.

Rodada 34 (L1): até a rodada 31 isto se chamava "equipe de agentes". O nome sugeria várias IAs independentes
conversando — não é o que acontece. Cada etapa é uma classe Python com regras fixas, sem modelo de linguagem, que lê
o quadro comum (`bus.Board`), escreve o seu resultado e pode BARRAR um nome. A ordem, os vetos e o resultado são os
mesmos de antes; só o nome mudou e cada etapa passou a ter contrato (entrada, saída, quando reprova) e tempo medido.

Fluxo de um pedido de contratação ("qual lateral-direito o Cruzeiro deveria contratar?"):

1. **Coordenador** entende o pedido (`query.parse`) e distribui as tarefas;
2. **Elenco** faz o raio-X (`recruitment.squad_intel.xray`): situação A/B/C/D da posição, quem fica, quem sai, o alvo;
3. **Mercado** lê finanças do clube (registro + verba estimada), contratos e notas com status de confiabilidade;
4. **Scout** varre o mercado por faixa (`recruitment.opportunities.scan`), sempre contra o que o clube já tem;
5. **Tático** confere se o candidato traz a característica que falta na posição (dimensões medidas por percentil);
6. **Desempenho** compara cada candidato com o titular (ganho, características em que é melhor, minutos);
7. **Fiscalizador** confere a BASE de cada nome: nota medida, amostra, idade, dado desatualizado, nota não conferida;
8. **Auditor** procura CONTRADIÇÕES (pior que o titular numa faixa de titular, acima do preço, rival, idade);
9. **Coordenador** junta, mostra as divergências e o que foi barrado, e entrega a resposta com as lacunas.

Os critérios de cada etapa estão no código (constantes no topo de cada classe) e o registro completo vai para
data/learning/agent_traces.jsonl com a impressão digital do pedido (mesmo pedido + mesma base = mesma resposta).
"""

from __future__ import annotations

import datetime as _dt
import time as _time
from typing import Any, Dict, List, Optional

import pandas as pd

from src.intelligence.agents import query as Q
from src.intelligence.agents.bus import Board, save_trace
from src.recruitment import market_intel as MI
from src.recruitment import opportunities as OP
from src.recruitment import squad_intel as SI
from src.scout import roles as R

def contract_text(months) -> str:
    """Meses de contrato pelo cadastro; data já vencida não vira "-1 meses" (o cadastro pode estar atrasado)."""
    if months is None or pd.isna(months):
        return ""
    if months <= 0:
        return " · contrato: vencido no cadastro (confira se renovou)"
    return f" · contrato: {months:.0f} meses"


AGENTS = {
    "Coordenador": "recebe o pedido, distribui as tarefas, junta e entrega a conclusão com as divergências",
    "Elenco": "raio-X por posição: quem fica, quem sai, profundidade, situação A/B/C/D e o alvo do reforço",
    "Mercado": "finanças do clube, verba da janela, contratos e notas de mercado com status de confiabilidade",
    "Scout": "procura no mercado inteiro, por faixa (sem custo, barato, jovem, pronto, alto nível)",
    "Tático": "confere se o nome traz a característica que falta na posição (percentil contra a mesma posição)",
    "Desempenho": "compara cada candidato com o titular atual: ganho e em quais características é melhor",
    "Fiscalizador": "confere a base de cada informação: nota medida, amostra, idade, dado velho, fonte não conferida",
    "Auditor": "procura contradições entre o que foi pedido, o que as etapas anteriores disseram e o que os números mostram",
}
# Rodada 34 (L1): contrato de cada etapa — o que lê, o que escreve e quando reprova um nome.
STEPS = {
    "Coordenador": {"entrada": "pergunta do usuário + lista de clubes", "saida": "pedido estruturado e resposta final",
                    "reprova": "não reprova nomes; para se não achar o clube ou o elenco"},
    "Elenco": {"entrada": "elenco do clube (Scout) + apelidos", "saida": "raio-X por posição (A/B/C/D) e alvo",
               "reprova": "interrompe a sequência se não houver elenco"},
    "Mercado": {"entrada": "notas de mercado + verba do clube", "saida": "finanças (rótulo, teto) e notas por jogador",
                "reprova": "não reprova; marca notas não conferidas"},
    "Scout": {"entrada": "mercado inteiro + raio-X + finanças", "saida": "candidatos por faixa e lista de não sugeridos",
              "reprova": "fora da faixa, rival/ídolo, posição, idade, preço, nível"},
    "Tático": {"entrada": "candidatos + perfil da posição", "saida": "características que o candidato traz",
               "reprova": "não reprova; registra divergência"},
    "Desempenho": {"entrada": "candidatos + titular atual", "saida": "ganho sobre o titular e onde é melhor",
                   "reprova": "não reprova; registra divergência"},
    "Fiscalizador": {"entrada": "candidatos", "saida": "vetos por base fraca",
                     "reprova": "sem nota medida, amostra pequena, dado velho, nota só informada"},
    "Auditor": {"entrada": "candidatos + pedido + mensagens anteriores", "saida": "vetos por contradição",
                "reprova": "pior que o titular em faixa de titular, acima do preço, rival, idade"},
}
BAND_ORDER = {"A": ["pronto", "gratis", "barato", "alto", "jovem"], "B": ["pronto", "gratis", "barato", "jovem", "alto"],
              "C": ["alto", "gratis", "jovem", "barato", "pronto"], "D": ["alto", "gratis", "jovem", "barato", "pronto"]}


def _money(v) -> str:
    return "—" if v is None or pd.isna(v) else f"€ {float(v) / 1e6:.1f} mi"


class Elenco:
    name = "Elenco"

    def run(self, b: Board, provider) -> None:
        club = b.pedido["clube"]
        roster, aliases, used = provider.roster(club)
        b.facts["aliases"] = aliases
        x = SI.xray(roster, provider.universe(), provider.notes(), provider.evaluations(), club=club,
                    club_aliases=aliases, used_roles=used)
        b.facts["xray"] = x
        if not x["grupos"]:
            b.post(self.name, "Coordenador", "alerta", "sem elenco identificado do clube — não dá para diagnosticar",
                   evidencia="escalações/elenco inscrito ausentes na base")
            return
        pos = b.pedido.get("posicao")
        g = next((g for g in x["grupos"] if g["chave"] == pos), None) if pos else None
        if pos and g is None:
            g = SI.classify(pos, SI.GROUP_LABEL.get(pos, pos), [], [], x.get("referencia"),
                            next((k[4] for k in SI.GROUPS if k[0] == pos), []))
            g["porques"].insert(0, "o time não escala essa posição hoje (nenhum jogador dela no elenco)")
        b.facts["grupo"] = g
        if g:
            b.post(self.name, "Coordenador", "resultado", f"{g['rotulo']}: {g['situacao_rotulo']}",
                   dados={"ficam": g["ficam"], "prontos": g["prontos"], "saem": g["saem"], "jovens": g["jovens"]},
                   evidencia="; ".join(g["porques"][:3]),
                   confianca=.8 if x.get("referencia") is not None else .5)
        else:
            ab = [g for g in x["grupos"] if g["situacao"] in ("A", "B")]
            b.post(self.name, "Coordenador", "resultado",
                   f"{len(ab)} posição(ões) com necessidade real (A/B) de {len(x['grupos'])}",
                   evidencia="; ".join(f"{g['rotulo']} {g['situacao']}" for g in x["grupos"]))


class Mercado:
    name = "Mercado"

    def run(self, b: Board, provider) -> None:
        club = b.pedido["clube"]
        roster, _, _ = provider.roster(club)
        fin = MI.club_finance(club, provider.buyer(club, roster), provider.notes())
        pm = b.pedido.get("preco_max_eur")
        if pm:
            fin = {**fin, "teto_eur": min(pm, fin["teto_eur"]) if fin.get("teto_eur") else pm,
                   "tipica_eur": min(pm, fin["tipica_eur"]) if fin.get("tipica_eur") else pm}
        b.facts["financas"] = fin
        b.post(self.name, "Scout", "resultado",
               f"finanças {fin['rotulo']} — teto da janela {_money(fin.get('teto_eur'))} ({fin['explica']})",
               evidencia=(fin["fonte_verba"] + ("; " + "; ".join(fin["motivos"]) if fin["motivos"] else "")),
               confianca=.6 if fin.get("verba_base_eur") else .3)
        notes = [n for n in provider.notes() if MI._club_match(n.get("clube"), club)]
        if notes:
            b.post(self.name, "Coordenador", "resultado", f"{len(notes)} nota(s) de mercado do clube no registro",
                   evidencia="; ".join(f"{n.get('nome') or club}: {MI.PLAYER_KINDS.get(n['tipo']) or MI.CLUB_KINDS.get(n['tipo'])}"
                                      f" ({n['status_rotulo']})" for n in notes[:6]))


class Scout:
    name = "Scout"

    def run(self, b: Board, provider) -> None:
        groups = [b.facts["grupo"]] if b.facts.get("grupo") else [
            g for g in (b.facts.get("xray") or {}).get("grupos", []) if g["situacao"] in ("A", "B")][:4]
        res = []
        for g in groups:
            r = OP.scan(provider.universe(), g, b.pedido["clube"], b.facts["financas"], provider.notes(),
                        club_aliases=b.facts.get("aliases"), nossos=provider.not_ours(b.pedido["clube"]), age_max=b.pedido.get("idade_max"),
                        price_max=b.pedido.get("preco_max_eur"), per_band=(10 if b.pedido.get("min_caracteristicas") else 4) if b.facts.get("grupo") else 2)
            res.append(r)
            n = sum(len(v) for v in r["faixas"].values())
            b.post(self.name, "Desempenho", "resultado", f"{g['rotulo']}: {n} candidato(s) em "
                   f"{sum(1 for v in r['faixas'].values() if v)} faixa(s); {len(r['fora'])} fora da lista",
                   evidencia="alvo: " + (g["alvo"].get("texto") or ""))
        b.facts["varredura"] = res


class Tatico:
    name = "Tático"
    FILLS_PCT = 60

    def run(self, b: Board, provider) -> None:
        for r in b.facts.get("varredura", []):
            g = next((g for g in (b.facts.get("xray") or {}).get("grupos", []) if g["chave"] == r["chave"]),
                     b.facts.get("grupo"))
            missing = (g or {}).get("faltando") or []
            if not missing:
                measured = sum(1 for p in (g or {}).get("jogadores", []) if p.get("dimensoes"))
                b.post(self.name, "Coordenador", "ok", f"{r['posicao']}: nenhuma característica-chave ausente"
                       if measured else f"{r['posicao']}: o elenco não tem números por 90 para medir características",
                       evidencia=f"{measured} atleta(s) da posição com números medidos")
                continue
            for band in r["faixas"].values():
                for c in band:
                    if not c["preenche"]:
                        c.setdefault("alertas", []).append("não traz o que falta na posição ("
                                                          + ", ".join(R.DIMS[d][0].lower() for d in missing) + ")")
            b.post(self.name, "Coordenador", "resultado", f"{r['posicao']}: a posição pede "
                   + ", ".join(R.DIMS[d][0].lower() for d in missing),
                   evidencia=f"nenhum atleta atual acima de P{SI.MISSING_TRAIT_PCT:.0f} da mesma posição")


class Desempenho:
    name = "Desempenho"

    def run(self, b: Board, provider) -> None:
        want = b.pedido.get("min_caracteristicas")
        kind = b.pedido.get("tipo_caracteristica")
        dims_kind = Q.DEFENSIVE if kind == "defensiva" else Q.OFFENSIVE if kind == "ofensiva" else None
        for r in b.facts.get("varredura", []):
            g = next((g for g in (b.facts.get("xray") or {}).get("grupos", []) if g["chave"] == r["chave"]),
                     b.facts.get("grupo")) or {}
            cur = SI.current_profile(g.get("jogadores", []))
            for band in r["faixas"].values():
                for c in band:
                    if dims_kind:
                        comparable = [d for d in dims_kind if d in c.get("dimensoes", {}) and d in cur]
                        c["melhor_em"] = [d for d in comparable if c["dimensoes"][d] >= cur[d] + OP.DIM_BEAT]
                        if want and len(comparable) < want:
                            c.setdefault("vetos", []).append(
                                f"não dá para comprovar 'melhor em {want} característica(s) {kind}(s)': só "
                                f"{len(comparable)} comparável(is) com números dos dois lados")
                            continue
                    if want and dims_kind is not None and len(c.get("melhor_em", [])) < want:
                        c.setdefault("vetos", []).append(
                            f"melhor que os atuais em só {len(c.get('melhor_em', []))} característica(s) {kind}(s) "
                            f"(pedido: {want})")
            gains = [c["ganho"] for band in r["faixas"].values() for c in band if c.get("ganho") is not None]
            if gains:
                b.post(self.name, "Auditor", "resultado", f"{r['posicao']}: ganho sobre o titular de "
                       f"{int(round(min(gains))):+d} a {int(round(max(gains))):+d} pontos", evidencia="qualidade do Scout (0–100)")


def _bar(b: Board, step: str, c: Dict[str, Any], why: str, rule: str) -> None:
    """Barra ESTE candidato. Rodada 34: a marca fica nele, não no nome — o homônimo sem problema continua na lista.
    `rule` é a etapa em código (as mesmas de `scout.trace`), para a comparação dos motores não ler o texto."""
    c["barrado"] = rule
    twin = any(str(o.get("nome")) == str(c["nome"]) and o.get("pid") != c.get("pid")
               for r in b.facts.get("varredura", []) for v in r["faixas"].values() for o in v)
    b.veto(step, str(c["nome"]), why + (f" (o do {c.get('clube') or 'clube não informado'})" if twin else ""))


def shown_order(r: Dict[str, Any], g: Dict[str, Any], p: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Os candidatos que passaram pelas etapas, na ordem em que a resposta os mostra: faixas na ordem que a situação da
    posição (e o pedido) manda, e dentro da faixa a ordem da varredura."""
    order = BAND_ORDER.get(g.get("situacao", "B"), BAND_ORDER["B"])
    if (g.get("alvo") or {}).get("jovem_prioridade"):
        order = ["jovem"] + [o for o in order if o != "jovem"]
    if p.get("gratis"):
        order = ["gratis"] + [o for o in order if o != "gratis"]
    if p.get("potencial"):
        order = ["jovem"] + [o for o in order if o != "jovem"]
    line = [c for band in order for c in r["faixas"].get(band, []) if not c.get("barrado")]
    if order[0] == "jovem":                              # rodada 34: pediu jovem → o que já é nível de titular vem antes dos por desenvolver
        line.sort(key=lambda c: not c.get("jovem_pronto"))
    return line


class Fiscalizador:
    name = "Fiscalizador"
    MIN_MINUTES = OP.MIN_SAMPLE
    MIN_CONF = 40

    def run(self, b: Board, provider) -> None:
        seen = set()
        n_ok = 0
        for r in b.facts.get("varredura", []):
            for band in r["faixas"].values():
                for c in band:
                    who = str(c["nome"])
                    key = c.get("pid") or who
                    if key in seen:
                        _bar(b, self.name, c, "mesmo atleta em duas listas (duplicado)", "mesma_pessoa")
                        continue
                    seen.add(key)
                    if c.get("qualidade") is None:
                        _bar(b, self.name, c, "sem nota medida: não dá para dizer que melhora o elenco", "sem_nota")
                        continue
                    mins = c.get("minutos_12m")
                    if mins is None or mins < self.MIN_MINUTES:
                        base = "minutos do ano desconhecidos" if mins is None else f"amostra pequena ({int(mins)} min no ano)"
                        if b.pedido.get("realista") or c.get("faixa") in ("pronto", "alto"):
                            _bar(b, self.name, c, base, "amostra")
                            continue
                        c.setdefault("alertas", []).append(base)
                    if c.get("idade") is None:
                        c.setdefault("alertas", []).append("idade desconhecida em todas as fontes")
                        if b.pedido.get("idade_max"):
                            _bar(b, self.name, c, "idade desconhecida e o pedido tem limite de idade", "idade_desconhecida")
                            continue
                    if c.get("confianca") is not None and c["confianca"] < self.MIN_CONF:
                        c.setdefault("alertas", []).append(f"nota de baixa confiança ({c['confianca']:.0f}%)")
                    if c.get("meses_contrato") is not None and c["meses_contrato"] <= 0:
                        c.setdefault("alertas", []).append("contrato vencido no cadastro — pode ter renovado "
                                                           "(cadastro desatualizado)")
                    for w in c.get("porque", []):
                        if "informado por você" in w or "rumor" in w:
                            c.setdefault("alertas", []).append("parte do porquê vem de nota NÃO conferida em fonte")
                            break
                    n_ok += 1
        b.post(self.name, "Coordenador", "ok", f"{n_ok} nome(s) com base suficiente; {len(b.vetos)} barrado(s)",
               evidencia=f"regras: nota medida, {self.MIN_MINUTES}+ min, idade, confiança ≥ {self.MIN_CONF}%")


class Auditor:
    name = "Auditor"

    def run(self, b: Board, provider) -> None:
        fin = b.facts.get("financas") or {}
        n = 0
        for r in b.facts.get("varredura", []):
            for band, lst in r["faixas"].items():
                for c in lst:
                    who = str(c["nome"])
                    if c.get("barrado"):
                        continue
                    for v in c.get("vetos", []):
                        _bar(b, "Desempenho", c, v, "caracteristicas")
                    if c.get("barrado"):
                        continue
                    if band in ("pronto", "alto") and c.get("ganho") is not None and c["ganho"] < 0:
                        _bar(b, self.name, c, f"faixa de titular mas pior que o titular ({int(round(c['ganho'])):+d})", "nivel")
                        continue
                    pm = b.pedido.get("preco_max_eur")
                    if pm and band != "gratis" and c.get("valor_mercado_eur") and c["valor_mercado_eur"] > pm:
                        _bar(b, self.name, c, f"valor {_money(c['valor_mercado_eur'])} acima do pedido ({_money(pm)})", "preco")
                        continue
                    amax = b.pedido.get("idade_max")
                    if amax and c.get("idade") is not None and c["idade"] > amax:
                        _bar(b, self.name, c, f"{c['idade']:.0f} anos, acima do limite pedido ({amax:.0f})", "idade")
                        continue
                    amin = b.pedido.get("idade_min")      # r34: "mais de X anos" era lido e ignorado
                    if amin and c.get("idade") is not None and c["idade"] < amin:
                        _bar(b, self.name, c, f"{c['idade']:.0f} anos, abaixo do mínimo pedido ({amin:.0f})", "idade")
                        continue
                    if fin.get("nivel") == "restrita" and band not in ("gratis", "barato", "jovem"):
                        _bar(b, self.name, c, "finanças restritas: só sem custo, barato ou jovem barato", "preco")
                        continue
                    if r.get("situacao") == "D" and band != "alto":
                        c.setdefault("alertas", []).append("a posição não precisa de reforço (situação D)")
                    if c.get("friccao") and c["friccao"] >= .45:
                        b.post(self.name, "Coordenador", "divergencia",
                               f"{who}: o Scout gosta do nome, mas a rivalidade pesa (fricção {c['friccao']:.2f})",
                               evidencia="tabela editorial de rivalidades — índice, não probabilidade")
                    if band == "pronto" and c.get("ganho") is None:
                        # r34: ganho desconhecido derrubava o Auditor inteiro (TypeError) e os vetos dele sumiam
                        b.post(self.name, "Coordenador", "divergencia",
                               f"{who}: entra como titular, mas o ganho sobre o atual não pôde ser medido",
                               evidencia="falta nota de um dos lados — não dá para dizer se é melhor")
                    elif band == "pronto" and c["ganho"] < 2:
                        b.post(self.name, "Coordenador", "divergencia",
                               f"{who}: entra como titular, mas o ganho sobre o atual é pequeno ({int(round(c['ganho'])):+d})",
                               evidencia="empate prático: a escolha depende de outros fatores (preço, idade, perfil)")
                    n += 1
        b.post(self.name, "Coordenador", "ok", f"{n} nome(s) sem contradição", evidencia="faixa × ganho, preço, "
               "idade, finanças, rivalidade, posição sem necessidade")


class Coordenador:
    name = "Coordenador"

    def __init__(self):
        self.team = [Elenco(), Mercado(), Scout(), Tatico(), Desempenho(), Fiscalizador(), Auditor()]

    def run(self, question: str, provider, pedido: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        p = pedido or Q.parse(question, provider.clubs())
        b = Board(p)
        if not p.get("clube"):
            b.post(self.name, "usuário", "alerta", "não identifiquei o clube na pergunta")
            return {"texto": "Não identifiquei o **clube**. Cite o nome, por exemplo: “Quais laterais-direitos o "
                             "Cruzeiro deveria contratar?”", "pedido": p, "trace": b.trace(), "recomendados": [],
                    "board": b}
        b.post(self.name, "equipe", "tarefa", "pedido entendido: " + ", ".join(
            f"{k}={v}" for k, v in p.items() if v not in (None, False, "") and k not in ("texto",)))
        steps: List[Dict[str, Any]] = []
        for agent in self.team:
            b.post(self.name, agent.name, "tarefa", AGENTS[agent.name])
            n_msg, n_veto, t0, failed = len(b.messages), sum(len(v) for v in b.vetos.values()), _time.perf_counter(), None
            try:
                agent.run(b, provider)
            except Exception as exc:                     # uma etapa que falha não derruba a resposta
                failed = type(exc).__name__              # só o tipo do erro: nada de dado no registro
                b.post(agent.name, self.name, "alerta", f"falhou ({failed}) — a resposta sai sem esta etapa")
                b.alertas.append(f"{agent.name} falhou: {failed}")
            steps.append({"etapa": agent.name, "ms": round(1000 * (_time.perf_counter() - t0), 1),
                          "mensagens": len(b.messages) - n_msg,
                          "vetos": sum(len(v) for v in b.vetos.values()) - n_veto, "falhou": failed,
                          **STEPS.get(agent.name, {})})
            if agent.name == "Elenco" and not (b.facts.get("xray") or {}).get("grupos"):
                break
        out = self.compose(b)
        try:
            out["notas"] = list(provider.notes() or [])       # o "por que não?" usa as MESMAS notas da equipe
        except Exception:                                # noqa: BLE001
            out["notas"] = []
        b.post(self.name, "usuário", "conclusao", f"{len(out['recomendados'])} recomendação(ões)")
        out["impressao"] = save_trace(b)
        out["trace"] = {**b.trace(), "etapas": steps}
        out["etapas"] = steps
        out["board"] = b
        return out

    # ───────────────────────── resposta ─────────────────────────
    def compose(self, b: Board) -> Dict[str, Any]:
        p, x, fin = b.pedido, b.facts.get("xray") or {}, b.facts.get("financas") or {}
        club = p["clube"]
        lines: List[str] = []
        if not x.get("grupos"):
            return {"texto": f"Não encontrei o elenco do **{club}** na base (escalações ou elenco inscrito). Sem elenco "
                             "não dá para dizer o que falta — e eu não vou chutar.", "pedido": p, "recomendados": []}
        want = p.get("quantidade") or (5 if p.get("posicao") else 2)
        recs: List[Dict[str, Any]] = []
        lines.append(f"### {club} — {'raio-X e reforços' if not p.get('posicao') else SI.GROUP_LABEL.get(p['posicao'])}")
        lines.append(f"**Janela:** finanças {fin.get('rotulo', 'n/d')} · teto {_money(fin.get('teto_eur'))} — "
                     f"{fin.get('explica', '')}. _{fin.get('fonte_verba', '')}_")
        for m in fin.get("motivos") or []:
            lines.append(f"- {m}")
        for r in b.facts.get("varredura", []):
            g = next((g for g in x["grupos"] if g["chave"] == r["chave"]), b.facts.get("grupo")) or {}
            lines.append(f"\n#### {g.get('rotulo')} — {g.get('situacao_rotulo')}")
            for w in g.get("porques", [])[:4]:
                lines.append(f"- {w}")
            sq = [pl for pl in g.get("jogadores", [])][:5]
            if sq:
                lines.append("- **Hoje:** " + "; ".join(
                    f"{pl['nome']} ({pl['papel_no_elenco']}, {('%.0f' % pl['qualidade']) if pl['qualidade'] is not None else 's/ nota'}"
                    f"{', ' + pl['contrato']['texto'] if pl['contrato']['situacao'] != 'sem_informacao' else ''})"
                    for pl in sq))
            lines.append(f"- **O reforço precisa ser:** {g.get('alvo', {}).get('texto') or '—'}")
            chosen = shown_order(r, g, p)
            per = want if p.get("posicao") else min(2, want)
            chosen = chosen[:per]
            if g.get("situacao") == "D" and chosen:
                lines.append("- _A posição não precisa de reforço; como você pediu, estes são os que passam por todos "
                             "as etapas de conferência:_")
            if r.get("sem_mercado"):
                lines.append("- O mercado do Scout não está carregado nesta base: não dá para sugerir nomes. Isso não quer dizer que ninguém sirva.")
            elif g.get("situacao") == "D" and not chosen:
                lines.append("- **Não contratar:** a posição está bem servida e não apareceu oportunidade muito acima "
                             "do titular.")
            for i, c in enumerate(chosen, 1):
                recs.append(c)
                age = "" if c.get("idade") is None else f"{c['idade']:.0f} anos, "
                lines.append(f"\n**{i}. {c['nome']}** ({age}{c.get('clube') or 'clube n/d'}) — "
                             f"{OP.band_label(c)}{OP.growth_note(c)}")
                lines.append(f"   - {'; '.join(c['porque']) or 'sem porquê medido'}")
                lines.append(f"   - Custo: {c['preco']}"
                             + contract_text(c.get("meses_contrato")))
                if c.get("melhor_em"):
                    lines.append("   - Melhor que os atuais em: " + ", ".join(R.DIMS[d][0].lower() for d in c["melhor_em"]))
                for a in dict.fromkeys(c.get("alertas", [])):
                    lines.append(f"   - ⚠️ {a}")
            if not chosen and g.get("situacao") != "D" and not r.get("sem_mercado"):
                lines.append("- Nenhum nome passou por todas as etapas de conferência com os filtros e a verba atuais.")
            if r.get("fora"):
                lines.append("- _Não sugeridos:_ " + "; ".join(f"{o['nome']} — {o['motivo']}" for o in r["fora"][:4]))
        div = [m for m in b.messages if m.tipo == "divergencia"]
        if div:
            lines.append("\n#### ⚖️ Onde as etapas discordaram")
            lines += [f"- {m.texto} ({m.evidencia})" for m in div[:6]]
        if b.vetos:
            lines.append("\n#### ⛔ Barrados pelo Fiscalizador/Auditor")
            lines += [f"- {k}: {'; '.join(v)}" for k, v in list(b.vetos.items())[:8]]
        lines.append("\n_Limites:_ salário, luvas e vontade do jogador não estão em nenhuma fonte aberta — a "
                     "aceitação fica **indeterminada**; valor de mercado é referência pública, não preço. Notas "
                     "“informado por você” não foram conferidas em fonte."
                     + (" “Melhor que os atuais” numa característica = 5+ pontos de percentil acima da MEDIANA das "
                        "opções atuais que ficam (só onde os dois lados têm números)." if p.get("min_caracteristicas")
                        else ""))
        return {"texto": "\n".join(lines), "pedido": p, "recomendados": recs,
                "grupos_alvo": [next((g for g in x["grupos"] if g["chave"] == r["chave"]), b.facts.get("grupo"))
                                for r in b.facts.get("varredura", [])],
                "financas": fin, "aliases": b.facts.get("aliases"), "vetos": dict(b.vetos),
                "fora": [o for r in b.facts.get("varredura", []) for o in r.get("fora", [])],
                "situacao_textos": [f"{g['rotulo']}: {g['situacao_rotulo']}" for g in x["grupos"]
                                    if g["situacao"] in ("A", "B")]}


def _notes(rows=None) -> List[Dict[str, Any]]:
    """Notas de mercado como as etapas de conferência veem (o provedor do app semeia as "informado por você" no banco)."""
    from src.recruitment import market_intel as MI

    if rows is not None:
        return MI.notes(rows=rows) if rows and "status_rotulo" not in rows[0] else list(rows)
    try:
        from src.intelligence.agents.provider import AppProvider

        return AppProvider().notes()
    except Exception:                                    # noqa: BLE001 — sem banco: as notas semente
        return MI.notes(rows=[{"id": i, "substituida_por": None, "status": "informado", "fonte": "semente", **r}
                              for i, r in enumerate(MI.SEED_NOTES)])


def why_not(question: str, last: Dict[str, Any], universe=None, notes_rows=None) -> str:
    """"Por que não o X?" — a mesma régua da varredura aplicada ao nome citado, posição por posição do pedido."""
    name = Q.display_name(Q.named_player(question))
    if not name:
        return ""
    p = last.get("pedido") or {}
    club = p.get("clube")
    nossos = None
    if universe is None:
        from src.intelligence.agents.provider import AppProvider

        prov = AppProvider()
        universe, nossos = prov.universe(), (prov.not_ours(club) if club else None)
    groups = [g for g in (last.get("grupos_alvo") or []) if g]
    if notes_rows is None and last.get("notas") is not None:
        notes_rows = last["notas"]
    if not club or not groups:
        return ""
    if "clube" in universe and Q.fold(name) in {Q.fold(str(c)) for c in universe["clube"].dropna().unique()}:
        return ""                                       # "e o Palmeiras?" é pedido novo, não um jogador
    for r in last.get("recomendados") or []:
        if Q.fold(str(r.get("nome"))) == Q.fold(name.split(" do ")[0].split(" da ")[0]):
            return f"**{r['nome']}** já está na lista: " + "; ".join(r.get("porque") or [])
    veto = next((v for k, v in (last.get("vetos") or {}).items() if Q.fold(k) == Q.fold(name)), None)
    if veto:
        return f"**{name}** foi barrado pelo Fiscalizador/Auditor: " + "; ".join(veto)
    from src.recruitment import market_intel as MI

    notes = _notes(notes_rows)
    answers = []
    for g in groups:
        e = OP.explain(universe, name, g, club, last.get("financas") or {}, notes,
                       club_aliases=last.get("aliases") or [club], age_max=p.get("idade_max"),
                       price_max=p.get("preco_max_eur"), realista=bool(p.get("realista")),
                       min_traits=p.get("min_caracteristicas"), nossos=nossos,
                       trait_dims=(Q.DEFENSIVE if p.get("tipo_caracteristica") == "defensiva" else Q.OFFENSIVE
                                   if p.get("tipo_caracteristica") == "ofensiva" else None))
        if e["status"] in ("nao_encontrado", "ambiguo", "sem_mercado"):
            return e["texto"]
        answers.append((g.get("rotulo"), e))
        if e["status"] == "entra" or e.get("regra") != "posicao":
            break
    lab, e = answers[-1]
    real = str((e.get("linha") or {}).get("nome") or "")
    veto = next((v for k, v in (last.get("vetos") or {}).items() if real and Q.fold(k) == Q.fold(real)), None)
    if veto:
        return (f"⛔ **{real}** passou na varredura, mas foi barrado pelo Fiscalizador/Auditor: " + "; ".join(veto)
                + "\n\n_Mesma régua da lista: nada recalculado à parte._")
    if e["status"] == "entra" and any(Q.fold(str(r.get("nome"))) == Q.fold(real) for r in last.get("recomendados") or []):
        return f"**{real}** já está na lista acima."
    head = "✅ " if e["status"] == "entra" else "⛔ "
    txt = head + e["texto"]
    if e["status"] == "entra":
        txt += ("\n\nEle não apareceu porque cada faixa mostra só os melhores pelo índice (ganho, características, "
                "preço); ele passa nas regras, mas outros ficaram à frente.")
    elif e.get("regra") == "fora":
        txt += "\n\nÉ uma regra que barra antes de comparar números (rivalidade, mercado ou verba)."
    return txt + "\n\n_Mesma régua da lista: nada recalculado à parte._"


def reverse_answer(question: str, universe=None, notes_rows=None) -> str:
    """"Onde o X encaixaria?" — scout reverso (src/recruitment/reverse.py)."""
    from src.recruitment import reverse as RV
    from src.recruitment import market_intel as MI

    name = Q.display_name(Q.named_player(question))
    if not name:
        return ""
    if universe is None:
        from src.intelligence.agents.provider import AppProvider

        universe = AppProvider().universe()
    notes = _notes(notes_rows)
    return RV.to_text(RV.fits(universe, name, notes))


def followup(kind: str, question: str, last: Dict[str, Any]) -> str:
    """Seguimento sobre a última recomendação (sem recalcular nada: usa o que as etapas registraram)."""
    recs = last.get("recomendados") or []
    if kind == "porque_nao":
        return why_not(question, last)
    if not recs:
        return "Ainda não há uma recomendação nesta conversa — peça primeiro, por exemplo: “Que zagueiro o Cruzeiro " \
               "deveria contratar?”"
    f = Q.fold(question)
    c = next((r for r in recs if Q.fold(r["nome"]) in f or Q.fold(str(r["nome"]).split()[-1]) in f.split()), recs[0])
    if kind == "porque":
        dims = c.get("dimensoes") or {}
        best = sorted(dims.items(), key=lambda kv: -kv[1])[:4]
        return (f"**Por que {c['nome']}:** " + "; ".join(c["porque"]) + "."
                + ("\n\n**Os números (percentil contra a mesma posição, últimos 12 meses):** "
                   + ", ".join(f"{R.DIMS[d][0].lower()} P{v:.0f}" for d, v in best) if best else
                   "\n\nSem números por 90 suficientes para o perfil dele.")
                + f"\n\nQualidade {c['qualidade']:.0f}"
                + (f" ({int(round(c['ganho'])):+d} sobre o titular)" if c.get("ganho") is not None else "")
                + (f" · {int(c['minutos_12m'])} min no ano" if c.get("minutos_12m") else ""))
    if kind == "barato":
        base = c.get("ganho") or 0
        cand = [r for r in recs if r is not c and (r.get("ganho") or 0) >= base - 3]
        cand.sort(key=lambda r: (r.get("faixa") != "gratis", r.get("valor_mercado_eur") or 0))
        if not cand:
            return f"Entre os nomes que passaram pelas etapas de conferência, não há um mais barato com ganho parecido ao de {c['nome']}."
        a = cand[0]
        return (f"**Mais barato com ganho parecido:** {a['nome']} ({a.get('clube')}) — {a['preco']}; ganho "
                f"{int(round(a.get('ganho') or 0)):+d} × {int(round(base)):+d} do {c['nome']}.")
    if kind == "titular":
        g = c.get("ganho")
        if g is None:
            return f"Não dá para dizer: a posição não tem titular com nota para comparar com {c['nome']}."
        verdict = "sim, chega para ser titular" if g >= 2 else "empate prático com o titular" if g > -2 else \
            "não — chega para disputar/compor elenco"
        return f"**{c['nome']} no time titular:** {verdict} (qualidade {c['qualidade']:.0f}, {int(round(g)):+d} sobre o titular)."
    if kind == "sem":
        return ("**Sem a contratação:** a posição segue como está no raio-X — " +
                "; ".join(last.get("situacao_textos") or ["veja a situação A/B/C/D da posição acima"]) +
                ". O impacto em resultado não é medido (não há modelo calibrado de contratação × pontos).")
    return ""


def refine_note(pedido: Dict[str, Any]) -> str:
    """Rodada 34: 1ª linha da resposta refinada — diz o que mudou e o que foi mantido (o usuário vê o contexto)."""
    from src.recruitment import squad_intel as _SI

    labels = {"posicao": "posição", "idade_max": "idade máxima", "idade_min": "idade mínima",
              "preco_max_eur": "preço máximo", "quantidade": "quantidade", "min_caracteristicas": "características",
              "tipo_caracteristica": "tipo de característica", "realista": "só negociação realista",
              "potencial": "prioridade a jovens com potencial",
              "gratis": "prioridade a quem chega sem custo"}

    def _v(k, v):
        if k == "posicao":
            return _SI.GROUP_LABEL.get(v, v) if v else "todas"
        if k == "preco_max_eur":
            return _money(v)
        if isinstance(v, bool):
            return "sim" if v else "não"
        return "—" if v is None else (f"{v:.0f}" if isinstance(v, float) else str(v))

    changed = pedido.get("refinado_de") or {}
    parts = [f"{labels.get(k, k)}: {_v(k, old)} → {_v(k, pedido.get(k))}" for k, old in changed.items()]
    return (f"_Mesmo pedido para o **{pedido.get('clube')}**, com o filtro trocado — " + "; ".join(parts)
            + ". O resto do pedido continua igual._\n\n")


def formation_answer(club: str, formation: str, provider: Any) -> Dict[str, Any]:
    """Rodada 34: "e se eu mudar para 4-2-3-1?" — o raio-X do MESMO elenco no desenho atual × no novo: posições que
    passam a existir ou somem, titulares por posição e o que muda na necessidade (A/B/C/D). Nada é inventado: sem
    elenco identificado, diz isso."""
    plan = SI.formation_plan(formation)
    if plan is None:
        return {"texto": f"Não conheço o desenho {formation} na lista do laboratório.", "ok": False}
    roster, aliases, used = provider.roster(club)
    if roster is None or roster.empty:
        return {"texto": f"Sem elenco identificado do {club}: não dá para comparar desenhos sem inventar.", "ok": False}
    u, notes, ev = provider.universe(), provider.notes(), provider.evaluations()
    now = SI.xray(roster, u, notes, ev, club=club, club_aliases=aliases, used_roles=used)
    new = SI.xray(roster, u, notes, ev, club=club, club_aliases=aliases, used_roles=plan["usadas"],
                  starters=plan["titulares"])
    a = {g["chave"]: g for g in now.get("grupos", [])}
    b = {g["chave"]: g for g in new.get("grupos", []) if g["chave"] in plan["titulares"]}   # só posições do desenho
    lines = [f"**{club} no {formation}** — o mesmo elenco, com a régua do raio-X ajustada ao desenho "
             f"(titulares por posição: " + ", ".join(f"{SI.GROUP_LABEL.get(k, k).lower()} {n}"
                                                   for k, n in plan["titulares"].items() if n > 1) + ")."]
    for k in [k for k in b if k not in a]:
        lines.append(f"- **{b[k]['rotulo']}** passa a existir: {b[k]['situacao_rotulo']}"
                     + (f" — {b[k]['porques'][0]}" if b[k].get("porques") else ""))
    gone = [a[k]["rotulo"] for k in a if k not in b]
    if gone:
        lines.append("- Deixam de ser posição do desenho: " + ", ".join(gone) + ".")
    for k in [k for k in b if k in a and b[k]["situacao"] != a[k]["situacao"]]:
        lines.append(f"- **{b[k]['rotulo']}**: {a[k]['situacao_rotulo']} → {b[k]['situacao_rotulo']}"
                     + (f" — {b[k]['porques'][0]}" if b[k].get("porques") else ""))
    if len(lines) == 1:
        lines.append("- Nenhuma posição muda de situação: o elenco atende o novo desenho do mesmo jeito.")
    need = [g for g in b.values() if g["situacao"] in ("A", "B")]
    if need:
        lines.append("Prioridade no " + formation + ": " + "; ".join(f"{g['rotulo']} ({g['situacao_rotulo']})"
                                                                     for g in need[:4]) + ".")
    lines.append("_Regra declarada: mesma régua do raio-X; o desenho só muda quantos titulares cada posição precisa e "
                 "quais posições existem — não mede encaixe tático de cada jogador no novo sistema._")
    return {"texto": "\n".join(lines), "ok": True, "antes": now, "depois": new}

