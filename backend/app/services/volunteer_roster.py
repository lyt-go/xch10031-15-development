"""志愿值班排班领域服务：登记排班时按证明号核验演练资质。

规则要点：
- 排班席核验走 exercise_cert.verify_for_roster，结论当场可见；
- 核验通过：排班已核验，快照使用时成绩与排班责任；
- 核验失败：登记已拒收记录留痕（谁拿哪份证、为何被拒），不改证书状态；
- 旧纸证被用过后，证明号、使用时成绩、排班责任随班次永久留档。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.exercise_cert import CERT_MODULE, audit, verify_for_roster
from app.store import store

ROSTER_MODULE = "volunteer_roster"


class VolunteerRosterService(BaseModuleService):
    MODULE = ROSTER_MODULE
    ENTITY = "值班排班"
    OPERATION_TERM = "登记排班"
    ACTION_HOLD = None
    LIST_FIELDS = ["班次编号", "志愿队伍", "队员", "证明号", "使用时成绩", "排班责任", "班次日期", "备注说明"]
    REQUIRED_FIELDS = ["班次编号", "志愿队伍", "队员", "证明号", "排班责任", "班次日期"]
    STATUS_ORDER = ["待核验", "已核验", "已拒收", "已取消"]
    ACTION_RULES: dict[str, str] = {}
    NEGATIVE_ACTIONS: list[str] = []

    def verify(self, cert_no: str, member: str) -> dict[str, Any]:
        """排班席只读核验：证明能否用于该队员的新班次。"""
        ok, message, cert = verify_for_roster(store.rows(CERT_MODULE), cert_no.strip(), member.strip())
        return {"ok": ok, "message": message, "cert": cert}

    def create_entry(self, values: dict[str, Any]):
        with store.edit_many([ROSTER_MODULE, CERT_MODULE]):
            return self._register(values)

    def _register(self, values: dict[str, Any]):
        missing = [f for f in self.REQUIRED_FIELDS if not str(values.get(f) or "").strip()]
        if missing:
            return None, missing
        shift = str(values["班次编号"]).strip()
        member = str(values["队员"]).strip()
        cert_no = str(values["证明号"]).strip()
        rosters = store.rows(ROSTER_MODULE)
        if any(
            r.get("班次编号") == shift and r.get("队员") == member and r.get("status") == "已核验"
            for r in rosters
        ):
            return None, [f"{member}在班次{shift}已有核验通过的排班，不得重复登记"]
        ok, message, cert = verify_for_roster(store.rows(CERT_MODULE), cert_no, member)
        entry: dict[str, Any] = {
            "id": max((int(r.get("id", 0)) for r in rosters), default=0) + 1,
            "status": "已核验" if ok else "已拒收",
            "pending": False,
            "abnormal": not ok,
            "班次编号": shift,
            "志愿队伍": str(values["志愿队伍"]).strip(),
            "队员": member,
            "证明号": cert_no,
            "使用时成绩": (cert or {}).get("成绩", "-") if ok else "-",
            "排班责任": str(values["排班责任"]).strip(),
            "班次日期": str(values["班次日期"]).strip(),
            "备注说明": message if not ok else str(values.get("备注说明") or message).strip(),
            "_cross_refs": {},
        }
        audit(entry, entry["排班责任"], "登记排班" if ok else "排班拒收", message)
        rosters.append(entry)
        if not ok:
            return None, [message]
        return entry, []
