import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from services.search_service import SearchService

if __name__ == "__main__":
    svc = SearchService()
    try:
        results = svc.execute_deep_audit(
            name="Aziz Akhannouch",
            selected_profile={"name": "Aziz Akhannouch", "country": "Morocco"}
        )
        print(f"Deep audit complete. Returned {len(results)} results.")
    except Exception as e:
        import traceback
        traceback.print_exc()
