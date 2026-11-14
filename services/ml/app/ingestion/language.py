from __future__ import annotations

import os
import re
from typing import Any

import httpx

DEVANAGARI = re.compile(r"[\u0900-\u097f]")
TAMIL = re.compile(r"[\u0b80-\u0bff]")
TELUGU = re.compile(r"[\u0c00-\u0c7f]")
KANNADA = re.compile(r"[\u0c80-\u0cff]")
MALAYALAM = re.compile(r"[\u0d00-\u0d7f]")


def detect(text: str) -> dict[str, Any]:
    letters = max(1, sum(char.isalpha() for char in text))
    scripts = [("hi", "Devanagari", DEVANAGARI), ("ta", "Tamil", TAMIL), ("te", "Telugu", TELUGU), ("kn", "Kannada", KANNADA), ("ml", "Malayalam", MALAYALAM)]
    counts = [(lang, name, len(pattern.findall(text))) for lang, name, pattern in scripts]
    lang, script, count = max(counts, key=lambda row: row[2])
    if count:
        return {"language": lang, "script": script, "confidence": min(.99, count / letters), "provider": "script_heuristic", "warnings": ["Script detection is a heuristic, not language identification."]}
    try:
        import langid
        language, score = langid.classify(text)
        return {"language": language, "script": "Latin", "confidence": max(0.0, min(1.0, 1 / (1 + abs(score)))), "provider": "langid", "warnings": []}
    except ImportError:
        return {"language": "en", "script": "Latin", "confidence": None, "provider": "fallback", "warnings": ["Install langid for Latin-script language detection; Hinglish may require review."]}


def translate(text: str, source_language: str | None, target_language: str = "en") -> dict[str, Any]:
    key = os.getenv("SARVAM_API_KEY")
    if not key:
        raise RuntimeError("SARVAM_API_KEY is not configured")
    url = os.getenv("SARVAM_TRANSLATE_URL", "https://api.sarvam.ai/translate")
    payload = {"input": text, "source_language_code": source_language or "auto", "target_language_code": target_language, "model": os.getenv("SARVAM_TRANSLATE_MODEL", "mayura:v1")}
    response = httpx.post(url, json=payload, headers={"api-subscription-key": key}, timeout=90)
    response.raise_for_status()
    result = response.json()
    translations = result.get("translated_text")
    if isinstance(translations, list):
        translations = translations[0] if translations else ""
    return {"sourceLanguage": result.get("source_language_code", source_language), "targetLanguage": target_language, "translatedText": translations or result.get("translatedText", ""), "provider": "sarvam_mayura", "warnings": []}
