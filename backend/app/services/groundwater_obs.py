"""水文观测领域服务。

稳定性约定：
  * 观测以钻孔为前提，异常水位联动标记钻孔异常；
  * 跨模块写操作一律在本模块事务**提交之后**执行，避免在
    ``Store.edit`` 事务内再开同一 SQLite 库的写事务导致 locked；
  * 对带具体凭据编号（如 K12 的 G7）的场景记录执行通用「复测水位」动作时，
    桥接到观测编录工作流：生成独立复测凭据（G7-R）、旧凭据退出，
    保证“选中 G7 旧凭据不会自动取得复测版”。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store
from app.obsflow.service import ObsFlowError, obs_flow


class GroundwaterObsService(BaseModuleService):
    MODULE = "groundwater_obs"
    ENTITY = "水文记录"
    OPERATION_TERM = "确认记录"
    ACTION_HOLD = None
    LIST_FIELDS = ["钻孔编号", "初见水位", "稳定水位", "观测日期", "水温数据", "观测人", "水位状态", "备注说明", "凭据编号"]
    REQUIRED_FIELDS = ["钻孔编号", "初见水位", "稳定水位"]
    STATUS_ORDER = ["待观测", "已观测", "已确认", "异常水位"]
    ACTION_RULES = {"确认记录": "已观测", "复测水位": "已确认", "标记异常": "异常水位"}
    NEGATIVE_ACTIONS = ["标记异常"]

    def _check_cross_constraint(
        self, entry: dict[str, Any], action: str, target: str
    ) -> str | None:
        """确认记录前钻孔须已钻进。"""
        if action == "确认记录":
            bh_id = entry.get("钻孔编号", "")
            bh_rows = store.rows("borehole_record")
            bh = next((r for r in bh_rows if r.get("钻孔编号") == bh_id), None)
            if not bh:
                return f"cross_constraint_groundwater_{bh_id}_borehole_not_found"
            if bh.get("status") == "待开孔":
                return f"cross_constraint_groundwater_{bh_id}_borehole_not_started"
        return None

    def _propagate_status_change(
        self, entry: dict[str, Any], action: str, target: str
    ) -> None:
        """跨模块副作用延后到 run_action 事务提交后执行（见下）。"""
        return None

    def run_action(
        self,
        entry_id: int,
        action: str,
        payload: Any = None,
    ) -> tuple[dict[str, Any] | None, str]:
        with store.edit(self.MODULE):
            entry, message = self._run_action(entry_id, action)

        if entry is None:
            return entry, message

        # 事务已提交：再做钻孔异常联动（独立事务，不会互锁）。
        if action == "标记异常":
            self._mark_borehole_abnormal(str(entry.get("钻孔编号") or ""))
            refreshed = store.find(self.MODULE, entry_id)
            return refreshed or entry, f"水文记录已{action}，已联动标记钻孔异常"

        # 通用「复测水位」动作桥接到凭据级复测工作流。
        if action == "复测水位":
            credential = entry.get("凭据编号")
            if credential:
                remark = getattr(payload, "remark", None) if payload is not None else None
                try:
                    result = obs_flow.create_recheck({
                        "source_credential": str(credential),
                        "executor": remark or "复测执行人（水文观测动作）",
                    })
                except ObsFlowError as exc:
                    return entry, exc.message
                rc = result.get("recheck") or {}
                refreshed = store.find(self.MODULE, entry_id) or entry
                if result.get("created"):
                    message = (
                        f"复测已执行并确认：生成复测凭据 {rc.get('credential')}"
                        f"（复测单 {rc.get('rc_no')}），旧凭据 {credential} 已退出；"
                        f"编录不会自动采用复测版，须在本次编录中明确改采 "
                        f"{rc.get('credential')} 后重新确认")
                else:
                    message = (f"凭据 {credential} 的复测单 {rc.get('rc_no')} 已存在，"
                               f"当前阶段：{rc.get('status')}")
                return refreshed, message

        return entry, message

    def _mark_borehole_abnormal(self, bh_id: str) -> None:
        if not bh_id:
            return
        with store.edit("borehole_record"):
            for bh in store.rows("borehole_record"):
                if bh.get("钻孔编号") == bh_id:
                    bh["abnormal"] = True
                    break

    def get_water_level_report(self, borehole_id: str) -> dict[str, Any]:
        """获取钻孔水位报告。"""
        rows = store.rows(self.MODULE)
        gw = next((r for r in rows if r.get("钻孔编号") == borehole_id), None)
        if not gw:
            return {"borehole_id": borehole_id, "error": "无水文观测记录"}
        return {
            "borehole_id": borehole_id,
            "initial_water_level": gw.get("初见水位", ""),
            "stable_water_level": gw.get("稳定水位", ""),
            "water_temp": gw.get("水温数据", ""),
            "water_state": gw.get("水位状态", ""),
            "status": gw.get("status", ""),
            "observer": gw.get("观测人", ""),
        }
