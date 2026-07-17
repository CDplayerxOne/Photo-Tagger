"""
Album processing logic including discovery, chunking, and batch processing.
Handles DynamoDB tracking and album processing workflows.
"""
import boto3
import time
from config import AWS_REGION, DYNAMO_TABLE_NAME, PROCESSING_CONFIG, COMPANY_TAGS

class AlbumProcessor:
    def __init__(self, flickr_client, image_processor, rekognition_service):
        self.flickr_client = flickr_client
        self.image_processor = image_processor
        self.rekognition_service = rekognition_service
        
        # Set up DynamoDB
        dynamodb = boto3.resource('dynamodb', region_name=AWS_REGION)
        self.table = dynamodb.Table(DYNAMO_TABLE_NAME)

    def is_album_processed(self, photoset_id):
        """Check if album is already processed"""
        resp = self.table.get_item(Key={'photoset_id': photoset_id})
        return 'Item' in resp

    def discover_albums(self, batch_mode=False, batch_size=10):
        """Discover unprocessed albums with optional batch limiting and chunking"""
        if batch_mode:
            print(f"🎯 Production batch mode - processing next {batch_size} unprocessed albums")
        else:
            print("🔍 Step Functions discovery mode - getting unprocessed albums list")
        
        albums = self.flickr_client.get_albums()
        print(f"Found {len(albums)} total albums")
        
        # Find unprocessed albums
        unprocessed_albums = []
        albums_added = 0  # Track actual albums (not chunks) for batch mode
        
        for album in albums:
            album_id = album['id']
            title = album['title']['_content']
            
            if not self.is_album_processed(album_id):
                # Check album size to determine if chunking is needed
                try:
                    photos_data = self.flickr_client.get_photos_in_album(album_id, page=1, per_page=1)
                    total_photos = int(photos_data['total'])
                    
                    # If album is large, create chunks
                    photos_per_chunk = PROCESSING_CONFIG['photos_per_chunk']
                    
                    if total_photos > photos_per_chunk:
                        # Create chunks for large albums (both Step Functions and batch mode)
                        per_page = PROCESSING_CONFIG['per_page']
                        pages_per_chunk = photos_per_chunk // per_page
                        total_pages = (total_photos + per_page - 1) // per_page  # Round up
                        
                        print(f"📦 Large album '{title}': {total_photos} photos, creating chunks")
                        
                        # Create multiple chunks for this album
                        for start_page in range(1, total_pages + 1, pages_per_chunk):
                            end_page = min(start_page + pages_per_chunk - 1, total_pages)
                            chunk_photos = min(photos_per_chunk, total_photos - (start_page - 1) * per_page)
                            
                            unprocessed_albums.append({
                                'album_id': album_id,
                                'album_title': f"{title} (chunk {start_page}-{end_page})",
                                'start_page': start_page,
                                'max_pages': pages_per_chunk,
                                'chunk_photos': chunk_photos,
                                'is_chunk': True
                            })
                    else:
                        # Small album, process normally
                        unprocessed_albums.append({
                            'album_id': album_id,
                            'album_title': title,
                            'total_photos': total_photos,
                            'is_chunk': False
                        })
                except Exception as e:
                    print(f"⚠️  Error checking album size for '{title}': {e}")
                    # Add album anyway, will be processed normally
                    unprocessed_albums.append({
                        'album_id': album_id,
                        'album_title': title,
                        'is_chunk': False
                    })
                
                albums_added += 1
                # For batch mode, stop after we have enough albums (but include all chunks for those albums)
                if batch_mode and albums_added >= batch_size:
                    break
        
        # For batch mode, we already limited during processing
        if batch_mode:
            print(f"Found {len(unprocessed_albums)} processing units for {albums_added} albums in this batch")
        else:
            print(f"Found {len(unprocessed_albums)} processing units out of {len(albums)} total albums")
        
        return unprocessed_albums

    def get_album_tags(self, album_title):
        """Extract company tags from album title"""
        album_tags = []
        album_title_lower = album_title.lower()
        for tag in COMPANY_TAGS:
            if tag.lower() in album_title_lower:
                album_tags.append(tag)
        return album_tags

    def process_album_with_batching(self, album_id, album_title, context, start_page=1, max_pages=None):
        """Process album with intelligent batching and pagination - supports chunking for large albums"""
        print(f"\n🔄 Processing album: '{album_title}' ({album_id})")
        
        total_processed = 0
        page = start_page
        per_page = PROCESSING_CONFIG['per_page']
        pages_processed_count = 0
        timeout_config = PROCESSING_CONFIG['timeout_thresholds']

        # Check if album title contains any known tags
        album_tags = self.get_album_tags(album_title)
        
        if album_tags:
            print(f"🏷️  Album title contains tags: {album_tags} - will tag all photos")
        else:
            print(f"🏷️  No title-based tags found for this album")
        
        try:
            # Get first page to see total count
            photos_data = self.flickr_client.get_photos_in_album(album_id, page=start_page, per_page=per_page)
            total_photos = int(photos_data['total'])
            total_pages = (total_photos + per_page - 1) // per_page
            
            # Calculate end page for chunked processing
            end_page = total_pages
            if max_pages:
                end_page = min(start_page + max_pages - 1, total_pages)
            
            print(f"Album has {total_photos} photos across {total_pages} pages")
            if start_page > 1 or max_pages:
                print(f"🧩 Chunked processing: pages {start_page}-{end_page} of {total_pages}")
            
            # Process each page
            while page <= end_page:
                # Check remaining time
                remaining = context.get_remaining_time_in_millis() / 1000
                
                if remaining < timeout_config['page_processing']:
                    print(f"⏰ Stopping at page {page}/{end_page} due to time limit")
                    break
                
                # Get photos for this page
                if page != start_page:  # Don't re-fetch if we already have the first page
                    photos_data = self.flickr_client.get_photos_in_album(album_id, page=page, per_page=per_page)
                
                photos = photos_data['photo']
                print(f"\n📄 Processing page {page}/{end_page} ({len(photos)} photos)")
                
                page_processed = 0
                for photo in photos:
                    # Check time for each photo
                    remaining = context.get_remaining_time_in_millis() / 1000
                    if remaining < timeout_config['photo_processing']:
                        print(f"⏰ Stopping mid-page due to time limit")
                        break
                    
                    try:
                        # Process the photo and get tags
                        tags_to_apply = self.image_processor.process_single_photo(
                            photo, self.rekognition_service, album_tags
                        )
                        
                        # Apply tags if we have any
                        if tags_to_apply:
                            photo_id = photo['id']
                            success = self.flickr_client.add_tags_to_photo(photo_id, tags_to_apply)
                            if success:
                                print(f"  ✅ Tagged with: {', '.join(tags_to_apply)}")
                                page_processed += 1
                            
                    except Exception as e:
                        photo_id = photo.get('id', 'unknown')
                        print(f"  ❌ Error processing photo {photo_id}: {str(e)}")
                        continue
                
                total_processed += page_processed
                pages_processed_count += 1
                print(f"Page {page} completed: {page_processed}/{len(photos)} photos processed")
                page += 1
            
            # Mark album as processed only if we completed all pages from start
            # For chunked albums, track chunk completion separately
            if start_page == 1 and page > total_pages:
                # Complete album processed from beginning
                self.table.put_item(Item={
                    'photoset_id': album_id,
                    'album_title': album_title,
                    'processed_date': str(int(time.time())),
                    'photos_processed': total_processed,
                    'total_photos': total_photos,
                    'pages_processed': pages_processed_count,
                    'total_pages': total_pages,
                    'status': 'completed'
                })
                print(f"✅ Album '{album_title}' fully completed: {total_processed}/{total_photos} photos processed")
            elif max_pages and page > end_page:
                # Chunk completed successfully - check if all chunks are done
                self._handle_chunk_completion(album_id, album_title, start_page, max_pages, total_pages, total_processed, total_photos)
            else:
                print(f"🔄 Album chunk completed: {total_processed} photos processed (pages {start_page}-{page-1})")
                if page <= end_page:
                    print(f"⚠️  Album processing incomplete due to timeout - remaining pages: {page}-{total_pages}")
            
            return total_processed
            
        except Exception as e:
            print(f"❌ Error processing album '{album_title}': {str(e)}")
            return 0

    def _handle_chunk_completion(self, album_id, album_title, start_page, max_pages, total_pages, photos_processed, total_photos):
        """Handle completion of a chunk and check if entire album is done"""
        try:
            # Store chunk completion info
            chunk_key = f"{album_id}_chunk_{start_page}"
            pages_per_chunk = max_pages
            end_page = min(start_page + pages_per_chunk - 1, total_pages)
            
            # Store this chunk's completion
            self.table.put_item(Item={
                'photoset_id': chunk_key,
                'album_title': album_title,
                'processed_date': str(int(time.time())),
                'photos_processed': photos_processed,
                'start_page': start_page,
                'end_page': end_page,
                'status': 'chunk_completed',
                'parent_album': album_id
            })
            
            print(f"✅ Chunk {start_page}-{end_page} completed: {photos_processed} photos processed")
            
            # Check if all chunks for this album are completed
            self._check_album_completion(album_id, album_title, total_pages, total_photos, pages_per_chunk)
            
        except Exception as e:
            print(f"⚠️  Error tracking chunk completion: {e}")

    def _check_album_completion(self, album_id, album_title, total_pages, total_photos, pages_per_chunk):
        """Check if all chunks of an album have been completed"""
        try:
            # Calculate expected chunks
            expected_chunks = []
            for start_page in range(1, total_pages + 1, pages_per_chunk):
                expected_chunks.append(f"{album_id}_chunk_{start_page}")
            
            # Check which chunks are completed
            completed_chunks = 0
            total_photos_processed = 0
            
            for chunk_key in expected_chunks:
                try:
                    resp = self.table.get_item(Key={'photoset_id': chunk_key})
                    if 'Item' in resp and resp['Item'].get('status') == 'chunk_completed':
                        completed_chunks += 1
                        total_photos_processed += resp['Item'].get('photos_processed', 0)
                except:
                    pass  # Chunk not yet completed
            
            # If all chunks are completed, mark the main album as completed
            if completed_chunks == len(expected_chunks):
                self.table.put_item(Item={
                    'photoset_id': album_id,
                    'album_title': album_title,
                    'processed_date': str(int(time.time())),
                    'photos_processed': total_photos_processed,
                    'total_photos': total_photos,
                    'total_chunks': len(expected_chunks),
                    'completed_chunks': completed_chunks,
                    'status': 'completed'
                })
                print(f"🎉 Album '{album_title}' FULLY COMPLETED: All {len(expected_chunks)} chunks processed, {total_photos_processed} total photos!")
            else:
                print(f"📊 Album progress: {completed_chunks}/{len(expected_chunks)} chunks completed")
                
        except Exception as e:
            print(f"⚠️  Error checking album completion: {e}")
