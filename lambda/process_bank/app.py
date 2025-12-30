import hashlib
import os
from datetime import datetime
import logging
import awswrangler as wr
import re
import boto3

# Import from common layer to test if it works
try:
    from common import logging_utils, s3_utils, hash_utils, bank_utils, date_utils, dynamodb_utils, text_utils
    LAYER_IMPORT_SUCCESS = True
    layer_logger = logging_utils.setup_logger("layer_test")
    layer_logger.info("Successfully imported common utilities from layer")
except ImportError as e:
    LAYER_IMPORT_SUCCESS = False
    print(f"Failed to import from layer: {str(e)}")

# Configure logging
logger = logging.getLogger()
log_level = os.environ.get("LOG_LEVEL", "INFO")
logger.setLevel(getattr(logging, log_level))

def create_optimized_hash(row):
    """
    Create a hash from essential transaction identifiers
    
    Args:
        row: DataFrame row
        
    Returns:
        String hash of the essential fields
    """
    key_fields = [
        str(row['date']),
        str(row['amount']),
        str(row['description'])[:100]  # First 100 chars of description should be enough
    ]
    hash_input = "|".join(key_fields)
    return hashlib.sha256(hash_input.encode('utf-8')).hexdigest()

def clean_string(text):
    """
    Clean string by removing extra whitespace
    
    Args:
        text: String to clean
        
    Returns:
        Cleaned string
    """
    return ' '.join(str(text).split())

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

def extract_source_from_key(key):
    """
    Extract source from S3 key
    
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
    return os.environ.get("SOURCE_NAME", "unknown")

def read_csv_from_s3(bucket, key, source):
    """
    Read CSV file from S3 with source-specific parameters
    
    Args:
        bucket: S3 bucket name
        key: S3 object key
        source: Data source name
        
    Returns:
        DataFrame containing the CSV data
    """
    try:
        logger.info(f"Reading CSV file from s3://{bucket}/{key} for source {source}")

        # Source-specific CSV reading parameters
        if source == "isb":
            df = wr.s3.read_csv(
                path=f"s3://{bucket}/{key}",
                sep=",",
                decimal=".",
                encoding="utf-8"
            )
        elif source == "card":
            df = wr.s3.read_csv(
                path=f"s3://{bucket}/{key}",
                sep=';',
                decimal=',',
                thousands='.',
                encoding='utf-8'
            )
        elif source == "acc":
            # First read without thousands to preserve date format
            df = wr.s3.read_csv(
                path=f"s3://{bucket}/{key}",
                sep=';',
                decimal=',',
                encoding='utf-8'
            )
            
            # Then convert amount column separately to handle thousands separator
            if 'Importo (EUR)' in df.columns:
                df['Importo (EUR)'] = df['Importo (EUR)'].str.replace('.', '').str.replace(',', '.').astype(float)
            
        else:
            raise ValueError(f"Unknown source: {source}")
        
        logger.info(f"Successfully read CSV file with {len(df)} rows")
        return df
    except Exception as e:
        logger.error(f"Failed to read CSV file: {str(e)}")
        raise RuntimeError(f"Failed to read CSV file: {str(e)}")

def process_isb_dataframe(df):
    """
    Process Isibank DataFrame to standardize format
    
    Args:
        df: Input DataFrame
        
    Returns:
        Processed DataFrame
    """
    try:
        logger.info("Processing Isibank DataFrame")
        
        # Combine operation and details into description
        df["description"] = df["Operazione"] + " - " + df["Dettagli"]
        
        # Filter out non-accounted transactions
        df = df[df['Contabilizzazione'] != 'NO']
        logger.info(f"After filtering non-accounted transactions: {len(df)} rows")
        
        # Drop unnecessary columns
        columns_to_drop = [
            "Operazione", "Dettagli", "Conto o carta", "Contabilizzazione",
            "Categoria ", "Valuta"
        ] + [col for col in df.columns if "Unnamed" in col]
        df = df.drop(columns=columns_to_drop, errors="ignore")
        
        # Rename columns and convert date
        df = df.rename(columns={"Data": "date", "Importo": "amount"})
        
        # Ensure date is in correct format (yyyy-mm-dd)
        logger.debug(f"Date format before conversion: {df['date'].iloc[0] if not df.empty else 'No data'}")
        df["date"] = wr.pandas.to_datetime(df["date"]).dt.date
        logger.debug(f"Date format after conversion: {df['date'].iloc[0] if not df.empty else 'No data'}")
        
        # Invert the sign of the amount (make expenses positive and income negative)
        df["amount"] = -df["amount"]
        
        # Sort by date and add hash
        df = df.sort_values('date')
        df["hash"] = df.apply(create_optimized_hash, axis=1)
        
        result_df = df[["date", "description", "amount", "hash"]]
        logger.info(f"DataFrame processed successfully, resulting in {len(result_df)} rows")
        return result_df
    
    except Exception as e:
        logger.error(f"Failed to process Isibank DataFrame: {str(e)}")
        raise RuntimeError(f"Failed to process Isibank DataFrame: {str(e)}")

def process_card_dataframe(df):
    """
    Process Unicredit Card DataFrame to standardize format
    
    Args:
        df: Input DataFrame
        
    Returns:
        Processed DataFrame
    """
    try:
        logger.info("Processing Unicredit Card DataFrame")
        
        # Drop unnecessary columns
        columns_to_drop = [
            "Ora operazione", "Data valuta"
        ] + [col for col in df.columns if "Unnamed" in col]
        df = df.drop(columns=columns_to_drop, errors="ignore")
        
        # Rename columns and convert date
        df = df.rename(columns={"Data Registrazione": "date", 'Descrizione': 'description', "Importo": "amount"})
        
        # Ensure date is in correct format (yyyy-mm-dd)
        logger.debug(f"Date format before conversion: {df['date'].iloc[0] if not df.empty else 'No data'}")
        df['date'] = wr.pandas.to_datetime(df['date'], format='%d/%m/%Y', dayfirst=True).dt.date
        logger.debug(f"Date format after conversion: {df['date'].iloc[0] if not df.empty else 'No data'}")
        
        # Invert the sign of the amount (make expenses positive and income negative)
        df["amount"] = -df["amount"]
        
        # Sort by date and add hash
        df = df.sort_values('date')
        df["hash"] = df.apply(create_optimized_hash, axis=1)
        
        result_df = df[["date", "description", "amount", "hash"]]
        logger.info(f"DataFrame processed successfully, resulting in {len(result_df)} rows")
        return result_df
    
    except Exception as e:
        logger.error(f"Failed to process Unicredit Card DataFrame: {str(e)}")
        raise RuntimeError(f"Failed to process Unicredit Card DataFrame: {str(e)}")

def process_acc_dataframe(df):
    """
    Process Unicredit Account DataFrame to standardize format
    
    Args:
        df: Input DataFrame
        
    Returns:
        Processed DataFrame
    """
    try:
        logger.info("Processing Unicredit Account DataFrame")
        
        # Drop unnecessary columns
        columns_to_drop = [
            "Data valuta"
        ] + [col for col in df.columns if "Unnamed" in col]
        df = df.drop(columns=columns_to_drop, errors="ignore")
        
        # Rename columns and clean data
        df = df.rename(columns={"Data Registrazione": "date", 'Descrizione': 'description', "Importo (EUR)": "amount"})
        df['description'] = df['description'].apply(clean_string)
        
        # Convert date and sort
        logger.debug(f"Date format before conversion: {df['date'].iloc[0] if not df.empty else 'No data'}")
        df['date'] = wr.pandas.to_datetime(df['date'], format='%d.%m.%Y', dayfirst=True).dt.date
        logger.debug(f"Date format after conversion: {df['date'].iloc[0] if not df.empty else 'No data'}")
        
        # Invert the sign of the amount (make expenses positive and income negative)
        df["amount"] = -df["amount"]
        
        df = df.sort_values('date')
        
        # Add hash for deduplication
        df["hash"] = df.apply(create_optimized_hash, axis=1)
        
        result_df = df[["date", "description", "amount", "hash"]]
        logger.info(f"DataFrame processed successfully, resulting in {len(result_df)} rows")
        return result_df
    
    except Exception as e:
        logger.error(f"Failed to process Unicredit Account DataFrame: {str(e)}")
        raise RuntimeError(f"Failed to process Unicredit Account DataFrame: {str(e)}")

def process_dataframe(df, source):
    """
    Process the DataFrame based on source
    
    Args:
        df: Input DataFrame
        source: Data source name
        
    Returns:
        Processed DataFrame
    """
    if source == "isb":
        return process_isb_dataframe(df)
    elif source == "card":
        return process_card_dataframe(df)
    elif source == "acc":
        return process_acc_dataframe(df)
    else:
        raise ValueError(f"Unknown source: {source}")

def read_last_processed_data(source):
    """
    Read the last processed data from DynamoDB
    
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

def validate_date_range(current_df, last_item, buffer_days=5):
    """
    Validate date ranges between current and previous files with stricter rules
    
    Args:
        current_df: Current DataFrame
        last_item: Last processed item from DynamoDB
        buffer_days: Number of days before last processed date to allow
        
    Returns:
        Tuple of (is_valid, message, filtered_df)
    """
    try:
        # Check for empty DataFrame
        if current_df is None or current_df.empty:
            logger.warning("Empty DataFrame provided for validation")
            return False, "Empty file or no valid transactions found", None
            
        if last_item is None:
            return True, "No previous data to compare", current_df
        
        # Get the last transaction date from DynamoDB
        last_transaction_date = last_item["last_transaction_date"].iloc[0]
        last_date = datetime.strptime(last_transaction_date, "%Y-%m-%d").date()
        
        # Calculate cutoff date (last processed date minus buffer)
        from datetime import timedelta
        cutoff_date = last_date - timedelta(days=buffer_days)
        
        # Get current date range
        cur_min, cur_max = current_df["date"].min(), current_df["date"].max()
        
        logger.info(f"Last transaction date: {last_date}")
        logger.info(f"Cutoff date (with {buffer_days} day buffer): {cutoff_date}")
        logger.info(f"Current file date range: {cur_min} to {cur_max}")
        
        # Filter out transactions older than the cutoff date
        too_old_count = len(current_df[current_df["date"] < cutoff_date])
        filtered_df = current_df.copy()
        
        if too_old_count > 0:
            logger.warning(f"Found {too_old_count} transactions older than cutoff date {cutoff_date}")
            # Filter the DataFrame to keep only valid transactions
            filtered_df = current_df[current_df["date"] >= cutoff_date]
            if filtered_df.empty:
                return False, f"All transactions are older than cutoff date {cutoff_date}", None
            
            logger.info(f"Filtered out {too_old_count} old transactions, {len(filtered_df)} remaining")
            # Update min date after filtering
            cur_min = filtered_df["date"].min()
        
        # Case 1: Current file is entirely in the future (good)
        if cur_min > last_date:
            return True, "Current file contains newer transactions", filtered_df
        
        # Case 2: Current file overlaps with previous data (needs deduplication)
        if cur_min <= last_date and cur_max > last_date:
            return True, "Current file overlaps with previous data, will deduplicate", filtered_df
        
        # Case 3: Current file is entirely in the past but within buffer (allowed)
        if cur_max <= last_date and cur_min >= cutoff_date:
            logger.warning("Current file contains only older transactions than previously processed")
            return True, "Current file contains historical transactions within buffer period", filtered_df
        
        return True, "Date validation passed", filtered_df
    
    except Exception as e:
        logger.error(f"Date range validation error: {str(e)}")
        return False, f"Date range validation error: {str(e)}", None
    
    except Exception as e:
        logger.error(f"Date range validation error: {str(e)}")
        return False, f"Date range validation error: {str(e)}"

def filter_new_transactions(df, last_item):
    """
    Filter out already processed transactions using stored hashes
    
    Args:
        df: Current DataFrame
        last_item: Last processed item from DynamoDB
        
    Returns:
        DataFrame with only new transactions
    """
    try:
        # Check for empty DataFrame
        if df is None or df.empty:
            logger.warning("Empty DataFrame provided for filtering")
            return df
            
        if last_item is None:
            logger.info("No previous data to compare, processing all transactions")
            return df
        
        # Check if we have recent hashes stored
        if 'recent_hashes' in last_item.columns and not last_item['recent_hashes'].empty:
            recent_hashes = last_item['recent_hashes'].iloc[0]
            logger.info(f"Found {len(recent_hashes)} recent transaction hashes in DynamoDB")
            
            # Filter out transactions that already exist
            existing_hashes = set(recent_hashes)
            new_df = df[~df['hash'].isin(existing_hashes)]
            logger.info(f"New unique transactions after hash filtering: {len(new_df)}")
            
            return new_df
        
        # Fallback to the old method if no recent hashes are stored
        logger.info("No recent hashes found in DynamoDB, falling back to file comparison")
        last_file_path = last_item["last_processed_file"].iloc[0]
        logger.info(f"Reading last processed file: {last_file_path}")
        
        try:
            last_df = wr.s3.read_csv(
                path=last_file_path,
                sep=",",
                decimal=".",
                encoding="utf-8",
                parse_dates=["date"],
            )
            
            if last_df.empty:
                logger.warning("Previous file exists but is empty")
                return df
                
            last_df["date"] = wr.pandas.to_datetime(last_df["date"]).dt.date
            
            # Filter last_df to only include dates that overlap with current df
            cur_min = df["date"].min()
            last_df = last_df[last_df["date"] >= cur_min]
            logger.info(f"Records remaining after date filter in last_df: {len(last_df)}")
            
            # Filter out transactions that already exist
            existing_hashes = set(last_df['hash'])
            new_df = df[~df['hash'].isin(existing_hashes)]
            logger.info(f"New unique transactions: {len(new_df)}")
            
            return new_df
            
        except Exception as e:
            logger.error(f"Error reading previous file, processing all transactions: {str(e)}")
            return df
    
    except Exception as e:
        logger.error(f"Failed to filter new transactions: {str(e)}")
        raise RuntimeError(f"Failed to filter new transactions: {str(e)}")

def update_processing_status(df, source, s3_path, max_hashes=100):
    """
    Update processing status in DynamoDB with recent transaction hashes
    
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

def save_to_s3(df, output_path):
    """
    Save DataFrame to S3
    
    Args:
        df: DataFrame to save
        output_path: S3 path to save to
        
    Returns:
        None
    """
    try:
        if df is None or df.empty:
            logger.info("No data to save to S3")
            return
        
        # Ensure date is in string format for CSV output
        df_to_save = df.copy()
        df_to_save['date'] = df_to_save['date'].astype(str)
        
        logger.info(f"Saving {len(df_to_save)} rows to {output_path}")
        logger.debug(f"Sample date format in output: {df_to_save['date'].iloc[0] if not df_to_save.empty else 'No data'}")
        
        wr.s3.to_csv(df=df_to_save, path=output_path, index=False)
        logger.info(f"Successfully saved data to {output_path}")
    
    except Exception as e:
        logger.error(f"Failed to save data to S3: {str(e)}")
        raise RuntimeError(f"Failed to save data to S3: {str(e)}")

def lambda_handler(event, context):
    """
    Lambda function handler for processing bank CSV files
    """
    start_time = datetime.now()
    
    try:
        # Extract S3 information
        bucket, key = extract_s3_info(event)
        logger.info(f"Processing file: s3://{bucket}/{key}")
        
        # Determine source from S3 key or environment variable
        source = extract_source_from_key(key)
        logger.info(f"Detected source: {source}")
        
        # Generate output path
        filename = key.split('/')[-1]
        output_path = f"s3://{bucket}/processed/{source}/{filename}"
        
        # Read and process CSV file
        try:
            df = read_csv_from_s3(bucket, key, source)
            
            # Check if the DataFrame is empty
            if df is None or df.empty:
                logger.warning("Empty file or no valid data found")
                return {
                    "status": "warning",
                    "message": "Empty file or no valid data found",
                    "source": source,
                    "file": key
                }
                
            df = process_dataframe(df, source)
        except Exception as e:
            logger.error(f"Failed to read or process CSV file: {str(e)}")
            return {
                "status": "error",
                "message": f"Failed to read or process CSV file: {str(e)}",
                "source": source,
                "file": key
            }
        
        # Check for already processed transactions
        last_item = read_last_processed_data(source)
        
        # Validate date ranges with stricter rules and get filtered DataFrame
        is_valid, validation_message, filtered_df = validate_date_range(df, last_item)
        if not is_valid:
            logger.error(f"Date validation failed: {validation_message}")
            return {
                "status": "error",
                "message": validation_message,
                "source": source,
                "file": key
            }
        
        logger.info(f"Date validation: {validation_message}")
        
        # Use the filtered DataFrame (with old transactions removed)
        df = filtered_df
        
        # Filter out already processed transactions
        df = filter_new_transactions(df, last_item)
        
        # If no new transactions, return early
        if df is None or df.empty:
            logger.info("No new transactions to process")
            return {
                "status": "success",
                "message": "No new transactions to process",
                "source": source,
                "file": key
            }
        
        # Save processed data and update status
        save_to_s3(df, output_path)
        update_processing_status(df, source, output_path)
        
        # Calculate processing duration
        processing_duration = (datetime.now() - start_time).total_seconds()
        
        logger.info(f"Successfully processed {len(df)} transactions in {processing_duration:.2f} seconds")
        
        return {
            "status": "success",
            "message": "Successfully processed CSV file",
            "source": source,
            "file": key,
            "transactions_processed": len(df),
            "columns": df.columns.tolist(),
            "date_range": {
                "min": str(df["date"].min()),
                "max": str(df["date"].max())
            },
            "processing_duration_seconds": processing_duration,
            "layer_import_test": "SUCCESS" if LAYER_IMPORT_SUCCESS else "FAILED"
        }
    
    except ValueError as e:
        logger.error(f"Invalid input: {str(e)}")
        return {
            "status": "error",
            "error_message": str(e),
            "error_type": "InvalidInput",
            "layer_import_test": "SUCCESS" if LAYER_IMPORT_SUCCESS else "FAILED"
        }
    
    except RuntimeError as e:
        logger.error(f"Runtime error: {str(e)}")
        return {
            "status": "error",
            "error_message": str(e),
            "error_type": "RuntimeError",
            "layer_import_test": "SUCCESS" if LAYER_IMPORT_SUCCESS else "FAILED"
        }
    
    except Exception as e:
        logger.error(f"Unexpected error: {str(e)}")
        return {
            "status": "error",
            "error_message": f"Unexpected error: {str(e)}",
            "error_type": "UnexpectedError",
            "layer_import_test": "SUCCESS" if LAYER_IMPORT_SUCCESS else "FAILED"
        }
