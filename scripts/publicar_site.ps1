# Rodada 27x — PUBLICA O PACOTE DO SITE A PARTIR DO PC (base núcleo + Scout + réguas + modelos + lake).
# Use com o app FECHADO. Pede o token do Hugging Face (com permissão de escrita) só nesta janela: ele não é salvo,
# não aparece na tela e não vai para o .env.
#
#   .\scripts\publicar_site.ps1              # monta e envia tudo (1ª vez e sempre que quiser o Scout novo no site)
#   .\scripts\publicar_site.ps1 -SoBase      # só a base (os artefatos já publicados continuam)
#   .\scripts\publicar_site.ps1 -SoEnviar    # não monta de novo: envia o pacote que já ficou pronto
#   .\scripts\publicar_site.ps1 -Conferir    # só confere se o token pode gravar no dataset (segundos)
#   .\scripts\publicar_site.ps1 -Anos 2      # base menor (estatísticas dos últimos 2 anos)
#   .\scripts\publicar_site.ps1 -Perfil A -Repo <dataset>   # site PÚBLICO: só fontes de licença aberta
param(
    [switch]$SoBase,
    [switch]$SoEnviar,
    [switch]$Conferir,
    [ValidateSet("A", "B")][string]$Perfil = "B",
    [int]$Anos = 3,
    [string]$Repo = "garrinchaps/tactical-intelligence-db"
)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
if (Test-Path ".\venv\Scripts\Activate.ps1") { . .\venv\Scripts\Activate.ps1 }

if (-not $env:HF_TOKEN) {
    $sec = Read-Host "Cole o token do Hugging Face (escrita) e aperte Enter" -AsSecureString
    $env:HF_TOKEN = [Runtime.InteropServices.Marshal]::PtrToStringAuto(
        [Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec))
}
$env:TIL_SITE_REPO = $Repo
$env:AUTO_SYNC = "0"

if ($Conferir) {
    $args_ = @("-m", "src.tools.site_pacote", "--conferir", "--repo", $Repo)
} elseif ($SoEnviar) {
    Write-Host "Enviando o pacote já pronto (sem montar de novo)..."
    $args_ = @("-m", "src.tools.site_pacote", "--so-enviar", "--repo", $Repo)
} else {
    Write-Host "1/2 Esperando o banco ficar livre (feche o app se estiver aberto)..."
    python -m src.tools.esperar_banco
    Write-Host "2/2 Montando e enviando o pacote do site (pode levar alguns minutos)..."
    $args_ = @("-m", "src.tools.site_pacote", "--enviar", "--anos", "$Anos", "--repo", $Repo, "--perfil", $Perfil)
    if ($SoBase) { $args_ += "--so-base" }
}
python @args_
$code = $LASTEXITCODE
Remove-Item Env:HF_TOKEN -ErrorAction SilentlyContinue
if ($code -eq 0 -and $Conferir) {
    Write-Host "Token e dataset conferidos." -ForegroundColor Green
} elseif ($code -eq 0) {
    Write-Host ""
    Write-Host "Pronto. O site baixa a versão nova sozinho em até 6 horas (ou ao reiniciar o app no Streamlit Cloud)." -ForegroundColor Green
} else {
    Write-Host "Algo falhou (código $code). Nada no site foi trocado pela metade: o manifest só muda no fim." -ForegroundColor Yellow
}
exit $code
