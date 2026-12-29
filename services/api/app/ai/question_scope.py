"""Read the store and the period a person means out of an ordinary Vietnamese question."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
import re
import unicodedata

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.organization.models import OrgLocation

DEFAULT_PERIOD_DAYS = 30

_STORE_PREFIX_RE = re.compile(r"^(?:co so|chi nhanh|cua hang|sieu thi)\s+")
_ALL_STORES_RE = re.compile(
    r"\b(toan chuoi|toan he thong|ca chuoi|tat ca (?:cac )?(?:co so|chi nhanh|cua hang)"
    r"|(?:cac|tung|moi|5|nam) (?:co so|chi nhanh|cua hang)|(?:co so|chi nhanh|cua hang) nao)\b"
)
_LAST_N_DAYS_RE = re.compile(r"\b(\d{1,3}) ngay (?:qua|gan day|gan nhat|vua qua|vua roi|tro lai)\b")
_LAST_WEEK_RE = re.compile(r"\b(?:tuan (?:qua|nay|roi|vua qua|vua roi|gan day)|(?:mot|1) tuan qua)\b")
_LAST_MONTH_OF_DAYS_RE = re.compile(r"\b(?:thang (?:qua|vua qua|vua roi)|(?:mot|1) thang qua)\b")
_NAMED_MONTH_RE = re.compile(r"\bthang (\d{1,2})(?:\s*(?:/|nam)\s*(\d{4}))?\b")
_WHOLE_HISTORY_RE = re.compile(r"\b(tu truoc den nay|toan bo thoi gian|tu dau den nay)\b")


@dataclass(frozen=True)
class QuestionPlace:
    location_id: str
    code: str
    name: str
    is_store: bool = True


def fold(text: str) -> str:
    """Lower case without tone marks, so "pho xom" and "Phố Xốm" read the same."""
    decomposed = unicodedata.normalize("NFD", text.casefold().replace("đ", "d"))
    return " ".join("".join(ch for ch in decomposed if not unicodedata.combining(ch)).split())


def load_question_places(session: Session, *, source_namespace: str) -> list[QuestionPlace]:
    return [
        QuestionPlace(str(public_id), str(code), str(name), kind == "STORE")
        for public_id, code, name, kind in session.execute(
            select(
                OrgLocation.public_id, OrgLocation.location_code, OrgLocation.location_name, OrgLocation.location_type
            )
            .where(OrgLocation.source_namespace == source_namespace, OrgLocation.status == "ACTIVE")
            .order_by(OrgLocation.id)
        )
    ]


def stores_named_in(question: str, places: Sequence[QuestionPlace]) -> list[QuestionPlace]:
    text = fold(question)
    named = []
    for place in places:
        if not place.is_store:
            continue
        short_name = _STORE_PREFIX_RE.sub("", fold(place.name))
        words = [word for word in (short_name, fold(place.code)) if len(word) >= 3]
        if any(re.search(rf"(?<!\w){re.escape(word)}(?!\w)", text) for word in words):
            named.append(place)
    return named


def asks_about_every_store(question: str) -> bool:
    return bool(_ALL_STORES_RE.search(fold(question)))


def _month(year: int, month: int, last_day: date) -> tuple[date, date] | None:
    if not 1 <= month <= 12:
        return None
    start = date(year, month, 1)
    following = date(year + month // 12, month % 12 + 1, 1)
    if start > last_day:
        return None
    return start, min(following - timedelta(days=1), last_day)


def period_named_in(question: str, last_day: date) -> tuple[date | None, date | None] | None:
    """The period in the question, counted back from the last day with sales; None when it names none."""
    text = fold(question)

    def back(days: int) -> tuple[date, date]:
        return last_day - timedelta(days=max(1, days) - 1), last_day

    if _WHOLE_HISTORY_RE.search(text):
        return None, None
    if found := _LAST_N_DAYS_RE.search(text):
        return back(int(found.group(1)))
    if re.search(r"\bhom nay\b", text):
        return last_day, last_day
    if re.search(r"\bhom qua\b", text):
        yesterday = last_day - timedelta(days=1)
        return yesterday, yesterday
    if _LAST_WEEK_RE.search(text):
        return back(7)
    if re.search(r"\btuan truoc\b", text):
        return last_day - timedelta(days=13), last_day - timedelta(days=7)
    if _LAST_MONTH_OF_DAYS_RE.search(text):
        return back(30)
    if re.search(r"\bthang nay\b", text):
        return last_day.replace(day=1), last_day
    if re.search(r"\bthang truoc\b", text):
        before = last_day.replace(day=1) - timedelta(days=1)
        return before.replace(day=1), before
    if re.search(r"\bquy nay\b", text):
        return date(last_day.year, (last_day.month - 1) // 3 * 3 + 1, 1), last_day
    if re.search(r"\bnam nay\b", text):
        return date(last_day.year, 1, 1), last_day
    if found := _NAMED_MONTH_RE.search(text):
        month = int(found.group(1))
        year = int(found.group(2)) if found.group(2) else last_day.year - (1 if month > last_day.month else 0)
        return _month(year, month, last_day)
    return None
