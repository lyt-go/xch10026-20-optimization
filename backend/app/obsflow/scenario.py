"""演练场景数据：K12 孔两页观测 + 异常凭据 G7 + 复测凭据 G7-R，

另备：
  * K13 孔同期数据与已完成的复测/交回/送达/封孔链路 —— 跨孔诱饵，
    验证“另一个孔的复测不能补上 K12 的封孔”；
  * K11 孔已确认历史编录与原回执 —— 验证可按原回执核对观测日期与实际采用结果。

所有场景行带 ``scenario='obs_k12'`` 标记，``reset_scenario`` 可整体还原。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.store import store
from app.obsflow.flow_store import flow_store

SCENARIO_TAG = "obs_k12"
TARGET_BOREHOLE = "K12"
TARGET_CREDENTIAL = "G7"
RECHECK_CREDENTIAL = "G7-R"
DECOY_BOREHOLE = "K13"
HISTORY_BOREHOLE = "K11"
HISTORY_RECEIPT_NO = "OBSRCP-K11-20261021-01"
DEFAULT_DATE_FROM = "2026-11-01"
DEFAULT_DATE_TO = "2026-11-30"
BUSINESS_DATE = "2026-12-02"


def _ts(value: str) -> str:
    return f"{value}T09:00:00"


# ---------------------------------------------------------------------------
# 主仓库模块行（project_register / borehole_record / groundwater_obs）
# ---------------------------------------------------------------------------

PROJECT_ROWS: list[dict[str, Any]] = [
    {
        "id": 101,
        "status": "勘察中",
        "pending": False,
        "abnormal": False,
        "项目编号": "PROJ-K12",
        "项目名称": "滨河新区综合勘察项目",
        "工程地点": "滨河新区 K12 地块",
        "勘察阶段": "详细勘察",
        "建设单位": "滨河新区建设指挥部",
        "项目负责人": "周工",
        "登记日期": "2026-11-01",
        "备注说明": "观测筛选、跨页选择、复测交回与封孔联动演练项目",
        "scenario": SCENARIO_TAG,
    }
]

BOREHOLE_ROWS: list[dict[str, Any]] = [
    {
        "id": 101,
        "status": "已终孔",
        "pending": False,
        "abnormal": True,
        "钻孔编号": "K12",
        "所属项目": "滨河新区综合勘察项目",
        "钻孔深度": "38.50 m",
        "孔口标高": "12.40 m",
        "地下水水位": "G7 异常偏高（稳定水位 3.15 m 埋深）",
        "钻探日期": "2026-11-03",
        "钻机型号": "XY-150",
        "备注说明": "K12 孔：G7 观测异常待复测；封孔入口；本次演练主角",
        "scenario": SCENARIO_TAG,
    },
    {
        "id": 102,
        "status": "已封孔",
        "pending": False,
        "abnormal": False,
        "钻孔编号": "K13",
        "所属项目": "滨河新区综合勘察项目",
        "钻孔深度": "32.00 m",
        "孔口标高": "10.80 m",
        "地下水水位": "7.85 m（K13-G2-R 复测确认）",
        "钻探日期": "2026-11-05",
        "钻机型号": "XY-100",
        "备注说明": "K13 孔：同期观测，其复测链路已完整闭环（跨孔诱饵）",
        "scenario": SCENARIO_TAG,
    },
    {
        "id": 103,
        "status": "已封孔",
        "pending": False,
        "abnormal": False,
        "钻孔编号": "K11",
        "所属项目": "滨河新区综合勘察项目",
        "钻孔深度": "41.20 m",
        "孔口标高": "13.10 m",
        "地下水水位": "5.20 m（历史编录已确认）",
        "钻探日期": "2026-10-02",
        "钻机型号": "XY-150",
        "备注说明": "K11 孔：历史编录与原回执核对样本",
        "scenario": SCENARIO_TAG,
    },
]

# K12 共 7 条观测，size=5 时正好两页：第 1 页 G1-G5，第 2 页 G6、G7。
# 按观测日期升序（与 id 升序一致）保证分页稳定。
K12_OBS_ROWS: list[dict[str, Any]] = [
    {
        "id": 201, "status": "已确认", "pending": False, "abnormal": False,
        "钻孔编号": "K12", "凭据编号": "G1", "凭据类型": "原始凭据",
        "凭据版本": 1, "rev": 1,
        "初见水位": "8.86 m", "稳定水位": "8.62 m", "观测日期": "2026-11-05",
        "水温数据": "15.2℃", "观测人": "王观测", "水位状态": "稳定",
        "备注说明": "K12 同期趋势基线", "scenario": SCENARIO_TAG,
    },
    {
        "id": 202, "status": "已确认", "pending": False, "abnormal": False,
        "钻孔编号": "K12", "凭据编号": "G2", "凭据类型": "原始凭据",
        "凭据版本": 1, "rev": 1,
        "初见水位": "8.80 m", "稳定水位": "8.58 m", "观测日期": "2026-11-08",
        "水温数据": "15.0℃", "观测人": "李观测", "水位状态": "稳定",
        "备注说明": "常规观测", "scenario": SCENARIO_TAG,
    },
    {
        "id": 203, "status": "已确认", "pending": False, "abnormal": False,
        "钻孔编号": "K12", "凭据编号": "G3", "凭据类型": "原始凭据",
        "凭据版本": 1, "rev": 1,
        "初见水位": "8.74 m", "稳定水位": "8.51 m", "观测日期": "2026-11-11",
        "水温数据": "14.8℃", "观测人": "王观测", "水位状态": "稳定",
        "备注说明": "常规观测", "scenario": SCENARIO_TAG,
    },
    {
        "id": 204, "status": "已确认", "pending": False, "abnormal": False,
        "钻孔编号": "K12", "凭据编号": "G4", "凭据类型": "原始凭据",
        "凭据版本": 1, "rev": 1,
        "初见水位": "8.68 m", "稳定水位": "8.46 m", "观测日期": "2026-11-14",
        "水温数据": "14.7℃", "观测人": "赵观测", "水位状态": "稳定",
        "备注说明": "常规观测", "scenario": SCENARIO_TAG,
    },
    {
        "id": 205, "status": "已观测", "pending": True, "abnormal": False,
        "钻孔编号": "K12", "凭据编号": "G5", "凭据类型": "原始凭据",
        "凭据版本": 1, "rev": 1,
        "初见水位": "8.60 m", "稳定水位": "8.40 m", "观测日期": "2026-11-17",
        "水温数据": "14.6℃", "观测人": "李观测", "水位状态": "稳定",
        "备注说明": "常规观测，待确认", "scenario": SCENARIO_TAG,
    },
    {
        "id": 206, "status": "已确认", "pending": False, "abnormal": False,
        "钻孔编号": "K12", "凭据编号": "G6", "凭据类型": "原始凭据",
        "凭据版本": 1, "rev": 1,
        "初见水位": "8.55 m", "稳定水位": "8.36 m", "观测日期": "2026-11-19",
        "水温数据": "14.5℃", "观测人": "王观测", "水位状态": "稳定",
        "备注说明": "异常前最后一次常规观测", "scenario": SCENARIO_TAG,
    },
    {
        "id": 207, "status": "异常水位", "pending": True, "abnormal": True,
        "钻孔编号": "K12", "凭据编号": "G7", "凭据类型": "原始凭据",
        "凭据版本": 1, "rev": 1,
        "初见水位": "4.20 m", "稳定水位": "3.15 m", "观测日期": "2026-11-20",
        "水温数据": "14.2℃", "观测人": "赵观测", "水位状态": "异常偏高",
        "备注说明": "G7：稳定水位埋深 3.15 m，较同期趋势（约 8.4 m）偏高约 5.2 m，"
        "标记异常并列入待复测；工长跨页选中的具体旧凭据。",
        "credential_state": "active",
        "scenario": SCENARIO_TAG,
    },
]

K13_OBS_ROWS: list[dict[str, Any]] = [
    {
        "id": 301, "status": "已确认", "pending": False, "abnormal": False,
        "钻孔编号": "K13", "凭据编号": "K13-G1", "凭据类型": "原始凭据",
        "凭据版本": 1, "rev": 1,
        "初见水位": "8.30 m", "稳定水位": "8.02 m", "观测日期": "2026-11-12",
        "水温数据": "15.1℃", "观测人": "孙观测", "水位状态": "稳定",
        "备注说明": "K13 同期常规观测", "scenario": SCENARIO_TAG,
    },
    {
        "id": 302, "status": "已复测", "pending": False, "abnormal": True,
        "钻孔编号": "K13", "凭据编号": "K13-G2", "凭据类型": "原始凭据",
        "凭据版本": 1, "rev": 2,
        "初见水位": "4.60 m", "稳定水位": "2.90 m", "观测日期": "2026-11-15",
        "水温数据": "14.9℃", "观测人": "孙观测", "水位状态": "异常偏高",
        "备注说明": "K13 旧异常凭据，已被 K13-G2-R 替代并完成全链路",
        "credential_state": "superseded",
        "superseded_by": "K13-G2-R",
        "scenario": SCENARIO_TAG,
    },
    {
        "id": 303, "status": "已确认", "pending": False, "abnormal": False,
        "钻孔编号": "K13", "凭据编号": "K13-G2-R", "凭据类型": "复测凭据",
        "凭据版本": 1, "rev": 1,
        "关联原凭据": "K13-G2", "复测单号": "RC-K13-G2",
        "复测日期": "2026-11-16",
        "初见水位": "8.10 m", "稳定水位": "7.85 m", "观测日期": "2026-11-16",
        "水温数据": "14.8℃", "观测人": "复测员吴", "水位状态": "稳定",
        "备注说明": "K13 复测确认凭据：洗管后复测水位回到趋势区间，已核准、交回、送达并 adopted",
        "scenario": SCENARIO_TAG,
    },
]

K11_OBS_ROWS: list[dict[str, Any]] = [
    {
        "id": 401, "status": "已确认", "pending": False, "abnormal": False,
        "钻孔编号": "K11", "凭据编号": "G01", "凭据类型": "原始凭据",
        "凭据版本": 1, "rev": 1,
        "初见水位": "5.40 m", "稳定水位": "5.12 m", "观测日期": "2026-10-08",
        "水温数据": "16.0℃", "观测人": "陈观测", "水位状态": "稳定",
        "备注说明": "K11 历史编录采用凭据", "scenario": SCENARIO_TAG,
    },
    {
        "id": 402, "status": "已确认", "pending": False, "abnormal": False,
        "钻孔编号": "K11", "凭据编号": "G02", "凭据类型": "原始凭据",
        "凭据版本": 1, "rev": 1,
        "初见水位": "5.32 m", "稳定水位": "5.20 m", "观测日期": "2026-10-10",
        "水温数据": "15.9℃", "观测人": "陈观测", "水位状态": "稳定",
        "备注说明": "K11 历史编录采用凭据", "scenario": SCENARIO_TAG,
    },
]

OBS_ROWS: list[dict[str, Any]] = K12_OBS_ROWS + K13_OBS_ROWS + K11_OBS_ROWS

CANONICAL_BY_MODULE: dict[str, list[dict[str, Any]]] = {
    "project_register": PROJECT_ROWS,
    "borehole_record": BOREHOLE_ROWS,
    "groundwater_obs": OBS_ROWS,
}

SCENARIO_IDS: dict[str, set[int]] = {
    module: {row["id"] for row in rows}
    for module, rows in CANONICAL_BY_MODULE.items()
}


# ---------------------------------------------------------------------------
# 工作流历史工件（K11 历史回执、K13 完整闭环诱饵）
# ---------------------------------------------------------------------------

def _receipt_item(row: dict[str, Any], adopted_by: str, adopted_at: str) -> dict[str, Any]:
    return {
        "credential": row["凭据编号"],
        "obs_id": row["id"],
        "borehole": row["钻孔编号"],
        "credential_kind": row.get("凭据类型", "原始凭据"),
        "credential_version": row.get("凭据版本", 1),
        "obs_date": row.get("观测日期"),
        "recheck_date": row.get("复测日期"),
        "initial_water": row.get("初见水位"),
        "stable_water": row.get("稳定水位"),
        "water_temp": row.get("水温数据"),
        "observer": row.get("观测人"),
        "water_state": row.get("水位状态"),
        "result_snapshot": {
            "初见水位": row.get("初见水位"),
            "稳定水位": row.get("稳定水位"),
            "水温数据": row.get("水温数据"),
            "水位状态": row.get("水位状态"),
        },
        "adopted_by": adopted_by,
        "adopted_at": adopted_at,
    }


def seed_flow_artifacts() -> None:
    """写入 K11 历史编录/回执/封孔回执与 K13 完整复测闭环（幂等）。"""
    if flow_store.get_receipt(HISTORY_RECEIPT_NO) is None:
        k11_items = [
            _receipt_item(K11_OBS_ROWS[0], "编录员陈编录", _ts("2026-10-21")),
            _receipt_item(K11_OBS_ROWS[1], "编录员陈编录", _ts("2026-10-21")),
        ]
        k11_comp = {
            "comp_no": "BL-K11-20261021-01",
            "borehole": "K11",
            "date_from": "2026-10-01",
            "date_to": "2026-10-31",
            "actor": "编录员陈编录",
            "actor_role": "编录员",
            "status": "已确认",
            "adopted": k11_items,
            "history": [
                {"at": _ts("2026-10-21"), "action": "submit",
                 "receipt_no": HISTORY_RECEIPT_NO,
                 "credentials": ["G01", "G02"], "conflicts": 0}
            ],
            "latest_receipt_no": HISTORY_RECEIPT_NO,
            "confirmed_receipt_no": HISTORY_RECEIPT_NO,
            "created_at": _ts("2026-10-21"),
            "updated_at": _ts("2026-10-21"),
        }
        flow_store.upsert_compilation(k11_comp)
        flow_store.insert_receipt({
            "receipt_no": HISTORY_RECEIPT_NO,
            "kind": "selection",
            "comp_no": k11_comp["comp_no"],
            "borehole": "K11",
            "version": 1,
            "state": "已确认",
            "actor": "编录员陈编录",
            "created_at": _ts("2026-10-21"),
            "date_from": "2026-10-01",
            "date_to": "2026-10-31",
            "items": k11_items,
            "conflicts": [],
            "message": "历史编录观测选择回执（已确认）",
        })
        flow_store.insert_receipt({
            "receipt_no": "SEAL-K11-20261022-01",
            "kind": "sealing",
            "state": "已完成封孔",
            "borehole": "K11",
            "comp_no": k11_comp["comp_no"],
            "obs_receipt_no": HISTORY_RECEIPT_NO,
            "actor": "封孔班组周班长",
            "created_at": _ts("2026-10-22T10:00:00"),
            "observations": k11_items,
            "linked_credentials": ["G01", "G02"],
            "message": "K11 封孔回执关联历史编录实际采用观测",
        })
        flow_store.add_event("seed_history", HISTORY_RECEIPT_NO, "system",
                             "K11 历史编录与原回执已就绪")

    k13_receipt_no = "OBSRCP-K13-20261121-01"
    if flow_store.get_receipt(k13_receipt_no) is None:
        k13_items = [
            _receipt_item(K13_OBS_ROWS[0], "编录员林编录", _ts("2026-11-21")),
            _receipt_item(K13_OBS_ROWS[2], "编录员林编录", _ts("2026-11-21")),
        ]
        k13_comp = {
            "comp_no": "BL-K13-20261121-01",
            "borehole": "K13",
            "date_from": "2026-11-01",
            "date_to": "2026-11-30",
            "actor": "编录员林编录",
            "actor_role": "编录员",
            "status": "已确认",
            "adopted": k13_items,
            "history": [
                {"at": _ts("2026-11-21"), "action": "submit",
                 "receipt_no": k13_receipt_no,
                 "credentials": ["K13-G1", "K13-G2-R"], "conflicts": 0}
            ],
            "latest_receipt_no": k13_receipt_no,
            "confirmed_receipt_no": k13_receipt_no,
            "created_at": _ts("2026-11-21"),
            "updated_at": _ts("2026-11-21"),
        }
        flow_store.upsert_compilation(k13_comp)
        flow_store.insert_receipt({
            "receipt_no": k13_receipt_no,
            "kind": "selection",
            "comp_no": k13_comp["comp_no"],
            "borehole": "K13",
            "version": 1,
            "state": "已确认",
            "actor": "编录员林编录",
            "created_at": _ts("2026-11-21"),
            "date_from": "2026-11-01",
            "date_to": "2026-11-30",
            "items": k13_items,
            "conflicts": [],
            "message": "K13 编录合法采用复测确认凭据 K13-G2-R",
        })
        flow_store.upsert_recheck({
            "rc_no": "RC-K13-G2",
            "borehole": "K13",
            "source_credential": "K13-G2",
            "source_obs_id": 302,
            "credential": "K13-G2-R",
            "result_row_id": 303,
            "executor": "复测员吴",
            "executor_role": "复测执行人",
            "result": {
                "初见水位": "8.10 m", "稳定水位": "7.85 m",
                "水温数据": "14.8℃", "水位状态": "稳定",
            },
            "status": "已送达",
            "approved_by": "现场复测负责人郑",
            "approved_at": _ts("2026-11-17"),
            "returned_by": "现场复测负责人郑",
            "returned_at": _ts("2026-11-19"),
            "return_note": "复测凭据正式交回 K13 原编录 BL-K13-20261121-01",
            "return_target_comp_no": "BL-K13-20261121-01",
            "delivery_state": "已送达",
            "delivery_attempts": [
                {"at": _ts("2026-11-20T09:00:00"), "actor": "封孔端接收人钱",
                 "delivered": True, "note": "封孔端签收 K13-G2-R 复测接件"}
            ],
            "created_at": _ts("2026-11-16"),
            "updated_at": _ts("2026-11-20T09:00:00"),
        })
        flow_store.insert_receipt({
            "receipt_no": "SEAL-K13-20261122-01",
            "kind": "sealing",
            "state": "已完成封孔",
            "borehole": "K13",
            "comp_no": k13_comp["comp_no"],
            "obs_receipt_no": k13_receipt_no,
            "actor": "封孔班组孙班长",
            "created_at": _ts("2026-11-22T14:00:00"),
            "observations": k13_items,
            "linked_credentials": ["K13-G1", "K13-G2-R"],
            "message": "K13 封孔完成，回执关联 K13 当次实际观测",
        })
        flow_store.add_event("seed_decoy", "RC-K13-G2", "system",
                             "K13 跨孔复测诱饵链路已就绪（不得用于 K12 封孔）")


def _upsert_module_rows(module: str, canonical: list[dict[str, Any]]) -> None:
    """在单个 Store 事务内按 id 补齐/更新场景行（不做跨模块嵌套写）。"""
    with store.edit(module):
        rows = store.rows(module)
        by_id = {row.get("id"): row for row in rows}
        for row in canonical:
            existing = by_id.get(row["id"])
            if existing is None:
                rows.append(dict(row))
            else:
                existing.update(row)


def ensure_scenario() -> None:
    """启动时幂等确保场景数据存在（不覆盖运行期产生的新行之外的状态）。"""
    for module, canonical in CANONICAL_BY_MODULE.items():
        _upsert_module_rows(module, canonical)
    seed_flow_artifacts()


def reset_scenario() -> dict[str, Any]:
    """把 K12/K13/K11 场景整体还原到初始演练状态。"""
    # 1) 主仓库模块：删除所有带场景标记的行（含演练中新建的 G7-R 等），
    #    再写入规范种子。每个模块独立事务，避免嵌套锁。
    for module in CANONICAL_BY_MODULE:
        with store.edit(module):
            rows = store.rows(module)
            kept = [r for r in rows if r.get("scenario") != SCENARIO_TAG]
            rows[:] = kept
            for row in CANONICAL_BY_MODULE[module]:
                rows.append(dict(row))
    # 2) 工作流文档：清空后重新播种历史/诱饵工件，K12 保持空白演练起点。
    flow_store.clear_all()
    seed_flow_artifacts()
    flow_store.add_event("reset", "scenario", "system",
                         "观测编录演练场景已重置为初始状态")
    return {"ok": True, "business_date": BUSINESS_DATE}
