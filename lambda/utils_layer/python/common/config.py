"""
Configuration utilities for Personal Finance Tracker Lambda functions.
"""
from typing import Dict, Any
import os

def get_config() -> Dict[str, Any]:
    """
    Get configuration for the application.
    
    Returns:
        Dictionary containing configuration values
    """
    return {
        "csv_formats": {
            "isb": {"sep": ",", "decimal": ".", "encoding": "utf-8"},
            "card": {"sep": ";", "decimal": ",", "thousands": ".", "encoding": "utf-8"},
            "acc": {"sep": ";", "decimal": ",", "encoding": "utf-8"}
        },
        "date_formats": {
            "isb": None,  # Uses pandas default
            "card": "%d/%m/%Y",
            "acc": "%d.%m.%Y"
        },
        "column_mappings": {
            "isb": {
                "Data": "date",
                "Importo": "amount"
            },
            "card": {
                "Data Registrazione": "date",
                "Descrizione": "description",
                "Importo": "amount"
            },
            "acc": {
                "Data Registrazione": "date",
                "Descrizione": "description",
                "Importo (EUR)": "amount"
            }
        },
        "buffer_days": int(os.environ.get("BUFFER_DAYS", "5")),
        "max_hashes": int(os.environ.get("MAX_HASHES", "100"))
    }

def get_source_config(source: str) -> Dict[str, Any]:
    """
    Get configuration for a specific source.
    
    Args:
        source: Source name (isb, card, acc)
        
    Returns:
        Dictionary containing source-specific configuration
    """
    config = get_config()
    
    return {
        "csv_format": config["csv_formats"].get(source, {}),
        "date_format": config["date_formats"].get(source),
        "column_mapping": config["column_mappings"].get(source, {}),
        "buffer_days": config["buffer_days"],
        "max_hashes": config["max_hashes"]
    }
