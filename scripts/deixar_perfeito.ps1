# Rodada 27z — DEIXA O PC PERFEITO EM UM COMANDO (app FECHADO). Junta, em ordem, tudo o que antes era pedido aos poucos:
# limpeza do disco, código novo, dependências, atualização completa da base, Scout, IA, compactação do banco
# (se couber), atualização automática, diagnóstico e, se você quiser, a publicação do site.
#
#   powershell -ExecutionPolicy Bypass -File .\scripts\deixar_perfeito.ps1             # tudo
#   powershell -ExecutionPolicy Bypass -File .\scripts\deixar_perfeito.ps1 -SemSite    # tudo menos o site
#   powershell -ExecutionPolicy Bypass -File .\scripts\deixar_perfeito.ps1 -Rapido     # atualização rápida (10–20 min)
#   powershell -ExecutionPolicy Bypass -File .\scripts\deixar_perfeito.ps1 -Testar     # + roda os testes no fim
#
# Pode rodar de novo quando quiser: cada etapa continua de onde parou. Nenhum dado de futebol é apagado.

param([switch]$SemSite, [switch]$Rapido, [switch]$Testar)

$ErrorActionPreference = "Continue"
Set-Location (Split-Path -Parent $PSScriptRoot)
$proj = (Get-Location).Path
$py = ".\venv\Scripts\python.exe"
$inicio = Get-Date

function Titulo($t) { Write-Host ""; Write-Host "==================== $t ====================" -ForegroundColor Cyan }
function Livre() {
    try { $d = Get-PSDrive -Name ((Get-Item $proj).PSDrive.Name); return [math]::Round($d.Free / 1GB, 1) } catch { return $null }
}

Titulo "0. Conferências"
if (Get-NetTCPConnection -LocalPort 8501 -State Listen -ErrorAction SilentlyContinue) {
    Write-Host "O app está aberto (porta 8501). Feche a janela do app e rode de novo." -ForegroundColor Yellow; exit 1
}
if (-not (Test-Path $py)) {
    Write-Host "Criando o ambiente do Python (venv) — só na 1ª vez..." -ForegroundColor DarkYellow
    python -m venv venv
    if (-not (Test-Path $py)) { Write-Host "Não consegui criar o venv. O Python está instalado?" -ForegroundColor Red; exit 1 }
}
$antes = Livre
Write-Host "Espaço livre no disco do programa: $antes GB"

Titulo "1. Parando o que roda escondido"
$mine = Get-CimInstance Win32_Process -Filter "Name like 'python%'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -and ($_.CommandLine -like "*$proj*" -or $_.CommandLine -match "src\.(data_hub|tools|scout|intelligence)\.|streamlit") }
foreach ($p in $mine) {
    Write-Host ("Encerrando processo do laboratório (PID {0})" -f $p.ProcessId) -ForegroundColor DarkYellow
    Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
}
# tira as tarefas automáticas durante a preparação (voltam no passo 6, já na versão nova)
powershell -ExecutionPolicy Bypass -File .\scripts\agendar_atualizacao.ps1 -Remover | Out-Null
Write-Host "Atualizações automáticas pausadas até o fim."

Titulo "2. Código novo (branch main)"
$branch = (git rev-parse --abbrev-ref HEAD).Trim()
if ($branch -ne "main") {
    git fetch origin main
    git checkout main
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Há mudanças locais impedindo a troca; guardando-as num 'stash' (nada é perdido)." -ForegroundColor DarkYellow
        git stash push -m "antes-deixar-perfeito"
        git checkout main
    }
}
git pull --ff-only origin main
& $py -m pip install -q --upgrade pip
& $py -m pip install -q -r requirements.txt
Write-Host ("Versão: " + (git log -1 --format="%h %s"))

Titulo "3. Limpeza geral do disco (sem apagar dado de futebol)"
Write-Host "Respostas antigas já gravadas, cópias repetidas do banco (pede SIM), caches, temporários, registros grandes."
& $py -m src.tools.limpeza --respostas-velhas --apagar-copias
Write-Host "Espaço livre agora: $(Livre) GB"

Titulo "4. Atualização completa da base, Scout e IA (pode levar horas na 1ª vez)"
$args_ = @("-ExecutionPolicy", "Bypass", "-File", ".\scripts\atualizar_tudo.ps1")
if ($Rapido) { $args_ += "-Rapido" }
powershell @args_

Titulo "5. Compactar o banco (só se houver espaço; senão ele avisa e pula)"
& $py -m src.tools.limpeza --vacuum --sem-computador

Titulo "6. Atualização automática (ao ligar, a cada 3 h e às 6h, sem janela)"
powershell -ExecutionPolicy Bypass -File .\scripts\agendar_atualizacao.ps1

if ($Testar) {
    Titulo "7. Testes"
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
        Write-Host "Falta só: rodar o site-branch.yml no GitHub e publicar no Streamlit (docs\CHEGAR_EM_CASA.md, parte C)." -ForegroundColor Green
    } else {
        Write-Host "Tudo bem: siga a parte C de docs\CHEGAR_EM_CASA.md quando quiser e rode depois:" -ForegroundColor Yellow
        Write-Host "  powershell -ExecutionPolicy Bypass -File .\scripts\publicar_site.ps1"
    }
}

$depois = Livre
Write-Host ""
Write-Host ("Pronto em {0:N0} min. Espaço livre: antes {1} GB · agora {2} GB." -f ((Get-Date) - $inicio).TotalMinutes, $antes, $depois) -ForegroundColor Green
Write-Host "Reinicie o PC (libera a memória). Depois, para usar: .\venv\Scripts\Activate.ps1 e streamlit run app.py" -ForegroundColor Green
