"""演练补签办理专用接口：批量补签、成绩改判、排班核验与证明追溯。

路由层只做参数解析与结果包装，业务判断全部在 app/services。
本路由须先于通用资源路由 /api/{module} 注册。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.schemas import ActionResult, EntryPayload
from app.services import service_for
from app.services.exercise_cert import ExerciseCertService
from app.services.exercise_reissue import ExerciseReissueService
from app.services.grade_correction import GradeCorrectionService
from app.services.volunteer_roster import VolunteerRosterService

router = APIRouter(prefix="/api/reissue", tags=["演练补签办理"])


def _service(key: str, cls: type):
    service = service_for(key)
    assert isinstance(service, cls)
    return service


class MemberPayload(BaseModel):
    member: str
    operator: str = "教官"


class DecisionPayload(BaseModel):
    decision: str
    operator: str


class RosterPayload(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)


@router.get("/board")
def reissue_board() -> dict[str, Any]:
    """办理台全景：批次、证明、改判单、排班一次取齐。"""
    return _service("exercise_reissue", ExerciseReissueService).board()


@router.post("/batches", response_model=ActionResult)
def create_batch(payload: EntryPayload) -> ActionResult:
    """登记批量补签批次（含补签队员名单）。"""
    service = _service("exercise_reissue", ExerciseReissueService)
    entry, errors = service.create_entry(payload.values)
    if errors:
        return ActionResult(ok=False, message="；".join(errors))
    return ActionResult(ok=True, message=f"补签批次{entry['批次号']}已登记，共{len(entry['items'])}人", entry=entry)


@router.post("/batches/{batch_id}/prepare", response_model=ActionResult)
def prepare_item(batch_id: int, payload: MemberPayload) -> ActionResult:
    """批次内某队员的补签准备；改判在途不阻塞其余人员准备。"""
    service = _service("exercise_reissue", ExerciseReissueService)
    batch, message = service.prepare_item(batch_id, payload.member.strip(), payload.operator.strip())
    return ActionResult(ok=batch is not None, message=message, entry=batch)


@router.post("/batches/{batch_id}/issue", response_model=ActionResult)
def issue_item(batch_id: int, payload: MemberPayload) -> ActionResult:
    """签发某队员的补签证明；在途改判挂起本条目，其余人员照常。"""
    service = _service("exercise_reissue", ExerciseReissueService)
    batch, message = service.issue_item(batch_id, payload.member.strip(), payload.operator.strip())
    return ActionResult(ok=batch is not None, message=message, entry=batch)


@router.post("/corrections", response_model=ActionResult)
def file_correction(payload: EntryPayload) -> ActionResult:
    """教官发起成绩改判，原证转改判待确认（生效成绩不变）。"""
    service = _service("grade_correction", GradeCorrectionService)
    entry, errors = service.create_entry(payload.values)
    if errors:
        return ActionResult(ok=False, message="；".join(errors))
    return ActionResult(ok=True, message=f"改判单{entry['改判单号']}已登记，待复核确认", entry=entry)


@router.post("/corrections/{correction_id}/review", response_model=ActionResult)
def review_correction(correction_id: int, payload: DecisionPayload) -> ActionResult:
    """复核员确认或暂扣确认响应。"""
    service = _service("grade_correction", GradeCorrectionService)
    entry, message = service.review(correction_id, payload.decision.strip(), payload.operator.strip())
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/corrections/{correction_id}/finalize", response_model=ActionResult)
def finalize_correction(correction_id: int, payload: DecisionPayload) -> ActionResult:
    """教官签最终结果：签发生效或驳回。"""
    service = _service("grade_correction", GradeCorrectionService)
    entry, message = service.finalize(correction_id, payload.decision.strip(), payload.operator.strip())
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.get("/verify")
def verify_cert(cert_no: str = Query(...), member: str = Query(...)) -> dict[str, Any]:
    """排班席核验：该证明号当前能否用于此队员的新班次。"""
    return _service("volunteer_roster", VolunteerRosterService).verify(cert_no, member)


@router.post("/rosters", response_model=ActionResult)
def register_roster(payload: RosterPayload) -> ActionResult:
    """登记志愿值班排班：先核验证明号，通过才落已核验。"""
    service = _service("volunteer_roster", VolunteerRosterService)
    entry, errors = service.create_entry(payload.values)
    if errors:
        return ActionResult(ok=False, message="；".join(errors))
    return ActionResult(ok=True, message=f"班次{entry['班次编号']}已核验通过：{entry['队员']}凭{entry['证明号']}排班", entry=entry)


@router.get("/certs/{cert_no}/trace")
def trace_cert(cert_no: str) -> dict[str, Any]:
    """按证明号追溯：证书、使用班次、改判记录与仍有效的新证。"""
    trace = _service("exercise_cert", ExerciseCertService).trace(cert_no)
    if trace is None:
        raise HTTPException(status_code=404, detail=f"证明号{cert_no}不存在")
    return trace
