from datetime import datetime, date
from typing import Optional, List
from uuid import UUID

from pydantic import BaseModel


class ContactResponse(BaseModel):
    id: UUID
    name: Optional[str]
    role: Optional[str]
    email: Optional[str]
    phone: Optional[str]
    linkedin_url: Optional[str]
    is_primary: bool
    is_manually_overridden: bool

    class Config:
        from_attributes = True


class ContactCreate(BaseModel):
    name: Optional[str] = None
    role: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    linkedin_url: Optional[str] = None
    is_primary: bool = False


class ContactUpdate(BaseModel):
    name: Optional[str] = None
    role: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    linkedin_url: Optional[str] = None
    is_primary: Optional[bool] = None


class SocialProfileResponse(BaseModel):
    id: UUID
    platform: str
    url: str
    followers: Optional[int]
    rating: Optional[float]
    review_count: Optional[int]
    last_checked_at: datetime

    class Config:
        from_attributes = True


class ProductInterestResponse(BaseModel):
    id: UUID
    product_type: str
    fit_score: int
    is_manually_overridden: bool
    notes: Optional[str]

    class Config:
        from_attributes = True


class ProductInterestInput(BaseModel):
    product_type: str
    fit_score: int = 3
    notes: Optional[str] = None


class PipelineResponse(BaseModel):
    id: UUID
    stage: str
    assigned_to: Optional[UUID]
    assigned_to_name: Optional[str] = None
    priority: str
    next_action: Optional[str]
    next_action_date: Optional[date]
    stage_changed_at: datetime

    class Config:
        from_attributes = True


class PipelineUpdate(BaseModel):
    stage: Optional[str] = None
    assigned_to: Optional[UUID] = None
    priority: Optional[str] = None
    next_action: Optional[str] = None
    next_action_date: Optional[date] = None


class ActivityResponse(BaseModel):
    id: UUID
    activity_type: str
    description: str
    created_by: UUID
    created_by_name: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class ActivityCreate(BaseModel):
    activity_type: str
    description: str


class BusinessResponse(BaseModel):
    id: UUID
    name: str
    business_type: str
    address: str
    district: str
    postal_code: str
    latitude: Optional[float]
    longitude: Optional[float]
    phone: Optional[str]
    website: Optional[str]
    source_url: Optional[str]
    source: str
    enrichment_status: str
    scraped_at: datetime
    created_at: datetime

    class Config:
        from_attributes = True


class BusinessDetailResponse(BusinessResponse):
    contacts: List[ContactResponse] = []
    social_profiles: List[SocialProfileResponse] = []
    product_interests: List[ProductInterestResponse] = []
    pipeline: Optional[PipelineResponse] = None
    activities: List[ActivityResponse] = []


class BusinessUpdate(BaseModel):
    name: Optional[str] = None
    business_type: Optional[str] = None


class BusinessListResponse(BaseModel):
    id: UUID
    name: str
    business_type: str
    district: str
    postal_code: str
    website: Optional[str]
    enrichment_status: str
    source: str
    pipeline_stage: Optional[str] = None
    assigned_to_name: Optional[str] = None
    priority: Optional[str] = None
    next_action_date: Optional[date] = None
    fit_score: Optional[int] = None
    created_at: datetime

    class Config:
        from_attributes = True


class PaginatedBusinessResponse(BaseModel):
    items: List[BusinessListResponse]
    total: int
    page: int
    page_size: int
    total_pages: int
