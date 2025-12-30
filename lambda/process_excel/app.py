import os
import csv
from datetime import datetime
import logging
import awswrangler as wr

# Configure logging
logger = logging.getLogger()
log_level = os.environ.get("LOG_LEVEL", "INFO")
logger.setLevel(getattr(logging, log_level))

def extract_s3_info(event):
    """
    Extract S3 bucket and key information from the event
    """
    try:
        s3_record = event['Records'][0]['s3']
        bucket_name = s3_record['bucket']['name']
        object_key = s3_record['object']['key']
        return bucket_name, object_key
    except (KeyError, IndexError) as e:
        logger.error(f"Failed to extract S3 information: {str(e)}")
        raise ValueError(f"Invalid event structure: {str(e)}")

def convert_excel_to_csv(bucket_name, object_key):
    """
    Convert Excel to CSV using AWS Wrangler
    
    Args:
        bucket_name: S3 bucket name
        object_key: S3 object key for Excel file
        
    Returns:
        DataFrame containing the Excel data
    """
    try:
        logger.info(f"Reading Excel file from s3://{bucket_name}/{object_key}")
        # Read Excel file using AWS Wrangler, skip first 17 rows
        df = wr.s3.read_excel(
            path=f's3://{bucket_name}/{object_key}',
            skiprows=17
        )
        logger.info(f"Successfully read Excel file with {len(df)} rows")
        return df
    except Exception as e:
        logger.error(f"Failed to convert Excel to CSV: {str(e)}")
        raise RuntimeError(f"Failed to convert Excel to CSV: {str(e)}")

def create_csv_path(original_path, filename):
    """
    Convert excel path to csv path maintaining the subject structure
    excel/subject/file.xlsx -> csv/subject/file.csv
    
    Args:
        original_path: Original S3 path
        filename: New filename for CSV
        
    Returns:
        New S3 path for CSV file
    """
    parts = original_path.split('/')
    if len(parts) >= 2:
        return f"csv/{parts[1]}/{filename}"
    return f"csv/unknown/{filename}"

def get_subject_from_path(object_key):
    """
    Extract subject from path like 'excel/subject_name/filename.xlsx'
    
    Args:
        object_key: S3 object key
        
    Returns:
        Subject name extracted from path
    """
    parts = object_key.split('/')
    if len(parts) >= 2:
        return parts[1]
    return 'unknown'

def generate_csv_filename(original_filename):
    """
    Generate a CSV filename from the original Excel filename
    
    Args:
        original_filename: Original Excel filename
        
    Returns:
        New CSV filename with timestamp if needed
    """
    base_name = os.path.splitext(original_filename)[0]
    
    # If filename already has a timestamp, keep it; otherwise add new timestamp
    if not any(char.isdigit() for char in base_name):
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        return f"{base_name}_{timestamp}.csv"
    else:
        return f"{base_name}.csv"

def save_csv_to_s3(df, bucket_name, csv_key):
    """
    Save DataFrame as CSV to S3
    
    Args:
        df: DataFrame to save
        bucket_name: S3 bucket name
        csv_key: S3 object key for CSV file
        
    Returns:
        S3 path where CSV was saved
    """
    try:
        logger.info(f"Saving CSV to s3://{bucket_name}/{csv_key}")
        # Upload CSV to S3 using AWS Wrangler
        result = wr.s3.to_csv(
            df=df,
            path=f's3://{bucket_name}/{csv_key}',
            index=False,
            sep=',',
            quoting=csv.QUOTE_NONNUMERIC
        )
        logger.info(f"Successfully saved CSV to S3")
        return csv_key
    except Exception as e:
        logger.error(f"Failed to save CSV to S3: {str(e)}")
        raise RuntimeError(f"Failed to save CSV to S3: {str(e)}")

def lambda_handler(event, context):
    """
    Lambda function to process Excel files and convert them to CSV
    """
    start_time = datetime.now()
    
    try:
        # Extract S3 information
        bucket_name, object_key = extract_s3_info(event)
        logger.info(f"Processing Excel file: {object_key}")
        
        # Convert Excel to CSV using AWS Wrangler
        df = convert_excel_to_csv(bucket_name, object_key)
        
        # Generate new filename with timestamp
        original_filename = object_key.split('/')[-1]
        new_filename = generate_csv_filename(original_filename)
        
        # Create the new CSV path maintaining the subject structure
        csv_key = create_csv_path(object_key, new_filename)
        
        # Upload CSV to S3
        save_csv_to_s3(df, bucket_name, csv_key)
        
        # Calculate processing duration
        processing_duration = (datetime.now() - start_time).total_seconds()
        
        # Extract subject from path
        subject = get_subject_from_path(object_key)
        
        logger.info(f"Successfully processed Excel file in {processing_duration:.2f} seconds")
        
        # Return success response
        return {
            'status': 'success',
            'source_file': object_key,
            'csv_file': csv_key,
            'subject': subject,
            'row_count': len(df),
            'processing_duration_seconds': processing_duration
        }
        
    except ValueError as e:
        logger.error(f"Invalid input: {str(e)}")
        return {
            'status': 'error',
            'error_message': str(e),
            'error_type': 'InvalidInput'
        }
    
    except RuntimeError as e:
        logger.error(f"Runtime error: {str(e)}")
        return {
            'status': 'error',
            'error_message': str(e),
            'error_type': 'RuntimeError'
        }
    
    except Exception as e:
        logger.error(f"Unexpected error: {str(e)}")
        return {
            'status': 'error',
            'error_message': f"Unexpected error: {str(e)}",
            'error_type': 'UnexpectedError'
        }
