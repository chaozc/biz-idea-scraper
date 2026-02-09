import anthropic

from models import AnalysisResult

SYSTEM_PROMPT = """\
You are a business analyst identifying startup ideas from Reddit discussions. Be concise.

Given a Reddit thread with comments (each tagged with a comment_id), extract distinct \
business ideas discussed or implied by commenters.

Rules:
1. Only extract ideas grounded in the conversation. Do not invent.
2. Each idea must be distinct.
3. For snippets, use EXACT quotes and include the comment_id from the tagged comment.
4. hotness: "High" = many commenters discussing it, "Medium" = several, "Low" = 1-2 mentions.
5. comment_count: the actual number of comments related to this idea.
6. Keep summaries to 1 sentence. Keep problems and solutions short (1 line each).
7. Order ideas from hottest to coldest.
8. If no business ideas found, return empty ideas list."""

MAX_CHARS = 400_000


def format_comments(post_title: str, post_body: str, comments: list[dict]) -> str:
    """Format scraped data into text for Claude, including comment IDs."""
    lines = [f"# Thread: {post_title}"]
    if post_body:
        lines.append(f"\n## Original Post:\n{post_body}")
    lines.append(f"\n## Comments ({len(comments)} total):\n")
    for c in comments:
        indent = "  " * c["depth"]
        lines.append(f"{indent}[comment_id:{c['id']}] {c['author']} [score:{c['score']}]:")
        lines.append(f"{indent}  {c['body']}")
        lines.append("")
    return "\n".join(lines)


def extract_business_ideas(
    post_title: str, post_body: str, comments: list[dict]
) -> AnalysisResult:
    """Send comments to Claude and get structured business ideas back."""
    text = format_comments(post_title, post_body, comments)
    if len(text) > MAX_CHARS:
        text = text[:MAX_CHARS] + "\n\n[... remaining comments truncated ...]"

    client = anthropic.Anthropic()
    response = client.messages.parse(
        model="claude-haiku-4-5-20251001",
        max_tokens=4096,
        system=SYSTEM_PROMPT,
        messages=[
            {
                "role": "user",
                "content": f"Analyze this Reddit thread and extract business ideas:\n\n{text}",
            }
        ],
        output_format=AnalysisResult,
    )

    return response.parsed_output
