#!/usr/bin/env python3
"""
Fetch YouTube Data API v3 public statistics and (if permitted) YouTube Analytics API v2
engagement/retention/subscriber metrics for all channel Shorts, record idempotent snapshots
(24h / 48h / 7d, ±6h tolerance) into shorts/analytics.json, and losslessly update
shorts/ANALYTICS_LOG.md without overwriting manual notes or review sheet prose.

Authentication (same convention as scripts/upload_youtube.py):
  1. Env vars: YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET, YOUTUBE_REFRESH_TOKEN
  2. Local files: scripts/youtube_token.json (never deleted or overwritten on normal runs)

Use --reauth ONLY on a local PC when intentionally re-authorizing with the extra
https://www.googleapis.com/auth/yt-analytics.readonly scope.
"""

from __future__ import annotations

import argparse
import copy
import datetime as dt
import json
import os
import re
import statistics
import sys
import unicodedata
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_DIR = Path(__file__).resolve().parent
CLIENT_SECRET = SCRIPT_DIR / "client_secret.json"
TOKEN_FILE = SCRIPT_DIR / "youtube_token.json"
CATALOG_JSON = REPO_ROOT / "CATALOG.json"
SHORTS_DIR = REPO_ROOT / "shorts"
ANALYTICS_JSON = SHORTS_DIR / "analytics.json"
ANALYTICS_LOG_MD = SHORTS_DIR / "ANALYTICS_LOG.md"

REAUTH_SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]

JST = dt.timezone(dt.timedelta(hours=9), name="JST")
UTC = dt.timezone.utc

MILESTONES: list[tuple[str, float]] = [
    ("24h", 24.0),
    ("48h", 48.0),
    ("7d", 168.0),
]
TOLERANCE_HOURS = 6.0

SYNC_STATUS_START = "<!-- ANALYTICS_SYNC_STATUS_START -->"
SYNC_STATUS_END = "<!-- ANALYTICS_SYNC_STATUS_END -->"

# Week 1 targets match shorts/ANALYTICS_LOG.md baseline table
WEEK1_TARGETS = {
    "engaged_rate_pct": 45.0,
    "like_rate_pct": 2.0,
    "views_3k_count": 1,
    "subscribers_gained": 30,
}


def _to_int(val: Any) -> int | None:
    if val is None or val == "":
        return None
    try:
        return int(round(float(val)))
    except (TypeError, ValueError):
        return None


def _to_float(val: Any, ndigits: int = 2) -> float | None:
    if val is None or val == "":
        return None
    try:
        return round(float(val), ndigits)
    except (TypeError, ValueError):
        return None


def _parse_iso_utc(value: str | None) -> dt.datetime | None:
    if not value:
        return None
    s = value.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        parsed = dt.datetime.fromisoformat(s)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        return parsed.astimezone(UTC)
    except ValueError:
        return None


def _format_jst(ts_utc: dt.datetime) -> str:
    return ts_utc.astimezone(JST).isoformat(timespec="seconds")


def _format_jst_short(iso_jst: str | None) -> str:
    if not iso_jst:
        return ""
    parsed = _parse_iso_utc(iso_jst)
    if parsed is None:
        return iso_jst
    return parsed.astimezone(JST).strftime("%Y-%m-%d %H:%M JST")


def normalize_title(text: str) -> str:
    if not text:
        return ""
    s = unicodedata.normalize("NFKC", text)
    # Remove hashtags and bracketed tags like 【Day 34】
    s = re.sub(r"#\S+", "", s)
    s = re.sub(r"【[^】]*】", "", s)
    s = s.lower()
    # Keep Japanese characters, alphanumerics only
    s = re.sub(r"[^\w\u3040-\u309f\u30a0-\u30ff\u4e00-\u9fff]+", "", s)
    s = s.replace("_", "")
    return s


def strip_title_for_log(title: str) -> str:
    if not title:
        return ""
    s = re.sub(r"\s*#\S+", "", title)
    s = re.sub(r"【\s*(?:Day\s*\d+|\d+\s*日目)\s*】", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\s+", " ", s).strip()
    s = s.strip("｜| ")
    return s


def bigrams(text: str) -> set[str]:
    if len(text) < 2:
        return {text} if text else set()
    return {text[i : i + 2] for i in range(len(text) - 1)}


def jaccard_bigram(a: str, b: str) -> float:
    ba = bigrams(a)
    bb = bigrams(b)
    if not ba or not bb:
        return 0.0
    return len(ba & bb) / len(ba | bb)


def extract_day_from_title(title: str) -> int | None:
    if not title:
        return None
    m = re.search(r"【\s*Day\s*0?(\d+)\s*】", title, flags=re.IGNORECASE)
    if m:
        return int(m.group(1))
    m = re.search(r"【\s*(\d+)\s*日目\s*】", title)
    if m:
        return int(m.group(1))
    m = re.search(r"\bDay\s*0?(\d+)\b", title, flags=re.IGNORECASE)
    if m:
        return int(m.group(1))
    return None


def get_credentials(reauth: bool = False):
    """Return Google OAuth2 Credentials without modifying or deleting existing tokens on normal runs."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    if reauth:
        from google_auth_oauthlib.flow import InstalledAppFlow

        if not CLIENT_SECRET.exists():
            raise FileNotFoundError(
                f"OAuth Desktop client secret not found at {CLIENT_SECRET}. "
                "Place client_secret.json there before running --reauth."
            )
        flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_SECRET), REAUTH_SCOPES)
        creds = flow.run_local_server(port=0)
        TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
        print(f"[AUTH] Re-authorized and saved token with yt-analytics.readonly to {TOKEN_FILE}")
        return creds, "local_reauth"

    cid = os.environ.get("YOUTUBE_CLIENT_ID", "").strip()
    csec = os.environ.get("YOUTUBE_CLIENT_SECRET", "").strip()
    rtok = os.environ.get("YOUTUBE_REFRESH_TOKEN", "").strip()

    if cid and csec and rtok:
        # Leave scopes=None so existing refresh tokens (upload+force-ssl OR +yt-analytics.readonly) refresh cleanly.
        creds = Credentials(
            token=None,
            refresh_token=rtok,
            token_uri="https://oauth2.googleapis.com/token",
            client_id=cid,
            client_secret=csec,
        )
        creds.refresh(Request())
        return creds, "env_vars"

    if TOKEN_FILE.exists():
        # Leave scopes=None to avoid triggering invalid_scope errors or overwriting the token file.
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE))
        if not creds.valid:
            if creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                raise RuntimeError(
                    f"{TOKEN_FILE} exists but is invalid and has no refresh_token. "
                    "Token file was NOT modified or deleted."
                )
        return creds, "token_file"

    raise FileNotFoundError(
        "YouTube credentials not found. Set YOUTUBE_CLIENT_ID / YOUTUBE_CLIENT_SECRET / "
        f"YOUTUBE_REFRESH_TOKEN env vars, or place {TOKEN_FILE} (see scripts/YOUTUBE_SETUP.md)."
    )


def parse_metadata_title(path: Path) -> str:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return ""
    for i, line in enumerate(lines):
        if line.strip() == "[YouTube Shorts タイトル]":
            for j in range(i + 1, len(lines)):
                val = lines[j].strip()
                if val.startswith("[") and val.endswith("]"):
                    return ""
                if val:
                    return val
    return ""


def load_catalog() -> dict[int, dict[str, Any]]:
    if not CATALOG_JSON.exists():
        return {}
    data = json.loads(CATALOG_JSON.read_text(encoding="utf-8"))
    result: dict[int, dict[str, Any]] = {}
    for item in data.get("items", []):
        day = _to_int(item.get("day"))
        if day is not None:
            result[day] = item
    return result


def load_metadata_titles() -> dict[int, str]:
    titles: dict[int, str] = {}
    if not SHORTS_DIR.exists():
        return titles
    for d in sorted(SHORTS_DIR.glob("day*")):
        if not d.is_dir():
            continue
        m = re.fullmatch(r"day0*(\d+)", d.name)
        if not m:
            continue
        day = int(m.group(1))
        for candidate in (d / "youtube_metadata.txt", d / "output" / "youtube_metadata.txt"):
            if candidate.exists():
                t = parse_metadata_title(candidate)
                if t:
                    titles[day] = t
                    break
    return titles


def parse_existing_markdown_rows(md_text: str) -> dict[int, dict[str, str]]:
    """Parse existing table rows keyed by integer Day."""
    rows: dict[int, dict[str, str]] = {}
    for line in md_text.splitlines():
        if not re.match(r"^\|\s*\d+\s*\|", line):
            continue
        parts = [p.strip() for p in line.strip().strip("|").split("|")]
        if len(parts) < 15:
            continue
        day = _to_int(parts[0])
        if day is None:
            continue
        vid_raw = parts[13].strip().strip("`").strip()
        rows[day] = {
            "published_date": parts[1],
            "title_summary": parts[2],
            "topic_score_text": parts[3],
            "sequel_mark": parts[4],
            "video_id": vid_raw,
            "memo": parts[14],
        }
    return rows


def load_existing_analytics() -> dict[str, Any]:
    if not ANALYTICS_JSON.exists():
        return {
            "schema_version": 1,
            "channel": {},
            "last_sync": {},
            "videos": {},
            "unmatched_videos": [],
        }
    return json.loads(ANALYTICS_JSON.read_text(encoding="utf-8"))


def format_topic_score_text(topic_score: Any) -> str:
    if isinstance(topic_score, dict):
        total = topic_score.get("total")
        fam = topic_score.get("familiarity")
        fail = topic_score.get("fail_impact")
        simp = topic_score.get("simplicity")
        if total is not None and fam is not None and fail is not None and simp is not None:
            return f"{total}/30 ({fam}/{fail}/{simp})"
    if isinstance(topic_score, str) and topic_score.strip():
        return topic_score.strip()
    return "不明"


def fetch_channel_and_videos(
    creds,
    known_video_ids: set[str],
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    from googleapiclient.discovery import build

    youtube = build("youtube", "v3", credentials=creds, cache_discovery=False)

    ch_resp = youtube.channels().list(
        part="contentDetails,snippet,statistics",
        mine=True,
    ).execute()
    items = ch_resp.get("items", [])
    if not items:
        raise RuntimeError("No YouTube channel found for the authenticated account.")
    ch = items[0]
    ch_stats = ch.get("statistics", {})
    uploads_playlist_id = (
        ch.get("contentDetails", {})
        .get("relatedPlaylists", {})
        .get("uploads", "")
    )
    channel_info = {
        "channel_id": ch.get("id", ""),
        "title": ch.get("snippet", {}).get("title", ""),
        "subscriber_count": _to_int(ch_stats.get("subscriberCount")),
        "view_count": _to_int(ch_stats.get("viewCount")),
        "video_count": _to_int(ch_stats.get("videoCount")),
    }

    video_ids: list[str] = []
    seen: set[str] = set()
    if uploads_playlist_id:
        page_token: str | None = None
        while True:
            pl_resp = youtube.playlistItems().list(
                part="snippet,contentDetails",
                playlistId=uploads_playlist_id,
                maxResults=50,
                pageToken=page_token,
            ).execute()
            for item in pl_resp.get("items", []):
                vid = item.get("contentDetails", {}).get("videoId")
                if vid and vid not in seen:
                    seen.add(vid)
                    video_ids.append(vid)
            page_token = pl_resp.get("nextPageToken")
            if not page_token:
                break

    for vid in sorted(known_video_ids):
        if vid and vid not in seen:
            seen.add(vid)
            video_ids.append(vid)

    videos: dict[str, dict[str, Any]] = {}
    for i in range(0, len(video_ids), 50):
        chunk = video_ids[i : i + 50]
        v_resp = youtube.videos().list(
            part="snippet,statistics,status,contentDetails",
            id=",".join(chunk),
        ).execute()
        for item in v_resp.get("items", []):
            vid = item.get("id", "")
            snippet = item.get("snippet", {})
            stats = item.get("statistics", {})
            status = item.get("status", {})
            pub_utc_str = snippet.get("publishedAt", "")
            pub_utc = _parse_iso_utc(pub_utc_str)
            pub_jst_str = _format_jst(pub_utc) if pub_utc else ""
            pub_date_jst = pub_utc.astimezone(JST).strftime("%Y-%m-%d") if pub_utc else ""
            videos[vid] = {
                "video_id": vid,
                "title": snippet.get("title", ""),
                "published_at_utc": pub_utc.isoformat().replace("+00:00", "Z") if pub_utc else pub_utc_str,
                "published_at_jst": pub_jst_str,
                "published_date_jst": pub_date_jst,
                "privacy_status": status.get("privacyStatus", ""),
                "views": _to_int(stats.get("viewCount")),
                "likes": _to_int(stats.get("likeCount")),
                "comments": _to_int(stats.get("commentCount")),
            }
    return channel_info, videos


def _parse_http_error_details(exc: Exception) -> tuple[int | None, str, str]:
    status = getattr(getattr(exc, "resp", None), "status", None)
    reason = ""
    message = str(exc)
    content = getattr(exc, "content", None)
    if content:
        try:
            raw = content.decode("utf-8", errors="replace") if isinstance(content, (bytes, bytearray)) else str(content)
            payload = json.loads(raw)
            err = payload.get("error", {})
            message = err.get("message", message)
            errs = err.get("errors", [])
            if errs and isinstance(errs, list):
                reason = errs[0].get("reason", "")
            if not reason and err.get("status"):
                reason = err.get("status", "")
        except Exception:
            pass
    return status, reason, message


def _query_analytics_batch(
    yt_analytics,
    video_ids: list[str],
    start_date: str,
    end_date: str,
    metrics: str,
) -> dict[str, dict[str, Any]]:
    resp = yt_analytics.reports().query(
        ids="channel==MINE",
        startDate=start_date,
        endDate=end_date,
        dimensions="video",
        metrics=metrics,
        filters=f"video=={','.join(video_ids)}",
        maxResults=200,
        sort="-views",
    ).execute()
    headers = [h.get("name", "") for h in resp.get("columnHeaders", [])]
    out: dict[str, dict[str, Any]] = {}
    for row in resp.get("rows", []) or []:
        rec = dict(zip(headers, row))
        vid = rec.get("video")
        if vid:
            out[str(vid)] = rec
    return out


def fetch_analytics_metrics(
    creds,
    video_ids: list[str],
    start_date: str,
    end_date: str,
) -> tuple[bool, str | None, dict[str, dict[str, Any]], bool]:
    """
    Probe and fetch YouTube Analytics API v2 metrics.
    Returns (ok, reason, metrics_by_video_id, engaged_views_supported).
    """
    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError

    if not video_ids:
        return True, None, {}, True

    yt_analytics = build("youtubeAnalytics", "v2", credentials=creds, cache_discovery=False)
    metrics_full = "views,engagedViews,averageViewPercentage,subscribersGained"
    metrics_fallback = "views,averageViewPercentage,subscribersGained"
    active_metrics = metrics_full
    engaged_supported = True

    collected: dict[str, dict[str, Any]] = {}
    try:
        for i in range(0, len(video_ids), 100):
            batch = video_ids[i : i + 100]
            try:
                batch_data = _query_analytics_batch(yt_analytics, batch, start_date, end_date, active_metrics)
            except HttpError as exc:
                status, reason, message = _parse_http_error_details(exc)
                if (
                    status == 400
                    and active_metrics == metrics_full
                    and "engagedViews" in message
                ):
                    print("[WARN] YouTube Analytics API rejected 'engagedViews'; retrying without engagedViews.")
                    active_metrics = metrics_fallback
                    engaged_supported = False
                    batch_data = _query_analytics_batch(yt_analytics, batch, start_date, end_date, active_metrics)
                else:
                    raise
            collected.update(batch_data)
        return True, None, collected, engaged_supported
    except HttpError as exc:
        status, reason, message = _parse_http_error_details(exc)
        low_reason = f"{reason} {message}".lower()
        if status == 403 and any(
            k in low_reason
            for k in ("insufficientpermissions", "access_token_scope_insufficient", "insufficient authentication scopes", "forbidden")
        ):
            diag = "insufficientPermissions: yt-analytics.readonly スコープ未付与（再認証が必要）"
        elif status == 403 and any(k in low_reason for k in ("accessnotconfigured", "service_disabled", "not been used in project")):
            diag = "accessNotConfigured: Google Cloud で YouTube Analytics API が未有効化"
        elif status in (403, 429) and "quotaexceeded" in low_reason:
            diag = "quotaExceeded: Analytics API クォータ超過"
        else:
            diag = f"HTTP {status} {reason}: {message}"
        return False, diag, {}, False
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}", {}, False


def match_video_to_day(
    video: dict[str, Any],
    known_id_to_day: dict[str, int],
    meta_titles: dict[int, str],
    catalog: dict[int, dict[str, Any]],
) -> tuple[int | None, str, bool]:
    """
    Returns (day, match_method, is_explicit_known_id).
    Never guesses without strong match.
    """
    vid = video["video_id"]
    if vid in known_id_to_day:
        return known_id_to_day[vid], "known_video_id", True

    title = video.get("title", "")
    # 2. Explicit Day pattern in YouTube title
    day_from_re = extract_day_from_title(title)
    if day_from_re is not None and (day_from_re in catalog or day_from_re in meta_titles):
        return day_from_re, "title_day_regex", False

    norm_vid = normalize_title(title)
    if not norm_vid:
        return None, "unmatched", False

    # 3. Normalized match against shorts/dayXX/youtube_metadata.txt
    best_day: int | None = None
    best_score = 0.0
    best_method = ""
    for day, m_title in meta_titles.items():
        norm_meta = normalize_title(m_title)
        if not norm_meta:
            continue
        if norm_vid == norm_meta:
            return day, "metadata_exact", False
        shorter = min(len(norm_vid), len(norm_meta))
        if shorter >= 8 and (norm_vid in norm_meta or norm_meta in norm_vid):
            score = 0.90 + (shorter / max(len(norm_vid), len(norm_meta))) * 0.09
            if score > best_score:
                best_score = score
                best_day = day
                best_method = "metadata_substring"
        else:
            jac = jaccard_bigram(norm_vid, norm_meta)
            if jac >= 0.50 and jac > best_score:
                best_score = jac
                best_day = day
                best_method = f"metadata_bigram_{jac:.2f}"

    if best_day is not None:
        return best_day, best_method, False

    # 4. Fallback keyword match against CATALOG.json titles
    cat_best_day: int | None = None
    cat_best_len = 0
    for day, item in catalog.items():
        cat_title = item.get("title", "")
        candidates: list[str] = []
        # Extract main title outside parens and English title inside parens
        outer = re.sub(r"[（(][^）)]*[）)]", "", cat_title).strip()
        if outer:
            candidates.append(outer)
        for grp in re.findall(r"[（(]([^）)]+)[）)]", cat_title):
            candidates.append(grp.strip())
        for cand in candidates:
            nc = normalize_title(cand)
            if len(nc) >= 6 and nc in norm_vid and len(nc) > cat_best_len:
                cat_best_len = len(nc)
                cat_best_day = day
    if cat_best_day is not None:
        return cat_best_day, "catalog_keyword", False

    return None, "unmatched", False


def assign_videos_to_days(
    fetched_videos: dict[str, dict[str, Any]],
    known_id_to_day: dict[str, int],
    meta_titles: dict[int, str],
    catalog: dict[int, dict[str, Any]],
) -> tuple[dict[int, tuple[dict[str, Any], str]], list[dict[str, Any]]]:
    candidates_by_day: dict[int, list[tuple[tuple[Any, ...], dict[str, Any], str]]] = {}
    unmatched: list[dict[str, Any]] = []

    for vid, v in fetched_videos.items():
        day, method, is_known = match_video_to_day(v, known_id_to_day, meta_titles, catalog)
        if day is None:
            if v.get("privacy_status") != "private":
                unmatched.append(
                    {
                        "video_id": vid,
                        "title": v.get("title", ""),
                        "published_at_jst": v.get("published_at_jst", ""),
                        "privacy_status": v.get("privacy_status", ""),
                        "views": v.get("views"),
                        "reason": "no_day_match",
                    }
                )
            continue
        privacy = v.get("privacy_status", "")
        if privacy == "private" and not is_known:
            unmatched.append(
                {
                    "video_id": vid,
                    "title": v.get("title", ""),
                    "published_at_jst": v.get("published_at_jst", ""),
                    "privacy_status": privacy,
                    "views": v.get("views"),
                    "matched_day": day,
                    "reason": "private_not_referenced",
                }
            )
            continue

        rank = (
            1 if is_known else 0,
            1 if privacy == "public" else 0,
            1 if privacy == "unlisted" else 0,
            v.get("views") if v.get("views") is not None else -1,
            v.get("published_at_jst", ""),
        )
        candidates_by_day.setdefault(day, []).append((rank, v, method))

    assigned: dict[int, tuple[dict[str, Any], str]] = {}
    for day, cands in sorted(candidates_by_day.items()):
        cands.sort(key=lambda x: x[0], reverse=True)
        _, winner, winner_method = cands[0]
        assigned[day] = (winner, winner_method)
        for _, loser, _ in cands[1:]:
            unmatched.append(
                {
                    "video_id": loser["video_id"],
                    "title": loser.get("title", ""),
                    "published_at_jst": loser.get("published_at_jst", ""),
                    "privacy_status": loser.get("privacy_status", ""),
                    "views": loser.get("views"),
                    "matched_day": day,
                    "reason": "duplicate_day_lower_priority",
                }
            )
    unmatched.sort(key=lambda x: (x.get("published_at_jst", ""), x.get("video_id", "")))
    return assigned, unmatched


def build_snapshot_dict(
    video: dict[str, Any],
    fetched_at_jst: str,
    elapsed_hours: float,
    analytics_row: dict[str, Any] | None,
    analytics_ok: bool,
    analytics_reason: str | None,
    engaged_supported: bool,
    within_tolerance: bool | None = None,
    is_late_backfill: bool | None = None,
    timing_label: str | None = None,
) -> dict[str, Any]:
    views = video.get("views")
    likes = video.get("likes")
    comments = video.get("comments")

    analytics_views: int | None = None
    engaged_views: int | None = None
    engaged_rate_pct: float | None = None
    avg_view_pct: float | None = None
    subscribers_gained: int | None = None
    like_rate_vs_engaged_pct: float | None = None
    analytics_note: str | None = None

    if analytics_ok:
        if analytics_row:
            analytics_views = _to_int(analytics_row.get("views"))
            if engaged_supported and "engagedViews" in analytics_row:
                engaged_views = _to_int(analytics_row.get("engagedViews"))
            avg_view_pct = _to_float(analytics_row.get("averageViewPercentage"), 2)
            subscribers_gained = _to_int(analytics_row.get("subscribersGained"))
            if engaged_views is not None:
                denom = analytics_views if (analytics_views and analytics_views > 0) else views
                if denom and denom > 0:
                    engaged_rate_pct = round(engaged_views / denom * 100.0, 2)
                if likes is not None and engaged_views > 0:
                    like_rate_vs_engaged_pct = round(likes / engaged_views * 100.0, 2)
            elif not engaged_supported:
                analytics_note = "Analytics APIがengagedViews未対応"
        else:
            analytics_note = "Analytics API未集計（48〜72時間遅延）"
    else:
        analytics_note = analytics_reason or "Analytics API未取得"

    snap: dict[str, Any] = {
        "fetched_at_jst": fetched_at_jst,
        "elapsed_hours": elapsed_hours,
        "views": views,
        "likes": likes,
        "comments": comments,
        "analytics_views": analytics_views,
        "engaged_views": engaged_views,
        "engaged_rate_pct": engaged_rate_pct,
        "avg_view_percentage": avg_view_pct,
        "subscribers_gained": subscribers_gained,
        "like_rate_vs_engaged_pct": like_rate_vs_engaged_pct,
        "analytics_note": analytics_note,
    }
    if within_tolerance is not None:
        snap["within_tolerance"] = within_tolerance
    if is_late_backfill is not None:
        snap["is_late_backfill"] = is_late_backfill
    if timing_label is not None:
        snap["timing_label"] = timing_label
    return snap


def apply_snapshot_buckets(
    snapshots: dict[str, Any],
    elapsed_hours: float,
    video: dict[str, Any],
    fetched_at_jst: str,
    analytics_row: dict[str, Any] | None,
    analytics_ok: bool,
    analytics_reason: str | None,
    engaged_supported: bool,
) -> list[str]:
    """
    Populate snapshots[24h / 48h / 7d] idempotently.
    NEVER overwrites an existing snapshot's Data API counts or timestamps.
    Returns list of newly created bucket names.
    """
    for key, _ in MILESTONES:
        snapshots.setdefault(key, None)

    created: list[str] = []
    any_in_window = False
    for key, target in MILESTONES:
        if target - TOLERANCE_HOURS <= elapsed_hours <= target + TOLERANCE_HOURS:
            any_in_window = True
            if snapshots.get(key) is None:
                snapshots[key] = build_snapshot_dict(
                    video=video,
                    fetched_at_jst=fetched_at_jst,
                    elapsed_hours=elapsed_hours,
                    analytics_row=analytics_row,
                    analytics_ok=analytics_ok,
                    analytics_reason=analytics_reason,
                    engaged_supported=engaged_supported,
                    within_tolerance=True,
                    is_late_backfill=False,
                    timing_label=f"{int(round(elapsed_hours))}h",
                )
                created.append(key)

    if not any_in_window:
        passed = [(key, target) for key, target in MILESTONES if elapsed_hours > target + TOLERANCE_HOURS]
        if passed:
            most_recent_key, _ = passed[-1]
            if snapshots.get(most_recent_key) is None:
                snapshots[most_recent_key] = build_snapshot_dict(
                    video=video,
                    fetched_at_jst=fetched_at_jst,
                    elapsed_hours=elapsed_hours,
                    analytics_row=analytics_row,
                    analytics_ok=analytics_ok,
                    analytics_reason=analytics_reason,
                    engaged_supported=engaged_supported,
                    within_tolerance=False,
                    is_late_backfill=True,
                    timing_label=f"実測{int(round(elapsed_hours))}h",
                )
                created.append(f"{most_recent_key}(late)")

    return created


def enrich_existing_snapshot_analytics(
    snap: dict[str, Any],
    analytics_row: dict[str, Any] | None,
    engaged_supported: bool,
) -> bool:
    """
    Fill ONLY missing (None) Analytics API fields in an existing snapshot
    without altering views, likes, comments, fetched_at_jst, or elapsed_hours.
    """
    if not analytics_row:
        return False
    changed = False
    if snap.get("analytics_views") is None:
        val = _to_int(analytics_row.get("views"))
        if val is not None:
            snap["analytics_views"] = val
            changed = True
    if engaged_supported and snap.get("engaged_views") is None and "engagedViews" in analytics_row:
        val = _to_int(analytics_row.get("engagedViews"))
        if val is not None:
            snap["engaged_views"] = val
            changed = True
    if snap.get("avg_view_percentage") is None:
        val = _to_float(analytics_row.get("averageViewPercentage"), 2)
        if val is not None:
            snap["avg_view_percentage"] = val
            changed = True
    if snap.get("subscribers_gained") is None:
        val = _to_int(analytics_row.get("subscribersGained"))
        if val is not None:
            snap["subscribers_gained"] = val
            changed = True

    ev = snap.get("engaged_views")
    if ev is not None:
        if snap.get("engaged_rate_pct") is None:
            denom = snap.get("analytics_views") or snap.get("views")
            if denom and denom > 0:
                snap["engaged_rate_pct"] = round(ev / denom * 100.0, 2)
                changed = True
        if snap.get("like_rate_vs_engaged_pct") is None and snap.get("likes") is not None and ev > 0:
            snap["like_rate_vs_engaged_pct"] = round(snap["likes"] / ev * 100.0, 2)
            changed = True
        if snap.get("analytics_note") is not None:
            snap["analytics_note"] = None
            changed = True
    elif changed and snap.get("avg_view_percentage") is not None and snap.get("analytics_note") is not None:
        snap["analytics_note"] = "Analytics APIがengagedViews未対応" if not engaged_supported else None
    return changed


def _strip_volatile_fields(payload: dict[str, Any]) -> dict[str, Any]:
    cleaned = copy.deepcopy(payload)
    if isinstance(cleaned.get("last_sync"), dict):
        cleaned["last_sync"].pop("timestamp_jst", None)
    if isinstance(cleaned.get("channel"), dict):
        cleaned["channel"].pop("updated_at_jst", None)
    for rec in cleaned.get("videos", {}).values():
        if isinstance(rec.get("latest"), dict):
            rec["latest"].pop("fetched_at_jst", None)
            rec["latest"].pop("elapsed_hours", None)
    return cleaned


def _format_sync_status_block(data: dict[str, Any]) -> str:
    last_sync = data.get("last_sync", {})
    ts_short = _format_jst_short(last_sync.get("timestamp_jst"))
    data_ok = last_sync.get("data_api_ok", False)
    ana_ok = last_sync.get("analytics_api_ok", False)
    ana_reason = last_sync.get("analytics_api_reason") or ""

    data_badge = "✅取得済" if data_ok else f"❌失敗（{last_sync.get('data_api_error') or '詳細不明'}）"
    if ana_ok:
        ana_badge = "✅取得済"
    elif "insufficientPermissions" in ana_reason or "yt-analytics.readonly" in ana_reason:
        ana_badge = "❌未許可（`yt-analytics.readonly` スコープ追加の再認証待ちのため、エンゲージド関連・平均視聴割合・登録者増は空欄）"
    elif ana_reason:
        ana_badge = f"❌未取得（{ana_reason}）"
    else:
        ana_badge = "❌未取得"

    return (
        f"{SYNC_STATUS_START}\n"
        f"> **自動計測ステータス**：最終更新 `{ts_short}`｜Data API: {data_badge}｜Analytics API: {ana_badge}\n"
        f"{SYNC_STATUS_END}"
    )


def _compute_week_metrics(videos_by_day: dict[str, dict[str, Any]], start_day: int, end_day: int) -> dict[str, Any] | None:
    snaps: list[dict[str, Any]] = []
    for d in range(start_day, end_day + 1):
        rec = videos_by_day.get(str(d))
        if not rec:
            return None
        s48 = (rec.get("snapshots") or {}).get("48h")
        if not s48:
            return None
        snaps.append(s48)

    views_3k_count = sum(1 for s in snaps if (s.get("views") or 0) >= 3000)

    er_vals = [s["engaged_rate_pct"] for s in snaps if s.get("engaged_rate_pct") is not None]
    er_median = round(statistics.median(er_vals), 1) if er_vals else None

    like_pairs = [(s["likes"], s["engaged_views"]) for s in snaps if s.get("likes") is not None and (s.get("engaged_views") or 0) > 0]
    total_likes = sum(p[0] for p in like_pairs)
    total_ev = sum(p[1] for p in like_pairs)
    like_rate = round(total_likes / total_ev * 100.0, 2) if total_ev > 0 else None

    sub_vals = [s["subscribers_gained"] for s in snaps if s.get("subscribers_gained") is not None]
    subs_total = sum(sub_vals) if sub_vals else None

    latest_date = max((s.get("fetched_at_jst", "")[:10] for s in snaps if s.get("fetched_at_jst")), default="")
    return {
        "count": len(snaps),
        "latest_date": latest_date,
        "views_3k_count": views_3k_count,
        "er_median": er_median,
        "er_count": len(er_vals),
        "like_rate": like_rate,
        "like_pair_count": len(like_pairs),
        "subs_total": subs_total,
        "sub_count": len(sub_vals),
    }


def _status_badge(ok: bool) -> str:
    return "✅ 達成" if ok else "❌ 未達"


def update_analytics_markdown(data: dict[str, Any], md_path: Path = ANALYTICS_LOG_MD) -> tuple[str, bool]:
    """
    Update shorts/ANALYTICS_LOG.md from analytics.json while preserving ALL manual memos
    and weekly judgment sheet prose. Returns (updated_text, changed).
    """
    orig = md_path.read_text(encoding="utf-8")
    lines = orig.splitlines()
    videos_by_day: dict[str, dict[str, Any]] = data.get("videos", {})

    # 1. Insert or replace sync status block right after Day 32–38 heading
    status_block = _format_sync_status_block(data)
    text_with_status = "\n".join(lines)
    if SYNC_STATUS_START in text_with_status and SYNC_STATUS_END in text_with_status:
        text_with_status = re.sub(
            re.escape(SYNC_STATUS_START) + r".*?" + re.escape(SYNC_STATUS_END),
            status_block,
            text_with_status,
            flags=re.DOTALL,
        )
        lines = text_with_status.splitlines()
    else:
        for idx, line in enumerate(lines):
            if line.startswith("## Day 32–38 実測ログ"):
                lines = lines[: idx + 1] + ["", status_block] + lines[idx + 1 :]
                break

    # 2. Update Day rows in-place
    for idx, line in enumerate(lines):
        if not re.match(r"^\|\s*\d+\s*\|", line):
            continue
        parts = [p.strip() for p in line.strip().strip("|").split("|")]
        if len(parts) < 15:
            continue
        day_int = _to_int(parts[0])
        if day_int is None:
            continue
        rec = videos_by_day.get(str(day_int))
        if not rec:
            continue

        # Col 1: 公開日
        if rec.get("published_date_jst"):
            parts[1] = rec["published_date_jst"]

        # Col 2: タイトル（要約） — preserve existing non-empty value
        if not parts[2]:
            parts[2] = rec.get("short_title") or strip_title_for_log(rec.get("title", ""))

        # Col 3: 題材スコア（計/30） — preserve existing non-empty value except placeholder
        existing_score = parts[3].strip()
        if not existing_score or existing_score == "/30 (知/絵/操)":
            parts[3] = format_topic_score_text(rec.get("topic_score"))

        # Col 4: 続編枠 — preserve existing non-empty value
        if not parts[4]:
            parts[4] = "〇" if rec.get("sequel_of") else "―"

        # Choose measurement snapshot: finalized 48h if present, otherwise latest preliminary
        s48 = (rec.get("snapshots") or {}).get("48h")
        latest = rec.get("latest")
        if s48:
            snap = s48
            views = snap.get("views")
            if views is not None:
                if snap.get("within_tolerance"):
                    parts[5] = f"{views:,}"
                else:
                    label = snap.get("timing_label") or f"実測{int(round(snap.get('elapsed_hours', 0)))}h"
                    parts[5] = f"{views:,} ({label})"
        elif latest:
            snap = latest
            views = snap.get("views")
            if views is not None:
                eh = int(round(snap.get("elapsed_hours", 0)))
                parts[5] = f"{views:,} (速報{eh}h)"
        else:
            snap = {}

        # Engagement & retention & stats columns (leave blank when unavailable; never fabricate)
        ev = snap.get("engaged_views")
        parts[6] = f"{ev:,}" if ev is not None else ""

        er = snap.get("engaged_rate_pct")
        parts[7] = f"{er:.1f}%" if er is not None else "%"

        avp = snap.get("avg_view_percentage")
        parts[8] = f"{avp:.1f}%" if avp is not None else "%"

        likes = snap.get("likes")
        parts[9] = f"{likes:,}" if likes is not None else ""

        lr = snap.get("like_rate_vs_engaged_pct")
        parts[10] = f"{lr:.2f}%" if lr is not None else "%"

        comments = snap.get("comments")
        parts[11] = f"{comments:,}" if comments is not None else ""

        sg = snap.get("subscribers_gained")
        parts[12] = f"{sg:+d}" if sg is not None else ""

        # Col 13: 動画ID
        vid = rec.get("video_id", "")
        if vid:
            parts[13] = f"`{vid}`"

        # Col 14: メモ — ALWAYS preserve existing manual text verbatim!
        # Rebuild row keeping exact 15 columns
        parts = parts[:15]
        lines[idx] = "| " + " | ".join(parts) + " |"

    # 3. Auto-fill weekly judgment sheet numeric bullets ONLY when all 7 days have 48h snapshots
    week1_metrics: dict[str, Any] | None = None
    cur_week_num: int | None = None
    cur_week_metrics: dict[str, Any] | None = None
    for idx, line in enumerate(lines):
        wm = re.match(r"^###\s+Week\s+(\d+)（Day\s+(\d+)[–-](\d+)）7日判定シート", line.strip())
        if wm:
            cur_week_num = int(wm.group(1))
            s_day = int(wm.group(2))
            e_day = int(wm.group(3))
            cur_week_metrics = _compute_week_metrics(videos_by_day, s_day, e_day)
            if cur_week_num == 1:
                week1_metrics = cur_week_metrics
            continue
        if line.startswith("---") or line.startswith("## "):
            cur_week_num = None
            cur_week_metrics = None
            continue
        if cur_week_metrics is None:
            continue

        m = cur_week_metrics
        is_w1 = cur_week_num == 1
        if line.startswith("- **集計日**："):
            date_str = m["latest_date"] or data.get("last_sync", {}).get("timestamp_jst", "")[:10]
            if date_str:
                lines[idx] = f"- **集計日**：`{date_str}`"
        elif line.startswith("- **エンゲージド率中央値**："):
            if m["er_median"] is not None:
                note = f"（{m['er_count']}/7本取得）" if m["er_count"] < 7 else ""
                if is_w1:
                    badge = _status_badge(m["er_median"] >= WEEK1_TARGETS["engaged_rate_pct"]) if m["er_count"] == 7 else "⬜ 未確定"
                    lines[idx] = f"- **エンゲージド率中央値**：`{m['er_median']:.1f}%`{note}（目標 45%以上 → 判定：{badge}）"
                else:
                    lines[idx] = f"- **エンゲージド率中央値**：`{m['er_median']:.1f}%`{note}"
            else:
                suffix = "（目標 45%以上 → 判定：⬜ 未取得）" if is_w1 else ""
                lines[idx] = f"- **エンゲージド率中央値**：未取得（Analytics API未許可）{suffix}"
        elif line.startswith("- **いいね率（対engagedViews）**："):
            if m["like_rate"] is not None:
                note = f"（{m['like_pair_count']}/7本取得）" if m["like_pair_count"] < 7 else ""
                if is_w1:
                    badge = _status_badge(m["like_rate"] >= WEEK1_TARGETS["like_rate_pct"]) if m["like_pair_count"] == 7 else "⬜ 未確定"
                    lines[idx] = f"- **いいね率（対engagedViews）**：`{m['like_rate']:.2f}%`{note}（目標 2.0%以上 → 判定：{badge}）"
                else:
                    lines[idx] = f"- **いいね率（対engagedViews）**：`{m['like_rate']:.2f}%`{note}"
            else:
                suffix = "（目標 2.0%以上 → 判定：⬜ 未取得）" if is_w1 else ""
                lines[idx] = f"- **いいね率（対engagedViews）**：未取得（Analytics API未許可）{suffix}"
        elif line.startswith("- **3,000回突破本数**："):
            if is_w1:
                badge = _status_badge(m["views_3k_count"] >= WEEK1_TARGETS["views_3k_count"])
                lines[idx] = f"- **3,000回突破本数**：`{m['views_3k_count']}本`（目標 1本以上 → 判定：{badge}）"
            else:
                lines[idx] = f"- **3,000回突破本数**：`{m['views_3k_count']}本`"
        elif line.startswith("- **登録者増（7日合計）**："):
            if m["subs_total"] is not None:
                note = f"（{m['sub_count']}/7本取得）" if m["sub_count"] < 7 else ""
                if is_w1:
                    badge = _status_badge(m["subs_total"] >= WEEK1_TARGETS["subscribers_gained"]) if m["sub_count"] == 7 else "⬜ 未確定"
                    lines[idx] = f"- **登録者増（7日合計）**：`{m['subs_total']:+d}人`{note}（目標 +30人以上 → 判定：{badge}）"
                else:
                    lines[idx] = f"- **登録者増（7日合計）**：`{m['subs_total']:+d}人`{note}"
            else:
                suffix = "（目標 +30人以上 → 判定：⬜ 未取得）" if is_w1 else ""
                lines[idx] = f"- **登録者増（7日合計）**：未取得（Analytics API未許可）{suffix}"

    # 4. Update top baseline table badges for Week 1 ONLY for available finalized metrics
    if week1_metrics is not None:
        for idx, line in enumerate(lines):
            if "| エンゲージド再生率中央値（`engagedViews / views`） |" in line and week1_metrics["er_median"] is not None and week1_metrics["er_count"] == 7:
                badge = _status_badge(week1_metrics["er_median"] >= WEEK1_TARGETS["engaged_rate_pct"])
                parts = [p.strip() for p in line.strip().strip("|").split("|")]
                if len(parts) == 4:
                    parts[3] = badge
                    lines[idx] = "| " + " | ".join(parts) + " |"
            elif "| いいね率（`likes / engagedViews`） |" in line and week1_metrics["like_rate"] is not None and week1_metrics["like_pair_count"] == 7:
                badge = _status_badge(week1_metrics["like_rate"] >= WEEK1_TARGETS["like_rate_pct"])
                parts = [p.strip() for p in line.strip().strip("|").split("|")]
                if len(parts) == 4:
                    parts[3] = badge
                    lines[idx] = "| " + " | ".join(parts) + " |"
            elif "| 再生数 3,000回超の動画本数 |" in line:
                badge = _status_badge(week1_metrics["views_3k_count"] >= WEEK1_TARGETS["views_3k_count"])
                parts = [p.strip() for p in line.strip().strip("|").split("|")]
                if len(parts) == 4:
                    parts[3] = badge
                    lines[idx] = "| " + " | ".join(parts) + " |"
            elif "| 週間登録者増 |" in line and week1_metrics["subs_total"] is not None and week1_metrics["sub_count"] == 7:
                badge = _status_badge(week1_metrics["subs_total"] >= WEEK1_TARGETS["subscribers_gained"])
                parts = [p.strip() for p in line.strip().strip("|").split("|")]
                if len(parts) == 4:
                    parts[3] = badge
                    lines[idx] = "| " + " | ".join(parts) + " |"

    updated = "\n".join(lines) + ("\n" if orig.endswith("\n") else "")
    return updated, updated != orig


def run_sync(args: argparse.Namespace) -> int:
    now_utc = dt.datetime.now(UTC)
    now_jst_str = _format_jst(now_utc)

    if args.render_only:
        data = load_existing_analytics()
        md_text, md_changed = update_analytics_markdown(data, ANALYTICS_LOG_MD)
        if md_changed and not args.dry_run:
            ANALYTICS_LOG_MD.write_text(md_text, encoding="utf-8")
            print(f"[RENDER] Updated {ANALYTICS_LOG_MD}")
        else:
            print(f"[RENDER] No changes needed for {ANALYTICS_LOG_MD} (changed={md_changed}, dry_run={args.dry_run})")
        return 0

    try:
        creds, auth_source = get_credentials(reauth=args.reauth)
    except Exception as exc:
        print(f"[ERROR] Authentication unavailable: {exc}", file=sys.stderr)
        print("[INFO] Continuing without updating analytics so daily game production is not blocked.")
        return 1 if args.strict else 0

    print(f"[AUTH] Loaded credentials via {auth_source}")
    catalog = load_catalog()
    meta_titles = load_metadata_titles()
    existing_data = load_existing_analytics()
    md_orig = ANALYTICS_LOG_MD.read_text(encoding="utf-8") if ANALYTICS_LOG_MD.exists() else ""
    md_rows = parse_existing_markdown_rows(md_orig)

    known_id_to_day: dict[str, int] = {}
    for d_str, rec in (existing_data.get("videos") or {}).items():
        vid = rec.get("video_id")
        d_int = _to_int(d_str)
        if vid and d_int is not None:
            known_id_to_day[vid] = d_int
    for d_int, row in md_rows.items():
        vid = row.get("video_id", "")
        if vid:
            known_id_to_day[vid] = d_int

    try:
        channel_info, fetched_videos = fetch_channel_and_videos(creds, set(known_id_to_day.keys()))
    except Exception as exc:
        print(f"[ERROR] YouTube Data API v3 failed: {exc}", file=sys.stderr)
        print("[INFO] Continuing without halting daily game production.")
        return 1 if args.strict else 0

    print(
        f"[DATA_API] ok=True channel={channel_info.get('title')!r} "
        f"({channel_info.get('channel_id')}) fetched_videos={len(fetched_videos)}"
    )

    assigned, unmatched = assign_videos_to_days(fetched_videos, known_id_to_day, meta_titles, catalog)
    assigned_video_ids = [v["video_id"] for v, _ in assigned.values()]

    # Determine earliest publication date for Analytics API startDate
    pub_dates = [v["published_at_utc"][:10] for v, _ in assigned.values() if v.get("published_at_utc")]
    start_date = min(pub_dates) if pub_dates else "2026-11-01"
    if start_date > "2026-11-01":
        start_date = "2026-11-01"
    end_date = now_utc.strftime("%Y-%m-%d")

    ana_ok, ana_reason, ana_rows, engaged_supported = fetch_analytics_metrics(
        creds, assigned_video_ids, start_date=start_date, end_date=end_date
    )
    print(
        f"[ANALYTICS_PROBE] ok={ana_ok} engaged_supported={engaged_supported} "
        f"rows={len(ana_rows)} reason={ana_reason or 'none'}"
    )

    # Cache per-endDate Analytics queries for historical snapshot enrichment
    historical_ana_cache: dict[str, dict[str, dict[str, Any]]] = {end_date: ana_rows}

    new_videos: dict[str, dict[str, Any]] = copy.deepcopy(existing_data.get("videos") or {})
    new_snapshots_summary: list[str] = []
    enriched_count = 0

    for day in sorted(assigned.keys()):
        video, match_method = assigned[day]
        vid = video["video_id"]
        pub_utc = _parse_iso_utc(video.get("published_at_utc"))
        elapsed_hours = round((now_utc - pub_utc).total_seconds() / 3600.0, 1) if pub_utc else 0.0

        cat_item = catalog.get(day, {})
        md_row = md_rows.get(day, {})
        existing_rec = new_videos.get(str(day), {})
        snapshots = copy.deepcopy(existing_rec.get("snapshots") or {"24h": None, "48h": None, "7d": None})

        # Determine topic_score (never guess!)
        topic_score = cat_item.get("topic_score")
        if topic_score is None:
            topic_score = existing_rec.get("topic_score")
        if topic_score is None:
            topic_score = "不明"

        # Determine concise title for table
        short_title = existing_rec.get("short_title") or md_row.get("title_summary") or strip_title_for_log(video.get("title", ""))

        ana_row = ana_rows.get(vid) if ana_ok else None
        created_buckets = apply_snapshot_buckets(
            snapshots=snapshots,
            elapsed_hours=elapsed_hours,
            video=video,
            fetched_at_jst=now_jst_str,
            analytics_row=ana_row,
            analytics_ok=ana_ok,
            analytics_reason=ana_reason,
            engaged_supported=engaged_supported,
        )
        for b in created_buckets:
            new_snapshots_summary.append(f"day{day:02d}:{b}")

        # Enrich missing Analytics API fields on existing snapshots (without altering Data API counts/timestamps)
        if ana_ok:
            for key, _ in MILESTONES:
                s = snapshots.get(key)
                if not isinstance(s, dict):
                    continue
                if s.get("engaged_views") is not None or (not engaged_supported and s.get("avg_view_percentage") is not None):
                    continue
                snap_end = end_date
                if not s.get("is_late_backfill") and s.get("fetched_at_jst"):
                    snap_dt = _parse_iso_utc(s["fetched_at_jst"])
                    if snap_dt:
                        snap_end = min(end_date, snap_dt.astimezone(UTC).strftime("%Y-%m-%d"))
                if snap_end not in historical_ana_cache:
                    h_ok, _, h_rows, h_eng = fetch_analytics_metrics(
                        creds, [vid], start_date=start_date, end_date=snap_end
                    )
                    if h_ok:
                        historical_ana_cache[snap_end] = h_rows
                        engaged_supported = engaged_supported and h_eng
                    else:
                        historical_ana_cache[snap_end] = {}
                target_row = historical_ana_cache.get(snap_end, {}).get(vid)
                if enrich_existing_snapshot_analytics(s, target_row, engaged_supported):
                    enriched_count += 1

        latest_snap = build_snapshot_dict(
            video=video,
            fetched_at_jst=now_jst_str,
            elapsed_hours=elapsed_hours,
            analytics_row=ana_row,
            analytics_ok=ana_ok,
            analytics_reason=ana_reason,
            engaged_supported=engaged_supported,
        )

        new_videos[str(day)] = {
            "day": day,
            "video_id": vid,
            "title": video.get("title", ""),
            "short_title": short_title,
            "published_at_utc": video.get("published_at_utc", ""),
            "published_at_jst": video.get("published_at_jst", ""),
            "published_date_jst": video.get("published_date_jst", ""),
            "privacy_status": video.get("privacy_status", ""),
            "topic_score": topic_score,
            "sequel_of": cat_item.get("sequel_of") or existing_rec.get("sequel_of"),
            "match_method": match_method,
            "latest": latest_snap,
            "snapshots": snapshots,
        }

    # Preserve sorted key order by integer day
    sorted_videos = {str(k): new_videos[str(k)] for k in sorted((int(x) for x in new_videos.keys()))}

    new_data: dict[str, Any] = {
        "schema_version": 1,
        "channel": {
            **channel_info,
            "updated_at_jst": now_jst_str,
        },
        "last_sync": {
            "timestamp_jst": now_jst_str,
            "auth_source": auth_source,
            "data_api_ok": True,
            "analytics_api_ok": ana_ok,
            "analytics_api_reason": ana_reason,
            "engaged_views_supported": engaged_supported if ana_ok else None,
            "matched_days_count": len(assigned),
            "unmatched_count": len(unmatched),
        },
        "videos": sorted_videos,
        "unmatched_videos": unmatched,
    }

    old_norm = _strip_volatile_fields(existing_data)
    new_norm = _strip_volatile_fields(new_data)
    json_changed = (not ANALYTICS_JSON.exists()) or args.force_write or (old_norm != new_norm)

    md_text, md_changed = update_analytics_markdown(new_data, ANALYTICS_LOG_MD)

    print(
        f"[SUMMARY] matched_days={len(assigned)} unmatched={len(unmatched)} "
        f"new_snapshots={len(new_snapshots_summary)} ({', '.join(new_snapshots_summary[:12]) or 'none'}) "
        f"enriched={enriched_count} json_changed={json_changed} md_changed={md_changed}"
    )
    for d in range(32, 39):
        rec = sorted_videos.get(str(d))
        if rec:
            lat = rec.get("latest") or {}
            print(
                f"  Day {d}: id={rec['video_id']} pub={rec['published_date_jst']} "
                f"elapsed={lat.get('elapsed_hours')}h views={lat.get('views')} "
                f"likes={lat.get('likes')} comments={lat.get('comments')} "
                f"engaged={lat.get('engaged_views')} score={rec.get('topic_score')} "
                f"match={rec.get('match_method')}"
            )
    if unmatched:
        print(f"[UNMATCHED] {len(unmatched)} video(s):")
        for u in unmatched[:15]:
            print(f"  - {u['video_id']} ({u.get('privacy_status')}, views={u.get('views')}) {u.get('reason')}: {u.get('title','')[:60]}")

    if args.dry_run:
        print("[DRY_RUN] Files were NOT written.")
        return 0

    if json_changed:
        ANALYTICS_JSON.write_text(json.dumps(new_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"[WRITE] Updated {ANALYTICS_JSON}")
    else:
        print(f"[SKIP] No substantive change for {ANALYTICS_JSON}")

    if md_changed:
        ANALYTICS_LOG_MD.write_text(md_text, encoding="utf-8")
        print(f"[WRITE] Updated {ANALYTICS_LOG_MD}")
    else:
        print(f"[SKIP] No change for {ANALYTICS_LOG_MD}")

    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Update YouTube Shorts analytics log (analytics.json & ANALYTICS_LOG.md)")
    parser.add_argument("--dry-run", action="store_true", help="Fetch and display summary without writing files")
    parser.add_argument("--force-write", action="store_true", help="Write analytics.json even if only timestamps changed")
    parser.add_argument("--strict", action="store_true", help="Exit non-zero on API or auth failure")
    parser.add_argument("--reauth", action="store_true", help="Interactive local PC OAuth flow including yt-analytics.readonly")
    parser.add_argument("--render-only", action="store_true", help="Regenerate ANALYTICS_LOG.md from existing analytics.json only")
    return parser


if __name__ == "__main__":
    raise SystemExit(run_sync(build_parser().parse_args()))
