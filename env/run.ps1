# Run a command inside the tool container from Windows PowerShell, with the
# repository mounted at /work.  Without arguments an interactive shell opens.
#   .\env\run.ps1 python3 common/flow/run_all.py
#   .\env\run.ps1 python3 env/check_env.py
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = Split-Path -Parent $here
$conf = Get-Content (Join-Path $here "image.conf")
$image = ($conf -match '^IMAGE=') -replace '^IMAGE=', ''
$platform = ($conf -match '^PLATFORM=') -replace '^PLATFORM=', ''

docker image inspect $image *> $null
if ($LASTEXITCODE -ne 0) { & (Join-Path $here "build.ps1"); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE } }

$cmd = $args
$opts = @("--rm", "--platform", "$platform")
if ($cmd.Count -eq 0) { $cmd = @("bash"); $opts += "-it" }
# The container runs as root here: on a Windows file system the files it
# writes have no Unix owner, so there is nothing to map (env/run.sh passes
# the calling user instead).
docker run @opts -v "${root}:/work" -w /work $image @cmd
exit $LASTEXITCODE
