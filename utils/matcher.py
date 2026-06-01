# -*- coding: utf-8 -*-
"""
AML/PEP/Sanctions Web Agent - Name Matcher Utility
Author: Expert Senior Software Engineer & AML/Compliance Architect
"""

def jaro_similarity(s1: str, s2: str) -> float:
    """
    Calculate the Jaro similarity between two strings.
    """
    s1 = s1.strip().lower()
    s2 = s2.strip().lower()
    
    if s1 == s2:
        return 1.0

    len1, len2 = len(s1), len(s2)
    if len1 == 0 or len2 == 0:
        return 0.0

    match_bound = max(0, (max(len1, len2) // 2) - 1)
    
    s1_matches = [False] * len1
    s2_matches = [False] * len2
    
    matches = 0
    transpositions = 0

    for i in range(len1):
        start = max(0, i - match_bound)
        end = min(len2, i + match_bound + 1)
        for j in range(start, end):
            if not s2_matches[j] and s1[i] == s2[j]:
                s1_matches[i] = True
                s2_matches[j] = True
                matches += 1
                break

    if matches == 0:
        return 0.0

    k = 0
    for i in range(len1):
        if s1_matches[i]:
            while not s2_matches[k]:
                k += 1
            if s1[i] != s2[k]:
                transpositions += 1
            k += 1

    transpositions //= 2
    
    return (matches / len1 + matches / len2 + (matches - transpositions) / matches) / 3.0

def jaro_winkler_similarity(s1: str, s2: str, scaling: float = 0.1) -> float:
    """
    Calculate Jaro-Winkler similarity between two strings.
    """
    jaro_sim = jaro_similarity(s1, s2)
    
    # Calculate common prefix length (up to 4 characters)
    s1 = s1.strip().lower()
    s2 = s2.strip().lower()
    prefix_len = 0
    for c1, c2 in zip(s1[:4], s2[:4]):
        if c1 == c2:
            prefix_len += 1
        else:
            break
            
    return jaro_sim + (prefix_len * scaling * (1.0 - jaro_sim))

def token_sort_similarity(s1: str, s2: str) -> float:
    """
    Clean and sort tokens in the names to resolve out-of-order strings.
    e.g., 'Putin Vladimir' vs 'Vladimir Putin' -> 1.0
    """
    def tokenize_and_sort(s: str):
        import re
        tokens = re.sub(r'[^a-z0-9\s]', '', s.lower()).split()
        tokens.sort()
        return " ".join(tokens)

    sorted_s1 = tokenize_and_sort(s1)
    sorted_s2 = tokenize_and_sort(s2)
    
    return jaro_winkler_similarity(sorted_s1, sorted_s2)

def calculate_name_similarity(name1: str, name2: str) -> float:
    """
    Calculates composite name similarity using Winkler and Token-Sort scoring.
    
    Args:
        name1 (str): First name.
        name2 (str): Second name.
        
    Returns:
        float: Composite match score (0.0 to 1.0).
    """
    if not name1 or not name2:
        return 0.0
        
    jw = jaro_winkler_similarity(name1, name2)
    ts = token_sort_similarity(name1, name2)
    
    # Take the maximum of standard Jaro-Winkler and Token Sorted similarity
    return max(jw, ts)
