"""
Image processing utilities for downloading and filtering images.
Handles cost optimization and pre-filtering logic.
"""
import requests
from config import PROCESSING_CONFIG, IMAGE_FILTER_CONFIG

class ImageProcessor:
    def __init__(self, flickr_client):
        self.flickr_client = flickr_client

    def should_process_image(self, photo_info, width, height):
        """
        COST OPTIMIZATION: Pre-filter images to avoid unnecessary Rekognition calls
        Returns (should_process, reason)
        """
        min_width, min_height = IMAGE_FILTER_CONFIG['min_dimensions']
        max_width, max_height = IMAGE_FILTER_CONFIG['max_dimensions']
        
        # Skip very small images (likely thumbnails or low quality)
        if width < min_width or height < min_height:
            return False, f"Image too small ({width}x{height}) - likely not worth processing"
        
        # Skip very large images (might be raw/unprocessed)
        if width > max_width or height > max_height:
            return False, f"Image too large ({width}x{height}) - use smaller size to save costs"
        
        # Skip images with certain characteristics that are unlikely to need tagging
        photo_title = photo_info.get('title', '').lower()
        skip_words = IMAGE_FILTER_CONFIG['skip_words']
        if any(skip_word in photo_title for skip_word in skip_words):
            return False, f"Title suggests not worth processing: '{photo_title}'"
        
        # Check if photo already has many tags (might already be processed)
        photo_id = photo_info['id']
        try:
            tag_response = self.flickr_client.get_photo_info(photo_id)
            
            if tag_response.status_code == 200:
                tag_data = tag_response.json()
                if 'photo' in tag_data and 'tags' in tag_data['photo']:
                    existing_tags = tag_data['photo']['tags'].get('tag', [])
                    max_tags = IMAGE_FILTER_CONFIG['max_existing_tags']
                    if len(existing_tags) > max_tags:
                        return False, f"Photo already has {len(existing_tags)} tags - likely already processed"
        except:
            pass  # Continue processing if tag check fails
        
        return True, "Good candidate for processing"

    def download_image(self, url):
        """Download image with timeout and size constraints"""
        print(f"Downloading image from: {url}")
        max_size_mb = PROCESSING_CONFIG['max_image_size_mb']
        
        try:
            # Set a shorter timeout for cost efficiency
            res = requests.get(url, timeout=8, stream=True)
            res.raise_for_status()
            
            # Get content length to check size
            content_length = res.headers.get('content-length')
            if content_length:
                size_mb = int(content_length) / (1024 * 1024)
                print(f"Image size: {size_mb:.2f} MB")
                
                # Reduced size limit to save costs
                if size_mb > max_size_mb:
                    raise Exception(f"Image too large: {size_mb:.2f} MB (max {max_size_mb}MB for cost optimization)")
            
            content = res.content
            actual_size_mb = len(content) / (1024 * 1024)
            print(f"Downloaded {actual_size_mb:.2f} MB")
            return content
            
        except requests.exceptions.Timeout:
            raise Exception("Image download timed out - skipping to save costs")
        except Exception as e:
            raise Exception(f"Failed to download image: {str(e)}")

    def process_single_photo(self, photo, rekognition_service, album_tags):
        """Process a single photo with Rekognition and return tags to apply"""
        photo_id = photo['id']
        photo_title = photo.get('title', 'Untitled')
        
        print(f"  📸 Processing: {photo_title} ({photo_id})")
        
        # COST OPTIMIZATION: Get image info and pre-filter
        url, width, height = self.flickr_client.get_photo_url(photo_id)
        
        should_process, reason = self.should_process_image(photo, width, height)
        if not should_process:
            print(f"  💰 Skipping: {reason}")
            return None
        
        print(f"  💰 Processing approved: {reason}")
        img = self.download_image(url)
        
        print(f"  🔍 Calling Rekognition...")
        labels = rekognition_service.detect_custom_labels(img)
        
        # Collect all tags to apply
        all_tags = []
        
        # Add album-based tags first
        if album_tags:
            all_tags.extend(album_tags)
            print(f"  🏷️  Adding album-based tags: {album_tags}")
        
        if labels:
            label_names = [label['Name'] for label in labels]
            confidences = [f"{label['Name']}({label['Confidence']:.1f}%)" for label in labels]
            print(f"  🎯 Detected labels with confidence: {', '.join(confidences)}")
            all_tags.extend(label_names)
        else:
            confidence_threshold = PROCESSING_CONFIG['min_confidence']
            print(f"  ℹ️  No labels detected above confidence threshold ({confidence_threshold}%)")
        
        return all_tags if all_tags else None
