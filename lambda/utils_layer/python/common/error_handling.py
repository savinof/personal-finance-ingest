"""
Error handling utilities for Personal Finance Tracker Lambda functions.
"""
import functools
from typing import Callable, Dict, Any
from .logging_utils import setup_logger

# Set up logger
logger = setup_logger(__name__)

def handle_errors(func: Callable) -> Callable:
    """
    Decorator for consistent error handling in Lambda functions.
    
    Args:
        func: Function to decorate
        
    Returns:
        Decorated function with error handling
    """
    @functools.wraps(func)
    def wrapper(*args, **kwargs) -> Dict[str, Any]:
        try:
            return func(*args, **kwargs)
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
    return wrapper
