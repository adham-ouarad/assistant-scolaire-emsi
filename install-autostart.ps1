# Makes the assistant start by itself, hidden, each time you sign in to Windows.
# Undo: Unregister-ScheduledTask "Assistant scolaire" -Confirm:$false
$script = Join-Path $PSScriptRoot 'start-server.ps1'
$action = New-ScheduledTaskAction -Execute 'powershell.exe' `
    -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$script`"" -WorkingDirectory $PSScriptRoot
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$trigger.Delay = 'PT30S'  # let Ollama and Tailscale start first
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -StartWhenAvailable
Register-ScheduledTask -TaskName 'Assistant scolaire' -Action $action -Trigger $trigger -Settings $settings `
    -Description 'Assistant scolaire EMSI : serveur sur le port 8000 (Tailscale Funnel le publie)' -Force | Out-Null
Write-Host "OK : l'assistant demarrera tout seul a chaque ouverture de session." -ForegroundColor Green
