"""
Rodada 27o — DADOS de treino do entendimento de perguntas: milhares de perguntas geradas por uma gramática própria.

Cada intenção tem moldes com alternativas ("{fez|marcou|anotou} o gol"); a expansão gera todas as combinações e
sorteia até N por intenção. Depois, AUMENTO DE DADOS: sem acento, sem pontuação, erros de digitação (letra trocada,
repetida, faltando, invertida) — como as perguntas reais chegam.

Nomes próprios viram MARCADORES (xtimex, xjogadorx, xtecnicox): a IA aprende a ESTRUTURA da pergunta ("como anular
xjogadorx"), não decora "Messi". Na hora de responder, os nomes do jogo aberto são trocados pelos mesmos marcadores.

PROVA REAL (`REAL_TEST`): perguntas escritas como o usuário escreve, NUNCA usadas no treino — é a nota honesta.
"""

from __future__ import annotations

import itertools
import random
import re
import unicodedata
from typing import Dict, List, Tuple

T, P, C = "xtimex", "xjogadorx", "xtecnicox"

GRAMMAR: Dict[str, List[str]] = {
    "gols": [
        "{quem|qual jogador} {fez|marcou|anotou} {o gol|os gols|o primeiro gol|o gol da vitoria|o gol de empate|o ultimo gol} {|do xtimex|da partida|do jogo|na final}{| e em que minuto| e quando| e como}",
        "{em que|qual} minuto {saiu|foi|aconteceu} o {primeiro |segundo |terceiro |ultimo |}gol{| do xtimex| da partida}",
        "{como foi|como saiu|como nasceu|como aconteceu} o {primeiro |segundo |ultimo |}gol{| do xtimex| do jogo}",
        "{quem deu|quem fez|de quem foi} a assistencia {do gol|dos gols|do primeiro gol}{| do xtimex}",
        "{quais foram|me diga|liste|mostra} os gols {do jogo|da partida|do xtimex|da final}",
        "{quem abriu|quem fechou|quem inaugurou} o placar{| do jogo}",
        "{teve|houve|saiu} gol {de penalti|de cabeca|de falta|contra|de bola parada}{| no jogo| na partida}",
        "gols {do jogo|da partida|do xtimex}{| com minuto| e autores| e assistencias}",
        "{quantos gols|quantos} {o xtimex fez|foram no jogo|teve a partida}",
        "{o gol do xtimex|o gol} {foi de quem|saiu de que jeito|foi em que minuto}",
    ],
    "jogador": [
        "{como|de que forma} {jogou|foi|atuou|se saiu} {o |a |}xjogadorx{| no jogo| nessa partida| hoje| na final}",
        "{o |a |}xjogadorx {jogou bem|foi bem|jogou mal|fez um bom jogo|fez uma boa partida|foi mal|decepcionou|se destacou|apareceu no jogo}",
        "{avalie|analise|me fale sobre|comente|fala da} {a atuacao|o jogo|a partida|o desempenho} {do |da |de }xjogadorx",
        "{qual foi a nota|que nota voce da|qual a nota} {do |para o |pro |ao }xjogadorx",
        "xjogadorx {jogou|entrou|participou|esteve em campo}{| do jogo| nessa partida}",
        "{o que achou|o que voce achou|qual sua opiniao} {do |da |sobre o |sobre }xjogadorx",
        "{numeros|estatisticas|dados|scout} {do |da |de }xjogadorx{| no jogo| na partida}",
        "{o que|como} {o |}xjogadorx {fez|produziu|rendeu}{| no jogo| em campo}",
        "xjogadorx {foi bem ou mal|rendeu|correspondeu}",
    ],
    "jogador_melhorar": [
        "{o que|onde|em que} {o |a |}xjogadorx {poderia|deveria|podia|devia} ter {feito melhor|feito de melhor|melhorado|feito diferente|acertado mais}",
        "{onde|em que|no que} {o |}xjogadorx {errou|falhou|pecou|foi mal|deixou a desejar}",
        "{quais foram os erros|o que errou|quais os defeitos} {do |o |da |}xjogadorx{| no jogo}",
        "{o que faltou|faltou o que} {para o |pro |ao }xjogadorx{| render mais| jogar melhor}",
        "{como|o que} {o |}xjogadorx {pode melhorar|precisa melhorar|deve corrigir}",
        "{o que|onde} {o |}xjogadorx {deixou de fazer|nao fez bem}",
    ],
    "jogador_gols": [
        "{por que|porque|pq|como} {o |a |}xjogadorx {fez|marcou} {tantos gols|tantos|dois gols|tres gols|o gol|os gols|um hat-trick|gol}",
        "{como|de que jeito} {o |}xjogadorx {conseguiu marcar|chegou ao gol|conseguiu fazer gol|balancou a rede}",
        "{os gols|as finalizacoes|os chutes|os arremates} {do |da |de }xjogadorx",
        "{quantos gols|quantos chutes|quantas finalizacoes} {o |}xjogadorx {fez|deu|teve}",
        "{o que|qual} {explica|foi o segredo d}{os gols|o sucesso} {do |de }xjogadorx",
        "xjogadorx {decidiu|resolveu} o jogo {como|de que forma}",
    ],
    "anular_jogador": [
        "{como|de que forma|de que jeito} {anular|parar|marcar|neutralizar|segurar|travar|conter|limitar|frear} {o |a |}xjogadorx",
        "{o que|como} {o |a |}xtimex {deveria|poderia|devia|precisava} {ter feito|fazer} para {anular|parar|marcar|neutralizar|segurar|conter|travar} {o |a |}xjogadorx",
        "{qual a melhor forma|qual o jeito|qual a maneira} de {marcar|parar|anular|neutralizar} {o |}xjogadorx",
        "{quem deveria marcar|quem marcaria|quem tem que marcar} {o |}xjogadorx",
        "{da pra parar|e possivel parar|tem como anular} {o |}xjogadorx",
        "{como|o que fazer para} {nao deixar|impedir} {o |}xjogadorx {jogar|criar|finalizar|receber}",
    ],
    "comparar_jogadores": [
        "{quem foi melhor|quem jogou mais|quem se saiu melhor|quem rendeu mais} xjogadorx ou xjogadorx",
        "{compare|comparar|compara|faz um comparativo entre} xjogadorx {e|com|x} xjogadorx",
        "xjogadorx {x|ou|vs|contra} xjogadorx {quem foi melhor|quem jogou mais|no jogo|qual o melhor}",
        "{entre|de} xjogadorx e xjogadorx {quem foi melhor|quem jogou mais}",
    ],
    "melhor": [
        "quem foi o {melhor|pior|destaque|craque|nome} {do jogo|da partida|em campo|do xtimex|da final}",
        "{melhor|pior} jogador {da partida|do jogo|em campo|do xtimex}",
        "quem {se destacou|brilhou|decidiu|carregou o time|jogou melhor|jogou pior|foi o diferencial}{| no jogo| no xtimex}",
        "{homem do jogo|mvp|craque da partida|destaque do jogo}",
        "{qual jogador|quem} {teve a melhor nota|teve a pior nota|foi o melhor avaliado}",
    ],
    "resultado": [
        "{quem ganhou|quem venceu|quem levou|quem foi campeao|quem saiu vencedor|quem foi o campeao}{| o jogo| a final| a partida| nos penaltis| o titulo}",
        "{o |a |}xtimex {ou|e} {o |a |}xtimex {foi|foram} {campeao|campea|campeoes|campeas}",
        "{qual foi o placar|qual o resultado|como terminou|terminou como|qual foi o resultado final|deu quanto}{| do jogo| da partida| da final}",
        "{teve|houve|foi para os|foi pros} penaltis",
        "{quem ganhou|como foi|quem venceu} a disputa de penaltis",
        "{o |a |}xtimex {ganhou|venceu|perdeu|empatou|foi campeao|ficou com o titulo}{| o jogo| a final|}",
        "{quem passou|quem se classificou|quem avancou}{| de fase| no confronto}",
        "{quem|qual time|qual selecao|que time|que selecao} {levantou|ergueu|ficou com|levou} {a taca|o trofeu|a copa|o caneco}{| no final| no fim| afinal}",
        "{quem|qual time|qual selecao} {terminou campeao|saiu com o titulo|conquistou o titulo|ficou com a vaga}{| no fim| no final|}",
    ],
    "porque_resultado": [
        "o que fez {o |a |}xtimex {conseguir empatar|empatar|virar|reagir|voltar pro jogo|buscar o empate} {em tao pouco tempo|tao rapido|rapido|no fim|}",
        "como {o |a |}xtimex {empatou|virou|reagiu|buscou o empate} {tao rapido|em poucos minutos|em dois minutos|}",
        "{por que|porque|pq} {o |a |}xtimex {venceu|ganhou|perdeu|empatou|virou|foi eliminado|foi campeao|tomou a virada|nao ganhou}",
        "{o que|qual fator|qual foi o fator que} {decidiu|definiu|fez a diferenca}{ no jogo| na partida| na final|}",
        "{explique|explica|me explique} {a vitoria|a derrota|o empate|a virada|o resultado}{| do xtimex}",
        "{qual foi o motivo|qual a razao|qual a causa} {da vitoria|da derrota|do resultado|do empate}{| do xtimex}",
        "{como|de que forma} {o |a |}xtimex {conseguiu|chegou a} {vencer|ganhar|virar|empatar|a vitoria}",
        "{por que|porque} {o |a |}xtimex {fez o gol|conseguiu marcar|saiu na frente}",
        "{por que|porque|como} {o |a |}xtimex {se classificou|passou de fase|avancou|foi eliminado|caiu|ficou com a vaga|levou a vaga}",
        "{o que|qual fator} {fez|levou} {o |a |}xtimex a {se classificar|passar|avancar|ser eliminado|cair}",
    ],
    "cenario": [
        "{como foi|como estava|como ficou|como transcorreu} {o jogo|a partida|a final}",
        "{faca|me de|quero|preciso de} {uma analise|um resumo|um panorama|uma leitura} {geral|completa|tatica|} {do jogo|da partida|da final}",
        "{resuma|analise|explique|conte} {o jogo|a partida|a final}",
        "{o que aconteceu|o que rolou|o que houve} {no jogo|na partida|na final}",
        "{analise geral|panorama|resumo|leitura} {do jogo|da partida}",
        "{me conta|me fala} {como foi o jogo|da partida|o jogo}",
    ],
    "erros_time": [
        "{o que|onde|em que|no que} {o |a |}xtimex {errou|falhou|pecou|foi mal|deixou a desejar}",
        "{onde|em que} {o |a |}xtimex {deveria|poderia|devia|precisava} ter {ido melhor|jogado melhor|sido melhor|feito melhor|melhorado}",
        "{qual foi|qual} {o maior defeito|o principal erro|o ponto fraco|a maior falha|o problema|o pior aspecto} {do |da |}xtimex{| no jogo}",
        "{quais foram|liste|aponte} os {erros|defeitos|problemas|pontos fracos} {do |da |}xtimex",
        "{o que faltou|faltou o que} {para o |pro |a |}xtimex{| vencer| ganhar| jogar melhor}",
        "{por que|porque} {o |}xtimex jogou mal",
        "{o que|onde} {o |}xtimex {precisa|tem que} melhorar",
    ],
    "defesa_fragil": [
        "{onde|por onde|em que lado|por qual lado} {o |a |}xtimex {marcava pior|defendeu pior|sofria mais|mais sofreu|foi vazado|levou mais perigo}",
        "{qual|qual foi o} {setor|lado|corredor} {mais deficiente|mais fragil|mais vulneravel|que mais sofreu|mais fraco} {do |da |}xtimex",
        "{como|onde} {a defesa|o sistema defensivo|a zaga|a marcacao} {do |da |}xtimex {falhou|sofreu|foi exposta|errou}",
        "{de onde|por onde} {saiam|vinham|nasciam} as chances {contra o |do rival contra o |}xtimex",
        "{o |}xtimex {marcou mal|defendeu mal} {por qual lado|onde|por onde}",
        "{qual a fragilidade|qual o ponto fraco} {defensivo|da defesa} {do |da |}xtimex",
    ],
    "explorar": [
        "{como|onde} {explorar|atacar|vencer|bater|furar|surpreender} {o |a |}xtimex",
        "{o que|onde} {o |a |}xtimex {deveria|poderia} ter explorado{| mais}",
        "{quais|onde estao} as {brechas|fraquezas|vulnerabilidades} {do |da |}xtimex",
        "{como|o que fazer para} {ganhar do|vencer o|superar o|derrotar o} xtimex",
        "{onde|por onde} eu {atacaria|atacar} {o |}xtimex",
        "{como|o que} {poderia ter sido|podia ser} explorado{| no xtimex| nos erros do xtimex}",
    ],
    "tecnico": [
        "{o que|como} {o |}xtecnicox {fez|armou|mexeu|mudou|errou|acertou|fez de diferente}{| no jogo| nessa partida| na final}",
        "{o |}xtecnicox {errou|acertou|foi bem|foi mal}{| em que| no jogo| na estrategia}",
        "{o que|como} {o tecnico|o treinador} {do |da |}xtimex {fez|armou|errou|mudou|deveria ter feito|fez de diferente}",
        "{avalie|analise|comente} {o trabalho|a estrategia|as decisoes} {do |de |do tecnico |do treinador }{xtecnicox|do xtimex}",
        "{a estrategia|o plano|a ideia} {do |de |do tecnico do }{xtecnicox|xtimex} {funcionou|deu certo|falhou}",
        "{nessa partida|no jogo}{,|} {o |}xtecnicox errou em que",
    ],
    "proximo_plano": [
        "{no proximo jogo|para o proximo jogo|na proxima partida}{,|} o que {voce |}{mudaria|mudar|faria|ajustaria} {para o |no |}xtimex{| criar mais| defender melhor| marcar mais gols| ganhar}",
        "{como|o que fazer para} {o |}xtimex {criar mais|chegar mais|finalizar melhor|defender melhor|sofrer menos} {no proximo jogo|daqui pra frente|na proxima}",
        "{que ajustes|quais ajustes|que mudancas} {fazer|faria|fazer no xtimex} {para o proximo jogo|para a proxima partida}",
        "{plano|estrategia} {para o proximo jogo|para a proxima partida}{| do xtimex}",
        "{o que|como} {o |}xtimex {deve|precisa} mudar {para o proximo jogo|na proxima}",
    ],
    "substituicoes": [
        "{as trocas|as substituicoes|as mexidas|as alteracoes} {do |da |de |}{xtimex|xtecnicox|tecnico} {deram certo|funcionaram|melhoraram o time|foram boas|ajudaram}",
        "{qual foi o|qual o} {impacto|efeito} {das trocas|das substituicoes|da troca|das mexidas}{| do xtimex}",
        "{a troca|a substituicao|a entrada} {do |de }xjogadorx {mudou o jogo|deu certo|funcionou|ajudou}",
        "{o |}xtimex {mexeu|trocou|alterou} {bem|mal|na hora certa|tarde demais}",
        "{o |}xtimex deveria ter {trocado|mexido|substituido} antes",
        "{o tecnico|o treinador} {do xtimex|do time|} {mexeu|trocou} {bem|mal|certo|errado}",
        "{as trocas|as mexidas} {foram boas|foram ruins|melhoraram ou pioraram}",
    ],
    "sub_faltou": [
        "{o |}xtecnicox {poderia|deveria} ter {substituido|trocado|tirado|sacado} {alguem|algum jogador|mais cedo}{| e nao o fez| e nao fez}",
        "{quem|qual jogador} {deveria|poderia} ter {saido|sido substituido|sido trocado}{| antes| mais cedo}{| no xtimex}",
        "{quem|qual jogador} voce {substituiria|tiraria|trocaria} {primeiro|antes} {no |do |}xtimex",
        "{faltou|teve} {alguma troca|substituicao} {que nao foi feita|que faltou}",
        "{o tecnico|o treinador|o xtecnicox} {demorou|demorou a|demorou para} {mexer|trocar|substituir}",
        "{quem|qual jogador} {pedia|precisava de} {substituicao|troca}{| no xtimex}",
    ],
    "intervalo": [
        "{onde|o que} {o |a |}xtimex {deveria|devia|precisava} {prestar atencao|prestar maior atencao|corrigir|ajustar|mudar} no intervalo",
        "{o que|qual} {falar|dizer|corrigir|mudar} no intervalo{| para o xtimex}",
        "{como foi|o que aconteceu no|o que rolou no} primeiro tempo",
        "{ajustes|correcoes|recados} {do|no|para o} intervalo",
        "no intervalo {o que|como} {o |}xtimex {deveria|poderia} {mudar|corrigir}",
    ],
    "ajuste_tatico": [
        "{que|qual} mudanca tatica {deveria ter sido feita|faria|fazer|seria melhor} {na prorrogacao|no segundo tempo|no fim do jogo|nos acrescimos|depois do gol|quando ficou atras}{| por cada time| pelo xtimex}",
        "{como|o que} {o |}xtimex {deveria|poderia} {jogar|ter jogado|se portar} {na prorrogacao|no segundo tempo|depois do empate|com um a menos|com um a mais}",
        "{o que mudar|o que mudaria|o que ajustar} {no segundo tempo|na prorrogacao|depois do intervalo|no fim}",
        "{como foi|o que aconteceu na|o que aconteceu no} {prorrogacao|segundo tempo}",
        "{qual ajuste|que mudanca} {cada time|os times|o xtimex} {deveria|poderia} fazer {na prorrogacao|no segundo tempo}",
        "o que {corrigir|ajustar|mudar} {no segundo tempo|na prorrogacao|na etapa final|no fim do jogo}",
    ],
    "estatistica": [
        "{quem|qual jogador} {mais|menos} {errou passes|finalizou|chutou|driblou|desarmou|criou perigo|cruzou|interceptou|ganhou duelos|perdeu a bola|tocou na bola|deu passes}",
        "{quantos|quantas} {escanteios|faltas|chutes|cartoes|finalizacoes|passes|desarmes|impedimentos|defesas} {teve|tiveram|o xtimex teve|no jogo|houve}",
        "{qual foi a|qual a} {posse de bola|precisao de passe|quantidade de chutes} {do |da |de |no }{xtimex|jogo}",
        "{quem teve|qual time teve} mais {posse|xg|chutes|escanteios|faltas|grandes chances|passes}",
        "{qual o xg|quanto foi o xg|xg} {do |da |de |}{xtimex|jogo|partida}",
        "{posse de bola|precisao de passes|chutes no gol|grandes chances} {do jogo|dos times}",
    ],
    "formacao": [
        "{voce faria|o que voce faria|faria|voce mudaria} {alguma mudanca|alguma alteracao|algo} {tatica|de formacao|de esquema|no desenho|no sistema}{| em algum dos times| nos dois times| no xtimex}",
        "{mudaria|trocaria|alteraria} {a formacao|o esquema|o desenho tatico|o sistema} {do xtimex|de algum time|dos times}",
        "{qual foi|qual era} {o esquema|a formacao|o desenho tatico|o sistema} {do |da |dos |}{xtimex|times|dois times}",
        "{como|de que forma} {o 4-3-3|o 3-5-2|o 4-4-2|o 4-2-3-1|o 3-4-3} {enfrentou|funcionou contra|se comportou contra} {o 3-5-2|o 4-4-2|o 4-3-3|o 5-3-2}",
        "{qual o defeito|qual a fraqueza|como explorar} {do |o |}{3-5-2|4-4-2|4-3-3|esquema do rival|sistema do xtimex}",
        "{o |}xtimex jogou {em|no|com} {qual esquema|que formacao|qual sistema}",
        "{o esquema|o desenho|a formacao} {funcionou|deu certo|foi bem}",
    ],
    "calendario": [
        "{quando e|quando sera|qual e} o proximo jogo{| do xtimex}",
        "{contra quem|com quem} {o |}xtimex joga {depois|no proximo jogo|em seguida}",
        "{proximos jogos|calendario|agenda} {do |da |}xtimex",
        "{qual o|qual e o} proximo adversario{| do xtimex}",
    ],
    "erros_chance": [
        "{quais|que} erros {viraram|geraram|deram|resultaram em} {chance|chances|gol|gols|finalizacao|perigo} {do adversario|do rival|para o adversario|contra}",
        "{quais|que} {perdas de bola|passes errados|erros com a bola} {viraram|geraram|deram} {chance|gol|finalizacao} {do rival|do adversario|}",
        "{algum|teve algum|houve} erro {que virou|que gerou|que deu} {gol|chance|contra-ataque}",
        "{quem|qual jogador} {errou|perdeu a bola} e {deu|gerou|originou} {chance|gol|contra-ataque} {ao rival|ao adversario|}",
        "{erros que viraram gol|erros que viraram chance|perdas que viraram chute}",
        "o {gol|primeiro gol|segundo gol} {saiu|nasceu|veio} de {um erro|uma perda de bola|um passe errado}",
    ],
    "veredito": [
        "{detalhe|explique|aprofunde|desenvolva} {isso|melhor|mais}{| em palavras| por favor}",
        "{de|me de|me da|faz} um veredito{| final|}",
        "{resuma|resume|conclua|traduz} isso",
        "e {o outro time|o outro|o adversario|o rival}",
        "{por que|e por que|mas por que}",
        "{qual a conclusao|e entao|e ai|conclusao}",
        "{fale|fala} mais {sobre isso|disso}",
        "{detalhe isso|explique isso} em palavras{| entao}{,| e} de um veredito",
    ],
    # ---------------------------------------------------------------- rodada 27q: intenções do banco de perguntas
    "criacao": [
        "{como|de que forma|de que jeito} {o xtimex|a xtimex|cada time} {criou|construiu|gerou|produziu} {as chances|suas chances|as oportunidades|o perigo}",
        "{de onde|por onde|de que lado} {vieram|sairam|nasceram} {as chances|as oportunidades|as finalizacoes} {do xtimex|da xtimex|de cada time|}",
        "{o xtimex|a xtimex|o time} {atacou|criou} mais {por dentro ou pelos lados|pela esquerda ou pela direita|pelo centro ou pelas pontas}",
        "{qual|que} {corredor|lado|faixa do campo} {o xtimex mais usou|deu mais chances|ofereceu mais oportunidades|foi mais produtivo}",
        "{qual foi|qual era} o {principal mecanismo ofensivo|jeito de atacar|caminho do gol|padrao de ataque} {do xtimex|da xtimex|}",
        "{quem|quais jogadores} {criou|criaram|participou|participaram} {mais|das} {chances|jogadas de perigo|acoes que geraram perigo}",
        "{as chances|o ataque} {sairam|funcionou} {mais|melhor} {em jogadas trabalhadas|em contra-ataque|em bola parada}",
        "{qual time|qual equipe} chegou mais vezes {a area|na area|ao ultimo terco}",
    ],
    "posse_construcao": [
        "{quem|qual time|qual equipe} teve mais {posse|a bola|posse de bola} e o que fez com ela",
        "a posse {foi produtiva|serviu para alguma coisa|foi so territorial|virou chance}",
        "{qual time|qual equipe|o xtimex} {saiu jogando melhor|circulou melhor a bola|construiu melhor|progrediu melhor com a bola}",
        "{o xtimex|a xtimex} {conseguiu superar|passou|venceu} a {primeira linha de pressao|pressao alta|marcacao} {do xtimex|da xtimex|do rival}",
        "{quem|qual jogador} {distribuiu|organizou|ditou} o jogo{| do xtimex}",
        "{os passes longos|as bolas longas|os passes verticais|as conducoes} {foram importantes|funcionaram|ajudaram} {para o xtimex|}",
        "{como|de que forma} {o xtimex|a xtimex} {chegava|chegou} ao {ultimo terco|campo de ataque|terco final}",
        "{qual|que} jogador {quebrou mais linhas|progrediu mais|levou mais a bola para frente|conectou a defesa ao ataque}",
    ],
    "transicao": [
        "{qual time|qual equipe|quem} foi mais perigoso {nos contra-ataques|na transicao|em contra-ataque}",
        "{o xtimex|a xtimex} {aproveitou|explorou} {as perdas de bola|os espacos|o contra-ataque} {do xtimex|da xtimex|do rival|}",
        "{quem|qual time} demorou mais para se {reorganizar|recompor} depois de perder a bola",
        "{os gols|as chances} {sairam|vieram} de {transicao|contra-ataque|ataque organizado}",
        "{como|de que forma} {o xtimex|a xtimex} {reagia|reagiu} {depois de recuperar a bola|ao recuperar a posse}",
        "{como|de que jeito} {impedir|evitar|parar} {o contra-ataque|a transicao|a saida rapida} {do xtimex|da xtimex|do rival}",
    ],
    "pressao": [
        "{qual time|qual equipe|quem} {pressionou|marcou} mais {alto|a saida de bola|no campo de ataque}",
        "{a pressao|a marcacao alta|a marcacao pressao} {do xtimex|da xtimex} {funcionou|deu certo|foi eficiente}",
        "{onde|em que zona|em que regiao} {o xtimex|a xtimex} {recuperou|roubou} mais bolas",
        "{quem|qual time} recuperou a bola mais {perto do gol|alto|rapido}",
        "{o xtimex|a xtimex} {conseguiu escapar|saiu} da pressao {do xtimex|da xtimex|do rival}",
        "{qual|que} {tipo de pressao|altura de pressao|bloco} {o xtimex usou|funcionaria|deveria usar}",
        "{quem|quais jogadores} {mais pressionaram|mais participaram das acoes defensivas|mais recuperaram a bola}",
    ],
    "meio_campo": [
        "{quem|qual time|qual equipe} {dominou|venceu|controlou|ganhou} o meio{-campo| de campo|campo}",
        "{quem|qual time} {ganhou|venceu} mais {duelos|divididas|segundas bolas|disputas}",
        "{o meio|o meio-campo|os volantes} {do xtimex|da xtimex} {protegeu|protegeram|ajudou|ajudaram} a defesa",
        "{houve|teve} {superioridade numerica|vantagem numerica} no meio{| de campo|-campo}",
        "{quem|qual} {volante|meia|meio-campista} {foi melhor|dominou|se destacou} no {meio|meio-campo}",
        "a disputa {territorial|pelo meio|no meio} {foi de quem|ficou com quem}",
    ],
    "finalizacao": [
        "{qual time|qual equipe|quem} {foi mais eficiente|aproveitou melhor as chances|finalizou melhor|converteu melhor}",
        "{qual time|qual equipe|quem} {finalizou mais|chutou mais|teve as melhores finalizacoes|teve chances melhores}",
        "{as finalizacoes|os chutes} {foram de dentro|foram de fora|foram de longe} {da area|}",
        "{quem|qual time|qual equipe} desperdicou mais {chances|oportunidades|gols}",
        "{qual|que} {atacante|jogador} teve as {melhores chances|chances mais claras|melhores oportunidades}",
        "{a qualidade|o xg} das {chances|finalizacoes} {do xtimex|da xtimex} {foi boa|foi baixa|explica o placar}",
    ],
    "goleiro": [
        "{qual|que} goleiro {foi melhor|trabalhou mais|salvou mais|decidiu|fez mais defesas}",
        "{o goleiro|os goleiros|o goleiro do xtimex} {evitou|evitaram|salvou|salvaram} {gols|o time|a derrota}",
        "{o goleiro|o goleiro do xtimex|os goleiros} {foi|foram} {determinante|decisivo|importante} {para o placar|no jogo|}",
        "{como|de que forma} {o goleiro|o goleiro do xtimex} {jogou|se saiu|atuou}",
        "{o goleiro|o goleiro do xtimex} {falhou|errou|teve culpa} {no gol|em algum gol|}",
    ],
    "bola_parada": [
        "{qual time|qual equipe|quem} {aproveitou melhor|criou mais perigo em} {os escanteios|as bolas paradas|as faltas|as cobrancas}",
        "{algum|teve|saiu} gol de {bola parada|escanteio|falta|cobranca}",
        "{como|de que forma} {o xtimex|a xtimex|as equipes} {defendeu|defenderam|marcou|marcaram} {as bolas paradas|os escanteios}",
        "{os escanteios|as bolas paradas} {foram|viraram} {uma arma|importantes|perigosos} {para o xtimex|}",
    ],
    "gestao_placar": [
        "o xtimex deveria {continuar atacando|controlar o ritmo|recuar|segurar} depois de {abrir vantagem|fazer o gol|sair na frente}",
        "{como|de que forma} {o xtimex|a xtimex} {administrou|segurou|gerenciou} {a vantagem|o placar|o resultado}",
        "{o xtimex|a xtimex} {caiu|perdeu intensidade|piorou} {depois do gol|no segundo tempo|depois do intervalo|quando ficou na frente}",
        "{em qual|em que} {periodo|momento|parte do jogo} {o xtimex|a xtimex} foi mais {perigoso|vulneravel|forte|fraco}",
        "{quem|qual time} reagiu melhor {depois de sofrer o gol|ao placar|quando ficou atras}",
        "o {placar|resultado} mudou o comportamento {do xtimex|dos times|das equipes}",
    ],
    "comparar_times": [
        "{qual time|qual equipe|qual selecao|quem} foi {superior|melhor|mais forte} {no jogo|na partida|nesta partida|}{| e por que}",
        "o que {cada time|cada equipe|cada selecao} fez melhor {que o outro|que a outra|}",
        "{qual time|qual equipe} {impos|conseguiu impor} {seu estilo|o seu jogo|seu plano de jogo}",
        "{qual|que} foi a maior vantagem {tatica|do jogo} {do xtimex|da xtimex|de cada time}",
        "{compare|comparar|compara} os dois times{| nesse jogo| na partida}",
        "{qual time|qual equipe} executou melhor {o plano de jogo|o que treinou|sua estrategia}",
    ],
    "escolha_jogadores": [
        "{qual|que} jogador {do xtimex|} deveria {jogar mais|ter mais minutos|ser titular|sair do time|jogar mais avancado}",
        "{qual|que} jogador {esta sendo pouco aproveitado|produz menos que o esperado|contribui pouco|faz o trabalho invisivel}",
        "{qual|que} {combinacao de jogadores|dupla|trio} {funciona melhor|se completa|e mais forte} {no xtimex|}",
        "{quem|qual jogador} {gera mais chances para os companheiros|e mais util para buscar o gol|e mais util para segurar o resultado}",
        "{o xtimex|o time} deveria {jogar com dois atacantes|usar um volante mais defensivo|usar um meia mais ofensivo}",
        "{quem|qual jogador} {mais aparece|aparece pouco} {nas estatisticas|nos numeros} mas {poderia jogar mais|decide pouco}",
    ],
    "alvo_jogador": [
        "{qual|que} jogador {do xtimex|adversario|do rival} {e mais vulneravel|devo atacar|devo explorar|perde mais duelos|perde mais a bola}",
        "{qual|que} defensor {do xtimex|adversario|do rival} {sofre mais|tem mais dificuldade|perde mais no um contra um}",
        "{quem|qual jogador} {do xtimex|adversario} {deveria ser colocado em um contra um|esta com cartao e pode ser explorado|faz mais faltas}",
        "{quem e|qual e} o jogador mais importante {do xtimex|da xtimex|do rival} e como {reduzir|diminuir} a influencia dele",
        "{quais|quem sao os} {tres |}jogadores {do xtimex|adversarios} que merecem {mais atencao|atencao especial} no plano de jogo",
        "{qual|que} confronto individual {o treinador deveria provocar|devo buscar|e mais favoravel}",
    ],
    "dados_limites": [
        "{o que|quais aspectos} {nao da para|nao podem ser|nao e possivel} {avaliar|concluir|medir} com {esses dados|a base|os dados disponiveis}",
        "{tem|ha|existem} dados {suficientes|bastantes} para {afirmar|dizer|concluir} {isso|que dominou|essa conclusao}",
        "{quais numeros|o que} {sustentam|sustenta} {a analise|isso} e {o que e hipotese|o que e interpretacao}",
        "{a base|esse jogo|a fonte} tem {dados de eventos|coordenadas|lances|so estatisticas|so placar}",
        "{qual|que} {dado|metrica|informacao} {esta faltando|faltaria|seria mais util} para {responder|explicar}{| isso| melhor}",
        "{as fontes|os dados} {divergem|batem|sao oficiais}",
        "{da para|e possivel} medir {a velocidade|a distancia percorrida|o desgaste fisico|a intensidade|a altura da pressao}",
    ],
}

# Perguntas REAIS (como chegam do usuário), nunca usadas no treino — a prova honesta.
REAL_TEST: List[Tuple[str, str]] = [
    ("quem fez o gol e em que minuto da partida?", "gols"), ("Na final da Copa, quem fez os gols?", "gols"),
    ("como jogou aranda?", "jogador"), ("rabiot fez um bom jogo?", "jogador"), ("o messi jogou bem?", "jogador"),
    ("como jogou mbappe?", "jogador"), ("O QUE o messi poderia ter feito de melhor?", "jogador_melhorar"),
    ("porque o mbappe fez tantos gls?", "jogador_gols"),
    ("o que a françá deveria ter feito para anular o messi?", "anular_jogador"),
    ("a argentina ou a françá foram campeas?", "resultado"), ("quem ganhou nos penaltis?", "resultado"),
    ("que mudança tática deveria ter sido feita por cada time na prorrogação?", "ajuste_tatico"),
    ("qual setor mais deficiente da françá?", "defesa_fragil"), ("qual foi o maior defeito da argentina?", "erros_time"),
    ("onde o esztudiantes deveria ter ido melhor?", "erros_time"), ("o que o estudiantes errou?", "erros_time"),
    ("onde o palmeiras marcava pior?", "defesa_fragil"), ("o que o abel ferreira fez de diverente?", "tecnico"),
    ("nessa partida, o abel ferreira errou em que?", "tecnico"),
    ("o abel ferreira poderia ter suubstituido alguem e nao o fez?", "sub_faltou"),
    ("no proximo jogo, o que voce mudaria para o palmeiras criar mais?", "proximo_plano"),
    ("detalhe isso em palavrass então, de um veredito", "veredito"),
    ("onde o estudiantes deveria prestar maior atenção no intervalo?", "intervalo"),
    ("porque o palmeiras fez o gol?", "porque_resultado"), ("Palmeiras x Estudiantes: quem mais criou perigo?", "estatistica"),
    ("o palmeiras deveria ter trocado antes?", "substituicoes"), ("como isso poderia ter sido explorado?", "explorar"),
    ("nesse jogo, quem voce substituiria primeiro no estudiantes?", "sub_faltou"),
    ("quem foi o melhor em campo?", "melhor"), ("como foi o jogo?", "cenario"), ("quantos escanteios teve?", "estatistica"),
    ("qual foi o esquema do palmeiras?", "formacao"), ("quando é o próximo jogo do cruzeiro?", "calendario"),
    ("e o outro time?", "veredito"), ("quem marcou o segundo gol da argentina", "gols"),
    ("como parar o vini jr", "anular_jogador"), ("o rodri jogou?", "jogador"), ("quem venceu a final?", "resultado"),
    ("por que a frança perdeu?", "porque_resultado"), ("o que faltou pra argentina?", "erros_time"),
    ("onde a defesa do flamengo sofreu?", "defesa_fragil"), ("como atacar o botafogo?", "explorar"),
    ("o técnico do grêmio mexeu bem?", "substituicoes"), ("qual a posse de bola?", "estatistica"),
    ("quem foi melhor, messi ou mbappe?", "comparar_jogadores"), ("o que corrigir no segundo tempo?", "ajuste_tatico"),
    ("Argentina x France 2022: quais erros viraram chance do adversário?", "erros_chance"),
    ("Argentina x France 2022: quem errou mais passes?", "estatistica"),
]


# rodada 27r: perguntas da prova do seminário (final da Copa 2022) — NUNCA entram no treino, mesmo se a gramática as gerar
HELD_OUT: List[str] = [
    'qual seleção levantou a taça no fim das contas?',
    'como terminou a decisão por pênaltis?',
    'a frança perdeu nos pênaltis?',
    'quem marcou os gols da partida?',
    'em que minuto saiu o gol do di maria?',
    'me fala os gols da frança',
    'por que o mbappé conseguiu marcar três vezes?',
    'como foi a atuação do messi?',
    'o di maria jogou bem?',
    'como o griezmann jogou?',
    'quem foi o melhor jogador em campo?',
    'por que a argentina ganhou o título?',
    'o que a frança fez de errado?',
    'onde a defesa da frança mais sofreu?',
    'por qual lado dava para atacar a frança?',
    'como explorar a defesa argentina?',
    'quais substituições mudaram o jogo?',
    'faltou alguma troca na argentina?',
    'o que mudou do primeiro para o segundo tempo?',
    'qual foi o esquema tático das duas seleções?',
    'a argentina mereceu ganhar?',
    'como a frança deveria ter marcado o messi?',
    'o que o mbappé podia ter feito melhor?',
    'compare messi e mbappé',
    'que ajuste a frança fez para buscar o empate no fim?',
    'quem deu mais passes certos?',
    'quem finalizou mais vezes?',
    'quem perdeu a bola e deu chance ao adversário?',
    'resume o jogo pra mim',
    'como a frança deve jogar no próximo jogo para criar mais?',
    'qem fes os gols da argentina',
    'o mesi joogou bem?',
    'qual a velocidade máxima que o mbappé atingiu?',
    'quantos quilômetros o enzo fernández correu?',
]


def fold(text: str) -> str:
    t = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\- ]+", " ", t)).strip()


def expand(pattern: str) -> List[str]:
    parts = re.split(r"(\{[^}]*\})", pattern)
    opts = [p[1:-1].split("|") if p.startswith("{") else [p] for p in parts]
    return [re.sub(r"\s+", " ", "".join(c)).strip() for c in itertools.product(*opts)]


def typo(s: str, rng: random.Random) -> str:
    w = s.split()
    cand = [i for i, x in enumerate(w) if len(x) >= 4 and not x.startswith("x") and not x.endswith("x")]
    if not cand:
        return s
    i = rng.choice(cand)
    x = w[i]
    j = rng.randrange(1, len(x) - 1)
    op = rng.choice(("dup", "drop", "swap", "sub"))
    if op == "dup":
        x = x[:j] + x[j] + x[j:]
    elif op == "drop":
        x = x[:j] + x[j + 1:]
    elif op == "swap":
        x = x[:j - 1] + x[j] + x[j - 1] + x[j + 1:]
    else:
        x = x[:j] + rng.choice("aeiourstnlmcdp") + x[j + 1:]
    w[i] = x
    return " ".join(w)


def generate(per_intent: int = 320, typo_frac: float = .25, seed: int = 13) -> List[Tuple[str, str]]:
    """Gera os exemplos de treino (milhares). Determinístico pela semente."""
    rng = random.Random(seed)
    out: List[Tuple[str, str]] = []
    for intent, pats in GRAMMAR.items():
        pool: List[str] = []
        for p in pats:
            ex = expand(p)
            rng.shuffle(ex)
            pool.extend(ex[: max(8, per_intent // len(pats) + 4)])
        rng.shuffle(pool)
        pool = list(dict.fromkeys(pool))[:per_intent]
        for q in pool:
            out.append((q, intent))
            if rng.random() < typo_frac:
                out.append((typo(q, rng), intent))
    real = {fold(q) for q, _ in REAL_TEST} | {fold(q) for q in HELD_OUT}
    return [(q, y) for q, y in out if fold(q) not in real]


def mask(question: str, teams=(), players=(), coaches=(), sim: float = .84) -> str:
    """Troca nomes do jogo aberto pelos marcadores (xtimex, xjogadorx, xtecnicox). Tolera erro de digitação."""
    import difflib

    def parts(names):
        out = set()
        for n in names or ():
            for w in fold(n).split():
                if len(w) >= 4 and w not in _STOP:
                    out.add(w)
        return out

    tw, pw, cw = parts(teams), parts(players), parts(coaches)
    res, last = [], None
    for w in fold(question).split():
        tok = w
        if len(w) >= 4 and w not in _STOP:
            def hit(pool):
                return w in pool or any(difflib.SequenceMatcher(None, w, x).ratio() >= sim for x in pool)
            if hit(tw):
                tok = T
            elif hit(cw):
                tok = C
            elif hit(pw):
                tok = P
        if tok in (T, P, C) and tok == last:
            continue
        res.append(tok)
        last = tok
    return " ".join(res)


_STOP = set("""quem qual como onde quando porque para pelo pela jogo partida time times final gols melhor pior jogou
deveria poderia feito fazer errou erros sobre isso esse essa entao depois antes primeiro segundo tempo campo bola
mais menos muito pouco intervalo prorrogacao tecnico treinador jogador jogadores contra entre cada outro outra""".split())
