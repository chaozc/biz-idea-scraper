import os
import sys

from dotenv import load_dotenv
from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from analyzer import extract_business_ideas
from scraper import fetch_comments

load_dotenv()

if not os.environ.get("ANTHROPIC_API_KEY"):
    print("ERROR: ANTHROPIC_API_KEY not set. Create a .env file with your key.")
    sys.exit(1)

app = FastAPI(title="Biz Idea Scraper")
templates = Jinja2Templates(directory="templates")
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})


@app.post("/scrape", response_class=HTMLResponse)
async def scrape(request: Request, url: str = Form(...), timeframe: str = Form("month")):
    try:
        thread_data = fetch_comments(url, timeframe=timeframe)

        if not thread_data["comments"]:
            return templates.TemplateResponse(
                "index.html",
                {"request": request, "error": "No comments found in this thread."},
            )

        result = extract_business_ideas(
            thread_data["post_title"],
            thread_data["post_body"],
            thread_data["comments"],
        )

        # Build comment ID → Reddit permalink map
        comment_links = {}
        for c in thread_data["comments"]:
            if c.get("id") and c.get("thread_permalink"):
                comment_links[c["id"]] = (
                    f"https://www.reddit.com{c['thread_permalink']}?comment={c['id']}"
                )

        return templates.TemplateResponse(
            "results.html",
            {
                "request": request,
                "result": result,
                "title": thread_data["post_title"],
                "url": url,
                "num_comments": len(thread_data["comments"]),
                "total_comments": thread_data["num_comments"],
                "subreddit": thread_data["subreddit"],
                "comment_links": comment_links,
            },
        )
    except (ValueError, RuntimeError) as e:
        return templates.TemplateResponse(
            "index.html", {"request": request, "error": str(e)}
        )
    except Exception as e:
        return templates.TemplateResponse(
            "index.html", {"request": request, "error": f"Analysis failed: {e}"}
        )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)
