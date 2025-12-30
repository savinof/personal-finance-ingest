"""
DynamoDB utilities for Personal Finance Tracker Lambda functions.
"""
import os
from datetime import datetime
import awswrangler as wr
from .logging_utils import setup_logger

# Set up logger
logger = setup_logger(__name__)

def read_last_processed_data(source: str):
    """
    Read the last processed data from DynamoDB.
    
    Args:
        source: Data source name
        
    Returns:
        DataFrame with last processed data or None if not found
    """
    try:
        table_name = os.environ["DYNAMODB_TABLE_NAME"]
        logger.info(f"Reading last processed data for source '{source}' from table {table_name}")
        
        last_item = wr.dynamodb.read_items(
            table_name=table_name,
            partition_values=[source],
            consistent=True
        )
        
        if last_item.empty:
            logger.info(f"No previous processing record found for source '{source}'")
            return None
        
        logger.info(f"Found previous processing record: {last_item.to_dict('records')[0]}")
        return last_item
    
    except Exception as e:
        logger.error(f"Failed to read last processed data: {str(e)}")
        raise RuntimeError(f"Failed to read last processed data: {str(e)}")

def update_processing_status(df, source: str, s3_path: str, max_hashes: int = 100) -> None:
    """
    Update processing status in DynamoDB with recent transaction hashes.
    
    Args:
        df: DataFrame with new transactions
        source: Data source name
        s3_path: S3 path where processed data is stored
        max_hashes: Maximum number of hashes to store
        
    Returns:
        None
    """
    try:
        if df is None or df.empty:
            logger.info("No new transactions to update in DynamoDB")
            return
        
        table_name = os.environ["DYNAMODB_TABLE_NAME"]
        
        # Get the most recent transactions (up to max_hashes)
        recent_df = df.sort_values('date', ascending=False).head(max_hashes)
        recent_hashes = recent_df['hash'].tolist()
        
        # Get transaction statistics for logging
        transaction_dates = df["date"].unique()
        date_range_str = f"{min(transaction_dates)} to {max(transaction_dates)}"
        
        # Ensure date is in ISO format string (YYYY-MM-DD) for DynamoDB
        last_transaction_date = str(df["date"].max())
        logger.debug(f"Last transaction date format for DynamoDB: {last_transaction_date}")
        
        item = {
            "source": source,
            "last_processed_file": s3_path,
            "last_processed_timestamp": int(datetime.now().timestamp()),
            "last_transaction_date": last_transaction_date,
            "record_count": len(df),
            'last_hash': df['hash'].iloc[-1],
            'recent_hashes': recent_hashes,  # Store recent transaction hashes
            'hash_update_date': str(datetime.now().date())
        }
        
        logger.info(f"Updating processing status in DynamoDB with {len(recent_hashes)} recent hashes")
        logger.info(f"Transaction date range: {date_range_str}, Total records: {len(df)}")
        wr.dynamodb.put_items(table_name=table_name, items=[item])
        logger.info("Successfully updated processing status in DynamoDB")
    
    except Exception as e:
        logger.error(f"Failed to update processing status: {str(e)}")
        raise RuntimeError(f"Failed to update processing status: {str(e)}")

def get_recent_hashes(last_item):
    """
    Extract recent transaction hashes from DynamoDB item.
    
    Args:
        last_item: DataFrame with last processed item from DynamoDB
        
    Returns:
        List of recent transaction hashes
    """
    if last_item is None or last_item.empty:
        return []
        
    if 'recent_hashes' in last_item.columns and not last_item['recent_hashes'].empty:
        return last_item['recent_hashes'].iloc[0]
        
    return []
