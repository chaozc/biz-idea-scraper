from typing import Literal

from pydantic import BaseModel


class ConversationSnippet(BaseModel):
    quote: str
    comment_id: str  # Reddit comment ID for linking


class BusinessIdea(BaseModel):
    title: str
    target_user: str
    problems: list[str]
    snippets: list[ConversationSnippet]
    hotness: Literal["High", "Medium", "Low"]
    comment_count: int  # how many comments discuss this idea
    solutions: list[str]
    summary: str


class AnalysisResult(BaseModel):
    thread_summary: str
    ideas: list[BusinessIdea]  # ordered from hottest to coldest
