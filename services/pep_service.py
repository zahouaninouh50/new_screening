import os
import re
import unicodedata
import logging
import streamlit as st
import requests
from dotenv import load_dotenv

logger = logging.getLogger(__name__)
load_dotenv()

from utils.network_helper import retry_network_call


# ---------------------------------------------------------------------------
# Custom exception -- raised when the monthly API quota is exhausted
# ---------------------------------------------------------------------------

class RateLimitExceeded(Exception):
    """Raised when OpenSanctions returns 429 due to monthly quota exhaustion."""


# ---------------------------------------------------------------------------
# Name normalisation helpers
# ---------------------------------------------------------------------------

def _normalize_name(name):
    """
    Lower-case, strip accents, collapse whitespace, remove punctuation.
    Allows meaningful fuzzy comparison across transliterations.
    e.g. 'Aziz Akhannouch' -> 'aziz akhannouch'
    """
    if not name:
        return ""
    nfkd = unicodedata.normalize("NFKD", name)
    stripped = "".join(c for c in nfkd if not unicodedata.combining(c))
    stripped = stripped.lower()
    stripped = re.sub(r"[^\w\s\-]", " ", stripped)
    return re.sub(r"\s+", " ", stripped).strip()


def _token_overlap_ratio(a, b):
    """Return proportion of tokens in 'a' that appear in 'b'."""
    ta = set(_normalize_name(a).split())
    tb = set(_normalize_name(b).split())
    if not ta:
        return 0.0
    return len(ta & tb) / len(ta)


def _fuzzy_score(query, candidate):
    """
    Combined similarity: max of token_sort_ratio, token_set_ratio, and token_overlap.
    Returns value in [0, 1].
    """
    try:
        from thefuzz import fuzz
        ts  = fuzz.token_sort_ratio(_normalize_name(query), _normalize_name(candidate)) / 100.0
        tse = fuzz.token_set_ratio(_normalize_name(query), _normalize_name(candidate)) / 100.0
    except ImportError:
        import difflib
        ts  = difflib.SequenceMatcher(None, _normalize_name(query), _normalize_name(candidate)).ratio()
        tse = ts
    overlap = _token_overlap_ratio(query, candidate)
    return max(ts, tse, overlap)


# ---------------------------------------------------------------------------
# Local curated PEP / Sanctions fallback dataset
# ---------------------------------------------------------------------------

_LOCAL_PEPS = [
    # Morocco
    {
        "id": "local-ma-0001",
        "names": ["aziz akhannouch", "aziz akhanouch", "aziz akhnuch", "aziz akhnouch",
                  "akhannouch aziz", "aziz akhannoush"],
        "caption": "Aziz Akhannouch",
        "birth_date": "1961-04-03",
        "nationality": "MA",
        "datasets": ["wd_peps", "ann_pep_positions", "wikidata"],
        "topics": ["role.pep", "gov.national"],
        "is_pep": True,
        "is_sanctioned": False,
        "details": "Prime Minister of Morocco since September 2021; businessman and head of the RNI party.",
    },
    {
        "id": "local-ma-0002",
        "names": ["nasser bourita", "bourita nasser"],
        "caption": "Nasser Bourita",
        "birth_date": "1973-11-01",
        "nationality": "MA",
        "datasets": ["wd_peps", "ann_pep_positions"],
        "topics": ["role.pep", "gov.national"],
        "is_pep": True,
        "is_sanctioned": False,
        "details": "Minister of Foreign Affairs of Morocco.",
    },
    {
        "id": "local-ma-0003",
        "names": ["fouzi lekjaa", "lekjaa fouzi", "fouzi lekjaa"],
        "caption": "Fouzi Lekjaa",
        "birth_date": None,
        "nationality": "MA",
        "datasets": ["wd_peps", "ann_pep_positions"],
        "topics": ["role.pep", "gov.national"],
        "is_pep": True,
        "is_sanctioned": False,
        "details": "Minister Delegate in charge of the Budget, Morocco.",
    },
    # France
    {
        "id": "local-fr-0001",
        "names": ["emmanuel macron", "macron emmanuel"],
        "caption": "Emmanuel Macron",
        "birth_date": "1977-12-21",
        "nationality": "FR",
        "datasets": ["wd_peps", "ann_pep_positions", "us_cia_world_leaders"],
        "topics": ["role.pep", "gov.national"],
        "is_pep": True,
        "is_sanctioned": False,
        "details": "President of France since 2017.",
    },
    {
        "id": "local-fr-0002",
        "names": ["marine le pen", "le pen marine"],
        "caption": "Marine Le Pen",
        "birth_date": "1968-08-05",
        "nationality": "FR",
        "datasets": ["wd_peps", "ann_pep_positions"],
        "topics": ["role.pep"],
        "is_pep": True,
        "is_sanctioned": False,
        "details": "French politician, leader of Rassemblement National.",
    },
    # Russia
    {
        "id": "local-ru-0001",
        "names": ["vladimir putin", "putin vladimir", "vladimir vladimirovich putin"],
        "caption": "Vladimir Putin",
        "birth_date": "1952-10-07",
        "nationality": "RU",
        "datasets": ["wd_peps", "us_cia_world_leaders", "eu_fsf", "un_sc_sanctions"],
        "topics": ["role.pep", "gov.national", "sanction"],
        "is_pep": True,
        "is_sanctioned": True,
        "details": "President of Russia. Subject to international sanctions by EU, USA, UK, and others.",
    },
    {
        "id": "local-ru-0002",
        "names": ["roman abramovich", "abramovich roman"],
        "caption": "Roman Abramovich",
        "birth_date": "1966-10-24",
        "nationality": "RU",
        "datasets": ["eu_fsf", "gb_hmt_sanctions", "ca_dfatd_sema_sanctions"],
        "topics": ["sanction"],
        "is_pep": False,
        "is_sanctioned": True,
        "details": "Russian billionaire. Sanctioned by EU and UK following February 2022 invasion of Ukraine.",
    },

    # Saudi Arabia
    {
        "id": "local-sa-0001",
        "names": ["mohammed bin salman", "bin salman mohammed", "muhammad bin salman", "mbs"],
        "caption": "Mohammed bin Salman Al Saud",
        "birth_date": "1985-08-31",
        "nationality": "SA",
        "datasets": ["wd_peps", "us_cia_world_leaders", "ann_pep_positions"],
        "topics": ["role.pep", "gov.national"],
        "is_pep": True,
        "is_sanctioned": False,
        "details": "Crown Prince and Prime Minister of Saudi Arabia.",
    },
    # Iran
    {
        "id": "local-ir-0001",
        "names": ["ali khamenei", "khamenei ali", "ali hosseini khamenei"],
        "caption": "Ali Khamenei",
        "birth_date": "1939-04-19",
        "nationality": "IR",
        "datasets": ["us_ofac_sdn", "eu_fsf", "wd_peps"],
        "topics": ["role.pep", "gov.national", "sanction"],
        "is_pep": True,
        "is_sanctioned": True,
        "details": "Supreme Leader of Iran. Under OFAC SDN sanctions.",
    },
    # Belarus
    {
        "id": "local-by-0001",
        "names": ["alexander lukashenko", "lukashenko alexander", "alyaksandr lukashenka"],
        "caption": "Alexander Lukashenko",
        "birth_date": "1954-08-30",
        "nationality": "BY",
        "datasets": ["eu_fsf", "gb_hmt_sanctions", "us_ofac_sdn", "wd_peps"],
        "topics": ["role.pep", "gov.national", "sanction"],
        "is_pep": True,
        "is_sanctioned": True,
        "details": "President of Belarus. Subject to EU, UK, and US sanctions.",
    },
    # North Korea
    {
        "id": "local-kp-0001",
        "names": ["kim jong un", "kim jongun", "kim jong-un"],
        "caption": "Kim Jong-un",
        "birth_date": "1984-01-08",
        "nationality": "KP",
        "datasets": ["us_ofac_sdn", "eu_fsf", "un_sc_sanctions"],
        "topics": ["role.pep", "gov.national", "sanction"],
        "is_pep": True,
        "is_sanctioned": True,
        "details": "Supreme Leader of North Korea. Under UN, OFAC, and EU sanctions.",
    },
    # Syria
    {
        "id": "local-sy-0001",
        "names": ["bashar al-assad", "bashar al assad", "bashar asad"],
        "caption": "Bashar al-Assad",
        "birth_date": "1965-09-11",
        "nationality": "SY",
        "datasets": ["us_ofac_sdn", "eu_fsf", "gb_hmt_sanctions"],
        "topics": ["role.pep", "gov.national", "sanction"],
        "is_pep": True,
        "is_sanctioned": True,
        "details": "Former President of Syria. Sanctioned by US, EU, and UK.",
    },
    # Tunisia
    {
        "id": "local-tn-0001",
        "names": ["kais saied", "saied kais", "kais said"],
        "caption": "Kais Saied",
        "birth_date": "1958-02-22",
        "nationality": "TN",
        "datasets": ["wd_peps", "us_cia_world_leaders"],
        "topics": ["role.pep", "gov.national"],
        "is_pep": True,
        "is_sanctioned": False,
        "details": "President of Tunisia since 2019.",
    },
    # Egypt
    {
        "id": "local-eg-0001",
        "names": ["abdel fattah el-sisi", "el sisi", "sisi", "abdel fattah elsisi"],
        "caption": "Abdel Fattah el-Sisi",
        "birth_date": "1954-11-19",
        "nationality": "EG",
        "datasets": ["wd_peps", "us_cia_world_leaders"],
        "topics": ["role.pep", "gov.national"],
        "is_pep": True,
        "is_sanctioned": False,
        "details": "President of Egypt since 2014.",
    },
    # Turkey
    {
        "id": "local-tr-0001",
        "names": ["recep tayyip erdogan", "erdogan recep", "erdogan recep tayyip"],
        "caption": "Recep Tayyip Erdogan",
        "birth_date": "1954-02-26",
        "nationality": "TR",
        "datasets": ["wd_peps", "us_cia_world_leaders"],
        "topics": ["role.pep", "gov.national"],
        "is_pep": True,
        "is_sanctioned": False,
        "details": "President of Turkey since 2014.",
    },
    # UAE
    {
        "id": "local-ae-0001",
        "names": ["mohammed bin zayed", "bin zayed al nahyan", "mbz"],
        "caption": "Mohammed bin Zayed Al Nahyan",
        "birth_date": "1961-03-11",
        "nationality": "AE",
        "datasets": ["wd_peps", "us_cia_world_leaders"],
        "topics": ["role.pep", "gov.national"],
        "is_pep": True,
        "is_sanctioned": False,
        "details": "President of the United Arab Emirates since 2022.",
    },
    # OFAC SDN samples
    {
        "id": "local-ofac-0001",
        "names": ["gennady timchenko", "timchenko gennady"],
        "caption": "Gennady Timchenko",
        "birth_date": "1952-11-09",
        "nationality": "RU",
        "datasets": ["us_ofac_sdn", "eu_fsf"],
        "topics": ["sanction"],
        "is_pep": False,
        "is_sanctioned": True,
        "details": "Russian oligarch. Co-founder of Gunvor. OFAC SDN listed.",
    },
    {
        "id": "local-ofac-0002",
        "names": ["igor sechin", "sechin igor"],
        "caption": "Igor Sechin",
        "birth_date": "1960-09-07",
        "nationality": "RU",
        "datasets": ["us_ofac_sdn", "eu_fsf"],
        "topics": ["sanction"],
        "is_pep": False,
        "is_sanctioned": True,
        "details": "CEO of Rosneft. OFAC SDN listed.",
    },
]


def _local_fuzzy_screen(name, dob=None, nationality=None, min_score=0.50):
    """
    Perform local fuzzy-matching against the curated _LOCAL_PEPS dataset.
    Returns the same structure as PEPService.screen_individual().
    """
    matches = []
    pep_status = False
    sanctions_found = False

    norm_query = _normalize_name(name)

    for entry in _LOCAL_PEPS:
        best_score = 0.0
        for variant in entry["names"]:
            s = _fuzzy_score(norm_query, variant)
            if s > best_score:
                best_score = s

        if best_score < min_score:
            continue

        bonus = 0.0
        if dob and entry.get("birth_date") and dob.strip() == entry["birth_date"]:
            bonus += 0.05
        if nationality and entry.get("nationality"):
            if nationality.strip().upper()[:2] == entry["nationality"].upper():
                bonus += 0.03

        final_score = min(best_score + bonus, 1.0)

        is_pep        = entry["is_pep"]
        is_sanctioned = entry["is_sanctioned"]

        if is_pep:
            pep_status = True
        if is_sanctioned:
            sanctions_found = True

        features = ["Name"]
        if dob and entry.get("birth_date"):
            features.append("Birth Date")
        if nationality and entry.get("nationality"):
            features.append("Nationality")

        details_val = entry.get("details", "No description available.")
        birth_date_val = entry.get("birth_date")
        
        # Derive a generic occupation if not explicitly set
        occ_val = entry.get("occupation")
        if not occ_val:
            if "role.pep" in entry["topics"]:
                occ_val = "Politician / PEP"
            else:
                occ_val = "Target"

        matches.append({
            "entity_id":        entry["id"],
            "name":             entry["caption"],
            "score":            round(final_score * 100, 2),
            "pep_status":       is_pep,
            "sanctions_found":  is_sanctioned,
            "datasets":         entry["datasets"],
            "topics":           entry["topics"],
            "details":          details_val,
            "biography":        details_val,
            "occupation":       occ_val,
            "nationality":      entry.get("nationality"),
            "birth_date":       birth_date_val,
            "dob":              birth_date_val,
            "schema_type":      "Person",
            "features_matched": features,
            "aliases":          [n for n in entry.get("names", []) if n.lower() != entry["caption"].lower()],
            "properties":       entry,
        })

    matches.sort(key=lambda x: x["score"], reverse=True)
    return {
        "pep_status":      pep_status,
        "sanctions_found": sanctions_found,
        "matches":         matches,
        "mode":            "LOCAL_FUZZY",
    }


# ---------------------------------------------------------------------------
# PEPService -- wraps OpenSanctions API with local fallback
# ---------------------------------------------------------------------------

class PEPService:
    """
    OpenSanctions API client for PEP and Sanctions screening.

    On failures:
      - 429 monthly quota exhausted  -> raises RateLimitExceeded
      - transient network errors     -> retried, then raises HTTPError
      - any other HTTP error         -> raises HTTPError

    Use screen_individual_with_fallback() to automatically fall back to the
    local fuzzy dataset when the API quota is exhausted.
    """

    def __init__(self):
        self.api_key = os.getenv("OPENSANCTIONS_API_KEY", "").strip()
        self.api_url = "https://api.opensanctions.org"
        self.session = requests.Session()
        if self.api_key:
            self.session.headers["Authorization"] = "ApiKey " + self.api_key
        else:
            raise ValueError(
                "OPENSANCTIONS_API_KEY is missing. Please set it in your .env file."
            )

    def health_check(self) -> dict:
        """
        Verify OpenSanctions connectivity, authentication, response time, and quota.
        Returns a dict with diagnostic info.
        """
        import time
        start_time = time.time()
        status = {
            "Provider": "OpenSanctions",
            "Authentication": "Unknown",
            "Response Time": "N/A",
            "Quota Status": "Unknown",
            "Last Error": "None",
            "Is Healthy": False
        }
        
        if not self.api_key:
            status["Authentication"] = "Missing API Key"
            status["Last Error"] = "No API key configured"
            return status

        try:
            # We can ping the match endpoint with a dummy query to test auth & quota
            dummy_payload = {"queries": {"q1": {"schema": "Person", "properties": {"name": ["test"]}}}}
            res = self.session.post(self.api_url + "/match/default", json=dummy_payload, timeout=5)
            elapsed = round((time.time() - start_time) * 1000)
            status["Response Time"] = f"{elapsed}ms"

            if res.status_code == 200:
                status["Authentication"] = "Valid"
                status["Quota Status"] = "Active/Sufficient"
                status["Is Healthy"] = True
            elif res.status_code == 429:
                status["Authentication"] = "Valid"
                status["Quota Status"] = "Exhausted (Rate Limited)"
                try:
                    detail = res.json().get("detail", "Rate Limit Exceeded")
                except Exception:
                    detail = "Rate Limit Exceeded"
                status["Last Error"] = detail
            elif res.status_code in (401, 403):
                status["Authentication"] = "Invalid API Key"
                status["Last Error"] = f"HTTP {res.status_code} Unauthorized"
            else:
                status["Authentication"] = "Unknown"
                status["Last Error"] = f"HTTP {res.status_code}"
                
        except requests.exceptions.Timeout:
            status["Last Error"] = "Connection Timeout"
        except requests.exceptions.RequestException as e:
            status["Last Error"] = f"Network Error: {str(e)}"
            
        return status

    @retry_network_call(max_attempts=2, backoff_base=3)
    def screen_individual(self, name, dob=None, nationality=None):
        """
        Screen an individual against the OpenSanctions global database.
        Raises RateLimitExceeded when the monthly quota is exhausted.
        """
        if not name:
            return {"pep_status": False, "sanctions_found": False, "matches": [], "mode": "ERROR"}

        # Send both the original name and the accent-stripped normalised form
        # so the API fuzzy engine has maximum recall on misspellings
        name_clean = name.strip()
        name_norm  = _normalize_name(name).title()
        name_variants = list(dict.fromkeys([name_clean, name_norm]))

        properties = {"name": name_variants}
        if dob:
            properties["birthDate"] = [dob]
        if nationality:
            properties["nationality"] = [nationality]

        request_data = {
            "queries": {
                "query1": {
                    "schema": "Person",
                    "properties": properties,
                }
            }
        }

        # fuzzy=true must be passed as a URL query parameter, not in the body
        response = self.session.post(
            self.api_url + "/match/default?fuzzy=true",
            json=request_data,
            timeout=15,
        )

        if response.status_code == 429:
            body = {}
            try:
                body = response.json()
            except Exception as e:
                logger.warning(f"Failed to parse OpenSanctions 429 response body: {e}")
            detail = body.get("detail", "")
            if "exceeded its rate limit for the month" in detail or "monthly" in detail.lower():
                raise RateLimitExceeded(
                    "OpenSanctions monthly API quota exhausted. Detail: " + detail
                )
            retry_after = int(response.headers.get("Retry-After", 5))
            logger.warning("OpenSanctions transient rate limit (429). Waiting %ds.", retry_after)
            time.sleep(retry_after)
            raise requests.exceptions.HTTPError(
                "OpenSanctions API rate limited (429).",
                response=response,
            )

        if response.status_code != 200:
            raise requests.exceptions.HTTPError(
                "OpenSanctions API returned status code " + str(response.status_code) + ".",
                response=response,
            )

        q_res   = response.json().get("responses", {}).get("query1", {})
        results = q_res.get("results", [])

        matches         = []
        pep_status      = False
        sanctions_found = False

        for match in results:
            score = match.get("score", 0.0)
            if score < 0.50:
                continue

            props  = match.get("properties", {})
            topics = props.get("topics", [])

            is_pep = (
                "role.pep" in topics
                or "pep" in topics
                or any("pep" in str(t).lower() for t in topics)
                or (match.get("schema") == "Person" and "pep" in str(match.get("datasets", [])))
            )
            EXCLUDED_DATASETS = {
                "wd_peps", "ann_pep_positions", "us_cia_world_leaders",
                "wikidata", "wd_categories", "un_ga_protocol",
            }
            raw_datasets = match.get("datasets") or []
            all_excluded = all(str(ds).lower() in EXCLUDED_DATASETS for ds in raw_datasets) if raw_datasets else False
            is_sanctioned = (
                (match.get("target", False)
                 or "sanction" in str(raw_datasets)
                 or any("sanction" in str(t).lower() for t in topics))
                and not all_excluded
            )

            if is_pep:
                pep_status = True
            if is_sanctioned:
                sanctions_found = True

            features = ["Name"]
            if props.get("birthDate"):   features.append("Birth Date")
            if props.get("nationality"): features.append("Nationality")
            if props.get("notes"):       features.append("Notes")

            details_val = "; ".join(props.get("notes", [])) or "No description available."
            birth_date_val = (props.get("birthDate") or [None])[0]
            matches.append({
                "entity_id":        match.get("id"),
                "name":             match.get("caption"),
                "score":            round(score * 100, 2),
                "pep_status":       is_pep,
                "sanctions_found":  is_sanctioned,
                "datasets":         match.get("datasets", []),
                "topics":           topics,
                "details":          details_val,
                "biography":        details_val,
                "nationality":      (props.get("nationality") or [None])[0],
                "birth_date":       birth_date_val,
                "dob":              birth_date_val,
                "schema_type":      match.get("schema", "Person"),
                "features_matched": features,
                "aliases":          props.get("alias", []),
                "properties":       props,
            })

        return {
            "pep_status":      pep_status,
            "sanctions_found": sanctions_found,
            "matches":         sorted(matches, key=lambda x: x["score"], reverse=True),
            "mode":            "API",
        }

    @st.cache_data(ttl=86400, show_spinner=False)
    def screen_individual_with_fallback(_self, name, dob=None, nationality=None):
        """
        Try the live OpenSanctions API; fall back to local fuzzy dataset on
        quota exhaustion or any other error.

        Returns:
            (result_dict, source)  where source is "API" or "LOCAL_FUZZY"
        """
        try:
            result = _self.screen_individual(name, dob, nationality)
            return result, "API"
        except RateLimitExceeded:
            logger.warning(
                "OpenSanctions monthly quota exhausted -- falling back to local fuzzy dataset for '%s'.",
                name,
            )
            return _local_fuzzy_screen(name, dob, nationality), "LOCAL_FUZZY"
        except Exception as exc:
            logger.error("Primary API screening failed: %s", exc)
            _self._set_opensanctions_error(exc)
            return _local_fuzzy_screen(name, dob, nationality), "LOCAL_FUZZY"
