from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP, localcontext

from backend.models.profitability import ComparisonInput, ComparisonResult, CropAssumptions, CropEstimate

PAISE = Decimal("0.01")
PERCENT = Decimal("100")


def calculate_crop(area: Decimal, assumptions: CropAssumptions) -> CropEstimate:
    with localcontext() as context:
        context.prec = 40
        production = area * Decimal(assumptions.yield_per_acre)
        revenue = (production * Decimal(assumptions.price_per_unit_rupees)).quantize(
            PAISE, rounding=ROUND_HALF_UP
        )
        base_cost = (area * Decimal(assumptions.cost_per_acre_rupees)).quantize(
            PAISE, rounding=ROUND_HALF_UP
        )
        total_cost = base_cost + Decimal(assumptions.additional_expenses_rupees)
        profit = revenue - total_cost
        return_percent = (
            (profit / total_cost * PERCENT).quantize(PAISE, rounding=ROUND_HALF_UP)
            if total_cost else None
        )
        break_even = (
            (total_cost / production).quantize(PAISE, rounding=ROUND_CEILING)
            if production else None
        )
        return CropEstimate(
            crop=assumptions.crop,
            production=production,
            revenue_rupees=revenue,
            base_cultivation_cost_rupees=base_cost,
            total_cultivation_cost_rupees=total_cost,
            profit_rupees=profit,
            return_percent=return_percent,
            break_even_price_rupees=break_even,
        )


def calculate_comparison(request: ComparisonInput) -> ComparisonResult:
    area = Decimal(request.area_acres)
    crops = [calculate_crop(area, assumptions) for assumptions in request.crops]
    return ComparisonResult(
        area_acres=area, unit=request.unit, crops=crops,
        highest_profit_rupees=max(estimate.profit_rupees for estimate in crops),
    )
