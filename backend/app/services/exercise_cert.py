"""演练通过证明领域服务：证书状态机与签发/作废规则集中在本文件。

状态约定：
- 有效：当前可用于安排值班的唯一通过证明；
- 改判待确认：成绩改判在途，生效成绩仍是原成绩，但新排班暂扣；
- 已补签取代 / 已改判作废：留档旧证，保留证明号、成绩与排班责任，不再用于排班。

硬约束：同一队员 + 同一演练场次 + 同一资格项目，"有效/改判待确认"的证明至多一份。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.services.base import BaseModuleService
from app.store import store

CERT_MODULE = "exercise_cert"

STATUS_ACTIVE = "有效"
STATUS_PENDING_CORRECTION = "改判待确认"
STATUS_SUPERSEDED = "已补签取代"
STATUS_ANNULLED = "已改判作废"

# 当前证（非留档）状态：唯一约束作用在这两态上。
CURRENT_STATUSES = (STATUS_ACTIVE, STATUS_PENDING_CORRECTION)

PASS_GRADES = ("合格", "良好", "优秀")


def now_stamp() -> str:
    return datetime.now().isoformat(timespec="seconds")


def audit(row: dict[str, Any], actor: str, action: str, detail: str) -> None:
    """经办留痕：改判、签发、作废都能追到谁在哪一步做了什么。"""
    row.setdefault("_audit", []).append(
        {"时间": now_stamp(), "经办": actor, "动作": action, "说明": detail}
    )


def cert_key(cert: dict[str, Any]) -> tuple[str, str, str]:
    return (str(cert.get("队员", "")), str(cert.get("演练名称", "")), str(cert.get("资格项目", "")))


def find_current_cert(
    certs: list[dict[str, Any]], member: str, exercise: str, qual: str
) -> dict[str, Any] | None:
    """同一队员同一场次同一资格的当前证（有效或改判待确认），至多一份。"""
    for cert in certs:
        if cert.get("status") in CURRENT_STATUSES and cert_key(cert) == (member, exercise, qual):
            return cert
    return None


def find_cert_by_no(certs: list[dict[str, Any]], cert_no: str) -> dict[str, Any] | None:
    return next((c for c in certs if c.get("证明号") == cert_no), None)


def has_record(certs: list[dict[str, Any]], member: str, exercise: str, qual: str) -> bool:
    """是否存在该队员该场次该资格的成绩档案（含留档旧证）——补签的前提。"""
    return any(cert_key(cert) == (member, exercise, qual) for cert in certs)


def next_cert_no(rows: list[dict[str, Any]], prefix: str, field: str = "证明号") -> str:
    year = datetime.now().year
    head = f"{prefix}-{year}-"
    top = 0
    for row in rows:
        no = str(row.get(field, ""))
        if no.startswith(head) and no[len(head):].isdigit():
            top = max(top, int(no[len(head):]))
    return f"{head}{top + 1:04d}"


def issue_cert(
    certs: list[dict[str, Any]],
    *,
    member: str,
    exercise: str,
    qual: str,
    grade: str,
    source: str,
    operator: str,
    note: str,
    prefix: str = "REI",
    link_previous: dict[str, Any] | None = None,
) -> tuple[dict[str, Any] | None, str]:
    """签发新证：先校验唯一约束，再把同 key 旧证置为留档，最后落新证。

    link_previous 用于改判补发：旧证已被改判作废（非当前证），仍需建立新旧证链。
    调用方须处在 store.edit_many 事务里，certs 为事务内记录。
    """
    current = find_current_cert(certs, member, exercise, qual)
    if current is not None and current.get("status") == STATUS_PENDING_CORRECTION:
        return None, (
            f"{member}在「{exercise}」的{qual}存在待确认改判，"
            "改判未签最终结果前不得签发新证明，避免同一资格重复签发"
        )
    cert_no = next_cert_no(certs, prefix)
    entry: dict[str, Any] = {
        "id": max((int(c.get("id", 0)) for c in certs), default=0) + 1,
        "status": STATUS_ACTIVE,
        "pending": True,
        "abnormal": False,
        "证明号": cert_no,
        "队员": member,
        "演练名称": exercise,
        "资格项目": qual,
        "成绩": grade,
        "来源": source,
        "排班责任": "-",
        "备注说明": note,
        "_cross_refs": {},
    }
    if current is not None:
        # 旧证留档：证明号、成绩、排班责任原样保留，仅状态转为留档。
        current["status"] = STATUS_SUPERSEDED
        current["pending"] = False
        audit(current, operator, "旧证留档", f"被新证明{cert_no}取代，原成绩「{current.get('成绩')}」留档")
    previous = current if current is not None else link_previous
    if previous is not None:
        entry["_supersedes"] = previous.get("证明号")
        previous["_superseded_by"] = cert_no
    audit(entry, operator, "签发证明", f"{source}，证明号{cert_no}")
    certs.append(entry)
    return entry, f"已签发{source}证明{cert_no}（{member}·{qual}）"


def verify_for_roster(
    certs: list[dict[str, Any]], cert_no: str, member: str
) -> tuple[bool, str, dict[str, Any] | None]:
    """排班席核验：判断证明号当前能否用于该队员的新班次。"""
    cert = find_cert_by_no(certs, cert_no)
    if cert is None:
        return False, f"证明号{cert_no}不存在，无法核验", None
    if cert.get("队员") != member:
        return False, f"证明号{cert_no}属于{cert.get('队员')}，不能用于{member}排班", cert
    status = cert.get("status")
    if status == STATUS_ACTIVE:
        return True, f"证明号{cert_no}有效，{member}的{cert.get('资格项目')}成绩「{cert.get('成绩')}」可用于本班排班", cert
    if status == STATUS_PENDING_CORRECTION:
        return False, (
            f"证明号{cert_no}存在待确认改判，改判未签最终结果前暂不可用于新班次；"
            f"当前生效成绩仍为「{cert.get('成绩')}」，未确认的改判结果不作为生效成绩公示"
        ), cert
    if status == STATUS_SUPERSEDED:
        new_no = cert.get("_superseded_by", "")
        suffix = f"，请改用当前有效证明{new_no}" if new_no else ""
        return False, f"证明号{cert_no}已被补签取代并留档{suffix}", cert
    return False, f"证明号{cert_no}已经成绩改判作废，不得用于排班", cert


class ExerciseCertService(BaseModuleService):
    MODULE = CERT_MODULE
    ENTITY = "演练通过证明"
    OPERATION_TERM = "签发证明"
    ACTION_HOLD = None
    LIST_FIELDS = ["证明号", "队员", "演练名称", "资格项目", "成绩", "来源", "排班责任", "备注说明"]
    REQUIRED_FIELDS: list[str] = []
    STATUS_ORDER = [STATUS_ACTIVE, STATUS_PENDING_CORRECTION, STATUS_SUPERSEDED, STATUS_ANNULLED]
    ACTION_RULES: dict[str, str] = {}
    NEGATIVE_ACTIONS: list[str] = []

    def create_entry(self, values: dict[str, Any]):
        return None, ["演练通过证明只能经补签批次或成绩改判流程签发，不支持手工登记"]

    def trace(self, cert_no: str) -> dict[str, Any] | None:
        """按证明号追溯：证书本体、使用它的班次、相关改判、新旧证链。"""
        certs = store.rows(CERT_MODULE)
        cert = find_cert_by_no(certs, cert_no)
        if cert is None:
            return None
        rosters = [r for r in store.rows("volunteer_roster") if r.get("证明号") == cert_no]
        corrections = [
            c for c in store.rows("grade_correction") if c.get("原证明号") == cert_no
        ]
        chain: list[dict[str, Any]] = []
        seen = cert
        while seen is not None:
            nxt = find_cert_by_no(certs, str(seen.get("_superseded_by", "")))
            if nxt is None or nxt is seen:
                break
            chain.append(nxt)
            seen = nxt
        return {
            "cert": cert,
            "rosters": rosters,
            "corrections": corrections,
            "superseded_by_chain": chain,
            "supersedes": cert.get("_supersedes"),
        }
