# LocalSubs installer for Windows 10 and 11 (64-bit). Running it again updates the app.
# Kept ASCII-only: Windows PowerShell 5.1 misreads UTF-8 scripts that have no BOM.

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

function Install-LocalSubs {
    $Repo = 'loui89/LocalSubs'
    $Ref = if ($env:LOCALSUBS_REF) { $env:LOCALSUBS_REF } else { 'main' }
    $Source = if ($env:LOCALSUBS_SOURCE) { $env:LOCALSUBS_SOURCE } else { "https://codeload.github.com/$Repo/zip/$Ref" }

    $LocalSubsDir = Join-Path $HOME '.localsubs'
    $AppDir = Join-Path $LocalSubsDir 'app'
    $BinDir = Join-Path $LocalSubsDir 'bin'
    $CmdDir = Join-Path $HOME '.local\bin'
    # GetFolderPath follows OneDrive when it moved the Desktop.
    $OutputDir = Join-Path ([Environment]::GetFolderPath('Desktop')) 'LocalSubs'

    # FFmpeg 9.1 "essentials" build (includes libass); checksum as published by GitHub for the file.
    $FfmpegUrl = 'https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-essentials_build.zip'
    $FfmpegSha256 = 'B9BBBB3ACECE000CBEEC994F856649354E52C773807841E78908374B24D658FD'

    $Tmp = Join-Path ([IO.Path]::GetTempPath()) ("localsubs-" + [Guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $Tmp | Out-Null
    try {
        Write-Step 'Revisando tu Windows'
        if (-not [Environment]::Is64BitOperatingSystem) { throw 'LocalSubs necesita Windows de 64 bits.' }
        if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64' -or $env:PROCESSOR_ARCHITEW6432 -eq 'ARM64') {
            throw 'LocalSubs todavia no funciona en Windows con procesador ARM (por ejemplo Snapdragon).'
        }
        Write-Host 'Windows de 64 bits: listo.'

        Write-Step 'Instalando uv (maneja Python sin tocar nada del sistema)'
        $Uv = Get-Command uv -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source -First 1
        if (-not $Uv -and (Test-Path (Join-Path $CmdDir 'uv.exe'))) { $Uv = Join-Path $CmdDir 'uv.exe' }
        if (-not $Uv) {
            $env:UV_INSTALL_DIR = $CmdDir
            Invoke-Download 'https://astral.sh/uv/install.ps1' (Join-Path $Tmp 'uv-install.ps1')
            & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Tmp 'uv-install.ps1') | Out-Null
            $Uv = Join-Path $CmdDir 'uv.exe'
        }
        if (-not (Test-Path $Uv)) { throw 'no encontre uv despues de instalarlo. Revisa tu conexion a internet.' }
        Write-Host ("uv: " + (& $Uv --version))

        Write-Step 'Descargando LocalSubs'
        New-Item -ItemType Directory -Force -Path $LocalSubsDir | Out-Null
        $Zip = Join-Path $Tmp 'app.zip'
        if (Test-Path $Source) { Copy-Item $Source $Zip } else { Invoke-Download $Source $Zip }
        $Unpacked = Join-Path $Tmp 'app'
        Expand-Archive -Path $Zip -DestinationPath $Unpacked
        $Root = Get-ChildItem $Unpacked -Directory | Select-Object -First 1
        if (-not $Root -or -not (Test-Path (Join-Path $Root.FullName 'pyproject.toml'))) {
            throw 'la descarga no trae el codigo de LocalSubs.'
        }
        if (Test-Path $AppDir) { Remove-Item -Recurse -Force $AppDir }
        Move-Item $Root.FullName $AppDir
        Write-Host "Codigo en $AppDir"

        Write-Step 'Instalando Python y las librerias (la primera vez tarda unos minutos)'
        Push-Location $AppDir
        try {
            & $Uv sync --frozen --no-dev --quiet
            if ($LASTEXITCODE -ne 0) { throw 'no se pudieron instalar las librerias de Python.' }
        } finally { Pop-Location }
        $Python = Join-Path $AppDir '.venv\Scripts\python.exe'
        & $Python -c 'import localsubs.server.app'
        if ($LASTEXITCODE -ne 0) { throw 'LocalSubs se instalo pero no arranca.' }
        Write-Host 'Python y librerias: listo.'

        Write-Step 'Revisando FFmpeg con soporte de subtitulos'
        New-Item -ItemType Directory -Force -Path $BinDir | Out-Null
        $Ffmpeg = Join-Path $BinDir 'ffmpeg.exe'
        $Ffprobe = Join-Path $BinDir 'ffprobe.exe'
        if ((Test-Path $Ffmpeg) -and (Test-Path $Ffprobe) -and (Test-Libass $Ffmpeg)) {
            Write-Host 'FFmpeg de LocalSubs: listo.'
        } else {
            Write-Host 'Descargando FFmpeg (unos 120 MB)...'
            $FfZip = Join-Path $Tmp 'ffmpeg.zip'
            Invoke-Download $FfmpegUrl $FfZip
            if ((Get-FileHash $FfZip -Algorithm SHA256).Hash -ne $FfmpegSha256) {
                throw 'la descarga de FFmpeg no coincide con su huella; no la instalo.'
            }
            $FfDir = Join-Path $Tmp 'ffmpeg'
            Expand-Archive -Path $FfZip -DestinationPath $FfDir
            foreach ($name in 'ffmpeg.exe', 'ffprobe.exe') {
                $found = Get-ChildItem $FfDir -Recurse -Filter $name | Select-Object -First 1
                if (-not $found) { throw "el FFmpeg descargado no trae $name." }
                Copy-Item $found.FullName (Join-Path $BinDir $name) -Force
            }
            if (-not (Test-Libass $Ffmpeg)) { throw 'el FFmpeg descargado no trae soporte de subtitulos.' }
            Write-Host 'FFmpeg: listo.'
        }

        Write-Step 'Creando el comando localsubs'
        New-Item -ItemType Directory -Force -Path $CmdDir | Out-Null
        $Exe = Join-Path $AppDir '.venv\Scripts\localsubs.exe'
        # chcp 65001 first, so the rest of the file is read as UTF-8 even if the user name has accents.
        $Launcher = @(
            '@chcp 65001 >nul',
            '@echo off',
            'setlocal',
            "if not defined LOCALSUBS_OUTPUT set `"LOCALSUBS_OUTPUT=$OutputDir`"",
            "set `"PATH=$BinDir;%PATH%`"",
            'set "PYTHONUTF8=1"',
            "`"$Exe`" %*"
        ) -join "`r`n"
        [IO.File]::WriteAllText((Join-Path $CmdDir 'localsubs.cmd'), $Launcher + "`r`n", (New-Object Text.UTF8Encoding $false))

        $UserPath = [Environment]::GetEnvironmentVariable('Path', 'User')
        if (-not $UserPath) { $UserPath = '' }
        $NewWindow = $false
        if (($UserPath -split ';') -notcontains $CmdDir) {
            [Environment]::SetEnvironmentVariable('Path', ($CmdDir + ';' + $UserPath).TrimEnd(';'), 'User')
            $NewWindow = $true
        }
        if (($env:Path -split ';') -notcontains $CmdDir) { $env:Path = $CmdDir + ';' + $env:Path }

        Write-Host ''
        Write-Host 'LocalSubs quedo instalado.' -ForegroundColor Green
        Write-Host ''
        if ($NewWindow) {
            Write-Host 'Para abrirlo, cierra esta ventana, abre una nueva de PowerShell y escribe:'
        } else {
            Write-Host 'Para abrirlo, escribe:'
        }
        Write-Host ''
        Write-Host '    localsubs'
        Write-Host ''
        Write-Host "Tus videos con subtitulos se guardan en $OutputDir"
        Write-Host 'La primera vez que transcribas se descarga el modelo de Whisper: de 145 MB a 1.6 GB'
        Write-Host 'segun la calidad que elijas. LocalSubs te dice el peso antes de bajarlo.'
        Write-Host 'Para actualizar, vuelve a correr la misma linea con la que instalaste.'
    } finally {
        Remove-Item -Recurse -Force $Tmp -ErrorAction SilentlyContinue
    }
}

function Write-Step($text) { Write-Host ''; Write-Host "==> $text" -ForegroundColor Cyan }

function Invoke-Download($url, $target) {
    for ($i = 1; $i -le 3; $i++) {
        try { Invoke-WebRequest -Uri $url -OutFile $target -UseBasicParsing; return }
        catch { if ($i -eq 3) { throw "no se pudo descargar $url. Revisa tu conexion a internet." }; Start-Sleep -Seconds 2 }
    }
}

function Test-Libass($exe) {
    $filters = & $exe -hide_banner -filters 2>$null | Out-String
    return $filters -match '(?m)^\s*\S+\s+ass\s'
}

try {
    Install-LocalSubs
} catch {
    Write-Host ''
    Write-Host ("No se pudo instalar LocalSubs: " + $_.Exception.Message) -ForegroundColor Red
    if ($env:LOCALSUBS_STRICT) { exit 1 }
}
