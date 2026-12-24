# Restarts the background assistant (after a code or .env change). Also stops a server started by hand on port 8000.
Stop-ScheduledTask -TaskName 'Assistant scolaire' -ErrorAction SilentlyContinue
Get-CimInstance Win32_Process -Filter "name='python.exe'" |
    Where-Object { $_.CommandLine -match 'uvicorn app\.main:app' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue |
    ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 2
Start-ScheduledTask -TaskName 'Assistant scolaire'
Write-Host "OK : assistant redemarre (journal : data\server.log)" -ForegroundColor Green
