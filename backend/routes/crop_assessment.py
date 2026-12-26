from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Request, Response, UploadFile
from pydantic import ValidationError

from backend.models.crop_assessment import AssessmentInput, CropAssessment
from backend.routes.api import chat_errors
from backend.routes.assistant import owned_farm
from backend.routes.transcription import transcribe_upload
from backend.services.crop_assessment import (
    MEDIA_LIMIT, InvalidCropImage, InvalidVisionResult, make_assessment, prepare_image, read_visible_signs,
)

router = APIRouter(prefix="/farm", tags=["crop symptom assessment"])


@router.post("/crop-assessment", response_model=CropAssessment)
def assess_crop(
    request: Request,
    response: Response,
    details: Annotated[str, Form(max_length=8000)],
    image: Annotated[UploadFile | None, File()] = None,
    audio: Annotated[UploadFile | None, File()] = None,
):
    with owned_farm(request):
        pass
    try:
        form = AssessmentInput.model_validate_json(details)
    except ValidationError:
        raise HTTPException(422, "Review the crop, stage, affected part, duration, field conditions and consent.") from None
    if image is None and audio is None and not form.description:
        raise HTTPException(422, "Provide a photo or describe the symptoms.")
    photo = None
    if image is not None:
        data = image.file.read(MEDIA_LIMIT + 1)
        if len(data) > MEDIA_LIMIT:
            raise HTTPException(413, "The photo must be no larger than 8 MiB.")
        try:
            photo = prepare_image(data)
        except InvalidCropImage as error:
            raise HTTPException(422, str(error)) from None
    transcript = None
    voice_unavailable = False
    if audio is not None:
        if (audio.size or 0) > MEDIA_LIMIT:
            raise HTTPException(413, "The recording must be no larger than 8 MiB.")
        try:
            transcript = transcribe_upload(audio, None, multilingual=True).transcript.strip()[:1000] or None
        except HTTPException as error:
            if error.status_code < 500 or (photo is None and not form.description):
                raise
            voice_unavailable = True
        if not transcript and not photo and not form.description:
            raise HTTPException(422, "No speech was recognized. Record again or type the symptoms.")
        voice_unavailable = voice_unavailable or transcript is None
    visual = None
    image_unavailable = False
    if photo:
        try:
            with chat_errors():
                visual = read_visible_signs(photo)
        except (InvalidVisionResult, HTTPException):
            image_unavailable = True
    response.headers.update({"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})
    result = make_assessment(form, visual, transcript)
    result.image_unavailable = image_unavailable
    result.voice_unavailable = voice_unavailable
    return result
