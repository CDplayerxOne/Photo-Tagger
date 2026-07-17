"""
AWS Lambda function for automated photo tagging using Flickr API and Amazon Rekognition.
This is the main entry point that orchestrates all photo tagging operations.

Supports multiple modes:
- Single album processing (from Step Functions)
- Album discovery (batch and non-batch modes)
- Rekognition model management
- Default batch processing
"""
import time
from flickr_client import FlickrClient
from rekognition_service import RekognitionService
from image_processor import ImageProcessor
from album_processor import AlbumProcessor

def lambda_handler(event, context):
    """Main Lambda handler - orchestrates photo tagging operations"""
    start_time = time.time()
    
    # Initialize services
    flickr_client = FlickrClient()
    rekognition_service = RekognitionService()
    image_processor = ImageProcessor(flickr_client)
    album_processor = AlbumProcessor(flickr_client, image_processor, rekognition_service)
    
    try:
        print(f"Lambda starting - Remaining time: {context.get_remaining_time_in_millis() / 1000:.1f}s")
        
        # Single album processing mode (called from Step Functions)
        if 'album_id' in event and 'album_title' in event:
            return handle_single_album_processing(event, context, album_processor, start_time)
        
        # Album discovery mode (with optional batch processing)
        elif 'action' in event and event['action'] == 'discover':
            return handle_album_discovery(event, album_processor)
        
        # Rekognition model management modes
        elif 'action' in event and event['action'] == 'start_model':
            print("🚀 Starting Rekognition model...")
            return rekognition_service.start_model()
            
        elif 'action' in event and event['action'] == 'stop_model':
            print("🛑 Stopping Rekognition model...")
            return rekognition_service.stop_model()
            
        elif 'action' in event and event['action'] == 'check_model_status':
            print("🔍 Checking Rekognition model status...")
            return rekognition_service.check_model_status()
        
        else:
            # Default mode: Run batch processing with model status check
            return handle_default_mode(event, context, rekognition_service)
        
    except Exception as e:
        elapsed = time.time() - start_time
        print(f"❌ Error after {elapsed:.1f}s: {str(e)}")
        return {
            'statusCode': 500,
            'body': {
                'error': str(e),
                'processing_time': elapsed,
                'albums_processed': 0,
                'photos_processed': 0
            }
        }

def handle_single_album_processing(event, context, album_processor, start_time):
    """Handle single album processing mode (called from Step Functions)"""
    album_id = event['album_id']
    album_title = event['album_title']
    start_page = event.get('start_page', 1)
    max_pages = event.get('max_pages', None)
    
    print(f"🎯 Processing album: '{album_title}' ({album_id})")
    if start_page > 1:
        print(f"📄 Starting from page {start_page} (chunked processing)")
    
    # Check if already processed (safety check) - but allow chunked processing
    if album_processor.is_album_processed(album_id) and start_page == 1:
        print(f"⏭️  Album already processed, skipping")
        return {
            'statusCode': 200,
            'body': {
                'album_id': album_id,
                'album_title': album_title,
                'status': 'already_processed',
                'photos_processed': 0
            }
        }
    
    photos_processed = album_processor.process_album_with_batching(
        album_id, album_title, context, start_page, max_pages
    )
    
    elapsed = time.time() - start_time
    print(f"🎉 Album '{album_title}' completed in {elapsed:.1f}s")
    
    # Calculate pages processed (photos_processed represents total photos, not pages)
    pages_processed = max_pages if max_pages else "all"
    
    return {
        'statusCode': 200,
        'body': {
            'album_id': album_id,
            'album_title': album_title,
            'photos_processed': photos_processed,
            'processing_time': elapsed,
            'status': 'completed',
            'start_page': start_page,
            'pages_processed': pages_processed
        }
    }

def handle_album_discovery(event, album_processor):
    """Handle album discovery mode (with optional batch processing)"""
    batch_mode = event.get('batch_mode', False)
    batch_size = event.get('batch_size', 10)
    
    unprocessed_albums = album_processor.discover_albums(batch_mode, batch_size)
    
    return {
        'statusCode': 200,
        'unprocessed_albums': unprocessed_albums
    }

def handle_default_mode(event, context, rekognition_service):
    """Handle default mode with model status check and batch processing"""
    print("🔄 No specific action provided - running default batch processing")
    print("💡 Available actions:")
    print("   • discover: Find unprocessed albums (add batch_mode=true for processing)")
    print("   • start_model: Start Rekognition model")
    print("   • stop_model: Stop Rekognition model") 
    print("   • check_model_status: Check model status")
    print("   • Single album: Provide album_id and album_title")
    print("🚀 Defaulting to batch processing of next 10 albums...")
    
    # Quick model status check before processing
    try:
        model_status = rekognition_service.check_model_status()
        if model_status['status'] != 'RUNNING':
            print(f"⚠️ Warning: Model status is {model_status['status']}")
            return {
                'statusCode': 200,
                'body': {
                    'message': f"Rekognition model is {model_status['status']}. Cannot process photos.",
                    'model_status': model_status['status'],
                    'suggested_action': 'start_model',
                    'help': 'Use {"action": "start_model"} to start the model first'
                }
            }
    except Exception as e:
        print(f"⚠️ Could not check model status: {e}")
    
    # Redirect to batch mode with default settings
    batch_event = {
        'action': 'discover',
        'batch_mode': True,
        'batch_size': 10
    }
    
    # Recursively call lambda_handler with batch mode
    return lambda_handler(batch_event, context)

# For local testing
if __name__ == "__main__":
    class MockContext:
        def get_remaining_time_in_millis(self):
            return 900000  # 15 minutes in milliseconds
    
    mock_event = {}  # You can pass test input if needed
    mock_context = MockContext()
    result = lambda_handler(mock_event, mock_context)
    print(f"Result: {result}")
