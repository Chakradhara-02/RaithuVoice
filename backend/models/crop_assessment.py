from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from backend.models.agriculture import SourceReference
from backend.models.farm import InputModel

Crop = Literal["groundnut", "red_gram", "finger_millet", "pearl_millet", "millet", "other"]
Stage = Literal["seedling", "vegetative", "flowering", "filling", "mature", "unknown"]
Part = Literal["leaves", "stem", "roots", "pods_or_head", "whole_plant", "unknown"]
Severity = Literal["few", "patches", "spreading", "widespread", "unknown"]
Moisture = Literal["dry", "moist", "waterlogged", "unknown"]
Language = Literal["en-IN", "te-IN"]
Sign = Literal[
    "leaf_spots", "grey_center_spots", "yellowing", "webbed_leaves", "feeding_holes",
    "wilting", "dark_stem", "leafy_heads", "downy_growth", "mottling",
]
Evidence = Literal["photo", "reported", "both"]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=700)]


class AssessmentInput(InputModel):
    crop: Crop
    stage: Stage
    part: Part
    duration_days: Annotated[int, Field(ge=0, le=365)]
    distribution: Severity
    soil_moisture: Moisture
    field_conditions: Note = ""
    description: Note = ""
    language: Language = "te-IN"
    consent: Literal[True]


class VisibleSigns(InputModel):
    photo_quality: Literal["clear", "limited", "unusable"]
    plant_visible: bool
    signs: list[Sign] = Field(max_length=6)


class Observation(InputModel):
    label: str
    evidence: Evidence


class PossibleCause(InputModel):
    label: str
    why_consider: str
    source_id: str


class CropAssessment(InputModel):
    uncertainty: Literal["insufficient", "limited", "preliminary"]
    summary: str
    image_quality: Literal["clear", "limited", "unusable"] | None = None
    observations: list[Observation]
    possible_causes: list[PossibleCause]
    next_observations: list[str]
    guidance: list[str]
    seek_local_help: bool
    sources: list[SourceReference]
    transcript: str | None = None
    image_unavailable: bool = False
    voice_unavailable: bool = False
