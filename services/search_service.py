# -*- coding: utf-8 -*-
"""
AML/PEP/Sanctions Web Agent - Search Engine & LLM Anti-Homonym Service
Author: Expert Senior Software Engineer & AML/Compliance Architect
"""

import os
import json
import logging
import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from tavily import TavilyClient
from groq import Groq
from utils.text_cleaner import clean_text_pipeline
from utils.keyword_detector import detect_keywords

logger = logging.getLogger(__name__)
load_dotenv()

class SearchService:
    """
    Handles Tavily Search Engine execution, web scraping,
    and Groq LLM Adverse Media Verification / Anti-Homonym processing.
    Enforces real API execution with no mock fallback.
    """
    
    def __init__(self):
        self.tavily_key = os.getenv("TAVILY_API_KEY", "").strip()
        self.groq_key = os.getenv("GROQ_API_KEY", "").strip()
        
        # Enforce presence of API keys
        if not self.tavily_key:
            raise ValueError("TAVILY_API_KEY environment variable is missing. Please configure it in your .env file.")
        if not self.groq_key:
            raise ValueError("GROQ_API_KEY environment variable is missing. Please configure it in your .env file.")
            
        self.tavily_client = TavilyClient(api_key=self.tavily_key)
        self.groq_client = Groq(api_key=self.groq_key)

    def discover_homonyms(self, person_name: str, country: str = None) -> list:
        """
        Broad, fast search to discover potential homonyms sharing the targeted name.
        Uses real Tavily and Groq API calls.
        """
        # Run broad search
        query = f'"{person_name}" biography OR occupation OR profile OR news'
        if country:
            query += f' "{country}"'
            
        scraped_texts = []
        try:
            response = self.tavily_client.search(
                query=query,
                search_depth="basic",
                max_results=5,
                include_raw_content=False
            )
            results = response.get("results", [])
            for r in results:
                scraped_texts.append(f"Title: {r.get('title')}\nSnippet: {r.get('content')}\n---")
        except Exception as e:
            logger.error(f"Tavily search failed during homonym discovery: {e}")
            raise e
            
        if not scraped_texts:
            return []

        combined_text = "\n".join(scraped_texts)
        
        system_prompt = (
            f"You are an expert entity resolution system. Analyze the provided search results and identify "
            f"if they mention multiple distinct individuals sharing the name '{person_name}'.\n"
            f"Return a strict JSON object with a single key 'profiles' containing a list of distinct individuals identified."
        )
        
        user_prompt = f"""
Target Name: {person_name}
Country Constraint: {country or 'None'}

SEARCH RESULTS TEXT TO ANALYZE:
{combined_text}

INSTRUCTIONS:
Extract distinct real-world individuals mentioned in the text sharing the name '{person_name}'.
For each individual, identify:
1. 'id': A unique short slug string (e.g. 'john-smith-banker').
2. 'profession': Specific job, occupation, or role (e.g. 'Investment Banker').
3. 'country': Location or nationality (e.g. 'United Kingdom').
4. 'context_summary': Brief summary of what the text says about them (e.g. 'Indicted for wire fraud').

If only one individual is found, return a list with one profile. If no individuals are found, return an empty list.
Ensure the output is valid JSON matching this schema:
{{
  "profiles": [
    {{
      "id": "string",
      "profession": "string",
      "country": "string",
      "context_summary": "string"
    }}
  ]
}}
"""
        try:
            response = self.groq_client.chat.completions.create(
                model="llama-3.3-70b-versatile",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.1,
                response_format={"type": "json_object"}
            )
            
            result_json = json.loads(response.choices[0].message.content)
            profiles = result_json.get("profiles", [])
            return profiles
            
        except Exception as e:
            logger.error(f"Groq LLM homonym discovery failed: {e}")
            raise e

    def execute_deep_audit(self, name: str, selected_profile: dict, depth: str = "basic") -> list:
        """
        Perform a highly targeted web search focusing ONLY on the selected target's profile context.
        Uses real Tavily search API.
        """
        profession = selected_profile.get("profession", "")
        country = selected_profile.get("country", "")
        
        # Build highly target-specific queries
        queries = []
        if depth.lower() == "advanced":
            queries.append(f'"{name}" "{profession}" "{country}" (corruption OR fraud OR laundering OR arrest)')
            queries.append(f'"{name}" "{profession}" (indicted OR "regulatory fine" OR cartel OR criminal)')
        else:
            queries.append(f'"{name}" "{profession}" "{country}" (corruption OR fraud OR illegal OR investigation)')
            
        search_results = []
        seen_urls = set()
        
        for query in queries:
            try:
                response = self.tavily_client.search(
                    query=query,
                    search_depth="advanced" if depth.lower() == "advanced" else "basic",
                    max_results=3,
                    include_raw_content=True
                )
                
                results = response.get("results", [])
                for r in results:
                    url = r.get("url")
                    if url not in seen_urls:
                        seen_urls.add(url)
                        raw_content = r.get("raw_content") or ""
                        
                        if not raw_content:
                            raw_content = self._fallback_scrape_url(url)
                            
                        cleaned_content = clean_text_pipeline(raw_content) if raw_content else clean_text_pipeline(r.get("content", ""))
                        
                        search_results.append({
                            "url": url,
                            "title": r.get("title", "No Title"),
                            "snippet": r.get("content", ""),
                            "cleaned_content": cleaned_content,
                            "query_used": query
                        })
            except Exception as e:
                logger.error(f"Tavily search failed during deep audit: {e}")
                raise e
                
        return search_results

    def execute_web_search(self, name: str, dob: str = None, nationality: str = None, 
                           context: str = None, depth: str = "basic") -> list:
        """
        Legacy/generic compatibility method.
        """
        profile = {
            "profession": context or "",
            "country": nationality or "",
            "context_summary": dob or ""
        }
        return self.execute_deep_audit(name, profile, depth)

    def verify_with_llm(self, target_name: str, target_dob: str, target_nationality: str, 
                        target_context: str, article_title: str, article_url: str, 
                        article_content: str, selected_profile: dict = None) -> dict:
        """
        Verify if the adverse media belongs to the targeted individual.
        Uses real Groq API.
        """
        truncated_content = article_content[:8000]
        
        system_prompt = (
            "You are an expert AML compliance investigator. Your task is to perform 'Entity Resolution' "
            "and Adverse Media assessment on a scraped news article.\n"
            "You must determine if the article refers to the TARGET individual defined by the profile context. "
            "If the article refers to another person (homonym) with the same name, you MUST mark 'is_homonym': true.\n"
            "Output a strictly structured JSON object."
        )
        
        profile_context_str = ""
        if selected_profile:
            profile_context_str = (
                f"- Selected Confirmed Profession: {selected_profile.get('profession')}\n"
                f"- Selected Confirmed Country: {selected_profile.get('country')}\n"
                f"- Context Summary: {selected_profile.get('context_summary')}\n"
            )
        else:
            profile_context_str = (
                f"- DOB: {target_dob or 'Not Provided'}\n"
                f"- Country: {target_nationality or 'Not Provided'}\n"
                f"- Occupation/Context: {target_context or 'Not Provided'}\n"
            )

        user_prompt = f"""
TARGET INDIVIDUAL CONFIRMED PROFILE:
- Name: {target_name}
{profile_context_str}

ARTICLE TO SCREEN:
- Title: {article_title}
- Source URL: {article_url}
- Article Text:
---
{truncated_content}
---

INSTRUCTIONS:
1. Compare name, profession, country, and context of the person in the article against the TARGET CONFIRMED PROFILE.
2. If the article details a different person sharing the name (e.g. an Orthopedic Surgeon in Canada vs an Investment Banker in UK), set 'is_homonym' to true.
3. If it matches the selected target's profile, set 'is_homonym' to false.
4. Evaluate if the article contains Adverse Media involving financial crimes (money laundering, bribery, corruption, fraud, sanctions).
5. Output JSON matching:
{{
   'is_homonym': (boolean),
   'is_adverse_media': (boolean),
   'entity_resolution_rationale': (string),
   'severity_score': (integer, 0-10),
   'risk_explanation': (string),
   'confidence_score': (integer, 0-100)
}}
"""
        try:
            response = self.groq_client.chat.completions.create(
                model="llama-3.3-70b-versatile",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.1,
                response_format={"type": "json_object"}
            )
            return json.loads(response.choices[0].message.content)
        except Exception as e:
            logger.error(f"Groq verification failed: {e}")
            raise e

    def _fallback_scrape_url(self, url: str) -> str:
        try:
            headers = {"User-Agent": "Mozilla/5.0"}
            res = requests.get(url, headers=headers, timeout=5)
            if res.status_code == 200:
                return res.text
        except Exception:
            pass
        return ""
