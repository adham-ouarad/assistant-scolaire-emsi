# Configure SMTP (Gmail or Brevo) in .env interactively. Secrets are typed masked and never printed.
Set-Location $PSScriptRoot

function Read-Secret($prompt) {
    $sec = Read-Host $prompt -AsSecureString
    [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)).Trim()
}
function Read-Confirmed($prompt, [scriptblock]$valid, $hint) {
    while ($true) {
        $v = Read-Secret "$prompt (Ctrl+V pour coller)"
        if (-not (& $valid $v)) { Write-Host "Invalide: $hint (recu $($v.Length) caracteres). Recommencez." -ForegroundColor Red; continue }
        if ((Read-Secret 'Confirmez (collez encore)') -ne $v) { Write-Host 'Les deux saisies sont differentes. Recommencez.' -ForegroundColor Red; continue }
        return $v
    }
}

$choice = Read-Host 'Fournisseur : 1 = Brevo, 2 = Gmail [1]'
if ($choice -eq '2') {
    $from = (Read-Host 'Adresse Gmail').Trim()
    $user = $from
    $pwd = (Read-Confirmed 'Mot de passe d application Gmail (16 lettres)' { param($v) ($v -replace '\s', '') -match '^[a-zA-Z]{16}$' } 'il faut 16 lettres') -replace '\s', ''
    $pwd = $pwd.ToLower()
    $hostName = 'smtp.gmail.com'
} else {
    $user = (Read-Host 'Brevo > SMTP & API > Identifiant (login), ex. 9a1b2c001@smtp-brevo.com').Trim()
    $pwd = Read-Confirmed 'Brevo > Cle SMTP (commence par xsmtpsib-)' { param($v) $v -cmatch '^xsmtpsib-[A-Za-z0-9-]{40,}$' } 'cle incomplete: copiez la cle ENTIERE avec le bouton copier de Brevo (environ 90 caracteres, sans ...)'
    $from = (Read-Host 'Adresse expediteur (verifiee dans Brevo > Expediteurs)').Trim()
    $hostName = 'smtp-relay.brevo.com'
}
$staff = (Read-Host "Adresse(s) qui recoivent les alertes [Entree = $from]").Trim()
if (-not $staff) { $staff = $from }

$set = @{ SMTP_HOST = $hostName; SMTP_PORT = '587'; SMTP_STARTTLS = 'true'; SMTP_SSL = 'false'
          SMTP_USER = $user; MAIL_FROM = $from; STAFF_EMAIL = $staff; SMTP_PASSWORD = $pwd }
$lines = Get-Content .env | ForEach-Object {
    $k = ($_ -split '=', 2)[0].Trim([char]0xFEFF)
    if ($set.ContainsKey($k)) { "$k=$($set[$k])" } else { $_ }
}
[IO.File]::WriteAllLines((Join-Path $PSScriptRoot '.env'), $lines, (New-Object Text.UTF8Encoding $false))
Write-Host ".env mis a jour ($hostName). Dites a Claude : testi" -ForegroundColor Green
