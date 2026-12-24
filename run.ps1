# Usage :  .\run.ps1 setup    -> installe les dépendances Python + frontend et compile le frontend
#          .\run.ps1 backend  -> lance l'API FastAPI (http://127.0.0.1:8000, et depuis le réseau)
#          .\run.ps1 frontend -> lance Vite en mode dev (http://localhost:5173)
#          .\run.ps1 test     -> lance les tests
#          .\run.ps1 mail-test -> envoie un email de test à STAFF_EMAIL (vérifie la config SMTP)
param([Parameter(Mandatory)][ValidateSet('setup', 'backend', 'frontend', 'test', 'mail-test')][string]$cmd)
$ErrorActionPreference = 'Stop'

# Recharge le PATH depuis Windows (utile juste après une installation via winget)
$env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
Set-Location $PSScriptRoot

switch ($cmd) {
    'setup' {
        python -m pip install -q -r requirements.txt
        if (-not (Test-Path .env)) { Copy-Item .env.example .env; Write-Host 'Fichier .env créé : changez ADMIN_TOKEN.' }
        Push-Location frontend
        try { npm install; if ($LASTEXITCODE) { throw 'npm install a échoué' }; npm run build } finally { Pop-Location }
    }
    'backend' { python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000 --no-server-header }  # 0.0.0.0: reachable from other PCs (Wi-Fi, Tailscale)
    'frontend' { Push-Location frontend; try { npm run dev } finally { Pop-Location } }
    'test' { python -m pytest -q }
    'mail-test' {
        python -c "import logging; logging.basicConfig(level=logging.INFO); from app.config import settings as s; from app.notifications import send_email, _staff_recipients as r; ok = send_email(r(), 'Test - Assistant scolaire', 'La configuration SMTP fonctionne.'); print('OK: email envoye a', r()) if ok else print('ECHEC: voir l erreur ci-dessus')"
    }
}
