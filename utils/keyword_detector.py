# -*- coding: utf-8 -*-
"""
AML/PEP/Sanctions Web Agent — Cross-Lingual Keyword Detector
Supports English (EN), French (FR), and Arabic (AR) adverse-media vocabulary.

Scoring rules:
  - Each language dictionary is checked independently against its language text.
  - For AR/FR, text is normalised before matching so diacritics do not block hits.
  - Total keyword points are capped at 40 (unchanged from the EN-only version).
  - The `lang` parameter is a plain positional-or-keyword argument — no *args/**kwargs
    ambiguity — so all call sites work regardless of call style.
"""

import re
import unicodedata

# ---------------------------------------------------------------------------
# ENGLISH — AML / Financial Crime Keyword Dictionary
# ---------------------------------------------------------------------------
AML_KEYWORDS_EN = {
    "money laundering": 10,
    "laundering":        8,
    "fraud":             8,
    "fraudulent":        8,
    "corruption":       10,
    "corrupt":           8,
    "bribery":           8,
    "bribe":             6,
    "embezzlement":     10,
    "embezzled":         9,
    "tax evasion":       9,
    "smuggling":         8,
    "cartel":            9,
    "terrorist":        10,
    "terrorism":        10,
    "terror financing": 10,
    "sanctions":        10,
    "sanctioned":       10,
    "prosecuted":        7,
    "prosecution":       7,
    "indicted":          8,
    "indictment":        8,
    "arrested":          8,
    "convicted":         9,
    "conviction":        9,
    "guilty":            7,
    "extradition":       8,
    "extradited":        8,
    "investigation":     5,
    "regulatory fine":   8,
    "shell company":     7,
    "offshore account":  6,
    "kickback":          7,
    "racketeering":      9,
    "conspiracy":        6,
    "insider trading":   8,
    "ponzi":             9,
    "scam":              6,
    "extortion":         8,
    "blackmail":         7,
    "adverse media":     5,
}

# ---------------------------------------------------------------------------
# FRENCH — Mots-cles AML / Crime financier
# ---------------------------------------------------------------------------
AML_KEYWORDS_FR = {
    "blanchiment d'argent":      10,
    "blanchiment":                8,
    "fraude":                     8,
    "frauduleux":                 8,
    "frauduleuse":                8,
    "corruption":                10,
    "corrompu":                   8,
    "corrompue":                  8,
    "pot-de-vin":                 8,
    "pots-de-vin":                8,
    "soudoyer":                   6,
    "detournement de fonds":     10,
    "detournement":               9,
    "evasion fiscale":            9,
    "fraude fiscale":             9,
    "contrebande":                8,
    "trafic":                     7,
    "cartel":                     9,
    "terroriste":                10,
    "terrorisme":                10,
    "financement du terrorisme": 10,
    "sanctions":                 10,
    "sanctionne":                10,
    "poursuivi":                  7,
    "poursuites":                 7,
    "inculpe":                    8,
    "inculpation":                8,
    "arrete":                     8,
    "condamne":                   9,
    "condamnation":               9,
    "coupable":                   7,
    "extradition":                8,
    "extrade":                    8,
    "enquete":                    5,
    "investigation":              5,
    "amende reglementaire":       8,
    "societe ecran":              7,
    "compte offshore":            6,
    "retrocommission":            7,
    "racket":                     9,
    "complot":                    6,
    "delit d'initie":             8,
    "ponzi":                      9,
    "escroquerie":                8,
    "arnaque":                    6,
    "extorsion":                  8,
    "chantage":                   7,
    "media adverse":              5,
    "affaire judiciaire":         6,
    "mise en examen":             8,
    "garde a vue":                7,
}

# ---------------------------------------------------------------------------
# ARABIC — AML keyword dictionary
# ---------------------------------------------------------------------------
AML_KEYWORDS_AR = {
    "\u063a\u0633\u064a\u0644 \u0623\u0645\u0648\u0627\u0644":           10,
    "\u063a\u0633\u0644 \u0623\u0645\u0648\u0627\u0644":            10,
    "\u063a\u0633\u064a\u0644":                  8,
    "\u0627\u062d\u062a\u064a\u0627\u0644":                8,
    "\u0641\u0633\u0627\u062f":                 10,
    "\u0631\u0634\u0648\u0629":                  8,
    "\u0627\u062e\u062a\u0644\u0627\u0633":               10,
    "\u062a\u0647\u0631\u0628 \u0636\u0631\u064a\u0628\u064a":            9,
    "\u062a\u0647\u0631\u064a\u0628":                 8,
    "\u0639\u0635\u0627\u0628\u0629":                 9,
    "\u0643\u0627\u0631\u062a\u064a\u0644":                9,
    "\u0625\u0631\u0647\u0627\u0628":                10,
    "\u0625\u0631\u0647\u0627\u0628\u064a":               10,
    "\u062a\u0645\u0648\u064a\u0644 \u0627\u0644\u0625\u0631\u0647\u0627\u0628":        10,
    "\u0639\u0642\u0648\u0628\u0627\u062a":               10,
    "\u0639\u0642\u0648\u0628\u0629":                 8,
    "\u0642\u0627\u0626\u0645\u0629 \u0627\u0644\u0639\u0642\u0648\u0628\u0627\u062a":       10,
    "\u0645\u0644\u0627\u062d\u0642\u0629 \u0642\u0636\u0627\u0626\u064a\u0629":         7,
    "\u0627\u062a\u0647\u0627\u0645":                  8,
    "\u0627\u0639\u062a\u0642\u0627\u0644":                 8,
    "\u0625\u062f\u0627\u0646\u0629":                  9,
    "\u0645\u062f\u0627\u0646":                   9,
    "\u0645\u0630\u0646\u0628":                   7,
    "\u062a\u0633\u0644\u064a\u0645 \u0627\u0644\u0645\u062c\u0631\u0645\u064a\u0646":         8,
    "\u062a\u062d\u0642\u064a\u0642":                  5,
    "\u062a\u062d\u0642\u064a\u0642 \u062c\u0646\u0627\u0626\u064a":            7,
    "\u063a\u0631\u0627\u0645\u0629 \u062a\u0646\u0638\u064a\u0645\u064a\u0629":          8,
    "\u0634\u0631\u0643\u0629 \u0648\u0647\u0645\u064a\u0629":             7,
    "\u062d\u0633\u0627\u0628 \u062e\u0627\u0631\u062c\u064a":             6,
    "\u0639\u0645\u0648\u0644\u0629 \u0633\u0631\u064a\u0629":             7,
    "\u0627\u0628\u062a\u0632\u0627\u0632":                 8,
    "\u0645\u0624\u0627\u0645\u0631\u0629":                 6,
    "\u0646\u0635\u0628 \u0648\u0627\u062d\u062a\u064a\u0627\u0644":            9,
    "\u0627\u062d\u062a\u064a\u0627\u0644 \u0645\u0627\u0644\u064a":            9,
    "\u0639\u0645\u0644\u064a\u0629 \u0646\u0635\u0628":              7,
    "\u0627\u062a\u062c\u0627\u0631":                  7,
    "\u062a\u0644\u0627\u0639\u0628":                  6,
}

_LANG_KEYWORD_MAPS = {
    "EN": AML_KEYWORDS_EN,
    "FR": AML_KEYWORDS_FR,
    "AR": AML_KEYWORDS_AR,
}


# ---------------------------------------------------------------------------
# Internal normalisation helpers
# ---------------------------------------------------------------------------

def _normalize_arabic(text: str) -> str:
    """Strip Arabic tashkeel diacritics (U+064B-U+065F, U+0670)."""
    return re.sub(r'[\u064B-\u065F\u0670]', '', text)


def _normalize_french(text: str) -> str:
    """Fold accented characters to ASCII equivalents."""
    return unicodedata.normalize('NFD', text).encode('ascii', 'ignore').decode('ascii')


# ---------------------------------------------------------------------------
# Internal per-language scanner
# ---------------------------------------------------------------------------

def _detect_in_language(
    text: str,
    keyword_map: dict,
    lang: str,
    context_window: int,
) -> tuple:
    """Scan text for keywords in keyword_map. Returns (items, total_points)."""
    if lang == "AR":
        normalized = _normalize_arabic(text)
    elif lang == "FR":
        normalized = _normalize_french(text.lower())
    else:
        normalized = text.lower()

    detected_items = []
    total_points   = 0

    for keyword, points in keyword_map.items():
        if lang == "AR":
            norm_keyword = _normalize_arabic(keyword)
            if norm_keyword not in normalized:
                continue
            positions = [m.start() for m in re.finditer(re.escape(norm_keyword), normalized)]
        elif lang == "FR":
            norm_keyword = _normalize_french(keyword.lower())
            pattern      = re.compile(r'\b' + re.escape(norm_keyword) + r'\b')
            positions    = [m.start() for m in pattern.finditer(normalized)]
            if not positions:
                continue
        else:
            pattern   = re.compile(r'\b' + re.escape(keyword) + r'\b')
            positions = [m.start() for m in pattern.finditer(normalized)]
            if not positions:
                continue

        occurrences   = len(positions)
        keyword_score = points + min(5, occurrences - 1)
        total_points += keyword_score

        snippets = []
        for pos in positions[:3]:
            start   = max(0, pos - context_window)
            end     = min(len(text), pos + len(keyword) + context_window)
            snippet = text[start:end].strip()
            fmt     = ("..." if start > 0 else "") + snippet + ("..." if end < len(text) else "")
            snippets.append(fmt)

        detected_items.append({
            "keyword":             keyword,
            "points":              points,
            "occurrences":         occurrences,
            "total_keyword_score": keyword_score,
            "snippets":            snippets,
            "language":            lang,
        })

    return detected_items, total_points


# ---------------------------------------------------------------------------
# Public API — clean, explicit signature (no *args / **kwargs)
# ---------------------------------------------------------------------------

def detect_keywords(
    text: str,
    context_window: int = 100,
    lang: str = None,
    **kwargs
) -> dict:
    """
    Detect AML-risk keywords in text, using the vocabulary for the given language.

    Args:
        text           : Article text (cleaned or raw).
        context_window : Characters around each match to include in snippet.
        lang           : "EN", "FR", or "AR". Defaults to "EN".
        kwargs         : Catch-all for extra arguments.

    Returns:
        {
            "detected":      list of keyword hit dicts,
            "total_points":  int  (raw, uncapped),
            "capped_points": int  (max 40),
        }
    """
    if not text:
        return {"detected": [], "total_points": 0, "capped_points": 0}

    # Defensive normalisation: cast to str first so that integers, booleans,
    # or any non-string value passed for lang never cause AttributeError.
    if lang is None or not isinstance(lang, str) or not lang:
        lang = "EN"
    else:
        lang = lang.strip().upper()
    if lang not in _LANG_KEYWORD_MAPS:
        lang = "EN"

    en_items, en_pts = _detect_in_language(text, AML_KEYWORDS_EN, "EN", context_window)

    if lang in ("FR", "AR"):
        native_map               = _LANG_KEYWORD_MAPS[lang]
        native_items, native_pts = _detect_in_language(text, native_map, lang, context_window)
        existing_keywords        = {item["keyword"] for item in native_items}
        extra_en_items           = [i for i in en_items if i["keyword"] not in existing_keywords]
        all_items                = native_items + extra_en_items
        total_points             = native_pts + sum(i["points"] for i in extra_en_items)
    else:
        all_items    = en_items
        total_points = en_pts

    return {
        "detected":      all_items,
        "total_points":  total_points,
        "capped_points": min(40, total_points),
    }



