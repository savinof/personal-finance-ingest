"""
S3 utilities for Personal Finance Tracker Lambda functions.
"""
import re
from typing import Dict, Tuple, Any, Optional
import awswrangler as wr
from .logging_utils import setup_logger

# Set up logger
logger = setup_logger(__name__)

def extract_s3_info(event: Dict[str, Any]) -> Tuple[str, str]:
    """
    Extract S3 bucket and key information from the event.
    
    Args:
        event: Lambda event containing S3 information
        
    Returns:
        Tuple of (bucket_name, object_key)
    """
    try:
        record = event["Records"][0]
        bucket = record["s3"]["bucket"]["name"]
        key = record["s3"]["object"]["key"]
        return bucket, key
    except (KeyError, IndexError) as e:
        logger.error(f"Failed to extract S3 information: {str(e)}")
        raise ValueError(f"Invalid event structure: {str(e)}")

def extract_source_from_key(key: str) -> str:
    """
    Extract source from S3 key.
    
    Args:
        key: S3 object key
        
    Returns:
        Source name (isb, card, acc)
    """
    # Extract source from path like csv/isb/file.csv or csv/card/file.csv
    match = re.search(r'csv/([^/]+)', key)
    if match:
        return match.group(1)
    
    # Fallback to environment variable or default
    import os
    return os.environ.get("SOURCE_NAME", "unknown")

def read_csv_from_s3(bucket: str, key: str, 
                    sep: str = ",", 
                    decimal: str = ".", 
                    thousands: Optional[str] = None,
                    encoding: str = "utf-8",
                    parse_dates: Optional[list] = None):
    """
    Read CSV file from S3 with specified parameters.
    
    Args:
        bucket: S3 bucket name
        key: S3 object key
        sep: Column separator
        decimal: Decimal separator
        thousands: Thousands separator
        encoding: File encoding
        parse_dates: List of columns to parse as dates
        
    Returns:
        DataFrame containing the CSV data
    """
    try:
        logger.info(f"Reading CSV file from s3://{bucket}/{key}")
        
        # Build parameters dictionary
        params = {
            "path": f"s3://{bucket}/{key}",
            "sep": sep,
            "decimal": decimal,
            "encoding": encoding
        }
        
        # Add optional parameters if provided
        if thousands is not None:
            params["thousands"] = thousands
            
        if parse_dates is not None:
            params["parse_dates"] = parse_dates
        
        # Read CSV with parameters
        df = wr.s3.read_csv(**params)
        
        logger.info(f"Successfully read CSV file with {len(df)} rows")
        return df
    except Exception as e:
        logger.error(f"Failed to read CSV file: {str(e)}")
        raise RuntimeError(f"Failed to read CSV file: {str(e)}")

def save_to_s3(df, bucket: str, key: str, index: bool = False) -> str:
    """
    Save DataFrame to S3 as CSV.
    
    Args:
        df: DataFrame to save
        bucket: S3 bucket name
        key: S3 object key
        index: Whether to include index in output
        
    Returns:
        S3 path where file was saved
    """
    try:
        if df is None or df.empty:
            logger.info("No data to save to S3")
            return f"s3://{bucket}/{key}"
        
        output_path = f"s3://{bucket}/{key}"
        logger.info(f"Saving {len(df)} rows to {output_path}")
        
        # Save DataFrame to S3
        wr.s3.to_csv(df=df, path=output_path, index=index)
        logger.info(f"Successfully saved data to {output_path}")
        
        return output_path
    except Exception as e:
        logger.error(f"Failed to save data to S3: {str(e)}")
        raise RuntimeError(f"Failed to save data to S3: {str(e)}")
