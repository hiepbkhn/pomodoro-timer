<#
.SYNOPSIS
    Build the Pomodoro Timer executable with PyInstaller.

.DESCRIPTION
    Reads the version from src\pomodoro\__init__.py, writes the Windows version
    resource, then builds dist\PomodoroTimer.exe (onefile by default).

.PARAMETER Onedir
    Produce a folder build (dist\PomodoroTimer\) instead of a single exe.
    Faster startup and much easier to debug.

.PARAMETER Clean
    Remove build\ and dist\ before building.

.EXAMPLE
    .\build.ps1 -Clean
    .\build.ps1 -Onedir
#>
[CmdletBinding()]
param(
    [switch]$Onedir,
    [switch]$Clean
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Push-Location $root
try {
    $python = Join-Path $root '.venv\Scripts\python.exe'
    if (-not (Test-Path $python)) {
        throw "Virtualenv not found at $python. Create it and install requirements-dev.txt first."
    }

    if ($Clean) {
        Remove-Item -Recurse -Force (Join-Path $root 'build'), (Join-Path $root 'dist') -ErrorAction SilentlyContinue
    }

    $initFile = Join-Path $root 'src\pomodoro\__init__.py'
    $versionLine = Select-String -Path $initFile -Pattern '__version__\s*=\s*"([^"]+)"'
    if (-not $versionLine) { throw "Cannot read __version__ from $initFile" }
    $version = $versionLine.Matches[0].Groups[1].Value
    $parts = @($version.Split('.') + @('0', '0', '0'))[0..3] | ForEach-Object { [int]$_ }
    $four = ($parts -join ', ')

    $buildDir = Join-Path $root 'build'
    New-Item -ItemType Directory -Force -Path $buildDir | Out-Null
    $versionFile = Join-Path $buildDir 'version_info.txt'

    $template = @'
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers=($FOUR),
    prodvers=($FOUR),
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo(
      [
      StringTable(
        '040904B0',
        [StringStruct('CompanyName', 'Pomodoro Timer'),
         StringStruct('FileDescription', 'Pomodoro Timer - tray focus timer'),
         StringStruct('FileVersion', '$VERSION'),
         StringStruct('InternalName', 'PomodoroTimer'),
         StringStruct('LegalCopyright', 'Copyright (c) 2026'),
         StringStruct('OriginalFilename', 'PomodoroTimer.exe'),
         StringStruct('ProductName', 'Pomodoro Timer'),
         StringStruct('ProductVersion', '$VERSION')])
      ]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
'@
    $template.Replace('$FOUR', $four).Replace('$VERSION', $version) |
        Set-Content -Path $versionFile -Encoding UTF8

    $env:POMODORO_VERSION_FILE = $versionFile
    if ($Onedir) { $env:POMODORO_ONEDIR = '1' } else { Remove-Item Env:\POMODORO_ONEDIR -ErrorAction SilentlyContinue }

    & $python -m PyInstaller --noconfirm --clean (Join-Path $root 'pomodoro.spec')
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed with exit code $LASTEXITCODE" }

    if ($Onedir) {
        $target = Join-Path $root 'dist\PomodoroTimer\PomodoroTimer.exe'
    } else {
        $target = Join-Path $root 'dist\PomodoroTimer.exe'
    }
    if (-not (Test-Path $target)) { throw "Expected output missing: $target" }
    $sizeMb = [math]::Round((Get-Item $target).Length / 1MB, 1)
    Write-Host "Built $target ($sizeMb MB, version $version)"
}
finally {
    Remove-Item Env:\POMODORO_VERSION_FILE -ErrorAction SilentlyContinue
    Remove-Item Env:\POMODORO_ONEDIR -ErrorAction SilentlyContinue
    Pop-Location
}
