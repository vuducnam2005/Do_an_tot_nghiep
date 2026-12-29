from __future__ import annotations

import re
from typing import Any

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel


class ErrorResponse(BaseModel):
    """Standardized error payload that never exposes stack traces or internal paths."""

    error_code: str
    message: str
    details: list[str] | None = None


class AppServiceError(Exception):
    """Base domain/application error mapped to a safe HTTP JSON response."""

    def __init__(
        self,
        status_code: int,
        error_code: str,
        message: str,
        headers: dict[str, str] | None = None,
        details: list[str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code
        self.message = message
        self.headers = headers
        self.details = details


class DataSourceUnavailableError(AppServiceError):
    """Raised when the configured dataset cannot be accessed."""

    def __init__(self, message: str = "Nguồn dữ liệu hiện không khả dụng.") -> None:
        super().__init__(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code="DATA_SOURCE_UNAVAILABLE",
            message=message,
        )


class InvalidSalesDataError(AppServiceError):
    """Raised when input sales records violate schema or business constraints."""

    def __init__(self, message: str = "Dữ liệu bán hàng không đúng định dạng.") -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="INVALID_SALES_DATA",
            message=message,
        )


class InvalidReportFilterError(AppServiceError):
    """Raised when report query parameters are invalid or unsupported for a report type."""

    def __init__(
        self,
        message: str = "Bộ lọc không hợp lệ đối với loại báo cáo đã chọn.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="INVALID_REPORT_FILTERS",
            message=message,
        )


class InvalidMetricQueryError(AppServiceError):
    """Raised when semantic metric query parameters or requested dimensions are invalid."""

    def __init__(
        self,
        message: str = "Tham số truy vấn chỉ số không hợp lệ.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="INVALID_METRIC_QUERY",
            message=message,
        )


class ReportSnapshotChangedError(AppServiceError):
    """Raised when the underlying report data changed between preview and export."""

    def __init__(
        self,
        message: str = (
            "Dữ liệu báo cáo đã thay đổi kể từ lần xem trước gần nhất. "
            "Vui lòng tải lại bản xem trước trước khi tải tệp CSV."
        ),
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code="REPORT_SNAPSHOT_CHANGED",
            message=message,
        )


class GoldDatasetNotReadyError(AppServiceError):
    """Raised when Gold Lakehouse datasets have not been published yet."""

    def __init__(
        self,
        message: str = "Dữ liệu Gold Layer chưa sẵn sàng. Hãy chạy pipeline trước.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code="LAKEHOUSE_NOT_READY",
            message=message,
        )


class AiProviderNotConfiguredError(AppServiceError):
    """Raised when an AI provider operation is requested without configuration."""

    def __init__(
        self,
        message: str = "Tính năng Gemini AI chưa được cấu hình khóa API hoặc model tại Backend.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code="AI_NOT_CONFIGURED",
            message=message,
        )


class AiSdkMissingError(AppServiceError):
    """Raised when the optional Google Gen AI SDK package is not installed."""

    def __init__(
        self,
        message: str = "Chưa cài đặt gói Google Gen AI SDK tùy chọn (google-genai) tại Backend.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code="AI_SDK_MISSING",
            message=message,
        )


class AiGenerationDisabledError(AppServiceError):
    """Raised when AI generation is disabled by the Backend fail-closed kill switch."""

    def __init__(
        self,
        message: str = (
            "Tính năng sinh diễn giải Gemini AI đang tắt tại Backend "
            "(GEMINI_GENERATION_ENABLED=false)."
        ),
    ) -> None:
        super().__init__(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code="AI_GENERATION_DISABLED",
            message=message,
        )


class AiContextEmptyError(AppServiceError):
    """Raised when the selected analytics filter scope contains zero valid records."""

    def __init__(
        self,
        message: str = (
            "Không có dữ liệu giao dịch hợp lệ trong khoảng thời gian hoặc danh mục đã chọn "
            "để trợ lý AI diễn giải."
        ),
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="AI_CONTEXT_EMPTY",
            message=message,
        )


class AiContextTooLargeError(AppServiceError):
    """Raised when serialized analytics context exceeds the safe prompt budget."""

    def __init__(
        self,
        message: str = "Ngữ cảnh dữ liệu vượt quá giới hạn kích thước an toàn cho phép.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            error_code="AI_CONTEXT_TOO_LARGE",
            message=message,
        )


class AiBusyError(AppServiceError):
    """Raised when another AI generation request is already in flight locally."""

    def __init__(
        self,
        message: str = "Hệ thống đang xử lý một yêu cầu diễn giải AI khác. Vui lòng thử lại sau.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            error_code="AI_BUSY",
            message=message,
        )


class AiConversationNotFoundError(AppServiceError):
    """Raised when a conversation does not exist, expired, or belongs to another user."""

    def __init__(
        self,
        message: str = "Không tìm thấy cuộc trò chuyện hoặc cuộc trò chuyện đã hết thời hạn lưu trữ.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="AI_CONVERSATION_NOT_FOUND",
            message=message,
        )


class AiConversationConflictError(AppServiceError):
    """Raised when a conversation reached its turn limit or cannot accept new turns."""

    def __init__(
        self,
        message: str = "Cuộc trò chuyện đã đạt giới hạn số lượt lưu trữ. Vui lòng tạo cuộc trò chuyện mới.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code="AI_CONVERSATION_CONFLICT",
            message=message,
        )


class AiToolValidationError(AppServiceError):
    """Raised when an assistant tool request or filter schema is invalid."""

    def __init__(
        self,
        message: str = "Tham số tra cứu của trợ lý phân tích không hợp lệ.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="AI_TOOL_VALIDATION_ERROR",
            message=message,
        )


class AiDatabaseNotConfiguredError(AppServiceError):
    """Raised when operational PostgreSQL store is required for assistant conversations."""

    def __init__(
        self,
        message: str = "Cơ sở dữ liệu lưu trữ hội thoại hiện chưa được cấu hình.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code="AI_CONVERSATION_STORE_NOT_CONFIGURED",
            message=message,
        )



class AiRateLimitedError(AppServiceError):
    """Raised when local development generation budget is temporarily exhausted."""

    def __init__(
        self,
        message: str = "Đã vượt quá hạn mức gọi AI cục bộ (tối đa 5 lần/60 giây). Vui lòng đợi ít phút.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            error_code="AI_RATE_LIMITED",
            message=message,
        )


class AiProviderTimeoutError(AppServiceError):
    """Raised when the upstream AI provider does not respond within the timeout budget."""

    def __init__(
        self,
        message: str = "Yêu cầu tới Google Gemini vượt quá thời gian chờ cho phép.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            error_code="AI_PROVIDER_TIMEOUT",
            message=message,
        )


class AiProviderError(AppServiceError):
    """Raised when the upstream AI provider rejects or fails a generation request."""

    def __init__(
        self,
        message: str = "Dịch vụ Google Gemini tạm thời không thể xử lý yêu cầu. Vui lòng thử lại sau.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_502_BAD_GATEWAY,
            error_code="AI_PROVIDER_ERROR",
            message=message,
        )


class AiInvalidResponseError(AppServiceError):
    """Raised when the AI provider returns an empty or oversized response."""

    def __init__(
        self,
        message: str = "Phản hồi từ trợ lý AI không hợp lệ hoặc vượt quá độ dài cho phép.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_502_BAD_GATEWAY,
            error_code="AI_INVALID_RESPONSE",
            message=message,
        )


class DecisionContextInvalidError(AppServiceError):
    """Raised when period analytics used for decision rules are internally inconsistent."""

    def __init__(
        self,
        message: str = "Dữ liệu kỳ phân tích không nhất quán để tổng hợp gợi ý hỗ trợ quyết định.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code="DECISION_CONTEXT_INVALID",
            message=message,
        )


class AuthenticationRequiredError(AppServiceError):
    """Raised when a protected request lacks a valid active Bearer session."""

    def __init__(
        self,
        message: str = "Yêu cầu đăng nhập hoặc phiên làm việc đã hết hạn.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_401_UNAUTHORIZED,
            error_code="AUTHENTICATION_REQUIRED",
            message=message,
            headers={"WWW-Authenticate": "Bearer"},
        )


class InvalidCredentialsError(AppServiceError):
    """Raised on failed username/password login without enumerating user state."""

    def __init__(
        self,
        message: str = "Tên đăng nhập hoặc mật khẩu không đúng.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_401_UNAUTHORIZED,
            error_code="INVALID_CREDENTIALS",
            message=message,
        )


class PasswordChangeRequiredError(AppServiceError):
    """Raised when an authenticated user must change their initial password first."""

    def __init__(
        self,
        message: str = "Tài khoản cần đổi mật khẩu lần đầu trước khi sử dụng các chức năng nghiệp vụ.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            error_code="PASSWORD_CHANGE_REQUIRED",
            message=message,
        )


class AuthRateLimitedError(AppServiceError):
    """Raised when local login failure budget is temporarily exceeded."""

    def __init__(
        self,
        message: str = "Quá nhiều lần đăng nhập thất bại. Vui lòng thử lại sau ít phút.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            error_code="AUTH_RATE_LIMITED",
            message=message,
        )


class AuthNotConfiguredError(AppServiceError):
    """Raised when DATABASE_URL is missing or invalid for PostgreSQL operational auth."""

    def __init__(
        self,
        message: str = "Hệ thống xác thực PostgreSQL chưa được cấu hình hợp lệ.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code="AUTH_NOT_CONFIGURED",
            message=message,
        )


class DatabaseUnavailableError(AppServiceError):
    """Raised safely when PostgreSQL cannot be reached or fails during auth operations."""

    def __init__(
        self,
        message: str = "Cơ sở dữ liệu xác thực tạm thời không khả dụng.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code="DATABASE_UNAVAILABLE",
            message=message,
        )


class AdminRequiredError(AppServiceError):
    """Raised when a write operation requires administrator privileges."""

    def __init__(
        self,
        message: str = "Thao tác này yêu cầu quyền quản trị viên.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            error_code="ADMIN_REQUIRED",
            message=message,
        )


class RolePermissionDeniedError(AppServiceError):
    """Raised when the authenticated user's role lacks permission for the target action."""

    def __init__(
        self,
        message: str = "Tài khoản của bạn hiện không có quyền truy cập chức năng này.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            error_code="ROLE_PERMISSION_DENIED",
            message=message,
        )


class LastAdminProtectedError(AppServiceError):
    """Raised when an operation attempts to deactivate or demote the last active admin."""

    def __init__(
        self,
        message: str = "Không thể khóa hoặc hạ quyền quản trị viên hoạt động cuối cùng.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code="LAST_ADMIN_PROTECTED",
            message=message,
        )


class UserNotFoundError(AppServiceError):
    """Raised when a requested user account cannot be found."""

    def __init__(
        self,
        message: str = "Không tìm thấy tài khoản người dùng.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="USER_NOT_FOUND",
            message=message,
        )


class UsernameAlreadyExistsError(AppServiceError):
    """Raised when attempting to create an account with a duplicate username."""

    def __init__(
        self,
        message: str = "Tên đăng nhập đã tồn tại trong hệ thống.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code="USERNAME_ALREADY_EXISTS",
            message=message,
        )


class SessionNotFoundError(AppServiceError):
    """Raised when a requested login session cannot be found for the user."""

    def __init__(
        self,
        message: str = "Không tìm thấy phiên đăng nhập.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="SESSION_NOT_FOUND",
            message=message,
        )


class PayloadTooLargeError(AppServiceError):
    """Raised when an uploaded JSON or CSV body exceeds strict size limits."""

    def __init__(
        self,
        message: str = "Dung lượng dữ liệu gửi lên vượt quá giới hạn cho phép.",
        error_code: str = "PAYLOAD_TOO_LARGE",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            error_code=error_code,
            message=message,
        )


class UnsupportedMediaTypeError(AppServiceError):
    """Raised when a mutation endpoint receives a non-JSON Content-Type."""

    def __init__(
        self,
        message: str = "Yêu cầu phải sử dụng Content-Type: application/json.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            error_code="UNSUPPORTED_MEDIA_TYPE",
            message=message,
        )


class SalesOrderNotFoundError(AppServiceError):
    """Raised when a requested sales order does not exist."""

    def __init__(
        self,
        message: str = "Không tìm thấy đơn hàng yêu cầu.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="SALES_ORDER_NOT_FOUND",
            message=message,
        )


class SalesImportNotFoundError(AppServiceError):
    """Raised when a requested sales import batch does not exist."""

    def __init__(
        self,
        message: str = "Không tìm thấy phiên nhập dữ liệu yêu cầu.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="SALES_IMPORT_NOT_FOUND",
            message=message,
        )


class SalesImportConflictError(AppServiceError):
    """Raised when an import preview/commit/retry conflicts with current state or existing orders."""

    def __init__(
        self,
        message: str,
        error_code: str = "ORDER_CONFLICT",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code=error_code,
            message=message,
        )


class SalesImportForbiddenError(AppServiceError):
    """Raised when an import action violates actor or namespace boundaries."""

    def __init__(
        self,
        message: str = "Bạn không có quyền thực hiện thao tác trên phiên nhập này.",
        error_code: str = "IMPORT_ACTOR_MISMATCH",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            error_code=error_code,
            message=message,
        )


class SalesConfigurationError(AppServiceError):
    """Raised when server sales source profile or provenance configuration is invalid."""

    def __init__(
        self,
        message: str = "Cấu hình nguồn dữ liệu bán hàng phía máy chủ chưa hợp lệ.",
        error_code: str = "SALES_PROVENANCE_UNCONFIRMED",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code=error_code,
            message=message,
        )


class ForecastSourceMismatchError(AppServiceError):
    """Raised when cached ML forecast artifacts do not match the active published Gold dataset."""

    def __init__(
        self,
        message: str = (
            "Nguồn dữ liệu bán hàng hiện tại đã thay đổi so với mô hình dự báo đã lưu. "
            "Chưa có dự báo phù hợp cho phiên dữ liệu mới."
        ),
    ) -> None:
        super().__init__(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code="FORECAST_SOURCE_MISMATCH",
            message=message,
        )


class ProductNotFoundError(AppServiceError):
    """Raised when the requested product record does not exist in the active namespace."""

    def __init__(self, message: str = "Không tìm thấy sản phẩm yêu cầu.") -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="PRODUCT_NOT_FOUND",
            message=message,
        )


class ProductConflictError(AppServiceError):
    """Raised when creating/updating a product violates uniqueness or state invariants."""

    def __init__(
        self,
        message: str = "Mã sản phẩm đã tồn tại trong danh mục.",
        error_code: str = "PRODUCT_CONFLICT",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code=error_code,
            message=message,
        )


class InvalidProductDataError(AppServiceError):
    """Raised when product catalog or inventory input violates validation rules."""

    def __init__(
        self,
        message: str = "Dữ liệu sản phẩm hoặc tồn kho không hợp lệ.",
        *,
        error_code: str = "INVALID_PRODUCT_DATA",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code=error_code,
            message=message,
        )


class InsufficientStockError(AppServiceError):
    """Raised when a stock adjustment would result in a negative on-hand quantity."""

    def __init__(
        self,
        message: str = "Số lượng tồn kho sau điều chỉnh không thể nhỏ hơn 0.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code="INSUFFICIENT_STOCK",
            message=message,
        )


class ProductImportNotFoundError(AppServiceError):
    """Raised when the referenced product import preview batch does not exist."""

    def __init__(self, message: str = "Không tìm thấy phiên nhập danh mục sản phẩm.") -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="PRODUCT_IMPORT_NOT_FOUND",
            message=message,
        )


class ProductImportConflictError(AppServiceError):
    """Raised when committing a product CSV batch conflicts with existing catalog records."""

    def __init__(
        self,
        message: str = "Dữ liệu sản phẩm tải lên xung đột với danh mục hiện có.",
        error_code: str = "PRODUCT_IMPORT_CONFLICT",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code=error_code,
            message=message,
        )


class ProductImportForbiddenError(AppServiceError):
    """Raised when confirming a product CSV batch created by another user or namespace."""

    def __init__(
        self,
        message: str = "Bạn không có quyền xác nhận phiên nhập danh mục này.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            error_code="PRODUCT_IMPORT_FORBIDDEN",
            message=message,
        )


class LocationAccessDeniedError(AppServiceError):
    """Raised when an authenticated user lacks membership or scope for the target location."""

    def __init__(
        self,
        message: str = "Bạn chưa được cấp quyền truy cập dữ liệu của đơn vị/cửa hàng này.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            error_code="LOCATION_ACCESS_DENIED",
            message=message,
        )


class OrgResourceNotFoundError(AppServiceError):
    """Raised when an organization location, mapping, or calendar entry does not exist."""

    def __init__(
        self,
        message: str = "Không tìm thấy dữ liệu đơn vị hoặc lịch kinh doanh tương ứng.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="ORG_RESOURCE_NOT_FOUND",
            message=message,
        )


class OrgResourceConflictError(AppServiceError):
    """Raised when creating or updating a duplicate organization location or mapping."""

    def __init__(
        self,
        message: str = "Mã hoặc tên đơn vị đã tồn tại trong không gian dữ liệu này.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code="ORG_RESOURCE_CONFLICT",
            message=message,
        )


class OrgValidationError(AppServiceError):
    """Raised when organization profile, timezone, currency, or calendar parameters are invalid."""

    def __init__(
        self,
        message: str = "Thông tin cấu hình đơn vị hoặc lịch kinh doanh không hợp lệ.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="ORG_VALIDATION_ERROR",
            message=message,
        )


class SourceNotFoundError(AppServiceError):
    """Raised when a configured data source, sync run, or API key does not exist."""

    def __init__(
        self,
        message: str = "Không tìm thấy nguồn dữ liệu hoặc bản ghi kết nối tương ứng.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="SOURCE_NOT_FOUND",
            message=message,
        )


class SourceConflictError(AppServiceError):
    """Raised on duplicate source name, API key name, or concurrent sync conflict."""

    def __init__(
        self,
        message: str = "Nguồn dữ liệu hoặc khóa tích hợp đã tồn tại.",
        *,
        error_code: str = "SOURCE_CONFLICT",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code=error_code,
            message=message,
        )


class SourceValidationError(AppServiceError):
    """Raised when connector configuration, cursor, time window, or payload is invalid."""

    def __init__(
        self,
        message: str = "Cấu hình nguồn dữ liệu hoặc tham số đồng bộ không hợp lệ.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="SOURCE_VALIDATION_ERROR",
            message=message,
        )


class SourceSecurityError(AppServiceError):
    """Raised when a connector URL violates SSRF, private network, redirect, or HTTPS policies."""

    def __init__(
        self,
        message: str = "Địa chỉ kết nối bị từ chối bởi chính sách bảo mật mạng.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="SOURCE_SECURITY_POLICY_BLOCKED",
            message=message,
        )


class SourceUpstreamError(AppServiceError):
    """Raised when an external connector endpoint fails, times out, or exceeds payload budget."""

    def __init__(
        self,
        message: str = "Không thể đọc dữ liệu từ nguồn kết nối bên ngoài. Vui lòng thử lại.",
        *,
        status_code: int = status.HTTP_502_BAD_GATEWAY,
        error_code: str = "SOURCE_UPSTREAM_ERROR",
    ) -> None:
        super().__init__(
            status_code=status_code,
            error_code=error_code,
            message=message,
        )


class WebhookAuthError(AppServiceError):
    """Raised when webhook signature, timestamp, or integration API key verification fails."""

    def __init__(
        self,
        message: str = "Chữ ký webhook hoặc khóa tích hợp không hợp lệ.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_401_UNAUTHORIZED,
            error_code="WEBHOOK_SIGNATURE_INVALID",
            message=message,
        )


class JobNotFoundError(AppServiceError):
    """Raised when a job schedule, platform job, or artifact does not exist."""

    def __init__(
        self,
        message: str = "Không tìm thấy tác vụ hoặc lịch xử lý tương ứng.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="JOB_NOT_FOUND",
            message=message,
        )


class JobScheduleConflictError(AppServiceError):
    """Raised on duplicate schedule names, non-cancellable state, or active queue conflict."""

    def __init__(
        self,
        message: str = "Lịch xử lý hoặc trạng thái tác vụ đang xung đột.",
        *,
        error_code: str = "JOB_SCHEDULE_CONFLICT",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code=error_code,
            message=message,
        )


class JobValidationError(AppServiceError):
    """Raised when schedule configuration, parameters, or job request is invalid."""

    def __init__(
        self,
        message: str = "Tham số lịch xử lý hoặc tác vụ không hợp lệ.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="JOB_VALIDATION_ERROR",
            message=message,
        )


class LateArrivalPolicyError(AppServiceError):
    """Raised when an incoming batch violates the namespace late-arrival watermark policy."""

    def __init__(
        self,
        message: str = "Dữ liệu nằm ngoài ngưỡng ngày mở tiếp nhận; cần mở khóa kỳ cũ trước khi ghi nhận.",
        *,
        error_code: str = "LATE_ARRIVAL_WATERMARK_LOCKED",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code=error_code,
            message=message,
        )


class LakehouseSnapshotNotFoundError(AppServiceError):
    """Raised when a requested Gold snapshot or lineage version does not exist."""

    def __init__(
        self,
        message: str = "Không tìm thấy phiên chụp dữ liệu theo mã đã yêu cầu.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="SNAPSHOT_NOT_FOUND",
            message=message,
        )


class LakehouseValidationError(AppServiceError):
    """Raised when catalog, as-of query, or snapshot parameters are invalid."""

    def __init__(
        self,
        message: str = "Tham số tra cứu kho dữ liệu hoặc phiên chụp không hợp lệ.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="LAKEHOUSE_VALIDATION_ERROR",
            message=message,
        )


class LakehouseIntegrityError(AppServiceError):
    """Raised when a snapshot fails checksum, path boundary, namespace, or invariant checks."""

    def __init__(
        self,
        message: str = "Phiên chụp dữ liệu không vượt qua kiểm tra toàn vẹn hoặc khác không gian nguồn.",
        *,
        error_code: str = "LAKEHOUSE_INTEGRITY_FAILED",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code=error_code,
            message=message,
        )


class LakehouseRetentionProtectedError(AppServiceError):
    """Raised when an action attempts to remove an active, referenced, or protected artifact."""

    def __init__(
        self,
        message: str = "Không thể xóa phiên chụp đang hoạt động, dữ liệu gốc lịch sử hoặc phiên bản đang được tham chiếu.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code="SNAPSHOT_PROTECTED_IN_USE",
            message=message,
        )


class LakehouseUpgradeNotProvisionedError(AppServiceError):
    """Raised fail-closed when activating an isolated table-format/object-store target that is not provisioned."""

    def __init__(
        self,
        message: str = (
            "Hạ tầng định dạng bảng phân tán và kho đối tượng tách biệt chưa được cấp phát hoặc thiếu trình điều khiển ghim; "
            "hệ thống tiếp tục vận hành an toàn ở chế độ kho cục bộ."
        ),
        *,
        error_code: str = "LAKEHOUSE_UPGRADE_INFRA_NOT_PROVISIONED",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code=error_code,
            message=message,
        )


class QualityValidationError(AppServiceError):
    """Raised when data quality, profiling, contract, or SLA inputs are invalid."""

    def __init__(
        self,
        message: str = "Tham số kiểm soát chất lượng hoặc hợp đồng dữ liệu không hợp lệ.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="QUALITY_VALIDATION_ERROR",
            message=message,
        )


class QualityContractNotFoundError(AppServiceError):
    """Raised when a target data contract or schema proposal cannot be found."""

    def __init__(
        self,
        message: str = "Không tìm thấy phiên bản hợp đồng dữ liệu hoặc đề xuất thay đổi cấu trúc.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="QUALITY_CONTRACT_NOT_FOUND",
            message=message,
        )


class QualityContractConflictError(AppServiceError):
    """Raised when a schema contract proposal or gate check conflicts with current state."""

    def __init__(
        self,
        message: str = "Hợp đồng dữ liệu hoặc đề xuất thay đổi cấu trúc đang xung đột trạng thái.",
        *,
        error_code: str = "QUALITY_CONTRACT_CONFLICT",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code=error_code,
            message=message,
        )


class QualitySuggestionNotFoundError(AppServiceError):
    """Raised when an AI/diagnostic quality suggestion draft cannot be found."""

    def __init__(
        self,
        message: str = "Không tìm thấy bản nháp gợi ý chất lượng dữ liệu.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="QUALITY_SUGGESTION_NOT_FOUND",
            message=message,
        )


class AnalyticsValidationError(AppServiceError):
    """Raised when an advanced analytics query, target, or saved view fails validation."""

    def __init__(
        self,
        message: str = "Tham số phân tích hoặc chỉ tiêu kinh doanh không hợp lệ.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="ANALYTICS_VALIDATION_ERROR",
            message=message,
        )


class BusinessTargetNotFoundError(AppServiceError):
    """Raised when a business target cannot be found in the active namespace."""

    def __init__(
        self,
        message: str = "Không tìm thấy chỉ tiêu kinh doanh.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="BUSINESS_TARGET_NOT_FOUND",
            message=message,
        )


class BusinessTargetConflictError(AppServiceError):
    """Raised when an active business target overlaps an existing active target for the same scope."""

    def __init__(
        self,
        message: str = "Đã có chỉ tiêu kinh doanh đang hiệu lực trùng phạm vi đơn vị, danh mục và khoảng ngày.",
        error_code: str = "BUSINESS_TARGET_CONFLICT",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code=error_code,
            message=message,
        )


class AnalyticsSavedViewNotFoundError(AppServiceError):
    """Raised when a saved analytics view cannot be found."""

    def __init__(
        self,
        message: str = "Không tìm thấy bộ lọc phân tích đã lưu.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="ANALYTICS_SAVED_VIEW_NOT_FOUND",
            message=message,
        )


class AnalyticsSavedViewForbiddenError(AppServiceError):
    """Raised when a user attempts to modify or share a saved view without permission."""

    def __init__(
        self,
        message: str = "Tài khoản không có quyền thao tác trên bộ lọc đã lưu này.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            error_code="ANALYTICS_SAVED_VIEW_FORBIDDEN",
            message=message,
        )


class ReportTemplateNotFoundError(AppServiceError):
    """Raised when a saved report template cannot be found."""

    def __init__(
        self,
        message: str = "Không tìm thấy mẫu báo cáo đã lưu.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="REPORT_TEMPLATE_NOT_FOUND",
            message=message,
        )


class ReportTemplateConflictError(AppServiceError):
    """Raised when a report template name conflicts in the active namespace."""

    def __init__(
        self,
        message: str = "Tên mẫu báo cáo đã tồn tại trong danh sách của bạn.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code="REPORT_TEMPLATE_CONFLICT",
            message=message,
        )


class ReportTemplateForbiddenError(AppServiceError):
    """Raised when a user lacks permission to modify or share a report template."""

    def __init__(
        self,
        message: str = "Tài khoản không có quyền thao tác hoặc chia sẻ mẫu báo cáo này.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            error_code="REPORT_TEMPLATE_FORBIDDEN",
            message=message,
        )


class ReportExportRunNotFoundError(AppServiceError):
    """Raised when a report export history entry or its stored artifact cannot be found."""

    def __init__(
        self,
        message: str = "Không tìm thấy bản ghi lịch sử báo cáo hoặc tệp kết xuất.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="REPORT_EXPORT_NOT_FOUND",
            message=message,
        )


class ReportDeliveryBlockedError(AppServiceError):
    """Raised when email delivery is blocked by policy, recipient allowlist, or unconfigured provider."""

    def __init__(
        self,
        message: str = "Chưa thể gửi báo cáo qua thư điện tử do dịch vụ hoặc danh sách người nhận chưa được ủy quyền.",
        error_code: str = "REPORT_DELIVERY_BLOCKED",
        status_code: int = status.HTTP_422_UNPROCESSABLE_ENTITY,
    ) -> None:
        super().__init__(
            status_code=status_code,
            error_code=error_code,
            message=message,
        )


class DashboardLayoutNotFoundError(AppServiceError):
    """Raised when a saved dashboard layout or preset cannot be found."""

    def __init__(
        self,
        message: str = "Không tìm thấy bố cục tổng quan đã lưu.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="DASHBOARD_LAYOUT_NOT_FOUND",
            message=message,
        )


class DashboardLayoutConflictError(AppServiceError):
    """Raised when a dashboard layout name conflicts within the owner's namespace."""

    def __init__(
        self,
        message: str = "Tên bố cục tổng quan đã tồn tại trong tài khoản hiện tại.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code="DASHBOARD_LAYOUT_CONFLICT",
            message=message,
        )


class DashboardAccessDeniedError(AppServiceError):
    """Raised when a user lacks ownership, sharing ACL, or scope access to a dashboard layout or snapshot."""

    def __init__(
        self,
        message: str = "Bạn không có quyền truy cập hoặc chia sẻ bố cục / bản chụp tổng quan này.",
        error_code: str = "DASHBOARD_ACCESS_DENIED",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            error_code=error_code,
            message=message,
        )


class DashboardSnapshotNotFoundError(AppServiceError):
    """Raised when a dashboard snapshot view does not exist."""

    def __init__(
        self,
        message: str = "Không tìm thấy bản chụp tổng quan yêu cầu.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="DASHBOARD_SNAPSHOT_NOT_FOUND",
            message=message,
        )


class InvalidDashboardConfigError(AppServiceError):
    """Raised when a dashboard widget layout, share ACL, or filter payload is invalid."""

    def __init__(
        self,
        message: str = "Cấu hình bố cục hoặc thành phần hiển thị không hợp lệ.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="INVALID_DASHBOARD_CONFIG",
            message=message,
        )


class MlSuiteRunNotFoundError(AppServiceError):
    """Raised when a requested ML forecast suite run does not exist."""

    def __init__(
        self,
        message: str = "Không tìm thấy phiên dự báo yêu cầu trong sổ phiên bản.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="ML_SUITE_RUN_NOT_FOUND",
            message=message,
        )


class MlRegistryConflictError(AppServiceError):
    """Raised when promote, reject, or rollback violates source alignment, checksum, or fair protocol rules."""

    def __init__(
        self,
        message: str = "Thao tác phiên bản dự báo không hợp lệ với trạng thái hiện tại.",
        *,
        error_code: str = "ML_REGISTRY_CONFLICT",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code=error_code,
            message=message,
        )


class MlMonitoringConfigError(AppServiceError):
    """Raised when monitoring threshold configuration is invalid."""

    def __init__(
        self,
        message: str = "Ngưỡng cấu hình giám sát sai số dự báo không hợp lệ.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="INVALID_MONITORING_POLICY",
            message=message,
        )


class AnomalyEventNotFoundError(AppServiceError):
    """Raised when a requested anomaly event does not exist in the active namespace."""

    def __init__(
        self,
        message: str = "Không tìm thấy sự kiện bất thường yêu cầu.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="ANOMALY_EVENT_NOT_FOUND",
            message=message,
        )


class AnomalyDetectorRunNotFoundError(AppServiceError):
    """Raised when a requested anomaly detector run cannot be found."""

    def __init__(
        self,
        message: str = "Không tìm thấy phiên kiểm định bộ dò bất thường yêu cầu.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="ANOMALY_RUN_NOT_FOUND",
            message=message,
        )


class InvalidAnomalyConfigError(AppServiceError):
    """Raised when anomaly query filters or calibration policy parameters are invalid."""

    def __init__(
        self,
        message: str = "Tham số cấu hình hoặc bộ lọc phát hiện bất thường không hợp lệ.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="INVALID_ANOMALY_CONFIG",
            message=message,
        )


class AlertEventNotFoundError(AppServiceError):
    """Raised when a requested alert notification event does not exist or is out of scope."""

    def __init__(
        self,
        message: str = "Không tìm thấy cảnh báo yêu cầu trong phạm vi hiện tại.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="ALERT_EVENT_NOT_FOUND",
            message=message,
        )


class AlertRuleNotFoundError(AppServiceError):
    """Raised when a requested alert rule configuration code does not exist."""

    def __init__(
        self,
        message: str = "Không tìm thấy quy tắc cảnh báo yêu cầu.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="ALERT_RULE_NOT_FOUND",
            message=message,
        )


class AlertSourceNotImplementedError(AppServiceError):
    """Raised when attempting to enable an alert rule whose source domain events are not yet implemented."""

    def __init__(
        self,
        message: str = (
            "Quy tắc này chỉ được bật sau khi phân hệ tạo sự kiện nguồn tương ứng đi vào hoạt động."
        ),
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code="ALERT_SOURCE_NOT_IMPLEMENTED",
            message=message,
        )


class OperationalTaskNotFoundError(AppServiceError):
    """Raised when a requested operational task does not exist in the active namespace."""

    def __init__(
        self,
        message: str = "Không tìm thấy công việc xử lý yêu cầu.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="OPERATIONAL_TASK_NOT_FOUND",
            message=message,
        )


class AlertValidationError(AppServiceError):
    """Raised when alert rule, snooze, or task assignment parameters violate business rules."""

    def __init__(
        self,
        message: str = "Thông tin cảnh báo hoặc giao việc không hợp lệ.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="ALERT_VALIDATION_ERROR",
            message=message,
        )


class AlertStateConflictError(AppServiceError):
    """Raised when an alert or task state transition violates lifecycle constraints."""

    def __init__(
        self,
        message: str = "Trạng thái cảnh báo hoặc công việc không cho phép thao tác này.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code="ALERT_STATE_CONFLICT",
            message=message,
        )


class AlertChannelDeliveryBlockedError(AppServiceError):
    """Raised when external email/mobile delivery is attempted without provider readiness or consent."""

    def __init__(
        self,
        message: str = "Kênh gửi thông báo bên ngoài chưa được cấu hình hoặc chưa cấp quyền nhận.",
        error_code: str = "ALERT_CHANNEL_DELIVERY_BLOCKED",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code=error_code,
            message=message,
        )


class AiQuotaExceededError(AppServiceError):
    """Raised when per-user or per-namespace daily AI quota/budget is reached."""

    def __init__(
        self,
        message: str = (
            "Bạn hoặc đơn vị đã sử dụng hết hạn mức lượt hỏi hoặc ngân sách xử lý trong ngày. "
            "Vui lòng thử lại vào ngày tiếp theo hoặc liên hệ người quản trị để điều chỉnh hạn mức."
        ),
    ) -> None:
        super().__init__(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            error_code="AI_QUOTA_EXCEEDED",
            message=message,
            headers={"Retry-After": "3600"},
        )


class AiPromptVersionNotFoundError(AppServiceError):
    """Raised when a requested AI prompt version or pricing record cannot be found."""

    def __init__(
        self,
        message: str = "Không tìm thấy phiên bản bộ chỉ dẫn hoặc mục cấu hình yêu cầu.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="AI_PROMPT_VERSION_NOT_FOUND",
            message=message,
        )


class AiEvalRunNotFoundError(AppServiceError):
    """Raised when a requested AI evaluation run or case result does not exist."""

    def __init__(
        self,
        message: str = "Không tìm thấy đợt kiểm định hoặc tình huống đánh giá yêu cầu.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="AI_EVAL_RUN_NOT_FOUND",
            message=message,
        )


class AiPricingConflictError(AppServiceError):
    """Raised when a model pricing rate conflicts with effective date constraints."""

    def __init__(
        self,
        message: str = "Khoảng ngày hiệu lực của biểu giá bị chồng lấn hoặc không hợp lệ.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code="AI_PRICING_CONFLICT",
            message=message,
        )


class KnowledgeDocumentNotFoundError(AppServiceError):
    """Raised when a requested knowledge document, version, or eval run cannot be found."""

    def __init__(
        self,
        message: str = "Không tìm thấy tài liệu hoặc phiên bản tham chiếu yêu cầu.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="KNOWLEDGE_DOCUMENT_NOT_FOUND",
            message=message,
        )


class KnowledgeDocumentConflictError(AppServiceError):
    """Raised when a document code, version, or protected system seed rule conflicts."""

    def __init__(
        self,
        message: str = "Mã tài liệu hoặc trạng thái phiên bản đang xung đột.",
        error_code: str = "KNOWLEDGE_DOCUMENT_CONFLICT",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code=error_code,
            message=message,
        )


class KnowledgeAccessDeniedError(AppServiceError):
    """Raised when the current user lacks ACL, role, permission, or branch scope for a document."""

    def __init__(
        self,
        message: str = "Tài khoản hiện tại không thuộc danh sách được phân quyền đọc hoặc chỉnh sửa tài liệu này.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            error_code="KNOWLEDGE_ACCESS_DENIED",
            message=message,
        )


class KnowledgeSecretDetectedError(AppServiceError):
    """Raised when a document upload contains raw credentials, keys, DSNs, or private keys."""

    def __init__(
        self,
        message: str = (
            "Đã từ chối nạp tài liệu do phát hiện dấu hiệu khóa bí mật, chuỗi kết nối hoặc thông tin xác thực nhạy cảm. "
            "Vui lòng loại bỏ hoàn toàn thông tin bí mật trước khi tải lên."
        ),
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="KNOWLEDGE_SECRET_DETECTED",
            message=message,
        )


class KnowledgeValidationError(AppServiceError):
    """Raised when document provenance, trust tier, ACL configuration, or content bounds are invalid."""

    def __init__(
        self,
        message: str = "Nội dung hoặc cấu hình phân quyền của tài liệu không hợp lệ.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="KNOWLEDGE_VALIDATION_ERROR",
            message=message,
        )


class AgentWorkflowNotFoundError(AppServiceError):
    """Raised when a requested product agent workflow run or action proposal does not exist."""

    def __init__(
        self,
        message: str = "Không tìm thấy phiên quy trình tự động hoặc đề xuất hành động yêu cầu.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="AGENT_WORKFLOW_NOT_FOUND",
            message=message,
        )


class AgentWorkflowConflictError(AppServiceError):
    """Raised when a cancel, approve, reject, or snapshot-stale guard conflicts with current state."""

    def __init__(
        self,
        message: str = "Trạng thái phiên quy trình hoặc đề xuất hành động đang xung đột hoặc dữ liệu nguồn đã thay đổi.",
        error_code: str = "AGENT_WORKFLOW_CONFLICT",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code=error_code,
            message=message,
        )


class AgentActionApprovalDeniedError(AppServiceError):
    """Raised when a user lacks permission or branch scope to approve/reject a proposed action."""

    def __init__(
        self,
        message: str = "Bạn không có quyền phê duyệt hoặc thực thi hành động đề xuất này.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            error_code="AGENT_ACTION_APPROVAL_DENIED",
            message=message,
        )


class AgentWorkflowValidationError(AppServiceError):
    """Raised when product agent run goals, budgets, or handoff parameters fail validation."""

    def __init__(
        self,
        message: str = "Mục tiêu hoặc tham số giới hạn của quy trình tự động không hợp lệ.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="AGENT_WORKFLOW_VALIDATION_ERROR",
            message=message,
        )


class ScenarioNotFoundError(AppServiceError):
    """Raised when a saved what-if scenario does not exist in the current namespace."""

    def __init__(
        self,
        message: str = "Không tìm thấy phương án mô phỏng này.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="SCENARIO_NOT_FOUND",
            message=message,
        )


class ScenarioAccessDeniedError(AppServiceError):
    """Raised when the current user lacks ACL permission to view, modify, or share a scenario."""

    def __init__(
        self,
        message: str = "Bạn không có quyền truy cập hoặc chỉnh sửa phương án mô phỏng này.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            error_code="SCENARIO_ACCESS_DENIED",
            message=message,
        )


class ScenarioConflictError(AppServiceError):
    """Raised on duplicate scenario names or conflicting saved scenario state."""

    def __init__(
        self,
        message: str = "Tên phương án mô phỏng đã tồn tại hoặc trạng thái phương án đang xung đột.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code="SCENARIO_CONFLICT",
            message=message,
        )


class ScenarioCapabilityNotReadyError(AppServiceError):
    """Raised when attempting promotion or inventory replenishment simulation before Đợt G data exists."""

    def __init__(
        self,
        message: str = "Phân hệ dữ liệu khuyến mãi hoặc sổ nhập xuất tồn kho chưa được kích hoạt nên chưa hỗ trợ loại mô phỏng này.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code="SCENARIO_CAPABILITY_NOT_READY",
            message=message,
        )


class ScenarioValidationError(AppServiceError):
    """Raised when what-if scenario filters, assumptions, or share targets are invalid."""

    def __init__(
        self,
        message: str = "Tham số giả định hoặc phạm vi lọc của phương án mô phỏng không hợp lệ.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="SCENARIO_VALIDATION_ERROR",
            message=message,
        )


class DecisionProposalNotFoundError(AppServiceError):
    """Raised when a governed decision proposal does not exist in the namespace."""

    def __init__(
        self,
        message: str = "Không tìm thấy đề xuất quyết định này.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="DECISION_PROPOSAL_NOT_FOUND",
            message=message,
        )


class DecisionProposalAccessDeniedError(AppServiceError):
    """Raised when actor lacks RBAC or branch scope access for a decision proposal."""

    def __init__(
        self,
        message: str = "Bạn không có quyền truy cập hoặc xử lý đề xuất quyết định này.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            error_code="DECISION_PROPOSAL_ACCESS_DENIED",
            message=message,
        )


class DecisionConflictError(AppServiceError):
    """Raised when proposal lifecycle transition conflicts with its current state."""

    def __init__(
        self,
        message: str = "Trạng thái hiện tại của đề xuất không cho phép thao tác này.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code="DECISION_STATE_CONFLICT",
            message=message,
        )


class DecisionVersionConflictError(AppServiceError):
    """Raised on optimistic-concurrency version mismatch during decision actions."""

    def __init__(
        self,
        message: str = "Đề xuất vừa được cập nhật sang phiên bản mới hơn. Vui lòng tải lại trước khi xử lý.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code="DECISION_VERSION_CONFLICT",
            message=message,
        )


class DecisionStaleEvidenceError(AppServiceError):
    """Raised when trying to approve a proposal whose pinned snapshot is no longer active."""

    def __init__(
        self,
        message: str = "Dữ liệu căn cứ của đề xuất đã cũ so với phiên chụp hiện hành. Cần làm mới căn cứ lên phiên bản mới trước khi phê duyệt.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code="DECISION_EVIDENCE_STALE",
            message=message,
        )


class DecisionActionCapabilityNotReadyError(AppServiceError):
    """Raised when attempting execution of an action draft for an unimplemented Wave G/H domain."""

    def __init__(
        self,
        message: str = "Phân hệ đặt mua nhà cung cấp, sổ kho hoặc khuyến mãi chưa được kích hoạt nên hệ thống chỉ lưu bản nháp hướng dẫn thủ công.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code="DECISION_ACTION_CAPABILITY_NOT_READY",
            message=message,
        )


class DecisionValidationError(AppServiceError):
    """Raised on invalid decision proposal inputs, fabricated quantities, or overlapping outcome windows."""

    def __init__(
        self,
        message: str = "Tham số đề xuất hoặc cửa sổ đánh giá kết quả không hợp lệ.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="DECISION_VALIDATION_ERROR",
            message=message,
        )


class StockNotFoundError(AppServiceError):
    """Raised when a requested stock balance, cutover, stocktake, transfer, or adjustment doc does not exist."""

    def __init__(
        self,
        message: str = "Không tìm thấy chứng từ hoặc số dư sổ kho tương ứng.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="STOCK_RECORD_NOT_FOUND",
            message=message,
        )


class StockConflictError(AppServiceError):
    """Raised on negative stock, transfer over-receive, cutover mismatch, duplicate reversal, or book drift."""

    def __init__(
        self,
        message: str = "Xung đột trạng thái sổ kho hoặc số lượng tồn không đủ.",
        *,
        error_code: str = "STOCK_CONFLICT",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code=error_code,
            message=message,
        )


class InvalidStockOperationError(AppServiceError):
    """Raised when inventory transfer, stocktake, cutover, or adjustment parameters fail validation."""

    def __init__(
        self,
        message: str = "Tham số thao tác sổ kho không hợp lệ.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="INVALID_STOCK_OPERATION",
            message=message,
        )


class PurchasingNotFoundError(AppServiceError):
    """Raised when a supplier, term, purchase order, receipt, or vendor return cannot be found."""

    def __init__(
        self,
        message: str = "Không tìm thấy hồ sơ nhà cung cấp hoặc chứng từ mua hàng tương ứng.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="PURCHASING_RECORD_NOT_FOUND",
            message=message,
        )


class PurchasingConflictError(AppServiceError):
    """Raised on MOQ/over-receipt policy conflict, PO state conflict, or idempotency payload mismatch."""

    def __init__(
        self,
        message: str = "Xung đột trạng thái đơn mua hàng hoặc chính sách nhận hàng.",
        *,
        error_code: str = "PURCHASING_CONFLICT",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code=error_code,
            message=message,
        )


class InvalidPurchasingOperationError(AppServiceError):
    """Raised when supplier, purchase order, receipt, or vendor return inputs fail business rules."""

    def __init__(
        self,
        message: str = "Tham số nghiệp vụ mua hàng hoặc quy đổi đơn vị không hợp lệ.",
        *,
        error_code: str = "INVALID_PURCHASING_OPERATION",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code=error_code,
            message=message,
        )


class OperationalSaleNotFoundError(AppServiceError):
    """Raised when an operational sale draft/order cannot be found in the active namespace."""

    def __init__(
        self,
        message: str = "Không tìm thấy hóa đơn hoặc bản nháp bán hàng tương ứng.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="OPERATIONAL_SALE_NOT_FOUND",
            message=message,
        )


class OperationalSaleConflictError(AppServiceError):
    """Raised on confirmed-sale immutability violation, cancelled state conflict, or idempotency mismatch."""

    def __init__(
        self,
        message: str = "Xung đột trạng thái đơn bán hàng hoặc đơn đã chốt xuất kho không thể chỉnh sửa.",
        *,
        error_code: str = "OPERATIONAL_SALE_CONFLICT",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code=error_code,
            message=message,
        )


class InvalidOperationalSaleError(AppServiceError):
    """Raised when operational sale inputs, discounts, tax rates, or manual payment amounts are invalid."""

    def __init__(
        self,
        message: str = "Thông tin đơn bán hàng, chiết khấu, thuế hoặc thanh toán không hợp lệ.",
        *,
        error_code: str = "INVALID_OPERATIONAL_SALE",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code=error_code,
            message=message,
        )


class SaleBackdateNotAllowedError(AppServiceError):
    """Raised when someone without the right confirms a counter sale dated before the current Vietnam day."""

    def __init__(self) -> None:
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            error_code="BACKDATE_NOT_ALLOWED",
            message="Bạn không có quyền ghi lùi ngày bán.",
        )


class FinanceNotFoundError(AppServiceError):
    """Raised when a customer return or target operational sale line cannot be found."""

    def __init__(
        self,
        message: str = "Không tìm thấy phiếu trả hàng hoặc dòng đơn bán gốc.",
        *,
        error_code: str = "CUSTOMER_RETURN_NOT_FOUND",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code=error_code,
            message=message,
        )


class FinanceConflictError(AppServiceError):
    """Raised on over-return, over-refund, unconfirmed sale return, or idempotency conflicts."""

    def __init__(
        self,
        message: str = "Xung đột dữ liệu trả hàng, vượt số lượng đã bán hoặc vượt trần tiền hoàn.",
        *,
        error_code: str = "CUSTOMER_RETURN_CONFLICT",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code=error_code,
            message=message,
        )


class InvalidFinanceOperationError(AppServiceError):
    """Raised when return quantities, date ranges, or manual refund parameters are invalid."""

    def __init__(
        self,
        message: str = "Thông tin phiếu trả hàng, hoàn tiền hoặc kỳ báo cáo lợi nhuận không hợp lệ.",
        *,
        error_code: str = "INVALID_FINANCE_OPERATION",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code=error_code,
            message=message,
        )


class ReplenishmentNotFoundError(AppServiceError):
    """Raised when a replenishment plan, location, or product does not exist."""

    def __init__(
        self,
        message: str = "Không tìm thấy kế hoạch bổ sung hàng hoặc đối tượng tham chiếu.",
        *,
        error_code: str = "REPLENISHMENT_NOT_FOUND",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code=error_code,
            message=message,
        )


class ReplenishmentConflictError(AppServiceError):
    """Raised on version conflict, stale snapshot evidence, budget/donor overflow, or duplicate draft execution."""

    def __init__(
        self,
        message: str = "Xung đột phiên bản, dữ liệu nguồn đã thay đổi hoặc chứng từ nháp đã được khởi tạo.",
        *,
        error_code: str = "REPLENISHMENT_CONFLICT",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code=error_code,
            message=message,
        )


class InvalidReplenishmentOperationError(AppServiceError):
    """Raised when MOQ, order multiple, service level, budget, or line override inputs are invalid."""

    def __init__(
        self,
        message: str = "Tham số kế hoạch bổ sung hoặc điều chỉnh số lượng không hợp lệ.",
        *,
        error_code: str = "INVALID_REPLENISHMENT_OPERATION",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code=error_code,
            message=message,
        )


class CustomerNotFoundError(AppServiceError):
    """Raised when a customer profile or referenced sales transaction cannot be found."""

    def __init__(
        self,
        message: str = "Không tìm thấy hồ sơ khách hàng hoặc giao dịch tham chiếu.",
        *,
        error_code: str = "CUSTOMER_NOT_FOUND",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code=error_code,
            message=message,
        )


class CustomerConflictError(AppServiceError):
    """Raised on duplicate external_customer_ref, already-anonymized customer, or legacy namespace backfill guard."""

    def __init__(
        self,
        message: str = "Mã tham chiếu khách hàng đã tồn tại hoặc trạng thái quyền riêng tư không cho phép thao tác này.",
        *,
        error_code: str = "CUSTOMER_CONFLICT",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code=error_code,
            message=message,
        )


class InvalidCustomerOperationError(AppServiceError):
    """Raised when customer profile, CSV order-link import, or privacy policy inputs are invalid."""

    def __init__(
        self,
        message: str = "Thông tin hồ sơ khách hàng, bộ lọc phân nhóm hoặc chính sách bảo lưu không hợp lệ.",
        *,
        error_code: str = "INVALID_CUSTOMER_OPERATION",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code=error_code,
            message=message,
        )


class MarketingNotFoundError(AppServiceError):
    """Raised when a marketing campaign, coupon, or referenced sales order does not exist."""

    def __init__(
        self,
        message: str = "Không tìm thấy chiến dịch khuyến mãi, mã ưu đãi hoặc giao dịch tham chiếu.",
        *,
        error_code: str = "MARKETING_NOT_FOUND",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code=error_code,
            message=message,
        )


class MarketingConflictError(AppServiceError):
    """Raised on duplicate campaign/coupon code, usage limit exhaustion, legacy namespace backfill guard, or blocked outbound delivery."""

    def __init__(
        self,
        message: str = "Mã chiến dịch/ưu đãi bị trùng, vượt hạn mức áp dụng hoặc thao tác không được phép ở trạng thái hiện tại.",
        *,
        error_code: str = "MARKETING_CONFLICT",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code=error_code,
            message=message,
        )


class InvalidMarketingOperationError(AppServiceError):
    """Raised when campaign schedule, discount parameters, target scope, or preview cart inputs are invalid."""

    def __init__(
        self,
        message: str = "Tham số chiến dịch khuyến mãi, điều kiện áp dụng hoặc giỏ hàng mô phỏng không hợp lệ.",
        *,
        error_code: str = "INVALID_MARKETING_OPERATION",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code=error_code,
            message=message,
        )


class RecommenderNotFoundError(AppServiceError):
    """Raised when a referenced product, customer profile, merchandising rule, or eval run does not exist."""

    def __init__(
        self,
        message: str = "Không tìm thấy sản phẩm, hồ sơ khách hàng hoặc quy tắc gợi ý tương ứng.",
        *,
        error_code: str = "RECOMMENDER_NOT_FOUND",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code=error_code,
            message=message,
        )


class RecommenderConflictError(AppServiceError):
    """Raised when customer personalization consent is opted out/anonymized or a duplicate rule conflicts."""

    def __init__(
        self,
        message: str = "Không thể thực hiện gợi ý cá nhân hóa hoặc lưu quy tắc do xung đột trạng thái đồng thuận/quy tắc.",
        *,
        error_code: str = "RECOMMENDER_CONFLICT",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code=error_code,
            message=message,
        )


class InvalidRecommenderOperationError(AppServiceError):
    """Raised when personalized recommender lacks a valid customer ID or policy/cart parameters are invalid."""

    def __init__(
        self,
        message: str = "Tham số giỏ hàng, hồ sơ khách hàng hoặc cấu hình gợi ý sản phẩm không hợp lệ.",
        *,
        error_code: str = "INVALID_RECOMMENDER_OPERATION",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code=error_code,
            message=message,
        )


class CausalExperimentNotFoundError(AppServiceError):
    """Raised when a causal experiment, protocol version, or analysis run does not exist."""

    def __init__(
        self,
        message: str = "Không tìm thấy hồ sơ thử nghiệm hoặc đợt đánh giá tác động tương ứng.",
        *,
        error_code: str = "EXPERIMENT_NOT_FOUND",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code=error_code,
            message=message,
        )


class CausalExperimentConflictError(AppServiceError):
    """Raised when randomization provenance, canonical namespace guard, or experiment state conflicts."""

    def __init__(
        self,
        message: str = "Không thể thực hiện thao tác do xung đột trạng thái thử nghiệm hoặc bằng chứng phân bổ ngẫu nhiên.",
        *,
        error_code: str = "EXPERIMENT_CONFLICT",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code=error_code,
            message=message,
        )


class InvalidCausalDesignError(AppServiceError):
    """Raised when pre/post windows overlap, power inputs are invalid, or causal protocol parameters fail validation."""

    def __init__(
        self,
        message: str = "Tham số thiết kế thử nghiệm, cửa sổ thời gian hoặc kiểm định giả định không hợp lệ.",
        *,
        error_code: str = "INVALID_CAUSAL_DESIGN",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code=error_code,
            message=message,
        )


class SimulationNotFoundError(AppServiceError):
    """Raised when a simulation/optimization study or saved comparison does not exist."""

    def __init__(
        self,
        message: str = "Không tìm thấy hồ sơ mô phỏng rủi ro hoặc phương án tối ưu tương ứng.",
        *,
        error_code: str = "SIMULATION_NOT_FOUND",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code=error_code,
            message=message,
        )


class SimulationAccessDeniedError(AppServiceError):
    """Raised when the caller lacks ACL or branch scope access to a simulation study."""

    def __init__(
        self,
        message: str = "Bạn không có quyền truy cập hoặc chỉnh sửa phương án mô phỏng này.",
        *,
        error_code: str = "SIMULATION_ACCESS_DENIED",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            error_code=error_code,
            message=message,
        )


class SimulationConflictError(AppServiceError):
    """Raised on missing verified cost/lead-time without declaration, infeasible proposal handoff, or duplicate name."""

    def __init__(
        self,
        message: str = "Không thể thực hiện thao tác do thiếu dữ liệu đầu vào xác thực hoặc xung đột trạng thái phương án.",
        *,
        error_code: str = "SIMULATION_CONFLICT",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code=error_code,
            message=message,
        )


class SimulationValidationError(AppServiceError):
    """Raised when correlation matrices, bounds, or optimization parameters fail domain validation."""

    def __init__(
        self,
        message: str = "Tham số phân phối xác suất, ma trận tương quan hoặc ràng buộc tối ưu không hợp lệ.",
        *,
        error_code: str = "SIMULATION_VALIDATION_ERROR",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code=error_code,
            message=message,
        )


class AuditResourceNotFoundError(AppServiceError):
    """Raised when an audit attestation, threat review, or backup manifest is missing."""

    def __init__(
        self,
        message: str = "Không tìm thấy hồ sơ kiểm toán, rà soát quyền hoặc gói sao lưu được yêu cầu.",
        *,
        error_code: str = "AUDIT_RESOURCE_NOT_FOUND",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code=error_code,
            message=message,
        )


class AuditConflictError(AppServiceError):
    """Raised on audit immutability violation, already-decided review, or corrupted backup checksum."""

    def __init__(
        self,
        message: str = "Xung đột trạng thái hoặc không thể thay đổi bản ghi kiểm toán bất biến.",
        *,
        error_code: str = "AUDIT_CONFLICT",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code=error_code,
            message=message,
        )


class AuditValidationError(AppServiceError):
    """Raised when privacy/retention bounds, scope limits, or restore configuration fail validation."""

    def __init__(
        self,
        message: str = "Tham số cấu hình chính sách bảo mật, lưu giữ hoặc khôi phục không hợp lệ.",
        *,
        error_code: str = "AUDIT_VALIDATION_ERROR",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code=error_code,
            message=message,
        )


class OpsResourceNotFoundError(AppServiceError):
    """Raised when a requested ops deployment event or verification run does not exist."""

    def __init__(
        self,
        message: str = "Không tìm thấy bản ghi vận hành hoặc lượt kiểm định.",
        *,
        error_code: str = "OPS_RESOURCE_NOT_FOUND",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code=error_code,
            message=message,
        )


class OpsConflictError(AppServiceError):
    """Raised on deployment/rollback workflow conflicts or unverified preconditions."""

    def __init__(
        self,
        message: str = "Xung đột trạng thái phát hành hoặc điều kiện an toàn chưa đạt.",
        *,
        error_code: str = "OPS_CONFLICT",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code=error_code,
            message=message,
        )


class OpsValidationError(AppServiceError):
    """Raised when load baseline, security scan, or deployment event parameters fail validation."""

    def __init__(
        self,
        message: str = "Tham số đo lường, kiểm định hoặc sự kiện phát hành không hợp lệ.",
        *,
        error_code: str = "OPS_VALIDATION_ERROR",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code=error_code,
            message=message,
        )


class IdentityValidationError(AppServiceError):
    """Raised when identity, MFA, recovery, or ABAC payload validation fails."""

    def __init__(
        self,
        message: str = "Dữ liệu hồ sơ hoặc chính sách danh tính không hợp lệ.",
        *,
        error_code: str = "IDENTITY_VALIDATION_ERROR",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code=error_code,
            message=message,
        )


class IdentityNotFoundError(AppServiceError):
    """Raised when a requested identity record, request, factor, provider, or ABAC rule is missing."""

    def __init__(
        self,
        message: str = "Không tìm thấy hồ sơ, yêu cầu hoặc chính sách danh tính.",
        *,
        error_code: str = "IDENTITY_NOT_FOUND",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code=error_code,
            message=message,
        )


class IdentityConflictError(AppServiceError):
    """Raised on duplicate registration, consumed token replay, or state conflict."""

    def __init__(
        self,
        message: str = "Thao tác danh tính xung đột với trạng thái hiện tại.",
        *,
        error_code: str = "IDENTITY_CONFLICT",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code=error_code,
            message=message,
        )


class IdentityForbiddenError(AppServiceError):
    """Raised when registration, escalation, self-approval, ABAC policy, or SSO link is denied."""

    def __init__(
        self,
        message: str = "Thao tác bị từ chối theo chính sách bảo mật và phân quyền.",
        *,
        error_code: str = "IDENTITY_FORBIDDEN",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            error_code=error_code,
            message=message,
        )


class MfaVerificationError(AppServiceError):
    """Raised when an MFA TOTP code, recovery code, or challenge token is invalid/replayed."""

    def __init__(
        self,
        message: str = "Mã xác thực hai bước không hợp lệ hoặc đã hết hạn.",
        *,
        error_code: str = "MFA_VERIFICATION_FAILED",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_401_UNAUTHORIZED,
            error_code=error_code,
            message=message,
        )


class OidcProviderNotConfiguredError(AppServiceError):
    """Raised fail-closed when OIDC provider credentials are missing or token validation fails."""

    def __init__(
        self,
        message: str = "Nhà cung cấp đăng nhập liên kết chưa được cấu hình đầy đủ.",
        *,
        error_code: str = "OIDC_PROVIDER_NOT_CONFIGURED",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code=error_code,
            message=message,
        )


class TenantValidationError(AppServiceError):
    """Raised when tenant/workspace metadata or isolation parameters are invalid."""

    def __init__(
        self,
        message: str = "Thông tin tổ chức hoặc không gian làm việc không hợp lệ.",
        *,
        error_code: str = "TENANT_VALIDATION_ERROR",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code=error_code,
            message=message,
        )


class TenantNotFoundError(AppServiceError):
    """Raised when a referenced tenant, workspace, or portability bundle does not exist."""

    def __init__(
        self,
        message: str = "Không tìm thấy tổ chức hoặc không gian làm việc yêu cầu.",
        *,
        error_code: str = "TENANT_NOT_FOUND",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code=error_code,
            message=message,
        )


class TenantAccessDeniedError(AppServiceError):
    """Raised fail-closed on cross-tenant access, spoofed tenant headers, or unauthorized cross-org queries."""

    def __init__(
        self,
        message: str = "Bạn không có quyền truy cập vào dữ liệu của tổ chức này.",
        *,
        error_code: str = "TENANT_CROSS_ACCESS_DENIED",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            error_code=error_code,
            message=message,
        )


class TenantConflictError(AppServiceError):
    """Raised on conflicting tenant/workspace codes or suspended lifecycle transitions."""

    def __init__(
        self,
        message: str = "Thao tác tổ chức bị xung đột với trạng thái hiện tại.",
        *,
        error_code: str = "TENANT_CONFLICT",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code=error_code,
            message=message,
        )


class TenantQuotaExceededError(AppServiceError):
    """Raised when a tenant operation exceeds the configured workspace/source/AI/job quota."""

    def __init__(
        self,
        message: str = "Tổ chức đã đạt giới hạn hạn mức tài nguyên cho phép.",
        *,
        error_code: str = "TENANT_QUOTA_EXCEEDED",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            error_code=error_code,
            message=message,
        )


class MobileDeviceNotFoundError(AppServiceError):
    """Raised when a mobile device record does not exist or is outside user scope."""

    def __init__(
        self,
        message: str = "Không tìm thấy thiết bị di động được yêu cầu.",
        *,
        error_code: str = "MOBILE_DEVICE_NOT_FOUND",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code=error_code,
            message=message,
        )


class MobileDeviceConflictError(AppServiceError):
    """Raised when a mobile device or push state transition conflicts with current status."""

    def __init__(
        self,
        message: str = "Trạng thái thiết bị di động không cho phép thao tác này.",
        *,
        error_code: str = "MOBILE_DEVICE_CONFLICT",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            error_code=error_code,
            message=message,
        )


class MobileValidationError(AppServiceError):
    """Raised when mobile device, deep link, or push payload fails validation."""

    def __init__(
        self,
        message: str = "Thông tin thiết bị di động hoặc liên kết sâu không hợp lệ.",
        *,
        error_code: str = "MOBILE_VALIDATION_ERROR",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code=error_code,
            message=message,
        )


class MobilePushProviderNotConfiguredError(AppServiceError):
    """Raised fail-closed when live mobile push dispatch is requested without provider credentials."""

    def __init__(
        self,
        message: str = "Cổng dịch vụ thông báo đẩy di động chưa được cấu hình trên máy chủ.",
        *,
        error_code: str = "MOBILE_PUSH_PROVIDER_NOT_CONFIGURED",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code=error_code,
            message=message,
        )


def _json_error(
    status_code: int,
    error_code: str,
    message: str,
    details: list[str] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    payload = ErrorResponse(error_code=error_code, message=message, details=details)
    return JSONResponse(status_code=status_code, content=payload.model_dump(), headers=headers)


# Pydantic writes its own messages in English; the first matching prefix of the error type wins.
_VALIDATION_MESSAGES_VI: tuple[tuple[str, str], ...] = (
    ("missing", "Thiếu thông tin bắt buộc."),
    ("string_too_short", "Cần ít nhất {min_length} ký tự."),
    ("string_too_long", "Không được quá {max_length} ký tự."),
    ("too_short", "Cần ít nhất {min_length} mục."),
    ("too_long", "Không được quá {max_length} mục."),
    ("greater_than_equal", "Giá trị phải từ {ge} trở lên."),
    ("greater_than", "Giá trị phải lớn hơn {gt}."),
    ("less_than_equal", "Giá trị không được quá {le}."),
    ("less_than", "Giá trị phải nhỏ hơn {lt}."),
    ("int_", "Cần nhập số nguyên."),
    ("float_", "Cần nhập số."),
    ("decimal_", "Cần nhập số hợp lệ."),
    ("finite_number", "Cần nhập số hợp lệ."),
    ("bool_", "Cần chọn có hoặc không."),
    ("string_type", "Cần nhập chữ."),
    ("string_pattern_mismatch", "Chưa đúng định dạng."),
    ("date", "Ngày giờ không hợp lệ."),
    ("time", "Thời gian không hợp lệ."),
    ("literal_error", "Giá trị không nằm trong danh sách cho phép."),
    ("enum", "Giá trị không nằm trong danh sách cho phép."),
    ("extra_forbidden", "Thông tin này không được hỗ trợ."),
    ("json_", "Nội dung gửi lên không đúng định dạng."),
)
_VIETNAMESE_LETTER_RE = re.compile(r"[À-ỹĐđ]")


def _validation_message_vi(err: dict[str, Any]) -> str:
    """Say what is wrong with one input in Vietnamese. Validators of this app already do."""
    msg = str(err.get("msg") or "").removeprefix("Value error, ").strip()
    if _VIETNAMESE_LETTER_RE.search(msg):
        return msg
    kind = str(err.get("type") or "")
    for prefix, template in _VALIDATION_MESSAGES_VI:
        if kind.startswith(prefix):
            try:
                return template.format(**(err.get("ctx") or {}))
            except (KeyError, IndexError):
                break
    return "Giá trị không hợp lệ."


def register_exception_handlers(app: FastAPI) -> None:
    """Attach global sanitized exception handlers to the FastAPI instance."""

    @app.exception_handler(AppServiceError)
    async def handle_app_error(_: Request, exc: AppServiceError) -> JSONResponse:
        return _json_error(
            exc.status_code,
            exc.error_code,
            exc.message,
            details=exc.details,
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        issues: list[str] = []
        for err in exc.errors():
            loc = ".".join(str(part) for part in err.get("loc", ()))
            msg = _validation_message_vi(err)
            issues.append(f"{loc}: {msg}" if loc else msg)
        return _json_error(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="VALIDATION_ERROR",
            message="Tham số yêu cầu không hợp lệ.",
            details=issues,
        )

    @app.exception_handler(HTTPException)
    async def handle_http_exception(_: Request, exc: HTTPException) -> JSONResponse:
        detail: Any = exc.detail
        message = detail if isinstance(detail, str) else "Yêu cầu không hợp lệ."
        return _json_error(
            status_code=exc.status_code,
            error_code="HTTP_ERROR",
            message=message,
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_: Request, __: Exception) -> JSONResponse:
        # Never return raw exception details or internal filesystem paths to clients.
        return _json_error(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            error_code="INTERNAL_SERVER_ERROR",
            message="Đã xảy ra lỗi hệ thống nội bộ.",
        )
