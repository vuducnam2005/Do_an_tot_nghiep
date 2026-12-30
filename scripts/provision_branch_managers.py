"""Create the store managers of the five Hanoi stores and connect them to internal messaging.

Safe to run again: an existing account keeps its password and is only put back to the right role and store.
Passwords are written to `tmp/branch_manager_credentials.local.md` (ignored by Git), never to the log.

    python scripts/provision_branch_managers.py --dry-run
    python scripts/provision_branch_managers.py --apply
    python scripts/provision_branch_managers.py --apply --credentials -        # reads that file from stdin, writes nothing
    python scripts/provision_branch_managers.py --apply --reset-passwords      # puts the passwords of the file back
    python scripts/provision_branch_managers.py --rename                       # only moves old login names to the current ones
    python scripts/provision_branch_managers.py --set-password                 # asks for one password for all five, never shows it
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
from getpass import getpass
import json
from pathlib import Path
import re
import secrets
import string
import sys

from sqlalchemy import select

REPO_ROOT = Path(__file__).resolve().parents[1]
CONTAINER_APP_DIR = Path("/app")
API_ROOT = CONTAINER_APP_DIR if (CONTAINER_APP_DIR / "app").is_dir() else (REPO_ROOT / "services" / "api")
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.core.config import Settings, get_settings  # noqa: E402
from app.db.session import session_scope  # noqa: E402
from app.modules.audit.writer import record_central_audit_event_safe  # noqa: E402
from app.modules.auth.models import AuthUser  # noqa: E402
from app.modules.auth.schemas import AuthUserPublic, get_permissions_for_role  # noqa: E402
from app.modules.auth.service import create_member_user, hash_password, revoke_all_user_sessions  # noqa: E402
from app.modules.inventory.lot_service import business_today_vn  # noqa: E402
from app.modules.messaging.directive_schemas import DirectiveFact  # noqa: E402
from app.modules.messaging.directives import (  # noqa: E402
    DirectiveDraft,
    ensure_policy_channel,
    issue_directive_in_tx,
)
from app.modules.messaging.models import MsgConversation, MsgParticipant  # noqa: E402
from app.modules.messaging.realtime import notify_messaging_subscribers  # noqa: E402
from app.modules.messaging.schemas import CreateGroupConversationRequest  # noqa: E402
from app.modules.messaging.service import create_group_conversation  # noqa: E402
from app.modules.organization.models import OrgLocation, UserLocationMembership  # noqa: E402
from app.modules.recommendations.policy_rows import PolicyRow, load_policy_data  # noqa: E402
from app.modules.sales.profiles import resolve_sales_source_profile  # noqa: E402

MANAGERS = {
    "HN01": ("xom", "Quản lý Cơ sở Phố Xốm"),
    "HN02": ("tranduyhung", "Quản lý Cơ sở Trần Duy Hưng"),
    "HN03": ("huynhthuckhang", "Quản lý Cơ sở Huỳnh Thúc Kháng"),
    "HN04": ("caugiay", "Quản lý Cơ sở Cầu Giấy"),
    "HN05": ("minhkhai", "Quản lý Cơ sở Minh Khai"),
}
# Login names before 2026-12-30. The account itself stays, so its store, chats and history stay with it.
FORMER_USERNAMES = {
    "xom": "ql_phoxom",
    "tranduyhung": "ql_tranduyhung",
    "huynhthuckhang": "ql_huynhthuckhang",
    "caugiay": "ql_caugiay",
    "minhkhai": "ql_minhkhai",
}
MIN_PASSWORD_LENGTH = 12
EXEC_GROUP_TITLE = "Ban điều hành chuỗi"
CREDENTIALS_FILE = REPO_ROOT / "tmp" / "branch_manager_credentials.local.md"
CREDENTIAL_ROW = re.compile(r"^\|\s*`([a-z0-9._@-]{3,64})`\s*\|\s*`([^`]+)`\s*\|", re.MULTILINE)
LANE_WORK_VI = {
    "RESTOCK": "Nhập hoặc bổ sung gấp",
    "TRANSFER": "Nhận hàng điều chuyển từ Kho tổng",
    "CLEAR_STOCK": "Xả tồn và hàng cận hạn",
    "REVIEW_PRICE": "Rà soát giá và biên lãi",
}


def new_password() -> str:
    """16 characters without look-alikes, always with upper case, lower case, a digit and a symbol."""
    lower = "".join(set(string.ascii_lowercase) - set("lo"))
    upper = "".join(set(string.ascii_uppercase) - set("IO"))
    digits, symbols = "23456789", "#@%+="
    chars = [secrets.choice(pool) for pool in (lower, upper, digits, symbols)]
    chars += [secrets.choice(lower + upper + digits) for _ in range(12)]
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


def read_passwords(source: str) -> dict[str, str]:
    if source == "-":
        text = sys.stdin.read()
    else:
        path = Path(source)
        text = path.read_text(encoding="utf-8") if path.is_file() else ""
    return dict(CREDENTIAL_ROW.findall(text))


def write_passwords(source: str, passwords: dict[str, str]) -> None:
    if source == "-":
        return
    path = Path(source)
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = [
        f"| `{username}` | `{passwords[username]}` | {name} | {code} |"
        for code, (username, name) in MANAGERS.items()
        if username in passwords
    ]
    path.write_text(
        "# Tài khoản Quản lý cơ sở\n\nTệp cục bộ, không đưa vào Git. Có thể đổi mật khẩu trong Tài khoản & Phân quyền.\n\n"
        "| Tên đăng nhập | Mật khẩu | Tên hiển thị | Cơ sở |\n|---|---|---|---|\n" + "\n".join(rows) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def owner_of(session, settings: Settings) -> AuthUserPublic:
    user = session.scalar(
        select(AuthUser).where(AuthUser.is_admin.is_(True), AuthUser.is_active.is_(True)).order_by(AuthUser.id)
    )
    if user is None:
        raise SystemExit("Chưa có tài khoản quản trị đang hoạt động để thực hiện.")
    return AuthUserPublic(
        id=user.id,
        username=user.username,
        display_name=user.display_name,
        role="admin",
        is_admin=True,
        is_active=True,
        must_change_password=False,
        location_access_mode="ALL_LOCATIONS",
        permissions=get_permissions_for_role("admin"),
    )


def rename_former_accounts(session, *, ns: str, owner: AuthUserPublic) -> dict[str, str]:
    outcomes: dict[str, str] = {}
    for username, _name in MANAGERS.values():
        former = FORMER_USERNAMES.get(username)
        user = session.scalar(select(AuthUser).where(AuthUser.username == former)) if former else None
        if user is None:
            continue
        if session.scalar(select(AuthUser.id).where(AuthUser.username == username)) is not None:
            raise SystemExit(f"Đã có cả {former} và {username}. Chưa đổi tên tài khoản nào.")
        user.username = username
        outcomes[former] = username
        record_central_audit_event_safe(
            session, source_namespace=ns, event_domain="AUTH", event_action="BRANCH_MANAGER_RENAMED",
            severity="INFO", actor_user_id=owner.id, actor_username=owner.username, actor_role="admin",
            target_type="USER", target_id=username, outcome="SUCCEEDED",
            summary_vi=f"Đổi tên đăng nhập {former} thành {username}.",
        )
    session.commit()
    return outcomes


def set_shared_password(session, *, ns: str, owner: AuthUserPublic) -> list[str]:
    """Ask for one password at the keyboard and give it to every store manager; their open sessions end."""
    users = list(session.scalars(select(AuthUser).where(AuthUser.username.in_([u for u, _ in MANAGERS.values()]))))
    if len(users) != len(MANAGERS):
        raise SystemExit("Chưa đủ tài khoản cơ sở với tên mới. Chạy --rename trước. Chưa đổi mật khẩu nào.")
    password = getpass("Mật khẩu mới cho các tài khoản cơ sở (không hiện khi gõ): ")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise SystemExit(f"Mật khẩu cần ít nhất {MIN_PASSWORD_LENGTH} ký tự. Chưa đổi mật khẩu nào.")
    if getpass("Gõ lại một lần nữa: ") != password:
        raise SystemExit("Hai lần gõ không giống nhau. Chưa đổi mật khẩu nào.")
    for user in users:
        user.password_hash = hash_password(password)
        user.must_change_password = False
        revoke_all_user_sessions(session, target_user_id=int(user.id))
        record_central_audit_event_safe(
            session, source_namespace=ns, event_domain="AUTH", event_action="BRANCH_MANAGER_PASSWORD_SET",
            severity="WARNING", actor_user_id=owner.id, actor_username=owner.username, actor_role="admin",
            target_type="USER", target_id=user.username, outcome="SUCCEEDED",
            summary_vi=f"Đặt lại mật khẩu tài khoản {user.username}.",
        )
    session.commit()
    return sorted(user.username for user in users)


def provision_account(
    session, *, ns: str, owner: AuthUserPublic, store: OrgLocation, username: str, name: str,
    passwords: dict[str, str], reset: bool,
) -> str:
    user = session.scalar(select(AuthUser).where(AuthUser.username == username))
    outcome = "giữ nguyên"
    if user is None:
        passwords.setdefault(username, new_password())
        create_member_user(
            session, username=username, display_name=name, role="branch_manager",
            temporary_password=passwords[username], location_access_mode="SCOPED", location_ids=[store.public_id],
            source_namespace=ns, actor_user_id=owner.id,
        )
        user = session.scalar(select(AuthUser).where(AuthUser.username == username))
        outcome = "tạo mới"
    elif reset:
        passwords.setdefault(username, new_password())
        user.password_hash = hash_password(passwords[username])
        revoke_all_user_sessions(session, target_user_id=int(user.id))
        outcome = "đặt lại mật khẩu"
    user = session.scalar(select(AuthUser).where(AuthUser.username == username))
    before = (user.role, user.is_admin, user.is_active, user.location_access_mode, user.must_change_password)
    user.role, user.is_admin, user.is_active = "branch_manager", False, True
    user.location_access_mode, user.must_change_password = "SCOPED", False
    if outcome == "giữ nguyên" and before != ("branch_manager", False, True, "SCOPED", False):
        outcome = "chuẩn hóa quyền"

    # Exactly one store: another active membership would let this account read a second store
    memberships = list(
        session.scalars(
            select(UserLocationMembership).where(
                UserLocationMembership.user_id == user.id, UserLocationMembership.source_namespace == ns
            )
        )
    )
    mine = next((m for m in memberships if m.location_id == store.id), None)
    if mine is None:
        session.add(
            UserLocationMembership(
                user_id=user.id, location_id=store.id, source_namespace=ns, is_active=True, granted_by_user_id=owner.id
            )
        )
        outcome = "chuẩn hóa quyền" if outcome == "giữ nguyên" else outcome
    for membership in memberships:
        membership.is_active = membership is mine
    if outcome != "giữ nguyên":
        record_central_audit_event_safe(
            session, source_namespace=ns, event_domain="AUTH", event_action="BRANCH_MANAGER_PROVISIONED",
            severity="INFO", actor_user_id=owner.id, actor_username=owner.username, actor_role="admin",
            location_id=store.id, target_type="USER", target_id=username, outcome="SUCCEEDED",
            summary_vi=f"Tài khoản {username} phụ trách {store.location_name}: {outcome}.", details={"location": store.location_code},
        )
    session.commit()
    return outcome


def ensure_group(
    session, *, settings: Settings, ns: str, owner: AuthUserPublic, kind: str, title: str,
    store: OrgLocation | None, member_ids: list[int],
) -> None:
    query = select(MsgConversation).where(
        MsgConversation.source_namespace == ns, MsgConversation.conversation_type == kind
    )
    query = query.where(MsgConversation.location_id == store.id) if store else query.where(MsgConversation.title == title)
    group = session.scalar(query.order_by(MsgConversation.id).limit(1))
    if group is None:
        create_group_conversation(
            session, settings=settings, current_user=owner,
            payload=CreateGroupConversationRequest(
                conversation_type=kind, title=title, location_id=store.public_id if store else None,
                member_user_ids=member_ids,
            ),
        )
        return
    present = {
        int(p.user_id): p
        for p in session.scalars(select(MsgParticipant).where(MsgParticipant.conversation_id == group.id))
    }
    for user_id in [owner.id, *member_ids]:
        member = present.get(user_id)
        if member is None:
            session.add(
                MsgParticipant(
                    conversation_id=group.id, user_id=user_id, member_role="MEMBER", is_active=True,
                    visible_from_seq=0, added_by_user_id=owner.id,
                )
            )
        elif not member.is_active:
            member.is_active, member.removed_at = True, None
    session.commit()


def _first_notice(store: OrgLocation, rows: list[PolicyRow], as_of: str) -> DirectiveDraft:
    """The store's own situation today, taken from the decision board."""
    today = business_today_vn()
    counts: dict[str, int] = {}
    for row in rows:
        counts[row.lane] = counts.get(row.lane, 0) + 1
    urgent = [row for row in rows if row.severity == "CRITICAL"][:3] or rows[:3]
    facts = [DirectiveFact(label=label, value=f"{counts[lane]} mặt hàng") for lane, label in LANE_WORK_VI.items() if counts.get(lane)]
    facts += [
        DirectiveFact(
            label=row.product_name[:300],
            value=f"Còn {row.sellable} {row.unit}"
            + (f", đủ bán khoảng {str(row.days_of_cover).replace('.', ',')} ngày" if row.days_of_cover is not None else ""),
        )
        for row in urgent
    ]
    return DirectiveDraft(
        category="STOCK",
        priority="IMPORTANT",
        title=f"Ưu tiên xử lý hàng hóa tại {store.location_name}",
        body_text=(
            f"Số liệu bán đến ngày {as_of}. Quản lý cơ sở mở Hỗ trợ quyết định, kiểm tra số tồn thực tế trên kệ và "
            "gửi đề xuất cho những mặt hàng cần bổ sung, điều chuyển hoặc xả tồn."
        ),
        source_type="MANUAL",
        source_key=f"provision:store:{store.public_id}",
        location_ids=[int(store.id)],
        key_metric=f"{len(rows)} việc cần xử lý",
        effective_from=today,
        effective_to=today + timedelta(days=7),
        facts=facts,
    )


CHAIN_NOTICE = DirectiveDraft(
    category="REVENUE_OPS",
    priority="IMPORTANT",
    title="Nề nếp vận hành hằng ngày tại các cơ sở",
    body_text=(
        "Đầu ca: xem các thẻ màu đỏ trong Hỗ trợ quyết định và gửi đề xuất ngay cho mặt hàng sắp hết.\n"
        "Trong ngày: bấm Xác nhận khi nhận chính sách mới; có vướng mắc thì trao đổi lại ngay trên thẻ chính sách.\n"
        "Cuối ca: kiểm quỹ và chốt sổ chi nhánh."
    ),
    source_type="MANUAL",
    source_key="provision:chain",
    key_metric="Xác nhận chính sách trong ngày",
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--rename", action="store_true")
    mode.add_argument("--set-password", action="store_true")
    parser.add_argument("--credentials", default=str(CREDENTIALS_FILE))
    parser.add_argument("--reset-passwords", action="store_true")
    args = parser.parse_args()

    settings = get_settings()
    ns = resolve_sales_source_profile(settings).source_namespace
    if args.rename or args.set_password:
        with session_scope(settings) as session:
            owner = owner_of(session, settings)
            if args.rename:
                result = {"renamed": rename_former_accounts(session, ns=ns, owner=owner)}
            else:
                result = {"password_set_for": set_shared_password(session, ns=ns, owner=owner)}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    passwords = read_passwords(args.credentials)
    report: dict[str, object] = {"mode": "apply" if args.apply else "dry-run", "source_namespace": ns}
    with session_scope(settings) as session:
        stores = {
            loc.location_code: loc
            for loc in session.scalars(
                select(OrgLocation).where(
                    OrgLocation.source_namespace == ns,
                    OrgLocation.location_code.in_(tuple(MANAGERS)),
                    OrgLocation.location_type == "STORE",
                    OrgLocation.status == "ACTIVE",
                )
            )
        }
        missing = sorted(set(MANAGERS) - set(stores))
        if missing:
            raise SystemExit(f"Thiếu cơ sở đang hoạt động: {', '.join(missing)}. Chưa thay đổi gì.")
        if args.dry_run:
            existing = set(
                session.scalars(select(AuthUser.username).where(AuthUser.username.in_([u for u, _ in MANAGERS.values()])))
            )
            report["accounts"] = {
                username: f"{'đã có' if username in existing else 'sẽ tạo'} → {stores[code].location_name}"
                for code, (username, _) in MANAGERS.items()
            }
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return

        owner = owner_of(session, settings)
        for former, username in rename_former_accounts(session, ns=ns, owner=owner).items():
            if former in passwords:
                passwords[username] = passwords.pop(former)
        # Saved before the first account exists: a run that stops half-way never leaves an unknown password behind
        for username, _ in MANAGERS.values():
            known = session.scalar(select(AuthUser.id).where(AuthUser.username == username)) is not None
            if not known or args.reset_passwords:
                passwords.setdefault(username, new_password())
        write_passwords(args.credentials, passwords)
        report["accounts"] = {
            username: provision_account(
                session, ns=ns, owner=owner, store=stores[code], username=username, name=name,
                passwords=passwords, reset=args.reset_passwords,
            )
            for code, (username, name) in MANAGERS.items()
        }
        manager_ids = {
            code: int(session.scalar(select(AuthUser.id).where(AuthUser.username == username)))
            for code, (username, _) in MANAGERS.items()
        }
        for code, store in stores.items():
            ensure_group(
                session, settings=settings, ns=ns, owner=owner, kind="STORE_GROUP", title=store.location_name,
                store=store, member_ids=[manager_ids[code]],
            )
        ensure_group(
            session, settings=settings, ns=ns, owner=owner, kind="EXEC_GROUP", title=EXEC_GROUP_TITLE,
            store=None, member_ids=list(manager_ids.values()),
        )

        board = load_policy_data(session, settings=settings, current_user=owner)
        as_of = f"{board.as_of_sales:%d/%m/%Y}" if board.as_of_sales else f"{business_today_vn():%d/%m/%Y}"
        ensure_policy_channel(session, ns=ns, store=None)
        issue_directive_in_tx(session, ns=ns, actor=owner, draft=CHAIN_NOTICE)
        for store in stores.values():
            ensure_policy_channel(session, ns=ns, store=store)
            rows = [row for row in board.all_rows if row.location_id == store.public_id and not row.is_minor]
            if rows:
                issue_directive_in_tx(session, ns=ns, actor=owner, draft=_first_notice(store, rows, as_of))
        session.commit()
        notify_messaging_subscribers()

        report["memberships"] = {
            username: sorted(
                f"{kind}: {title}"
                for kind, title in session.execute(
                    select(MsgConversation.conversation_type, MsgConversation.title)
                    .join(MsgParticipant, MsgParticipant.conversation_id == MsgConversation.id)
                    .where(MsgParticipant.user_id == manager_ids[code], MsgParticipant.is_active.is_(True))
                )
            )
            for code, (username, _) in MANAGERS.items()
        }
    report["credentials"] = "đọc từ đầu vào" if args.credentials == "-" else args.credentials
    report["finished_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
