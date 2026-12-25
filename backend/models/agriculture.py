from pydantic import BaseModel, Field, HttpUrl


class SourceReference(BaseModel):
    id: str
    title: str
    institution: str
    url: HttpUrl


class AgriculturalAdvice(BaseModel):
    reply: str
    sources: list[SourceReference] = Field(default_factory=list)
