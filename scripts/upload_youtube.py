#!/usr/bin/env python3
"""
Upload a Shorts MP4 to YouTube Studio via YouTube Data API v3,
and optionally post the game URL & description as a top-level comment.

NOTE on YouTube Data API v3 limitations:
  - Video description (title / description / tags) ALWAYS works on `private` uploads.
  - Posting a comment (`commentThreads.insert`) requires:
      1) OAuth scope `https://www.googleapis.com/auth/youtube.force-ssl`
      2) Video privacy status `unlisted` or `public` (YouTube API forbids comments on `private` videos).
  - Pinning a comment is NOT supported by YouTube Data API v3 and must be clicked manually in Studio.

Supports BOTH:
  1. GitHub Actions / headless env vars:
     YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET, YOUTUBE_REFRESH_TOKEN
  2. Local PC OAuth flow:
     scripts/client_secret.json -> scripts/youtube_token.json
"""

import argparse
import os
import re
from pathlib import Path

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
]
SCRIPT_DIR = Path(__file__).resolve().parent
CLIENT_SECRET = SCRIPT_DIR / "client_secret.json"
TOKEN_FILE = SCRIPT_DIR / "youtube_token.json"


def get_youtube_service():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    cid = os.environ.get("YOUTUBE_CLIENT_ID", "").strip()
    csec = os.environ.get("YOUTUBE_CLIENT_SECRET", "").strip()
    rtok = os.environ.get("YOUTUBE_REFRESH_TOKEN", "").strip()

    if cid and csec and rtok:
        # Leave scopes=None so existing refresh tokens (upload-only OR upload+force-ssl) both refresh cleanly.
        creds = Credentials(
            token=None,
            refresh_token=rtok,
            token_uri="https://oauth2.googleapis.com/token",
            client_id=cid,
            client_secret=csec,
        )
        creds.refresh(Request())
        return build("youtube", "v3", credentials=creds)

    creds = None
    if TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not CLIENT_SECRET.exists():
                raise FileNotFoundError(
                    "Set YOUTUBE_CLIENT_ID / YOUTUBE_CLIENT_SECRET / YOUTUBE_REFRESH_TOKEN env vars "
                    f"or place OAuth Desktop credentials at {CLIENT_SECRET}."
                )
            flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_SECRET), SCOPES)
            creds = flow.run_local_server(port=0)
        TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
    return build("youtube", "v3", credentials=creds)


def parse_metadata_file(path: Path):
    text = path.read_text(encoding="utf-8")
    sections = {}
    current = None
    lines = []
    for line in text.splitlines():
        m = re.match(r"^\[(.+)\]$", line.strip())
        if m:
            if current is not None:
                sections[current] = "\n".join(lines).strip()
            current = m.group(1)
            lines = []
        else:
            lines.append(line)
    if current is not None:
        sections[current] = "\n".join(lines).strip()

    title = sections.get("YouTube Shorts タイトル", "").splitlines()[0].strip() if "YouTube Shorts タイトル" in sections else ""
    desc = sections.get("YouTube Shorts 説明文", "")
    comment = sections.get("固定コメント案", "")
    tags_raw = sections.get("タグ（カンマ区切り）", "")
    tags = [t.strip() for t in tags_raw.split(",") if t.strip()]
    return title, desc, tags, comment


def post_top_level_comment(youtube, video_id: str, comment_text: str):
    if not comment_text.strip():
        print("Skipping comment: comment text is empty.")
        return
    try:
        res = youtube.commentThreads().insert(
            part="snippet",
            body={
                "snippet": {
                    "videoId": video_id,
                    "topLevelComment": {
                        "snippet": {
                            "textOriginal": comment_text.strip(),
                        }
                    },
                }
            },
        ).execute()
        cid = res.get("id", "")
        print(f"Posted comment on {video_id}: {cid}")
    except Exception as exc:
        print(
            f"[WARN] Could not post comment automatically ({exc}).\n"
            "Note: YouTube Data API v3 requires privacy='unlisted' or 'public' (not 'private') "
            "AND OAuth scope 'https://www.googleapis.com/auth/youtube.force-ssl'."
        )


def main():
    parser = argparse.ArgumentParser(description="Upload Short to YouTube Studio (+ optional comment)")
    parser.add_argument("--video", help="Path to MP4 file")
    parser.add_argument("--video-id", help="Existing YouTube video ID (for --comment-only)")
    parser.add_argument("--metadata-file", help="Path to youtube_metadata.txt")
    parser.add_argument("--title", default="", help="Video title (<= 100 chars)")
    parser.add_argument("--description", default="", help="Video description")
    parser.add_argument("--description-file", help="Path to text file for description")
    parser.add_argument("--comment", default="", help="Comment text (overrides [固定コメント案])")
    parser.add_argument("--post-comment", action="store_true", help="Post comment after upload (requires unlisted/public & force-ssl scope)")
    parser.add_argument("--comment-only", action="store_true", help="Only post comment to --video-id without uploading a video")
    parser.add_argument("--update-metadata", action="store_true", help="Update title/description/tags of --video-id without uploading")
    parser.add_argument("--check-comments", action="store_true", help="List comments and moderation status for --video-id")
    parser.add_argument("--delete-video", action="store_true", help="Delete existing YouTube --video-id")
    parser.add_argument("--tags", default="Shorts,ミニゲーム,ブラウザゲーム,個人開発", help="Comma-separated tags")
    parser.add_argument("--privacy", default="private", choices=["private", "unlisted", "public"])
    args = parser.parse_args()

    title = args.title
    desc = args.description
    comment = args.comment
    tags = [t.strip() for t in args.tags.split(",") if t.strip()]

    if args.metadata_file:
        m_title, m_desc, m_tags, m_comment = parse_metadata_file(Path(args.metadata_file))
        if not title and m_title:
            title = m_title
        if not desc and m_desc:
            desc = m_desc
        if m_tags:
            tags = m_tags
        if not comment and m_comment:
            comment = m_comment

    if args.description_file:
        desc = Path(args.description_file).read_text(encoding="utf-8")

    youtube = get_youtube_service()

    if args.delete_video:
        if not args.video_id:
            raise ValueError("--video-id is required with --delete-video")
        youtube.videos().delete(id=args.video_id).execute()
        print(f"Deleted YouTube video: {args.video_id}")
        return

    if args.check_comments:
        if not args.video_id:
            raise ValueError("--video-id is required with --check-comments")
        vinfo = youtube.videos().list(part="status,statistics", id=args.video_id).execute()
        print("Video info:", vinfo.get("items", []))
        threads = youtube.commentThreads().list(part="snippet", videoId=args.video_id, maxResults=20).execute()
        print("Public commentThreads count:", len(threads.get("items", [])))
        for item in threads.get("items", []):
            sn = item["snippet"]["topLevelComment"]["snippet"]
            print(" - Thread:", item["id"], "| text:", repr(sn.get("textDisplay", "")[:80]))
        for status_filter in ("heldForReview", "published", "likelySpam"):
            try:
                ct = youtube.commentThreads().list(
                    part="snippet", videoId=args.video_id, moderationStatus=status_filter, maxResults=20
                ).execute()
                print(f"Moderation [{status_filter}]:", len(ct.get("items", [])))
                for item in ct.get("items", []):
                    sn = item["snippet"]["topLevelComment"]["snippet"]
                    print("   -", item["id"], repr(sn.get("textDisplay", "")[:80]))
            except Exception as e:
                print(f"Moderation [{status_filter}] err:", e)
        return

    if args.update_metadata:
        if not args.video_id:
            raise ValueError("--video-id is required with --update-metadata")
        if not title:
            raise ValueError("Video title is required via --title or --metadata-file")
        youtube.videos().update(
            part="snippet",
            body={
                "id": args.video_id,
                "snippet": {
                    "title": title[:100],
                    "description": desc,
                    "tags": tags,
                    "categoryId": "20",
                },
            },
        ).execute()
        print(f"Updated metadata for {args.video_id}: {title[:100]}")
        return

    if args.comment_only:
        if not args.video_id:
            raise ValueError("--video-id is required with --comment-only")
        post_top_level_comment(youtube, args.video_id, comment)
        return

    if not args.video:
        raise ValueError("--video is required unless --comment-only, --update-metadata, --check-comments, or --delete-video is set")
    if not title:
        raise ValueError("Video title is required via --title or --metadata-file")

    body = {
        "snippet": {
            "title": title[:100],
            "description": desc,
            "tags": tags,
            "categoryId": "20",  # Gaming
        },
        "status": {
            "privacyStatus": args.privacy,
            "selfDeclaredMadeForKids": False,
        },
    }

    from googleapiclient.http import MediaFileUpload

    media = MediaFileUpload(args.video, chunksize=-1, resumable=True, mimetype="video/mp4")
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            print(f"Upload progress: {int(status.progress() * 100)}%")

    vid = response["id"]
    print(f"Uploaded as '{args.privacy}': https://studio.youtube.com/video/{vid}/edit")

    if args.post_comment:
        if args.privacy == "private":
            print(
                "[INFO] YouTube Data API v3 does not allow posting comments while privacy='private'. "
                "Use privacy='unlisted' to auto-post the comment before publishing, or run:\n"
                f"  python3 scripts/upload_youtube.py --comment-only --video-id {vid} --metadata-file {args.metadata_file or '<metadata>'}"
            )
        else:
            post_top_level_comment(youtube, vid, comment)


if __name__ == "__main__":
    main()
