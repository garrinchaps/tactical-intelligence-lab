# Rodada 23 — roda TUDO o que ficou faltando, em ordem, com o app FECHADO. Pode rodar de novo quando quiser:
# cada etapa continua de onde parou e não baixa de novo o que já veio.
#
#   .\scripts\atualizar_tudo.ps1            # tudo (pode levar de 30 min a algumas horas na 1ª vez)
#   .\scripts\atualizar_tudo.ps1 -Rapido    # só código + resultados recentes + Scout (uns 10–20 min)
#   .\scripts\atualizar_tudo.ps1 -Tudo      # força TODAS as etapas, mesmo as feitas há pouco
#
# Rodada 27: cada etapa lembra quando foi feita (data\atualizacao_passos.json) e só roda quando VENCE — elencos e
# calendário de base 1×/semana, estatísticas e Rankings 1×/dia, Scout a cada 6 h, dependências só quando o
# requirements.txt muda. Rodar de novo no mesmo dia leva poucos minutos.

param([switch]$Rapido, [switch]$Tudo, [switch]$SemCodigoNovo)

$ErrorActionPreference = "Continue"
Set-Location (Split-Path -Parent $PSScriptRoot)
$py = ".\venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "python" }

$busy = Get-NetTCPConnection -LocalPort 8501 -State Listen -ErrorAction SilentlyContinue
if ($busy) { Write-Host "Feche o app (porta 8501 ocupada) e rode de novo: o banco aceita um gravador por vez." -ForegroundColor Yellow; exit 1 }

# rodada 25c: "database is locked" em todas as etapas = outro processo DO LABORATÓRIO gravando ao mesmo tempo (processo
# de fundo que sobrou do app, ou a atualização automática agendada). 1) marca que a atualização manual está rodando
# (as tarefas automáticas e o processo de fundo saem do caminho); 2) encerra só os Python DESTA pasta; 3) espera o
# banco ficar livre.
New-Item -ItemType Directory -Force -Path data | Out-Null
Set-Content -Path data\atualizacao_manual.lock -Value $PID
$proj = (Get-Location).Path
$mine = Get-CimInstance Win32_Process -Filter "Name like 'python%'" -ErrorAction SilentlyContinue |
    Where-Object { $_.ProcessId -ne $PID -and $_.CommandLine -and ($_.CommandLine -like "*$proj*" -or $_.CommandLine -match "src\.(data_hub|tools|scout)\.") }
foreach ($p in $mine) {
    Write-Host ("Encerrando processo de fundo do laboratório (PID {0})" -f $p.ProcessId) -ForegroundColor DarkYellow
    Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
}
& $py -m src.tools.esperar_banco --max 300
if ($LASTEXITCODE -ne 0) { Remove-Item data\atualizacao_manual.lock -ErrorAction SilentlyContinue; exit 1 }

# rodada 28t (TIL-011/019): cada etapa termina com um ESTADO honesto, e o resumo no fim não diz "Tudo pronto" quando
# algo falhou. Código de saída: 0 = concluído (com dados) · 3 = sem novidades/desativado · outro = falhou.
$global:Resumo = @()
function Step($title, [scriptblock]$cmd, [string]$name = "", [double]$every = 0) {
    $t = Get-Date
    Write-Host ""
    Write-Host "==> $title" -ForegroundColor Cyan
    if ($name -and $every -gt 0 -and -not $Tudo) {
        & $py -m src.tools.passos --vencido $name --horas $every
        if ($LASTEXITCODE -eq 10) { $global:Resumo += [pscustomobject]@{Etapa=$title; Estado="PULADA (feita há pouco)"}; return }
    }
    $global:LASTEXITCODE = 0
    & $cmd
    $code = $LASTEXITCODE
    if ($code -eq 3) { $estado = "SEM NOVIDADES"; Write-Host "    (nada novo veio desta etapa — não aumentou a cobertura)" -ForegroundColor DarkYellow }
    elseif ($code -eq 5) { $estado = "DESATIVADA"; Write-Host "    (fonte desligada na configuração — nada foi pedido)" -ForegroundColor DarkYellow }
    elseif ($code -eq 6) { $estado = "REJEITADA"; Write-Host "    (a fotografia nova não passou na validação — a anterior continua em uso)" -ForegroundColor DarkYellow }
    elseif ($code -eq 4) { $estado = "BLOQUEADA PELA FONTE"; Write-Host "    (a fonte recusou os pedidos — nada veio; tenta de novo na próxima vez)" -ForegroundColor DarkYellow }
    elseif ($code -eq 9) { $estado = "CONCLUÍDA COM ERROS"; Write-Host "    (veio dado, mas muitos pedidos falharam — a etapa roda de novo na próxima vez)" -ForegroundColor DarkYellow }
    elseif ($code -and $code -ne 0) { $estado = "FALHOU (código $code)"; Write-Host "    FALHOU (código $code) — sigo para a próxima etapa independente" -ForegroundColor Red }
    else { $estado = "CONCLUÍDA" }
    if ($name -and ($code -eq 0 -or $code -eq 3)) { & $py -m src.tools.passos --feito $name | Out-Null }
    $global:Resumo += [pscustomobject]@{Etapa=$title; Estado=$estado}
    Write-Host ("    {0} em {1:N0} s" -f $estado, ((Get-Date) - $t).TotalSeconds)
}

try {
    # rodada 28t (TIL-011): sem código novo, as etapas seguintes rodariam o código VELHO (foi assim que
    # "python -m src.data_hub.minutes" deu "No module named": o pull tinha abortado). Nada local é apagado.
    Write-Host ""
    Write-Host "==> 1. Código novo do GitHub" -ForegroundColor Cyan
    $antes = (git rev-parse HEAD) 2>$null
    git pull --ff-only
    $pullCode = $LASTEXITCODE
    if ($pullCode -ne 0) {
        Write-Host ""
        Write-Host "CÓDIGO NÃO ATUALIZADO — o git pull foi recusado. Arquivos com alteração local:" -ForegroundColor Red
        git status --short --untracked-files=no
        Write-Host "Nada foi apagado. Para guardar essas alterações e puxar o código novo:" -ForegroundColor Yellow
        Write-Host "    git stash push -m antes-do-pull -- <arquivos acima>" -ForegroundColor Yellow
        Write-Host "    git pull --ff-only" -ForegroundColor Yellow
        Write-Host "e rode este script de novo. (Para seguir mesmo assim com o código antigo: -SemCodigoNovo)" -ForegroundColor Yellow
        if (-not $SemCodigoNovo) { throw "CÓDIGO NÃO ATUALIZADO" }
        $global:Resumo += [pscustomobject]@{Etapa="1. Código novo do GitHub"; Estado="FALHOU — rodando com o código ANTIGO"}
    } else {
        $depois = (git rev-parse HEAD) 2>$null
        $global:Resumo += [pscustomobject]@{Etapa="1. Código novo do GitHub"; Estado=$(if ($antes -eq $depois) {"JÁ ESTAVA EM DIA"} else {"ATUALIZADO"})}
    }
    Step "2. Dependências (só quando o requirements.txt muda)" { & $py -m src.tools.passos --mudou requirements.txt; if ($LASTEXITCODE -eq 0 -or $Tudo) { & $py -m pip install -q -r requirements.txt } else { Write-Host "    pulado: requirements.txt igual"; $global:LASTEXITCODE = 0 } }
    Step "3. Limpeza (caches, fotografias antigas, registros grandes, temporários; banco otimizado sem apagar dados)" { & $py -m src.tools.limpeza } "limpeza" 24
    Step "4. Índices de velocidade do banco (só cria os que faltam)" { & $py -m src.tools.criar_indices } "indices_r27s" 168
    Step "5. Resultados dos dias que faltam + detalhes desses jogos" { & $py -c "from src.tools.sync_silencioso import catch_up; r = catch_up(); print(r); raise SystemExit(0 if r.get('estado') == 'CONCLUÍDO COM DADOS' else 3)" }
    if (-not $Rapido) {
        # rodada 28r: a FotMob fechou a API (HTTP 401 desde 12/2026) — as etapas dela só perdiam tempo. A ESPN é a fonte
        # dos jogos novos: resultados, estatísticas, escalações, números por jogador, narração e ficha Opta.
        Step "6. ESPN: resultados e próximos jogos do ano (todas as ligas)" { & $py -m src.data_hub.sync --only espn_temporada } "espn_temporada_r28r" 12
        Step "6b. ESPN: elencos atuais e lesões (1x por semana)" { & $py -m src.data_hub.sync --only espn_elencos } "espn_elencos_r28r" 168
        Step "6c. Idade de quem ainda não tem (Wikidata, nomes únicos; até 3.000 por vez)" { & $py -m src.data_hub.sources.wikidata --limite 3000 } "idades_wikidata" 72
        Step "7. ESPN: estatísticas, escalações e números por jogador (retomável)" { & $py -m src.data_hub.sync --only espn_resumos --limite 3000 } "espn_resumos_r28r" 20
        Step "8. ESPN: narração lance a lance (chances criadas, mapa de chutes)" { & $py -m src.data_hub.sync --only espn_narracao --limite 3000 } "espn_narracao_r28r" 20
        Step "9. ESPN: ficha Opta completa, xG e lances (os jogos mais recentes primeiro)" { & $py -m src.data_hub.sync --only espn_detalhes --limite 400 } "espn_detalhes_r28r" 20
        Step "9b. Minutos pela súmula (sem eles o jogador some do Scout e dos Rankings)" { & $py -m src.data_hub.minutes } "minutos_r28r" 20
        Step "10. Apelidos de times entre fontes" { & $py -m src.data_hub.team_alias } "apelidos" 24
        Step "11. Rankings (avaliação de jogadores)" { & $py -m src.scout.evaluation } "rankings_r27c" 20
    }
    Step "11b. Assistente: refazer o entendimento das perguntas (intenções novas)" { & $py -m src.intelligence.lab_ai.intent_nn --treinar } "intencoes_r27r" 168
    Step "12. Scout: fotografia COMPLETA do mercado (todas as ligas baixadas; 15-40 min)" { & $py -m src.scout.snapshot } "scout_v34" 24
    Step "13. Cobertura do Scout por liga (docs\COBERTURA_SCOUT.md)" { & $py -m src.tools.cobertura_scout } "cobertura" 168
    Step "14. Tamanho que a base núcleo teria (só informa)" { & $py -m src.tools.publicar_nucleo --tamanho } "nucleo" 168
    Step "15. Atualização automática sem janela (ao ligar, a cada 3 h e às 6h) — agendada no fim para não disputar o banco" { powershell -ExecutionPolicy Bypass -File .\scripts\agendar_atualizacao.ps1 } "agendar" 168
} catch {
    $global:Resumo += [pscustomobject]@{Etapa="(parada)"; Estado="$_"}
} finally {
    Remove-Item data\atualizacao_manual.lock -ErrorAction SilentlyContinue   # libera as tarefas automáticas
}
Write-Host ""
Write-Host "Resumo:" -ForegroundColor Cyan
$global:Resumo | Format-Table -AutoSize | Out-String | Write-Host
$falhas = @($global:Resumo | Where-Object { $_.Estado -like "FALHOU*" -or $_.Etapa -eq "(parada)" })
if ($falhas.Count -gt 0) {
    Write-Host ("Terminou com {0} etapa(s) com problema (veja acima). O app abre com o que já existe: streamlit run app.py" -f $falhas.Count) -ForegroundColor Yellow
    exit 1
}
Write-Host "Tudo pronto. Abra o app: streamlit run app.py" -ForegroundColor Green
