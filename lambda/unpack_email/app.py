import os
import boto3
import email
from email.policy import default
from datetime import datetime
import re
import logging

# Configure logging
logger = logging.getLogger()
log_level = os.environ.get("LOG_LEVEL", "INFO")
logger.setLevel(getattr(logging, log_level))

def get_file_type(filename):
    """
    Determine the file type and return appropriate path prefix
    """
    lower_filename = filename.lower()
    if lower_filename.endswith('.csv'):
        return 'csv'
    elif lower_filename.endswith(('.xls', '.xlsx')):
        return 'excel'
    return None

def add_timestamp_to_filename(filename):
    """
    Add timestamp to filename while preserving extension
    """
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    name, ext = os.path.splitext(filename)
    # Clean the original filename by removing any existing timestamps
    name = re.sub(r'_\d{8}_\d{6}$', '', name)
    return f"{name}_{timestamp}{ext}"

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

def get_email_content(bucket_name, object_key):
    """
    Get email content from S3
    """
    try:
        s3_client = boto3.client('s3')
        response = s3_client.get_object(Bucket=bucket_name, Key=object_key)
        return response['Body'].read()
    except Exception as e:
        logger.error(f"Failed to get email content: {str(e)}")
        raise RuntimeError(f"Failed to get email content: {str(e)}")

def clean_email_subject(subject):
    """
    Clean email subject to make it suitable for a folder name
    """
    if not subject:
        return 'unknown'
    
    # Keep only alphanumeric characters, spaces, hyphens, and underscores
    cleaned = ''.join(c for c in subject if c.isalnum() or c in (' ', '-', '_')).strip()
    # Replace spaces with underscores and convert to lowercase
    return cleaned.lower().replace(' ', '_')

def upload_to_s3(file_path, bucket_name, s3_key):
    """
    Upload a file to S3
    """
    try:
        s3_client = boto3.client('s3')
        s3_client.upload_file(file_path, bucket_name, s3_key)
        return s3_key
    except Exception as e:
        logger.error(f"Failed to upload file to S3: {str(e)}")
        raise RuntimeError(f"Failed to upload file to S3: {str(e)}")

def process_email_attachments(msg, bucket_name, email_subject):
    """
    Process email attachments and upload them to S3
    """
    temp_dir = '/tmp/email_contents'
    try:
        os.makedirs(temp_dir, exist_ok=True)
    except Exception as e:
        logger.error(f"Failed to create temp directory: {str(e)}")
        raise RuntimeError(f"Failed to create temp directory: {str(e)}")
    
    processed_files = {
        'csv': [],
        'excel': []
    }
    skipped_files = []
    
    try:
        # Process email parts
        for part in msg.walk():
            # Skip multipart containers
            if part.get_content_maintype() == 'multipart':
                continue
            
            filename = part.get_filename()
            if not filename:
                continue
            
            # Determine file type and path
            file_type = get_file_type(filename)
            if not file_type:
                skipped_files.append(filename)
                continue
            
            # Add timestamp to filename
            timestamped_filename = add_timestamp_to_filename(filename)
            file_path = os.path.join(temp_dir, timestamped_filename)
            
            # Save the file content
            with open(file_path, 'wb') as fp:
                fp.write(part.get_payload(decode=True))
            
            # Create S3 key and upload
            s3_prefix = f'{file_type}/{email_subject}'
            s3_key = f"{s3_prefix}/{timestamped_filename}"
            
            upload_to_s3(file_path, bucket_name, s3_key)
            processed_files[file_type].append(s3_key)
            
            # Clean up the temporary file
            os.remove(file_path)
    
    finally:
        # Clean up the temporary directory
        try:
            os.rmdir(temp_dir)
        except OSError:
            logger.warning(f"Could not remove temp directory {temp_dir}, it may not be empty")
    
    return processed_files, skipped_files

def lambda_handler(event, context):
    """
    Lambda function handler for S3 object creation events.
    Unpacks a MIME message and saves CSV and Excel files in different paths.
    """
    start_time = datetime.now()
    
    try:
        # Extract S3 information
        bucket_name, object_key = extract_s3_info(event)
        logger.info(f"Processing new object in bucket {bucket_name}: {object_key}")
        
        # Get the email object from S3
        email_content = get_email_content(bucket_name, object_key)
        
        # Parse the email
        msg = email.message_from_bytes(email_content, policy=default)
        
        # Get email subject and clean it
        email_subject = clean_email_subject(msg.get('subject', 'unknown'))
        
        # Process email attachments
        processed_files, skipped_files = process_email_attachments(msg, bucket_name, email_subject)
        
        # Calculate processing duration
        processing_duration = (datetime.now() - start_time).total_seconds()
        
        # Log the results
        logger.info(f"Processed {len(processed_files['csv'])} CSV files and {len(processed_files['excel'])} Excel files in {processing_duration:.2f} seconds")
        
        # Return a direct object without HTTP-style wrapping
        return {
            'status': 'success',
            'processed_object': object_key,
            'email_subject': email_subject,
            'csv_files': processed_files['csv'],
            'excel_files': processed_files['excel'],
            'skipped_files': skipped_files,
            'files_processed': {
                'csv': len(processed_files['csv']),
                'excel': len(processed_files['excel'])
            },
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
