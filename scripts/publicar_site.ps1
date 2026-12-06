# Rodada 27x — PUBLICA O PACOTE DO SITE A PARTIR DO PC (base núcleo + Scout + réguas + modelos + lake).
# Use com o app FECHADO. Pede o token do Hugging Face (com permissão de escrita) só nesta janela: ele não é salvo,
# não aparece na tela e não vai para o .env.
#
#   .\scripts\publicar_site.ps1              # monta e envia tudo (1ª vez e sempre que quiser o Scout novo no site)
#   .\scripts\publicar_site.ps1 -SoBase      # só a base (os artefatos já publicados continuam)
#   .\scripts\publicar_site.ps1 -SoEnviar    # não monta de novo: envia o pacote que já ficou pronto
#   .\scripts\publicar_site.ps1 -Conferir    # só confere se o token pode gravar no dataset (segundos)
#   .\scripts\publicar_site.ps1 -Anos 2      # base menor (estatísticas dos últimos 2 anos)
#   .\scripts\publicar_site.ps1 -MaxMB 800   # teto da base no site (padrão 1000 MB: o plano grátis não aguenta 3 GB)
#   .\scripts\publicar_site.ps1 -Perfil A -Repo <dataset>   # site PÚBLICO: só fontes de licença aberta
param(
    [switch]$SoBase,
    [switch]$SoEnviar,
    [switch]$Conferir,
    [ValidateSet("A", "B")][string]$Perfil = "B",
    [int]$Anos = 3,
    [int]$MaxMB = 1000,
    [string]$Repo = "garrinchaps/tactical-intelligence-db"
)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
if (Test-Path ".\venv\Scripts\Activate.ps1") { . .\venv\Scripts\Activate.ps1 }

if (-not $env:HF_TOKEN) {
    # Rodada 28e: Ctrl+V na caixa de senha do PowerShell cola UM caractere de controle (aparecia "*" só) — o HF
    # respondia 400. Agora: copie o token (Ctrl+C no site) e aperte Enter; o script lê da área de transferência,
    # sem mostrar, e apaga a área de transferência depois.
    Write-Host "Copie o token do Hugging Face (tipo Write) com Ctrl+C no site." -ForegroundColor Cyan
    $sec = Read-Host "Depois aperte Enter aqui (ou cole com o BOTAO DIREITO do mouse e aperte Enter)" -AsSecureString
    $tok = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec))
    $tok = ($tok -replace '[\x00-\x20]', '')
    if ($tok.Length -lt 20) {
        $clip = (Get-Clipboard -Raw -ErrorAction SilentlyContinue)
        if ($clip) { $tok = ($clip -replace '[\x00-\x20]', '') }
    }
    if (-not $tok.StartsWith("hf_") -or $tok.Length -lt 30) {
        Write-Host ("Não recebi um token válido (chegaram {0} caracteres; o token começa com 'hf_' e tem ~37)." -f $tok.Length) -ForegroundColor Yellow
        Write-Host "Copie o token de novo no site (Ctrl+C) e rode o comando outra vez, só apertando Enter." -ForegroundColor Yellow
        exit 1
    }
    $env:HF_TOKEN = $tok
    Remove-Variable tok, clip, sec -ErrorAction SilentlyContinue
    try { Set-Clipboard -Value " " } catch {}
    Write-Host "Token recebido (não será mostrado)."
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
    $args_ = @("-m", "src.tools.site_pacote", "--enviar", "--anos", "$Anos", "--max-mb", "$MaxMB", "--repo", $Repo, "--perfil", $Perfil)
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
