$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '../../..')).Path
$logDirectory = Join-Path $repoRoot 'storage/logs'
$logPath = Join-Path $logDirectory 'scheduled-dataops-batch.log'
New-Item -ItemType Directory -Path $logDirectory -Force | Out-Null
Set-Location -LiteralPath $repoRoot

function Invoke-ComposeBatch([string]$service) {
    "[$(Get-Date -Format o)] Starting $service" | Add-Content -LiteralPath $logPath
    $token = [guid]::NewGuid().ToString('N')
    $stdoutPath = Join-Path $env:TEMP "$token.stdout"
    $stderrPath = Join-Path $env:TEMP "$token.stderr"
    $process = Start-Process -FilePath 'docker.exe' `
        -ArgumentList "compose --profile batch run --build --rm $service" `
        -WorkingDirectory $repoRoot -WindowStyle Hidden -Wait -PassThru `
        -RedirectStandardOutput $stdoutPath -RedirectStandardError $stderrPath
    $exitCode = $process.ExitCode
    foreach ($outputPath in @($stdoutPath, $stderrPath)) {
        if (Test-Path -LiteralPath $outputPath) {
            Get-Content -LiteralPath $outputPath | Add-Content -LiteralPath $logPath
            Remove-Item -LiteralPath $outputPath -Force
        }
    }
    "[$(Get-Date -Format o)] $service exit_code=$exitCode" | Add-Content -LiteralPath $logPath
    return $exitCode
}

$weatherExit = Invoke-ComposeBatch 'weather-batch'
if ($weatherExit -ne 0) { exit $weatherExit }
$analyticsExit = Invoke-ComposeBatch 'analytics-batch'
if ($analyticsExit -ne 0) { exit $analyticsExit }
