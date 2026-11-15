param(
    [string]$Command = "status",
    [string]$Layout = "layout_a",
    [string]$Simulator = "windows"
)

$projectRoot = Split-Path $PSScriptRoot -Parent
$runtimeDir = Join-Path $projectRoot ".runtime"
$nativePidFile = Join-Path $runtimeDir "webots-windows.pid"

switch ($Command) {
    "start" {
        Start-Process -FilePath wsl.exe -WindowStyle Hidden -ArgumentList @(
            "-d", "Ubuntu-22.04", "--", "bash", "/project/scripts/local-session.sh")
        $roles = if ($Layout -eq "complete_apartment") { @("bridge", "nav") } else { @("bridge", "nav", "memory", "agent") }
        if ($Simulator -eq "windows") {
            New-Item -ItemType Directory -Path $runtimeDir -Force | Out-Null
            $controllerHost = ((& wsl.exe -d Ubuntu-22.04 -- ip -j route show default) | ConvertFrom-Json)[0].gateway
            $world = Join-Path $projectRoot "assets\worlds\$Layout.wbt"
            $webotsExe = Join-Path $runtimeDir "webots-R2025a\{app}\msys64\mingw64\bin\webots.exe"
            $webots = Start-Process -FilePath $webotsExe `
                -WindowStyle Hidden -WorkingDirectory $projectRoot -PassThru `
                -ArgumentList @("--batch", "--mode=realtime", "--stdout", "--stderr", "--port=1235", "`"$world`"") `
                -RedirectStandardOutput (Join-Path $runtimeDir "webots-windows.stdout.log") `
                -RedirectStandardError (Join-Path $runtimeDir "webots-windows.stderr.log")
            [System.IO.File]::WriteAllText($nativePidFile, [string]$webots.Id)
        } else {
            $roles = @("webots") + $roles
        }
        foreach ($role in $roles) {
            $serviceArgs = @("--user", "--collect", "--unit=csci5551-$role", "--property=WorkingDirectory=/project")
            if ($role -eq "bridge" -and $Simulator -eq "windows") {
                $serviceArgs += "--setenv=WEBOTS_CONTROLLER_IP=$controllerHost"
            }
            if ($role -eq "webots") {
                $serviceArgs += @("--setenv=DISPLAY=:0", "--setenv=WAYLAND_DISPLAY=wayland-0",
                    "--setenv=XDG_RUNTIME_DIR=/run/user/1000", "--setenv=PULSE_SERVER=unix:/mnt/wslg/PulseServer")
            }
            & wsl.exe -d Ubuntu-22.04 -- systemd-run @serviceArgs /usr/bin/bash /project/scripts/room-memory-wsl.sh $role $Layout
        }
    }
    "stop" {
        & wsl.exe -d Ubuntu-22.04 -- systemctl --user stop csci5551-agent csci5551-memory csci5551-nav csci5551-bridge csci5551-webots
        if (Test-Path -LiteralPath $nativePidFile) {
            $webotsProcessId = [int](Get-Content -LiteralPath $nativePidFile)
            & taskkill.exe /PID $webotsProcessId /T /F
            Remove-Item -LiteralPath $nativePidFile
        }
        & wsl.exe -d Ubuntu-22.04 -- pkill -f "^csci5551-session infinity$"
    }
    "status" {
        & wsl.exe -d Ubuntu-22.04 -- systemctl --user --no-pager --plain list-units --all "csci5551*"
        if (Test-Path -LiteralPath $nativePidFile) {
            Get-Process -Id ([int](Get-Content -LiteralPath $nativePidFile)) | Select-Object Id,ProcessName,StartTime
        }
    }
}
