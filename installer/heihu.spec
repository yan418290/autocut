# -*- mode: python ; coding: utf-8 -*-
"""黑虎AI智剪 安装包构建描述（Windows / macOS 通用）。

只打包运行所需资源：frontend 页面、backend 资源、默认配置、YOLO 场景模型、
FFmpeg。用户数据（上传、数据库、输出、日志、API 配置）不进入安装包。
"""
import os
import re
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = Path(SPECPATH).resolve().parent
APP_NAME = '黑虎AI智剪'

_init_text = (ROOT / 'backend' / '__init__.py').read_text(encoding='utf-8')
_match = re.search(r'__version__\s*=\s*[\'"]([^\'"]+)[\'"]', _init_text)
APP_VERSION = _match.group(1) if _match else '0.0.0'

# macOS 必须按架构分别出包：PyInstaller 在给定 .spec 时禁用 --target-arch 命令行
# 选项，因此由 installer/macos/build_macos.sh 通过环境变量把目标架构传进来。
MAC_TARGET_ARCH = os.environ.get('HEIHU_TARGET_ARCH') or None
if sys.platform != 'darwin':
    MAC_TARGET_ARCH = None
elif MAC_TARGET_ARCH not in (None, 'arm64', 'x86_64', 'universal2'):
    raise SystemExit(f'HEIHU_TARGET_ARCH 不支持的值：{MAC_TARGET_ARCH}')

datas = [
    (str(ROOT / 'frontend' / 'app.py'), 'frontend'),
    (str(ROOT / 'frontend' / 'templates'), 'frontend/templates'),
    (str(ROOT / 'frontend' / 'static'), 'frontend/static'),
    (str(ROOT / 'config' / 'config.yaml'), 'config'),
    (str(ROOT / 'backend' / 'assets'), 'backend/assets'),
]
if (ROOT / 'config' / 'censor_words.json').exists():
    datas.append((str(ROOT / 'config' / 'censor_words.json'), 'config'))
# 功能授权验签公钥（license-manager 的 RSA 公钥，非机密，必须随客户端分发，
# 否则离线无法校验许可证文件）。私钥只在授权服务端，不进包。
if (ROOT / 'config' / 'rsa_public_key.pem').exists():
    datas.append((str(ROOT / 'config' / 'rsa_public_key.pem'), 'config'))
# config/ai_config.json 属于本机配置（含 API Key），按发布规则不进入安装包，
# 首次运行时由程序在用户数据目录生成默认配置。
if (ROOT / 'yolov8n.pt').exists():
    datas.append((str(ROOT / 'yolov8n.pt'), '.'))

binaries = []
if sys.platform == 'darwin':
    import shutil
    mac_bin = Path(SPECPATH).resolve() / 'macos' / 'bin'
    for exe in ('ffmpeg', 'ffprobe'):
        candidate = mac_bin / exe
        if not candidate.exists():
            resolved = shutil.which(exe)
            candidate = Path(resolved) if resolved else None
        if candidate:
            binaries.append((str(candidate), 'bin'))
else:
    for item in (ROOT / 'bin').glob('*'):
        if item.is_file():
            datas.append((str(item), 'bin'))

hiddenimports = collect_submodules('backend') + collect_submodules('backend.api')
hiddenimports += collect_submodules('backend.engine')
hiddenimports += collect_submodules('backend.services')
hiddenimports += collect_submodules('backend.workers')

for pkg in (
    'sherpa_onnx', 'ctranslate2', 'onnxruntime', 'ultralytics', 'faster_whisper',
    'cv2', 'av', 'moviepy', 'librosa', 'soundfile', 'scenedetect', 'webview',
    'clr_loader', 'pythonnet', 'edge_tts', 'gtts', 'pyttsx3', 'flask_socketio',
    'engineio', 'socketio', 'dashscope', 'openai', 'anthropic', 'zhipuai',
):
    try:
        pkg_datas, pkg_binaries, pkg_hidden = collect_all(pkg)
        datas += pkg_datas
        binaries += pkg_binaries
        hiddenimports += pkg_hidden
    except Exception:
        pass

hiddenimports += [
    'clr',
    'webview.platforms.edgechromium',
    'webview.platforms.winforms',
    'webview.platforms.cocoa',
    'engineio.async_drivers.threading',
]

block_cipher = None

a = Analysis(
    [
        str(Path(SPECPATH).resolve() / 'entry.py'),
        # app.py 由 runpy 在运行时执行，PyInstaller 不会自动扫描它的 import，
        # 因此同时作为脚本分析入口，确保 flask_cors 等依赖被打包。
        str(ROOT / 'frontend' / 'app.py'),
    ],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter', 'PyQt5', 'PyQt6', 'PySide2', 'PySide6'],
    noarchive=False,
    cipher=block_cipher,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=APP_NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=MAC_TARGET_ARCH,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,
    version=str(Path(SPECPATH).resolve() / 'windows' / 'version_info.txt') if sys.platform == 'win32' else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name=APP_NAME,
)

if sys.platform == 'darwin':
    app = BUNDLE(
        coll,
        name=f'{APP_NAME}.app',
        icon=None,
        bundle_identifier='com.heihu.aismartcut',
        info_plist={
            'CFBundleDisplayName': APP_NAME,
            'CFBundleName': APP_NAME,
            'CFBundleShortVersionString': APP_VERSION,
            'CFBundleVersion': APP_VERSION,
            'LSMinimumSystemVersion': '11.0',
            'NSHighResolutionCapable': True,
            'NSMicrophoneUsageDescription': '用于语音相关功能的录音与试听。',
        },
    )