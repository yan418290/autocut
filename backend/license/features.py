"""功能键与路由映射：三个付费功能的授权边界。

映射集中在本文件，方便后续增删端点。判定规则（均以真实 url_map 与前端调用证据
为依据，而非凭空罗列）：

- PROTECTED_API_PREFIXES：受保护的 /api 前缀 -> 功能键元组。按最长前缀匹配，
  元组表示"任一功能已授权即放行"（ANY 语义）。
- PUBLIC_API_PREFIXES：始终放行的前缀，授权界面与共用基础设施必须可达。
- PAGE_ROUTES：功能页面路由 -> 功能键。页面本身仍会渲染，由前端根据授权状态显示
  锁定遮罩与激活弹窗，因此这里同时作为前端角标与后端判定的依据。

三个功能存在真实的共用端点（例如解说页需要配音试听、解说与混剪共用导出），
这类端点必须用 ANY 语义，否则单买一个功能的用户会走不完自己的流程；
而各功能自有的产出端点保持严格单功能归属，避免功能被间接免费使用。
"""

from typing import Dict, Optional, Tuple

# 服务端 product_features.feature_key 必须与这三个键一致
FEATURE_ORIGINAL_COMMENTARY = "original_commentary"
FEATURE_REMIX_MODE = "remix_mode"
FEATURE_AI_VOICEOVER = "ai_voiceover"

FEATURE_KEYS = (
    FEATURE_ORIGINAL_COMMENTARY,
    FEATURE_REMIX_MODE,
    FEATURE_AI_VOICEOVER,
)

FEATURE_LABELS: Dict[str, str] = {
    FEATURE_ORIGINAL_COMMENTARY: "原创剪辑解说",
    FEATURE_REMIX_MODE: "混剪模式",
    FEATURE_AI_VOICEOVER: "AI配音",
}

FEATURE_DESCRIPTIONS: Dict[str, str] = {
    FEATURE_ORIGINAL_COMMENTARY: "整集原片分析、原创解说文案与成片导出",
    FEATURE_REMIX_MODE: "素材混剪、批量混剪与自动成片",
    FEATURE_AI_VOICEOVER: "文字转配音、音色库与声音克隆",
}

ORIG = FEATURE_ORIGINAL_COMMENTARY
REMIX = FEATURE_REMIX_MODE
VOICE = FEATURE_AI_VOICEOVER

# API 前缀 -> 功能键元组（按最长前缀匹配，命中元组内任一功能即放行）
PROTECTED_API_PREFIXES: Dict[str, Tuple[str, ...]] = {
    # ---------------- 原创剪辑解说（仅解说页调用） ----------------
    "/api/commentary": (ORIG,),
    "/api/advanced/aigc": (ORIG,),
    "/api/advanced/av-force-sync": (ORIG,),
    "/api/advanced/highlight-extract": (ORIG,),
    "/api/advanced/narration-styles": (ORIG,),
    "/api/advanced/script-doctor": (ORIG,),
    "/api/advanced/script-purify": (ORIG,),
    "/api/advanced/stream/llm": (ORIG,),
    # ---------------- 混剪模式（仅混剪页调用） ----------------
    "/api/remix": (REMIX,),
    "/api/advanced/ai-dedup": (REMIX,),
    "/api/advanced/coverage-audit": (REMIX,),
    "/api/advanced/curated-remake": (REMIX,),
    "/api/advanced/force-align": (REMIX,),
    "/api/advanced/highlight": (REMIX,),
    # ---------------- AI 配音（配音产出与声音克隆训练） ----------------
    "/api/voiceover/batch-generate": (VOICE,),
    "/api/voiceover/clone-generate": (VOICE,),
    "/api/voiceover/clone-generate-and-download": (VOICE,),
    "/api/voiceover/create": (VOICE,),
    "/api/voiceover/delete": (VOICE,),
    "/api/voiceover/download-to-folder": (VOICE,),
    "/api/voiceover/generate": (VOICE,),
    "/api/voiceover/generate-and-download": (VOICE,),
    "/api/voiceover/merge": (VOICE,),
    "/api/advanced/tts": (VOICE,),
    "/api/advanced/stream/tts": (VOICE,),
    "/api/ai/tts": (VOICE,),
    "/api/ai/voiceover": (VOICE,),
    "/api/local-voice-clone/generate": (VOICE,),
    "/api/local-voice-clone/upload-train": (VOICE,),
    # ---------------- 跨功能共用：任一功能已授权即放行 ----------------
    # 解说页与编辑器都需要音色试听/配置，只有真正的配音产出要求 AI 配音授权
    "/api/voiceover": (ORIG, VOICE),
    "/api/advanced/export": (ORIG, REMIX),
    "/api/advanced/script-match": (ORIG, REMIX),
    "/api/ai/smart-clip": (ORIG, REMIX),
}

# 授权接口本身与共用基础设施必须始终可达，否则用户无法完成激活
PUBLIC_API_PREFIXES = (
    "/api/license",
    "/api/server-info",
    "/api/health",
    "/api/config",
    "/api/settings",
    "/api/system",
    "/api/logs",
)

PAGE_ROUTES: Dict[str, Tuple[str, ...]] = {
    "/commentary": (ORIG,),
    "/remix": (REMIX,),
    "/voiceover": (VOICE,),
    "/voice_config": (VOICE,),
}


def features_for_path(path: str) -> Tuple[str, ...]:
    """返回请求路径要求的功能键元组；共用或未受保护的端点返回空元组。"""
    if not path:
        return ()
    normalized = "/" + path.strip("/")
    for prefix in PUBLIC_API_PREFIXES:
        if normalized == prefix or normalized.startswith(prefix + "/"):
            return ()
    best: Tuple[str, ...] = ()
    best_len = 0
    for prefix, keys in PROTECTED_API_PREFIXES.items():
        if (normalized == prefix or normalized.startswith(prefix + "/")) and len(prefix) > best_len:
            best = keys
            best_len = len(prefix)
    return best


def features_for_page(path: str) -> Tuple[str, ...]:
    """返回页面路由要求的功能键元组。"""
    if not path:
        return ()
    return PAGE_ROUTES.get("/" + path.strip("/"), ())


def feature_for_path(path: str) -> Optional[str]:
    """返回路径的首要归属功能键（用于界面展示）；不受保护时返回 None。"""
    keys = features_for_path(path) or features_for_page(path)
    return keys[0] if keys else None
