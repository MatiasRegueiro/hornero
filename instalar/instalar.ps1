# Conecta esta PC con Hornero (una sola vez).
#
# Instala el "runner" de GitHub: el programa que recibe lo que se pide desde
# hornero.dev.ar y lee IOL en esta PC. Arranca solo al prender la compu, sin
# ventana. Tu usuario de IOL queda en el Administrador de credenciales de
# Windows y no sale de acá: a GitHub van los precios y tus tenencias, nunca
# la contraseña.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'  # Invoke-WebRequest baja mucho más rápido

[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$Repo     = 'https://github.com/MatiasRegueiro/hornero-datos'
$Version  = '2.338.2'
$Sha256   = 'a1f17aa987fc8158bc7521d284912267a0d01b7c2c4684b33c86783b5e8221cc'
$Base     = Join-Path $env:LOCALAPPDATA 'Hornero'
$Runner   = Join-Path $Base 'runner'
$Atajo    = 'Hornero (lee IOL).lnk'

function Paso($texto) { Write-Host ''; Write-Host "  $texto" -ForegroundColor Cyan }

try {
    New-Item -ItemType Directory -Force -Path $Runner | Out-Null

    Paso '1 de 2: el programa que recibe los pedidos (runner de GitHub)'
    if (Test-Path (Join-Path $Runner '.runner')) {
        Write-Host '       Ya estaba instalado.'
    } else {
        $zip = Join-Path $Base "actions-runner-win-x64-$Version.zip"
        if (-not (Test-Path $zip)) {
            Write-Host '       Bajando (100 MB)...'
            Invoke-WebRequest -UseBasicParsing -Uri "https://github.com/actions/runner/releases/download/v$Version/actions-runner-win-x64-$Version.zip" -OutFile $zip
        }
        if ((Get-FileHash $zip -Algorithm SHA256).Hash.ToLower() -ne $Sha256) {
            Remove-Item $zip
            throw 'El archivo bajado no es el original de GitHub (no coincide su huella). Probá de nuevo.'
        }
        Expand-Archive -Path $zip -DestinationPath $Runner -Force
        Remove-Item $zip

        Write-Host ''
        Write-Host '       Se abre una página de GitHub. Buscá la línea que empieza con' -ForegroundColor Yellow
        Write-Host '       ./config.cmd --url ... --token  y copiá lo que sigue a --token' -ForegroundColor Yellow
        Write-Host '       (letras y números, sin espacios). Vale por una hora.' -ForegroundColor Yellow
        Start-Process "$Repo/settings/actions/runners/new?arch=x64&os=win"
        $token = (Read-Host '       Pegalo acá y apretá Enter').Trim()
        if ($token -notmatch '^[A-Za-z0-9]{20,}$') { throw 'Eso no parece el código de GitHub.' }
        Push-Location $Runner
        try {
            & .\config.cmd --unattended --url $Repo --token $token --name $env:COMPUTERNAME --labels hornero --work _work --replace
            if ($LASTEXITCODE -ne 0) { throw 'GitHub no aceptó el código (¿venció?). Volvé a abrir este archivo.' }
        } finally { Pop-Location }
    }
    # arranca solo al prender la compu, sin ventana
    # si el runner se cierra (por ejemplo, después de suspender la PC), vuelve a arrancar solo
    $vigilar = Join-Path $Runner 'vigilar.cmd'
    Set-Content -Path $vigilar -Encoding ASCII -Value @(
        '@echo off',
        'rem Mantiene andando el runner de Hornero: si se cierra, lo vuelve a abrir.',
        'cd /d "%~dp0"',
        ':otra',
        'call run.cmd',
        'ping -n 31 127.0.0.1 >nul',
        'goto otra'
    )
    $vbs = Join-Path $Runner 'iniciar-oculto.vbs'
    Set-Content -Path $vbs -Encoding ASCII -Value ('CreateObject("WScript.Shell").Run """' + $vigilar + '""", 0, False')
    $ws = New-Object -ComObject WScript.Shell
    $lnk = $ws.CreateShortcut((Join-Path ([Environment]::GetFolderPath('Startup')) $Atajo))
    $lnk.TargetPath = Join-Path $env:SystemRoot 'System32\wscript.exe'
    $lnk.Arguments = '"' + $vbs + '"'
    $lnk.WorkingDirectory = $Runner
    $lnk.Description = 'Lee IOL para hornero.dev.ar'
    $lnk.Save()
    $andando = Get-CimInstance Win32_Process -Filter "Name = 'Runner.Listener.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.ExecutablePath -like "$Runner\*" }
    if (-not $andando) {
        Start-Process -FilePath (Join-Path $env:SystemRoot 'System32\wscript.exe') -ArgumentList ('"' + $vbs + '"')
    }


    Paso '2 de 2: tu usuario de IOL'
    Write-Host '       Se guarda cifrado en el Administrador de credenciales de Windows.'
    $codigo = Split-Path $PSScriptRoot -Parent
    $env:RUNNER_TOOL_CACHE = Join-Path $Runner '_work\_tool'
    New-Item -ItemType Directory -Force -Path $env:RUNNER_TOOL_CACHE | Out-Null
    & (Join-Path $PSScriptRoot 'python.ps1') -Codigo $codigo
    if ($LASTEXITCODE) { throw 'No pude preparar Python.' }
    $env:PYTHONPATH = $codigo
    & (Join-Path $env:RUNNER_TOOL_CACHE 'hornero\Scripts\python.exe') -m hornero.pc usuario
    if ($LASTEXITCODE) { throw 'Quedó sin guardar el usuario de IOL. Volvé a abrir este archivo.' }

    Write-Host ''
    Write-Host '  Listo. Esta PC ya lee IOL para hornero.dev.ar.' -ForegroundColor Green
    exit 0
} catch {
    Write-Host ''
    Write-Host "  Algo falló: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host '  Copiá lo que aparece arriba y mandáselo a Claude.'
    exit 1
}
