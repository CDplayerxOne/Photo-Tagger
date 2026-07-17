"""
Configuration and environment setup for the photo tagger Lambda function.
Centralizes all environment variables, constants, and configuration logic.
"""
import os

# Only load .env file when running locally (not in Lambda)
if os.environ.get('AWS_LAMBDA_FUNCTION_NAME') is None:
    try:
        from dotenv import load_dotenv
        load_dotenv()  # Loads env vars from .env file
    except ImportError:
        pass  # dotenv not available in Lambda environment

# Known tags for company-specific photo tagging
COMPANY_TAGS = ["centennial", "enbridge", "gm", "hatch", "magna", "studica", "tdsynnex"]

# Testing configuration
TEST_MODE = os.environ.get('TEST_MODE', 'false').lower() == 'true'
TEST_ALBUM_LIMIT = int(os.environ.get('TEST_ALBUM_LIMIT', '5'))

# AWS Configuration
AWS_REGION = os.environ.get('AWS_REGION', 'us-east-2')
DYNAMO_TABLE_NAME = os.environ['DDB_TABLE_NAME']
REKOGNITION_MODEL_ARN = os.environ['REKOGNITION_MODEL_ARN']
REKOGNITION_PROJECT_ARN = os.environ['REKOGNITION_PROJECT_ARN']

# Flickr Configuration
FLICKR_CONFIG = {
    'api_key': os.environ['FLICKR_API_KEY'],
    'api_secret': os.environ['FLICKR_API_SECRET'],
    'oauth_token': os.environ['FLICKR_OAUTH_TOKEN'],
    'oauth_token_secret': os.environ['FLICKR_OAUTH_TOKEN_SECRET'],
    'user_id': os.environ['FLICKR_USER_ID']
}

# Processing Configuration
PROCESSING_CONFIG = {
    'min_confidence': 40,  # Rekognition confidence threshold
    'photos_per_chunk': 400,  # Conservative estimate for 15min timeout
    'per_page': 50,  # Photos per page for pagination
    'max_image_size_mb': 5,  # Maximum image size for download
    'cost_optimized_sizes': ['Medium', 'Large', 'Large 1600'],
    'timeout_thresholds': {
        'page_processing': 30,  # Seconds needed for page processing
        'photo_processing': 15  # Seconds needed per photo
    }
}

# Image filtering configuration
IMAGE_FILTER_CONFIG = {
    'min_dimensions': (300, 300),  # Minimum image dimensions
    'max_dimensions': (2048, 2048),  # Maximum image dimensions
    'skip_words': ['screenshot', 'screen shot', 'test', 'duplicate'],
    'max_existing_tags': 3  # Skip if photo already has this many tags
}
