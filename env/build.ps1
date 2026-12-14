# Build the tool image from Windows PowerShell (Docker Desktop must be running).
#   .\env\build.ps1            build if the image does not exist yet
#   .\env\build.ps1 -Force     rebuild from scratch
param([switch]$Force)
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$conf = Get-Content (Join-Path $here "image.conf")
$image = ($conf -match '^IMAGE=') -replace '^IMAGE=', ''
$platform = ($conf -match '^PLATFORM=') -replace '^PLATFORM=', ''

docker version --format '{{.Server.Version}}' *> $null
if ($LASTEXITCODE -ne 0) { Write-Error "The Docker daemon does not answer. Start Docker Desktop first."; exit 1 }

$extra = @("--platform", "$platform")
if ($Force) { $extra += "--no-cache" }
else {
    docker image inspect $image *> $null
    if ($LASTEXITCODE -eq 0) { Write-Host "image $image already exists (use -Force to rebuild)"; exit 0 }
}
Write-Host "building $image ..."
docker build @extra -t $image $here
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Host "built $image -- now run: .\env\run.ps1 python3 env/check_env.py"
