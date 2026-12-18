"""整体授权路由映射：一个授权覆盖全部功能。

不再按功能分别授权（原创剪辑解说 / 混剪模式 / AI 配音）：服务端下发的
feature_config 分项开关不再参与判定，只看许可证整体状态 —— 已激活、未到期、
联网心跳通过即全部功能放行；否则全部锁定并统一返回 403 LICENSE_REQUIRED。

- PROTECTED_API_PREFIXES：受保护的 /api 前缀，同一把锁整体放行。
- PUBLIC_API_PREFIXES：始终放行的前缀，授权界面与共用基础设施必须可达。
- PAGE_ROUTES：受保护页面路由，页面照常渲染，由前端根据整体授权状态加锁。
"""

from typing import Dict, Optional, Tuple

FULL_ACCESS_KEY = "full_access"
FULL_ACCESS_LABEL = "整体授权"
FULL_ACCESS_DESCRIPTION = "一个授权码解锁全部功能：原创剪辑解说、混剪模式、AI 配音"

# 兼容旧导出：整体授权只有一个标识
FEATURE_KEYS: Tuple[str, ...] = (FULL_ACCESS_KEY,)
FEATURE_LABELS: Dict[str, str] = {FULL_ACCESS_KEY: FULL_ACCESS_LABEL}
FEATURE_DESCRIPTIONS: Dict[str, str] = {FULL_ACCESS_KEY: FULL_ACCESS_DESCRIPTION}

# 受保护的 /api 前缀（不再区分功能归属）
PROTECTED_API_PREFIXES: Tuple[str, ...] = (
    # 原创剪辑解说
    "/api/commentary",
    "/api/advanced/aigc",
    "/api/advanced/av-force-sync",
    "/api/advanced/highlight-extract",
    "/api/advanced/narration-styles",
    "/api/advanced/script-doctor",
    "/api/advanced/script-purify",
    "/api/advanced/stream/llm",
    # 混剪模式
    "/api/remix",
    "/api/advanced/ai-dedup",
    "/api/advanced/coverage-audit",
    "/api/advanced/curated-remake",
    "/api/advanced/force-align",
    "/api/advanced/highlight",
    # AI 配音
    "/api/voiceover",
    "/api/advanced/tts",
    "/api/advanced/stream/tts",
    "/api/ai/tts",
    "/api/ai/voiceover",
    "/api/local-voice-clone/generate",
    "/api/local-voice-clone/upload-train",
    # 成片导出与编辑器共用智能剪辑
    "/api/advanced/export",
    "/api/advanced/script-match",
    "/api/ai/smart-clip",
)

# 授权接口本身与共用基础设施必须始终可达，否则用户无法完成激活
PUBLIC_API_PREFIXES: Tuple[str, ...] = (
    "/api/license",
    "/api/server-info",
    "/api/health",
    "/api/config",
    "/api/settings",
    "/api/system",
    "/api/logs",
)

PAGE_ROUTES: Dict[str, Tuple[str, ...]] = {
    "/commentary": (FULL_ACCESS_KEY,),
    "/remix": (FULL_ACCESS_KEY,),
    "/voiceover": (FULL_ACCESS_KEY,),
    "/voice_config": (FULL_ACCESS_KEY,),
}


def features_for_path(path: str) -> Tuple[str, ...]:
    """返回请求路径是否受保护；受保护返回整体授权标识，否则返回空元组。"""
    if not path:
        return ()
    normalized = "/" + path.strip("/")
    for prefix in PUBLIC_API_PREFIXES:
        if normalized == prefix or normalized.startswith(prefix + "/"):
            return ()
    for prefix in PROTECTED_API_PREFIXES:
        if normalized == prefix or normalized.startswith(prefix + "/"):
            return (FULL_ACCESS_KEY,)
    return ()


def features_for_page(path: str) -> Tuple[str, ...]:
    """返回页面路由是否受保护。"""
    if not path:
        return ()
    return PAGE_ROUTES.get("/" + path.strip("/"), ())


def feature_for_path(path: str) -> Optional[str]:
    """返回受保护路径的授权标识（用于界面展示）；不受保护时返回 None。"""
    keys = features_for_path(path) or features_for_page(path)
    return keys[0] if keys else None
