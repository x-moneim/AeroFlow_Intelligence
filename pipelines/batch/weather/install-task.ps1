$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '../../..')).Path
$runner = Join-Path $PSScriptRoot 'run-scheduled-batch.ps1'
$taskName = 'AeroFlow-WeatherBatch'
$userId = if ($env:USERDOMAIN) { "$env:USERDOMAIN\$env:USERNAME" } else { $env:USERNAME }

$startBoundary = [datetime]::Today.AddDays(1).AddMinutes(10).ToString("yyyy-MM-dd'T'HH:mm:ss")
$safeRunner = [System.Security.SecurityElement]::Escape($runner)
$safeRoot = [System.Security.SecurityElement]::Escape($repoRoot)
$safeUser = [System.Security.SecurityElement]::Escape($userId)
$taskXml = @"
<Task version="1.4" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>Runs AeroFlow weather ingestion and quality-gated analytics facts every 30 minutes.</Description></RegistrationInfo>
  <Triggers>
    <CalendarTrigger>
      <StartBoundary>$startBoundary</StartBoundary><Enabled>true</Enabled>
      <Repetition><Interval>PT30M</Interval><Duration>P1D</Duration><StopAtDurationEnd>false</StopAtDurationEnd></Repetition>
      <ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay>
    </CalendarTrigger>
  </Triggers>
  <Principals><Principal id="Author"><UserId>$safeUser</UserId><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy><DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries><StartWhenAvailable>true</StartWhenAvailable>
    <Enabled>true</Enabled><Hidden>true</Hidden><ExecutionTimeLimit>PT2H</ExecutionTimeLimit>
    <AllowStartOnDemand>true</AllowStartOnDemand><UseUnifiedSchedulingEngine>true</UseUnifiedSchedulingEngine>
  </Settings>
  <Actions Context="Author"><Exec><Command>powershell.exe</Command>
    <Arguments>-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File &quot;$safeRunner&quot;</Arguments>
    <WorkingDirectory>$safeRoot</WorkingDirectory>
  </Exec></Actions>
</Task>
"@
Register-ScheduledTask -TaskName $taskName -Xml $taskXml -Force | Out-Null
Write-Output "Registered $taskName for $userId. It runs every 30 minutes while that user is logged in."
Write-Output "Runner: $runner"
Write-Output 'The first automatic run is at 00:10; use Start-ScheduledTask for an immediate run.'
