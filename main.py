# -*- coding: utf-8 -*-
"""
AML / PEP / Sanctions Screening Agent — CLI entry point & report exporter.

Usage:
    python main.py

This module provides:
  - export_report_file(): writes a plain-text audit report to /reports
  - main(): interactive CLI that calls the Streamlit pipeline logic directly
"""

import os
import sys
import logging
from typing import Dict, Any
from dotenv import load_dotenv

load_dotenv()
logging.basicConfig(level=logging.WARNING, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def export_report_file(report: Dict[str, Any]) -> None:
    """Save a plain-text audit report to the reports/ directory."""
    os.makedirs("reports", exist_ok=True)

    safe_name = (
        "".join(c for c in report["name"] if c.isalnum() or c in (" ", "_", "-"))
        .strip()
        .replace(" ", "_")
    )
    filename = f"reports/AML_Report_{safe_name}_{report['report_id']}.txt"
    breakdown = report.get("score_breakdown", {})

    lines = [
        "=" * 70,
        "                  AML COMPLIANCE SCREENING REPORT",
        "=" * 70,
        f"Generated At     : {report['timestamp']}",
        f"Report ID        : {report['report_id']}",
        f"Database         : {report['db_mode']}",
        "-" * 70,
        "TARGET PROFILE",
        f"Name             : {report['name']}",
        f"DOB              : {report.get('dob') or 'Not Provided'}",
        f"Nationality      : {report.get('nationality') or 'Not Provided'}",
        f"Context          : {report.get('context') or 'Not Provided'}",
        "-" * 70,
        "RISK SCORING SUMMARY (50 / 50 Model)",
        f"Final Score      : {report['final_score']} / 100",
        f"Risk Level       : {report['risk_level']}",
        f"  Component A — OpenSanctions : {breakdown.get('opensanctions_score', 0)} / 50",
        f"  Component B — AI LLM Media  : {breakdown.get('ai_llm_score', 0)} / 50",
        f"PEP Match        : {'YES' if report.get('pep_status') else 'NO'}",
        f"Sanction Match   : {'YES' if report.get('sanctions_found') else 'NO'}",
        "-" * 70,
    ]

    lang_dist = report.get("lang_distribution", {})
    lines += [
        "CROSS-LINGUAL SEARCH COVERAGE",
        f"  English (EN) : {lang_dist.get('EN', 0)} articles",
        f"  French  (FR) : {lang_dist.get('FR', 0)} articles",
        f"  Arabic  (AR) : {lang_dist.get('AR', 0)} articles",
        "-" * 70,
        "PEP / SANCTIONS MATCHES",
    ]

    matches = report.get("pep_details", {}).get("matches", [])
    if matches:
        for match in matches:
            lines.append(f"- Entity   : {match['name']} (Score: {match['score']}%)")
            lines.append(f"  Datasets : {', '.join(match.get('datasets', []))}")
            lines.append(f"  Notes    : {match.get('details', '')}")
    else:
        lines.append("No matches found in global sanctions or PEP lists.")

    lines += ["-" * 70, "DETECTED ADVERSE KEYWORDS"]
    keywords = report.get("keywords", [])
    if keywords:
        for kw in keywords:
            lang_tag = kw.get("language", "EN")
            lines.append(f"- [{lang_tag}] '{kw['keyword']}' (+{kw['points']} pts)")
            lines.append(f"  Context: {kw.get('snippet', '')}")
    else:
        lines.append("No adverse keywords detected.")

    lines += [
        "-" * 70,
        "LLM ANTI-HOMONYM & ADVERSE MEDIA RESOLUTION",
        report.get("explanations", "No LLM rationales available."),
        "=" * 70,
        "END OF REPORT",
        "=" * 70,
    ]

    try:
        with open(filename, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        report["exported_path"] = filename
        logger.info("Report saved: %s", filename)
    except Exception as exc:
        logger.error("Error exporting report: %s", exc)


def main() -> None:
    """Interactive CLI screening interface."""
    print("=" * 60)
    print("        AML / PEP / SANCTIONS SCREENING AGENT — CLI")
    print("=" * 60)
    print("This CLI delegates to the full pipeline.")
    print("For the full UI, run: streamlit run app.py")
    print()

    try:
        name = input("Target Full Name: ").strip()
        if not name:
            print("Error: Target Name is required.")
            sys.exit(1)

        dob         = input("Date of Birth (YYYY-MM-DD, optional): ").strip() or None
        nationality = input("Nationality/Country (optional): ").strip() or None
        context     = input("Job/Company/Context (optional): ").strip() or None
        depth_raw   = input("Search Depth (basic/advanced) [default: basic]: ").strip().lower()
        depth       = depth_raw if depth_raw in ("basic", "advanced") else "basic"

        # Import pipeline from app module (avoids duplicating logic)
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from app import run_profile_audit_pipeline

        selected_profile = {
            "id":              "cli-input",
            "profession":      context or "Unknown",
            "country":         nationality or "Global",
            "context_summary": "CLI-initiated screening.",
        }

        print("\n[+] Running pipeline. Please wait...")
        report = run_profile_audit_pipeline(
            name=name,
            selected_profile=selected_profile,
            dob=dob,
            nationality=nationality,
            depth=depth,
        )

        print("\n" + "=" * 60)
        print("               SCREENING COMPLETED")
        print("=" * 60)
        print(f"Target Name      : {report['name']}")
        print(f"Risk Score       : {report['final_score']} / 100")
        print(f"Risk Level       : {report['risk_level']}")
        print(f"PEP Status       : {'Politically Exposed' if report['pep_status'] else 'Not Listed'}")
        print(f"Sanctions Status : {'MATCH FOUND' if report['sanctions_found'] else 'Not Listed'}")
        if "exported_path" in report:
            print(f"\n[+] Report saved: {report['exported_path']}")
        print("=" * 60)

    except KeyboardInterrupt:
        print("\nExiting.")
        sys.exit(0)


if __name__ == "__main__":
    main()
