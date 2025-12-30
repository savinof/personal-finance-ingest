"""
Logging utilities for Personal Finance Tracker Lambda functions.
"""
import os
import logging
from typing import Optional

def setup_logger(name: Optional[str] = None) -> logging.Logger:
    """
    Set up and configure a logger with consistent formatting.
    
    Args:
        name: Optional name for the logger. If None, the root logger is used.
        
    Returns:
        Configured logger instance
    """
    logger = logging.getLogger(name)
    log_level = os.environ.get("LOG_LEVEL", "INFO")
    logger.setLevel(getattr(logging, log_level))
    
    # Add consistent formatting if no handlers exist
    if not logger.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    
    return logger
