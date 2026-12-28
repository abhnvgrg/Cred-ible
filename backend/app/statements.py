"""From a bank statement file to everything the app knows about the borrower."""

from __future__ import annotations

from dataclasses import asdict

from .cash_flow import read_cash_flow
from .parsers import parse_statement_file
from .parsers.evidence import build_borrower_signals
from .schemas.parse import DataQualityAuditResponse, ParsedSignals, ParseRequest, ParseResponse


def read_statement(filename: str, content: bytes, request: ParseRequest) -> ParseResponse:
    """Raises ParserError, or another ValueError, with a message for the user."""
    parsed = parse_statement_file(filename=filename, content=content, borrower_name=request.borrower_name)
    borrower, notes = build_borrower_signals(
        parsed.transactions,
        parsed.parsed_signals,
        borrower_name=request.borrower_name,
        employment_type=request.employment_type,
        gst_applicable=request.gst_applicable,
    )
    borrower.cash_flow = read_cash_flow(
        parsed.transactions,
        borrower_name=request.borrower_name,
        loan_requested_inr=request.loan_amount_requested,
    )
    return ParseResponse(
        parsed_signals=ParsedSignals(**parsed.parsed_signals),
        detected_bank=parsed.detected_bank,
        statement_months=parsed.statement_months,
        confidence_score=parsed.confidence_score,
        low_history_warning=parsed.low_history_warning,
        income_undetectable=parsed.income_undetectable,
        upi_inactive=parsed.upi_inactive,
        parser_warnings=[*parsed.parser_warnings, *notes],
        borrower_signals=borrower,
        data_quality_audit=DataQualityAuditResponse(**asdict(parsed.data_quality_audit)),
    )
