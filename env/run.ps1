# Run a command inside the tool container from Windows PowerShell, with the
# repository mounted at /work.  Without arguments an interactive shell opens.
#   .\env\run.ps1 python3 common/flow/run_all.py
#   .\env\run.ps1 python3 env/check_env.py
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = Split-Path -Parent $here
$image = ((Get-Content (Join-Path $here "image.conf")) -match '^IMAGE=') -replace '^IMAGE=', ''

docker image inspect $image *> $null
if ($LASTEXITCODE -ne 0) { & (Join-Path $here "build.ps1"); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE } }

$cmd = $args
$tty = @()
if ($cmd.Count -eq 0) { $cmd = @("bash"); $tty = @("-it") }
docker run --rm @tty -v "${root}:/work" -w /work $image @cmd
exit $LASTEXITCODE
