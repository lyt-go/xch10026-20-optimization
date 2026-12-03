"""观测编录工作流接口。

所有路径以 ``/api/obs`` 开头；本路由必须先于通用资源路由注册，
否则 ``/api/obs/<x>/<y>`` 会被 ``/api/{module}/{entry_id}`` 抢先匹配。

业务阻断（如封孔核验不通过、提交存在须复核冲突）沿用本系统约定：
HTTP 200 + 响应体 ``ok=false`` / ``review_required=true`` 并附带结构化
原因与补办指引；只有入参错误/对象不存在返回 4xx。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Query
from fastapi.responses import JSONResponse

from app.obsflow.service import ObsFlowError, obs_flow

router = APIRouter(prefix="/api/obs", tags=["观测编录工作流"])


def _error(exc: ObsFlowError) -> JSONResponse:
    body: dict[str, Any] = {
        "ok": False,
        "code": exc.code,
        "message": exc.message,
    }
    body.update(exc.details)
    return JSONResponse(status_code=exc.status_code, content=body)


@router.get("/context")
def obs_context() -> dict[str, Any]:
    """演练坐标：K12/G7、K13 跨孔诱饵、K11 历史回执与各孔状态。"""
    return obs_flow.context()


@router.post("/reset")
def obs_reset() -> dict[str, Any]:
    """把场景还原到初始状态（供重复演练/自动化测试使用）。"""
    return obs_flow.reset()


@router.get("/events")
def obs_events(limit: int = Query(default=50, ge=1, le=200)) -> dict[str, Any]:
    from app.obsflow.flow_store import flow_store

    return {"ok": True, "items": flow_store.list_events(limit)}


# ---- 筛选与分页 -----------------------------------------------------------

@router.get("/observations")
def list_observations(
    borehole: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=5, ge=1, le=100),
    selected: str | None = Query(default=None),
) -> dict[str, Any]:
    """按一口钻孔 + 观测日期范围稳定分页；返回每条凭据的当前有效性/退出原因。"""
    try:
        selected_list = [c for c in (selected or "").split(",") if c.strip()]
        return obs_flow.list_observations(
            borehole=borehole, date_from=date_from, date_to=date_to,
            page=page, size=size, selected=selected_list,
        )
    except ObsFlowError as exc:
        return _error(exc)  # type: ignore[return-value]


@router.post("/selection/inspect")
def inspect_selection(payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    """工长核对跨页选择：当前仍有效的凭据与每项退出的具体原因。"""
    try:
        return obs_flow.inspect_selection(
            borehole=payload.get("borehole"),
            date_from=payload.get("date_from"),
            date_to=payload.get("date_to"),
            credentials=payload.get("credentials") or [],
        )
    except ObsFlowError as exc:
        return _error(exc)  # type: ignore[return-value]


# ---- 编录单与回执 ---------------------------------------------------------

@router.get("/compilations")
def list_compilations(borehole: str | None = Query(default=None)) -> dict[str, Any]:
    return obs_flow.list_compilations(borehole)


@router.post("/compilations")
def create_compilation(payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    """创建编录单并登记所选的具体观测凭据（凭据级身份，不做行级模糊匹配）。"""
    try:
        return obs_flow.create_compilation(payload)
    except ObsFlowError as exc:
        return _error(exc)  # type: ignore[return-value]


@router.get("/compilations/{comp_no}")
def get_compilation(comp_no: str) -> dict[str, Any]:
    try:
        return {"ok": True, "comp": obs_flow.comp_detail(comp_no)}
    except ObsFlowError as exc:
        return _error(exc)  # type: ignore[return-value]


@router.post("/compilations/{comp_no}/adopt")
def adopt_credentials(
    comp_no: str, payload: dict[str, Any] = Body(default_factory=dict)
) -> dict[str, Any]:
    """编录员点“采用”：把具体凭据登记进本次编录（重复凭据幂等跳过）。"""
    try:
        return obs_flow.adopt_credentials(
            comp_no,
            payload.get("credentials") or [],
            actor=payload.get("actor"),
        )
    except ObsFlowError as exc:
        return _error(exc)  # type: ignore[return-value]


@router.post("/compilations/{comp_no}/submit")
def submit_compilation(
    comp_no: str, payload: dict[str, Any] = Body(default_factory=dict)
) -> dict[str, Any]:
    """提交编录并产生观测选择回执；状态冲突时返回须复核清单。"""
    try:
        return obs_flow.submit_compilation(
            comp_no,
            credentials=payload.get("credentials"),
            actor=payload.get("actor"),
            reconfirm=bool(payload.get("reconfirm", False)),
        )
    except ObsFlowError as exc:
        return _error(exc)  # type: ignore[return-value]


@router.post("/compilations/{comp_no}/reconfirm")
def reconfirm_compilation(
    comp_no: str, payload: dict[str, Any] = Body(default_factory=dict)
) -> dict[str, Any]:
    """收到须复核结果后，保留其他已选、调整冲突凭据并重新确认出回执。"""
    try:
        return obs_flow.submit_compilation(
            comp_no,
            credentials=payload.get("credentials"),
            actor=payload.get("actor"),
            reconfirm=True,
        )
    except ObsFlowError as exc:
        return _error(exc)  # type: ignore[return-value]


@router.get("/receipts")
def list_receipts(
    borehole: str | None = Query(default=None),
    kind: str | None = Query(default=None),
) -> dict[str, Any]:
    """回执清单：观测选择回执与封孔回执（历史编录可按回执核对）。"""
    return obs_flow.list_receipts(borehole=borehole, kind=kind)


@router.get("/receipts/{receipt_no}")
def get_receipt(receipt_no: str) -> dict[str, Any]:
    """按原回执核对观测日期及采用的实际结果（不可变快照）。"""
    try:
        return obs_flow.get_receipt(receipt_no)
    except ObsFlowError as exc:
        return _error(exc)  # type: ignore[return-value]


# ---- 复测凭据流转 ---------------------------------------------------------

@router.get("/rechecks")
def list_rechecks(borehole: str | None = Query(default=None)) -> dict[str, Any]:
    return obs_flow.list_rechecks(borehole)


@router.post("/rechecks")
def create_recheck(payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    """另一人执行复测并确认：生成独立复测凭据（如 G7-R），旧凭据退出。"""
    try:
        return obs_flow.create_recheck(payload)
    except ObsFlowError as exc:
        return _error(exc)  # type: ignore[return-value]


@router.post("/rechecks/{rc_no}/approve")
def approve_recheck(
    rc_no: str, payload: dict[str, Any] = Body(default_factory=dict)
) -> dict[str, Any]:
    """现场复测负责人核准（仅核准，尚未交回）。"""
    try:
        return obs_flow.approve_recheck(rc_no, payload)
    except ObsFlowError as exc:
        return _error(exc)  # type: ignore[return-value]


@router.post("/rechecks/{rc_no}/return")
def return_recheck(
    rc_no: str, payload: dict[str, Any] = Body(default_factory=dict)
) -> dict[str, Any]:
    """把复测凭据正式交回原编录。"""
    try:
        return obs_flow.return_recheck(rc_no, payload)
    except ObsFlowError as exc:
        return _error(exc)  # type: ignore[return-value]


@router.post("/rechecks/{rc_no}/delivery")
def delivery_recheck(
    rc_no: str, payload: dict[str, Any] = Body(default_factory=dict)
) -> dict[str, Any]:
    """封孔端送达确认：delivered=true 签收接件；false 记录确认没送达。"""
    try:
        return obs_flow.record_delivery(rc_no, payload)
    except ObsFlowError as exc:
        return _error(exc)  # type: ignore[return-value]


# ---- 封孔入口 -------------------------------------------------------------

@router.get("/sealing/{borehole}/precheck")
def sealing_precheck(borehole: str) -> dict[str, Any]:
    """封孔前核验：指出异常关注项、复测阶段缺口与编录采用情况，并给补办指引。"""
    try:
        return obs_flow.sealing_precheck(borehole)
    except ObsFlowError as exc:
        return _error(exc)  # type: ignore[return-value]


@router.post("/sealing/{borehole}/execute")
def sealing_execute(
    borehole: str, payload: dict[str, Any] = Body(default_factory=dict)
) -> dict[str, Any]:
    """执行封孔：核验通过才完成，封孔回执关联当次实际观测回执。"""
    try:
        return obs_flow.execute_sealing(borehole, actor=payload.get("actor"))
    except ObsFlowError as exc:
        return _error(exc)  # type: ignore[return-value]
