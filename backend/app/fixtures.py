"""Three invented borrowers. Their statements go through the same code as an uploaded file."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .schemas import BorrowerSignalInput
from .schemas.parse import ParsePersonaSet, ParseRequest
from .statements import read_statement

_FIXTURES = Path(__file__).resolve().parent / "fixtures"


@dataclass(frozen=True)
class DemoBorrower:
    id: str
    profile: str
    statement: str
    request: ParseRequest


DEMO_BORROWERS = (
    DemoBorrower(
        id="raju",
        profile="Vegetable vendor",
        statement="raju_sbi.csv",
        request=ParseRequest(
            borrower_name="Raju", employment_type="self_employed", gst_applicable=False, loan_amount_requested=60_000
        ),
    ),
    DemoBorrower(
        id="priya",
        profile="Freelance designer",
        statement="priya_hdfc.csv",
        request=ParseRequest(
            borrower_name="Priya", employment_type="freelance", gst_applicable=False, loan_amount_requested=200_000
        ),
    ),
    DemoBorrower(
        id="mohammed",
        profile="Small shop owner",
        statement="mohammed_icici.csv",
        request=ParseRequest(
            borrower_name="Mohammed", employment_type="self_employed", gst_applicable=True, loan_amount_requested=300_000
        ),
    ),
)


@lru_cache(maxsize=1)
def parsed_personas() -> dict[str, ParsePersonaSet]:
    return {
        demo.id: ParsePersonaSet(
            **demo.request.model_dump(),
            response=read_statement(demo.statement, (_FIXTURES / demo.statement).read_bytes(), demo.request),
        )
        for demo in DEMO_BORROWERS
    }


def load_personas() -> dict[str, BorrowerSignalInput]:
    return {name: persona.response.borrower_signals for name, persona in parsed_personas().items()}
