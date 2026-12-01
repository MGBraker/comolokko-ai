$ErrorActionPreference = "Continue"
$ProjeDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjeDir

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "   COMOLOKKO AI — CANLI INTERNET YAYINI (HTTPS TUNNEL)    " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host ""

# 1. Once yerel AI sunucusunun 8501 portunda acik oldugundan emin ol
& (Join-Path $ProjeDir "baslat_motor.ps1") -ServerOnly

# 2. Cloudflare resmi tunel aracini (cloudflared.exe) kontrol et / indir
$VeriDir = Join-Path $ProjeDir "veriler"
$CfExe = Join-Path $VeriDir "cloudflared.exe"

if (-not (Test-Path $CfExe)) {
    Write-Host "[*] Cloudflare HTTPS Tunel araci indiriliyor (ilk seferde ~35 MB)..." -ForegroundColor Yellow
    $dlUrl = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe"
    Invoke-WebRequest -Uri $dlUrl -OutFile $CfExe -UseBasicParsing
    Write-Host "[+] cloudflared.exe basariyla indirildi!" -ForegroundColor Green
}

Write-Host ""
Write-Host "[*] Comolokko AI internete aciliyor..." -ForegroundColor Green
Write-Host "    Asagida cikan https://xxxx.trycloudflare.com linkini telefonundan veya" -ForegroundColor White
Write-Host "    arkadaslarinla paylasarak dunyanin her yerinden girebilirsin!" -ForegroundColor White
Write-Host "    (Bu pencere acik kaldigi surece internet adresi aktif olur.)" -ForegroundColor DarkGray
Write-Host ""

& $CfExe tunnel --url http://127.0.0.1:8501
