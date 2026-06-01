# -*- coding: utf-8 -*-
"""
AML/PEP/Sanctions Web Agent - Keyword Detector Utility
Author: Expert Senior Software Engineer & AML/Compliance Architect
"""

import re

# Comprehensive AML/Financial Crime Dictionary with Risk Weights
AML_KEYWORDS = {
    "money laundering": 10,
    "laundering": 8,
    "fraud": 8,
    "fraudulent": 8,
    "corruption": 10,
    "corrupt": 8,
    "bribery": 8,
    "bribe": 6,
    "embezzlement": 10,
    "embezzled": 9,
    "tax evasion": 9,
    "smuggling": 8,
    "cartel": 9,
    "terrorist": 10,
    "terrorism": 10,
    "terror financing": 10,
    "sanctions": 10,
    "sanctioned": 10,
    "prosecuted": 7,
    "prosecution": 7,
    "indicted": 8,
    "indictment": 8,
    "arrested": 8,
    "convicted": 9,
    "conviction": 9,
    "guilty": 7,
    "extradition": 8,
    "extradited": 8,
    "investigation": 5,
    "regulatory fine": 8,
    "shell company": 7,
    "offshore account": 6,
    "kickback": 7,
    "racketeering": 9,
    "conspiracy": 6,
    "insider trading": 8,
    "ponzi": 9,
    "scam": 6,
    "extortion": 8,
    "blackmail": 7,
    "adverse media": 5
}

def detect_keywords(text: str, context_window: int = 100) -> dict:
    """
    Search for AML keywords inside a text, calculate risk points, and extract surrounding context snippets.
    
    Args:
        text (str): Cleaned or raw text.
        context_window (int): Number of characters around the keyword to extract as context.
        
    Returns:
        dict: A dictionary containing:
            - "detected": List of dictionaries with {"keyword": str, "points": int, "occurrences": int, "snippets": List[str]}
            - "total_points": Sum of points for all keywords (uncapped)
            - "capped_points": Capped points (max 40)
    """
    if not text:
        return {"detected": [], "total_points": 0, "capped_points": 0}
        
    normalized_text = text.lower()
    detected_items = []
    total_points = 0
    
    for keyword, points in AML_KEYWORDS.items():
        # Compile a regex to match the keyword as a whole phrase or word boundary
        pattern = re.compile(r'\b' + re.escape(keyword) + r'\b')
        matches = list(pattern.finditer(normalized_text))
        
        if matches:
            occurrences = len(matches)
            # Add up points: we add points per unique keyword, and a small scaling for multiple occurrences
            keyword_score = points + min(5, occurrences - 1)  # Scale slightly for multiple hits
            total_points += keyword_score
            
            # Extract snippets
            snippets = []
            for match in matches[:3]:  # Capture at most 3 snippets to save space and context length
                start = max(0, match.start() - context_window)
                end = min(len(text), match.end() + context_window)
                snippet = text[start:end].strip()
                # Clean up snippet spacing and add ellipsis
                snippet_fmt = ("..." if start > 0 else "") + snippet + ("..." if end < len(text) else "")
                snippets.append(snippet_fmt)
                
            detected_items.append({
                "keyword": keyword,
                "points": points,
                "occurrences": occurrences,
                "total_keyword_score": keyword_score,
                "snippets": snippets
            })
            
    # Cap keyword-related score contribution at 40 points in compliance with the scoring specification
    capped_points = min(40, total_points)
    
    return {
        "detected": detected_items,
        "total_points": total_points,
        "capped_points": capped_points
    }
