#!/usr/bin/env bash
# 在 macOS 上构建 黑虎AI智剪.app 与 .dmg 安装镜像。
# 用法：bash installer/macos/build_macos.sh
#       按芯片分别出包：TARGET_ARCH=arm64|x86_64 bash installer/macos/build_macos.sh
# 依赖：Xcode 命令行工具、Python 3.10+（Intel 镜像必须 ≤ 3.12；ffmpeg/ffprobe 优先下载静态版）
# PyInstaller 既不能跨平台也不能跨架构编译：Apple Silicon 镜像必须在 arm64
# 机器上构建，Intel 镜像必须在 x86_64 机器上构建（CI 用 macos-15-intel）。
# 注意：macOS 自带的 /bin/bash 是 3.2，在 set -u 下会把紧跟变量的多字节字符
# （中文逗号、全角括号等）并进变量名，报“未定义的变量”。所有 $VAR 后面只要有
# 中文，一律写成 ${VAR}。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

# 版本号唯一来源：backend/__init__.py
VERSION="$(python3 installer/sync_version.py --check)"
[ -n "$VERSION" ] || { echo "无法从 backend/__init__.py 解析版本号" >&2; exit 1; }

# ffmpeg/ffprobe：下载与本机架构匹配的静态编译版，避免依赖 Homebrew 的 dylib 路径
# （用户机器上通常没有这些库）。静态包同时提供 ffmpeg 与 ffprobe。
HOST_ARCH="$(uname -m)"
TARGET_ARCH="${TARGET_ARCH:-$HOST_ARCH}"
case "$TARGET_ARCH" in
  arm64|aarch64) TARGET_ARCH="arm64"; ARCH="arm64" ;;
  x86_64|amd64)  TARGET_ARCH="x86_64"; ARCH="amd64" ;;
  *) echo "TARGET_ARCH 只支持 arm64 或 x86_64，收到：$TARGET_ARCH" >&2; exit 1 ;;
esac
case "$HOST_ARCH" in
  arm64|aarch64) HOST_ARCH="arm64" ;;
  x86_64|amd64)  HOST_ARCH="x86_64" ;;
esac
if [ "$HOST_ARCH" != "$TARGET_ARCH" ]; then
  echo "本机是 ${HOST_ARCH}，无法构建 ${TARGET_ARCH} 镜像：请在对应架构的机器上运行" >&2
  echo "（CI 中 arm64 用 macos-15 / x86_64 用 macos-15-intel）" >&2
  exit 1
fi
if [ "$TARGET_ARCH" = "x86_64" ] \
   && ! python3 -c 'import sys; sys.exit(0 if sys.version_info < (3, 13) else 1)'; then
  echo "Intel(x86_64) 镜像需要 Python ≤ 3.12：PyPI 上最后一个 x86_64 macOS torch 轮子是 2.2.2/cp312" >&2
  exit 1
fi
echo "构建架构：${TARGET_ARCH}（宿主 ${HOST_ARCH}）"

BIN_DIR="$ROOT/installer/macos/bin"
mkdir -p "$BIN_DIR"
for tool in ffmpeg ffprobe; do
  if [ -x "$BIN_DIR/$tool" ]; then
    # 复用已下载的静态包前先核对架构，避免把另一种架构的二进制打进镜像。
    have_archs="$(lipo -archs "$BIN_DIR/$tool" 2>/dev/null || echo unknown)"
    case " $have_archs " in
      *" $TARGET_ARCH "*) continue ;;
    esac
    echo "installer/macos/bin/$tool 架构为 [$have_archs]，与目标 $TARGET_ARCH 不符，重新获取" >&2
    rm -f "$BIN_DIR/$tool"
  fi
  tmp="$(mktemp -d)"
  ok=0
  if curl -fL --retry 3 --max-time 900 \
      "https://ffmpeg.martin-riedl.de/redirect/latest/macos/$ARCH/release/$tool.zip" -o "$tmp/$tool.zip" \
      && unzip -q "$tmp/$tool.zip" -d "$tmp" \
      && [ -f "$tmp/$tool" ]; then
    ok=1
  elif [ "$ARCH" = "amd64" ] && curl -fL --retry 2 --max-time 600 \
      "https://evermeet.cx/ffmpeg/getrelease/$tool/zip" -o "$tmp/$tool.zip" \
      && unzip -q "$tmp/$tool.zip" -d "$tmp" \
      && [ -f "$tmp/$tool" ]; then
    ok=1
  fi
  if [ "$ok" = "1" ]; then
    mv "$tmp/$tool" "$BIN_DIR/$tool"
    chmod +x "$BIN_DIR/$tool"
  else
    echo "静态 $tool 下载失败，尝试使用本机已有版本" >&2
    local_path="$(command -v "$tool" || true)"
    if [ -z "$local_path" ] && command -v brew >/dev/null 2>&1; then
      echo "本机也没有 ${tool}，尝试 brew install ffmpeg" >&2
      brew install ffmpeg
      local_path="$(command -v "$tool" || true)"
    fi
    if [ -n "$local_path" ] \
       && lipo -archs "$local_path" 2>/dev/null | tr ' ' '\n' | grep -qx "$TARGET_ARCH"; then
      cp "$local_path" "$BIN_DIR/$tool"
      chmod +x "$BIN_DIR/$tool"
    fi
  fi
  rm -rf "$tmp"
  if [ ! -x "$BIN_DIR/$tool" ]; then
    echo "缺少 ${TARGET_ARCH} 版 ${tool}：静态源下载失败且本机没有可用架构" >&2
    exit 1
  fi
done

# 独立虚拟环境，避免污染系统 Python（Homebrew 的新版 Python 默认禁止全局 pip 安装）
VENV="$ROOT/.venv-macos"
if [ ! -x "$VENV/bin/python" ]; then
  python3 -m venv "$VENV"
fi
PY="$VENV/bin/python"
"$PY" -m pip install --upgrade pip
"$PY" -m pip install -r requirements.txt
"$PY" -m pip install --upgrade pyinstaller

# 关键深度学习依赖必须真实可用：installer/heihu.spec 对 torch / ultralytics /
# ctranslate2 等用 try/except 兜底，缺了不会报错，只会静默不打进包（装上也不能用）。
"$PY" -c 'import torch, torchvision, torchaudio, ultralytics, faster_whisper, numpy, cv2; print("torch", torch.__version__, "numpy", numpy.__version__)' \
  || { echo "$TARGET_ARCH 环境的关键深度学习依赖导入失败" >&2; exit 1; }

# 记录关键依赖的实际解析版本，方便对比两种架构的包。PyPI 已经不再为 Intel macOS
# 发布 opencv-python 5.x / torch 2.3+ 的 x86_64 轮子，pip 会自动降级，所以 arm64
# 与 x86_64 两个镜像的依赖版本必然不完全一致，这里把它显式打进构建日志。
"$PY" - <<'PYMANIFEST'
import importlib.metadata as md
for pkg in ("torch", "torchvision", "torchaudio", "numpy", "opencv-python",
            "ctranslate2", "faster-whisper", "sherpa-onnx", "pillow", "pyobjc-core",
            "librosa", "numba", "llvmlite"):
    try:
        print(f"[manifest] {pkg}={md.version(pkg)}")
    except md.PackageNotFoundError:
        print(f"[manifest] {pkg}=MISSING")
PYMANIFEST

# 依赖完整性报告：全新环境缺少的模块在 PyInstaller 分析阶段同样会被静默漏包。
# 不作为硬闸门（部分项如 dotenv 由调用方 try/except 兜底），但必须检查输出。
"$PY" scripts/check_packaging_deps.py --binary-dir "$BIN_DIR" \
  || echo "警告：打包依赖自检未通过，请按上面的缺失列表补充 requirements.txt" >&2

# HEIHU_TARGET_ARCH 由 installer/heihu.spec 读取：PyInstaller 在使用 .spec 时
# 禁用 --target-arch 命令行选项，架构只能在 spec 里传给 EXE()。
YOLO_AUTOINSTALL=false HEIHU_TARGET_ARCH="$TARGET_ARCH" \
  "$PY" -m PyInstaller --noconfirm --clean \
  --distpath "$ROOT/installer/dist-macos" \
  --workpath "$ROOT/installer/build-macos" \
  "$ROOT/installer/heihu.spec"

APP="$ROOT/installer/dist-macos/黑虎AI智剪.app"
APP_BIN="$APP/Contents/MacOS/黑虎AI智剪"
built_archs="$(lipo -archs "$APP_BIN" 2>/dev/null || echo unknown)"
case " $built_archs " in
  *" $TARGET_ARCH "*) ;;
  *)
    echo "生成的可执行文件架构为 [${built_archs}]，期望 ${TARGET_ARCH}，终止打包" >&2
    echo "（若本机没有 lipo，请先安装 Xcode 命令行工具：xcode-select --install）" >&2
    exit 1
    ;;
esac
# 无开发者证书时使用 ad-hoc 签名；Gatekeeper 首次打开需右键“打开”。
codesign --force --deep --sign - "$APP"

mkdir -p "$ROOT/installer/release/macos"
DMG="$ROOT/installer/release/macos/黑虎AI智剪-$VERSION-$TARGET_ARCH.dmg"
rm -f "$DMG"
hdiutil create -volname "黑虎AI智剪 $TARGET_ARCH" -srcfolder "$APP" -ov -format UDZO "$DMG"

echo "安装镜像输出：$DMG"
echo "镜像架构：$TARGET_ARCH"
shasum -a 256 "$DMG"