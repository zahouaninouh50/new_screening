# -*- coding: utf-8 -*-
"""
AML/PEP/Sanctions Web Agent - Command Line Interface (CLI)
Author: Expert Senior Software Engineer & AML/Compliance Architect
"""

import os
import sys
import logging
from datetime import datetime
from dotenv import load_dotenv

# Add project root to path for relative imports if necessary
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from services.pep_service import PEPService
from services.search_service import SearchService
from utils.keyword_detector import detect_keywords
from database.db_manager import DBManager

# Setup basic logging
logging.basicConfig(level=logging.WARNING, format="%(asctime)s [%(levelname)s] %(message)s")

load_dotenv()

def run_screening_pipeline(name: str, dob: str = None, nationality: str = None, 
                           context: str = None, depth: str = "basic") -> dict:
    """
    Core pipeline uniting PEP screening, search extraction, keyword scoring,
    LLM anti-homonym checking, and DB persistence.
    """
    db = DBManager()
    pep_service = PEPService()
    search_service = SearchService()
    
    # 1. Insert entity into database
    entity_id = db.insert_entity(name, dob, nationality, context)
    
    # 2. PEP/Sanctions screening
    pep_res = pep_service.screen_individual(name, dob, nationality)
    
    # 3. Web Search and content extraction
    search_results = search_service.execute_web_search(name, dob, nationality, context, depth)
    
    # 4. Save searches to DB
    for res in search_results:
        db.insert_search(entity_id, depth, res["query_used"], res["url"], res["cleaned_content"])
        
    # Calculate Risk Score components
    pep_status = pep_res.get("pep_status", False)
    sanctions_found = pep_res.get("sanctions_found", False)
    
    pep_points = 0
    if sanctions_found:
        pep_points += 50
    elif pep_status:
        pep_points += 20
        
    keyword_points = 0
    llm_points = 0
    detected_keywords_log = []
    llm_verifications = []
    
    # Screen search results for keywords & run LLM resolution
    for res in search_results:
        kw_analysis = detect_keywords(res["cleaned_content"])
        
        # Track keywords
        for item in kw_analysis["detected"]:
            detected_keywords_log.append({
                "keyword": item["keyword"],
                "points": item["points"],
                "snippet": item["snippets"][0] if item["snippets"] else ""
            })
            
        keyword_points += kw_analysis["capped_points"]
        
        # Trigger LLM anti-homonym evaluation if keywords or high risk markers are found
        if kw_analysis["total_points"] > 0:
            llm_res = search_service.verify_with_llm(
                target_name=name,
                target_dob=dob,
                target_nationality=nationality,
                target_context=context,
                article_title=res["title"],
                article_url=res["url"],
                article_content=res["cleaned_content"]
            )
            
            # If the LLM confirms it is the target entity (is_homonym = False) and adverse media is present
            if not llm_res.get("is_homonym", True) and llm_res.get("is_adverse_media", False):
                sev = llm_res.get("severity_score", 0)
                llm_points = max(llm_points, sev * 4)  # Scale severity 0-10 to 0-40 points
                
            llm_verifications.append({
                "url": res["url"],
                "title": res["title"],
                "is_homonym": llm_res.get("is_homonym", True),
                "is_adverse_media": llm_res.get("is_adverse_media", False),
                "rationale": llm_res.get("entity_resolution_rationale", "No explanation."),
                "severity": llm_res.get("severity_score", 0),
                "explanation": llm_res.get("risk_explanation", "")
            })
            
    # Cap total points components
    keyword_points = min(40, keyword_points)
    final_score = min(100, pep_points + keyword_points + llm_points)
    
    # Risk Level Classifications
    if final_score <= 20:
        risk_level = "LOW"
    elif final_score <= 50:
        risk_level = "MEDIUM"
    elif final_score <= 80:
        risk_level = "HIGH"
    else:
        risk_level = "CRITICAL"
        
    # Aggregate anti-homonym explanations for reports
    anti_homonym_explanation = ""
    for idx, ver in enumerate(llm_verifications):
        status_str = "MATCHED (Not Homonym)" if not ver["is_homonym"] else "FALSE POSITIVE (Homonym)"
        anti_homonym_explanation += (
            f"Source {idx+1}: {ver['title']} ({ver['url']})\n"
            f"Resolution Decision: {status_str}\n"
            f"Demographic & Rationale Analysis: {ver['rationale']}\n"
            f"Adverse Content Finding: {'YES' if ver['is_adverse_media'] else 'NO'} (Severity: {ver['severity']}/10)\n"
            f"Risk Explanation: {ver['explanation']}\n\n"
        )
        
    if not anti_homonym_explanation:
        anti_homonym_explanation = "No adverse media verification triggered."
        
    # 5. Insert report into DB
    report_id = db.insert_risk_report(
        entity_id=entity_id,
        pep_status=pep_status,
        sanctions_found=sanctions_found,
        pep_details=pep_res,
        final_score=final_score,
        risk_level=risk_level,
        explanation=anti_homonym_explanation
    )
    
    # 6. Insert detected keywords to DB
    for kw in detected_keywords_log:
        db.insert_detected_keyword(report_id, kw["keyword"], kw["points"], kw["snippet"])
        
    # Build report dict
    report = {
        "report_id": report_id,
        "name": name,
        "dob": dob,
        "nationality": nationality,
        "context": context,
        "pep_status": pep_status,
        "sanctions_found": sanctions_found,
        "pep_details": pep_res,
        "final_score": final_score,
        "risk_level": risk_level,
        "explanations": anti_homonym_explanation,
        "keywords": detected_keywords_log,
        "searches": search_results,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "db_mode": "SQLite Fallback" if db.use_sqlite else "PostgreSQL"
    }
    
    # 7. Export report to file in reports/ folder
    export_report_file(report)
    
    return report

def export_report_file(report: dict):
    """
    Save textual screening audit reports to the reports/ subdirectory.
    """
    os.makedirs("reports", exist_ok=True)
    safe_name = "".join(c for c in report["name"] if c.isalnum() or c in (" ", "_", "-")).rstrip()
    safe_name = safe_name.replace(" ", "_")
    filename = f"reports/AML_Report_{safe_name}_{report['report_id']}.txt"
    
    report_content = f"""======================================================================
                     AML COMPLIANCE SCREENING REPORT
======================================================================
Generated At  : {report['timestamp']}
Report ID     : {report['report_id']}
Database      : {report['db_mode']}
----------------------------------------------------------------------
TARGET PROFILE
Name          : {report['name']}
DOB           : {report['dob'] or 'Not Provided'}
Nationality   : {report['nationality'] or 'Not Provided'}
Context       : {report['context'] or 'Not Provided'}
----------------------------------------------------------------------
SCREENING SUMMARY
Final Risk Score: {report['final_score']} / 100
Risk Level      : {report['risk_level']}
PEP Match       : {'YES' if report['pep_status'] else 'NO'}
Sanction Match  : {'YES' if report['sanctions_found'] else 'NO'}
----------------------------------------------------------------------
PEP / SANCTIONS MATCHES
"""
    if report["pep_details"]["matches"]:
        for match in report["pep_details"]["matches"]:
            report_content += (
                f"- Entity Name: {match['name']} (Score: {match['score']}%)\n"
                f"  Datasets   : {', '.join(match['datasets'])}\n"
                f"  Details    : {match['details']}\n"
            )
    else:
        report_content += "No matches found in global sanctions or PEP lists.\n"
        
    report_content += f"""----------------------------------------------------------------------
DETECTED ADVERSE MEDIA KEYWORDS
"""
    if report["keywords"]:
        for kw in report["keywords"]:
            report_content += f"- Keyword: '{kw['keyword']}' (+{kw['points']} pts)\n  Context: {kw['snippet']}\n"
    else:
        report_content += "No adverse keywords detected in scanned media.\n"
        
    report_content += f"""----------------------------------------------------------------------
LLM ANTI-HOMONYM & RESOLUTION DETAILS
{report['explanations']}
======================================================================
END OF REPORT
======================================================================
"""
    try:
        with open(filename, "w", encoding="utf-8") as f:
            f.write(report_content)
        report["exported_path"] = filename
    except Exception as e:
        print(f"Error exporting report file: {e}")

def main():
    print("=" * 60)
    print("        AML / PEP / SANCTIONS WEB AGENT - CLI")
    print("=" * 60)
    
    try:
        name = input("Target Full Name: ").strip()
        if not name:
            print("Error: Target Name is required.")
            sys.exit(1)
            
        dob = input("Date of Birth (YYYY-MM-DD, optional): ").strip() or None
        nationality = input("Nationality/Country (optional): ").strip() or None
        context = input("Job/Company/Additional Context (optional): ").strip() or None
        
        depth = input("Search Depth (basic/advanced) [default: basic]: ").strip().lower()
        if depth not in ["basic", "advanced"]:
            depth = "basic"
            
        print("\n[+] Running screening pipeline. Please wait...")
        report = run_screening_pipeline(name, dob, nationality, context, depth)
        
        print("\n" + "=" * 60)
        print("                 SCREENING COMPLETED")
        print("=" * 60)
        print(f"Target Name     : {report['name']}")
        print(f"Risk Score      : {report['final_score']} / 100")
        print(f"Risk Level      : {report['risk_level']}")
        print(f"PEP Status      : {'Politically Exposed' if report['pep_status'] else 'Not Listed'}")
        print(f"Sanctions Status: {'SANCTIONED MATCH FOUND' if report['sanctions_found'] else 'Not Listed'}")
        print("-" * 60)
        print("LLM Adverse Media Entity Resolution Explanation:")
        print(report["explanations"])
        print("-" * 60)
        if "exported_path" in report:
            print(f"[+] Saved audit report to: {report['exported_path']}")
        print(f"[+] Persisted records inside database: {report['db_mode']}")
        print("=" * 60)
        
    except KeyboardInterrupt:
        print("\nExiting screening process.")
        sys.exit(0)

if __name__ == "__main__":
    main()
