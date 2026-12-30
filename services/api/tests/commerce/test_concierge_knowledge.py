"""The shopping assistant knows the whole public shop, and nothing of its internal figures."""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal

import pytest

from app.modules.commerce import concierge_service
from app.modules.commerce.closed_loop_service import reset_closed_loop_rate_limits
from app.modules.commerce.concierge_knowledge import INTERNAL_ANSWER_VI, parse_price_range, read_question, topics_of
from tests.commerce.conftest import CommerceTestEnv
from tests.commerce.test_decision_closed_loop_storefront import _assert_no_cost_or_margin_leak, _parse_sse, _seed_product


@pytest.mark.parametrize(
    "message",
    [
        "Doanh thu tháng này của shop bao nhiêu",
        "giá vốn gạo ST25",
        "gia nhap cua hop sua nay",
        "nhà cung cấp mì Hảo Hảo là ai",
        "shop lãi bao nhiêu một hộp",
        "lợi nhuận năm nay thế nào",
        "hôm nay bán được bao nhiêu",
    ],
)
def test_internal_questions_are_recognised(message: str) -> None:
    assert read_question(message).is_internal


@pytest.mark.parametrize(
    "message",
    ["còn lại bao nhiêu hộp sữa", "gia nhập thành viên thế nào", "giá gốc trước khi giảm là bao nhiêu", "shop trả tiền lại thế nào", "món nào bán chạy nhất"],
)
def test_everyday_questions_are_not_mistaken_for_internal_ones(message: str) -> None:
    assert not read_question(message).is_internal


def test_superlatives_and_subjects() -> None:
    whole_shop = read_question("muón hàng đắt nhất của shop là gì")
    assert (whole_shop.sort, whole_shop.terms) == ("price_desc", ())
    milk = read_question("sữa nào rẻ nhất")
    assert (milk.sort, milk.terms) == ("price_asc", ("sua",))
    assert read_question("bánh kẹo Nhật Bản").terms[-2:] == ("nhat", "ban")
    follow_up = read_question("loại nào rẻ hơn?", ["có sữa chua không"])
    assert (follow_up.sort, follow_up.terms) == ("price_asc", ("sua", "chua"))


def test_goods_that_look_like_everyday_words_without_accents() -> None:
    assert read_question("trà nào rẻ nhất").terms == ("tra",)
    assert read_question("shop có dầu ăn không").spelled == ("dầu", "ăn")
    assert read_question("co sua chua khong").terms == ("sua", "chua")
    assert read_question("shop trả hàng thế nào").terms == ()


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("đồ ăn vặt dưới 50k", (None, 50_000)),
        ("trên 200.000đ có gì", (200_000, None)),
        ("từ 50k đến 100k", (50_000, 100_000)),
        ("quà tết tầm 1,5 triệu", (None, 1_500_000)),
        ("sữa hộp 180ml", (None, None)),
    ],
)
def test_price_range(message: str, expected: tuple[int | None, int | None]) -> None:
    assert parse_price_range(message) == expected


def test_topics() -> None:
    assert topics_of("shop có mấy cơ sở, mở cửa mấy giờ") == ["stores"]
    assert topics_of("phí ship thế nào") == ["delivery"]
    assert topics_of("có mã giảm giá không") == ["vouchers"]


class _Provider:
    """Stands in for the language model; keeps the prompts it was given."""

    def __init__(self, reply: str | None) -> None:
        self.reply = reply
        self.prompts: list[str] = []

    @property
    def is_configured(self) -> bool:
        return self.reply is not None

    def stream_insight(self, system_prompt: str, user_prompt: str, *, max_output_tokens: int | None = None) -> Iterator[str]:
        assert max_output_tokens and max_output_tokens >= 1200, "short limits cut answers off mid-sentence"
        self.prompts.append(user_prompt)
        yield self.reply or ""


def _ask(env: CommerceTestEnv, monkeypatch: pytest.MonkeyPatch, message: str, reply: str | None) -> tuple[str, list[str], dict, _Provider]:
    provider = _Provider(reply)
    monkeypatch.setattr(concierge_service, "get_concierge_provider", lambda _s: provider)
    response = env.client.post("/api/v1/storefront/concierge/chat/stream", json={"message": message, "location_id": env.loc_a_pub})
    assert response.status_code == 200, response.text
    _assert_no_cost_or_margin_leak(response.text)
    events = _parse_sse(response.text)
    text = "".join(data["text"] for name, data in events if name == "delta")
    skus = [item["sku"] for item in next(data for name, data in events if name == "products")["items"]]
    return text, skus, events[-1][1], provider


def test_concierge_knows_the_whole_shop(commerce_env: CommerceTestEnv, monkeypatch: pytest.MonkeyPatch) -> None:
    reset_closed_loop_rate_limits()
    env = commerce_env
    _seed_product(env, sku="MB-01", name="Sữa bột Optipro lon 850g", price_vnd=Decimal("1490000"), cost_vnd=Decimal("1234567"))
    _seed_product(env, sku="SM-01", name="Sữa tươi tiệt trùng hộp 180ml", price_vnd=Decimal("8000"), cost_vnd=Decimal("5432"))
    _seed_product(env, sku="NH-01", name="Viên cà ri Nhật Bản hộp 92g", price_vnd=Decimal("56000"), cost_vnd=Decimal("43210"))
    _seed_product(env, sku="HET-01", name="Nồi áp suất 5 lít", price_vnd=Decimal("2500000"), stock_loc_a=0, stock_loc_b=4)

    # "đắt nhất" used to find "Nhật Bản": both are "nhat" without accents.
    text, skus, done, provider = _ask(env, monkeypatch, "muón hàng đắt nhất của shop là gì", None)
    assert skus[0] == "MB-01"
    assert "1.490.000 đ" in text and text.startswith("Những món có giá cao nhất")
    assert done["grounding_status"] == "DETERMINISTIC_FALLBACK" and provider.prompts == []

    _text, skus, _done, _provider = _ask(env, monkeypatch, "sữa nào rẻ nhất", None)
    assert skus[0] == "SM-01" and "NH-01" not in skus

    # The model gets shop facts and rankings with every question, and never a cost price.
    _text, skus, _done, provider = _ask(env, monkeypatch, "có nồi áp suất không", "Cơ sở này đang hết nồi áp suất.\n[[SKUS:]]")
    prompt = provider.prompts[0]
    assert skus == []
    assert "GIÁ CAO NHẤT" in prompt and "cơ sở bán trực tuyến" in prompt and "Phí giao hàng" in prompt
    assert "Nồi áp suất 5 lít (còn ở cơ sở khác)" in prompt and "HET-01" not in prompt
    for secret in ("1234567", "1.234.567", "5432", "5.432", "43210", "43.210"):
        assert secret not in prompt

    # A product named from the shop-wide ranking is a valid card even if it did not match the question.
    _text, skus, _done, _provider = _ask(env, monkeypatch, "gợi ý món cao cấp", "Bạn xem sữa bột nhé.\n[[SKUS:MB-01,KHONG-CO]]")
    assert skus == ["MB-01"]

    # Internal figures: a fixed answer, and the model is not even asked.
    text, skus, done, provider = _ask(env, monkeypatch, "doanh thu tháng này bao nhiêu, giá vốn sữa bột?", "Doanh thu là 5 tỷ")
    assert (text, skus, provider.prompts) == (INTERNAL_ANSWER_VI, [], [])
    assert done["grounding_status"] == "INTERNAL_DATA_REFUSED"

    # Shop questions are answered without product cards when the model is unavailable.
    text, skus, _done, _provider = _ask(env, monkeypatch, "shop có mấy cơ sở, mở cửa mấy giờ", None)
    assert skus == [] and "mở cửa" in text
