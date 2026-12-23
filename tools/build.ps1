# Builds the interface and packages <Output>\SoloQ\SoloQ.exe. -Zip and -Setup also make the files of a GitHub release.
param(
    [string]$Output = (Join-Path (Split-Path $PSScriptRoot) 'dist'),
    # "owner/name": where the app looks for updates. Left out, it is taken from the git remote "origin".
    [string]$Repository = $env:GITHUB_REPOSITORY,
    [switch]$Zip,
    [switch]$Setup
)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { throw 'Run .\setup.ps1 first.' }
$Output = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Output)

if (-not $Repository -and (Test-Path (Join-Path $root '.git'))) {
    $remotes = git -C $root remote
    if ($remotes -contains 'origin') {
        $address = git -C $root remote get-url origin
        if ($address -match 'github\.com[:/]([\w.-]+/[\w.-]+?)(\.git)?/?$') { $Repository = $Matches[1] }
    }
}
if ($Repository -and $Repository -notmatch '^[\w.-]+/[\w.-]+$') { throw "'$Repository' isn't a repository like owner/name." }

Push-Location (Join-Path $root 'web')
try {
    if (-not (Test-Path 'node_modules')) { npm ci; if ($LASTEXITCODE) { throw 'npm ci failed.' } }
    npm run build
    if ($LASTEXITCODE) { throw 'The interface build failed.' }
} finally { Pop-Location }

& $python -m pip install --quiet -r (Join-Path $root 'requirements-dev.txt')
if ($LASTEXITCODE) { throw 'Installing the build tools failed.' }
$env:SOLOQ_REPOSITORY = $Repository
& $python -m PyInstaller --noconfirm --clean --log-level WARN `
    --distpath $Output --workpath (Join-Path $root 'build') (Join-Path $PSScriptRoot 'SoloQ.spec')
if ($LASTEXITCODE) { throw 'PyInstaller failed.' }

$app = Join-Path $Output 'SoloQ'
# Lets Windows run the app's .NET parts although the files came from the internet.
Copy-Item (Join-Path $PSScriptRoot 'SoloQ.exe.config') $app
$size = (Get-ChildItem $app -Recurse | Measure-Object Length -Sum).Sum / 1MB
'Done: {0}\SoloQ.exe ({1:N0} MB)' -f $app, $size
if ($Repository) { "Looks for updates in github.com/$Repository" } else { 'Without a GitHub repository, so this copy does not update itself.' }

if ($Zip) {
    & $python (Join-Path $PSScriptRoot 'pack.py') $app $Output
    if ($LASTEXITCODE) { throw 'Packing failed.' }
}

if ($Setup) {
    $compiler = @(
        (Get-Command ISCC -ErrorAction SilentlyContinue).Source
        "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
        "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
    ) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
    if (-not $compiler) { throw 'The installer needs Inno Setup 6: winget install JRSoftware.InnoSetup' }
    $version = [regex]::Match([IO.File]::ReadAllText((Join-Path $root 'soloq\__init__.py')), '(?m)^__version__ = "([\d.]+)"').Groups[1].Value
    & $compiler /Qp "/DVersion=$version" "/DSource=$app" "/DRoot=$root" "/O$Output" (Join-Path $PSScriptRoot 'SoloQ.iss')
    if ($LASTEXITCODE) { throw 'Building the installer failed.' }
    "Installer: $(Join-Path $Output 'SoloQ-Setup.exe')"
}
