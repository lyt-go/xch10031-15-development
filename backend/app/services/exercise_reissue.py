"""演练补签批次领域服务：批量补签的登记、条目准备与签发。

规则要点：
- 补签只适用于批次指定演练，且队员须有该场该资格的成绩档案；
- 队员存在在途改判时，其补签签发挂起，但批次内其余人员照常办理；
- 签发走 exercise_cert.issue_cert，保证同一资格不重复出有效证。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.exercise_cert import (
    CERT_MODULE,
    STATUS_ACTIVE,
    audit,
    find_current_cert,
    has_record,
    issue_cert,
    next_cert_no,
)
from app.services.grade_correction import CORRECTION_MODULE, open_correction_for
from app.store import store

REISSUE_MODULE = "exercise_reissue"

ITEM_PENDING = "待准备"
ITEM_PREPARED = "已准备"
ITEM_ISSUED = "已签发"


def split_members(raw: str) -> list[str]:
    for sep in ("，", "、", ",", ";", "；"):
        raw = raw.replace(sep, " ")
    return [name for name in (part.strip() for part in raw.split()) if name]


class ExerciseReissueService(BaseModuleService):
    MODULE = REISSUE_MODULE
    ENTITY = "补签批次"
    OPERATION_TERM = "登记批次"
    ACTION_HOLD = None
    LIST_FIELDS = ["批次号", "演练名称", "资格项目", "教官", "复核员", "补签队员", "备注说明"]
    REQUIRED_FIELDS = ["演练名称", "资格项目", "教官", "复核员", "补签队员"]
    STATUS_ORDER = ["办理中", "部分完成", "已完成", "已关闭"]
    ACTION_RULES: dict[str, str] = {}
    NEGATIVE_ACTIONS: list[str] = []

    def create_entry(self, values: dict[str, Any]):
        """登记批量补签：逐人校验成绩档案，全部通过才开批次。"""
        with store.edit_many([REISSUE_MODULE, CERT_MODULE, "training_exercise"]):
            return self._create_batch(values)

    def _create_batch(self, values: dict[str, Any]):
        missing = [f for f in self.REQUIRED_FIELDS if not str(values.get(f) or "").strip()]
        if missing:
            return None, missing
        exercise = str(values["演练名称"]).strip()
        qual = str(values["资格项目"]).strip()
        members = split_members(str(values["补签队员"]))
        if not members:
            return None, ["补签队员"]
        exercises = store.rows("training_exercise")
        if not any(row.get("演练名称") == exercise for row in exercises):
            return None, [f"演练「{exercise}」不存在，补签只适用于已登记的指定演练"]
        certs = store.rows(CERT_MODULE)
        no_record = [m for m in members if not has_record(certs, m, exercise, qual)]
        if no_record:
            return None, [
                f"队员{'、'.join(no_record)}没有「{exercise}」{qual}的成绩档案，"
                "补签只适用于参加该项目的队员"
            ]
        batches = store.rows(REISSUE_MODULE)
        batch_no = next_cert_no(batches, "BATCH", field="批次号")
        entry: dict[str, Any] = {
            "id": max((int(b.get("id", 0)) for b in batches), default=0) + 1,
            "status": "办理中",
            "pending": True,
            "abnormal": False,
            "批次号": batch_no,
            "演练名称": exercise,
            "资格项目": qual,
            "教官": str(values["教官"]).strip(),
            "复核员": str(values["复核员"]).strip(),
            "补签队员": "、".join(members),
            "备注说明": str(values.get("备注说明") or "").strip(),
            "items": [],
            "_cross_refs": {},
        }
        for member in members:
            current = find_current_cert(certs, member, exercise, qual)
            entry["items"].append({
                "队员": member,
                "状态": ITEM_PENDING,
                "旧证明号": (current or {}).get("证明号", "-"),
                "新证明号": "-",
            })
        audit(entry, entry["教官"], "登记批次", f"批次{batch_no}，补签{len(members)}人")
        batches.append(entry)
        return entry, []

    def _item(self, batch: dict[str, Any], member: str) -> dict[str, Any] | None:
        return next((it for it in batch.get("items", []) if it.get("队员") == member), None)

    def prepare_item(self, batch_id: int, member: str, operator: str):
        """条目准备：改判在途不阻塞准备，批次内其余人员照常办理。"""
        with store.edit(REISSUE_MODULE):
            batch = store.find(REISSUE_MODULE, batch_id)
            if batch is None:
                return None, f"补签批次 {batch_id} 不存在"
            if batch.get("status") not in ("办理中", "部分完成"):
                return None, f"批次{batch.get('批次号')}已{batch.get('status')}，不能再办理"
            item = self._item(batch, member)
            if item is None:
                return None, f"{member}不在批次{batch.get('批次号')}的补签名单内"
            if item["状态"] != ITEM_PENDING:
                return None, f"{member}的补签条目已{item['状态']}"
            item["状态"] = ITEM_PREPARED
            audit(batch, operator, "条目准备", f"{member}补签材料已备妥")
            return batch, f"{member}补签准备完成"

    def issue_item(self, batch_id: int, member: str, operator: str):
        """签发补签：在途改判挂起本条目；其余人员照常签发。"""
        with store.edit_many([REISSUE_MODULE, CERT_MODULE, CORRECTION_MODULE]):
            batch = store.find(REISSUE_MODULE, batch_id)
            if batch is None:
                return None, f"补签批次 {batch_id} 不存在"
            if batch.get("status") not in ("办理中", "部分完成"):
                return None, f"批次{batch.get('批次号')}已{batch.get('status')}，不能再办理"
            item = self._item(batch, member)
            if item is None:
                return None, f"{member}不在批次{batch.get('批次号')}的补签名单内"
            if item["状态"] == ITEM_ISSUED:
                return None, f"{member}的补签已签发（{item.get('新证明号')}），同一资格不得重复签发"
            if item["状态"] != ITEM_PREPARED:
                return None, f"{member}的补签条目尚未准备，先完成补签准备"
            exercise, qual = batch["演练名称"], batch["资格项目"]
            corrections = store.rows(CORRECTION_MODULE)
            pending = open_correction_for(corrections, member, exercise, qual)
            if pending is not None:
                return None, (
                    f"{member}存在{pending.get('status')}的成绩改判（{pending.get('改判单号')}），"
                    "教官签最终结果前本条目挂起，批次内其余人员可继续办理"
                )
            certs = store.rows(CERT_MODULE)
            current = find_current_cert(certs, member, exercise, qual)
            if current is None:
                return None, (
                    f"{member}当前无有效成绩档案（原证明可能已改判作废），"
                    "补签只补发有效成绩的证明，无法签发"
                )
            grade = current.get("成绩", "合格")
            cert, message = issue_cert(
                certs,
                member=member,
                exercise=exercise,
                qual=qual,
                grade=grade,
                source="补签",
                operator=operator,
                note=f"批次{batch.get('批次号')}补签签发，成绩沿用档案「{grade}」",
                prefix="REI",
            )
            if cert is None:
                return None, message
            item["状态"] = ITEM_ISSUED
            item["新证明号"] = cert["证明号"]
            audit(batch, operator, "签发补签", f"{member}新证明{cert['证明号']}")
            items = batch.get("items", [])
            batch["status"] = "已完成" if all(it["状态"] == ITEM_ISSUED for it in items) else "部分完成"
            batch["pending"] = batch["status"] != "已完成"
            return batch, f"{message}；批次{batch.get('批次号')}状态：{batch['status']}"

    def board(self) -> dict[str, Any]:
        """办理台全景：批次、证书、改判、排班一次取齐。"""
        return {
            "batches": store.rows(REISSUE_MODULE),
            "certs": store.rows(CERT_MODULE),
            "corrections": store.rows(CORRECTION_MODULE),
            "rosters": store.rows("volunteer_roster"),
            "exercises": [
                {"id": row.get("id"), "演练名称": row.get("演练名称"), "演练日期": row.get("演练日期")}
                for row in store.rows("training_exercise")
            ],
        }
