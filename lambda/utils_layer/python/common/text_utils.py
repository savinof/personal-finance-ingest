"""
Text utilities for Personal Finance Tracker Lambda functions.
"""

def clean_string(text):
    """
    Clean string by removing extra whitespace.
    
    Args:
        text: String to clean
        
    Returns:
        Cleaned string
    """
    return ' '.join(str(text).split())
