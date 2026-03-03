from __future__ import annotations
from typing import List, Optional, Literal, Dict, Any
from pydantic import BaseModel, Field, ConfigDict

EmploymentType = Literal["FT", "PT", "INT", "CONTRACT", "UNKNOWN"]

class ExperienceItem(BaseModel):
    company: Optional[str] = None
    title: Optional[str] = None
    location: Optional[str] = None
    start_date: Optional[str] = None  # ISO-like 2024-08 or free text
    end_date: Optional[str] = None    # ISO-like 2024-12 or Present
    employment_type: EmploymentType = "UNKNOWN"
    bullets: List[str] = Field(default_factory=list)

class EducationItem(BaseModel):
    institution: Optional[str] = None
    degree: Optional[str] = None
    major: Optional[str] = None
    gpa: Optional[str] = None
    graduation_date: Optional[str] = None
    courses: List[str] = Field(default_factory=list)

class ProjectItem(BaseModel):
    name: Optional[str] = None
    link: Optional[str] = None
    bullets: List[str] = Field(default_factory=list)

class ParsedResume(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    location: Optional[str] = None

    linkedin: Optional[str] = None
    github: Optional[str] = None
    portfolio: Optional[str] = None
    extra_links: List[str] = Field(default_factory=list)

    experience: List[ExperienceItem] = Field(default_factory=list)
    education: List[EducationItem] = Field(default_factory=list)
    projects: List[ProjectItem] = Field(default_factory=list)

    skills: List[str] = Field(default_factory=list)
    coursework: List[str] = Field(default_factory=list)

    parser_metadata: Dict[str, Any] = Field(default_factory=dict)
