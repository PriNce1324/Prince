"""Meta Graph API publisher for the daily Instagram + Facebook shop posts.

Official Facebook/Instagram Graph API only (no browser automation):

  Instagram : POST /{ig-user-id}/media  ->  POST /{ig-user-id}/media_publish
  Facebook  : POST /{page-id}/feed      (clickable Linktree URL in the message)

Credentials come from config.json / environment variables — see README.
Everything degrades gracefully: a platform without credentials is reported as
`skipped`, never as a silent success.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

DEFAULT_GRAPH_VERSION = "v21.0"
REQUEST_TIMEOUT = 60


class GraphError(RuntimeError):
    """Graph API returned a non-2xx payload."""


def graph_request(
    path: str,
    params: dict[str, Any],
    token: str,
    version: str = DEFAULT_GRAPH_VERSION,
) -> dict:
    """POST a form-encoded Graph API request and return the decoded JSON."""
    url = f"https://graph.facebook.com/{version}/{path.lstrip('/')}"
    payload = urllib.parse.urlencode({**params, "access_token": token}).encode()
    request = urllib.request.Request(url, data=payload, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:
            body = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:  # Graph API errors come as HTTP 4xx
        detail = exc.read().decode("utf-8", errors="replace")
        raise GraphError(f"POST {path} -> HTTP {exc.code}: {detail[:600]}") from exc
    except urllib.error.URLError as exc:
        raise GraphError(f"POST {path} -> network error: {exc}") from exc
    if isinstance(body, dict) and body.get("error"):
        raise GraphError(f"POST {path} -> {json.dumps(body['error'])[:600]}")
    return body


def publish_instagram(
    *,
    ig_user_id: str,
    image_url: str,
    caption: str,
    token: str,
    version: str = DEFAULT_GRAPH_VERSION,
) -> dict:
    """Two-step IG publishing: create media container, then publish it."""
    container = graph_request(
        f"{ig_user_id}/media",
        {"image_url": image_url, "caption": caption},
        token,
        version,
    )
    creation_id = container.get("id")
    if not creation_id:
        raise GraphError(f"Instagram media container missing id: {container}")
    published = graph_request(
        f"{ig_user_id}/media_publish",
        {"creation_id": creation_id},
        token,
        version,
    )
    return {"id": published.get("id", ""), "container_id": creation_id}


def publish_facebook(
    *,
    page_id: str,
    message: str,
    link: str,
    token: str,
    version: str = DEFAULT_GRAPH_VERSION,
) -> dict:
    """Post to a Facebook Page feed with a clickable link."""
    params: dict[str, Any] = {"message": message}
    if link:
        params["link"] = link
    published = graph_request(f"{page_id}/feed", params, token, version)
    return {"id": published.get("id", ""), "post_id": published.get("post_id", "")}


def _meta_config(config: dict) -> dict:
    meta = dict(config.get("meta") or {})
    # Environment variables win over the file (CI secrets use this path).
    import os

    meta["access_token"] = os.environ.get("META_ACCESS_TOKEN") or meta.get("access_token") or ""
    meta["page_id"] = os.environ.get("META_PAGE_ID") or meta.get("page_id") or ""
    meta["instagram_business_account_id"] = (
        os.environ.get("META_IG_USER_ID")
        or meta.get("instagram_business_account_id")
        or ""
    )
    meta["graph_version"] = (
        os.environ.get("META_GRAPH_VERSION") or meta.get("graph_version") or DEFAULT_GRAPH_VERSION
    )
    return meta


def publish_social(
    post: dict,
    config: dict,
    *,
    dry_run: bool = False,
    only: str = "all",
) -> list[dict]:
    """Publish the daily post to Instagram and/or Facebook.

    Returns one result dict per platform: {platform, status, detail}
    with status in {published, skipped, failed}.
    """
    meta = _meta_config(config)
    token = meta.get("access_token") or ""
    version = meta.get("graph_version") or DEFAULT_GRAPH_VERSION
    image_url = meta.get("default_image_url") or ""
    results: list[dict] = []

    def skipped(platform: str, reason: str) -> dict:
        return {"platform": platform, "status": "skipped", "detail": reason}

    # ---- Instagram -------------------------------------------------------
    if only in ("all", "instagram", "social"):
        ig_id = meta.get("instagram_business_account_id") or ""
        if not token or not ig_id:
            results.append(skipped("instagram", "META_ACCESS_TOKEN / META_IG_USER_ID not configured"))
        elif not post.get("instagram"):
            results.append(skipped("instagram", "no caption generated"))
        elif dry_run:
            results.append({
                "platform": "instagram",
                "status": "dry-run",
                "detail": f"would post image={image_url or '(none)'} chars={len(post['instagram'])}",
            })
        elif not image_url:
            results.append(skipped("instagram", "no image URL (set meta.default_image_url or image_url)"))
        else:
            try:
                published = publish_instagram(
                    ig_user_id=ig_id,
                    image_url=image_url,
                    caption=post["instagram"],
                    token=token,
                    version=version,
                )
                results.append({
                    "platform": "instagram",
                    "status": "published",
                    "detail": published["id"],
                })
            except GraphError as exc:
                results.append({"platform": "instagram", "status": "failed", "detail": str(exc)})

    # ---- Facebook --------------------------------------------------------
    if only in ("all", "facebook", "social"):
        page_id = meta.get("page_id") or ""
        if not token or not page_id:
            results.append(skipped("facebook", "META_ACCESS_TOKEN / META_PAGE_ID not configured"))
        elif not post.get("facebook"):
            results.append(skipped("facebook", "no caption generated"))
        elif dry_run:
            results.append({
                "platform": "facebook",
                "status": "dry-run",
                "detail": f"would post link={post.get('linktree_url', '')} chars={len(post['facebook'])}",
            })
        else:
            try:
                published = publish_facebook(
                    page_id=page_id,
                    message=post["facebook"],
                    link=post.get("linktree_url", ""),
                    token=token,
                    version=version,
                )
                results.append({
                    "platform": "facebook",
                    "status": "published",
                    "detail": published["id"],
                })
            except GraphError as exc:
                results.append({"platform": "facebook", "status": "failed", "detail": str(exc)})

    return results
