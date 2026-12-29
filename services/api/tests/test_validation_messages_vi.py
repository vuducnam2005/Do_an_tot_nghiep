"""Input errors reach the shop and the admin site as text, so every one of them is Vietnamese."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import Enum
import re
from typing import Literal

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict, Field, field_validator
import pytest

from app.core.errors import register_exception_handlers


class _Size(Enum):
    SMALL = "S"


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(default="abc", min_length=3, max_length=5, pattern="^[a-z]+$")
    units: int = Field(default=1, ge=1, le=9)
    price: Decimal = Field(default=Decimal(1), gt=0, lt=100)
    rate: float = 1.0
    active: bool = True
    day: date = date(2026, 1, 1)
    kind: Literal["A", "B"] = "A"
    size: _Size = _Size.SMALL
    tags: list[str] = Field(default=["x"], min_length=1, max_length=2)
    reason: str = "ok"

    @field_validator("reason")
    @classmethod
    def _reason(cls, value: str) -> str:
        if value == "bad":
            raise ValueError("Lý do chưa hợp lệ.")
        return value


@pytest.fixture(scope="module")
def client() -> TestClient:
    app = FastAPI()
    register_exception_handlers(app)

    @app.post("/x")
    def _x(body: _Body) -> str:
        return body.name

    @app.get("/need")
    def _need(q: str) -> str:
        return q

    return TestClient(app)


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ({"name": "ab"}, "body.name: Cần ít nhất 3 ký tự."),
        ({"name": "abcdef"}, "body.name: Không được quá 5 ký tự."),
        ({"name": "ABC"}, "body.name: Chưa đúng định dạng."),
        ({"name": 5}, "body.name: Cần nhập chữ."),
        ({"units": 0}, "body.units: Giá trị phải từ 1 trở lên."),
        ({"units": 10}, "body.units: Giá trị không được quá 9."),
        ({"units": "x"}, "body.units: Cần nhập số nguyên."),
        ({"units": 1.5}, "body.units: Cần nhập số nguyên."),
        ({"price": 0}, "body.price: Giá trị phải lớn hơn 0."),
        ({"price": 100}, "body.price: Giá trị phải nhỏ hơn 100."),
        ({"price": "x"}, "body.price: Cần nhập số hợp lệ."),
        ({"rate": "x"}, "body.rate: Cần nhập số."),
        ({"active": "x"}, "body.active: Cần chọn có hoặc không."),
        ({"day": "x"}, "body.day: Ngày giờ không hợp lệ."),
        ({"kind": "C"}, "body.kind: Giá trị không nằm trong danh sách cho phép."),
        ({"size": "L"}, "body.size: Giá trị không nằm trong danh sách cho phép."),
        ({"tags": []}, "body.tags: Cần ít nhất 1 mục."),
        ({"tags": ["a", "b", "c"]}, "body.tags: Không được quá 2 mục."),
        ({"tags": "x"}, "body.tags: Giá trị không hợp lệ."),
        ({"reason": "bad"}, "body.reason: Lý do chưa hợp lệ."),
        ({"other": 1}, "body.other: Thông tin này không được hỗ trợ."),
    ],
)
def test_input_errors_are_vietnamese(client: TestClient, body: dict[str, object], expected: str) -> None:
    response = client.post("/x", json=body)
    assert response.status_code == 422
    assert response.json()["details"] == [expected]


def test_missing_and_broken_input(client: TestClient) -> None:
    assert client.get("/need").json()["details"] == ["query.q: Thiếu thông tin bắt buộc."]
    broken = client.post("/x", content="{", headers={"Content-Type": "application/json"}).json()
    assert re.fullmatch(r"body\.\d+: Nội dung gửi lên không đúng định dạng\.", broken["details"][0])
