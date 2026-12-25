# Crop profitability estimates

Compare groundnut, red gram, and millets using the same farm area and production unit. Select kilograms, quintals, or tonnes. Enter yield and selling price in that unit. Changing the unit does not convert values already entered.

| Result | Formula |
| --- | --- |
| Expected total production | Area in acres × expected yield per acre |
| Estimated total revenue | Expected production × assumed selling price per unit |
| Base cultivation cost | Area in acres × cultivation cost per acre |
| Total cultivation cost | Base cultivation cost + additional expenses for the whole area |
| Estimated profit or loss | Estimated total revenue − total cultivation cost. A negative result is a loss. |
| Return on cultivation cost | Estimated profit or loss ÷ total cultivation cost × 100. Undefined at zero cost. |
| Break-even selling price | Total cultivation cost ÷ expected production. Undefined at zero production. |

Python uses decimal arithmetic. Revenue and base cost are rounded to the nearest paise, with half a paise rounded up, before subtracting costs from revenue. Return is rounded to two decimal places. Break-even price is rounded up to the nearest paise to give a quoted price that covers the estimated cost before any revenue rounding.

`POST /api/profitability/compare` accepts `area_acres`, a `unit` of `kg`, `quintal`, or `tonne`, and one to three distinct `crops`. Each crop has an ID, estimated yield per acre, assumed selling price per unit, cultivation cost per acre, and additional expenses. Decimal values are sent and returned as strings. Undefined results are returned as JSON `null`. No market data is fetched.

The last successful comparison is saved in the current browser. SQLite expense totals are shown separately for reference. They are only reflected in an estimate if the farmer puts those amounts into the assumptions.
