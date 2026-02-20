from typing import List, Optional
from uuid import UUID
from datetime import date

from pydantic import BaseModel


class PipelineFunnelItem(BaseModel):
    stage: str
    count: int


class CategoryBreakdownItem(BaseModel):
    category: str
    count: int


class ScrapeActivityItem(BaseModel):
    date: str
    jobs_count: int


class MyLeadItem(BaseModel):
    id: UUID
    name: str
    business_type: str
    district: str
    stage: str
    priority: str
    next_action_date: Optional[date] = None


class OverdueActionItem(BaseModel):
    id: UUID
    name: str
    business_type: str
    next_action: Optional[str]
    next_action_date: date
    stage: str
    assigned_to_name: Optional[str] = None


class DashboardResponse(BaseModel):
    pipeline_funnel: List[PipelineFunnelItem]
    leads_by_category: List[CategoryBreakdownItem]
    scrape_activity: List[ScrapeActivityItem]
    my_leads: List[MyLeadItem]
    overdue_actions: List[OverdueActionItem]
    total_leads: int
    total_enriched: int
