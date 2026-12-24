# Rodadas 30 e 31 — como testar no seu PC

Abra o PowerShell na pasta do laboratório (`C:\Users\MATHEUS\TACTICAL_INTELLIGENCE_LAB`) com o app FECHADO e rode,
um de cada vez:

```
git fetch origin claude/gifted-knuth-q93cbz
git checkout claude/gifted-knuth-q93cbz
git pull
.\venv\Scripts\Activate.ps1
streamlit run app.py
```

Quando quiser voltar para a versão de antes: `git checkout main`.

## O que olhar

1. **Menu do topo** — Escalação · Scout · Chat · Buscar · Comparar (o menu "por produtos" saiu).
2. **Scout → escolha o Cruzeiro → aba "🩻 Raio-X e reforços"** (abre sozinha):
   - cada posição com a situação A (estrutural) / B (melhoria) / C (só oportunidade) / D (sem necessidade) e o porquê;
   - o elenco da posição com titular, reserva, jovem, quem pode sair, contrato e se cai nos jogos grandes;
   - "O reforço precisa ser…" e os nomes conferidos pela equipe de agentes, com o motivo de cada um;
   - "Não sugeridos" (rival, ídolo de rival, acima da verba, fora da realidade do mercado) e "Barrados".
3. **Scout → aba "📰 Mercado e contratos"** — o que você me contou (Fagner sai, William renovou até 2027, Corinthians sem
   dinheiro, Palmeiras com ~€ 20 mi, Arana ídolo do Atlético…) está registrado como **"informado por você"**. Corrija,
   apague ou acrescente (status: oficial, confirmado, reportado, rumor…). Isso muda o Raio-X na hora.
4. **Chat** — pergunte:
   - "Que lateral direito o Cruzeiro deveria contratar?"
   - "Encontre três zagueiros para o Cruzeiro, com até 24 anos, melhores que as opções atuais em pelo menos duas
     características defensivas, até 5 milhões de euros, possibilidade realista"
   - depois: "Por que você recomendou?" · "E a alternativa mais barata?" · "Ele seria titular?"
   - abra "🤝 Como a equipe de agentes chegou a esta resposta" para ver a conversa entre os agentes.
5. **Página de qualquer jogador → Visão geral → "🔎 Relatório do olheiro"** — comparação com a liga, com os jogadores do
   mesmo país e idade, com o mundo, e a evolução temporada a temporada.

## Novidades da rodada 31

6. **Chat → "por que não o fulano?"** — depois de pedir reforços, pergunte "E o Vitinho do Botafogo?", "Por que não o
   Mauro Coronel?", "E o Arana?". A resposta usa a MESMA régua da lista e diz a primeira regra que barra (rival/ídolo de
   rival, posição, sem nota, idade, preço, fora da realidade do mercado, nível pedido pela posição, Fiscalizador) — ou
   "✅ passa" com a faixa em que ele entraria. Homônimos: ele escolhe pela posição pedida e pelas notas de mercado; se
   ainda houver dúvida, lista as opções com clube e pede para você dizer qual.
7. **Chat → "onde o Kaiki encaixaria?"** (scout reverso) — clubes do mercado em que ele melhora a posição, com o ganho,
   o patamar do elenco, rivalidade, fluxo real do mercado e o dinheiro ESTIMADO pela folha de valores. Também na página
   do jogador → Visão geral → "🧭 Onde ele seria reforço" (liga o botão "Calcular agora").
8. **Zagueiros com 2 vagas** — no Raio-X, a régua do zagueiro agora é o titular MAIS FRACO dos dois que ficam (é a vaga
   que o reforço disputa); "posição profunda" exige reservas além dos dois titulares.
9. **Faixas mais justas** — jovem que já está no nível do titular aparece como "🌱⭐ Jovem que já está no nível do
   titular" (não "para desenvolver"); quem é +2 sobre o titular E melhor que os atuais em 2+ características da posição
   entra como "⭐ Pronto — perfil que o elenco não tem".

## O que me mandar de volta

O que gostou, o que não gostou, e principalmente: **nomes que o Raio-X errou** (quem saiu e aparece, quem chegou e não
aparece, reforço absurdo para o clube). Cada caso vira regra e teste.
