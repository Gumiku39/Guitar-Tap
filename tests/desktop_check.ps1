# Windows desktop smoke test. Pass a staged portable folder with its runtime.
param([Parameter(Mandatory=$true)][string]$Folder)
$ErrorActionPreference = 'Stop'
$exe = (Get-Item -LiteralPath (Join-Path $Folder 'GuitarTap.exe')).FullName
$state = Join-Path ([IO.Path]::GetTempPath()) ('GuitarTap-' + [guid]::NewGuid().ToString('N'))
$oldLocal = $env:LOCALAPPDATA
try {
    $env:LOCALAPPDATA = [IO.Directory]::CreateDirectory($state).FullName
    $app = Start-Process -FilePath $exe -PassThru
    $until = [datetime]::UtcNow.AddSeconds(30)
    do {
        Start-Sleep -Milliseconds 400
        $children = Get-CimInstance Win32_Process -Filter "ParentProcessId=$($app.Id)"
        $server = $children | Where-Object Name -eq 'pythonw.exe'
        $browser = $children | Where-Object Name -In 'chrome.exe','msedge.exe'
        if ($app.HasExited) { throw "Launcher exited early ($($app.ExitCode))" }
        if ([datetime]::UtcNow -gt $until) { throw "No app window. $($app.MainWindowTitle)" }
    } until ($server -and $browser -and (Get-Process -Id $browser.ProcessId).MainWindowHandle -ne 0)
    if ($children.Name -contains 'conhost.exe') { throw 'Console attached' }
    $url = [regex]::Match($browser.CommandLine,'--app=(http://127\.0\.0\.1:\d+/)').Groups[1].Value
    if (!$url) { throw 'Expected local app URL' }
    $page = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 10
    if ($page.Content -notmatch 'GuitarTap') { throw 'Unexpected page' }
    Write-Output "App window opened at $url ($($browser.Name))"
    $window = Get-Process -Id $browser.ProcessId
    if (!$window.CloseMainWindow()) { throw 'Could not close app window' }
    if (!$app.WaitForExit(12000) -or $app.ExitCode -ne 0) { throw 'Launcher did not exit cleanly' }
    if (Get-Process -Id $server.ProcessId -ErrorAction SilentlyContinue) { throw 'Local service still running' }
    Write-Output 'Window closed and service exited.'
} finally {
    $env:LOCALAPPDATA = $oldLocal
    if ($app -and !$app.HasExited) { $null = $app.CloseMainWindow() }
    if ($app -and $app.HasExited) { Remove-Item -LiteralPath $state -Recurse -Force }
}
