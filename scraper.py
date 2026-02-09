import re
from urllib.parse import urlparse, urlunparse

import httpx

HEADERS = {"User-Agent": "biz-idea-scraper/1.0"}

# Matches /r/<subreddit>/comments/<id>/...
THREAD_PATTERN = re.compile(
    r"^https?://(www\.|old\.|new\.)?reddit\.com/r/\w+/comments/\w+"
)
# Matches /r/<subreddit> (with optional trailing sort like /hot, /top, etc.)
SUBREDDIT_PATTERN = re.compile(
    r"^https?://(www\.|old\.|new\.)?reddit\.com/r/\w+(/\w+)?/?(\?.*)?$"
)

POSTS_PER_PAGE = 100  # Reddit's max per request


def _normalize_url(url: str) -> str:
    """Normalize any Reddit URL to use www.reddit.com, strip query/fragment/.json."""
    parsed = urlparse(url.strip())
    path = parsed.path.rstrip("/")
    if path.endswith(".json"):
        path = path[: -len(".json")]
    return urlunparse(("https", "www.reddit.com", path, "", "", ""))


def _get_json(url: str, timeout: float = 15.0) -> dict | list:
    """Fetch a Reddit .json endpoint and return parsed data."""
    response = httpx.get(url, headers=HEADERS, timeout=timeout, follow_redirects=True)
    if response.status_code == 429:
        raise RuntimeError("Reddit rate-limited us. Wait a moment and try again.")
    if response.status_code == 404:
        raise RuntimeError("Not found on Reddit. Check the URL.")
    response.raise_for_status()
    try:
        return response.json()
    except Exception:
        raise RuntimeError(
            "Could not parse Reddit response. The page may be private or removed."
        )


def detect_url_type(url: str) -> str:
    """Return 'thread', 'subreddit', or raise ValueError."""
    url = url.strip()
    if THREAD_PATTERN.match(url):
        return "thread"
    if SUBREDDIT_PATTERN.match(url):
        return "subreddit"
    raise ValueError(
        "Unrecognized Reddit URL. Supported formats:\n"
        "  - Thread: https://www.reddit.com/r/<subreddit>/comments/<id>/...\n"
        "  - Subreddit: https://www.reddit.com/r/<subreddit>"
    )


def fetch_thread(url: str) -> dict:
    """Fetch a single Reddit thread and its comments.

    Returns dict with keys: post_title, post_body, post_score,
    num_comments, subreddit, comments (flat list).
    """
    base_url = _normalize_url(url)
    json_url = f"{base_url}.json?limit=500&depth=10&sort=top&raw_json=1"
    data = _get_json(json_url)

    post = data[0]["data"]["children"][0]["data"]
    comment_listing = data[1]["data"]["children"]

    comments: list[dict] = []
    _walk_comments(comment_listing, comments)

    permalink = post.get("permalink", "")
    for c in comments:
        c["thread_permalink"] = permalink

    return {
        "post_title": post.get("title", ""),
        "post_body": post.get("selftext", ""),
        "post_score": post.get("score", 0),
        "num_comments": post.get("num_comments", 0),
        "subreddit": post.get("subreddit", ""),
        "comments": comments,
    }


TIMEFRAME_LABELS = {
    "hour": "past hour",
    "day": "past 24 hours",
    "week": "past week",
    "month": "past month",
    "year": "past year",
    "all": "all time",
}


def fetch_subreddit(url: str, timeframe: str = "month") -> dict:
    """Fetch top posts from a subreddit and scrape comments from each.

    Returns the same shape as fetch_thread but aggregates across posts.
    """
    base_url = _normalize_url(url)
    # Strip trailing sort paths like /hot, /top — we'll force /top
    base_url = re.sub(r"/(hot|new|rising|top|controversial)$", "", base_url)

    # Paginate through all available posts
    posts: list[dict] = []
    after = None
    while True:
        listing_url = f"{base_url}/top.json?t={timeframe}&limit={POSTS_PER_PAGE}&raw_json=1"
        if after:
            listing_url += f"&after={after}"
        data = _get_json(listing_url)
        batch = data["data"]["children"]
        if not batch:
            break
        posts.extend(batch)
        after = data["data"].get("after")
        if not after:
            break

    if not posts:
        raise RuntimeError("No posts found in this subreddit.")

    subreddit = posts[0]["data"].get("subreddit", "")
    all_comments: list[dict] = []
    post_summaries: list[str] = []
    total_num_comments = 0

    for post_item in posts:
        p = post_item["data"]
        permalink = p.get("permalink", "")
        if not permalink:
            continue

        thread_url = f"https://www.reddit.com{permalink}.json?limit=100&depth=5&sort=top&raw_json=1"
        try:
            thread_data = _get_json(thread_url)
        except RuntimeError:
            continue

        comment_listing = thread_data[1]["data"]["children"]
        thread_comments: list[dict] = []
        _walk_comments(comment_listing, thread_comments)

        # Tag each comment with its source thread
        for c in thread_comments:
            c["from_post"] = p.get("title", "")
            c["thread_permalink"] = permalink

        all_comments.extend(thread_comments)
        total_num_comments += p.get("num_comments", 0)
        post_summaries.append(f"- {p.get('title', '')} ({p.get('score', 0)} upvotes)")

    return {
        "post_title": f"r/{subreddit} — {len(post_summaries)} posts ({TIMEFRAME_LABELS.get(timeframe, timeframe)})",
        "post_body": "Posts analyzed:\n" + "\n".join(post_summaries),
        "post_score": 0,
        "num_comments": total_num_comments,
        "subreddit": subreddit,
        "comments": all_comments,
    }


def fetch_comments(url: str, timeframe: str = "month") -> dict:
    """Smart entry point: detects URL type and fetches accordingly."""
    url_type = detect_url_type(url)
    if url_type == "thread":
        return fetch_thread(url)
    else:
        return fetch_subreddit(url, timeframe=timeframe)


def _walk_comments(children: list, result: list[dict]) -> None:
    """Recursively walk the Reddit comment tree, skipping 'more' stubs."""
    for child in children:
        if child.get("kind") != "t1":
            continue
        c = child["data"]
        result.append(
            {
                "author": c.get("author", "[deleted]"),
                "body": c.get("body", ""),
                "score": c.get("score", 0),
                "depth": c.get("depth", 0),
                "id": c.get("id", ""),
                "parent_id": c.get("parent_id", ""),
            }
        )
        replies = c.get("replies")
        if replies and isinstance(replies, dict):
            _walk_comments(replies["data"]["children"], result)
