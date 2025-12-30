"""
Hash utilities for Personal Finance Tracker Lambda functions.
"""
import hashlib
from typing import Dict, Any

def create_optimized_hash(row: Dict[str, Any]) -> str:
    """
    Create a hash from essential transaction identifiers.
    
    Args:
        row: DataFrame row or dictionary with transaction data
        
    Returns:
        String hash of the essential fields
    """
    key_fields = [
        str(row.get('date', '')),
        str(row.get('amount', '')),
        str(row.get('description', ''))[:100]  # First 100 chars of description should be enough
    ]
    hash_input = "|".join(key_fields)
    return hashlib.sha256(hash_input.encode('utf-8')).hexdigest()

def filter_by_hashes(df, existing_hashes):
    """
    Filter DataFrame to remove rows with hashes in the existing_hashes set.
    
    Args:
        df: DataFrame to filter
        existing_hashes: Set of hashes to exclude
        
    Returns:
        Filtered DataFrame
    """
    if df is None or df.empty:
        return df
        
    if not existing_hashes:
        return df
        
    # Filter out transactions that already exist
    new_df = df[~df['hash'].isin(existing_hashes)]
    return new_df
