import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from services.search_service import SearchService

if __name__ == "__main__":
    svc = SearchService()
    try:
        query_map = svc.generate_multilingual_queries(
            name="Aziz Akhannouch",
            profession="",
            country="Morocco",
            context_summary="",
            dob="",
            aliases=[]
        )
        print("Query map:", query_map)
    except Exception as e:
        import traceback
        traceback.print_exc()
