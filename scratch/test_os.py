import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from services.pep_service import PEPService

if __name__ == "__main__":
    svc = PEPService()
    try:
        health = svc.health_check()
        print("Health check:", health)
        
        result, source = svc.screen_individual_with_fallback("Aziz Akhannouch")
        print("Screen individual source:", source)
        print("Match count:", len(result.get('matches', [])))
        if source != "API":
            print("Why did it fall back?")
    except Exception as e:
        print(f"Exception: {e}")
