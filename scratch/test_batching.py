import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from services.search_service import SearchService

if __name__ == "__main__":
    svc = SearchService()
    articles = [
        {
            "url": "https://example.com/1",
            "title": "Aziz Akhannouch re-elected",
            "cleaned_content": "Aziz Akhannouch, the current Prime Minister of Morocco, was re-elected. There are no mentions of crimes."
        },
        {
            "url": "https://example.com/2",
            "title": "Donald Trump faces trial",
            "cleaned_content": "Donald Trump faces trials for various things. He is a US politician."
        }
    ]
    
    results = svc.verify_batched_with_llm(
        articles=articles,
        target_name="Aziz Akhannouch",
        target_dob="1961",
        target_nationality="Morocco",
        target_context="Prime Minister"
    )
    
    for r in results:
        print(r)
