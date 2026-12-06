# Rodada 27z — DEIXA O PC PERFEITO EM UM COMANDO (app FECHADO). Junta, em ordem: preservação dos seus arquivos locais,
# código novo (main), dependências, limpeza do disco, atualização completa da base, Scout e IA, compactação do banco (se
# couber), atualização automática, diagnóstico e, se você quiser, a publicação do site.
#
#   ...\deixar_perfeito.ps1 -Projeto <pasta> -Simular   # SÓ MOSTRA o que faria (nada muda)
#   ...\deixar_perfeito.ps1 -Projeto <pasta>            # faz tudo (pede para digitar CONTINUAR)
#   opções: -SemSite  -Rapido (atualização curta)  -Testar (roda os testes)  -Sim (não pergunta CONTINUAR)
#
# Rodada 27z-b (revisão do ChatGPT na Mesa): ANTES de qualquer comando git, o script:
#   1. copia TODOS os arquivos modificados e não rastreados para backups\antes_main_<data>\ (+ alteracoes.patch);
#   2. cria o ramo backup/antes-main-<data> no commit atual (commits locais nunca se perdem);
#   3. guarda as modificações em "git stash" SEM -u: arquivos não rastreados ficam no disco, onde estão.
# Arquivos ignorados pelo git (.env, bancos *.db, data/lake, backups\) NUNCA são tocados pelo git. Se a troca para a main
# esbarrar num arquivo seu, o script PARA sem forçar nada. Como desfazer: docs\CHEGAR_EM_CASA.md, parte D.

param([string]$Projeto = "", [switch]$SemSite, [switch]$Rapido, [switch]$Testar, [switch]$Simular, [switch]$Sim)

$ErrorActionPreference = "Continue"
if (-not $Projeto) { $Projeto = Split-Path -Parent $PSScriptRoot }
$Projeto = (Resolve-Path $Projeto).Path
if (-not (Test-Path (Join-Path $Projeto ".git"))) { Write-Host "Não achei o projeto em $Projeto (use -Projeto <pasta>)." -ForegroundColor Red; exit 1 }

# roda a partir de uma cópia fora do projeto: a troca de versão nunca mexe no script que está rodando
$here = (Resolve-Path $PSCommandPath).Path
if ($here.StartsWith($Projeto, [StringComparison]::OrdinalIgnoreCase)) {
    $tmp = Join-Path $env:TEMP "til_deixar_perfeito.ps1"
    Copy-Item $here $tmp -Force
    $fw = @("-ExecutionPolicy", "Bypass", "-File", $tmp, "-Projeto", $Projeto)
    foreach ($k in "SemSite", "Rapido", "Testar", "Simular", "Sim") { if ((Get-Variable $k).Value) { $fw += "-$k" } }
    powershell @fw
    exit $LASTEXITCODE
}

Set-Location $Projeto
$py = ".\venv\Scripts\python.exe"
$inicio = Get-Date
$stamp = Get-Date -Format "yyyyMMdd_HHmmss"

function Titulo($t) { Write-Host ""; Write-Host "==================== $t ====================" -ForegroundColor Cyan }
function Livre() {
    try { $d = Get-PSDrive -Name ((Get-Item $Projeto).PSDrive.Name); return [math]::Round($d.Free / 1GB, 1) } catch { return $null }
}

Titulo "0. Conferências"
if (Get-NetTCPConnection -LocalPort 8501 -State Listen -ErrorAction SilentlyContinue) {
    Write-Host "O app está aberto (porta 8501). Feche a janela do app e rode de novo." -ForegroundColor Yellow; exit 1
}
$branch = (git rev-parse --abbrev-ref HEAD).Trim()
$head = (git rev-parse --short HEAD).Trim()
$mod = @(git ls-files -m)
$novos = @(git ls-files -o --exclude-standard)
$antes = Livre
Write-Host "Projeto: $Projeto"
Write-Host "Versão atual: $branch · $head"
Write-Host "Arquivos seus modificados: $($mod.Count) · novos (não rastreados): $($novos.Count) · espaço livre: $antes GB"
foreach ($f in ($mod + $novos | Select-Object -First 40)) { Write-Host "   - $f" }

Write-Host ""
Write-Host "O script vai, nesta ordem:" -ForegroundColor White
Write-Host "  1. copiar os $($mod.Count + $novos.Count) arquivos acima para backups\antes_main_$stamp e criar o ramo backup/antes-main-$stamp"
Write-Host "  2. encerrar só os Python deste laboratório e pausar as tarefas automáticas do laboratório"
Write-Host "  3. trocar para a main (modificações vão para o stash; arquivos novos ficam no disco) e instalar dependências"
Write-Host "  4. limpar o disco: caches, temporários, registros grandes, respostas antigas; cópias do banco SÓ se você digitar SIM"
Write-Host "  5. atualizar base, Scout e IA (atualizar_tudo.ps1)   6. compactar o banco se couber   7. religar as tarefas"
Write-Host "  O banco principal, o .env, data\lake e os backups não são apagados nem alterados pelo git."

if ($Simular) {
    Titulo "SIMULAÇÃO — o que a limpeza apagaria (nada muda)"
    if (Test-Path $py) { & $py -m src.tools.limpeza --simular --respostas-velhas }
    Write-Host ""; Write-Host "Simulação terminada. Nada foi alterado." -ForegroundColor Green
    exit 0
}
if (-not $Sim) {
    $ok = Read-Host "Digite CONTINUAR para começar (qualquer outra coisa cancela)"
    if ($ok.Trim().ToUpper() -ne "CONTINUAR") { Write-Host "Cancelado. Nada foi alterado."; exit 0 }
}

Titulo "1. Guardando os seus arquivos locais"
$keep = Join-Path $Projeto "backups\antes_main_$stamp"
New-Item -ItemType Directory -Force -Path $keep | Out-Null
foreach ($f in ($mod + $novos)) {
    $dst = Join-Path $keep $f
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $dst) | Out-Null
    Copy-Item -LiteralPath $f -Destination $dst -Force -ErrorAction SilentlyContinue
}
git diff HEAD --output="$(Join-Path $keep 'alteracoes.patch')"
Set-Content -Path (Join-Path $keep "LEIA-ME.txt") -Value @("Cópia feita antes de trocar para a main.", "Versão anterior: $branch $head",
    "Ramo de segurança: backup/antes-main-$stamp", "Modificados: $($mod.Count) · novos: $($novos.Count)")
git branch "backup/antes-main-$stamp" HEAD
Write-Host "Cópia em $keep · ramo backup/antes-main-$stamp criado."

Titulo "2. Parando o que roda escondido"
$mine = Get-CimInstance Win32_Process -Filter "Name like 'python%'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -and ($_.CommandLine -like "*$Projeto*" -or $_.CommandLine -match "src\.(data_hub|tools|scout|intelligence)\.") }
foreach ($p in $mine) {
    Write-Host ("Encerrando processo do laboratório (PID {0})" -f $p.ProcessId) -ForegroundColor DarkYellow
    Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
}
# só as tarefas do laboratório (TacticalLab*); voltam no passo 7, já na versão nova
powershell -ExecutionPolicy Bypass -File .\scripts\agendar_atualizacao.ps1 -Remover | Out-Null
Write-Host "Atualizações automáticas pausadas até o fim."

Titulo "3. Código novo (main)"
git fetch origin main
if ($mod.Count -gt 0) { git stash push -m "antes-deixar-perfeito-$stamp" }
if ($branch -ne "main") {
    git checkout main
    if ($LASTEXITCODE -ne 0) {
        Write-Host "A troca para a main parou (provavelmente um arquivo seu tem o mesmo nome de um arquivo da main)." -ForegroundColor Red
        Write-Host "Nada foi forçado. Seus arquivos estão no disco e em $keep. Mande esta tela para o Claude." -ForegroundColor Red
        powershell -ExecutionPolicy Bypass -File .\scripts\agendar_atualizacao.ps1 | Out-Null
        exit 1
    }
}
git merge --ff-only origin/main
if ($LASTEXITCODE -ne 0) {
    Write-Host "A main do PC tem commits que o GitHub não tem; não juntei nada à força. Mande esta tela para o Claude." -ForegroundColor Red
    exit 1
}
if (-not (Test-Path $py)) {
    Write-Host "Criando o ambiente do Python (venv) — só na 1ª vez..." -ForegroundColor DarkYellow
    python -m venv venv
}
& $py -m pip install -q --upgrade pip
& $py -m pip install -q -r requirements.txt
Write-Host ("Versão agora: " + (git log -1 --format="%h %s"))

Titulo "4. Limpeza do disco (sem apagar dado de futebol)"
Write-Host "Cópias do banco só saem se você digitar SIM para cada uma. Na dúvida, aperte Enter (não apaga)."
& $py -m src.tools.limpeza --respostas-velhas --apagar-copias
Write-Host "Espaço livre agora: $(Livre) GB"

Titulo "5. Atualização completa da base, Scout e IA (pode levar horas na 1ª vez)"
$args_ = @("-ExecutionPolicy", "Bypass", "-File", ".\scripts\atualizar_tudo.ps1")
if ($Rapido) { $args_ += "-Rapido" }
powershell @args_

Titulo "6. Compactar o banco (só se houver espaço; senão ele avisa e pula)"
& $py -m src.tools.limpeza --vacuum --sem-computador

Titulo "7. Atualização automática (ao ligar, a cada 3 h e às 6h, sem janela)"
powershell -ExecutionPolicy Bypass -File .\scripts\agendar_atualizacao.ps1

if ($Testar) {
    Titulo "Testes"
    & $py -m pytest -q
}

Titulo "8. Diagnóstico de velocidade"
& $py -m src.tools.diagnostico_lentidao
Write-Host "Relatório salvo em data\diagnostico_lentidao.txt"

if (-not $SemSite) {
    Titulo "9. Site (o app sem o seu PC)"
    $r = Read-Host "Você já criou o token de ESCRITA do Hugging Face e o secret HF_TOKEN no GitHub? (S/N)"
    if ($r.Trim().ToUpper() -eq "S") {
        powershell -ExecutionPolicy Bypass -File .\scripts\publicar_site.ps1
    } else {
        Write-Host "Tudo bem: siga a parte C de docs\CHEGAR_EM_CASA.md quando quiser." -ForegroundColor Yellow
    }
}

Write-Host ""
Write-Host ("Pronto em {0:N0} min. Espaço livre: antes {1} GB · agora {2} GB." -f ((Get-Date) - $inicio).TotalMinutes, $antes, (Livre)) -ForegroundColor Green
Write-Host "Seus arquivos de antes: $keep (e o ramo backup/antes-main-$stamp)." -ForegroundColor Green
Write-Host "Reinicie o PC. Depois, para usar: .\venv\Scripts\Activate.ps1 e streamlit run app.py" -ForegroundColor Green
