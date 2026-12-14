from datetime import date
from pydantic import BaseModel, Field, HttpUrl, field_validator


class AnalyzeRequest(BaseModel):
    url: HttpUrl
    competitor_urls: list[HttpUrl] = Field(default_factory=list, max_length=5)
    business_name: str | None = Field(default=None, max_length=200)
    business_address: str | None = Field(default=None, max_length=500)
    business_phone: str | None = Field(default=None, max_length=50)
    business_location: str | None = Field(default=None, max_length=200)


class TechnicalAuditRequest(BaseModel):
    url: HttpUrl


class ResolveIssueRequest(BaseModel):
    resolved: bool


class PerformanceRequest(BaseModel):
    site_url: str = Field(min_length=1, max_length=2048)
    start_date: date
    end_date: date

    @field_validator("end_date")
    @classmethod
    def end_not_before_start(cls, value: date, info):
        start = info.data.get("start_date")
        if start and value < start:
            raise ValueError("End date must be on or after start date.")
        return value


class ContentCalendarRequest(BaseModel):
    topics: list[str] = Field(min_length=1, max_length=30)
    first_publish_date: date
    interval_days: int = Field(gt=0, le=365)
