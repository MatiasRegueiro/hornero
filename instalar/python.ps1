# Prepara el Python que lee IOL en esta PC (lo corre cada lectura).
#
# Usa uv (de Astral): instala solo tres paquetes chicos, con las versiones y
# las huellas de uv.lock. Si ya está el Python 3.15 de python.org, usa ese; si
# no, uv trae uno y lo deja en la carpeta del runner, sin tocar Windows.
param([string]$Codigo = 'codigo')
# (uv escribe avisos en stderr: no son errores; se mira el código de salida)
$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$UvVersion = '0.14.0'
$UvUrl     = 'https://files.pythonhosted.org/packages/bf/58/06a44d31faa6c149eb8ff52b5f8788a1a7ab49a99600d648c49c96d0f53d/uv-0.14.0-py3-none-win_amd64.whl'
$UvSha256  = 'bf2aa77b0798ddc74520593c4a89f37deca603761eec08a792587a934f42ecb3'

$Tools = $env:RUNNER_TOOL_CACHE
$UvDir = Join-Path $Tools "uv-$UvVersion"
$Uv    = Join-Path $UvDir 'uv.exe'
$env:UV_PROJECT_ENVIRONMENT = Join-Path $Tools 'hornero'
$env:UV_PYTHON_INSTALL_DIR  = Join-Path $Tools 'python-uv'
$env:UV_CACHE_DIR           = Join-Path $Tools 'uv-cache'
$env:UV_PYTHON_PREFERENCE   = 'system'
$env:UV_NO_PROGRESS         = '1'

try {
    if (-not (Test-Path $Uv)) {
        Write-Host "Bajando uv $UvVersion..."
        $zip = Join-Path $Tools "uv-$UvVersion.zip"  # (el .whl es un .zip)
        Invoke-WebRequest -UseBasicParsing -Uri $UvUrl -OutFile $zip -ErrorAction Stop
        if ((Get-FileHash $zip -Algorithm SHA256).Hash.ToLower() -ne $UvSha256) {
            Remove-Item $zip
            throw 'el archivo de uv no coincide con su huella'
        }
        $tmp = Join-Path $Tools "uv-$UvVersion-tmp"
        Expand-Archive -Path $zip -DestinationPath $tmp -Force -ErrorAction Stop
        New-Item -ItemType Directory -Force -Path $UvDir -ErrorAction Stop | Out-Null
        Copy-Item (Join-Path $tmp "uv-$UvVersion.data\scripts\uv.exe") $Uv -ErrorAction Stop
        Remove-Item -Recurse -Force $tmp, $zip
        # las versiones anteriores de uv ya no se usan
        Get-ChildItem -Directory $Tools | Where-Object { $_.Name -match '^uv-\d' -and $_.FullName -ne $UvDir } |
            Remove-Item -Recurse -Force
    }
    & $Uv sync --quiet --project $Codigo --locked --only-group pc --python 3.15
    if ($LASTEXITCODE) { throw "uv no pudo instalar los paquetes ($LASTEXITCODE)" }
    & $Uv cache prune --quiet  # que no se junten versiones viejas de los paquetes
} catch {
    # con lo que quedó de la vez anterior se puede leer igual
    Write-Host "No pude actualizar: $($_.Exception.Message)"
    if (-not (Test-Path "$env:UV_PROJECT_ENVIRONMENT\Scripts\python.exe")) { exit 1 }
}
& "$env:UV_PROJECT_ENVIRONMENT\Scripts\python.exe" --version
exit 0
