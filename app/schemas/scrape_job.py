from datetime import datetime
from typing import Optional, List
from uuid import UUID

from pydantic import BaseModel


class ScrapeJobCreate(BaseModel):
    source: str = "openstreetmap"
    categories: List[str]
    district: Optional[str] = None
    search_query: Optional[str] = None


class ScrapeJobResponse(BaseModel):
    id: UUID
    triggered_by: UUID
    triggered_by_name: Optional[str] = None
    source: str
    search_query: str
    categories: List[str]
    district: Optional[str]
    status: str
    leads_found: int
    duplicates_skipped: int
    enrichment_success: int
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    error_log: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True
