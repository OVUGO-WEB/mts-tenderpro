"""
BYOK — Provider Key Detection (apps/api/core/providers/detect.py)

Detects AI provider from pasted API key using pattern matching.
Best-effort heuristics — confidence scored, never 100%.
"""
from __future__ import annotations

import re
from typing import Any, Literal

Provider = Literal[
    "openai", "anthropic", "groq", "openrouter", "cohere", "mistral",
    "google_ai_studio", "azure_openai", "stability", "ollama", "unknown"
]

# Pattern matching ordered by specificity (MOST specific first).
# Only patterns with known prefixes are used. Opaque keys return "unknown".
# For "sk-" keys: stability (40+ chars) checked before openai (20-39 chars).
_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("openrouter",     re.compile(r"^sk-or-v1-[A-Za-z0-9]{20,}$")),
    ("groq",           re.compile(r"^gsk_[A-Za-z0-9]{20,}$")),
    ("anthropic",      re.compile(r"^sk-ant-[A-Za-z0-9]{20,}$")),
    ("google_ai_studio", re.compile(r"^AIza[0-9A-Za-z\-_]{35}$")),
    ("cohere",         re.compile(r"^co-[A-Za-z0-9]{40,}$")),
    ("stability",      re.compile(r"^sk-[A-Za-z0-9]{40,}$")),
    ("openai",         re.compile(r"^sk-[A-Za-z0-9]{20,39}$")),
]

# Provider metadata for UI hints
_PROVIDER_INFO: dict[str, dict[str, Any]] = {
    "openai": {
        "label": "OpenAI",
        "models": ["gpt-4o", "gpt-4o-mini", "gpt-4-turbo", "o1-preview"],
        "base_url": "https://api.openai.com/v1",
        "needs_base_url": False,
        "docs_url": "https://platform.openai.com/api-keys",
    },
    "anthropic": {
        "label": "Anthropic",
        "models": ["claude-sonnet-4-20250514", "claude-3-5-sonnet-20241022", "claude-3-haiku-20240307"],
        "base_url": "https://api.anthropic.com",
        "needs_base_url": False,
        "docs_url": "https://console.anthropic.com/settings/keys",
    },
    "groq": {
        "label": "Groq",
        "models": ["llama-3.3-70b-versatile", "mixtral-8x7b-32768"],
        "base_url": "https://api.groq.com/openai/v1",
        "needs_base_url": False,
        "docs_url": "https://console.groq.com/keys",
    },
    "openrouter": {
        "label": "OpenRouter",
        "models": ["auto", "anthropic/claude-3.5-sonnet", "openai/gpt-4o"],
        "base_url": "https://openrouter.ai/api/v1",
        "needs_base_url": False,
        "docs_url": "https://openrouter.ai/keys",
    },
    "google_ai_studio": {
        "label": "Google AI Studio",
        "models": ["gemini-1.5-pro", "gemini-1.5-flash", "gemini-2.0-flash"],
        "base_url": "https://generativelanguage.googleapis.com",
        "needs_base_url": False,
        "docs_url": "https://aistudio.google.com/apikey",
    },
    "azure_openai": {
        "label": "Azure OpenAI",
        "models": ["gpt-4o", "gpt-4o-mini"],
        "base_url": "",
        "needs_base_url": True,
        "docs_url": "https://learn.microsoft.com/en-us/azure/ai-services/openai/",
    },
    "cohere": {
        "label": "Cohere",
        "models": ["command-r-plus", "command-r"],
        "base_url": "https://api.cohere.com",
        "needs_base_url": False,
        "docs_url": "https://dashboard.cohere.com/api-keys",
    },
    "mistral": {
        "label": "Mistral",
        "models": ["mistral-large-latest", "mistral-small-latest"],
        "base_url": "https://api.mistral.ai",
        "needs_base_url": False,
        "docs_url": "https://console.mistral.ai/api-keys/",
    },
    "ollama": {
        "label": "Local Ollama",
        "models": ["llama3.3", "mixtral", "codellama"],
        "base_url": "http://localhost:11434",
        "needs_base_url": True,
        "docs_url": "https://ollama.com/",
    },
    "stability": {
        "label": "Stability AI",
        "models": ["stable-diffusion-xl", "stable-diffusion-3"],
        "base_url": "https://api.stability.ai",
        "needs_base_url": False,
        "docs_url": "https://platform.stability.ai/",
    },
}


def mask_key(key: str) -> str:
    """Mask an API key for safe display/logging."""
    if not key:
        return ""
    if len(key) <= 10:
        return "*" * max(4, len(key) // 2)
    return f"{key[:6]}…{key[-4:]}"


def inspect_key(key: str) -> dict[str, Any]:
    """Detect provider from API key using pattern matching.

    Returns dict with provider, confidence, masked key, and metadata.
    """
    k = key.strip() if key else ""
    if not k:
        return {
            "provider": "unknown",
            "confidence": 0.0,
            "masked": "",
            "needs_base_url": False,
            "label": "Unknown",
        }

    # Try pattern matching
    for name, pattern in _PATTERNS:
        if pattern.match(k):
            info = _PROVIDER_INFO.get(name, {})
            return {
                "provider": name,
                "confidence": 0.9,
                "masked": mask_key(k),
                "needs_base_url": info.get("needs_base_url", False),
                "label": info.get("label", name),
                "base_url": info.get("base_url"),
                "models": info.get("models", []),
            }

    # Azure OpenAI keys are indistinguishable without endpoint
    maybe_azure = len(k) in (32, 64) and k.isalnum()

    if maybe_azure:
        return {
            "provider": "azure_openai",
            "confidence": 0.4,
            "masked": mask_key(k),
            "needs_base_url": True,
            "label": "Azure OpenAI (probable)",
            "base_url": None,
            "models": _PROVIDER_INFO["azure_openai"]["models"],
        }

    return {
        "provider": "unknown",
        "confidence": 0.0,
        "masked": mask_key(k),
        "needs_base_url": False,
        "label": "Unknown provider",
        "base_url": None,
        "models": [],
    }


def get_provider_info(provider: str) -> dict[str, Any]:
    """Get metadata for a known provider."""
    return _PROVIDER_INFO.get(provider, {
        "label": provider,
        "models": [],
        "base_url": "",
        "needs_base_url": False,
    })
