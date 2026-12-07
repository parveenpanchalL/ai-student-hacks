#!/usr/bin/env python3
"""
YouTube Uploader - Uploads videos via YouTube Data API v3
Supports Shorts and long-form videos
"""

import json
import sys
import os
import pickle
from pathlib import Path
from typing import Dict, List, Optional, Any
from dataclasses import dataclass
import asyncio

sys.path.insert(0, str(Path(__file__).parent.parent))

try:
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    from googleapiclient.errors import HttpError
    YOUTUBE_API_AVAILABLE = True
except ImportError:
    YOUTUBE_API_AVAILABLE = False
    print("YouTube API libraries not installed.")
    print("Run: pip install google-auth google-auth-oauthlib google-auth-httplib2 google-api-python-client")

try:
    import yaml
except ImportError:
    import subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install", "pyyaml"])
    import yaml


# Scopes required for upload
SCOPES = ['https://www.googleapis.com/auth/youtube.upload',
          'https://www.googleapis.com/auth/youtube',
          'https://www.googleapis.com/auth/youtubepartner']


@dataclass
class UploadResult:
    video_id: str
    url: str
    status: str
    error: Optional[str] = None


class YouTubeUploader:
    def __init__(self, config_path: str = "config/niche_config.yaml"):
        with open(config_path) as f:
            self.config = yaml.safe_load(f)

        self.credentials_file = Path("config/youtube_credentials.json")
        self.token_file = Path("config/youtube_token.pickle")
        self.youtube = None

        # Default upload settings
        self.default_category = "27"  # Education
        self.default_privacy = "public"  # public, private, unlisted
        self.default_language = "en"
        self.default_embeddable = True
        self.default_license = "youtube"

    def authenticate(self) -> bool:
        """Authenticate with YouTube API using OAuth2"""
        if not YOUTUBE_API_AVAILABLE:
            print("YouTube API libraries not available")
            return False

        creds = None

        # Load existing token
        if self.token_file.exists():
            with open(self.token_file, 'rb') as token:
                creds = pickle.load(token)

        # Refresh or get new credentials
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                try:
                    creds.refresh(Request())
                except Exception as e:
                    print(f"Token refresh failed: {e}")
                    creds = None

            if not creds:
                if not self.credentials_file.exists():
                    print(f"Credentials file not found: {self.credentials_file}")
                    print("Download from Google Cloud Console > APIs & Services > Credentials")
                    print("Create OAuth 2.0 Client ID > Desktop App")
                    return False

                flow = InstalledAppFlow.from_client_secrets_file(
                    str(self.credentials_file), SCOPES)
                creds = flow.run_local_server(port=0)

            # Save token
            with open(self.token_file, 'wb') as token:
                pickle.dump(creds, token)

        # Build service
        self.youtube = build('youtube', 'v3', credentials=creds)
        print("✓ YouTube API authenticated")
        return True

    def upload_video(self,
                     video_file: str,
                     title: str,
                     description: str,
                     tags: List[str],
                     privacy: str = None,
                     category: str = None,
                     playlist_id: str = None,
                     thumbnail_file: str = None,
                     location: str = None,
                     recording_date: str = None,
                     is_short: bool = False) -> UploadResult:
        """Upload a video to YouTube"""

        if not self.youtube:
            if not self.authenticate():
                return UploadResult("", "", "failed", "Authentication failed")

        privacy = privacy or self.default_privacy
        category = category or self.default_category

        # Prepare request body
        body = {
            'snippet': {
                'title': title[:100],  # Max 100 chars
                'description': description[:5000],  # Max 5000 chars
                'tags': tags[:500],  # Max 500 chars total
                'categoryId': category,
                'defaultLanguage': self.default_language,
                'defaultAudioLanguage': self.default_language
            },
            'status': {
                'privacyStatus': privacy,
                'selfDeclaredMadeForKids': False,
                'embeddable': self.default_embeddable,
                'license': self.default_license
            }
        }

        # Add location if provided
        if location:
            body['snippet']['location'] = location

        # Add recording date if provided
        if recording_date:
            body['snippet']['publishedAt'] = recording_date

        # Media upload
        media = MediaFileUpload(
            video_file,
            chunksize=1024*1024,  # 1MB chunks
            resumable=True,
            mimetype='video/mp4'
        )

        try:
            print(f"Uploading: {title[:60]}...")
            request = self.youtube.videos().insert(
                part=','.join(body.keys()),
                body=body,
                media_body=media
            )

            response = None
            while response is None:
                status, response = request.next_chunk()
                if status:
                    print(f"  Progress: {int(status.progress() * 100)}%")

            video_id = response.get('id')
            if not video_id:
                return UploadResult("", "", "failed", "No video ID in response")

            video_url = f"https://youtube.com/watch?v={video_id}"
            shorts_url = f"https://youtube.com/shorts/{video_id}"

            print(f"✓ Uploaded: {video_url}")

            # Set thumbnail if provided
            if thumbnail_file and Path(thumbnail_file).exists():
                self._set_thumbnail(video_id, thumbnail_file)

            # Add to playlist if provided
            if playlist_id:
                self._add_to_playlist(video_id, playlist_id)

            return UploadResult(
                video_id=video_id,
                url=shorts_url if is_short else video_url,
                status="success"
            )

        except HttpError as e:
            error_msg = f"YouTube API error: {e}"
            print(f"✗ {error_msg}")
            return UploadResult("", "", "failed", error_msg)
        except Exception as e:
            error_msg = f"Upload failed: {e}"
            print(f"✗ {error_msg}")
            return UploadResult("", "", "failed", error_msg)

    def _set_thumbnail(self, video_id: str, thumbnail_file: str):
        """Set custom thumbnail"""
        try:
            media = MediaFileUpload(thumbnail_file, mimetype='image/png')
            self.youtube.thumbnails().set(
                videoId=video_id,
                media_body=media
            ).execute()
            print("✓ Thumbnail set")
        except Exception as e:
            print(f"Thumbnail upload failed: {e}")

    def _add_to_playlist(self, video_id: str, playlist_id: str):
        """Add video to playlist"""
        try:
            self.youtube.playlistItems().insert(
                part='snippet',
                body={
                    'snippet': {
                        'playlistId': playlist_id,
                        'resourceId': {
                            'kind': 'youtube#video',
                            'videoId': video_id
                        }
                    }
                }
            ).execute()
            print(f"✓ Added to playlist {playlist_id}")
        except Exception as e:
            print(f"Playlist add failed: {e}")

    def get_upload_status(self, video_id: str) -> Dict:
        """Check video processing status"""
        try:
            response = self.youtube.videos().list(
                part='status,processingDetails',
                id=video_id
            ).execute()

            items = response.get('items', [])
            if items:
                return items[0].get('status', {})
        except Exception as e:
            print(f"Status check failed: {e}")
        return {}

    def list_my_videos(self, max_results: int = 50) -> List[Dict]:
        """List uploaded videos"""
        try:
            response = self.youtube.search().list(
                part='snippet',
                forMine=True,
                type='video',
                maxResults=max_results,
                order='date'
            ).execute()

            return response.get('items', [])
        except Exception as e:
            print(f"List videos failed: {e}")
            return []


async def upload_from_metadata(metadata_file: str, video_file: str, thumbnail_file: str = None):
    """Upload video using metadata from JSON file"""
    with open(metadata_file) as f:
        meta = json.load(f)

    uploader = YouTubeUploader()

    # Determine if Short
    is_short = meta.get("estimated_duration", 0) <= 60

    # Build tags
    tags = meta.get("hashtags", [])
    tags = [t.lstrip("#") for t in tags]
    tags.extend(["AItools", "StudentHacks", "StudySmart", "AIforStudents"])

    # Build description
    desc = meta.get("description", "")
    if meta.get("affiliate_links"):
        desc += "\n\n🔗 Tools mentioned:"
        for link in meta["affiliate_links"]:
            desc += f"\n• {link.get('tool', '')}: [Link in bio]"

    desc += "\n\n#AItools #StudentHacks #StudySmart #Productivity #College"

    result = uploader.upload_video(
        video_file=video_file,
        title=meta.get("title", "AI Student Hack"),
        description=desc,
        tags=tags,
        privacy="public",
        is_short=is_short,
        thumbnail_file=thumbnail_file
    )

    # Save result
    result_file = Path("output/video") / f"{meta.get('topic_id', 'unknown')}_upload_result.json"
    with open(result_file, 'w') as f:
        json.dump({
            "video_id": result.video_id,
            "url": result.url,
            "status": result.status,
            "error": result.error
        }, f, indent=2)

    return result


async def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--video", required=True, help="Path to video file")
    parser.add_argument("--meta", help="Path to script metadata JSON")
    parser.add_argument("--title", help="Video title (if no meta)")
    parser.add_argument("--desc", help="Description (if no meta)")
    parser.add_argument("--tags", help="Comma-separated tags (if no meta)")
    parser.add_argument("--thumb", help="Thumbnail file")
    parser.add_argument("--private", action="store_true", help="Upload as private")
    args = parser.parse_args()

    video_path = Path(args.video)
    if not video_path.exists():
        print(f"Video not found: {video_path}")
        return

    uploader = YouTubeUploader()

    if args.meta:
        result = await upload_from_metadata(args.meta, str(video_path), args.thumb)
    else:
        tags = [t.strip() for t in args.tags.split(",")] if args.tags else []
        result = uploader.upload_video(
            video_file=str(video_path),
            title=args.title or "AI Student Hack",
            description=args.desc or "",
            tags=tags,
            privacy="private" if args.private else "public"
        )

    if result.status == "success":
        print(f"\n🎉 Success! Video live at: {result.url}")
    else:
        print(f"\n❌ Failed: {result.error}")


if __name__ == "__main__":
    asyncio.run(main())