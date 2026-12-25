# Starts the assistant in the background (Task Scheduler runs this at Windows logon, see install-autostart.ps1).
# No --reload here: a stable server. After changing the code or .env, run restart-server.ps1
# The log is data\server.log. If the server stops, it is started again after 10 seconds.
Set-Location $PSScriptRoot
$python = 'C:\Users\adham\AppData\Local\Programs\Python\Python312\python.exe'
$log = Join-Path $PSScriptRoot 'data\server.log'
# Without Ollama the site opens but cannot answer: check it every 20 seconds and start it again if it stopped.
$null = Start-Job -ArgumentList (Join-Path $PSScriptRoot 'data\ollama.log') {
    param($log)
    $link = Join-Path ([Environment]::GetFolderPath('Startup')) 'Ollama.lnk'
    while ($true) {
        if (-not (Get-NetTCPConnection -LocalPort 11434 -State Listen -ErrorAction SilentlyContinue)) {
            try { [IO.File]::AppendAllText($log, "Ollama relance $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')`r`n") } catch {}
            if (Test-Path $link) { Start-Process $link }
            else { Start-Process "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" 'serve' -WindowStyle Hidden }
            Start-Sleep -Seconds 40
        }
        Start-Sleep -Seconds 20
    }
}
while ($true) {
    if ((Test-Path $log) -and (Get-Item $log).Length -gt 5MB) { Move-Item $log "$log.old" -Force }
    [IO.File]::AppendAllText($log, "`r`n===== demarrage $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') =====`r`n")
    $env:PYTHONIOENCODING = 'utf-8'
    cmd /c "`"$python`" -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-server-header >> `"$log`" 2>&1"
    Start-Sleep -Seconds 10
}
