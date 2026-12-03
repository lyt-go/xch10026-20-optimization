"""钻孔记录领域服务。

跨模块约束：开孔须项目已立项，终孔前地层/土样/测试须完成；
执行封孔时，对接入观测编录工作流的钻孔（如 K12）额外核对
异常观测关注项、复测核准/交回/送达以及原编录是否合法采用本孔
已核复测凭据——与 ``/api/obs/sealing/{borehole}`` 同一套预检逻辑。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store
from app.obsflow.service import obs_flow


class BoreholeRecordService(BaseModuleService):
    MODULE = "borehole_record"
    ENTITY = "钻孔档案"
    OPERATION_TERM = "开始钻进"
    ACTION_HOLD = {
        "action": "确认终孔",
        "match_field": "钻孔编号",
        "source": "borehole_record",
        "source_status": "待开孔",
        "message": "钻孔尚未开始钻进，请先执行\"开始钻进\"",
    }
    LIST_FIELDS = ["钻孔编号", "所属项目", "钻孔深度", "孔口标高", "地下水水位", "钻探日期", "钻机型号", "备注说明"]
    REQUIRED_FIELDS = ["钻孔编号", "所属项目", "钻孔深度"]
    STATUS_ORDER = ["待开孔", "钻进中", "已终孔", "已封孔"]
    ACTION_RULES = {"开始钻进": "钻进中", "确认终孔": "已终孔", "执行封孔": "已封孔"}
    NEGATIVE_ACTIONS = []

    def _check_cross_constraint(
        self, entry: dict[str, Any], action: str, target: str
    ) -> str | None:
        """终孔前必须确保该钻孔的地层已完成划分、土样采集已完成、钻探日志已填写。"""
        bh_id = entry.get("钻孔编号", "")

        if action == "确认终孔":
            # 检查地层是否已划分
            stratum_rows = store.rows("stratum_layer")
            bh_strata = [r for r in stratum_rows if r.get("所属钻孔") == bh_id]
            if not bh_strata:
                return f"cross_constraint_borehole_{bh_id}_no_stratum"

            # 检查土样是否已取样
            soil_rows = store.rows("soil_sample")
            bh_soil = [r for r in soil_rows if r.get("取样钻孔") == bh_id]
            if not bh_soil:
                return f"cross_constraint_borehole_{bh_id}_no_soil_sample"

            # 检查钻探日志是否已填写
            log_rows = store.rows("drilling_log")
            bh_logs = [r for r in log_rows if r.get("钻孔编号") == bh_id]
            if not bh_logs:
                return f"cross_constraint_borehole_{bh_id}_no_drilling_log"
            return None

        if action == "执行封孔" and obs_flow.is_tracked_borehole(str(bh_id)):
            # 观测编录-复测-交回-采用-送达全链路核验（只读预检）。
            precheck = obs_flow.sealing_precheck(str(bh_id))
            if not precheck.get("can_seal"):
                blocker = precheck.get("primary_blocker") or {}
                guidance = "；".join(
                    f"{g.get('step')}.{g.get('action')}"
                    for g in precheck.get("guidance", [])[:4]
                )
                return (
                    f"sealing_blocked_{bh_id}_{blocker.get('code', 'check')}："
                    f"{precheck.get('message', '封孔核验未通过')}"
                    + (f"。补办指引：{guidance}" if guidance else "")
                )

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

        # 封孔事务提交后，为工作流钻孔补出封孔回执并关联当次观测回执。
        if action == "执行封孔" and obs_flow.is_tracked_borehole(
            str(entry.get("钻孔编号") or "")
        ):
            actor = None
            if payload is not None and getattr(payload, "remark", None):
                actor = str(payload.remark)
            result = obs_flow.execute_sealing(str(entry.get("钻孔编号") or ""), actor=actor)
            if not result.get("ok"):
                return None, result.get("message", "封孔核验未通过，请按指引补办")
            refreshed = store.find(self.MODULE, entry_id) or entry
            return refreshed, result.get("message", message)

        return entry, message

    def query_borehole_with_chain(self, borehole_id: str) -> dict[str, Any]:
        """查询钻孔的完整数据链路（地层+土样+试验+测试+观测+工作流回执）。"""
        bh = next(
            (r for r in store.rows(self.MODULE) if r.get("钻孔编号") == borehole_id), None
        )
        if not bh:
            return {"error": f"钻孔 {borehole_id} 不存在"}

        stratum_rows = store.rows("stratum_layer")
        strata = [r for r in stratum_rows if r.get("所属钻孔") == borehole_id]

        soil_rows = store.rows("soil_sample")
        soils = [r for r in soil_rows if r.get("取样钻孔") == borehole_id]

        in_situ_rows = store.rows("in_situ_test")
        tests = [r for r in in_situ_rows if r.get("测试钻孔") == borehole_id]

        log_rows = store.rows("drilling_log")
        logs = [r for r in log_rows if r.get("钻孔编号") == borehole_id]

        gw_rows = store.rows("groundwater_obs")
        gw = [r for r in gw_rows if r.get("钻孔编号") == borehole_id]

        rock_rows = store.rows("rock_sample")
        rocks = [r for r in rock_rows if r.get("取样钻孔") == borehole_id]

        # 观测编录工作流摘要：当前编录、最新回执实际采用项、封孔回执。
        workflow: dict[str, Any] | None = None
        if obs_flow.is_tracked_borehole(borehole_id):
            precheck = obs_flow.sealing_precheck(borehole_id)
            comp = obs_flow_flow_latest(borehole_id)
            seal = obs_flow_flow_seal(borehole_id)
            workflow = {
                "precheck": precheck,
                "current_compilation": comp,
                "sealing_receipt": seal,
            }

        return {
            "borehole": bh,
            "stratum_layers": strata,
            "soil_samples": soils,
            "in_situ_tests": tests,
            "drilling_logs": logs,
            "groundwater_obs": gw,
            "rock_samples": rocks,
            "obs_workflow": workflow,
            "total_children": len(strata) + len(soils) + len(tests) + len(logs) + len(gw) + len(rocks),
        }


def obs_flow_flow_latest(borehole_id: str) -> dict[str, Any] | None:
    from app.obsflow.flow_store import flow_store

    comp = flow_store.latest_compilation(borehole_id)
    if comp is None:
        return None
    latest = flow_store.get_receipt(comp["latest_receipt_no"]) if comp.get("latest_receipt_no") else None
    return {
        "comp_no": comp["comp_no"],
        "status": comp["status"],
        "actor": comp.get("actor"),
        "latest_receipt_no": comp.get("latest_receipt_no"),
        "confirmed_receipt_no": comp.get("confirmed_receipt_no"),
        "latest_receipt_state": latest["state"] if latest else None,
        "adopted_observations": latest["items"] if latest else comp.get("adopted", []),
    }


def obs_flow_flow_seal(borehole_id: str) -> dict[str, Any] | None:
    from app.obsflow.flow_store import flow_store

    return flow_store.latest_sealing_receipt(borehole_id)
