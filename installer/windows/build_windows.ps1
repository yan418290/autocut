# 构建 Windows 安装包：PyInstaller 打包程序 + Inno Setup 生成安装程序
# 用法：powershell -ExecutionPolicy Bypass -File installer\windows\build_windows.ps1
$ErrorActionPreference = 'Stop'

$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = Split-Path -Parent (Split-Path -Parent $here)
$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { $python = 'python' }

$dist = Join-Path $root 'installer\dist'
$work = Join-Path $root 'installer\build'

# 随包资源：bin/ 与 *.pt 被 .gitignore 排除，缺了就会出现“装上但不能用”的包
foreach ($need in 'bin\ffmpeg.exe', 'bin\ffprobe.exe', 'yolov8n.pt', 'config\config.yaml') {
    if (-not (Test-Path (Join-Path $root $need))) { throw "缺少随包资源：$need" }
}

# 版本号唯一来源 backend/__init__.py，同时同步 version_info.txt
$version = (& $python (Join-Path $root 'installer\sync_version.py')) -join ''
if (-not $version) { throw '版本号解析失败' }
Write-Host "安装包版本：$version"

& $python -m PyInstaller --noconfirm --clean --distpath $dist --workpath $work (Join-Path $root 'installer\heihu.spec')
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller 构建失败' }

$iscc = @(
    'C:\Program Files (x86)\Inno Setup 6\ISCC.exe',
    'C:\Program Files\Inno Setup 6\ISCC.exe',
    'D:\OTHER\tools\InnoSetup\ISCC.exe'
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw '未找到 Inno Setup 编译器（ISCC.exe）' }

& $iscc "/DMyAppVersion=$version" (Join-Path $root 'installer\windows\heihu.iss')
if ($LASTEXITCODE -ne 0) { throw 'Inno Setup 打包失败' }

Write-Host "安装包输出目录：$(Join-Path $root 'installer\release\windows')"
