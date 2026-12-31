"""授权状态服务：激活、联网校验、心跳保活与整体授权判定。

整体授权（接入时确认）：一个授权码覆盖全部功能，不再读取服务端下发的
feature_config 分项开关，只看许可证整体状态 —— 已激活、未到期、联网心跳通过
即全部功能放行；只要心跳失败（网络不可达、服务端拒绝、授权被回收），全部功能
立即锁定。
"""

import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

from backend.license import client as license_client
from backend.license import store
from backend.license.features import (
    FULL_ACCESS_DESCRIPTION,
    FULL_ACCESS_KEY,
    FULL_ACCESS_LABEL,
    PAGE_ROUTES,
    features_for_page,
    features_for_path,
)
from backend.license.fingerprint import get_hardware_fingerprint
from backend.license.verifier import LicenseVerifyError, LicensePayload, verify_license_file

logger = logging.getLogger(__name__)

REASON_OK = "ok"
REASON_DISABLED = "license_disabled"
REASON_NOT_ACTIVATED = "not_activated"
REASON_NETWORK = "network_unreachable"
REASON_SERVER = "server_rejected"
REASON_EXPIRED = "license_expired"
REASON_SIGNATURE = "license_invalid"
REASON_FINGERPRINT = "fingerprint_mismatch"

_REASON_MESSAGES = {
    REASON_OK: "",
    REASON_DISABLED: "授权校验已在配置中关闭",
    REASON_NOT_ACTIVATED: "尚未激活，请输入授权码完成激活",
    REASON_NETWORK: "无法连接授权服务器，请检查网络后重试",
    REASON_SERVER: "授权服务器拒绝了本次校验",
    REASON_EXPIRED: "授权已到期，请续费后重新激活",
    REASON_SIGNATURE: "本地许可证校验失败，请重新激活",
    REASON_FINGERPRINT: "本机硬件与许可证绑定的设备不一致，请重新激活或先解绑",
}


@dataclass
class LicenseResult:
    """激活/校验接口返回。"""

    ok: bool
    message: str = ""
    code: str = ""
    state: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {"code": 0 if self.ok else 1, "msg": self.message, "data": self.state}


def _message_for(reason: str, detail: str = "") -> str:
    base = _REASON_MESSAGES.get(reason, "功能未授权")
    if detail and reason in (REASON_SERVER, REASON_NETWORK):
        return f"{base}（{detail}）"
    return base


class LicenseService:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._config: Dict[str, Any] = {}
        self._payload: Optional[LicensePayload] = None
        self._reason: str = REASON_NOT_ACTIVATED
        self._detail: str = ""
        self._online_ok: bool = False
        self._activated: bool = False
        self._last_heartbeat_at: int = 0
        self._next_interval: int = 300
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()

    # ------------------------------------------------------------------ 配置
    def configure(self, config: Optional[Dict[str, Any]], software_version: str = "") -> None:
        with self._lock:
            self._config = dict(config or {})
            self._config.setdefault("enabled", True)
            self._config.setdefault("server_url", "")
            self._config.setdefault("product_code", "")
            self._config.setdefault("heartbeat_interval", 300)
            self._config.setdefault("timeout", 15)
            self._config.setdefault("require_online", True)
            self._config["software_version"] = software_version or self._config.get("software_version", "")
        logger.info(
            "授权模块已配置: enabled=%s server=%s product=%s",
            self.is_enabled(),
            self.server_url(),
            self.product_code(),
        )

    def is_enabled(self) -> bool:
        return bool(self._config.get("enabled", True))

    def server_url(self) -> str:
        return str(self._config.get("server_url") or "")

    def product_code(self) -> str:
        return str(self._config.get("product_code") or "").upper()

    def heartbeat_interval(self) -> int:
        try:
            return max(30, int(self._config.get("heartbeat_interval") or 300))
        except (TypeError, ValueError):
            return 300

    def _timeout(self) -> float:
        try:
            return float(self._config.get("timeout") or 15)
        except (TypeError, ValueError):
            return 15.0

    # ------------------------------------------------------------ 本地许可证
    def _load_local(self) -> Optional[LicensePayload]:
        text = store.read_license_text()
        if not text:
            self._reason = REASON_NOT_ACTIVATED
            self._detail = ""
            return None
        try:
            payload = verify_license_file(text)
        except LicenseVerifyError as exc:
            logger.warning("本地许可证校验失败: %s", exc)
            self._reason = REASON_SIGNATURE
            self._detail = str(exc)
            return None
        if payload.hardware_fingerprint and payload.hardware_fingerprint != get_hardware_fingerprint():
            self._reason = REASON_FINGERPRINT
            self._detail = ""
            return None
        return payload

    def _license_expired(self, payload: LicensePayload) -> bool:
        if payload.is_permanent:
            return False
        from backend.license.verifier import _expired  # 复用同一时间解析口径

        return _expired(payload.expires_at)

    # ------------------------------------------------------------------ 状态
    def _unlocked(self) -> bool:
        """整体授权放行判定：授权校验关闭，或已激活 + 心跳通过 + 原因正常。"""
        if not self.is_enabled():
            return True
        return bool(self._payload is not None and self._online_ok and self._reason == REASON_OK)

    def public_state(self) -> Dict[str, Any]:
        with self._lock:
            payload = self._payload
            unlocked = self._unlocked()
            return {
                "enabled": self.is_enabled(),
                "activated": self._activated,
                "online": self._online_ok,
                "unlocked": unlocked,
                "locked": not unlocked,
                "feature": FULL_ACCESS_KEY,
                "label": FULL_ACCESS_LABEL,
                "description": FULL_ACCESS_DESCRIPTION,
                "reason": self._reason if not unlocked else REASON_OK,
                "message": "" if unlocked else _message_for(self._reason, self._detail),
                "server_url": self.server_url(),
                "product_code": self.product_code(),
                "hardware_fingerprint": get_hardware_fingerprint(),
                "require_online": bool(self._config.get("require_online", True)),
                "heartbeat_interval": self._next_interval or self.heartbeat_interval(),
                "last_heartbeat_at": self._last_heartbeat_at,
                "license": payload.to_public_dict() if payload else None,
                "page_routes": dict(PAGE_ROUTES),
            }

    def is_feature_enabled(self, key: str) -> bool:
        with self._lock:
            return self._unlocked()

    def check_path(self, path: str) -> Dict[str, Any]:
        """返回路径的授权判定：整体授权只有一把锁，全部受保护路径统一放行/锁定。"""
        keys = features_for_path(path) or features_for_page(path)
        if not self.is_enabled() or not keys:
            return {"allowed": True, "feature": keys[0] if keys else None, "required_features": list(keys)}
        with self._lock:
            unlocked = self._unlocked()
            reason = self._reason
            detail = self._detail
        if unlocked:
            return {
                "allowed": True,
                "feature": FULL_ACCESS_KEY,
                "required_features": [FULL_ACCESS_KEY],
                "feature_label": FULL_ACCESS_LABEL,
                "reason": REASON_OK,
                "message": "",
            }
        return {
            "allowed": False,
            "feature": FULL_ACCESS_KEY,
            "required_features": [FULL_ACCESS_KEY],
            "feature_label": FULL_ACCESS_LABEL,
            "reason": reason,
            "message": _message_for(reason, detail),
        }

    # ------------------------------------------------------------------ 校验
    def verify_local(self) -> None:
        """仅做本地校验并刷新状态（不联网），用于启动瞬间给出初始状态。"""
        with self._lock:
            if not self.is_enabled():
                self._reason = REASON_DISABLED
                self._detail = ""
                self._online_ok = True
                self._payload = None
                self._activated = False
                return
            self._payload = self._load_local()
            self._activated = self._payload is not None
            if self._payload is None:
                self._online_ok = False
                return
            if self._license_expired(self._payload):
                self._reason = REASON_EXPIRED
                self._online_ok = False
                return
            # 已联网校验通过的有效状态不能被每次本地复查清掉；只有尚未在线通过时才置为待联网。
            if not self._online_ok or self._reason != REASON_OK:
                self._online_ok = False
                self._reason = REASON_NETWORK

    def check_online(self, *, reason_hint: str = "") -> bool:
        """联网校验：激活过则心跳，未激活则失败返回。"""
        with self._lock:
            if not self.is_enabled():
                self.verify_local()
                return True
            payload = self._payload or self._load_local()
            self._payload = payload
            self._activated = payload is not None
            if payload is None:
                if self._reason == REASON_OK:
                    self._reason = REASON_NOT_ACTIVATED
                self._online_ok = False
                return False
            if self._license_expired(payload):
                self._reason = REASON_EXPIRED
                self._online_ok = False
                return False

            response = license_client.heartbeat(
                self.server_url(),
                payload.license_key,
                get_hardware_fingerprint(),
                config_updated_at=payload.config_updated_at,
                software_version=str(self._config.get("software_version") or ""),
                timeout=self._timeout(),
            )
            self._last_heartbeat_at = int(time.time())
            if not response.ok:
                self._online_ok = False
                self._reason = REASON_NETWORK if (response.error or "").startswith("network") else REASON_SERVER
                self._detail = response.message or response.code or ""
                self._next_interval = min(self.heartbeat_interval(), 60)
                logger.warning("授权心跳失败: %s %s", response.code, response.message)
                return False

            data = response.data or {}
            interval = data.get("heartbeat_interval")
            try:
                self._next_interval = max(30, int(interval)) if interval else self.heartbeat_interval()
            except (TypeError, ValueError):
                self._next_interval = self.heartbeat_interval()

            if data.get("config_updated") and data.get("license_file"):
                try:
                    fresh = verify_license_file(str(data["license_file"]))
                    store.write_license_text(str(data["license_file"]))
                    self._payload = fresh
                    logger.info("授权配置已更新，本地许可证已覆盖")
                except LicenseVerifyError as exc:
                    self._reason = REASON_SIGNATURE
                    self._detail = str(exc)
                    self._online_ok = False
                    return False
            else:
                self._payload = payload

            if self._license_expired(self._payload):
                self._reason = REASON_EXPIRED
                self._online_ok = False
                return False

            self._online_ok = True
            self._reason = REASON_OK
            self._detail = reason_hint
            return True

    def activate(self, authorization_code: str, server_url: str = "") -> LicenseResult:
        code = (authorization_code or "").strip()
        if not self.is_enabled():
            return LicenseResult(False, "授权校验已被配置关闭，无需激活", state=self.public_state())
        if not code:
            return LicenseResult(False, "请输入授权码", state=self.public_state())

        target = (server_url or "").strip() or self.server_url()
        if not target:
            return LicenseResult(False, "未配置授权服务器地址", state=self.public_state())
        try:
            target = license_client.normalize_server_url(target)
        except license_client.LicenseServerError as exc:
            return LicenseResult(False, str(exc), state=self.public_state())

        response = license_client.activate(
            target,
            code,
            get_hardware_fingerprint(),
            product_code=self.product_code(),
            software_version=str(self._config.get("software_version") or ""),
            device_info={"app": "黑虎AI智剪", "version": str(self._config.get("software_version") or "")},
            timeout=self._timeout(),
        )
        if not response.ok:
            message = response.message or "激活失败，请检查授权码"
            if response.code == "300001":
                message = "授权码不存在，请核对后重试"
            elif response.code == "300004":
                message = "该授权码的激活设备数已达上限"
            elif response.code == "300018":
                message = "授权码已绑定其他设备，请先在原设备解绑"
            elif response.code == "300019":
                message = "产品未启用或与授权码不匹配，请联系客服"
            elif response.code == "300020":
                message = "授权码与本产品不匹配，请联系客服"
            elif (response.error or "").startswith("network"):
                message = f"无法连接授权服务器 {target}，请检查网络"
            return LicenseResult(False, message, code=response.code, state=self.public_state())

        license_file = str((response.data or {}).get("license_file") or "")
        if not license_file:
            return LicenseResult(False, "服务端未返回许可证内容", code=response.code, state=self.public_state())
        try:
            payload = verify_license_file(license_file)
        except LicenseVerifyError as exc:
            return LicenseResult(False, f"许可证校验失败：{exc}", code=response.code, state=self.public_state())

        store.write_license_text(license_file)
        store.write_state(
            {
                "authorization_code": code,
                "server_url": target,
                "product_code": payload.product_code or self.product_code(),
                "activated_at": int(time.time()),
                "hardware_fingerprint": get_hardware_fingerprint(),
            }
        )
        with self._lock:
            if target != self.server_url():
                self._config["server_url"] = target
            self._payload = payload
            self._activated = True
            self._online_ok = True
            self._reason = REASON_OK
            self._detail = ""
        state = self.public_state()
        self.start_heartbeat()
        return LicenseResult(True, "激活成功，全部功能已解锁", code=response.code, state=state)

    def deactivate(self) -> LicenseResult:
        store.clear()
        self.verify_local()
        return LicenseResult(True, "已清除本机授权，功能已锁定", state=self.public_state())

    # ------------------------------------------------------------------ 心跳
    def start_heartbeat(self) -> None:
        if not self.is_enabled():
            return
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self._stop.clear()
            self._thread = threading.Thread(target=self._heartbeat_loop, name="license-heartbeat", daemon=True)
            self._thread.start()

    def stop_heartbeat(self) -> None:
        self._stop.set()

    def _heartbeat_due(self) -> bool:
        if not self._last_heartbeat_at:
            return True
        interval = self._next_interval or self.heartbeat_interval()
        return time.time() - self._last_heartbeat_at >= interval

    def _heartbeat_loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.check_online()
            except Exception:  # 心跳线程不允许因异常退出
                logger.exception("授权心跳异常")
            wait = self._next_interval or self.heartbeat_interval()
            if self._stop.wait(wait):
                break

    def status(self, *, force_online: bool = False) -> LicenseResult:
        self.verify_local()
        if self.is_enabled() and self._activated and (force_online or self._heartbeat_due()):
            self.check_online()
        return LicenseResult(True, "ok", state=self.public_state())


_service: Optional[LicenseService] = None
_service_lock = threading.Lock()


def get_license_service() -> LicenseService:
    global _service
    with _service_lock:
        if _service is None:
            _service = LicenseService()
        return _service
