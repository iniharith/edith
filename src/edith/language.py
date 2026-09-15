from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

LanguageCode = Literal["en", "ms", "mixed"]

_MS = {
    "anda",
    "apa",
    "baiki",
    "boleh",
    "dalam",
    "dan",
    "dengan",
    "fail",
    "fungsi",
    "ini",
    "jangan",
    "kenapa",
    "ralat",
    "saya",
    "semak",
    "selepas",
    "terangkan",
    "teruskan",
    "ujian",
    "untuk",
    "yang",
}
_EN = {
    "after",
    "and",
    "can",
    "error",
    "explain",
    "file",
    "fix",
    "for",
    "function",
    "please",
    "test",
    "the",
    "this",
    "to",
    "why",
    "with",
}
_EXPLICIT_MS = re.compile(r"(?i)\b(?:jawab|balas|terangkan)\s+(?:dalam\s+)?bahasa melayu\b")
_EXPLICIT_EN = re.compile(r"(?i)\b(?:reply|answer|explain)\s+in\s+english\b")


@dataclass(frozen=True, slots=True)
class LanguageProfile:
    mode: LanguageCode
    confidence: float
    explicit: bool = False
    inherited: bool = False


def detect_language(text: str, previous: LanguageCode | None = None) -> LanguageProfile:
    if _EXPLICIT_MS.search(text):
        return LanguageProfile("ms", 1.0, explicit=True)
    if _EXPLICIT_EN.search(text):
        return LanguageProfile("en", 1.0, explicit=True)
    sanitized = re.sub(r"```[\s\S]*?```|`[^`]+`|https?://\S+|[A-Za-z]:\\\S+", " ", text)
    words = re.findall(r"[A-Za-z]+", sanitized.casefold())
    ms = sum(word in _MS for word in words)
    en = sum(word in _EN for word in words)
    evidence = ms + en
    if evidence == 0 or (len(words) <= 2 and evidence <= 1):
        if previous is not None:
            return LanguageProfile(previous, 0.6, inherited=True)
        return LanguageProfile("en", 0.2)
    if ms and en and min(ms, en) / max(ms, en) >= 0.4:
        return LanguageProfile("mixed", min(1.0, evidence / 5))
    mode: LanguageCode = "ms" if ms > en else "en"
    return LanguageProfile(mode, min(1.0, abs(ms - en) / max(1, evidence) + 0.4))


def response_language(profile: LanguageProfile) -> Literal["en", "ms"]:
    if profile.mode == "mixed":
        return "ms"
    return profile.mode


def language_policy(profile: LanguageProfile) -> str:
    selected = response_language(profile)
    return (
        f"Response language for this turn: {selected}. Detected mode: {profile.mode}. "
        "Use natural Malaysian Bahasa Melayu, not Indonesian localization, when responding "
        "in ms. For mixed input, use natural Malaysian code-switching unless an explicit "
        "output language was requested. Preserve code, identifiers, paths, commands, package "
        "names, API names, environment variables, exception types, diagnostic codes, and "
        "quoted logs exactly. Never translate an identifier unless the user explicitly asks "
        "to rename it. Keep JSON action keys, tool names, and argument names in English. "
        "Quote observed diagnostics exactly, then explain their cause and repair in the "
        "selected response language."
    )


_MESSAGES = {
    "permission_required": {
        "en": "Permission required for this exact tool call.",
        "ms": "Keizinan diperlukan untuk panggilan alat yang tepat ini.",
    },
    "approval_invalid": {
        "en": "Approval was invalid or expired.",
        "ms": "Kelulusan tidak sah atau telah tamat tempoh.",
    },
    "cancelled": {
        "en": "Task cancelled by the user.",
        "ms": "Tugasan dibatalkan oleh pengguna.",
    },
}


def localized_message(key: str, profile: LanguageProfile, bilingual_safety: bool = False) -> str:
    messages = _MESSAGES[key]
    if bilingual_safety:
        return f"{messages['en']} / {messages['ms']}"
    return messages[response_language(profile)]
