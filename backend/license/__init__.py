"""黑虎AI智剪 - 功能级授权客户端。

与 license-manager 服务端对接：激活（授权码 + 硬件指纹）、本地 RSA-PSS 验签、
心跳保活，并把服务端下发的 feature_config 转成三个功能的可用状态：

- original_commentary 原创剪辑解说
- remix_mode          混剪模式
- ai_voiceover        AI 配音

策略（由用户在接入时确认）：必须联网才能使用功能。本地即使存在合法签名的
许可证文件，只要心跳失败（网络不可达 / 服务端拒绝）也会锁定全部功能。
"""

from backend.license.features import (
    FEATURE_KEYS,
    FEATURE_LABELS,
    PAGE_ROUTES,
    PROTECTED_API_PREFIXES,
    feature_for_path,
    features_for_page,
    features_for_path,
)
from backend.license.fingerprint import get_hardware_fingerprint
from backend.license.verifier import LicenseVerifyError, verify_license_file
from backend.license.service import LicenseResult, get_license_service

__all__ = [
    "FEATURE_KEYS",
    "FEATURE_LABELS",
    "PAGE_ROUTES",
    "PROTECTED_API_PREFIXES",
    "feature_for_path",
    "features_for_page",
    "features_for_path",
    "get_hardware_fingerprint",
    "LicenseVerifyError",
    "verify_license_file",
    "LicenseResult",
    "get_license_service",
]
