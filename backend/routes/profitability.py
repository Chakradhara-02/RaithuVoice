from fastapi import APIRouter

from backend.models.profitability import ComparisonInput, ComparisonResult
from backend.services.profitability import calculate_comparison

router = APIRouter(prefix="/profitability")


@router.post("/compare")
def compare_crops(request: ComparisonInput) -> ComparisonResult:
    return calculate_comparison(request)
