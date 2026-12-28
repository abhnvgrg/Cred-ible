from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import ValidationError

from ..auth import get_current_user
from ..fixtures import parsed_personas
from ..schemas.parse import ParsePersonasResponse, ParseRequest, ParseResponse
from ..statements import read_statement

router = APIRouter(prefix="/parse", tags=["statement-parser"])

SUPPORTED_STATEMENT_EXTENSIONS = {".pdf", ".csv"}


def _field_error(field: str, message: str) -> list[dict[str, str | list[str]]]:
    return [{"loc": ["body", field], "msg": message, "type": "value_error"}]


@router.post("/statement", response_model=ParseResponse)
async def parse_statement_endpoint(
    file: UploadFile = File(...),
    borrower_name: str = Form(...),
    employment_type: str = Form(...),
    gst_applicable: bool = Form(...),
    loan_amount_requested: int = Form(...),
    _: dict = Depends(get_current_user),
) -> ParseResponse:
    try:
        request = ParseRequest(
            borrower_name=borrower_name,
            employment_type=employment_type,
            gst_applicable=gst_applicable,
            loan_amount_requested=loan_amount_requested,
        )
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors()) from exc

    if not file.filename:
        raise HTTPException(status_code=422, detail=_field_error("file", "Missing statement file name."))

    extension = Path(file.filename).suffix.lower()
    if extension not in SUPPORTED_STATEMENT_EXTENSIONS:
        raise HTTPException(
            status_code=422,
            detail=_field_error("file", f"Unsupported format '{extension}'. Upload a PDF or CSV bank statement."),
        )

    content = await file.read()
    if not content:
        raise HTTPException(status_code=422, detail=_field_error("file", "Uploaded statement file is empty."))

    try:
        return read_statement(file.filename, content, request)
    except ValueError as exc:  # ParserError is one of these
        raise HTTPException(status_code=422, detail=_field_error("file", str(exc))) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=422,
            detail=_field_error("file", f"Unexpected error during statement parsing: {exc}"),
        ) from exc


@router.get("/personas", response_model=ParsePersonasResponse)
async def parse_personas_endpoint() -> ParsePersonasResponse:
    return ParsePersonasResponse(personas=list(parsed_personas().values()))
