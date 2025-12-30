import json
import awswrangler as wr
import logging
import os
from datetime import datetime

# Configure logging
logger = logging.getLogger()
log_level = os.environ.get("LOG_LEVEL", "INFO")
logger.setLevel(getattr(logging, log_level))

def extract_s3_info(event):
    """
    Extract S3 bucket and key information from the event
    
    Args:
        event: Lambda event
        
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

def read_csv_from_s3(bucket, key):
    """
    Read CSV file from S3
    
    Args:
        bucket: S3 bucket name
        key: S3 object key
        
    Returns:
        DataFrame containing the CSV data
    """
    try:
        logger.info(f"Reading CSV file from s3://{bucket}/{key}")
        df = wr.s3.read_csv(
            path=f"s3://{bucket}/{key}",
            sep=",",
            decimal=".",
            encoding="utf-8",
            parse_dates=["date"],
        )
        logger.info(f"Successfully read CSV file with {len(df)} rows")
        return df
    except Exception as e:
        logger.error(f"Failed to read CSV file: {str(e)}")
        raise RuntimeError(f"Failed to read CSV file: {str(e)}")

def prepare_data_for_sheets(df, source):
    """
    Prepare data for Google Sheets by adding formatting and metadata
    
    Args:
        df: Input DataFrame
        source: Source name extracted from the file path
        
    Returns:
        DataFrame prepared for Google Sheets
    """
    try:
        logger.info(f"Preparing data for Google Sheets from source: {source}")
        
        # Create a copy of the DataFrame to avoid modifying the original
        df_sheets = df.copy()
        
        # Format date as string in YYYY-MM-DD format for Google Sheets
        # Store it in the 'date' column (replacing the datetime object)
        df_sheets['date'] = df_sheets['date'].dt.strftime('%Y-%m-%d')
        
        # Add source and processing timestamp
        df_sheets['source'] = source
        df_sheets['processed_at'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        
        logger.info(f"Added formatting and metadata columns")
        return df_sheets
    except Exception as e:
        logger.error(f"Failed to prepare data for sheets: {str(e)}")
        raise RuntimeError(f"Failed to prepare data for sheets: {str(e)}")

def write_consolidated_files(df, bucket, source):
    """
    Write consolidated CSV files optimized for Google Sheets import
    
    Args:
        df: DataFrame to write
        bucket: S3 bucket name
        source: Source name for the file
        
    Returns:
        Dictionary with paths to the written files
    """
    try:
        # Sort by date for better readability
        df_sorted = df.sort_values(by='date')
        
        # Create a filename with timestamp for uniqueness
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        history_key = f"history/{source}/{source}_transactions_{timestamp}.csv"
        
        # Latest file path
        latest_key = f"sheets/latest_{source}_transactions.csv"
        
        # Select and reorder columns for Google Sheets
        columns_order = ['date', 'description', 'amount', 'category', 'source', 'processed_at']
        available_columns = [col for col in columns_order if col in df_sorted.columns]
        
        # Add any remaining columns that weren't in our preferred order
        remaining_columns = [col for col in df_sorted.columns if col not in columns_order]
        final_columns = available_columns + remaining_columns
        
        # Write the historical file
        logger.info(f"Writing historical file to s3://{bucket}/{history_key}")
        wr.s3.to_csv(
            df=df_sorted[final_columns],
            path=f"s3://{bucket}/{history_key}",
            index=False
        )
        
        # Write the latest file
        logger.info(f"Writing latest file to s3://{bucket}/{latest_key}")
        wr.s3.to_csv(
            df=df_sorted[final_columns],
            path=f"s3://{bucket}/{latest_key}",
            index=False
        )
        
        logger.info(f"Successfully wrote consolidated files for Google Sheets")
        return {
            "history_file": history_key,
            "latest_file": latest_key
        }
    except Exception as e:
        logger.error(f"Failed to write consolidated files: {str(e)}")
        raise RuntimeError(f"Failed to write consolidated files: {str(e)}")

def lambda_handler(event, context):
    """
    Lambda function that processes standardized transaction data and 
    creates consolidated files for easy import into Google Sheets
    """
    start_time = datetime.now()
    
    try:
        # Extract S3 information
        bucket, key = extract_s3_info(event)
        logger.info(f"Processing file: s3://{bucket}/{key}")
        
        # Extract source from key (assuming format like "processed/source-name/filename.csv")
        source = key.split('/')[1]
        
        # Read CSV file
        df = read_csv_from_s3(bucket, key)
        
        # Prepare data for Google Sheets
        df_sheets = prepare_data_for_sheets(df, source)
        
        # Write consolidated files (for Google Sheets)
        file_info = write_consolidated_files(df_sheets, bucket, source)
        
        # Calculate processing duration
        processing_duration = (datetime.now() - start_time).total_seconds()
        
        logger.info(f"Successfully processed {len(df)} transactions in {processing_duration:.2f} seconds")
        
        return {
            "status": "success",
            "message": "Successfully processed transactions for Google Sheets",
            "source": source,
            "input_file": key,
            "transactions_processed": len(df),
            "output_files": {
                "history_file": f"s3://{bucket}/{file_info['history_file']}",
                "latest_file": f"s3://{bucket}/{file_info['latest_file']}"
            },
            "processing_duration_seconds": processing_duration
        }
    
    except ValueError as e:
        logger.error(f"Invalid input: {str(e)}")
        return {
            "status": "error",
            "error_message": str(e),
            "error_type": "InvalidInput"
        }
    
    except RuntimeError as e:
        logger.error(f"Runtime error: {str(e)}")
        return {
            "status": "error",
            "error_message": str(e),
            "error_type": "RuntimeError"
        }
    
    except Exception as e:
        logger.error(f"Unexpected error: {str(e)}", exc_info=True)
        return {
            "status": "error",
            "error_message": f"Unexpected error: {str(e)}",
            "error_type": "UnexpectedError"
        }
