from pydantic import BaseModel


class SimilarTitleOut(BaseModel):
    id: int
    title_text: str
    status: str
    year_label: str
    similarity_pct: float
