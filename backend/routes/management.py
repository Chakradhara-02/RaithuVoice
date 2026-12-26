import sqlite3
from datetime import date
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from backend.models.management import LanguagePreference, SeasonPlots
from backend.models.finance import ConfirmedSale, PaymentDraft, SaleDraft, SeasonProduction
from backend.routes.farm import RecordID, Records
from backend.services.farm_management import COLLECTIONS, Collection, FarmManagement
from backend.services.finance import Finance

router = APIRouter(prefix="/farm", tags=["farm management"])


def register_collection(name: str, spec: Collection):
    model = spec.model

    def list_records(records: Records, limit: Annotated[int, Query(ge=1, le=200)] = 50,
                     offset: Annotated[int, Query(ge=0, le=2**63 - 1)] = 0):
        return FarmManagement(records).list(spec, limit, offset)

    def create(body: model, records: Records):
        if name == "income" and body.sale_id is not None:
            raise HTTPException(422, "Confirm a crop sale payment on the sale's payments endpoint.")
        return save(records, body)

    def read(record_id: RecordID, records: Records):
        return FarmManagement(records).get(spec, record_id)

    def update(record_id: RecordID, body: model, records: Records):
        return save(records, body, record_id)

    def delete(record_id: RecordID, records: Records):
        FarmManagement(records).delete(spec, record_id)

    def save(records, body, record_id=None):
        try:
            return FarmManagement(records).save(spec, body, record_id)
        except sqlite3.IntegrityError as error:
            if error.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_UNIQUE:
                raise HTTPException(409, "A record with this name already exists.") from None
            raise

    collection = "/" + name
    item = collection + "/{record_id}"
    for verb, path, endpoint, status in (
        ("GET", collection, list_records, 200), ("POST", collection, create, 201),
        ("GET", item, read, 200), ("PUT", item, update, 200),
        ("DELETE", item, delete, 204),
    ):
        if name == "sales" and verb == "POST":
            continue
        router.add_api_route(path, endpoint, methods=[verb], status_code=status,
                             name=f"{endpoint.__name__}_{name}")


for resource, collection in COLLECTIONS.items():
    register_collection(resource, collection)


@router.get("/expense-categories")
def expense_categories(records: Records):
    return [dict(row) for row in records.db.execute("SELECT * FROM expense_categories ORDER BY code")]


@router.get("/pending-payments")
def pending_payments(records: Records):
    return FarmManagement(records).pending_payments()


@router.get("/reports/financial")
def financial_report(records: Records):
    return FarmManagement(records).financial_report()


@router.post("/sales/quote")
def quote_sale(body: SaleDraft, records: Records):
    return Finance(records).quote(body)


@router.post("/sales/confirm", status_code=201)
@router.post("/sales", status_code=201)
def confirm_sale(body: ConfirmedSale, records: Records):
    return Finance(records).confirm(body.sale, body.request_id)


@router.get("/sales-ledger")
def sale_ledger(records: Records, limit: Annotated[int, Query(ge=1, le=100)] = 25,
                offset: Annotated[int, Query(ge=0, le=2**63 - 1)] = 0):
    return Finance(records).sales(limit, offset)


@router.get("/sales/{record_id}/payments")
def sale_payments(record_id: RecordID, records: Records):
    return Finance(records).payments(record_id)


@router.post("/sales/{record_id}/payments", status_code=201)
def confirm_payment(record_id: RecordID, body: PaymentDraft, records: Records):
    return Finance(records).payment(record_id, body)


@router.get("/reports/actual")
def actual_report(records: Records, start_on: date | None = None, end_on: date | None = None):
    if start_on and end_on and start_on > end_on:
        raise HTTPException(422, "The start date must be on or before the end date.")
    return Finance(records).actual(start_on, end_on)


@router.put("/seasons/{season_id}/production", response_model=SeasonProduction)
def update_production(season_id: RecordID, body: SeasonProduction, records: Records):
    return Finance(records).production(season_id, body)


@router.get("/seasons/{season_id}/plots", response_model=SeasonPlots)
def season_plots(season_id: RecordID, records: Records):
    return FarmManagement(records).season_plots(season_id)


@router.put("/seasons/{season_id}/plots", response_model=SeasonPlots)
def set_season_plots(season_id: RecordID, plots: SeasonPlots, records: Records):
    return FarmManagement(records).save_season_plots(season_id, plots.plot_ids)


@router.get("/language-preference", response_model=LanguagePreference)
def language_preference(records: Records):
    return FarmManagement(records).language()


@router.put("/language-preference", response_model=LanguagePreference)
def set_language_preference(preference: LanguagePreference, records: Records):
    return FarmManagement(records).save_language(preference.language)
