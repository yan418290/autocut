"""授权服务端 HTTP 客户端。

只与配置里显式指定的授权服务器通信：不走系统代理（trust_env=False）、
不跟随重定向（allow_redirects=False）、带固定超时。失败时返回结构化结果，
不抛异常，由上层决定锁定策略。
"""

import logging
from dataclasses import dataclass
from typing import Any, Dict, Optional
from urllib.parse import urlsplit, urlunsplit

import requests

logger = logging.getLogger(__name__)

SUCCESS_CODE = "000000"
ACTIVATE_PATH = "/api/v1/activate"
HEARTBEAT_PATH = "/api/v1/heartbeat"


class LicenseServerError(Exception):
    """服务器地址非法。"""


@dataclass
class ServerResponse:
    ok: bool
    code: str = ""
    message: str = ""
    data: Dict[str, Any] = None  # type: ignore[assignment]
    http_status: int = 0
    error: Optional[str] = None

    def __post_init__(self) -> None:
        if self.data is None:
            self.data = {}


def normalize_server_url(raw: str) -> str:
    """补全协议、去掉末尾斜杠与多余的 /api/v1 后缀。"""
    text = (raw or "").strip()
    if not text:
        raise LicenseServerError("授权服务器地址为空")
    if "://" not in text:
        text = "https://" + text
    parts = urlsplit(text)
    if parts.scheme not in ("http", "https"):
        raise LicenseServerError(f"不支持的授权服务器协议: {parts.scheme}")
    if not parts.netloc:
        raise LicenseServerError("授权服务器地址缺少主机名")
    path = parts.path.rstrip("/")
    for suffix in (ACTIVATE_PATH, HEARTBEAT_PATH, "/api/v1", "/api"):
        if path.endswith(suffix):
            path = path[: -len(suffix)]
            break
    return urlunsplit((parts.scheme, parts.netloc, path.rstrip("/"), "", ""))


def _post(base_url: str, path: str, payload: Dict[str, Any], timeout: float) -> ServerResponse:
    url = normalize_server_url(base_url) + path
    session = requests.Session()
    session.trust_env = False
    try:
        response = session.post(
            url,
            json=payload,
            timeout=timeout,
            allow_redirects=False,
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "X-User-Language": "zh-CN",
            },
        )
    except requests.exceptions.RequestException as exc:
        logger.warning("授权服务请求失败 %s: %s", url, exc)
        return ServerResponse(ok=False, error=f"network:{exc.__class__.__name__}", message=str(exc))
    finally:
        session.close()

    if response.status_code in (301, 302, 303, 307, 308):
        return ServerResponse(
            ok=False,
            http_status=response.status_code,
            error="redirect",
            message="授权服务器返回重定向，已拒绝跟随",
        )

    try:
        body = response.json()
    except ValueError:
        return ServerResponse(
            ok=False,
            http_status=response.status_code,
            error=f"http:{response.status_code}",
            message=(response.text or "")[:200],
        )
    if not isinstance(body, dict):
        return ServerResponse(ok=False, http_status=response.status_code, error="bad_payload", message="响应格式非法")

    code = str(body.get("code") or "")
    message = str(body.get("message") or body.get("msg") or "")
    data = body.get("data")
    if code == SUCCESS_CODE and response.status_code == 200:
        return ServerResponse(ok=True, code=code, message=message, data=data if isinstance(data, dict) else {}, http_status=response.status_code)
    return ServerResponse(
        ok=False,
        code=code,
        message=message or f"服务端返回错误码 {code}",
        data=data if isinstance(data, dict) else {},
        http_status=response.status_code,
        error=f"business:{code}" if code else f"http:{response.status_code}",
    )


def activate(
    base_url: str,
    authorization_code: str,
    hardware_fingerprint: str,
    product_code: str = "",
    software_version: str = "",
    device_info: Optional[Dict[str, str]] = None,
    timeout: float = 15.0,
) -> ServerResponse:
    payload: Dict[str, Any] = {
        "authorization_code": (authorization_code or "").strip(),
        "hardware_fingerprint": (hardware_fingerprint or "").strip(),
        "device_info": device_info or {},
    }
    if product_code:
        payload["product_code"] = product_code.strip().upper()
    if software_version:
        payload["software_version"] = software_version
    return _post(base_url, ACTIVATE_PATH, payload, timeout)


def heartbeat(
    base_url: str,
    license_key: str,
    hardware_fingerprint: str,
    config_updated_at: Optional[str] = None,
    software_version: str = "",
    usage_data: Optional[Dict[str, Any]] = None,
    timeout: float = 15.0,
) -> ServerResponse:
    payload: Dict[str, Any] = {
        "license_key": (license_key or "").strip(),
        "hardware_fingerprint": (hardware_fingerprint or "").strip(),
    }
    if config_updated_at:
        payload["config_updated_at"] = config_updated_at
    if software_version:
        payload["software_version"] = software_version
    if usage_data:
        payload["usage_data"] = usage_data
    return _post(base_url, HEARTBEAT_PATH, payload, timeout)
