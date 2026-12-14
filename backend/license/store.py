"""许可证本地存储。

沿用服务端客户端约定，许可证写在可写数据目录的 license_code/ 下：
- LICENSE     服务端下发的 base64 文本，原样保存
- state.json  激活码、服务器地址、上次心跳时间等辅助信息
"""

import json
import shutil
import time
from pathlib import Path
from typing import Any, Dict, Optional

from backend.config.paths import PROJECT_ROOT

LICENSE_DIR_NAME = "license_code"
LICENSE_FILE_NAME = "LICENSE"
STATE_FILE_NAME = "state.json"


def get_license_dir() -> Path:
    """许可证写在可写数据根目录（冻结态为 %LOCALAPPDATA%/JJYB_AI_SmartCut）。"""
    return Path(PROJECT_ROOT) / LICENSE_DIR_NAME


def license_file_path() -> Path:
    return get_license_dir() / LICENSE_FILE_NAME


def state_file_path() -> Path:
    return get_license_dir() / STATE_FILE_NAME


def read_license_text() -> Optional[str]:
    path = license_file_path()
    if not path.exists():
        return None
    try:
        text = path.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return text or None


def write_license_text(content: str) -> Path:
    directory = get_license_dir()
    directory.mkdir(parents=True, exist_ok=True)
    path = license_file_path()
    path.write_text(content.strip(), encoding="utf-8")
    return path


def read_state() -> Dict[str, Any]:
    path = state_file_path()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def write_state(patch: Dict[str, Any]) -> Dict[str, Any]:
    directory = get_license_dir()
    directory.mkdir(parents=True, exist_ok=True)
    state = read_state()
    state.update(patch)
    state["updated_at"] = int(time.time())
    state_file_path().write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    return state


def clear() -> None:
    """删除本地许可证与状态（用于重新绑定授权码）。"""
    directory = get_license_dir()
    if directory.exists():
        shutil.rmtree(directory, ignore_errors=True)
