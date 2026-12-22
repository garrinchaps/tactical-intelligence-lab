# Rodada 29 — Vitrine pública + área autenticada, navegação por produtos e segurança (Agente 10+12)

## O pedido
Site PÚBLICO (abre sem login, funciona no celular) sem violar licenças: hoje o site é perfil B (ESPN/FotMob/
Transfermarkt, uso pessoal) e todo ele fica atrás da senha.

## O que foi feito
1. **Vitrine** (`TIL_VITRINE=1`, padrão desligada) — `src/ui/vitrine.py` (configuração e rota, função pura `route`),
   `src/ui/pages/vitrine.py` (páginas), `app.py` (rota decidida ANTES do `gate.require`; a página pública desenha e
   `return` — nunca chega ao `prefetch`/`first_run_gate`/pré-aquecimento).
   - Páginas públicas: **Início** (o que é, o que faz por produto com selo "exige login"/"aberto", como trabalhamos,
     exemplos, como pedir acesso — contato opcional `TIL_VITRINE_CONTATO`), **Academia** (metodologia, glossário de
     `src/ui/glossary.py`, tabela de fontes e licenças de `license_policy.REGISTRY`, crédito do Wyscout),
     **Cobertura** (contagens por fonte e competição, com licença de cada fonte), **Demonstração** (resultados só de
     openfootball/intl/Wyscout, com crédito e link).
   - Sem a base privada: tudo vem de `public/vitrine_publica.json`, gerado por `python -m src.tools.vitrine_publica`
     (contagens + até 30 resultados de fontes ALLOW/ATTRIB), saneado ao gerar e ao ler. O `site_estado.json` do robô
     foi conferido: ele fica no diretório de trabalho do GitHub Actions e não chega ao app sem a base, por isso o
     arquivo próprio. Arquivo ausente/inválido → "ainda não publicado" (nenhum número inventado).
   - Anônimo pedindo tela privada (`?v=scout`, `/scout`, `/entrar`, botão "Entrar") → aviso "Esta área exige login" +
     "← Voltar à vitrine" + o formulário de sempre (senha ou contas). Depois do login, o app completo.
   - `gate.authenticated()` (só leitura: sessão, cookie da senha, cookie da conta, volta do Google).
2. **Menu por produtos** (`src/ui/products.py`): TIL Intelligence (Assistente, Buscar) · Scout · MatchLab (Comparar) ·
   SquadLab (Escalação) · DataLab (Dados & Fontes) · Academia (Academia, Cobertura, Demonstração, Início). Produto com
   uma página = link direto; com várias = popover. Rotas e `url_path` intactos (`nav.sync_url` igual).
   Validação com o que existe: **Recrutamento não tem tela própria** (janela de transferências, sugestões e dossiê
   estão dentro do Scout — dito na dica do link); MatchLab só tem o Comparar no menu (o jogo abre pela Busca; o
   pré-jogo está no SquadLab).
3. **Segurança/LGPD**: `docs/TIL_SECURITY_AND_PRIVACY.md` (checklist ASVS 5.0 com evidência, LGPD, passos do dono,
   riscos). Correção: apagar uma conta apaga também as tentativas de login guardadas com o e-mail (`accounts.delete`).
4. **Testes** `tests/test_r29_vitrine.py` (55): rota pura, configuração inválida = fechada, gerar/ler/sanear o arquivo
   público, independência do modo da API, páginas públicas sem import da base, e o app.py REAL pelo AppTest com
   espiões em `prefetch`/`_boot_download`/`first_run_gate`/`warmup` (anônimo com e sem vitrine, `?v=` privado, senha
   errada, login, modo contas), `gate.authenticated`, produtos, LGPD.
5. **Prints** (dados FICTÍCIOS, faixa amarela "DADOS FICTÍCIOS" na tela) em `docs/evidencias/r29/`: início, academia,
   cobertura, demonstração e login pedido por `?v=scout`, em 1280 px e 390 px. Sem rolagem lateral nas duas larguras;
   uma partida "ESPN" colocada de propósito no arquivo de teste não aparece. No celular a barra de links da vitrine
   passou a quebrar em linha (`st.container(horizontal=True)`); antes se sobrepunha ao logo.
6. Docs: `docs/PUBLICAR_SITE.md` (seção "Site público com vitrine", passos do dono), `docs/LICENCAS.md` (Regra 3).

## O que NÃO foi feito / limites
- Não testado no Streamlit Cloud real (depende de o dono ligar "This app is public" e pôr `TIL_VITRINE=1`).
- `public/vitrine_publica.json` não foi gerado: a base real está no PC. Até o dono gerar e fazer o commit, Cobertura e
  Demonstração dizem "ainda não publicado".
- Cookies continuam sem `HttpOnly` e o app não controla cabeçalhos HTTP (limitação do Streamlit).
- Prints do menu por produtos com login não foram tirados (sem base no ambiente; o menu foi conferido pelo AppTest:
  links Assistente, Buscar, Scout, MatchLab, SquadLab, DataLab, Academia…, sem exceção).
- Demonstração com lances Wyscout (CC BY) não foi feita: exigiria publicar lances; só resultados por enquanto.
