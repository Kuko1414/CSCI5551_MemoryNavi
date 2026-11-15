param(
    [string]$Command = 'status',
    [string]$Layout = 'complete_apartment',
    [string]$Rendering = 'on'
)
$projectRoot = Split-Path $PSScriptRoot -Parent
$runtime = Join-Path $projectRoot '.runtime/native-docker'
$compose = Join-Path $projectRoot 'compose.native.yaml'
$env:LAYOUT = $Layout

switch ($Command) {
    'build' {
        docker compose -f $compose --progress plain build
    }
    'start' {
        New-Item -ItemType Directory -Path $runtime -Force | Out-Null
        $webotsExe = Join-Path $projectRoot '.runtime/webots-R2025a/{app}/msys64/mingw64/bin/webots.exe'
        $env:WEBOTS_HOME = Join-Path $projectRoot '.runtime/webots-R2025a/{app}'
        $world = Join-Path $projectRoot "assets/worlds/$Layout.wbt"
        $webotsArgs = @('--batch', '--mode=realtime', '--stdout', '--stderr', '--port=1235')
        if ($Rendering -eq 'off') { $webotsArgs += @('--no-rendering', '--minimize') }
        $webotsArgs += "`"$world`""
        $nativeWebots = Start-Process -FilePath $webotsExe -WindowStyle Hidden -PassThru `
            -ArgumentList $webotsArgs -WorkingDirectory $projectRoot `
            -RedirectStandardOutput (Join-Path $runtime 'webots.stdout.log') `
            -RedirectStandardError (Join-Path $runtime 'webots.stderr.log')
        Set-Content -LiteralPath (Join-Path $runtime 'webots.pid') -Value $nativeWebots.Id
        docker compose -f $compose up -d
        Start-Sleep -Seconds 5
        $forwarder = Start-Process -FilePath (Join-Path $projectRoot '.venv/Scripts/python.exe') `
            -WindowStyle Hidden -PassThru -WorkingDirectory $projectRoot `
            -ArgumentList @((Join-Path $PSScriptRoot 'native_controller_forward.py'), 'csci5551-native-ros-1') `
            -RedirectStandardOutput (Join-Path $runtime 'forward.stdout.log') `
            -RedirectStandardError (Join-Path $runtime 'forward.stderr.log')
        Set-Content -LiteralPath (Join-Path $runtime 'forward.pid') -Value $forwarder.Id
    }
    'stop' {
        docker compose -f $compose stop
        taskkill.exe /PID ([int](Get-Content -LiteralPath (Join-Path $runtime 'webots.pid'))) /T /F
    }
    'status' {
        docker compose -f $compose ps
        Get-Process -Id ([int](Get-Content -LiteralPath (Join-Path $runtime 'webots.pid'))) |
            Select-Object Id,ProcessName,StartTime
        Get-Content -LiteralPath (Join-Path $runtime 'forward.stderr.log') -Tail 5
    }
}
