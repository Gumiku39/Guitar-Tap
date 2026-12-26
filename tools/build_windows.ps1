# Run with Windows PowerShell. Supply the extracted Python embeddable x64
# distribution to also build a portable ZIP. Without it, build the launcher only.
param(
    [string]$OutputDir = (Join-Path $PSScriptRoot '..\dist'),
    [string]$Runtime
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$compiler = Join-Path ([Environment]::GetFolderPath('Windows')) 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (!(Test-Path -LiteralPath $compiler)) { throw 'Install the .NET Framework 4.x compiler.' }
$dest = [IO.Directory]::CreateDirectory($OutputDir).FullName
$exe = Join-Path $dest 'GuitarTap.exe'

# Mint guitar pick with six strings, drawn locally for the application icon.
Add-Type -AssemblyName System.Drawing
$bitmap = New-Object Drawing.Bitmap 128,128
$g = [Drawing.Graphics]::FromImage($bitmap)
$g.SmoothingMode = 'AntiAlias'
$pick = New-Object Drawing.Drawing2D.GraphicsPath
$pick.AddBezier(12,38,12,-5,116,-5,116,38)
$pick.AddBezier(116,38,116,70,79,121,64,121)
$pick.AddBezier(64,121,49,121,12,70,12,38)
$g.FillPath([Drawing.Brushes]::Turquoise,$pick)
$pen = New-Object Drawing.Pen ([Drawing.Color]::FromArgb(19,43,49)),7
$pen.StartCap = $pen.EndCap = 'Round'
for ($i = 0; $i -lt 6; $i++) {
    $g.DrawLine($pen,34+12*$i,38,34+12*$i,50+10*[Math]::Min($i,5-$i))
}
$icon = Join-Path $dest 'GuitarTap.build.ico'
$stream = [IO.File]::Create($icon)
try {
    $image = [Drawing.Icon]::FromHandle($bitmap.GetHicon())
    $image.Save($stream)
} finally {
    $stream.Dispose()
    $pen.Dispose()
    $pick.Dispose()
    $g.Dispose()
    $bitmap.Dispose()
}
try {
    & $compiler /nologo /target:winexe /platform:x64 /optimize+ /codepage:65001 "/win32icon:$icon" "/out:$exe" /reference:System.Windows.Forms.dll (Join-Path $PSScriptRoot 'GuitarTap.cs')
    if ($LASTEXITCODE -ne 0) { throw 'Launcher build failed.' }
} finally {
    Remove-Item -LiteralPath $icon
}
Write-Output $exe
if (!$Runtime) { return }
foreach ($file in 'pythonw.exe','python.exe') {
    if (!(Test-Path -LiteralPath (Join-Path $Runtime $file))) { throw "Missing runtime/$file" }
}
$stage = Join-Path $dest ('stage-' + [guid]::NewGuid().ToString('N'))
$folder = [IO.Directory]::CreateDirectory((Join-Path $stage 'GuitarTap')).FullName
try {
    Copy-Item -LiteralPath $exe -Destination $folder
    Copy-Item -LiteralPath $Runtime -Destination (Join-Path $folder 'runtime') -Recurse
    foreach ($name in 'README.md','AGENTS.md','docs','ui','library') {
        Copy-Item -LiteralPath (Join-Path $root $name) -Destination $folder -Recurse
    }
    Copy-Item -LiteralPath (Join-Path $root 'guitartap.py') -Destination $folder
    $zip = Join-Path $dest 'GuitarTap-1.3.0-Windows-x64.zip'
    Compress-Archive -LiteralPath $folder -DestinationPath $zip -Force
    Write-Output $zip
} finally {
    Remove-Item -LiteralPath $stage -Recurse -Force
}
