"""
Bank-specific utilities for Personal Finance Tracker Lambda functions.
"""
import awswrangler as wr
from .logging_utils import setup_logger
from .text_utils import clean_string
from .hash_utils import create_optimized_hash
from .config import get_source_config

# Set up logger
logger = setup_logger(__name__)

def standardize_dataframe(df, source: str):
    """
    Standardize DataFrame based on source configuration.
    
    Args:
        df: Input DataFrame
        source: Source name (isb, card, acc)
        
    Returns:
        Standardized DataFrame
    """
    try:
        logger.info(f"Standardizing {source} DataFrame")
        
        # Get source-specific configuration
        config = get_source_config(source)
        
        # Apply source-specific preprocessing
        df = preprocess_dataframe(df, source)
        
        # Rename columns based on configuration
        column_mapping = config["column_mapping"]
        df = df.rename(columns=column_mapping)
        
        # Convert date based on source format
        date_format = config["date_format"]
        if date_format:
            logger.debug(f"Date format before conversion: {df['date'].iloc[0] if not df.empty else 'No data'}")
            df['date'] = wr.pandas.to_datetime(df['date'], format=date_format, dayfirst=True).dt.date
            logger.debug(f"Date format after conversion: {df['date'].iloc[0] if not df.empty else 'No data'}")
        else:
            # Default date conversion
            df["date"] = wr.pandas.to_datetime(df["date"]).dt.date
        
        # Clean description if it exists
        if 'description' in df.columns:
            df['description'] = df['description'].apply(clean_string)
        
        # Invert the sign of the amount (make expenses positive and income negative)
        df["amount"] = -df["amount"]
        
        # Sort by date and add hash
        df = df.sort_values('date')
        df["hash"] = df.apply(create_optimized_hash, axis=1)
        
        # Select standard columns
        standard_columns = ["date", "description", "amount", "hash"]
        available_columns = [col for col in standard_columns if col in df.columns]
        
        result_df = df[available_columns]
        logger.info(f"DataFrame standardized successfully, resulting in {len(result_df)} rows")
        return result_df
    
    except Exception as e:
        logger.error(f"Failed to standardize {source} DataFrame: {str(e)}")
        raise RuntimeError(f"Failed to standardize {source} DataFrame: {str(e)}")

def preprocess_dataframe(df, source: str):
    """
    Apply source-specific preprocessing to DataFrame.
    
    Args:
        df: Input DataFrame
        source: Source name (isb, card, acc)
        
    Returns:
        Preprocessed DataFrame
    """
    if source == "isb":
        return preprocess_isb_dataframe(df)
    elif source == "card":
        return preprocess_card_dataframe(df)
    elif source == "acc":
        return preprocess_acc_dataframe(df)
    else:
        return df

def preprocess_isb_dataframe(df):
    """
    Preprocess Isibank DataFrame.
    
    Args:
        df: Input DataFrame
        
    Returns:
        Preprocessed DataFrame
    """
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
    
    return df

def preprocess_card_dataframe(df):
    """
    Preprocess Unicredit Card DataFrame.
    
    Args:
        df: Input DataFrame
        
    Returns:
        Preprocessed DataFrame
    """
    # Drop unnecessary columns
    columns_to_drop = [
        "Ora operazione", "Data valuta"
    ] + [col for col in df.columns if "Unnamed" in col]
    df = df.drop(columns=columns_to_drop, errors="ignore")
    
    return df

def preprocess_acc_dataframe(df):
    """
    Preprocess Unicredit Account DataFrame.
    
    Args:
        df: Input DataFrame
        
    Returns:
        Preprocessed DataFrame
    """
    # Drop unnecessary columns
    columns_to_drop = [
        "Data valuta"
    ] + [col for col in df.columns if "Unnamed" in col]
    df = df.drop(columns=columns_to_drop, errors="ignore")
    
    return df
