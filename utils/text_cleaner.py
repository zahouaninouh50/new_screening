# -*- coding: utf-8 -*-
"""
AML/PEP/Sanctions Web Agent - Text Cleaner Utility
Author: Expert Senior Software Engineer & AML/Compliance Architect
"""

import re
from bs4 import BeautifulSoup

# Hand-crafted list of standard English stopwords to avoid external package download dependencies.
STOPWORDS = {
    "a", "about", "above", "after", "again", "against", "all", "am", "an", "and", "any", "are", "aren't",
    "as", "at", "be", "because", "been", "before", "being", "below", "between", "both", "but", "by",
    "can", "can't", "cannot", "could", "couldn't", "did", "didn't", "do", "does", "doesn't", "doing",
    "don't", "down", "during", "each", "few", "for", "from", "further", "had", "hadn't", "has", "hasn't",
    "have", "haven't", "having", "he", "he'd", "he'll", "he's", "her", "here", "here's", "hers", "herself",
    "him", "himself", "his", "how", "how's", "i", "i'd", "i'll", "i'm", "i've", "if", "in", "into", "is",
    "isn't", "it", "it's", "its", "itself", "let's", "me", "more", "most", "mustn't", "my", "myself", "no",
    "nor", "not", "of", "off", "on", "once", "only", "or", "other", "ought", "our", "ours", "ourselves",
    "out", "over", "own", "same", "shan't", "she", "she'd", "she'll", "she's", "should", "shouldn't", "so",
    "some", "such", "than", "that", "that's", "the", "their", "theirs", "them", "themselves", "then", "there",
    "there's", "these", "they", "they'd", "they'll", "they're", "they've", "this", "those", "through", "to",
    "too", "under", "until", "up", "very", "was", "wasn't", "we", "we'd", "we'll", "we're", "we've", "were",
    "weren't", "what", "what's", "when", "when's", "where", "where's", "which", "while", "who", "who's",
    "whom", "why", "why's", "with", "won't", "would", "wouldn't", "you", "you'd", "you'll", "you're", "you've",
    "your", "yours", "yourself", "yourselves"
}

def clean_html(raw_html: str) -> str:
    """
    Remove HTML tags, script, and style blocks using BeautifulSoup.
    
    Args:
        raw_html (str): The raw HTML string.
        
    Returns:
        str: Raw cleaned text.
    """
    if not raw_html:
        return ""
    try:
        soup = BeautifulSoup(raw_html, "html.parser")
        # Remove script and style elements
        for element in soup(["script", "style", "header", "footer", "nav", "iframe"]):
            element.decompose()
        # Get text
        text = soup.get_text(separator=" ")
        return text
    except Exception:
        # Fallback to regex if BeautifulSoup fails
        clean_re = re.compile('<.*?>')
        return re.sub(clean_re, ' ', raw_html)

def remove_special_characters(text: str) -> str:
    """
    Remove special characters and digits that add noise, keeping letters, numbers, and basic punctuation.
    
    Args:
        text (str): Input text.
        
    Returns:
        str: Text with noise characters removed.
    """
    if not text:
        return ""
    # Standardize whitespace and replace special symbols
    text = re.sub(r'\s+', ' ', text)
    # Retain alphanumeric characters, spaces, and basic sentence-boundary punctuation
    text = re.sub(r'[^a-zA-Z0-9\s\.,\-\'\"]', '', text)
    return text.strip()

def remove_noise_and_stopwords(text: str) -> str:
    """
    Normalize text, tokenize, remove stopwords, and reconstruct cleaned string.
    
    Args:
        text (str): Input text.
        
    Returns:
        str: Text without stopwords.
    """
    if not text:
        return ""
    # Lowercase and split into words
    words = text.lower().split()
    # Filter stopwords and remove punctuation attached to words for comparison
    cleaned_words = []
    for word in words:
        clean_word = re.sub(r'[^a-z0-9]', '', word)
        if clean_word and clean_word not in STOPWORDS:
            cleaned_words.append(word)
            
    return " ".join(cleaned_words)

def clean_text_pipeline(raw_content: str) -> str:
    """
    Execute full text cleaning pipeline: HTML clean -> Special characters clean -> Stopwords clean.
    
    Args:
        raw_content (str): The raw HTML or uncleaned text content.
        
    Returns:
        str: Highly sanitized text.
    """
    html_cleaned = clean_html(raw_content)
    spec_cleaned = remove_special_characters(html_cleaned)
    final_cleaned = remove_noise_and_stopwords(spec_cleaned)
    # Final normalization of spaces
    return re.sub(r'\s+', ' ', final_cleaned).strip()
