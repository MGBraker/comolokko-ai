param(
    [switch]$ServerOnly
)

$ErrorActionPreference = "SilentlyContinue"
$ProjeDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjeDir

$PythonExe = "C:\Users\Eray\.gemini\antigravity\scratch\python313\python.exe"
if (-not (Test-Path $PythonExe)) {
    $cmdPy = Get-Command python -ErrorAction SilentlyContinue
    if ($cmdPy) { $PythonExe = $cmdPy.Source } else { $PythonExe = "python" }
}
$EdgeExe = "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
$VeriDir = Join-Path $ProjeDir "veriler"
if (-not (Test-Path $VeriDir)) { New-Item -ItemType Directory -Path $VeriDir -Force | Out-Null }

function Test-PortOpen {
    param([int]$Port)
    try {
        $tcp = New-Object System.Net.Sockets.TcpClient
        $iar = $tcp.BeginConnect("127.0.0.1", $Port, $null, $null)
        $wait = $iar.AsyncWaitHandle.WaitOne(250, $false)
        if ($wait -and $tcp.Connected) {
            $tcp.EndConnect($iar)
            $tcp.Close()
            return $true
        }
        $tcp.Close()
    } catch {}
    return $false
}

Write-Host "[1/3] Ollama yerel dil motoru kontrol ediliyor..." -ForegroundColor Cyan
if (-not (Test-PortOpen 11434)) {
    $ollamaCmd = Get-Command ollama -ErrorAction SilentlyContinue
    if ($ollamaCmd) {
        Start-Process -FilePath $ollamaCmd.Source -ArgumentList "serve" -WindowStyle Hidden
        Start-Sleep -Seconds 2
    }
}

Write-Host "[2/3] Comolokko AI sunucusu (port 8501) kontrol ediliyor..." -ForegroundColor Cyan
if (-not (Test-PortOpen 8501)) {
    Write-Host "      Sunucu arka planda baslatiliyor..." -ForegroundColor Yellow
    $outLog = Join-Path $VeriDir "sunucu_out.log"
    $errLog = Join-Path $VeriDir "sunucu_err.log"
    Start-Process -FilePath $PythonExe `
        -ArgumentList @("-m", "streamlit", "run", "app.py", "--server.port", "8501", "--server.address", "127.0.0.1", "--server.headless", "true") `
        -WorkingDirectory $ProjeDir `
        -WindowStyle Hidden `
        -RedirectStandardOutput $outLog `
        -RedirectStandardError $errLog

    Write-Host "      Sunucunun hazir olmasi bekleniyor..." -ForegroundColor Yellow
    for ($i = 0; $i -lt 40; $i++) {
        if (Test-PortOpen 8501) { break }
        Start-Sleep -Milliseconds 500
    }
}

if (Test-PortOpen 8501) {
    Write-Host "[3/3] Comolokko AI sunucusu aktif: http://localhost:8501" -ForegroundColor Green
} else {
    Write-Host "[HATA] Sunucu 8501 portunda baslatilamadi! Log: $VeriDir\sunucu_err.log" -ForegroundColor Red
}

if (-not $ServerOnly) {
    if (Test-Path $EdgeExe) {
        Start-Process -FilePath $EdgeExe -ArgumentList "--app=http://localhost:8501"
    } else {
        Start-Process "http://localhost:8501"
    }
}
