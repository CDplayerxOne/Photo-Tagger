"""
Flickr API client for album and photo operations.
Handles OAuth authentication and all Flickr API interactions.
"""
import requests
from requests_oauthlib import OAuth1
from config import FLICKR_CONFIG, TEST_MODE, TEST_ALBUM_LIMIT

class FlickrClient:
    def __init__(self):
        self.auth = OAuth1(
            FLICKR_CONFIG['api_key'],
            FLICKR_CONFIG['api_secret'],
            FLICKR_CONFIG['oauth_token'],
            FLICKR_CONFIG['oauth_token_secret']
        )
        self.api_key = FLICKR_CONFIG['api_key']
        self.user_id = FLICKR_CONFIG['user_id']

    def get_albums(self):
        """Get album list from Flickr (including private albums)"""
        url = "https://www.flickr.com/services/rest/"
        params = {
            'method': 'flickr.photosets.getList',
            'api_key': self.api_key,
            'user_id': self.user_id,
            'format': 'json',
            'nojsoncallback': 1
        }
        # Use OAuth authentication to access private albums
        res = requests.get(url, params=params, auth=self.auth)
        albums = res.json()['photosets']['photoset']
        
        # Apply test mode limiting if enabled
        if TEST_MODE:
            print(f"🧪 TEST_MODE enabled: limiting to first {TEST_ALBUM_LIMIT} albums (out of {len(albums)} total)")
            albums = albums[:TEST_ALBUM_LIMIT]
        
        return albums

    def get_photos_in_album(self, photoset_id, page=1, per_page=100):
        """Get photos from a specific Flickr album/photoset including private photos"""
        url = "https://www.flickr.com/services/rest/"
        params = {
            'method': 'flickr.photosets.getPhotos',
            'api_key': self.api_key,
            'photoset_id': photoset_id,
            'page': page,
            'per_page': per_page,
            'format': 'json',
            'nojsoncallback': 1
        }
        # Use OAuth authentication to access private photos
        res = requests.get(url, params=params, auth=self.auth)
        data = res.json()
        if 'photoset' not in data:
            raise Exception(f"Error fetching photos: {data}")
        return data['photoset']

    def get_photo_url(self, photo_id):
        """Get photo URL with cost-optimized size selection"""
        from config import PROCESSING_CONFIG
        
        res = requests.get("https://www.flickr.com/services/rest/", params={
            'method': 'flickr.photos.getSizes',
            'api_key': self.api_key,
            'photo_id': photo_id,
            'format': 'json',
            'nojsoncallback': 1
        }, auth=self.auth)  # Add OAuth authentication for private photos
        
        data = res.json()
        if 'sizes' not in data:
            raise Exception(f"Error fetching sizes: {data}")
        
        # COST OPTIMIZATION: Always prefer smaller sizes to save bandwidth and processing time
        sizes = data['sizes']['size']
        cost_optimized_sizes = PROCESSING_CONFIG['cost_optimized_sizes']
        
        for preferred in cost_optimized_sizes:
            for size in sizes:
                if size['label'] == preferred:
                    width = int(size.get('width', 0))
                    height = int(size.get('height', 0))
                    print(f"💰 Using cost-optimized size: {preferred} ({width}x{height})")
                    return size['source'], width, height
        
        # Skip if no reasonable size available (saves Rekognition costs)
        raise Exception("No cost-effective image size available - skipping to save money")

    def get_photo_info(self, photo_id):
        """Get detailed photo information including existing tags"""
        response = requests.get("https://www.flickr.com/services/rest/", params={
            'method': 'flickr.photos.getInfo',
            'api_key': self.api_key,
            'photo_id': photo_id,
            'format': 'json',
            'nojsoncallback': 1
        }, auth=self.auth)  # Add OAuth authentication for private photos
        
        return response

    def add_tags_to_photo(self, photo_id, tags):
        """Add tags to a photo"""
        tag_string = " ".join(tags)  # Tags must be space-separated
        response = requests.post(
            url="https://www.flickr.com/services/rest/",
            auth=self.auth,
            data={
                'method': 'flickr.photos.addTags',
                'api_key': self.api_key,
                'photo_id': photo_id,
                'tags': tag_string,
                'format': 'json',
                'nojsoncallback': 1
            }
        )
        result = response.json()
        if result.get("stat") == "ok":
            print(f"✅ Successfully tagged photo {photo_id} with: {tags}")
            return True
        else:
            print(f"❌ Failed to tag photo: {result}")
            return False
