"""Rodada 27t — bateria de regressão com as perguntas reais do Internacional 1 x 0 RB Bragantino (jogo só com
estatísticas). Roda num jogo FotMob da base (padrão: o primeiro com estatísticas e mapa de chutes) trocando os nomes dos
times, e mostra para cada pergunta: quem respondeu, a fidelidade (juiz) e se caiu fora do assunto.

    python scripts/seminario/8_bateria_box.py [match_id]
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

QUESTIONS = [
    "como explorar os defeitos do {A}?", "o que o proximo adversário do {A} pode fazer para ganhar o jogo deles?",
    "quais sao os maiores defeitos defensivos do {A}?", "quem deveria entrar no jogo?",
    "quais mudanças táticas cada time deveria fazer?", "o {A} fez um bom jogo em quais aspectos? e onde deveria melhorar?",
    "o que o {pa} poderia ter feito no jogo de diferente do {pb}", "quem fez mais desarmes no jogo? e passes que rasgam linhas?",
    "Se o {B} teve mais posse, por que não conseguiu transformar isso em domínio real do jogo?",
    "O {A} venceu por mérito tático ou foi mais eficiente nas oportunidades que teve?",
    "Qual time conseguiu impor melhor o seu estilo de jogo?", "O {A} fez o {B} jogar exatamente onde queria?",
    "Se o {B} tivesse marcado primeiro, como o jogo provavelmente mudaria?", "O {A} foi melhor sem a bola do que com ela?",
    "Qual equipe teve mais dificuldade para executar seu plano de jogo?", "O placar representa bem o que aconteceu em campo?",
    "Se eu fosse o treinador do {B}, qual seria minha principal estratégia para vencer o {A}?",
    "Se o jogo fosse repetido amanhã, qual equipe deveria mudar mais coisas?",
    "Como o {B} poderia transformar a posse em mais chances claras?",
    "Qual estratégia teria mais chances de desmontar a defesa do {A}: jogo pelas pontas, triangulações ou passes por dentro?",
    "Se o {A} enfrentasse novamente o {B}, como deveria neutralizar a construção de jogo deles?",
    "Qual seria o plano ideal para o {B} buscar o empate após sofrer o gol?",
    "O {B} deveria ter arriscado mais chutes de fora da área ou tentado entrar tocando?",
    "O que os dados não conseguem explicar sobre este jogo e o que seria necessário assistir no vídeo para confirmar sua análise?",
    "As substituições feitas pelos treinadores foram realmente boas ou poderiam ter sido melhores?",
    "Quem entrou e conseguiu alterar o ritmo da partida?", "Qual jogador do banco teria mais potencial para mudar o cenário do jogo?",
    "O {pa} trouxe algo que o {pb} não estava conseguindo oferecer?",
    "O {A} fez substituições para melhorar o time ou apenas para administrar o resultado?",
    "Qual substituição você faria antes das que realmente aconteceram?",
    "Cruze posse de bola, xG, finalizações e toques na área para identificar quem realmente dominou o jogo.",
    "Qual equipe teve maior eficiência ofensiva considerando posse de bola, finalizações e xG?",
    "Quem teve a pior relação entre quantidade de passes e criação de oportunidades?",
    "Quais jogadores concentraram mais ações defensivas e quais tiveram maior eficiência?",
    "Compare os jogadores de cada posição e diga quem teve vantagem individual.",
    "Qual setor do {A} teve mais dificuldade considerando dribles sofridos, desarmes e ações defensivas?",
    "Se desconsiderássemos a posse de bola, qual equipe pareceria mais dominante?",
    "Qual time teve maior capacidade de transformar recuperação de bola em ataque perigoso?",
    "Qual foi o erro mais caro da partida, mesmo que não tenha resultado diretamente em gol?",
    "Qual equipe apresentou maior diferença entre o que seus números sugerem e o que realmente conseguiu produzir?",
    "Identifique um padrão de jogo que provavelmente se repetiu durante a partida.",
    "Quais dados indicam que uma equipe estava controlando o jogo sem necessariamente ter a bola?",
    "Identifique um problema tático que não seja óbvio olhando apenas o placar ou as estatísticas mais comuns.",
    "onde ficou o buraco do time do {B} que permitiu o {A} fazer o gol?",
    "quem foi o jogador que foi mais influente defensivamente?", "a rede neural de perigo analisou esse jogo?",
    "Qual equipe deveria explorar mais as cobranças de escanteio?",
    "O que o Internacional precisa fazer para vencer o {A} considerando o que aconteceu nesta partida?",
]


def main():
    from src.data_hub.service import MatchDataService
    from src.intelligence.lab_ai import answer_judge as J
    from src.intelligence.lab_ai import brain as B

    svc = MatchDataService()
    mid = int(sys.argv[1]) if len(sys.argv) > 1 else 12005103565
    b = svc.load(mid)
    meta = dict(b.meta)
    A, Bn = meta["home_team_name"], meta["away_team_name"]
    if (meta.get("home_score") or 0) < (meta.get("away_score") or 0):
        A, Bn = Bn, A
    p = b.boxscore.get("player_stats") if isinstance(b.boxscore, dict) else None
    sub = [e for e in B._game_memo(meta, b.events, b.boxscore, svc.db, lambda x: x).timeline if e.get("type") == "Substitution"
           and e.get("team") == A]
    pa, pb = (sub[0]["player"], sub[0]["related"]) if sub else ("", "")
    rows, nores, low = [], 0, 0
    for q0 in QUESTIONS:
        q = q0.format(A=A, B=Bn, pa=pa, pb=pb)
        r = B.respond(q, meta, b.events, b.boxscore, db=svc.db)
        if r is None:
            nores += 1
            rows.append({"q": q, "por": None, "fid": None})
            print(f"--  (passa adiante) {q}")
            continue
        fid = r.get("fidelidade", J.score(q, r["markdown"]))
        low += fid < .5
        rows.append({"q": q, "por": r["intent"], "fid": fid})
        print(f"{fid:.2f} {r['intent'][:28]:28s} {q}")
    out = {"jogo": f"{A} x {Bn}", "perguntas": len(QUESTIONS), "respondidas": len(QUESTIONS) - nores,
           "fidelidade_baixa": low, "media_fidelidade": round(sum(r["fid"] for r in rows if r["fid"] is not None) /
                                                              max(1, len(QUESTIONS) - nores), 3)}
    print(json.dumps(out, ensure_ascii=False, indent=1))
    Path("data/processed/seminario").mkdir(parents=True, exist_ok=True)
    Path("data/processed/seminario/bateria_box.json").write_text(json.dumps({"resumo": out, "linhas": rows},
                                                                              ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
