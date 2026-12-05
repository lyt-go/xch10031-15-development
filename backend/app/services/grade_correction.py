"""成绩改判领域服务：改判发起、复核确认/暂扣、教官签最终结果。

规则要点：
- 改判在途（待复核确认/确认暂扣/待教官签发）时，原证置"改判待确认"，
  生效成绩仍是原成绩，未确认的改判结果不得公示为生效成绩；
- 复核确认后教官才能签最终结果；确认被暂扣时改判悬置，不阻塞补签批次其余人员；
- 教官签发生效：旧证作废留档（保留证明号、使用时成绩、排班责任），
  改判成绩合格才补发新证；教官驳回则原证恢复有效。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.exercise_cert import (
    CERT_MODULE,
    PASS_GRADES,
    STATUS_ACTIVE,
    STATUS_ANNULLED,
    STATUS_PENDING_CORRECTION,
    audit,
    find_current_cert,
    issue_cert,
    next_cert_no,
)
from app.store import store

CORRECTION_MODULE = "grade_correction"

ST_WAIT_REVIEW = "待复核确认"
ST_HELD = "确认暂扣"
ST_WAIT_FINAL = "待教官签发"
ST_EFFECTIVE = "已生效"
ST_REJECTED = "已驳回"

OPEN_STATUSES = (ST_WAIT_REVIEW, ST_HELD, ST_WAIT_FINAL)


def open_correction_for(
    corrections: list[dict[str, Any]], member: str, exercise: str, qual: str
) -> dict[str, Any] | None:
    """该队员该场次该资格的在途改判单（未签最终结果或未驳回）。"""
    for corr in corrections:
        if (
            corr.get("status") in OPEN_STATUSES
            and corr.get("队员") == member
            and corr.get("演练名称") == exercise
            and corr.get("资格项目") == qual
        ):
            return corr
    return None


class GradeCorrectionService(BaseModuleService):
    MODULE = CORRECTION_MODULE
    ENTITY = "成绩改判单"
    OPERATION_TERM = "发起改判"
    ACTION_HOLD = None
    LIST_FIELDS = ["改判单号", "队员", "演练名称", "资格项目", "原成绩", "改判成绩", "原证明号", "经办教官", "复核员", "备注说明"]
    REQUIRED_FIELDS = ["队员", "演练名称", "资格项目", "改判成绩", "经办教官", "复核员"]
    STATUS_ORDER = [ST_WAIT_REVIEW, ST_HELD, ST_WAIT_FINAL, ST_EFFECTIVE, ST_REJECTED]
    ACTION_RULES: dict[str, str] = {}
    NEGATIVE_ACTIONS: list[str] = []

    def create_entry(self, values: dict[str, Any]):
        """发起改判：锁定原证为改判待确认，原成绩仍是生效成绩。"""
        with store.edit_many([CORRECTION_MODULE, CERT_MODULE]):
            return self._file_correction(values)

    def _file_correction(self, values: dict[str, Any]):
        missing = [f for f in self.REQUIRED_FIELDS if not str(values.get(f) or "").strip()]
        if missing:
            return None, missing
        member = str(values["队员"]).strip()
        exercise = str(values["演练名称"]).strip()
        qual = str(values["资格项目"]).strip()
        certs = store.rows(CERT_MODULE)
        current = find_current_cert(certs, member, exercise, qual)
        if current is None:
            return None, [f"{member}在「{exercise}」的{qual}没有当前有效证明，无从改判"]
        if current.get("status") == STATUS_PENDING_CORRECTION:
            return None, [f"{member}的{qual}已存在在途改判，不得重复发起"]
        corrections = store.rows(CORRECTION_MODULE)
        corr_no = next_cert_no(corrections, "COR", field="改判单号")
        entry: dict[str, Any] = {
            "id": max((int(c.get("id", 0)) for c in corrections), default=0) + 1,
            "status": ST_WAIT_REVIEW,
            "pending": True,
            "abnormal": False,
            "改判单号": corr_no,
            "队员": member,
            "演练名称": exercise,
            "资格项目": qual,
            "原成绩": current.get("成绩"),
            "改判成绩": str(values["改判成绩"]).strip(),
            "原证明号": current.get("证明号"),
            "经办教官": str(values["经办教官"]).strip(),
            "复核员": str(values["复核员"]).strip(),
            "备注说明": str(values.get("备注说明") or "").strip(),
            "_cross_refs": {},
        }
        audit(entry, entry["经办教官"], "发起改判", f"原成绩「{entry['原成绩']}」拟改判为「{entry['改判成绩']}」")
        corrections.append(entry)
        current["status"] = STATUS_PENDING_CORRECTION
        audit(current, entry["经办教官"], "改判待确认", f"改判单{corr_no}在途，生效成绩仍为「{current.get('成绩')}」")
        return entry, []

    def review(self, correction_id: int, decision: str, operator: str):
        """复核员确认或暂扣确认响应；暂扣不生效，可之后再确认。"""
        with store.edit(CORRECTION_MODULE):
            corr = store.find(CORRECTION_MODULE, correction_id)
            if corr is None:
                return None, f"成绩改判单 {correction_id} 不存在"
            status = corr.get("status")
            if status not in (ST_WAIT_REVIEW, ST_HELD):
                return None, f"改判单{corr.get('改判单号')}当前{status}，不能复核确认"
            if decision == "确认":
                corr["status"] = ST_WAIT_FINAL
                audit(corr, operator, "复核确认", "复核通过，待教官签最终结果")
                return corr, f"改判单{corr.get('改判单号')}复核已确认，待教官签最终结果"
            if decision == "暂扣":
                corr["status"] = ST_HELD
                audit(corr, operator, "暂扣确认", "确认响应暂扣，改判暂不生效")
                return corr, f"改判单{corr.get('改判单号')}确认响应已暂扣，改判未生效"
            return None, f"未知复核决定「{decision}」，应为确认或暂扣"

    def finalize(self, correction_id: int, decision: str, operator: str):
        """教官签最终结果：签发生效或驳回；确认暂扣状态不可签。"""
        with store.edit_many([CORRECTION_MODULE, CERT_MODULE]):
            corr = store.find(CORRECTION_MODULE, correction_id)
            if corr is None:
                return None, f"成绩改判单 {correction_id} 不存在"
            if corr.get("status") == ST_HELD:
                return None, f"改判单{corr.get('改判单号')}确认响应被暂扣，复核员确认前教官不能签最终结果"
            if corr.get("status") != ST_WAIT_FINAL:
                return None, f"改判单{corr.get('改判单号')}当前{corr.get('status')}，不能签最终结果"
            certs = store.rows(CERT_MODULE)
            current = find_current_cert(certs, corr["队员"], corr["演练名称"], corr["资格项目"])
            if decision == "驳回":
                corr["status"] = ST_REJECTED
                corr["pending"] = False
                audit(corr, operator, "教官驳回", "改判驳回，原证明恢复有效")
                if current is not None and current.get("status") == STATUS_PENDING_CORRECTION:
                    current["status"] = STATUS_ACTIVE
                    audit(current, operator, "恢复有效", f"改判单{corr.get('改判单号')}被驳回")
                return corr, f"改判单{corr.get('改判单号')}已驳回，原证明恢复有效"
            if decision != "签发":
                return None, f"未知签发决定「{decision}」，应为签发或驳回"
            corr["status"] = ST_EFFECTIVE
            corr["pending"] = False
            audit(corr, operator, "教官签发", f"改判生效：「{corr['原成绩']}」改判为「{corr['改判成绩']}」")
            message = f"改判单{corr.get('改判单号')}已生效"
            annulled: dict[str, Any] | None = None
            if current is not None and current.get("证明号") == corr.get("原证明号"):
                current["status"] = STATUS_ANNULLED
                current["pending"] = False
                audit(current, operator, "改判作废", f"改判单{corr.get('改判单号')}生效，证明留档")
                annulled = current
            if corr["改判成绩"] in PASS_GRADES:
                cert, cert_message = issue_cert(
                    certs,
                    member=corr["队员"],
                    exercise=corr["演练名称"],
                    qual=corr["资格项目"],
                    grade=corr["改判成绩"],
                    source="改判补发",
                    operator=operator,
                    note=f"改判单{corr.get('改判单号')}生效后补发",
                    prefix="CRT",
                    link_previous=annulled,
                )
                if cert is None:
                    return None, cert_message
                message = f"{message}；{cert_message}"
            else:
                message = f"{message}；改判成绩「{corr['改判成绩']}」不合格，不再补发证明"
            return corr, message
