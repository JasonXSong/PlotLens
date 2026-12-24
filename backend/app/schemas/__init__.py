from typing import Optional

from pydantic import BaseModel


# ---------- Book ----------
class BookCreate(BaseModel):
    title: str
    author: Optional[str] = None
    description: Optional[str] = None


class BookUpdate(BaseModel):
    title: Optional[str] = None
    author: Optional[str] = None
    cover: Optional[str] = None
    description: Optional[str] = None


class BookRead(BaseModel):
    id: str
    title: str
    author: Optional[str] = None
    cover: Optional[str] = None
    description: Optional[str] = None
    chapter_count: int = 0
    created_at: str
    updated_at: str


# ---------- Chapter ----------
class ChapterRead(BaseModel):
    id: str
    book_id: str
    idx: int
    chapter_no: Optional[str] = None
    title: Optional[str] = None
    word_count: int
    needs_fix: bool


class ChapterContent(BaseModel):
    content: str


class ChapterUpdate(BaseModel):
    title: Optional[str] = None
    content: Optional[str] = None
    needs_fix: Optional[bool] = None


# ---------- Summary ----------
class ChapterSummaryData(BaseModel):
    chapter_no: int
    title: str
    summary: str
    key_turning_points: list[str] = []
    foreshadowing: list[str] = []
    characters_involved: list[str] = []
    next_hint: str = ""


class RangeSummaryData(BaseModel):
    start_idx: int
    end_idx: int
    summary: str
    key_turning_points: list[str] = []
    foreshadowing: list[str] = []
    characters_involved: list[str] = []
    next_hint: str = ""


class SummarizeRequest(BaseModel):
    chapter_ids: Optional[list[str]] = None
    start_idx: Optional[int] = None
    end_idx: Optional[int] = None


# ---------- Model config ----------
class ModelConfigUpdate(BaseModel):
    provider: str
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    model_name: str


class ModelConfigRead(BaseModel):
    provider: str
    api_key: Optional[str] = None  # 脱敏：仅回显是否已配置
    base_url: Optional[str] = None
    model_name: str
    is_active: bool


class ModelTestRequest(BaseModel):
    provider: Optional[str] = None


class ModelTestResponse(BaseModel):
    ok: bool
    message: str


# ---------- Task ----------
class TaskRead(BaseModel):
    id: str
    type: str
    status: str
    progress: float
    error: Optional[str] = None


# ---------- Character ----------
class CharacterCreate(BaseModel):
    name: str
    aliases: Optional[list[str]] = None


class CharacterRead(BaseModel):
    id: str
    book_id: str
    name: str
    aliases: list[str] = []
    first_appearance_idx: Optional[int] = None
    description: Optional[str] = None


class CharacterAnalyzeRequest(BaseModel):
    character_id: str
    start_idx: int
    end_idx: int


class CharacterUpdate(BaseModel):
    name: Optional[str] = None
    aliases: Optional[list[str]] = None
    description: Optional[str] = None


class CharacterExtractRequest(BaseModel):
    start_idx: Optional[int] = None
    end_idx: Optional[int] = None


class CharacterExtractItem(BaseModel):
    name: str
    aliases: list[str] = []
    first_appearance_idx: Optional[int] = None
    description: str = ""


class CharacterExtractResult(BaseModel):
    characters: list[CharacterExtractItem] = []


class ProfileData(BaseModel):
    personality_traits: list[str] = []
    beliefs: list[str] = []
    behavior_patterns: list[str] = []
    goals: list[str] = []


class EvidenceItem(BaseModel):
    chapter: int = 0
    quote: str
    trait: str


class ChapterEvidence(BaseModel):
    quote: str
    trait: str


class ChapterProfileData(BaseModel):
    """单章的人物性格档案。"""

    chapter: int = 0
    personality_traits: list[str] = []
    beliefs: list[str] = []
    behavior_patterns: list[str] = []
    goals: list[str] = []
    evidence: list[ChapterEvidence] = []


class ChangeItem(BaseModel):
    dimension: str
    before: str
    after: str
    reason: str = ""
    trigger_chapters: list[int] = []
    change_type: str = "enrichment"  # transformation | enrichment


class CharacterAnalysisData(BaseModel):
    character: str
    verdict: str = "enrichment"  # transformation | enrichment（程序判定）
    profile: ProfileData = ProfileData()
    evidence: list[EvidenceItem] = []
    changes: list[ChangeItem] = []
    summary: str = ""


# ---------- Branch ----------
class BranchSettings(BaseModel):
    context_chapters: int = 20
    constraint: str = "reference"  # reference | strict
    target_words: int = 10000


class BranchCreateRequest(BaseModel):
    anchor_type: str  # chapter | plot
    anchor_chapter_id: Optional[str] = None
    anchor_plot_desc: Optional[str] = None
    premise: str
    settings: BranchSettings = BranchSettings()


class BranchContinueRequest(BaseModel):
    premise: str
    settings: Optional[BranchSettings] = None
