# Publishes a new version: .\tools\release.ps1 1.2.0
# Sets the version, commits, tags and pushes. GitHub then builds the app and publishes it (.github/workflows/release.yml).
param([Parameter(Mandatory)][ValidatePattern('^\d+\.\d+\.\d+$')][string]$Version)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
Set-Location $root

function Invoke-Git { git @args; if ($LASTEXITCODE) { throw "git $($args -join ' ') failed." } }

if (-not (Test-Path '.git')) { throw 'This folder is not a git repository yet.' }
if ((git remote) -notcontains 'origin') { throw 'There is no GitHub repository yet: git remote add origin <address>' }
if (git tag --list "v$Version") { throw "Version $Version already exists." }

$file = Join-Path $root 'soloq\__init__.py'
$text = [IO.File]::ReadAllText($file)
$current = [regex]::Match($text, '(?m)^__version__ = "([\d.]+)"').Groups[1].Value
if ([version]$Version -lt [version]$current) { throw "$Version is older than the current $current." }
[IO.File]::WriteAllText($file, $text.Replace("__version__ = `"$current`"", "__version__ = `"$Version`""))

Invoke-Git add --all
git diff --cached --quiet
if ($LASTEXITCODE) { Invoke-Git commit --message "SoloQ $Version" }
Invoke-Git tag "v$Version"
Invoke-Git push origin HEAD "v$Version"
"Version $Version is on its way. GitHub needs about 5 to 10 minutes to build and publish it; see the Actions tab of the repository."
