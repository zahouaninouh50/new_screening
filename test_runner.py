# -*- coding: utf-8 -*-
"""
AML/PEP/Sanctions Web Agent - Unit Test Verification Runner
Author: Expert Senior Software Engineer & AML/Compliance Architect
"""

import sys
import os

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from utils.text_cleaner import clean_text_pipeline
from utils.keyword_detector import detect_keywords
from utils.matcher import calculate_name_similarity
from database.db_manager import DBManager

def test_text_cleaner():
    print("[*] Testing Text Cleaner Pipeline...")
    html_content = "<html><body><h1>HEADING</h1><script>alert(1)</script><p>The target Vladimir Putin is mentioned with some details.</p></body></html>"
    cleaned = clean_text_pipeline(html_content)
    assert "html" not in cleaned, "HTML tags should be stripped."
    assert "alert" not in cleaned, "Scripts should be stripped."
    assert "vladimir putin" in cleaned, "Target name should be retained."
    print("    [+] Text Cleaner passed!")

def test_keyword_detector():
    print("[*] Testing Keyword Detector...")
    adverse_text = "The subject was arrested for money laundering and bribery activities in 2023."
    analysis = detect_keywords(adverse_text)
    
    keywords = [item["keyword"] for item in analysis["detected"]]
    assert "money laundering" in keywords, "Should detect 'money laundering'"
    assert "bribery" in keywords, "Should detect 'bribery'"
    assert "arrested" in keywords, "Should detect 'arrested'"
    
    assert analysis["total_points"] >= 26, "Points should aggregate correctly"
    assert analysis["capped_points"] == min(40, analysis["total_points"]), "Capping logic verification"
    print("    [+] Keyword Detector passed!")

def test_name_similarity():
    print("[*] Testing Jaro-Winkler & Token Similarity...")
    score_identical = calculate_name_similarity("Vladimir Putin", "Vladimir Putin")
    score_reordered = calculate_name_similarity("Putin Vladimir", "Vladimir Putin")
    score_partial = calculate_name_similarity("Vladimir Vladimirovich Putin", "Vladimir Putin")
    score_different = calculate_name_similarity("John Smith", "Vladimir Putin")
    
    assert score_identical == 1.0, "Identical names must match perfectly"
    assert score_reordered > 0.90, "Reordered names must have high matching scores"
    assert score_partial > 0.80, "Partial name matching must yield relative similarity"
    assert score_different < 0.50, "Different names must yield low score"
    print("    [+] Name Matcher passed!")

def test_database():
    print("[*] Testing Database Schema and SQLite fallback CRUD operations...")
    db = DBManager()
    
    # Verify entity insertion
    entity_id = db.insert_entity("Test Subject", "1990-01-01", "US", "CEO of TestCorp")
    assert entity_id is not None, "Entity insertion should return ID"
    
    # Verify search logging
    search_id = db.insert_search(entity_id, "basic", "Test Subject fraud", "https://example.com/test", "Cleaned content sample")
    assert search_id is not None, "Search log insertion should return ID"
    
    # Verify report insertion
    report_id = db.insert_risk_report(
        entity_id=entity_id,
        pep_status=True,
        sanctions_found=False,
        pep_details={"status": "PEP matches found"},
        final_score=35,
        risk_level="MEDIUM",
        explanation="Test explanation for AI reasoning."
    )
    assert report_id is not None, "Report insertion should return ID"
    
    # Verify keyword logging
    kw_id = db.insert_detected_keyword(report_id, "fraud", 8, "...example context...")
    assert kw_id is not None, "Keyword log insertion should return ID"
    
    # Verify historical reports retrieval
    reports = db.get_investigation_reports()
    assert len(reports) > 0, "Should retrieve at least one report"
    
    # Verify detailed fetch
    details = db.get_report_details(report_id)
    assert details["entity"]["full_name"] == "Test Subject", "Should fetch nested details"
    assert len(details["searches"]) > 0, "Should fetch connected search records"
    assert len(details["detected_keywords"]) > 0, "Should fetch connected keyword records"
    
    # Clean up SQLite test file if database was SQLite
    if db.use_sqlite and os.path.exists("aml_screening.db"):
        pass # keep it for manual testing/viewing later
        
    print("    [+] Database operations passed!")

def main():
    print("=" * 50)
    print("       STARTING COMPLIANCE AGENT UNIT TESTS")
    print("=" * 50)
    try:
        test_text_cleaner()
        test_keyword_detector()
        test_name_similarity()
        test_database()
        print("=" * 50)
        print("[SUCCESS] ALL TESTS PASSED SUCCESSFULLY! CORE LOGIC IS STABLE.")
        print("=" * 50)
    except AssertionError as e:
        print(f"[FAIL] TEST FAILED: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"[ERROR] UNEXPECTED ERROR: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
