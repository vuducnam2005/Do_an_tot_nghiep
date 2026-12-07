from __future__ import annotations

from datetime import date
import pytest
from pydantic import ValidationError

from app.modules.jobs.schemas import (
    CreateScheduleRequest,
    EnqueueJobRequest,
    ReopenWatermarkRequest,
)


def test_schedule_and_enqueue_validation_guards_only_allow_implemented_capabilities() -> None:
    # Reject interval < 5 minutes
    with pytest.raises(ValidationError):
        CreateScheduleRequest(
            name="Too Fast",
            job_type="REPORT_SNAPSHOT",
            report_type="daily_revenue",
            interval_minutes=2,
        )

    # Reject unimplemented / fake module job types (e.g. ANOMALY_SCAN / ERP_CDC_SYNC)
    with pytest.raises(ValidationError):
        CreateScheduleRequest(
            name="Fake ERP",
            job_type="ERP_CDC_SYNC",  # type: ignore[arg-type]
            interval_minutes=15,
        )

    # Reject SOURCE_SYNC without target source_id
    with pytest.raises(ValidationError):
        CreateScheduleRequest(
            name="Missing Source",
            job_type="SOURCE_SYNC",
            interval_minutes=15,
        )

    # Reject REPORT_SNAPSHOT without valid report_type
    with pytest.raises(ValidationError):
        EnqueueJobRequest(
            job_type="REPORT_SNAPSHOT",
            target_ref="nonexistent_report",
        )

    # Reject inverted reopen window dates
    with pytest.raises(ValidationError):
        ReopenWatermarkRequest(
            reopen_start_date=date(2026, 11, 20),
            reopen_end_date=date(2026, 11, 10),
            duration_hours=12,
            reason="Kiểm tra dải ngày không hợp lệ",
        )

    # Valid 15-minute schedule passes
    valid_sched = CreateScheduleRequest(
        name="Đồng bộ 15 phút",
        job_type="SOURCE_SYNC",
        target_ref="src_0123456789abcdef0123",
        interval_minutes=15,
    )
    assert valid_sched.interval_minutes == 15
