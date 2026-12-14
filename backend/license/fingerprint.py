"""硬件指纹生成。

服务端把激活指纹原样入库，并在心跳时逐字符比对
（binding_slot = f"{product_id}:{hardware_fingerprint}"），
因此指纹必须：稳定、确定、无首尾空白，且激活与心跳使用完全相同的字符串。
"""

import hashlib
import platform
import sys
from typing import List, Optional

_cache: Optional[str] = None


def _machine_guid_windows() -> str:
    try:
        import winreg  # 仅 Windows 可用

        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SOFTWARE\Microsoft\Cryptography",
            0,
            winreg.KEY_READ | winreg.KEY_WOW64_64KEY,
        ) as key:
            value, _ = winreg.QueryValueEx(key, "MachineGuid")
            return str(value).strip().lower()
    except Exception:
        return ""


def _machine_id_posix() -> str:
    for path in ("/etc/machine-id", "/var/lib/dbus/machine-id"):
        try:
            with open(path, "r", encoding="utf-8") as fp:
                value = fp.read().strip().lower()
                if value:
                    return value
        except OSError:
            continue
    return ""


def _mac_address() -> str:
    try:
        import uuid

        node = uuid.getnode()
        return f"{node:012x}"
    except Exception:
        return ""


def _cpu_identity() -> str:
    try:
        name = platform.processor() or ""
        machine = platform.machine() or ""
        return f"{machine}|{name}".strip("|").lower()
    except Exception:
        return ""


def _raw_components() -> List[str]:
    if sys.platform.startswith("win"):
        machine_id = _machine_guid_windows()
    elif sys.platform == "darwin":
        machine_id = _machine_id_posix()
    else:
        machine_id = _machine_id_posix()
    return [machine_id, _mac_address(), _cpu_identity()]


def get_hardware_fingerprint(refresh: bool = False) -> str:
    """返回 64 位十六进制硬件指纹。"""
    global _cache
    if _cache is not None and not refresh:
        return _cache
    parts = [p for p in _raw_components() if p]
    if not parts:
        parts = ["unknown-device"]
    digest = hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()
    _cache = digest.upper()
    return _cache


def fingerprint_source() -> str:
    """用于诊断：参与计算指纹的要素是否齐全。"""
    parts = _raw_components()
    labels = ("machine_id", "mac", "cpu")
    return ", ".join(label for label, value in zip(labels, parts) if value) or "fallback"
