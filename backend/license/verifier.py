"""许可证文件验签。

服务端落盘格式（三层）：

1. 文件整体 = base64(外层 JSON 文本)
2. 外层 JSON = {"data": "<内层 JSON 的原始字符串>", "signature": "<base64 签名>", "algorithm": "RSA-PSS-SHA256"}
3. 内层 JSON = 许可证业务字段，其中功能相关为
   feature_config: {feature_key: 开关}、feature_expires_at: {feature_key: RFC3339}

签名对象是内层 JSON 的原始 UTF-8 字节，算法为 RSA-PSS / SHA-256 / MGF1-SHA256 /
salt 长度 32。因此必须用原始字符串验签，绝不能 loads 后再 dumps（键序与转义会变）。
"""

import base64
import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Optional

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.serialization import load_pem_public_key

ALGORITHM = "RSA-PSS-SHA256"
SALT_LENGTH = 32
_PERMANENT_SENTINEL = "9999-12-31"


class LicenseVerifyError(Exception):
    """验签或格式错误。"""


@dataclass
class LicensePayload:
    """验签通过后的许可证内容。"""

    raw: Dict[str, Any] = field(default_factory=dict)

    @property
    def license_key(self) -> str:
        return str(self.raw.get("license_key") or "")

    @property
    def product_code(self) -> str:
        return str(self.raw.get("product_code") or "").upper()

    @property
    def hardware_fingerprint(self) -> str:
        return str(self.raw.get("hardware_fingerprint") or "")

    @property
    def status(self) -> str:
        return str(self.raw.get("status") or "").lower()

    @property
    def is_permanent(self) -> bool:
        return bool(self.raw.get("is_permanent"))

    @property
    def expires_at(self) -> Optional[str]:
        value = self.raw.get("expires_at") or self.raw.get("end_date")
        return str(value) if value else None

    @property
    def config_updated_at(self) -> Optional[str]:
        value = self.raw.get("config_updated_at")
        return str(value) if value else None

    @property
    def generated_at(self) -> Optional[str]:
        value = self.raw.get("generated_at") or self.raw.get("activated_at")
        return str(value) if value else None

    @property
    def authorization_code(self) -> str:
        return str(self.raw.get("authorization_code") or "")

    @property
    def card_type_name(self) -> str:
        return str(self.raw.get("card_type_name") or "")

    @property
    def feature_config(self) -> Dict[str, Any]:
        value = self.raw.get("feature_config")
        return value if isinstance(value, dict) else {}

    @property
    def feature_expires_at(self) -> Dict[str, str]:
        value = self.raw.get("feature_expires_at")
        return {str(k): str(v) for k, v in value.items()} if isinstance(value, dict) else {}

    def feature_switch_on(self, key: str) -> bool:
        """只看服务端下发的功能开关，不看出单独到期时间。"""
        return _truthy(self.feature_config.get(key))

    def feature_enabled(self, key: str) -> bool:
        """单个功能是否开通：开关为真且未单独到期。"""
        if key not in self.feature_config:
            return False
        if not _truthy(self.feature_config.get(key)):
            return False
        expiry = self.feature_expires_at.get(key)
        return not _expired(expiry)

    def to_public_dict(self) -> Dict[str, Any]:
        return {
            "license_key": self.license_key,
            "product_code": self.product_code,
            "status": self.status,
            "is_permanent": self.is_permanent,
            "expires_at": self.expires_at,
            "generated_at": self.generated_at,
            "config_updated_at": self.config_updated_at,
            "authorization_code": _mask_code(self.authorization_code),
            "card_type_name": self.card_type_name,
            "feature_config": self.feature_config,
            "feature_expires_at": self.feature_expires_at,
        }


def _mask_code(code: Optional[str]) -> str:
    """授权码脱敏：只保留首尾各 4 位，供界面展示。"""
    text = str(code or "").strip()
    if not text:
        return ""
    if len(text) <= 8:
        return "*" * len(text)
    return f"{text[:4]}{'*' * (len(text) - 8)}{text[-4:]}"


def _truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    if isinstance(value, dict):
        return _truthy(value.get("enabled", value.get("enable", False)))
    return bool(value)


def _expired(rfc3339: Optional[str]) -> bool:
    """判断时间戳是否已过期；无法解析时按未过期处理。"""
    if not rfc3339:
        return False
    text = str(rfc3339).strip()
    if text.startswith(_PERMANENT_SENTINEL):
        return False
    from datetime import datetime, timezone

    candidate = text.replace("Z", "+00:00")
    try:
        moment = datetime.fromisoformat(candidate)
    except ValueError:
        return False
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment <= datetime.now(timezone.utc)


def default_public_key_path() -> Path:
    """公钥随程序打包，不落用户数据目录，避免被替换后绕过验签。"""
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
        return base / "config" / "rsa_public_key.pem"
    return Path(__file__).resolve().parents[2] / "config" / "rsa_public_key.pem"


def load_public_key(path: Optional[os.PathLike] = None):
    key_path = Path(path) if path else default_public_key_path()
    if not key_path.exists():
        raise LicenseVerifyError(f"授权公钥文件缺失: {key_path}")
    try:
        return load_pem_public_key(key_path.read_bytes())
    except Exception as exc:  # pragma: no cover - 取决于外部文件内容
        raise LicenseVerifyError(f"授权公钥文件格式错误: {exc}") from exc


def verify_license_file(content: str, public_key_path: Optional[os.PathLike] = None) -> LicensePayload:
    """校验 base64 许可证文本，成功返回业务字段，失败抛 LicenseVerifyError。"""
    if not content or not content.strip():
        raise LicenseVerifyError("许可证内容为空")

    text = content.strip()
    try:
        decoded = base64.b64decode(text, validate=True)
        outer = json.loads(decoded.decode("utf-8"))
    except Exception as exc:
        raise LicenseVerifyError(f"许可证文件解析失败: {exc}") from exc

    if not isinstance(outer, dict):
        raise LicenseVerifyError("许可证文件结构非法")

    algorithm = str(outer.get("algorithm") or "").upper()
    if algorithm != ALGORITHM:
        raise LicenseVerifyError(f"许可证签名算法不受支持: {algorithm or '空'}")

    data = outer.get("data")
    if not isinstance(data, str) or not data:
        raise LicenseVerifyError("许可证 data 字段非法")

    signature_text = outer.get("signature")
    if not isinstance(signature_text, str) or not signature_text:
        raise LicenseVerifyError("许可证 signature 字段缺失")

    try:
        signature = base64.b64decode(signature_text, validate=True)
    except Exception as exc:
        raise LicenseVerifyError(f"许可证签名 base64 解析失败: {exc}") from exc

    message = data.encode("utf-8")
    public_key = load_public_key(public_key_path)
    pss = padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=SALT_LENGTH)
    try:
        public_key.verify(signature, message, pss, hashes.SHA256())
    except Exception as exc:
        raise LicenseVerifyError(f"许可证签名校验失败: {exc}") from exc

    try:
        payload = json.loads(data)
    except Exception as exc:
        raise LicenseVerifyError(f"许可证业务数据解析失败: {exc}") from exc
    if not isinstance(payload, dict):
        raise LicenseVerifyError("许可证业务数据结构非法")
    return LicensePayload(raw=payload)
