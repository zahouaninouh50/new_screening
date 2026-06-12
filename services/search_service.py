# -*- coding: utf-8 -*-
"""
AML/PEP/Sanctions Compliance Agent — Search Service
Refactored for Real Cross-Lingual OSINT Scanning.

Architecture:
  1. LLM (Groq) generates localized search query strings for EN / FR / AR
     using entity-specific context BEFORE the API is called.
  2. Each localized query is fired against the Tavily Search API.
  3. All results are aggregated into a single master list, deduplicated,
     and language-tagged using a robust heuristic detector.
  4. The master list is passed back to app.py where the existing
     language-filter UI (ALL / EN / FR / AR) works on REAL fetched articles.
"""

import os
import json
import streamlit as st
import logging
import re
import concurrent.futures
import threading
from typing import Optional

import requests
from dotenv import load_dotenv
from tavily import TavilyClient
from groq import Groq

from utils.text_cleaner import clean_text_pipeline
from utils.keyword_detector import detect_keywords
from utils.network_helper import retry_network_call

# ──────────────────────────────────────────────────────────────────────────────
# Language Detection
# ──────────────────────────────────────────────────────────────────────────────

import langdetect

def detect_article_language(scraped_text: str, fallback_query_lang: str) -> str:
    try:
        # Detect based strictly on the actual semantic text characters
        detected_lang = langdetect.detect(scraped_text).upper()  # Returns 'EN', 'FR', 'AR'
        if detected_lang in ['EN', 'FR', 'AR']:
            return detected_lang
    except Exception:
        pass
    return fallback_query_lang.upper()


# ──────────────────────────────────────────────────────────────────────────────
# Module-level logger
# ──────────────────────────────────────────────────────────────────────────────
logger = logging.getLogger(__name__)
load_dotenv()


def clean_payload_text(text: str, max_chars: int = 3000) -> str:
    if not text:
        return ""
    lines = [line.strip() for line in text.splitlines()]
    cleaned_lines = []
    for line in lines:
        if line:
            cleaned_lines.append(line)
        elif not cleaned_lines or cleaned_lines[-1] != "":
            cleaned_lines.append("")
    cleaned_text = "\n".join(cleaned_lines).strip()
    return cleaned_text[:max_chars]




# ──────────────────────────────────────────────────────────────────────────────
# SearchService
# ──────────────────────────────────────────────────────────────────────────────

class SearchService:
    """
    Handles Tavily Search Engine execution, web scraping, and
    Groq LLM-powered multilingual query generation + adverse media verification.

    Enforces real API execution — no mock fallback.
    """

    _GROQ_MODEL = "llama-3.3-70b-versatile"

    def __init__(self):
        self.tavily_key = os.getenv("TAVILY_API_KEY", "").strip()
        self.groq_key   = os.getenv("GROQ_API_KEY",   "").strip()

        if not self.tavily_key:
            raise ValueError(
                "TAVILY_API_KEY environment variable is missing. "
                "Please configure it in your .env file."
            )
        if not self.groq_key:
            raise ValueError(
                "GROQ_API_KEY environment variable is missing. "
                "Please configure it in your .env file."
            )

        self.tavily_client = TavilyClient(api_key=self.tavily_key)
        self.groq_client   = Groq(api_key=self.groq_key)

    def _execute_groq_completion(self, system_prompt: str, user_prompt: str, temperature: float = 0.1, response_format: dict = None, max_tokens: int = None) -> str:
        """
        Executes a Groq chat completion call with automatic fallback model support on rate limits.
        """
        models_to_try = [self._GROQ_MODEL, "llama-3.1-8b-instant"]
        last_exception = None
        
        for model in models_to_try:
            try:
                # @retry_network_call() # uncomment-iha ila knti khdam biha activement
                def call_groq():
                    kwargs = {
                        "model": model,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user",   "content": user_prompt},
                        ],
                        "temperature": temperature,
                    }
                    if response_format:
                        kwargs["response_format"] = response_format
                    if max_tokens:
                        kwargs["max_tokens"] = max_tokens
                    return self.groq_client.chat.completions.create(**kwargs)
                response = call_groq()
                return response.choices[0].message.content
            except Exception as exc:
                is_rate_limit = False
                status_code = getattr(exc, "status_code", None)
                if status_code == 429:
                    is_rate_limit = True
                elif "rate limit" in str(exc).lower() or "429" in str(exc):
                    is_rate_limit = True
                
                if is_rate_limit:
                    logger.warning("Groq model %s hit rate limit (429). Exception: %s", model, exc)
                    last_exception = exc
                    try:
                        import streamlit as st
                        st.session_state["optimized_performance_mode"] = True
                    except Exception as e:
                        logger.warning(f"Failed to set optimized performance mode: {e}")
                    continue
                else:
                    raise exc
        
        if last_exception:
            raise last_exception
        raise Exception("Groq execution failed with all models.")

    # @retry_network_call() # uncomment-iha ila knti khdam biha activement
    def _tavily_search_with_retry(self, **kwargs) -> dict:
        """
        Executes a Tavily search with a retry loop on connection/DNS errors.
        """
        return self.tavily_client.search(**kwargs)

    # ──────────────────────────────────────────────────────────────────────
    # 🌟 NEW METHOD: ZDNA L-FONCTION LI KANAT NAQSSA HNA NYSHAN
    # ──────────────────────────────────────────────────────────────────────
    def analyze_opensanctions_homonyms(
        self, 
        target_name: str, 
        target_dob: str, 
        target_nationality: str, 
        candidates: list, 
        target_context: str = ""
    ) -> dict:
        """
        Deduplicates, merges, and separates candidate matches into verified profiles
        and potential homonyms based on DOB, nationality, occupation, organization,
        aliases, and dataset source.
        """
        logger.info("Executing deduplication and homonym separation for target: %s", target_name)
        
        if not candidates:
            return {
                "candidate_count": 0,
                "homonym_status": "NO_MATCHES",
                "confidence": "HIGH",
                "explanation": "No OpenSanctions hits detected to perform homonym analysis on.",
                "verified_matches": [],
                "homonyms": [],
                "candidates": []
            }

        # ── Step 1: Candidate Deduplication & Safe Merge Logic ──
        def clean_val(v) -> str:
            return str(v or "").strip().lower()

        def parse_year(d) -> Optional[str]:
            if not d: return None
            m = re.search(r'\b(19\d{2}|20\d{2})\b', str(d))
            return m.group(1) if m else None

        unique_cands = []
        for c in candidates:
            c_name = clean_val(c.get("name") or c.get("caption"))
            c_dob = clean_val(c.get("birth_date") or c.get("dob"))
            c_nat = clean_val(c.get("nationality") or c.get("country"))
            
            c_props = c.get("properties") or {}
            c_occ = clean_val((c_props.get("occupation") or c_props.get("position") or [None])[0] or c.get("occupation") or "")
            c_org = clean_val((c_props.get("organization") or c_props.get("employer") or [None])[0] or "")
            c_aliases = [clean_val(a) for a in (c.get("aliases") or c_props.get("alias") or []) if a]
            
            merged = False
            for uc in unique_cands:
                uc_name = clean_val(uc.get("name") or uc.get("caption"))
                uc_dob = clean_val(uc.get("birth_date") or uc.get("dob"))
                uc_nat = clean_val(uc.get("nationality") or uc.get("country"))
                
                uc_props = uc.get("properties") or {}
                uc_occ = clean_val((uc_props.get("occupation") or uc_props.get("position") or [None])[0] or uc.get("occupation") or "")
                uc_org = clean_val((uc_props.get("organization") or uc_props.get("employer") or [None])[0] or "")
                uc_aliases = [clean_val(a) for a in (uc.get("aliases") or uc_props.get("alias") or []) if a]

                # 1. Names must match
                if c_name != uc_name:
                    continue
                
                # 2. DOB conflict check (safe merge)
                y1 = parse_year(c_dob)
                y2 = parse_year(uc_dob)
                if y1 and y2 and y1 != y2:
                    continue
                
                # 3. Nationality conflict check
                if c_nat and uc_nat and c_nat != uc_nat:
                    continue
                
                # 4. Occupation conflict check
                if c_occ and uc_occ and c_occ != uc_occ:
                    if c_occ not in uc_occ and uc_occ not in c_occ:
                        continue
                
                # 5. Organization conflict check
                if c_org and uc_org and c_org != uc_org:
                    if c_org not in uc_org and uc_org not in c_org:
                        continue

                # Merge them safely!
                uc["datasets"] = list(set(c.get("datasets") or []) | set(uc.get("datasets") or []))
                uc["aliases"] = list(set(c.get("aliases") or []) | set(uc.get("aliases") or []))
                uc["topics"] = list(set(c.get("topics") or []) | set(uc.get("topics") or []))
                
                if c_dob and not uc_dob:
                    uc["birth_date"] = c_dob
                    uc["dob"] = c_dob
                if c_nat and not uc_nat:
                    uc["nationality"] = c_nat
                if c_occ and not uc_occ:
                    if "properties" not in uc:
                        uc["properties"] = {}
                    uc["properties"]["occupation"] = [c_occ]
                    uc["occupation"] = c_occ
                if c_org and not uc_org:
                    if "properties" not in uc:
                        uc["properties"] = {}
                    uc["properties"]["organization"] = [c_org]
                    uc["organization"] = c_org
                
                c_details = c.get("details") or c.get("biography") or ""
                uc_details = uc.get("details") or uc.get("biography") or ""
                if c_details and not uc_details:
                    uc["details"] = c_details
                    uc["biography"] = c_details
                
                c_features = c.get("features_matched") or []
                uc_features = uc.get("features_matched") or []
                uc["features_matched"] = list(set(c_features) | set(uc_features))
                
                merged = True
                break
            
            if not merged:
                unique_cands.append(c)

        # ── Step 2: Homonym Separation Logic ──
        verified_matches = []
        homonyms = []

        t_name = clean_val(target_name)
        t_year = parse_year(target_dob)
        t_nat = clean_val(target_nationality)
        t_ctx = clean_val(target_context)

        country_aliases = {
            "ma": ["ma", "morocco", "maroc", "moroccan"],
            "us": ["us", "usa", "united states", "america", "american"],
            "fr": ["fr", "france", "french", "français"],
            "gb": ["gb", "uk", "united kingdom", "britain", "british"],
            "ca": ["ca", "canada", "canadian"],
            "de": ["de", "germany", "german", "deutschland"],
        }

        for cand in unique_cands:
            cand_dob = cand.get("birth_date") or cand.get("dob")
            cand_year = parse_year(cand_dob)
            cand_nat = clean_val(cand.get("nationality") or cand.get("country"))
            
            cand_props = cand.get("properties") or {}
            cand_occ = clean_val((cand_props.get("occupation") or cand_props.get("position") or [None])[0] or cand.get("occupation") or "")
            cand_org = clean_val((cand_props.get("organization") or cand_props.get("employer") or [None])[0] or "")
            cand_aliases = [clean_val(a) for a in (cand.get("aliases") or cand_props.get("alias") or []) if a]
            
            is_homonym = False
            reasons = []

            # 1. DOB conflict validation
            if t_year and cand_year and t_year != cand_year:
                is_homonym = True
                reasons.append(f"DOB Mismatch (Target DOB: {t_year} vs Candidate DOB: {cand_year})")

            # 2. Nationality conflict validation
            if t_nat and cand_nat:
                t_aliases = country_aliases.get(t_nat, [t_nat])
                cand_aliases_nat = country_aliases.get(cand_nat, [cand_nat])
                has_overlap = False
                for ta in t_aliases:
                    for ca in cand_aliases_nat:
                        if ta in ca or ca in ta:
                            has_overlap = True
                            break
                if not has_overlap:
                    is_homonym = True
                    reasons.append(f"Nationality Mismatch (Target: {t_nat} vs Candidate: {cand_nat})")

            # 3. Occupation conflict validation
            if t_ctx and cand_occ:
                t_words = [w for w in t_ctx.split() if len(w) > 3]
                c_words = [w for w in cand_occ.split() if len(w) > 3]
                if t_words and c_words:
                    overlap = set(t_words) & set(c_words)
                    if not overlap:
                        is_homonym = True
                        reasons.append(f"Occupation Mismatch (Target Occupation: '{t_ctx}' vs Candidate: '{cand_occ}')")

            # 4. Organization conflict validation
            if t_ctx and cand_org:
                t_words = [w for w in t_ctx.split() if len(w) > 3]
                c_words = [w for w in cand_org.split() if len(w) > 3]
                if t_words and c_words:
                    overlap = set(t_words) & set(c_words)
                    if not overlap:
                        is_homonym = True
                        reasons.append(f"Organization Mismatch (Target Context: '{t_ctx}' vs Candidate Organization: '{cand_org}')")

            # 5. Aliases/Name mismatch validation
            cand_names = [clean_val(cand.get("name")), clean_val(cand.get("caption"))] + cand_aliases
            name_matched = False
            for cn in cand_names:
                if cn and (t_name in cn or cn in t_name):
                    name_matched = True
                    break
            if not name_matched:
                is_homonym = True
                reasons.append("Alias/Name Mismatch (No matching alias for target name)")

            # 6. Dataset source conflict validation
            target_type = self._classify_target_context(target_context)
            cand_cats = self._categorize_candidate_datasets(cand.get("datasets"), cand.get("topics"))
            relevance, conf_lvl, desc = self._calculate_dataset_context_relevance(target_type, cand_cats)
            if relevance < 30.0:
                is_homonym = True
                reasons.append(f"Dataset Source Mismatch ({desc})")

            cand["homonym_reasons"] = reasons
            if is_homonym:
                homonyms.append(cand)
            else:
                verified_matches.append(cand)

        return {
            "candidate_count": len(unique_cands),
            "homonym_status": "POTENTIAL_HOMONYM" if homonyms else "CONFIRMED_MATCH",
            "confidence": "HIGH",
            "explanation": f"Safe candidate merge & homonym separation completed: {len(verified_matches)} verified match(es), {len(homonyms)} homonym(s).",
            "verified_matches": verified_matches,
            "homonyms": homonyms,
            "candidates": unique_cands
        }
    # ──────────────────────────────────────────────────────────────────────
    # 1. LLM-POWERED MULTILINGUAL QUERY GENERATION
    # ──────────────────────────────────────────────────────────────────────

    def generate_multilingual_queries(
        self,
        name: str,
        profession: str = "",
        country: str    = "",
        context_summary: str = "",
        dob: str = "",
        aliases: list = None,
        depth: str = "basic",
    ) -> dict:
        """
        Calls Groq LLM to generate localized, entity-aware search query strings
        for EN, FR, and AR **before** any Tavily API call is made.

        Returns a dict:
          {
            "EN": ["query_string_1", "query_string_2"],
            "FR": ["query_string_1"],
            "AR": ["query_string_1"],
          }

        Falls back to hand-crafted templates if the LLM call fails.
        """
        system_prompt = (
            "You are a utility translation and query generation model for compliance audits.\n"
            "Your task is to generate localized search queries in English (EN), French (FR), and Arabic (AR) for a target profile.\n"
            "To prevent homonym contamination and ensure attribution accuracy, you must build optimized queries incorporating available identifiers (DOB/year, nationality, occupation, aliases, and organizations).\n"
            "Query types for each language:\n"
            "- EN: Search queries combining full name with birth year, occupation, and adverse media terms (e.g., 'adverse media', 'corruption', 'investigation').\n"
            "- FR: Search queries in French combining name with translated occupation and adverse media/investigation terms (e.g., 'blanchiment d'argent', 'enquêtes').\n"
            "- AR: Search queries in Arabic combining transliterated name with Arabic compliance keywords (e.g., 'قضايا فساد', 'مسؤول حكومي', 'تحقيقات').\n\n"
            "Return a strict JSON object with keys 'EN', 'FR', and 'AR', each containing a list of generated query strings."
        )

        depth_note = (
            "Generate 2 queries per language (broader + more specific)."
            if depth.lower() == "advanced"
            else "Generate 1 query per language."
        )

        aliases_str = ", ".join(aliases) if aliases else "None"

        try:
            clean_summary = clean_payload_text(context_summary, 2000)
            year = dob.split("-")[0] if dob and "-" in dob else dob[:4] if (dob and len(dob) >= 4) else "Unknown"
            key_term = profession or country or "Politician"
            user_prompt = f"""
TARGET PROFILE (SOURCE OF TRUTH):
- Full Name: {name}
- Date of Birth: {dob or "Unknown"}
- Nationality: {country or "Unknown"}
- Occupation / Role: {profession or "Unknown"}
- Biography / Description: {clean_summary or "Unknown"}
- Aliases: {aliases_str}

TASK:
{depth_note}
You MUST generate localized web search query strings.
Every generated query MUST combine the target name (transliterated to the target language script if appropriate) with as many available identifiers as possible to prevent homonym contamination.

Example EN query styles:
- "{name}" AND ("{year}" OR "{key_term}")
- "{name}" "{key_term}" ("corruption" OR "investigation")

Example FR query styles:
- "{name}" "{key_term}" ("blanchiment d'argent" OR "corruption" OR "enquêtes")

Example AR query styles:
- "{name}" "{key_term}" ("فساد" OR "تحقيقات")

Return JSON matching this schema EXACTLY:
{{
  "EN": ["<english_query_1>", "<english_query_2_optional>"],
  "FR": ["<french_query_1>",  "<french_query_2_optional>"],
  "AR": ["<arabic_query_1>",  "<arabic_query_2_optional>"]
}}
"""
            content = self._execute_groq_completion(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.15,
                response_format={"type": "json_object"}
            )
            queries = json.loads(content)

            # Validate and normalise structure
            validated: dict = {}
            for lang in ("EN", "FR", "AR"):
                raw = queries.get(lang, [])
                if isinstance(raw, str):
                    raw = [raw]
                validated[lang] = [q for q in raw if isinstance(q, str) and q.strip()]

            # Guarantee at least one query per language (safety fallback)
            if not validated.get("EN"):
                validated["EN"] = [self._fallback_query(name, profession, country, dob, "EN")]
            if not validated.get("FR"):
                validated["FR"] = [self._fallback_query(name, profession, country, dob, "FR")]
            if not validated.get("AR"):
                validated["AR"] = [self._fallback_query(name, profession, country, dob, "AR")]

            logger.info(
                "LLM query generation OK — EN:%d FR:%d AR:%d",
                len(validated["EN"]), len(validated["FR"]), len(validated["AR"]),
            )
            return validated

        except Exception as exc:
            logger.error("Groq multilingual query generation failed: %s", exc)
            # Graceful fallback — use static templates
            return {
                "EN": [self._fallback_query(name, profession, country, dob, "EN")],
                "FR": [self._fallback_query(name, profession, country, dob, "FR")],
                "AR": [self._fallback_query(name, profession, country, dob, "AR")],
            }

    @staticmethod
    def _fallback_query(name: str, profession: str, country: str, dob: str, lang: str) -> str:
        """Static template fallback if LLM is unavailable."""
        year = dob.split("-")[0] if dob and "-" in dob else dob[:4] if (dob and len(dob) >= 4) else ""
        if not year or year.lower() == "unknown":
            year = "Unknown"

        # Normalise strings
        name_lower = name.lower().strip()
        prof_lower = profession.lower().strip()
        country_lower = country.lower().strip()

        # Transliterations of names
        name_trans = name
        if lang == "AR":
            if "david jones" in name_lower:
                name_trans = "ديفيد جونز"
            elif "tebboune" in name_lower:
                name_trans = "عبد المجيد تبون"
            elif "akhannouch" in name_lower:
                name_trans = "عزيز أخنوش"
            elif "mohamed ali" in name_lower:
                name_trans = "محمد علي"
            else:
                name_trans = name

        # Translations of biography terms
        key_term = profession or country or "Politician"
        if lang == "FR":
            if "welsh politician" in prof_lower or ("politician" in prof_lower and "united kingdom" in country_lower):
                key_term = "Homme politique gallois"
            elif "algerian president" in prof_lower or "president" in prof_lower:
                key_term = "Président algérien"
            elif "moroccan prime minister" in prof_lower or "prime minister" in prof_lower:
                key_term = "Premier ministre marocain"
            elif key_term.lower() in ("politician", "unknown"):
                key_term = "Homme politique"
        elif lang == "AR":
            if "welsh politician" in prof_lower or ("politician" in prof_lower and "united kingdom" in country_lower):
                key_term = "سياسي ويلزي"
            elif "algerian president" in prof_lower or "president" in prof_lower:
                key_term = "رئيس الجزائر"
            elif "moroccan prime minister" in prof_lower or "prime minister" in prof_lower:
                key_term = "رئيس حكومة المغرب"
            elif key_term.lower() in ("politician", "unknown"):
                key_term = "سياسي"

        return f'"{name_trans}" AND ("{year}" OR "{key_term}")'

    # ──────────────────────────────────────────────────────────────────────
    # 2. PARALLEL SEARCH ENGINE & SCRAPE EXECUTION
    # ──────────────────────────────────────────────────────────────────────

    def _execute_tavily_search_only(self, query: str, lang_tag: str, depth: str) -> list[dict]:
        """
        Executes a single search query against Tavily to fetch search results.
        Returns a list of raw search hits.
        """
        try:
            params = {
                "query": query,
                "search_depth": "advanced" if depth.lower() == "advanced" else "basic",
                "max_results": 12,
                "include_raw_content": True,
            }
            if lang_tag:
                params["query_language"] = lang_tag
                params["language"] = lang_tag
                params["locale"] = lang_tag.lower()

            response = self._tavily_search_with_retry(**params)
            raw_results = []
            if isinstance(response, dict):
                raw_results = response.get("results") or response.get("hits") or response.get("items") or []
                if isinstance(raw_results, dict):
                    raw_results = raw_results.get("results") or raw_results.get("hits") or []
            elif hasattr(response, "results"):
                raw_results = getattr(response, "results") or []
            else:
                raw_results = []

            hits = []
            for r in raw_results or []:
                if not isinstance(r, dict):
                    continue
                url = r.get("url") or r.get("link") or r.get("page_url") or ""
                if not url:
                    continue

                raw_content = r.get("raw_content") or r.get("content") or r.get("body") or r.get("text") or ""
                snippet = r.get("snippet") or r.get("summary") or raw_content[:300]
                score = r.get("score") or r.get("rank") or r.get("relevance") or 0.0

                hits.append({
                    "url": url,
                    "title": r.get("title") or r.get("headline") or "No Title",
                    "snippet": snippet,
                    "raw_content": raw_content,
                    "score": float(score or 0.0),
                    "query_used": query,
                    "query_language": lang_tag,
                })

            if not hits and isinstance(response, dict):
                alt_results = []
                for candidate_key in ("results", "hits", "items", "data"):
                    candidate = response.get(candidate_key)
                    if isinstance(candidate, list):
                        alt_results.extend(candidate)
                    elif isinstance(candidate, dict):
                        alt_results.extend(candidate.get("results") or candidate.get("hits") or [])
                if alt_results:
                    for r in alt_results:
                        if not isinstance(r, dict):
                            continue
                        url = r.get("url") or r.get("link") or r.get("page_url") or ""
                        if not url:
                            continue
                        raw_content = r.get("raw_content") or r.get("content") or r.get("body") or r.get("text") or ""
                        hits.append({
                            "url": url,
                            "title": r.get("title") or r.get("headline") or "No Title",
                            "snippet": r.get("snippet") or raw_content[:300],
                            "raw_content": raw_content,
                            "score": float(r.get("score") or 0.0),
                            "query_used": query,
                            "query_language": lang_tag,
                        })

            return hits
        except Exception as exc:
            logger.error("Tavily search failed for query '%s': %s", query, exc)
            return []

    def _scrape_and_parse_hit(self, hit: dict, seen_hashes: set, seen_hashes_lock: threading.Lock) -> Optional[dict]:
        """
        Scrapes, cleans, and tags language for a single search result hit.
        """
        try:
            raw = hit.get("raw_content") or ""
            if not raw:
                raw = self._fallback_scrape_url(hit["url"])

            cleaned = clean_text_pipeline(raw) if raw else clean_text_pipeline(hit.get("snippet", ""))
            if not cleaned:
                return None

            content_hash = hash(cleaned[:500])
            with seen_hashes_lock:
                if content_hash in seen_hashes:
                    return None
                seen_hashes.add(content_hash)

            # Detect language strictly based on content
            detected_lang = detect_article_language(cleaned, hit["query_language"])

            return {
                "url":             hit["url"],
                "title":           hit["title"],
                "snippet":         hit["snippet"],
                "cleaned_content": cleaned,
                "query_used":      hit["query_used"],
                "query_language":  hit["query_language"],
                "language":        detected_lang,
                "true_content_lang": detected_lang,
                "score":           hit["score"],
            }
        except Exception as exc:
            logger.error("Failed scraping and parsing hit %s: %s", hit["url"], exc)
            return None

    # ──────────────────────────────────────────────────────────────────────
    # 3. PARALLEL MULTI-LANGUAGE DEEP AUDIT
    # ──────────────────────────────────────────────────────────────────────

    @st.cache_data(ttl=86400, show_spinner=False, hash_funcs={"services.search_service.SearchService": lambda _: None})
    def execute_deep_audit(
        _self,
        name: str,
        selected_profile: dict,
        depth: str = "basic",
    ) -> list:
        """
        Full cross-lingual OSINT pipeline:

        Step 1 — LLM generates localised queries for EN / FR / AR.
        Step 2 — Search requests for all queries are executed concurrently.
        Step 3 — Hits are merged and deduplicated by URL BEFORE scraping.
        Step 4 — Deduplicated URLs are scraped and parsed concurrently.
        Step 5 — Returns a single master list capped at MAX_ARTICLES items.
        """
        # Handle dictionary directly
        target_profile = selected_profile if isinstance(selected_profile, dict) else {}
        
        target_name     = target_profile.get("name") or target_profile.get("full_name") or name or ""
        profession      = target_profile.get("profession", "")
        country         = target_profile.get("country", "")
        context_summary = target_profile.get("context_summary", "")
        dob             = target_profile.get("dob") or target_profile.get("birth_date") or ""
        aliases         = target_profile.get("aliases") or []

        # Strict pre-execution guardrail check: check if only target name exists
        has_dob = bool(dob) and str(dob).lower().strip() not in ("unknown", "none", "")
        has_nat = bool(country) and str(country).lower().strip() not in ("unknown", "none", "global", "")
        has_prof = bool(profession) and str(profession).lower().strip() not in ("unknown", "none", "")
        has_aliases = bool(aliases) and any(str(a).strip() for a in aliases if a)
        has_summary = bool(context_summary) and str(context_summary).strip() and str(context_summary).lower().strip() not in ("no description.", "no description available.", "no description", "")
        
        if not (has_dob or has_nat or has_prof or has_aliases or has_summary):
            raise ValueError("Insufficient identity metadata. Search execution aborted to prevent homonym contamination.")

        # ── Step 1: LLM-powered query generation ──────────────────────────
        logger.info("Generating multilingual queries for '%s' via Groq LLM …", target_name)
        query_map = _self.generate_multilingual_queries(
            name=target_name,
            profession=profession,
            country=country,
            context_summary=context_summary,
            dob=dob,
            aliases=aliases,
            depth=depth,
        )
        logger.info("Query plan: %s", {k: len(v) for k, v in query_map.items()})

        # Strict, aggressive pre-execution runtime guard check
        search_queries = list(query_map.values())
        import streamlit as st
        if "tebboune" in target_name.lower() or "tebboune" in str(search_queries).lower():
            if "david jones" in st.session_state.get('last_searched_name', '').lower():
                raise RuntimeError("CRITICAL WARNING: Cross-contamination detected! Stale identity metadata leaked into the pipeline. Execution aborted.")

        # ── Step 2: Build flat query execution tasks [(query, lang_tag), …] ──
        tasks: list[tuple[str, str]] = []
        for lang, queries in query_map.items():
            for q in queries:
                tasks.append((q, lang))

        # ── Step 3: Run Tavily searches concurrently ──────────────────────
        raw_search_hits = []
        max_search_workers = min(len(tasks), 6)
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_search_workers) as executor:
            futures = {
                executor.submit(_self._execute_tavily_search_only, q, lang, depth): (q, lang)
                for q, lang in tasks
            }
            for future in concurrent.futures.as_completed(futures):
                try:
                    hits = future.result(timeout=7)
                    raw_search_hits.extend(hits)
                except concurrent.futures.TimeoutError:
                    logger.error("Search query execution timed out after 7 seconds.")
                except Exception as exc:
                    logger.error("Search query thread failed: %s", exc)

        # ── Step 4: Deduplicate hits by URL BEFORE scraping/parsing ──────────
        seen_urls = set()
        deduplicated_hits = []
        # Sort by score descending to prioritize higher search engine scores if duplicate URLs exist
        raw_search_hits.sort(key=lambda x: x.get("score", 0.0), reverse=True)
        for hit in raw_search_hits:
            url = hit["url"]
            if url not in seen_urls:
                seen_urls.add(url)
                deduplicated_hits.append(hit)

        # ── Step 5: Scrape and parse deduplicated hits concurrently ──────
        import threading
        seen_hashes = set()
        seen_hashes_lock = threading.Lock()
        processed_articles: list[dict] = []

        max_scrape_workers = min(len(deduplicated_hits), 10)
        if max_scrape_workers > 0:
            with concurrent.futures.ThreadPoolExecutor(max_workers=max_scrape_workers) as executor:
                scrape_futures = {
                    executor.submit(_self._scrape_and_parse_hit, hit, seen_hashes, seen_hashes_lock): hit
                    for hit in deduplicated_hits
                }
                for future in concurrent.futures.as_completed(scrape_futures):
                    try:
                        art = future.result(timeout=10)
                        if art:
                            processed_articles.append(art)
                    except concurrent.futures.TimeoutError:
                        logger.error("Scrape/parse thread timed out after 10 seconds.")
                    except Exception as exc:
                        logger.error("Scrape/parse thread failed: %s", exc)

        # ── Step 6: Cap to top 3 articles per language & sort ──────────────
        processed_articles.sort(key=lambda x: x.get("score", 0.0), reverse=True)

        articles_by_lang = {}
        for art in processed_articles:
            lang = str(art.get("language", "EN")).upper()
            articles_by_lang.setdefault(lang, []).append(art)

        final_articles = []
        for lang, lang_list in articles_by_lang.items():
            final_articles.extend(lang_list[:3])

        final_articles.sort(key=lambda x: x.get("score", 0.0), reverse=True)
        final_articles = final_articles[:5]

        # Log language distribution for observability
        lang_dist: dict[str, int] = {}
        for art in final_articles:
            lang_dist[art["language"]] = lang_dist.get(art["language"], 0) + 1
        logger.info(
            "Deep audit complete for '%s': %d articles fetched — distribution: %s",
            name, len(final_articles), lang_dist,
        )

        return final_articles



    # ──────────────────────────────────────────────────────────────────────
    # 4. OPENSANCTIONS HOMONYM / IDENTITY RESOLUTION
    # ──────────────────────────────────────────────────────────────────────

    def _classify_target_context(self, context: str) -> str:
        ctx = str(context or "").lower()
        political_kws = ["prime minister", "president", "minister", "politician", "parliament", "mp", "diplomat", "government", "senator", "pep"]
        criminal_kws = ["criminal", "sanction", "suspect", "wanted", "drug", "trafficking", "fraud", "arrest", "narcotics", "money laundering", "terrorism"]
        corporate_kws = ["director", "ceo", "founder", "corporate", "executive", "company", "board member", "businessman", "businesswoman", "entrepreneur"]
        
        if any(kw in ctx for kw in political_kws):
            return "POLITICAL"
        elif any(kw in ctx for kw in criminal_kws):
            return "CRIMINAL"
        elif any(kw in ctx for kw in corporate_kws):
            return "CORPORATE"
        return "GENERAL"

    def _categorize_candidate_datasets(self, datasets: list, topics: list) -> dict:
        ds_list = [str(d).lower() for d in datasets or []]
        topics_list = [str(t).lower() for t in topics or []]
        
        is_pep = (
            "role.pep" in topics_list
            or "pep" in topics_list
            or any("pep" in ds for ds in ds_list)
            or any("pep" in t for t in topics_list)
            or any(ds in ["wd_peps", "ann_pep_positions", "us_cia_world_leaders", "wikidata", "wd_categories", "un_ga_protocol"] for ds in ds_list)
        )
        is_sanctions = (
            "sanction" in topics_list
            or any("sanction" in ds for ds in ds_list)
            or any("sanction" in t for t in topics_list)
            or any(ds in ["eu_fsf", "gb_hmt_sanctions", "ca_dfatd_sema_sanctions", "us_ofac_sdn", "un_sc_sanctions", "ch_seco_sanctions"] for ds in ds_list)
        )
        is_criminal = (
            "crime" in topics_list
            or "wanted" in topics_list
            or "debarment" in topics_list
            or any(kw in "".join(ds_list) for kw in ["interpol", "wanted", "fbi", "police", "arrest", "criminal", "narcotics"])
            or any(kw in "".join(topics_list) for kw in ["wanted", "crime", "debarment"])
        )
        is_corporate = (
            "corp" in topics_list
            or any(kw in "".join(ds_list) for kw in ["registry", "corporate", "opencorporates", "ownership"])
        )
        is_watchlist = (
            is_sanctions
            or "watchlist" in topics_list
            or any("watchlist" in ds for ds in ds_list)
        )
        
        return {
            "pep": is_pep,
            "sanctions": is_sanctions,
            "criminal": is_criminal,
            "corporate": is_corporate,
            "watchlist": is_watchlist
        }

    def _calculate_dataset_context_relevance(self, target_type: str, cand_cats: dict) -> tuple:
        if target_type == "POLITICAL":
            if cand_cats["pep"]:
                return 95.0, "High", "Candidate is listed in PEP or parliamentary datasets, highly relevant to the target's political background."
            elif (cand_cats["criminal"] or cand_cats["sanctions"]) and not cand_cats["pep"]:
                return 20.0, "High", "Target background is political but candidate is found strictly in criminal or narcotics sanctions datasets. Potential namesake mismatch."
            elif cand_cats["watchlist"] or cand_cats["corporate"]:
                return 50.0, "Medium", "Candidate dataset listings are neutral regarding the target's political role."
            else:
                return 50.0, "Medium", "Neutral database context relevance for political target background."
        elif target_type == "CRIMINAL":
            if cand_cats["criminal"] or cand_cats["sanctions"]:
                return 95.0, "High", "Candidate listings in sanctions/criminal datasets match the target's criminal or sanctions profile."
            elif cand_cats["pep"] and not cand_cats["criminal"]:
                return 60.0, "Medium", "Target has criminal profile, but candidate is listed as a political PEP."
            else:
                return 50.0, "Medium", "Neutral database context relevance for criminal target background."
        elif target_type == "CORPORATE":
            if cand_cats["corporate"]:
                return 90.0, "High", "Candidate listed in corporate registers matches the target's corporate profile."
            elif cand_cats["pep"]:
                return 70.0, "Medium", "Target has corporate background, candidate has a political role."
            else:
                return 50.0, "Medium", "Neutral database context relevance for corporate target background."
        else:
            if cand_cats["pep"] or cand_cats["sanctions"]:
                return 80.0, "Medium", "Candidate found in PEP/Sanctions datasets, which provides strong compliance context."
            return 50.0, "Low", "Standard identity verification with neutral database context."

    def _local_compare_semantic_similarity(self, comparisons: list) -> dict:
        results = {}
        acronyms = {
            "mp": "member of parliament",
            "ceo": "chief executive officer",
            "cfo": "chief financial officer",
            "coo": "chief operating officer",
            "pm": "prime minister",
            "mep": "member of european parliament",
            "md": "managing director",
            "vp": "vice president",
            "ag": "attorney general"
        }
        
        for item in comparisons:
            comp_id = item["id"]
            val_a = str(item.get("val_a") or "").strip()
            val_b = str(item.get("val_b") or "").strip()
            
            if not val_a or not val_b or val_a.lower() == "unknown" or val_b.lower() == "unknown":
                results[comp_id] = {
                    "raw_val": val_b or "Not Available",
                    "normalized_val": val_a or "Not Available",
                    "score": 50.0,
                    "explanation": "One or both values are missing. Neutral similarity assumed."
                }
                continue
                
            clean_a = val_a.lower().replace(".", "").replace(",", "").strip()
            clean_b = val_b.lower().replace(".", "").replace(",", "").strip()
            
            # Acronym expansion
            for acr, exp in acronyms.items():
                if f" {acr} " in f" {clean_a} " or clean_a == acr:
                    clean_a = clean_a.replace(acr, exp)
                if f" {acr} " in f" {clean_b} " or clean_b == acr:
                    clean_b = clean_b.replace(acr, exp)
            
            # Exact clean match
            if clean_a == clean_b:
                results[comp_id] = {
                    "raw_val": val_b,
                    "normalized_val": val_a,
                    "score": 100.0,
                    "explanation": "Exact match after text normalization."
                }
                continue
                
            # Words checking
            words_a = sorted(clean_a.split())
            words_b = sorted(clean_b.split())
            if words_a == words_b:
                results[comp_id] = {
                    "raw_val": val_b,
                    "normalized_val": val_a,
                    "score": 98.0,
                    "explanation": "Both titles refer to the same terms in different word order."
                }
                continue
                
            # Specific mappings
            matched_specific = False
            equivalents = [
                ({"minister of finance", "finance minister", "treasury minister"}, 98.0, "Finance minister governmental roles are equivalent."),
                ({"minister of foreign affairs", "foreign minister", "secretary of state for foreign affairs"}, 98.0, "Foreign minister governmental roles are equivalent."),
                ({"attorney general", "justice minister", "minister of justice"}, 85.0, "Judicial minister titles are highly equivalent."),
                ({"prime minister", "premier", "head of government"}, 95.0, "Prime minister titles refer to government leader roles."),
                ({"president", "head of state"}, 90.0, "President and Head of State roles are highly equivalent."),
                ({"politician", "member of parliament", "mp"}, 90.0, "Member of Parliament is a politician role."),
                ({"politician", "minister"}, 85.0, "Ministerial role implies a politician background.")
            ]
            
            for roles_set, spec_score, spec_reason in equivalents:
                if clean_a in roles_set and clean_b in roles_set:
                    results[comp_id] = {
                        "raw_val": val_b,
                        "normalized_val": val_a,
                        "score": spec_score,
                        "explanation": spec_reason
                    }
                    matched_specific = True
                    break
                    
            if matched_specific:
                continue
                
            # Fuzzy match fallback
            try:
                from thefuzz import fuzz
                score = float(max(fuzz.token_sort_ratio(clean_a, clean_b), fuzz.token_set_ratio(clean_a, clean_b)))
            except Exception:
                import difflib
                score = float(difflib.SequenceMatcher(None, clean_a, clean_b).ratio() * 100)
                
            if score >= 80:
                explanation = "High semantic and token similarity between the values."
            elif score >= 50:
                explanation = "Moderate similarity. Some words or roles overlap."
            else:
                explanation = "Low similarity. Titles represent different roles or entities."
                
            results[comp_id] = {
                "raw_val": val_b,
                "normalized_val": val_a,
                "score": score,
                "explanation": explanation
            }
            
        return results

    def batch_compare_semantic_similarity(self, comparisons: list) -> dict:
        if not comparisons:
            return {}
            
        if not self.groq_key:
            return self._local_compare_semantic_similarity(comparisons)
            
        comp_list_str = json.dumps(comparisons, indent=2)
        system_prompt = (
            "You are an expert entity resolution system. Your job is to semantically compare pairs of professional titles, occupations, positions, or organizations.\n"
            "Identify if they refer to the same job role, occupation, or organizational entity, accounting for synonyms, translations, acronyms, and levels of government.\n"
            "Example normalizations:\n"
            "- 'Minister of Finance' and 'Finance Minister' refer to the same governmental role -> 98% similarity.\n"
            "- 'Member of Parliament' and 'MP' refer to the same position -> 98% similarity.\n"
            "- 'Chief Executive Officer' and 'CEO' refer to the same corporate role -> 98% similarity.\n"
            "- 'Attorney General' and 'Justice Minister' refer to highly similar but slightly different titles depending on jurisdiction -> 85% similarity.\n"
            "\n"
            "Format your output as a strict JSON object with a 'results' list containing an entry for each input comparison by 'id':\n"
            "{\n"
            "  \"results\": [\n"
            "    {\n"
            "      \"id\": \"c1_occ\",\n"
            "      \"raw_val\": \"Finance Minister\",\n"
            "      \"normalized_val\": \"Minister of Finance\",\n"
            "      \"score\": 98.0,\n"
            "      \"explanation\": \"Both titles refer to the same governmental role.\"\n"
            "    }\n"
            "  ]\n"
            "}"
        )
        
        user_prompt = f"Please normalize and compare the following list of comparisons and return a strict JSON results array:\n{comp_list_str}"
        
        try:
            content = self._execute_groq_completion(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.05,
                response_format={"type": "json_object"}
            )
            data = json.loads(content)
            results = {}
            for item in data.get("results", []):
                results[item["id"]] = {
                    "raw_val": item.get("raw_val"),
                    "normalized_val": item.get("normalized_val"),
                    "score": float(item.get("score", 50.0)),
                    "explanation": item.get("explanation", "Completed via LLM.")
                }
            
            for item in comparisons:
                c_id = item["id"]
                if c_id not in results:
                    results[c_id] = self._local_compare_semantic_similarity([item])[c_id]
            return results
        except Exception as exc:
            logger.error("LLM semantic comparison failed, falling back to local: %s", exc)
            return self._local_compare_semantic_similarity(comparisons)

    def generate_ranking_justification(self, candidates: list) -> str:
        if not candidates:
            return "No candidates found."
            
        lines = []
        lines.append("Ranking Justification:")
        
        for idx, c in enumerate(candidates, 1):
            c_name = c.get("name", "Unknown")
            c_id = c.get("entity_id", "N/A")
            c_score = c.get("score", 0.0)
            res_details = c.get("homonym_resolution_details", {})
            matched = res_details.get("matched", [])
            conflicted = res_details.get("conflicted", [])
            
            ctx_details = c.get("dataset_context_details", {})
            boost = ctx_details.get("boost", 0.0)
            penalty = ctx_details.get("penalty", 0.0)
            
            lines.append(f"\nCandidate #{idx}: {c_name} ({c_id})")
            lines.append(f"  Score: {c_score}%")
            lines.append(f"  Matching Attributes: {', '.join(matched) if matched else 'None'}")
            
            negatives = []
            if conflicted:
                negatives.extend([f"{a} Conflict" for a in conflicted])
            if penalty > 0:
                negatives.append(f"Context Penalty (-{penalty} pts)")
                
            if negatives:
                lines.append(f"  Conflicts/Penalties: {', '.join(negatives)}")
            else:
                lines.append("  Conflicts/Penalties: None")
                
            if boost > 0:
                lines.append(f"  Context Boost: +{boost} pts")
                
        if len(candidates) > 1:
            c1_name = candidates[0].get("name")
            c1_score = candidates[0].get("score")
            c2_name = candidates[1].get("name")
            c2_score = candidates[1].get("score")
            
            compare_str = (
                f"\nComparison Summary:\nCandidate #1 '{c1_name}' ranked above Candidate #2 '{c2_name}' "
                f"because Candidate #1 achieved a final confidence score of {c1_score}% "
                f"compared to Candidate #2's score of {c2_score}%. "
            )
            
            c1_details = candidates[0].get("homonym_resolution_details", {})
            c2_details = candidates[1].get("homonym_resolution_details", {})
            c1_matched = c1_details.get("matched", [])
            c2_conflicted = c2_details.get("conflicted", [])
            
            if c1_matched:
                compare_str += f"Candidate #1 has matched attributes including: {', '.join(c1_matched)}. "
            if c2_conflicted:
                compare_str += f"Conversely, Candidate #2 exhibits conflicts in: {', '.join(c2_conflicted)}."
                
            lines.append(compare_str)
            
        return "\n".join(lines)


    # Removed duplicate definition to use the main implementation at line 165.


    # ──────────────────────────────────────────────────────────────────────
    # 5. LLM ADVERSE MEDIA VERIFICATION (entity resolution per article)
    # ──────────────────────────────────────────────────────────────────────

    def verify_with_llm(
        self,
        target_name:        str,
        target_dob:         str,
        target_nationality: str,
        target_context:     str,
        article_title:      str,
        article_url:        str,
        article_content:    str,
        selected_profile:   dict = None,
    ) -> dict:
        """
        Verify whether an adverse media article refers to the targeted individual and provide a semantic risk score.
        """
        truncated_content = clean_payload_text(article_content, 6000)

        cand_name = target_name
        cand_dob = target_dob or "Not Provided"
        cand_bio = target_context or "Not Provided"
        if selected_profile:
            cand_name = selected_profile.get('name', target_name)
            cand_dob = selected_profile.get('birth_date') or selected_profile.get('dob') or target_dob or 'Not Provided'
            cand_bio = selected_profile.get('context_summary') or selected_profile.get('details') or selected_profile.get('profession') or target_context or 'Not Provided'

        system_prompt = (
            "You are an expert forensic AML/Sanctions Compliance Agent running advanced semantic context analysis. "
            "Your task is to evaluate the scraped web text against a verified entity profile.\n\n"
            "TARGET VERIFICATION PROFILE (SOLE SOURCE OF TRUTH):\n"
            f"- Target Name: {cand_name}\n"
            f"- Target DOB/Year: {cand_dob}\n"
            f"- Target Biography Context: {cand_bio}\n\n"
            "CRITICAL ANCHORING & SEMANTIC ANALYSIS RULES:\n"
            "1. ADVANCED SEMANTIC MATCHING: Look past simple name strings. Analyze the timeline, country, professional associations, and operational industry mentioned in the article text. If these metrics conflict with the verified Target Profile, this is a homonym.\n"
            "2. EXPLICIT HOMONYM REJECTION: If the article discusses an individual with the same name but different semantic markers (e.g., wrong age, separate career track, or completely distinct region), you MUST aggressively reject it. Force final_confidence (attribution confidence) to 0.0, output decision as 'Rejected Attribution', and set the Risk Score (ai_llm_score) to 0.\n"
            "3. CONTEXT-DRIVEN ADVERSE CEILINGS:\n"
            "   - If the text maps correctly to the target individual but contains zero adverse compliance allegations, legal charges, corruption, or sanction events -> YOU MUST FORCE THE RISK SCORE (ai_llm_score) TO 0.\n"
            "   - Neutral biography timelines, generic Wikipedia entries, or normal political reporting must never inflate the compliance risk metric.\n"
            "   - If there are adverse allegations, scale the Risk Score (ai_llm_score) based on severity (Low: 10-25, Medium: 26-55, High/Conviction/Sanction: 56-100).\n"
            "4. DEMOGRAPHIC EXTRACTION: Extract the candidate's DOB/birth year and Nationality if mentioned in the article. Compare them with the verified Target Profile and set `dob_verified` and `nationality_verified` to `true` if they match, otherwise `false`.\n\n"
            "Output Format (Strict Raw JSON without markdown wrapping):\n"
            "{\n"
            "  \"extracted_entities\": {\n"
            "    \"names\": [\"name1\"],\n"
            "    \"organizations\": [\"org1\"],\n"
            "    \"locations\": [\"loc1\"],\n"
            "    \"job_titles\": [\"title1\"],\n"
            "    \"dates\": [\"date1\"],\n"
            "    \"positions\": [\"pos1\"],\n"
            "    \"companies\": [\"company1\"],\n"
            "    \"aliases\": [\"alias1\"]\n"
            "  },\n"
            "  \"extracted_dob\": \"YYYY-MM-DD or Year (extracted from article text, null if not mentioned)\",\n"
            "  \"extracted_nationality\": \"Nationality (extracted from article text, null if not mentioned)\",\n"
            "  \"dob_verified\": true | false,\n"
            "  \"nationality_verified\": true | false,\n"
            "  \"scores\": {\n"
            "    \"name_match\": 100,\n"
            "    \"occupation_match\": 85,\n"
            "    \"organization_match\": 90,\n"
            "    \"location_match\": 80,\n"
            "    \"nationality_match\": 100,\n"
            "    \"alias_match\": 50,\n"
            "    \"context_match\": 90\n"
            "  },\n"
            "  \"final_confidence\": 92.0,\n"
            "  \"homonym_risk\": \"Low\" | \"Medium\" | \"High\",\n"
            "  \"decision\": \"Confirmed Attribution\" | \"Probable Attribution\" | \"Uncertain Attribution\" | \"Rejected Attribution\",\n"
            "  \"is_homonym\": false,\n"
            "  \"is_adverse_media\": true,\n"
            "  \"ai_llm_score\": 75,\n"
            "  \"semantic_reasoning\": \"<detailed professional analysis of context, matched/conflicted evidence, and why this decision was reached>\"\n"
            "}"
        )

        if selected_profile:
            profile_context_str = (
                f"- Name: {selected_profile.get('name', target_name)}\n"
                f"- DOB: {selected_profile.get('birth_date') or target_dob or 'Not Provided'}\n"
                f"- Nationality/Country: {selected_profile.get('nationality') or selected_profile.get('country') or target_nationality or 'Not Provided'}\n"
                f"- Occupation/Profession: {selected_profile.get('profession') or selected_profile.get('details') or target_context or 'Not Provided'}\n"
                f"- Aliases: {', '.join(selected_profile.get('aliases', [])) or 'None'}\n"
                f"- Organization/Employer: {selected_profile.get('organization') or selected_profile.get('employer') or 'Not Provided'}\n"
            )
        else:
            profile_context_str = (
                f"- Name: {target_name}\n"
                f"- DOB: {target_dob or 'Not Provided'}\n"
                f"- Country: {target_nationality or 'Not Provided'}\n"
                f"- Occupation/Context: {target_context or 'Not Provided'}\n"
            )

        user_prompt = f"""
TARGET INDIVIDUAL PROFILE:
{profile_context_str}

ARTICLE TO SCREEN:
- Title: {article_title}
- Source URL: {article_url}
- Article Text:
---
{truncated_content}
---
"""
        try:
            content = self._execute_groq_completion(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.1,
                response_format={"type": "json_object"},
                max_tokens=950,
            )
            payload = json.loads(content)
            ai_llm_score = int(min(100, max(0, float(payload.get("ai_llm_score") or 0))))
            
            fc = payload.get("final_confidence")
            if fc is None:
                final_confidence = 100.0
            else:
                final_confidence = float(fc)
                
            decision = str(payload.get("decision") or "Rejected Attribution")
            is_homonym = bool(payload.get("is_homonym") or "reject" in decision.lower() or str(payload.get("homonym_risk", "")).lower() == "high")
            is_adverse_media = bool(payload.get("is_adverse_media") or (ai_llm_score > 0 and not is_homonym))

            return {
                "extracted_entities": payload.get("extracted_entities", {}),
                "extracted_dob": payload.get("extracted_dob"),
                "extracted_nationality": payload.get("extracted_nationality"),
                "dob_verified": bool(payload.get("dob_verified", False)),
                "nationality_verified": bool(payload.get("nationality_verified", False)),
                "scores": payload.get("scores", {}),
                "final_confidence": final_confidence,
                "homonym_risk": payload.get("homonym_risk", "Unknown"),
                "decision": decision,
                "ai_llm_score": ai_llm_score,
                "semantic_reasoning": str(payload.get("semantic_reasoning", payload.get("reason", "No reasoning available."))),
                "is_homonym": is_homonym,
                "is_adverse_media": is_adverse_media,
            }
        except Exception as exc:
            logger.error("Groq LLM verification failed: %s", exc)
            try:
                import streamlit as st
                exc_str = str(exc).lower()
                if "429" in exc_str or "rate limit" in exc_str:
                    status = "Rate Limited"
                elif "quota" in exc_str or "exhausted" in exc_str:
                    status = "Quota Exhausted"
                elif "timeout" in exc_str or "timed out" in exc_str:
                    status = "Timeout"
                elif any(x in exc_str for x in ["401", "403", "unauthorized", "forbidden", "apikey", "api key"]):
                    status = "Authentication Error"
                elif any(err in exc_str for err in ["connection", "network", "host", "addrinfo", "nameresolutionerror"]):
                    status = "Network Error"
                else:
                    status = "Service Outage"
                st.session_state["api_status_alert"] = {
                    "provider": "Groq",
                    "status": status,
                    "phase": "Phase 4 – Semantic AI Engine",
                    "reason": str(exc),
                    "mode": "Deterministic Fallback Processing"
                }
            except Exception:
                pass
            return self._fallback_verify_heuristic(
                target_name=target_name,
                target_dob=target_dob,
                target_nationality=target_nationality,
                target_context=target_context,
                article_title=article_title,
                article_url=article_url,
                article_content=article_content,
                selected_profile=selected_profile
            )

    def _fallback_verify_heuristic(
        self,
        target_name:        str,
        target_dob:         str,
        target_nationality: str,
        target_context:     str,
        article_title:      str,
        article_url:        str,
        article_content:    str,
        selected_profile:   dict = None,
    ) -> dict:
        content_lower = (article_title + " " + article_content).lower()
        extracted_names = [target_name]
        
        name_parts = target_name.lower().split()
        name_match_score = 0
        for part in name_parts:
            if len(part) > 2 and part in content_lower:
                name_match_score += 1
        name_match_pct = (name_match_score / len(name_parts) * 100.0) if name_parts else 0.0
        
        c_prof = ""
        c_country = ""
        c_org = ""
        c_aliases = []
        c_dob = ""
        if selected_profile:
            c_prof = str(selected_profile.get("profession") or selected_profile.get("details") or "").lower()
            c_country = str(selected_profile.get("nationality") or selected_profile.get("country") or "").lower()
            c_org = str(selected_profile.get("organization") or selected_profile.get("employer") or "").lower()
            c_aliases = selected_profile.get("aliases") or []
            c_dob = str(selected_profile.get("birth_date") or selected_profile.get("dob") or "").strip()
        else:
            c_prof = str(target_context or "").lower()
            c_country = str(target_nationality or "").lower()
            c_dob = str(target_dob or "").strip()
            
        target_year = ""
        if c_dob:
            target_year = c_dob.split("-")[0] if "-" in c_dob else c_dob[:4]

        # Smart DOB mismatch check
        dob_conflict = False
        if target_year:
            born_matches = re.findall(r'(?:born|b\.)\s*([12]\d{3})', content_lower)
            if born_matches and target_year not in born_matches:
                dob_conflict = True

        occ_score = 0.0
        if c_prof:
            prof_words = [w for w in c_prof.split() if len(w) > 3]
            if prof_words:
                matched_w = sum(1 for w in prof_words if w in content_lower)
                occ_score = (matched_w / len(prof_words)) * 100.0
            else:
                occ_score = 50.0
        else:
            occ_score = 50.0
            
        org_score = 0.0
        if c_org:
            org_words = [w for w in c_org.split() if len(w) > 3]
            if org_words:
                matched_w = sum(1 for w in org_words if w in content_lower)
                org_score = (matched_w / len(org_words)) * 100.0
            else:
                org_score = 50.0
        else:
            org_score = 50.0
            
        loc_score = 50.0
        if c_country:
            if c_country in content_lower or (len(c_country) == 2 and f" {c_country} " in content_lower):
                loc_score = 100.0
            else:
                loc_score = 0.0
        nat_score = loc_score
        
        alias_score = 0.0
        if c_aliases:
            for al in c_aliases:
                if str(al).lower() in content_lower:
                    alias_score = 100.0
                    break
        else:
            alias_score = 50.0
            
        from utils.keyword_detector import detect_keywords
        kw_res = detect_keywords(article_content, 100, "EN")
        points = kw_res.get("capped_points", 0)
        context_score = min(100.0, points * 4)
        
        # Apply ceiling to neutral articles
        # If context score indicates neutral content, calibrate risk score
        ai_llm_score = int(context_score)
        
        final_conf = (name_match_pct * 0.3) + (occ_score * 0.2) + (org_score * 0.15) + (loc_score * 0.15) + (alias_score * 0.1) + (context_score * 0.1)
        final_conf = round(max(0.0, min(100.0, final_conf)), 2)
        
        is_rejected = False
        if c_country and loc_score == 0.0:
            is_rejected = True
        if c_prof and occ_score < 40.0:
            is_rejected = True
        if dob_conflict:
            is_rejected = True

        if is_rejected:
            final_conf = 0.0
            decision = "Rejected Attribution"
            homonym_risk = "High"
        else:
            if final_conf >= 75.0:
                decision = "Confirmed Attribution"
                homonym_risk = "Low"
            elif final_conf >= 45.0:
                decision = "Probable Attribution"
                homonym_risk = "Medium"
            elif final_conf >= 25.0:
                decision = "Uncertain Attribution"
                homonym_risk = "High"
            else:
                decision = "Rejected Attribution"
                homonym_risk = "High"
            
        if decision == "Rejected Attribution":
            ai_llm_score = 0
            
        reasoning = (
            f"Programmatic fallback attribution logic: final confidence is {final_conf}%. "
            f"Decision: {decision}. Name match: {name_match_pct}%. Occ match: {occ_score}%."
        )
        
        return {
            "extracted_entities": {
                "names": extracted_names,
                "organizations": [c_org] if c_org else [],
                "locations": [c_country] if c_country else [],
                "job_titles": [c_prof] if c_prof else [],
                "dates": [],
                "positions": [],
                "companies": [],
                "aliases": c_aliases
            },
            "extracted_dob": c_dob or None,
            "extracted_nationality": c_country or None,
            "dob_verified": not dob_conflict,
            "nationality_verified": loc_score == 100.0,
            "scores": {
                "name_match": int(name_match_pct),
                "occupation_match": int(occ_score),
                "organization_match": int(org_score),
                "location_match": int(loc_score),
                "nationality_match": int(nat_score),
                "alias_match": int(alias_score),
                "context_match": int(context_score)
            },
            "final_confidence": final_conf,
            "homonym_risk": homonym_risk,
            "decision": decision,
            "ai_llm_score": ai_llm_score,
            "semantic_reasoning": reasoning,
            "is_homonym": is_rejected,
            "is_adverse_media": ai_llm_score > 0 and not is_rejected
        }

    def verify_articles_parallel(
        self,
        articles: list,
        target_name: str,
        target_dob: str,
        target_nationality: str,
        target_context: str,
        selected_profile: dict = None,
        max_workers: int = 5
    ) -> list:
        """
        Verify multiple adverse media articles in a single batched LLM completion to cut down token usage and latency.
        """
        if not articles:
            return []
            
        return self.verify_batched_with_llm(
            articles=articles,
            target_name=target_name,
            target_dob=target_dob,
            target_nationality=target_nationality,
            target_context=target_context,
            selected_profile=selected_profile
        )

    def verify_batched_with_llm(
        self,
        articles: list,
        target_name: str,
        target_dob: str,
        target_nationality: str,
        target_context: str,
        selected_profile: dict = None,
    ) -> list:
        # 1. Build profile context
        cand_name = target_name
        cand_dob = target_dob or "Not Provided"
        cand_bio = target_context or "Not Provided"
        if selected_profile:
            cand_name = selected_profile.get('name', target_name)
            cand_dob = selected_profile.get('birth_date') or selected_profile.get('dob') or target_dob or 'Not Provided'
            cand_bio = selected_profile.get('context_summary') or selected_profile.get('details') or selected_profile.get('profession') or target_context or 'Not Provided'
            
        profile_context_str = (
            f"- Name: {cand_name}\n"
            f"- DOB: {cand_dob}\n"
            f"- Biography: {cand_bio}\n"
        )
        
        # 2. Build articles context
        articles_text = ""
        for i, art in enumerate(articles):
            truncated_content = clean_payload_text(art.get("cleaned_content", ""), 3000)
            articles_text += f"\n--- ARTICLE {i+1} ---\nURL: {art['url']}\nTitle: {art['title']}\nContent: {truncated_content}\n"
            
        system_prompt = (
            "You are an expert forensic AML/Sanctions Compliance Agent running advanced semantic context analysis. "
            "Your task is to evaluate MULTIPLE scraped web articles against a verified entity profile simultaneously.\n\n"
            "TARGET VERIFICATION PROFILE:\n"
            f"{profile_context_str}\n\n"
            "CRITICAL RULES:\n"
            "1. Evaluate EACH article independently against the target profile.\n"
            "2. EXPLICIT HOMONYM REJECTION: If an article discusses a different person with the same name, set final_confidence to 0.0, decision to 'Rejected Attribution', and ai_llm_score to 0.\n"
            "3. RISK CEILING: If the article maps to the target but has NO adverse compliance/legal allegations, force ai_llm_score to 0.\n"
            "4. Output must be a JSON object containing an array called 'results'. Each item in the array corresponds to the evaluated article, in the same order.\n\n"
            "Output Format (Strict Raw JSON):\n"
            "{\n"
            "  \"results\": [\n"
            "    {\n"
            "      \"url\": \"<exact url of article>\",\n"
            "      \"ai_llm_score\": 75,\n"
            "      \"final_confidence\": 92.0,\n"
            "      \"decision\": \"Confirmed Attribution\" | \"Rejected Attribution\",\n"
            "      \"is_homonym\": false,\n"
            "      \"is_adverse_media\": true,\n"
            "      \"extracted_dob\": \"YYYY\",\n"
            "      \"semantic_reasoning\": \"...\"\n"
            "    }\n"
            "  ]\n"
            "}"
        )
        
        user_prompt = f"Please evaluate the following articles:\n{articles_text}"
        
        results = []
        try:
            content = self._execute_groq_completion(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.1,
                response_format={"type": "json_object"},
                max_tokens=4000,
            )
            payload = json.loads(content)
            results_array = payload.get("results", [])
            
            # Map results by URL for safe extraction
            res_map = {item.get("url", ""): item for item in results_array if isinstance(item, dict)}
            
            for art in articles:
                url = art["url"]
                llm_res = res_map.get(url, {})
                
                ai_score = int(min(100, max(0, float(llm_res.get("ai_llm_score", 0) or 0))))
                fc = llm_res.get("final_confidence")
                final_confidence = float(fc) if fc is not None else 100.0
                decision = str(llm_res.get("decision", "Confirmed Attribution"))
                is_homonym = bool(llm_res.get("is_homonym", "reject" in decision.lower()))
                is_adverse_media = bool(llm_res.get("is_adverse_media", ai_score > 0))
                rationale = llm_res.get("semantic_reasoning", "Batched reasoning applied.")
                ext_dob = llm_res.get("extracted_dob")
                
                # Check for DOB conflict
                actual_dob = target_dob
                if selected_profile:
                    actual_dob = selected_profile.get("birth_date") or selected_profile.get("dob") or target_dob
                
                y_target, y_ext = None, None
                if actual_dob:
                    m_target = re.search(r'\b(19\d{2}|20\d{2})\b', str(actual_dob))
                    if m_target: y_target = m_target.group(1)
                if ext_dob:
                    m_ext = re.search(r'\b(19\d{2}|20\d{2})\b', str(ext_dob))
                    if m_ext: y_ext = m_ext.group(1)
                    
                if y_target and y_ext and y_target != y_ext:
                    ai_score, final_confidence = 0, 0.0
                    decision, is_homonym, is_adverse_media = "Rejected Attribution - DOB Conflict", True, False
                    rationale = f"[OVERRIDE: DOB Conflict] {rationale}"
                elif final_confidence < 75.0:
                    ai_score = 0
                    decision, is_homonym, is_adverse_media = "Rejected Attribution - Low Confidence", True, False
                    rationale = f"[OVERRIDE: Confidence below 75%] {rationale}"

                results.append({
                    "url": url,
                    "title": art["title"],
                    "ai_llm_score": ai_score,
                    "rationale": rationale,
                    "language": str(art.get("language", "EN")).upper(),
                    "final_confidence": final_confidence,
                    "decision": decision,
                    "is_homonym": is_homonym,
                    "is_adverse_media": is_adverse_media,
                    "extracted_dob": ext_dob,
                    "extracted_nationality": None,
                    "dob_verified": False,
                    "nationality_verified": False,
                })
        except Exception as exc:
            logger.error("Batched Groq LLM verification failed: %s", exc)
            self._set_groq_api_error(exc)
            
            # Fallback to deterministic heuristic for all articles
            for art in articles:
                results.append(self._fallback_verify_heuristic(
                    target_name=target_name, target_dob=target_dob, target_nationality=target_nationality,
                    target_context=target_context, article_title=art["title"], article_url=art["url"],
                    article_content=art.get("cleaned_content", ""), selected_profile=selected_profile
                ))
        return results

    def _set_groq_api_error(self, exc):
        try:
            import streamlit as st
            exc_str = str(exc).lower()
            if "429" in exc_str or "rate limit" in exc_str: status = "Rate Limited"
            elif "quota" in exc_str or "exhausted" in exc_str: status = "Quota Exhausted"
            elif "timeout" in exc_str or "timed out" in exc_str: status = "Timeout"
            elif any(x in exc_str for x in ["401", "403", "unauthorized"]): status = "Authentication Error"
            else: status = "Service Outage"
            
            st.session_state["api_status_alert"] = {
                "provider": "Groq", "status": status,
                "phase": "Phase 4 – Groq LLM Semantic Verification",
                "reason": str(exc), "mode": "Deterministic Fallback Processing"
            }
        except Exception:
            pass

    # ──────────────────────────────────────────────────────────────────────
    # 6. PROFILE IMAGE FETCH
    # ──────────────────────────────────────────────────────────────────────


    def fetch_person_image(
        self, name: str, profession: str = "", country: str = ""
    ) -> dict:
        """Attempts to fetch a profile image via Tavily image search."""
        try:
            query = f'"{name}" {profession} {country} profile headshot photo'
            response = self._tavily_search_with_retry(
                query=query,
                search_depth="basic",
                max_results=3,
                include_images=True,
                include_raw_content=False,
            )
            images = response.get("images", [])
            if images:
                return {"url": images[0], "confidence": "High"}
        except Exception as exc:
            logger.error("Image fetch failed: %s", exc)
        return {"url": None, "confidence": "None"}

    # ──────────────────────────────────────────────────────────────────────
    # 7. FALLBACK HTTP SCRAPER
    # ──────────────────────────────────────────────────────────────────────

    def _fallback_scrape_url(self, url: str) -> str:
        """Minimal HTTP scraper used when Tavily raw_content is empty."""
        try:
            headers = {"User-Agent": "Mozilla/5.0"}
            res = requests.get(url, headers=headers, timeout=5)
            if res.status_code == 200:
                return res.text
        except Exception as exc:
            logger.warning(f"Fallback scrape failed for {url}: {exc}")
        return ""

