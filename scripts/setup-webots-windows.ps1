$projectRoot = Split-Path $PSScriptRoot -Parent
$runtimeDir = Join-Path $projectRoot ".runtime"
New-Item -ItemType Directory -Path $runtimeDir -Force | Out-Null

$installer = Join-Path $runtimeDir "webots-R2025a_setup.exe"
$extractorZip = Join-Path $runtimeDir "innounp.zip"
$extractorDir = Join-Path $runtimeDir "innounp"
$webotsDir = Join-Path $runtimeDir "webots-R2025a"
Invoke-WebRequest "https://github.com/cyberbotics/webots/releases/download/R2025a/webots-R2025a_setup.exe" -OutFile $installer
Invoke-WebRequest "https://github.com/jrathlev/InnoUnpacker-Windows-GUI/releases/download/ui_2_2_13/innounp-2.zip" -OutFile $extractorZip
Expand-Archive -LiteralPath $extractorZip -DestinationPath $extractorDir -Force
& (Join-Path $extractorDir "innounp.exe") -x -b -y "-d$webotsDir" $installer > (Join-Path $runtimeDir "webots-extract.log")

# The installer stores multiple copies of this DLL under one destination name.
$binaryDir = Join-Path $webotsDir "{app}\msys64\mingw64\bin"
Copy-Item -LiteralPath (Join-Path $binaryDir "libjpeg-8,2.dll") -Destination (Join-Path $binaryDir "libjpeg-8.dll")
