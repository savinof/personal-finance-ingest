"""
Date utilities for Personal Finance Tracker Lambda functions.
"""
from datetime import datetime, timedelta, date
from typing import Tuple, Optional, Union, List
import awswrangler as wr
from .logging_utils import setup_logger

# Set up logger
logger = setup_logger(__name__)

def format_date_for_output(date_obj: Union[datetime, date, str]) -> str:
    """
    Format date object as YYYY-MM-DD string.
    
    Args:
        date_obj: Date object or string to format
        
    Returns:
        Formatted date string
    """
    if isinstance(date_obj, str):
        try:
            date_obj = datetime.strptime(date_obj, "%Y-%m-%d").date()
        except ValueError:
            # Try to parse with awswrangler
            date_obj = wr.pandas.to_datetime(date_obj).date()
    
    if isinstance(date_obj, datetime):
        date_obj = date_obj.date()
        
    return date_obj.strftime("%Y-%m-%d")

def parse_date_with_format(date_str: str, format_str: str, dayfirst: bool = True) -> date:
    """
    Parse date string with specified format.
    
    Args:
        date_str: Date string to parse
        format_str: Format string for parsing
        dayfirst: Whether day comes before month in ambiguous cases
        
    Returns:
        Parsed date object
    """
    try:
        if format_str:
            return datetime.strptime(date_str, format_str).date()
        else:
            return wr.pandas.to_datetime(date_str, dayfirst=dayfirst).date()
    except ValueError as e:
        logger.error(f"Failed to parse date '{date_str}' with format '{format_str}': {str(e)}")
        raise ValueError(f"Failed to parse date '{date_str}': {str(e)}")

def validate_date_range(current_dates: List[date], 
                       last_date: Optional[date] = None, 
                       buffer_days: int = 5) -> Tuple[bool, str, List[date]]:
    """
    Validate date ranges between current and previous data.
    
    Args:
        current_dates: List of dates in current data
        last_date: Last processed date from previous data
        buffer_days: Number of days before last processed date to allow
        
    Returns:
        Tuple of (is_valid, message, filtered_dates)
    """
    if not current_dates:
        return False, "No valid dates found", []
        
    if last_date is None:
        return True, "No previous data to compare", current_dates
    
    # Calculate cutoff date (last processed date minus buffer)
    cutoff_date = last_date - timedelta(days=buffer_days)
    
    # Get current date range
    cur_min, cur_max = min(current_dates), max(current_dates)
    
    logger.info(f"Last transaction date: {last_date}")
    logger.info(f"Cutoff date (with {buffer_days} day buffer): {cutoff_date}")
    logger.info(f"Current file date range: {cur_min} to {cur_max}")
    
    # Filter out dates older than the cutoff date
    filtered_dates = [d for d in current_dates if d >= cutoff_date]
    too_old_count = len(current_dates) - len(filtered_dates)
    
    if too_old_count > 0:
        logger.warning(f"Found {too_old_count} transactions older than cutoff date {cutoff_date}")
        
        if not filtered_dates:
            return False, f"All transactions are older than cutoff date {cutoff_date}", []
        
        logger.info(f"Filtered out {too_old_count} old transactions, {len(filtered_dates)} remaining")
        # Update min date after filtering
        cur_min = min(filtered_dates)
    
    # Case 1: Current file is entirely in the future (good)
    if cur_min > last_date:
        return True, "Current file contains newer transactions", filtered_dates
    
    # Case 2: Current file overlaps with previous data (needs deduplication)
    if cur_min <= last_date and cur_max > last_date:
        return True, "Current file overlaps with previous data, will deduplicate", filtered_dates
    
    # Case 3: Current file is entirely in the past but within buffer (allowed)
    if cur_max <= last_date and cur_min >= cutoff_date:
        logger.warning("Current file contains only older transactions than previously processed")
        return True, "Current file contains historical transactions within buffer period", filtered_dates
    
    return True, "Date validation passed", filtered_dates
