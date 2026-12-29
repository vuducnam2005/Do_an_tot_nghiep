"""Vietnam-time (UTC+7) Delivery & Pickup Time-Slot computation and strict checkout validation."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppServiceError
from app.modules.commerce.models import CommerceStoreConfig
from app.modules.commerce.schemas import (
    PublicDeliveryTimeSlot,
    PublicStoreTimeSlotsResponse,
)
from app.modules.organization.models import OrgLocation
from app.modules.sales.profiles import resolve_sales_source_profile

VIETNAM_TZ = timezone(timedelta(hours=7))

_DISABLED_PAST_VI = "Đã qua khung giờ"


def _parse_hhmm(raw: str | None, default_hhmm: str) -> tuple[str, int]:
    text = (raw or default_hhmm).strip()
    try:
        parts = text.split(":")
        hh = int(parts[0])
        mm = int(parts[1])
        if 0 <= hh <= 23 and 0 <= mm <= 59:
            return f"{hh:02d}:{mm:02d}", hh * 60 + mm
    except Exception:
        pass
    parts = default_hhmm.split(":")
    hh, mm = int(parts[0]), int(parts[1])
    return default_hhmm, hh * 60 + mm


def build_store_time_slots(
    *,
    location: OrgLocation,
    store_config: CommerceStoreConfig | None,
    now: datetime | None = None,
) -> PublicStoreTimeSlotsResponse:
    now_vn = (now or datetime.now(timezone.utc)).astimezone(VIETNAM_TZ)
    today_vn = now_vn.date()
    tomorrow_vn = today_vn + timedelta(days=1)
    now_min = now_vn.hour * 60 + now_vn.minute

    open_str, open_min = _parse_hhmm(store_config.open_time_hhmm if store_config else None, "08:00")
    close_str, close_min = _parse_hhmm(store_config.close_time_hhmm if store_config else None, "21:00")
    cutoff_str, cutoff_min = _parse_hhmm(store_config.order_cutoff_hhmm if store_config else None, "19:30")
    prep_min = int(store_config.prep_time_minutes) if store_config is not None else 30

    slots: list[PublicDeliveryTimeSlot] = []

    # 1. Express 2h (Today) — requires before order cutoff AND enough time before closing
    express_ok = (now_min <= cutoff_min) and (now_min + prep_min + 90 <= close_min) and (now_min >= max(0, open_min - 60))
    slots.append(
        PublicDeliveryTimeSlot(
            slot_date=today_vn.isoformat(),
            day_label_vi="Hôm nay",
            slot_code="EXPRESS_2H",
            label_vi="Giao nhanh trong 2 giờ",
            window_text="Dự kiến trong 2 giờ",
            is_express=True,
            available=express_ok,
            disabled_reason_vi=None if express_ok else _DISABLED_PAST_VI,
        )
    )

    windows = (
        ("MORNING_08_11", "Sáng", "08:00–11:00", 8 * 60, 11 * 60),
        ("AFTERNOON_14_17", "Chiều", "14:00–17:00", 14 * 60, 17 * 60),
        ("EVENING_16_19", "Tối", "16:00–19:00", 16 * 60, 19 * 60),
    )

    # 2. Today fixed windows
    for code, _period, win_txt, start_m, end_m in windows:
        # Must be ordered before branch order_cutoff_hhmm AND at least prep_min + 60m before window ends
        latest_order_min = min(cutoff_min, end_m - prep_min - 60)
        within_store_hours = open_min <= end_m and close_min >= start_m
        is_avail = within_store_hours and (now_min <= latest_order_min)
        slots.append(
            PublicDeliveryTimeSlot(
                slot_date=today_vn.isoformat(),
                day_label_vi="Hôm nay",
                slot_code=code,
                label_vi=f"Hôm nay · {win_txt}",
                window_text=win_txt,
                is_express=False,
                available=is_avail,
                disabled_reason_vi=None if is_avail else _DISABLED_PAST_VI,
            )
        )

    # 3. Tomorrow fixed windows
    for code, period, win_txt, start_m, end_m in windows:
        within_store_hours = open_min <= end_m and close_min >= start_m
        slots.append(
            PublicDeliveryTimeSlot(
                slot_date=tomorrow_vn.isoformat(),
                day_label_vi="Ngày mai",
                slot_code=code,
                label_vi=f"{period} mai · {win_txt}",
                window_text=win_txt,
                is_express=False,
                available=within_store_hours,
                disabled_reason_vi=None if within_store_hours else "Ngoài giờ hoạt động cơ sở",
            )
        )

    return PublicStoreTimeSlotsResponse(
        location_id=location.public_id,
        location_name=location.location_name,
        timezone="Asia/Ho_Chi_Minh",
        open_time_hhmm=open_str,
        close_time_hhmm=close_str,
        order_cutoff_hhmm=cutoff_str,
        prep_time_minutes=prep_min,
        slots=slots,
    )


def list_store_time_slots(
    session: Session,
    *,
    settings: Settings,
    location_public_id: str,
    now: datetime | None = None,
) -> PublicStoreTimeSlotsResponse:
    ns = resolve_sales_source_profile(settings).source_namespace
    loc = session.scalar(
        select(OrgLocation).where(
            OrgLocation.source_namespace == ns,
            OrgLocation.public_id == location_public_id.strip(),
            OrgLocation.status == "ACTIVE",
            OrgLocation.is_system_unknown.is_(False),
            OrgLocation.location_type == "STORE",
        )
    )
    if loc is None:
        raise AppServiceError(404, "LOCATION_NOT_FOUND", "Không tìm thấy chi nhánh đang hoạt động.")
    cfg = session.scalar(
        select(CommerceStoreConfig).where(
            CommerceStoreConfig.source_namespace == ns,
            CommerceStoreConfig.location_id == loc.id,
        )
    )
    if cfg is not None and not cfg.is_online_enabled:
        raise AppServiceError(409, "LOCATION_ONLINE_DISABLED", "Chi nhánh này hiện tạm ngừng nhận đơn trực tuyến.")
    return build_store_time_slots(location=loc, store_config=cfg, now=now)


def validate_and_resolve_time_slot(
    *,
    location: OrgLocation,
    store_config: CommerceStoreConfig | None,
    slot_date: date | None,
    slot_code: str | None,
    now: datetime | None = None,
) -> tuple[date | None, str | None, str | None]:
    """Validate optional delivery/pickup time slot against Vietnam-time branch cutoff.

    Raises 409 TIME_SLOT_UNAVAILABLE if the shopper selected a slot that has passed cutoff or does not exist.
    """
    cleaned_code = (slot_code or "").strip().upper()
    if not cleaned_code and slot_date is None:
        return None, None, None
    if not cleaned_code or slot_date is None:
        raise AppServiceError(
            422,
            "TIME_SLOT_INCOMPLETE",
            "Vui lòng chọn đầy đủ ngày và khung giờ giao/nhận hàng.",
        )

    schedule = build_store_time_slots(location=location, store_config=store_config, now=now)
    iso_date = slot_date.isoformat()
    matched = next(
        (s for s in schedule.slots if s.slot_date == iso_date and s.slot_code == cleaned_code),
        None,
    )
    if matched is None or not matched.available:
        raise AppServiceError(
            409,
            "TIME_SLOT_UNAVAILABLE",
            "Khung giờ bạn chọn đã qua giờ nhận đơn hoặc không còn khả dụng. Vui lòng chọn khung giờ khác.",
        )
    return slot_date, matched.slot_code, matched.label_vi
