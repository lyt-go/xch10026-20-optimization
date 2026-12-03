"""观测编录工作流领域服务。

覆盖题目中的完整业务链路：

1. 按“一口钻孔 + 观测日期范围”稳定筛选/分页观测，跨页选择由前端持有
   具体凭据编号，提交时服务端按凭据逐一生效核验；
2. 编录单登记所选的**具体观测凭据**（G7 旧凭据与复测凭据 G7-R 是不同对象，
   选中旧凭据不会自动取得复测版），提交产生不可变的观测选择回执；
3. 复测凭据 lifecycle：执行确认 → 负责人核准 → 正式交回原编录 →
   封孔端送达确认（成功/失败）；
4. 封孔预检/执行：逐项核对异常关注项、复测核准/交回/送达、以及**原编录
   最新回执是否合法采用了本孔已核复测凭据**；跨孔复测不能替代；
5. 历史回执核对、选择有效性与退出原因、冲突后保留其他已选重新确认。
"""
from __future__ import annotations

import math
import re
from datetime import datetime
from typing import Any

from app.store import store
from app.obsflow.flow_store import flow_store
from app.obsflow import scenario as sc


class ObsFlowError(Exception):
    """业务/入参错误，路由层转成 HTTP 响应。"""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or {}


DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def today_str() -> str:
    return datetime.now().date().isoformat()


def _validate_date(value: str | None, field: str) -> str | None:
    if value is None or str(value).strip() == "":
        return None
    value = str(value).strip()
    if not DATE_RE.match(value):
        raise ObsFlowError("invalid_date", f"{field} 日期格式应为 YYYY-MM-DD：{value}", 400)
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError as exc:
        raise ObsFlowError("invalid_date", f"{field} 日期不存在：{value}", 400) from exc
    return value


# 复测流转阶段的稳定顺序，用于预检判断。
RC_STAGE_ORDER = ["已执行", "已核准", "已交回", "已送达"]


class ObsWorkflowService:
    # ------------------------------------------------------------------
    # 基础读取
    # ------------------------------------------------------------------

    def gw_rows(self) -> list[dict[str, Any]]:
        return store.rows("groundwater_obs")

    def bh_rows(self) -> list[dict[str, Any]]:
        return store.rows("borehole_record")

    def find_borehole(self, borehole: str) -> dict[str, Any] | None:
        code = str(borehole or "").strip()
        return next(
            (r for r in self.bh_rows() if str(r.get("钻孔编号", "")).strip() == code),
            None,
        )

    def find_obs(self, credential: str) -> dict[str, Any] | None:
        code = str(credential or "").strip()
        return next(
            (r for r in self.gw_rows() if str(r.get("凭据编号") or "").strip() == code),
            None,
        )

    def _scope_ok(
        self, row: dict[str, Any], date_from: str | None, date_to: str | None
    ) -> bool:
        """日期范围是否覆盖该凭据。

        复测凭据自身的观测日期可能是复测日；若它由范围内的原凭据复测而来，
        则视为同一观测事项的凭据链，仍在筛选范围内。
        """
        own = str(row.get("观测日期") or "")[:10]
        if self._date_in_range(own, date_from, date_to):
            return True
        if row.get("凭据类型") == "复测凭据" and row.get("关联原凭据"):
            src = self.find_obs(str(row["关联原凭据"]))
            if src is not None:
                src_date = str(src.get("观测日期") or "")[:10]
                if self._date_in_range(src_date, date_from, date_to):
                    return True
        return False

    @staticmethod
    def _date_in_range(d: str, date_from: str | None, date_to: str | None) -> bool:
        if not d:
            return False
        if date_from and d < date_from:
            return False
        if date_to and d > date_to:
            return False
        return True

    # ------------------------------------------------------------------
    # 上下文 / 场景
    # ------------------------------------------------------------------

    def context(self) -> dict[str, Any]:
        boreholes: list[dict[str, Any]] = []
        for bh in self.bh_rows():
            code = str(bh.get("钻孔编号") or "").strip()
            if not code:
                continue
            obs = [r for r in self.gw_rows()
                   if str(r.get("钻孔编号") or "").strip() == code
                   and r.get("凭据编号")]
            if not obs and not flow_store.list_compilations(code):
                continue
            comps = flow_store.list_compilations(code)
            seal = flow_store.latest_sealing_receipt(code)
            boreholes.append({
                "borehole": code,
                "name": str(bh.get("所属项目") or ""),
                "status": bh.get("status"),
                "depth": bh.get("钻孔深度"),
                "abnormal_flag": bool(bh.get("abnormal")),
                "obs_count": len(obs),
                "abnormal_count": sum(1 for r in obs if r.get("abnormal")),
                "credential_count": len({r.get("凭据编号") for r in obs if r.get("凭据编号")}),
                "has_compilation": bool(comps),
                "latest_comp_no": comps[0]["comp_no"] if comps else None,
                "sealed": str(bh.get("status")) == "已封孔" or seal is not None,
                "sealing_receipt_no": seal["receipt_no"] if seal else None,
            })
        return {
            "ok": True,
            "business_date": sc.BUSINESS_DATE,
            "default_filter": {
                "borehole": sc.TARGET_BOREHOLE,
                "date_from": sc.DEFAULT_DATE_FROM,
                "date_to": sc.DEFAULT_DATE_TO,
                "size": 5,
            },
            "scenario": {
                "target_borehole": sc.TARGET_BOREHOLE,
                "target_credential": sc.TARGET_CREDENTIAL,
                "recheck_credential": sc.RECHECK_CREDENTIAL,
                "decoy_borehole": sc.DECOY_BOREHOLE,
                "history_borehole": sc.HISTORY_BOREHOLE,
                "history_receipt_no": sc.HISTORY_RECEIPT_NO,
            },
            "roles": ["工长", "编录员", "复测执行人", "现场复测负责人", "封孔班组"],
            "boreholes": boreholes,
            "events": flow_store.list_events(20),
        }

    def reset(self) -> dict[str, Any]:
        result = sc.reset_scenario()
        return {"ok": True, "message": "演练场景已重置：K12 回到 G7 待复测的初始两页数据", **result}

    # ------------------------------------------------------------------
    # 稳定筛选 + 分页
    # ------------------------------------------------------------------

    def list_observations(
        self,
        *,
        borehole: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
        page: int = 1,
        size: int = 5,
        selected: list[str] | None = None,
    ) -> dict[str, Any]:
        borehole = str(borehole or "").strip() or None
        date_from = _validate_date(date_from, "观测日期起")
        date_to = _validate_date(date_to, "观测日期止")
        if date_from and date_to and date_from > date_to:
            raise ObsFlowError("invalid_date_range", "观测日期起不能晚于观测日期止", 400)
        page = max(1, int(page or 1))
        size = min(100, max(1, int(size or 5)))
        selected_set = {str(c) for c in (selected or []) if c}

        rows = list(self.gw_rows())
        if borehole:
            rows = [r for r in rows if str(r.get("钻孔编号") or "").strip() == borehole]
        if date_from or date_to:
            rows = [r for r in rows if self._scope_ok(r, date_from, date_to)]

        # 稳定排序：观测日期升序 + id 升序；分页期间数据变化也不会改变既有行序。
        rows.sort(key=lambda r: (
            str(r.get("观测日期") or ""), int(r.get("id") or 0)
        ))

        total = len(rows)
        page_count = max(1, math.ceil(total / size)) if total else 1
        start = (page - 1) * size
        page_rows = rows[start:start + size]
        items = [self.obs_view(r, selected_set) for r in page_rows]
        return {
            "ok": True,
            "items": items,
            "total": total,
            "page": page,
            "size": size,
            "page_count": page_count,
            "has_prev": page > 1,
            "has_next": page < page_count,
            "order_by": "观测日期升序、记录 id 升序（分页稳定）",
            "filters": {
                "borehole": borehole or "",
                "date_from": date_from or "",
                "date_to": date_to or "",
            },
        }

    def obs_view(
        self, row: dict[str, Any], selected_set: set[str] | None = None
    ) -> dict[str, Any]:
        code = str(row.get("凭据编号") or f"ROW-{row.get('id')}")
        validity = self.credential_validity(code, row=row)
        return {
            "id": row.get("id"),
            "credential": code,
            "credential_kind": row.get("凭据类型") or "原始凭据",
            "credential_version": row.get("凭据版本", 1),
            "rev": int(row.get("rev") or 1),
            "borehole": row.get("钻孔编号", ""),
            "obs_date": row.get("观测日期", ""),
            "recheck_date": row.get("复测日期", ""),
            "initial_water": row.get("初见水位", ""),
            "stable_water": row.get("稳定水位", ""),
            "water_temp": row.get("水温数据", ""),
            "observer": row.get("观测人", ""),
            "water_state": row.get("水位状态", ""),
            "remark": row.get("备注说明", ""),
            "status": row.get("status", ""),
            "abnormal": bool(row.get("abnormal")),
            "credential_state": row.get("credential_state")
            or ("superseded" if row.get("superseded_by") else "active"),
            "superseded_by": row.get("superseded_by") or "",
            "recheck_no": row.get("复测单号") or "",
            "linked_source": row.get("关联原凭据") or "",
            "valid": validity["valid"],
            "reason_code": validity["reason_code"],
            "exit_reason": validity["exit_reason"],
            "replacement": validity["replacement"],
            "selected": code in (selected_set or set()),
        }

    # ------------------------------------------------------------------
    # 选择有效性 / 退出原因
    # ------------------------------------------------------------------

    def credential_validity(
        self, credential: str, row: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        row = row or self.find_obs(credential)
        if row is None:
            return {
                "valid": False,
                "reason_code": "credential_not_found",
                "exit_reason": f"凭据 {credential} 不存在，可能已被清理或编号有误",
                "replacement": None,
            }
        replacement = row.get("superseded_by")
        state = row.get("credential_state")
        rc = flow_store.get_recheck_by_source(str(credential))
        if not replacement and rc is not None:
            replacement = rc["credential"]
        if state == "superseded" or replacement:
            stage = rc["status"] if rc else "已执行"
            reason = (
                f"原凭据 {credential} 已因复测退出：另一人执行复测并确认，"
                f"复测凭据 {replacement}（复测单 {rc['rc_no'] if rc else '-'}，"
                f"流转状态：{stage}）成为该观测事项的有效凭据；"
                f"选中 {credential} 的旧选择不会自动取得 {replacement}"
            )
            return {
                "valid": False,
                "reason_code": "superseded_by_recheck",
                "exit_reason": reason,
                "replacement": replacement,
                "recheck_no": rc["rc_no"] if rc else (row.get("复测单号") or None),
                "recheck_stage": stage,
            }
        return {"valid": True, "reason_code": None, "exit_reason": None,
                "replacement": None}

    def inspect_selection(
        self,
        *,
        borehole: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
        credentials: list[str] | None = None,
    ) -> dict[str, Any]:
        date_from = _validate_date(date_from, "观测日期起")
        date_to = _validate_date(date_to, "观测日期止")
        codes = [str(c).strip() for c in (credentials or []) if str(c).strip()]
        seen: set[str] = set()
        items: list[dict[str, Any]] = []
        valid_codes: list[str] = []
        exited: list[dict[str, Any]] = []
        duplicates: list[str] = []
        for code in codes:
            if code in seen:
                duplicates.append(code)
                continue
            seen.add(code)
            row = self.find_obs(code)
            entry: dict[str, Any] = {"credential": code}
            if row is None:
                entry.update({
                    "exists": False, "in_scope": False, "valid": False,
                    "reason_code": "credential_not_found",
                    "exit_reason": f"凭据 {code} 不存在", "replacement": None,
                })
            else:
                validity = self.credential_validity(code, row)
                bh_ok = (not borehole) or str(row.get("钻孔编号") or "").strip() == str(borehole).strip()
                scope_ok = self._scope_ok(row, date_from, date_to) if (date_from or date_to) else True
                entry.update({
                    "exists": True,
                    "borehole": row.get("钻孔编号"),
                    "obs_date": row.get("观测日期"),
                    "stable_water": row.get("稳定水位"),
                    "status": row.get("status"),
                    "abnormal": bool(row.get("abnormal")),
                    "in_scope": bh_ok and scope_ok,
                    "borehole_match": bh_ok,
                    "date_in_range": scope_ok,
                    **validity,
                })
                if validity["valid"] and bh_ok and scope_ok:
                    valid_codes.append(code)
                elif not validity["valid"]:
                    exited.append(entry)
            items.append(entry)
        return {
            "ok": True,
            "context": {"borehole": borehole or "", "date_from": date_from or "",
                        "date_to": date_to or ""},
            "requested": codes,
            "duplicates": duplicates,
            "valid_credentials": valid_codes,
            "exited": exited,
            "items": items,
            "all_valid": not exited and not duplicates
            and all(i.get("valid") and i.get("in_scope", True) for i in items),
            "message": self._inspect_message(valid_codes, exited, duplicates),
        }

    @staticmethod
    def _inspect_message(valid: list[str], exited: list[dict[str, Any]],
                          duplicates: list[str]) -> str:
        parts = [f"当前仍有效选择 {len(valid)} 项" + (f"：{'、'.join(valid)}" if valid else "")]
        if exited:
            parts.append(f"已退出 {len(exited)} 项：" + "；".join(
                f"{e['credential']}→{e.get('replacement') or '无替代'}（{e['reason_code']}）"
                for e in exited))
        if duplicates:
            parts.append(f"重复登记：{'、'.join(duplicates)}（同一观测只计一次）")
        return "；".join(parts)

    # ------------------------------------------------------------------
    # 编录单与观测选择回执
    # ------------------------------------------------------------------

    def _next_comp_no(self, borehole: str) -> str:
        count = len(flow_store.list_compilations(borehole)) + 1
        return f"BL-{borehole}-{today_str().replace('-', '')}-{count:03d}"

    def _next_receipt_no(self, borehole: str, kind: str = "selection") -> str:
        prefix = "OBSRCP" if kind == "selection" else "SEAL"
        count = len(flow_store.list_receipts(borehole=borehole, kind=kind)) + 1
        return f"{prefix}-{borehole}-{today_str().replace('-', '')}-{count:02d}"

    def _adoption_snapshot(self, code: str, actor: str) -> dict[str, Any]:
        row = self.find_obs(code)
        if row is None:
            raise ObsFlowError(
                "credential_not_found", f"所选观测凭据 {code} 不存在，无法登记采用", 404)
        return {
            "credential": code,
            "obs_id": row.get("id"),
            "borehole": row.get("钻孔编号", ""),
            "credential_kind": row.get("凭据类型") or "原始凭据",
            "credential_version": row.get("凭据版本", 1),
            "rev": int(row.get("rev") or 1),
            "obs_date": row.get("观测日期", ""),
            "recheck_date": row.get("复测日期", ""),
            "initial_water": row.get("初见水位", ""),
            "stable_water": row.get("稳定水位", ""),
            "water_temp": row.get("水温数据", ""),
            "observer": row.get("观测人", ""),
            "water_state": row.get("水位状态", ""),
            "result_snapshot": {
                "初见水位": row.get("初见水位", ""),
                "稳定水位": row.get("稳定水位", ""),
                "水温数据": row.get("水温数据", ""),
                "水位状态": row.get("水位状态", ""),
            },
            "adopted_by": actor,
            "adopted_at": now_iso(),
        }

    def create_compilation(self, payload: dict[str, Any]) -> dict[str, Any]:
        borehole = str(payload.get("borehole") or "").strip()
        if not borehole:
            raise ObsFlowError("borehole_required", "请先指定一口钻孔", 400)
        if self.find_borehole(borehole) is None:
            raise ObsFlowError("borehole_not_found", f"钻孔档案中不存在 {borehole}", 404)
        date_from = _validate_date(payload.get("date_from"), "观测日期起")
        date_to = _validate_date(payload.get("date_to"), "观测日期止")
        if date_from and date_to and date_from > date_to:
            raise ObsFlowError("invalid_date_range", "观测日期起不能晚于观测日期止", 400)
        actor = str(payload.get("actor") or "编录员").strip()
        codes = self._normalize_codes(payload.get("credentials"))
        adopted: list[dict[str, Any]] = []
        for code in codes:
            snap = self._adoption_snapshot(code, actor)
            self._ensure_comp_scope(snap, borehole, date_from, date_to)
            adopted.append(snap)
        ts = now_iso()
        comp = {
            "comp_no": self._next_comp_no(borehole),
            "borehole": borehole,
            "date_from": date_from or "",
            "date_to": date_to or "",
            "actor": actor,
            "actor_role": str(payload.get("actor_role") or "编录员"),
            "status": "草稿",
            "adopted": adopted,
            "history": [{
                "at": ts, "action": "create", "actor": actor,
                "credentials": [a["credential"] for a in adopted],
            }],
            "latest_receipt_no": None,
            "confirmed_receipt_no": None,
            "created_at": ts,
            "updated_at": ts,
        }
        flow_store.upsert_compilation(comp)
        flow_store.add_event("comp_create", comp["comp_no"], actor,
                             f"创建 {borehole} 编录单，登记凭据 "
                             f"{'、'.join(a['credential'] for a in adopted) or '（空）'}")
        return {"ok": True, "message": f"编录单 {comp['comp_no']} 已创建并登记 "
                                       f"{len(adopted)} 项具体观测凭据",
                "comp": self.comp_detail(comp["comp_no"])}

    def _normalize_codes(self, raw: Any) -> list[str]:
        if raw is None:
            return []
        if isinstance(raw, str):
            raw = [c for c in re.split(r"[,，\s]+", raw) if c]
        if not isinstance(raw, list):
            raise ObsFlowError("bad_credentials", "credentials 必须是凭据编号数组", 400)
        return [str(c).strip() for c in raw if str(c).strip()]

    def _ensure_comp_scope(
        self, snap: dict[str, Any], borehole: str,
        date_from: str | None, date_to: str | None,
    ) -> None:
        if str(snap.get("borehole")) != borehole:
            raise ObsFlowError(
                "credential_cross_borehole",
                f"凭据 {snap['credential']} 属于钻孔 {snap.get('borehole')}，"
                f"不能计入 {borehole} 的本次编录（其他钻孔同期数据不进入候选）",
                409,
                {"credential": snap["credential"],
                 "credential_borehole": snap.get("borehole"),
                 "comp_borehole": borehole},
            )
        row = self.find_obs(snap["credential"])
        if row is not None and (date_from or date_to) and not self._scope_ok(
            row, date_from, date_to
        ):
            raise ObsFlowError(
                "credential_out_of_range",
                f"凭据 {snap['credential']} 的观测日期 {row.get('观测日期')} "
                f"不在筛选范围 {date_from or '…'} ~ {date_to or '…'} 内",
                409,
            )

    def adopt_credentials(
        self, comp_no: str, credentials: list[str] | str, actor: str | None = None
    ) -> dict[str, Any]:
        comp = self._require_comp(comp_no)
        actor = actor or comp.get("actor") or "编录员"
        codes = self._normalize_codes(credentials)
        existing = {a["credential"] for a in comp["adopted"]}
        added: list[str] = []
        duplicated: list[str] = []
        for code in codes:
            if code in existing:
                duplicated.append(code)
                continue
            snap = self._adoption_snapshot(code, actor)
            self._ensure_comp_scope(
                snap, comp["borehole"], comp.get("date_from") or None,
                comp.get("date_to") or None,
            )
            comp["adopted"].append(snap)
            existing.add(code)
            added.append(code)
        comp["updated_at"] = now_iso()
        comp["history"].append({
            "at": comp["updated_at"], "action": "adopt", "actor": actor,
            "added": added, "duplicated": duplicated,
            "credentials": [a["credential"] for a in comp["adopted"]],
        })
        flow_store.upsert_compilation(comp)
        flow_store.add_event("comp_adopt", comp_no, actor,
                             f"登记采用凭据 新增={'、'.join(added) or '无'} "
                             f"重复跳过={'、'.join(duplicated) or '无'}")
        return {"ok": True, "comp": self.comp_detail(comp_no),
                "added": added, "duplicated": duplicated,
                "message": f"已登记具体观测凭据：{'、'.join(added) or '无新增'}"}

    def submit_compilation(
        self,
        comp_no: str,
        credentials: list[str] | None = None,
        actor: str | None = None,
        *,
        reconfirm: bool = False,
    ) -> dict[str, Any]:
        comp = self._require_comp(comp_no)
        actor = actor or comp.get("actor") or "编录员"

        if credentials is not None:
            codes = self._normalize_codes(credentials)
        else:
            codes = [a["credential"] for a in comp["adopted"]]
        if not codes:
            raise ObsFlowError("empty_selection",
                               "本次编录没有任何观测凭据，请先跨页选择并登记采用", 409)

        # 同一观测只可在本次编录计入一次：凭据编号唯一对应一条观测记录。
        seen: set[str] = set()
        duplicates: list[str] = []
        for code in codes:
            if code in seen:
                duplicates.append(code)
            seen.add(code)
        if duplicates:
            raise ObsFlowError(
                "duplicate_credential",
                f"同一观测在本次编录中只能计入一次，重复凭据：{'、'.join(duplicates)}",
                409, {"duplicates": duplicates},
            )

        # 以提交时刻的最新数据生成回执快照，并逐项做冲突核验。
        items: list[dict[str, Any]] = []
        conflicts: list[dict[str, Any]] = []
        for code in codes:
            snap = self._adoption_snapshot(code, actor)
            self._ensure_comp_scope(
                snap, comp["borehole"], comp.get("date_from") or None,
                comp.get("date_to") or None,
            )
            item = dict(snap)
            item["adopted_at"] = now_iso()
            items.append(item)
            conflict = self._conflict_for_item(comp, item)
            if conflict:
                conflicts.append(conflict)

        comp_receipts = [
            r for r in flow_store.list_receipts(borehole=comp["borehole"], kind="selection")
            if r.get("comp_no") == comp_no
        ]
        version = len(comp_receipts) + 1
        receipt_no = self._next_receipt_no(comp["borehole"], "selection")
        state = "须复核" if conflicts else "已确认"
        receipt = {
            "receipt_no": receipt_no,
            "kind": "selection",
            "comp_no": comp_no,
            "borehole": comp["borehole"],
            "version": version,
            "state": state,
            "actor": actor,
            "created_at": now_iso(),
            "date_from": comp.get("date_from", ""),
            "date_to": comp.get("date_to", ""),
            "items": items,
            "conflicts": conflicts,
            "summary": {
                "count": len(items),
                "credentials": [i["credential"] for i in items],
                "obs_ids": [i["obs_id"] for i in items],
            },
            "message": (
                "观测选择回执已出具，存在须复核项，请保留其他已选并调整后重新确认"
                if conflicts else "观测选择回执已出具，本次采用的观测凭据全部有效"
            ),
        }
        flow_store.insert_receipt(receipt)

        comp["adopted"] = items
        comp["latest_receipt_no"] = receipt_no
        comp["status"] = "须复核" if conflicts else "已确认"
        if not conflicts:
            comp["confirmed_receipt_no"] = receipt_no
        comp["updated_at"] = now_iso()
        comp["history"].append({
            "at": comp["updated_at"],
            "action": "reconfirm" if reconfirm else "submit",
            "actor": actor,
            "receipt_no": receipt_no,
            "credentials": codes,
            "conflicts": len(conflicts),
        })
        flow_store.upsert_compilation(comp)
        flow_store.add_event(
            "comp_reconfirm" if reconfirm else "comp_submit",
            receipt_no, actor,
            f"{'重新确认' if reconfirm else '提交编录'} {comp['borehole']}，"
            f"回执 {receipt_no}，采用 {len(items)} 项，冲突 {len(conflicts)} 项",
        )
        return {
            "ok": True,
            "review_required": bool(conflicts),
            "message": receipt["message"],
            "comp": self.comp_detail(comp_no),
            "receipt": receipt,
            "conflicts": conflicts,
        }

    def _conflict_for_item(
        self, comp: dict[str, Any], item: dict[str, Any]
    ) -> dict[str, Any] | None:
        code = item["credential"]
        row = self.find_obs(code)
        validity = self.credential_validity(code, row) if row else {
            "valid": False, "reason_code": "credential_not_found",
            "exit_reason": f"凭据 {code} 不存在", "replacement": None,
        }
        if not validity["valid"]:
            return {
                "code": validity["reason_code"],
                "severity": "block",
                "credential": code,
                "message": validity["exit_reason"],
                "replacement": validity.get("replacement"),
                "recheck_no": validity.get("recheck_no"),
                "recheck_stage": validity.get("recheck_stage"),
                "can_adjust_to": validity.get("replacement"),
                "keep_other_selection": True,
            }
        # 选择后凭据版本发生变化（例如状态被他人更新），提示复核但不强制替换。
        adopted_rev = int(item.get("rev") or 1)
        current_rev = int((row or {}).get("rev") or 1)
        if current_rev > adopted_rev:
            return {
                "code": "credential_revised",
                "severity": "review",
                "credential": code,
                "message": f"凭据 {code} 在选择后发生状态更新（rev {adopted_rev}→{current_rev}），"
                           f"当前状态：{row.get('status')}",
                "replacement": None,
                "keep_other_selection": True,
            }
        return None

    def _require_comp(self, comp_no: str) -> dict[str, Any]:
        comp = flow_store.get_compilation(comp_no)
        if comp is None:
            raise ObsFlowError("compilation_not_found", f"编录单 {comp_no} 不存在", 404)
        return comp

    def comp_detail(self, comp_no: str) -> dict[str, Any]:
        comp = self._require_comp(comp_no)
        receipts = [
            r for r in flow_store.list_receipts(borehole=comp["borehole"], kind="selection")
            if r.get("comp_no") == comp_no
        ]
        receipts.sort(key=lambda r: r["created_at"])
        latest = receipts[-1] if receipts else None
        codes = [a["credential"] for a in comp.get("adopted", [])]
        validity = self.inspect_selection(
            borehole=comp["borehole"], date_from=comp.get("date_from"),
            date_to=comp.get("date_to"), credentials=codes,
        )
        return {
            **comp,
            "receipts": [
                {"receipt_no": r["receipt_no"], "state": r["state"],
                 "created_at": r["created_at"], "version": r["version"],
                 "conflicts": len(r.get("conflicts") or [])}
                for r in receipts
            ],
            "latest_receipt": latest,
            "selection_validity": validity,
        }

    def list_compilations(self, borehole: str | None = None) -> dict[str, Any]:
        comps = flow_store.list_compilations(borehole)
        return {
            "ok": True,
            "items": [
                {
                    "comp_no": c["comp_no"],
                    "borehole": c["borehole"],
                    "status": c["status"],
                    "actor": c.get("actor"),
                    "date_from": c.get("date_from"),
                    "date_to": c.get("date_to"),
                    "credential_count": len(c.get("adopted", [])),
                    "latest_receipt_no": c.get("latest_receipt_no"),
                    "confirmed_receipt_no": c.get("confirmed_receipt_no"),
                    "created_at": c["created_at"],
                    "updated_at": c["updated_at"],
                }
                for c in comps
            ],
            "total": len(comps),
        }

    def get_receipt(self, receipt_no: str) -> dict[str, Any]:
        receipt = flow_store.get_receipt(receipt_no)
        if receipt is None:
            raise ObsFlowError("receipt_not_found", f"回执 {receipt_no} 不存在", 404)
        return {"ok": True, "receipt": receipt}

    def list_receipts(self, borehole: str | None = None, kind: str | None = None) -> dict[str, Any]:
        receipts = flow_store.list_receipts(borehole=borehole, kind=kind)
        return {
            "ok": True,
            "items": [
                {
                    "receipt_no": r["receipt_no"],
                    "kind": r["kind"],
                    "state": r["state"],
                    "borehole": r["borehole"],
                    "comp_no": r.get("comp_no"),
                    "obs_receipt_no": r.get("obs_receipt_no"),
                    "created_at": r["created_at"],
                    "credential_count": len(r.get("items") or r.get("observations") or []),
                    "credentials": r.get("linked_credentials")
                    or [i.get("credential") for i in r.get("items", [])],
                    "message": r.get("message", ""),
                }
                for r in receipts
            ],
            "total": len(receipts),
        }

    # ------------------------------------------------------------------
    # 复测凭据流转
    # ------------------------------------------------------------------

    def create_recheck(self, payload: dict[str, Any]) -> dict[str, Any]:
        source_code = str(payload.get("source_credential") or "").strip()
        if not source_code:
            raise ObsFlowError("source_required", "请指定被复测的原观测凭据（如 G7）", 400)
        source = self.find_obs(source_code)
        if source is None:
            raise ObsFlowError("source_credential_not_found",
                               f"原观测凭据 {source_code} 不存在", 404)

        existing = flow_store.get_recheck_by_source(source_code)
        if existing is not None and not payload.get("force"):
            return {
                "ok": True, "created": False,
                "message": f"凭据 {source_code} 的复测单 {existing['rc_no']} 已存在，"
                           f"当前阶段：{existing['status']}",
                "recheck": existing,
                "obs_row": self.find_obs(existing["credential"]),
            }

        borehole = str(payload.get("borehole") or source.get("钻孔编号") or "").strip()
        if str(source.get("钻孔编号") or "").strip() != borehole:
            raise ObsFlowError("recheck_cross_borehole",
                               "复测凭据必须与原凭据属于同一钻孔", 409)

        new_code = str(payload.get("credential") or f"{source_code}-R").strip()
        if self.find_obs(new_code) is not None:
            raise ObsFlowError("recheck_credential_exists",
                               f"复测凭据编号 {new_code} 已存在", 409)
        rc_no = str(payload.get("rc_no") or f"RC-{borehole}-{source_code}").strip()
        if flow_store.get_recheck(rc_no) is not None:
            rc_no = f"{rc_no}-{flow_store.next_seq()}"

        actor = str(payload.get("executor") or payload.get("actor") or "复测执行人").strip()
        result_in = payload.get("result") if isinstance(payload.get("result"), dict) else {}
        obs_date = _validate_date(payload.get("obs_date") or source.get("观测日期"),
                                  "复测观测日期") or str(source.get("观测日期") or "")
        stable = (payload.get("stable_water")
                  or result_in.get("稳定水位") or source.get("稳定水位"))
        initial = (payload.get("initial_water")
                   or result_in.get("初见水位") or source.get("初见水位"))
        temp = payload.get("water_temp") or result_in.get("水温数据") or source.get("水温数据")
        state = payload.get("water_state") or result_in.get("水位状态") or "复测确认"
        note = str(payload.get("note") or "").strip() or (
            f"由 {actor} 对原凭据 {source_code} 执行复测并确认，生成复测凭据 {new_code}")

        ts = now_iso()
        new_row: dict[str, Any] = {}
        # 主仓库观测行：一次事务内追加复测行并把旧凭据标记为被替代。
        with store.edit("groundwater_obs"):
            rows = store.rows("groundwater_obs")
            new_id = max(int(r.get("id") or 0) for r in rows) + 1
            new_row = {
                "id": new_id,
                "status": "已确认",
                "pending": False,
                "abnormal": False,
                "钻孔编号": borehole,
                "凭据编号": new_code,
                "凭据类型": "复测凭据",
                "凭据版本": 1,
                "rev": 1,
                "关联原凭据": source_code,
                "复测单号": rc_no,
                "复测日期": today_str(),
                "初见水位": str(initial),
                "稳定水位": str(stable),
                "观测日期": obs_date,
                "水温数据": str(temp),
                "观测人": actor,
                "水位状态": str(state),
                "备注说明": note,
                "credential_state": "active",
                "scenario": source.get("scenario") or sc.SCENARIO_TAG,
            }
            rows.append(new_row)
            for r in rows:
                if r.get("凭据编号") == source_code and int(r.get("id") or 0) == int(source["id"]):
                    r["status"] = "已复测"
                    r["credential_state"] = "superseded"
                    r["superseded_by"] = new_code
                    r["rev"] = int(r.get("rev") or 1) + 1
                    r["pending"] = False
                    break

        rc = {
            "rc_no": rc_no,
            "borehole": borehole,
            "source_credential": source_code,
            "source_obs_id": source.get("id"),
            "credential": new_code,
            "result_row_id": new_row["id"],
            "executor": actor,
            "executor_role": str(payload.get("executor_role") or "复测执行人"),
            "result": {
                "初见水位": str(initial),
                "稳定水位": str(stable),
                "水温数据": str(temp),
                "水位状态": str(state),
                "备注": note,
            },
            "status": "已执行",
            "approved_by": None,
            "approved_at": None,
            "returned_by": None,
            "returned_at": None,
            "return_note": None,
            "return_target_comp_no": None,
            "delivery_state": "待送达",
            "delivery_attempts": [],
            "created_at": ts,
            "updated_at": ts,
        }
        flow_store.upsert_recheck(rc)
        flow_store.add_event("recheck_executed", rc_no, actor,
                             f"{borehole} 原凭据 {source_code} 复测完成并确认，"
                             f"生成复测凭据 {new_code}（结果：稳定水位 {stable}）")
        return {
            "ok": True, "created": True,
            "message": f"复测已执行并确认：旧凭据 {source_code} 退出，"
                       f"复测凭据 {new_code} 已登记（单号 {rc_no}）；"
                       f"旧选择不会自动取得复测版，需在编录中明确改采 {new_code}",
            "recheck": rc,
            "obs_row": new_row,
            "source_view": self.obs_view(self.find_obs(source_code) or source),
        }

    def _require_recheck(self, rc_no: str) -> dict[str, Any]:
        rc = flow_store.get_recheck(rc_no)
        if rc is None:
            raise ObsFlowError("recheck_not_found", f"复测单 {rc_no} 不存在", 404)
        return rc

    def approve_recheck(self, rc_no: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        rc = self._require_recheck(rc_no)
        payload = payload or {}
        actor = str(payload.get("actor") or "现场复测负责人").strip()
        if rc["status"] == "已执行":
            rc["status"] = "已核准"
            rc["approved_by"] = actor
            rc["approved_at"] = now_iso()
        rc["updated_at"] = now_iso()
        flow_store.upsert_recheck(rc)
        flow_store.add_event("recheck_approve", rc_no, actor,
                             f"复测凭据 {rc['credential']} 已核准（尚未正式交回原编录）")
        return {
            "ok": True, "recheck": rc,
            "message": f"复测凭据 {rc['credential']} 已由现场复测负责人核准；"
                       f"下一步须正式交回 {rc['borehole']} 原编录",
        }

    def return_recheck(self, rc_no: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        rc = self._require_recheck(rc_no)
        payload = payload or {}
        actor = str(payload.get("actor") or "现场复测负责人").strip()
        if not rc.get("approved_at") and rc["status"] == "已执行":
            raise ObsFlowError(
                "recheck_not_approved",
                f"复测凭据 {rc['credential']} 尚未核准，不能正式交回原编录", 409)
        if rc["status"] in ("已执行", "已核准"):
            rc["status"] = "已交回"
            rc["returned_by"] = actor
            rc["returned_at"] = now_iso()
        rc["return_note"] = str(payload.get("note") or
                                f"复测凭据 {rc['credential']} 正式交回 {rc['borehole']} 原编录").strip()
        comp = flow_store.latest_compilation(rc["borehole"])
        if comp is not None:
            rc["return_target_comp_no"] = comp["comp_no"]
        rc["updated_at"] = now_iso()
        flow_store.upsert_recheck(rc)
        flow_store.add_event("recheck_return", rc_no, actor,
                             f"复测凭据 {rc['credential']} 正式交回原编录 "
                             f"{rc.get('return_target_comp_no') or '（未找到编录单）'}；"
                             f"封孔端仍需送达接件确认")
        return {
            "ok": True, "recheck": rc,
            "message": f"复测凭据 {rc['credential']} 已正式交回 {rc['borehole']} 原编录；"
                       f"封孔端尚未确认接件前，班组仍只能从原编录发起封孔核验",
        }

    def record_delivery(self, rc_no: str, payload: dict[str, Any]) -> dict[str, Any]:
        rc = self._require_recheck(rc_no)
        if not rc.get("returned_at") and rc["status"] not in ("已交回", "已送达"):
            raise ObsFlowError(
                "recheck_not_returned",
                f"复测凭据 {rc['credential']} 尚未正式交回原编录，无法确认封孔端送达", 409)
        delivered = bool(payload.get("delivered", True))
        actor = str(payload.get("actor") or "封孔端接收人").strip()
        note = str(payload.get("note") or ("封孔端已签收接件" if delivered else "确认未送达"))
        attempt = {"at": now_iso(), "actor": actor, "delivered": delivered, "note": note}
        rc.setdefault("delivery_attempts", []).append(attempt)
        if delivered:
            rc["delivery_state"] = "已送达"
            rc["status"] = "已送达"
        else:
            rc["delivery_state"] = "未送达"
            if rc["status"] == "已送达":
                rc["status"] = "已交回"
        rc["updated_at"] = now_iso()
        flow_store.upsert_recheck(rc)
        flow_store.add_event(
            "recheck_delivery", rc_no, actor,
            f"封孔端送达确认：{'已送达/已接件' if delivered else '确认没送达'}（{note}）",
        )
        return {
            "ok": True, "recheck": rc,
            "message": (f"封孔端已确认收到复测接件 {rc['credential']}"
                        if delivered else
                        f"已记录：复测凭据 {rc['credential']} 交回后确认没送达；"
                        f"封孔核验仍将拦截，请重新送达"),
        }

    def list_rechecks(self, borehole: str | None = None) -> dict[str, Any]:
        return {"ok": True, "items": flow_store.list_rechecks(borehole),
                "total": len(flow_store.list_rechecks(borehole))}

    # ------------------------------------------------------------------
    # 封孔核验与执行
    # ------------------------------------------------------------------

    def is_tracked_borehole(self, borehole: str) -> bool:
        """该孔是否接入观测编录工作流（有凭据观测、编录、复测或回执）。"""
        code = str(borehole or "").strip()
        if any(str(r.get("钻孔编号") or "").strip() == code and r.get("凭据编号")
               for r in self.gw_rows()):
            return True
        return bool(flow_store.list_compilations(code)
                    or flow_store.list_rechecks(code)
                    or flow_store.list_receipts(borehole=code))

    def sealing_precheck(self, borehole: str) -> dict[str, Any]:
        code = str(borehole or "").strip()
        bh = self.find_borehole(code)
        if bh is None:
            raise ObsFlowError("borehole_not_found", f"钻孔档案中不存在 {code}", 404)

        seal_receipt = flow_store.latest_sealing_receipt(code)
        checks: list[dict[str, Any]] = []
        blockers: list[dict[str, Any]] = []

        def add(code_: str, ok: bool, label: str, message: str,
                guidance: list[dict[str, str]] | None = None,
                extra: dict[str, Any] | None = None) -> dict[str, Any]:
            check = {"code": code_, "ok": ok, "label": label, "message": message}
            if guidance:
                check["guidance"] = guidance
            if extra:
                check.update(extra)
            checks.append(check)
            if not ok:
                blockers.append(check)
            return check

        add("borehole_found", True, "钻孔档案存在",
            f"已找到钻孔 {code}（状态：{bh.get('status')}）")

        already_sealed = str(bh.get("status")) == "已封孔" and seal_receipt is not None
        if already_sealed:
            add("borehole_not_removable", True, "钻孔已封孔",
                f"钻孔 {code} 已完成封孔，封孔回执 {seal_receipt['receipt_no']}")
            return {
                "ok": True, "borehole": code, "can_seal": True,
                "already_sealed": True,
                "primary_blocker": None, "checks": checks, "blockers": [],
                "guidance": [], "concerns": [],
                "current_compilation": self._comp_summary(
                    flow_store.latest_compilation(code)),
                "sealing_receipt": seal_receipt,
                "other_borehole_rechecks": self._other_borehole_rechecks(code),
                "message": f"钻孔 {code} 已封孔，回执 {seal_receipt['receipt_no']} "
                           f"关联观测回执 {seal_receipt.get('obs_receipt_no')}",
            }

        if str(bh.get("status")) not in ("已终孔", "已封孔"):
            add("borehole_terminal", False, "钻孔须已终孔",
                f"钻孔 {code} 当前状态为「{bh.get('status')}」，封孔前须先完成确认终孔",
                [{"step": 1, "action": "在钻孔记录对该孔执行「确认终孔」",
                  "endpoint": f"POST /api/borehole_record/{bh.get('id')}/actions"}])
        else:
            add("borehole_terminal", True, "钻孔已终孔",
                f"钻孔 {code} 状态为「{bh.get('status')}」，具备封孔入口条件")

        comp = flow_store.latest_compilation(code)
        if comp is None:
            add("compilation_present", False, "原编录存在",
                f"钻孔 {code} 尚无观测编录单：班组不能凭口头选择封孔",
                [{"step": 1, "action": "在水文观测工作台按 K12 + 观测日期范围筛选并跨页选择观测",
                  "endpoint": "GET /api/obs/observations"},
                 {"step": 2, "action": "登记采用具体凭据并提交编录，取得观测选择回执",
                  "endpoint": "POST /api/obs/compilations"}])
        else:
            add("compilation_present", True, "原编录存在",
                f"原编录 {comp['comp_no']}（状态：{comp['status']}）")

        concerns = self._analyze_concerns(code, comp, add)

        # 跨孔诱饵：明确列出其他钻孔的复测并声明不可替代。
        others = self._other_borehole_rechecks(code)
        add("no_cross_borehole_substitute", True, "跨孔复测隔离",
            (f"已隔离其他钻孔的复测凭据 {len(others)} 项，均不能补 {code} 的封孔"
             if others else f"{code} 封孔只核对本孔编录与本孔复测凭据"),
            extra={"other_borehole_rechecks": others})

        primary = blockers[0] if blockers else None
        guidance = [g for b in blockers for g in b.get("guidance", [])]
        return {
            "ok": True,
            "borehole": code,
            "can_seal": not blockers,
            "already_sealed": False,
            "primary_blocker": {k: primary.get(k) for k in ("code", "label", "message")}
            if primary else None,
            "checks": checks,
            "blockers": blockers,
            "guidance": guidance,
            "concerns": concerns,
            "current_compilation": self._comp_summary(comp),
            "sealing_receipt": seal_receipt,
            "other_borehole_rechecks": others,
            "message": ("封孔核验通过：原编录已合法采用本孔已核并送达的复测记录，可执行封孔"
                        if not blockers else
                        f"封孔核验未通过（{len(blockers)} 项阻断）："
                        + "；".join(b["message"] for b in blockers[:3])),
        }

    def _comp_summary(self, comp: dict[str, Any] | None) -> dict[str, Any] | None:
        if comp is None:
            return None
        latest = flow_store.get_receipt(comp.get("latest_receipt_no")) if comp.get("latest_receipt_no") else None
        return {
            "comp_no": comp["comp_no"],
            "status": comp["status"],
            "actor": comp.get("actor"),
            "date_from": comp.get("date_from"),
            "date_to": comp.get("date_to"),
            "latest_receipt_no": comp.get("latest_receipt_no"),
            "confirmed_receipt_no": comp.get("confirmed_receipt_no"),
            "latest_receipt_state": latest["state"] if latest else None,
            "adopted_credentials": [a["credential"] for a in comp.get("adopted", [])],
            "latest_receipt_items": latest["items"] if latest else None,
        }

    def _other_borehole_rechecks(self, code: str) -> list[dict[str, Any]]:
        out = []
        for rc in flow_store.list_rechecks():
            if rc["borehole"] == code:
                continue
            out.append({
                "rc_no": rc["rc_no"],
                "borehole": rc["borehole"],
                "source_credential": rc["source_credential"],
                "credential": rc["credential"],
                "status": rc["status"],
                "delivery_state": rc.get("delivery_state"),
                "applicable": False,
                "reason": "other_borehole：另一个孔的复测不能补上本孔封孔",
            })
        return out

    def _analyze_concerns(
        self,
        borehole: str,
        comp: dict[str, Any] | None,
        add,
    ) -> list[dict[str, Any]]:
        """找出当次编录涉及的异常关注项，并逐项核对复测/交回/送达/采用。"""
        concerns: list[dict[str, Any]] = []
        if comp is None:
            return concerns

        latest_receipt = (
            flow_store.get_receipt(comp["latest_receipt_no"])
            if comp.get("latest_receipt_no") else None
        )
        used = latest_receipt["items"] if latest_receipt else comp.get("adopted", [])
        used_codes = [i["credential"] for i in used]

        # 归一到“原异常凭据”锚点：复测凭据指向其原凭据。
        anchors: list[str] = []
        for code in used_codes:
            row = self.find_obs(code)
            if row is None:
                continue
            anchor = str(row.get("关联原凭据") or code)
            if anchor not in anchors:
                anchors.append(anchor)

        for anchor in anchors:
            src = self.find_obs(anchor)
            if src is None or str(src.get("钻孔编号") or "").strip() != borehole:
                continue
            is_abnormal = bool(src.get("abnormal")) or src.get("status") == "异常水位"
            rc = flow_store.get_recheck_by_source(anchor)
            replacement = src.get("superseded_by") or (rc["credential"] if rc else None)
            adopted_codes = set(used_codes)
            concern = {
                "credential": anchor,
                "obs_id": src.get("id"),
                "obs_date": src.get("观测日期"),
                "stable_water": src.get("稳定水位"),
                "water_state": src.get("水位状态"),
                "abnormal": is_abnormal,
                "replacement_credential": replacement,
                "recheck_no": rc["rc_no"] if rc else None,
                "in_latest_receipt": anchor in adopted_codes,
                "replacement_in_latest_receipt": bool(replacement and replacement in adopted_codes),
            }
            concerns.append(concern)

            if not is_abnormal and rc is None:
                # 普通已选观测，无异常链路，无需封孔阻断。
                continue

            add(
                f"concern_{anchor}_identified", True,
                f"异常关注项 {anchor}",
                f"异常观测 {anchor}（{src.get('观测日期')}，稳定水位 "
                f"{src.get('稳定水位')}，{src.get('水位状态')}）"
                f"在当次编录 {comp['comp_no']} 的核对范围内",
                extra={"concern": concern},
            )

            if rc is None:
                add(
                    f"concern_{anchor}_recheck", False,
                    f"{anchor} 待复测",
                    f"异常待复测的 {anchor} 在当次编录中仍属有效关注项，"
                    f"且尚无复测凭据；接口指出该异常并要求先安排复测",
                    [{"step": 1, "action": f"由另一人对 {anchor} 执行复测并确认，"
                                           f"生成复测凭据 {anchor}-R",
                      "endpoint": "POST /api/obs/rechecks"}],
                    extra={"concern": concern},
                )
                continue

            add(
                f"concern_{anchor}_recheck_executed", True,
                f"{anchor} 复测已执行确认",
                f"复测单 {rc['rc_no']} 已由 {rc.get('executor')} 执行并确认，"
                f"复测凭据 {rc['credential']}",
                extra={"concern": concern, "recheck": rc},
            )

            approved = bool(rc.get("approved_at")) or rc["status"] in ("已核准", "已交回", "已送达")
            add(
                f"concern_{anchor}_approved", approved,
                f"{rc['credential']} 复测核准",
                (f"复测凭据 {rc['credential']} 已经现场复测负责人核准（{rc.get('approved_by')}）"
                 if approved else
                 f"复测凭据 {rc['credential']} 仅完成执行确认，尚未经现场复测负责人核准"),
                [] if approved else [
                    {"step": 1, "action": f"现场复测负责人核准复测单 {rc['rc_no']}",
                     "endpoint": f"POST /api/obs/rechecks/{rc['rc_no']}/approve"}],
                extra={"concern": concern, "recheck_status": rc["status"]},
            )

            returned = bool(rc.get("returned_at")) or rc["status"] in ("已交回", "已送达")
            add(
                f"concern_{anchor}_returned", returned,
                f"{rc['credential']} 正式交回原编录",
                (f"复测凭据 {rc['credential']} 已于 {rc.get('returned_at')} "
                 f"由 {rc.get('returned_by')} 正式交回原编录"
                 if returned else
                 f"复测负责人只核准、尚无正式交回：{rc['credential']} 未回到原编录；"
                 f"封孔端此刻仍以原编录为准"),
                [] if returned else [
                    {"step": 1, "action": f"现场复测负责人将 {rc['credential']} "
                                           f"正式交回 {borehole} 原编录",
                     "endpoint": f"POST /api/obs/rechecks/{rc['rc_no']}/return"}],
                extra={"concern": concern, "recheck_status": rc["status"]},
            )

            delivered = rc.get("delivery_state") == "已送达"
            if delivered:
                delivery_msg = f"封孔端已确认收到 {rc['credential']} 接件"
            elif rc.get("delivery_state") == "未送达":
                last = (rc.get("delivery_attempts") or [{}])[-1]
                delivery_msg = (f"{rc['credential']} 已交回但确认没送达封孔端"
                                f"（最近确认：{last.get('note', '')}）；请重新送达并取得接件确认")
            else:
                delivery_msg = f"{rc['credential']} 尚未送达封孔端（封孔端未收到本次接件）"
            add(
                f"concern_{anchor}_delivered", delivered,
                f"{rc['credential']} 封孔端送达接件",
                delivery_msg,
                [] if delivered else [
                    {"step": 1, "action": f"重新送达复测接件 {rc['rc_no']} 并由封孔端确认签收",
                     "endpoint": f"POST /api/obs/rechecks/{rc['rc_no']}/delivery"},
                ],
                extra={"concern": concern, "delivery_state": rc.get("delivery_state"),
                       "delivery_attempts": rc.get("delivery_attempts", [])},
            )

            adopted_recheck = bool(replacement and replacement in adopted_codes)
            receipt_state = latest_receipt["state"] if latest_receipt else None
            adoption_ok = adopted_recheck and receipt_state == "已确认"
            if adoption_ok:
                adoption_msg = (
                    f"原编录回执 {latest_receipt['receipt_no']}（{receipt_state}）"
                    f"已合法采用复测确认凭据 {replacement}，旧凭据 {anchor} 未计入")
                guidance: list[dict[str, str]] = []
            else:
                if latest_receipt is None:
                    adoption_msg = f"原编录尚无回执，无法证明已采用 {replacement}"
                elif anchor in adopted_codes and not adopted_recheck:
                    adoption_msg = (
                        f"原编录最新回执 {latest_receipt['receipt_no']}（{receipt_state}）"
                        f"采用的是旧凭据 {anchor}；待提交的旧选择不能代替已核复测 {replacement}，"
                        f"必须在编录中改采 {replacement} 并重新确认（可保留其他已选）")
                elif receipt_state == "须复核":
                    adoption_msg = (
                        f"原编录回执 {latest_receipt['receipt_no']} 处于「须复核」状态，"
                        f"尚未有效采用 {replacement}；请调整冲突项后重新确认")
                else:
                    adoption_msg = (
                        f"原编录回执 {latest_receipt['receipt_no']} 未包含本孔复测凭据 "
                        f"{replacement}；另一个孔的复测不能补上，须在本孔编录中登记采用")
                guidance = [
                    {"step": 1, "action": f"在编录 {comp['comp_no']} 中以 {replacement} "
                                           f"替换旧凭据 {anchor}，保留其他已选",
                     "endpoint": f"POST /api/obs/compilations/{comp['comp_no']}/reconfirm"},
                ]
            add(
                f"concern_{anchor}_adopted", adoption_ok,
                "原编录采用已核复测",
                adoption_msg,
                guidance,
                extra={"concern": concern, "receipt_no": latest_receipt["receipt_no"]
                       if latest_receipt else None,
                       "receipt_state": receipt_state,
                       "old_credential_in_receipt": anchor in adopted_codes,
                       "recheck_in_receipt": adopted_recheck},
            )

        return concerns

    def execute_sealing(
        self, borehole: str, actor: str | None = None
    ) -> dict[str, Any]:
        pre = self.sealing_precheck(borehole)
        if not pre["can_seal"]:
            return {**pre, "ok": False,
                    "message": pre["message"]}
        if pre.get("already_sealed") and pre.get("sealing_receipt"):
            return {"ok": True, "borehole": borehole, "already_sealed": True,
                    "message": pre["message"],
                    "sealing_receipt": pre["sealing_receipt"],
                    "precheck": pre}

        code = borehole
        comp = flow_store.latest_compilation(code)
        obs_receipt = None
        if comp and comp.get("confirmed_receipt_no"):
            obs_receipt = flow_store.get_receipt(comp["confirmed_receipt_no"])
        if obs_receipt is None and comp and comp.get("latest_receipt_no"):
            cand = flow_store.get_receipt(comp["latest_receipt_no"])
            if cand and cand.get("state") == "已确认":
                obs_receipt = cand
        if obs_receipt is None:
            # 预检通过时理论上一定存在已确认回执；兜底拦截。
            return {"ok": False, **pre,
                    "message": "封孔中止：未找到原编录已确认的观测选择回执"}

        seal_no = self._next_receipt_no(code, "sealing")
        seal = {
            "receipt_no": seal_no,
            "kind": "sealing",
            "state": "已完成封孔",
            "borehole": code,
            "comp_no": comp["comp_no"] if comp else None,
            "obs_receipt_no": obs_receipt["receipt_no"],
            "actor": actor or "封孔班组",
            "created_at": now_iso(),
            "observations": obs_receipt["items"],
            "linked_credentials": [i["credential"] for i in obs_receipt["items"]],
            "summary": {
                "obs_receipt_state": obs_receipt["state"],
                "observation_count": len(obs_receipt["items"]),
                "credentials": [i["credential"] for i in obs_receipt["items"]],
                "date_range": [obs_receipt.get("date_from"), obs_receipt.get("date_to")],
            },
            "message": f"封孔回执 {seal_no} 关联当次编录观测回执 {obs_receipt['receipt_no']}",
        }
        flow_store.insert_receipt(seal)
        with store.edit("borehole_record"):
            for row in store.rows("borehole_record"):
                if str(row.get("钻孔编号") or "").strip() == code:
                    row["status"] = "已封孔"
                    row["pending"] = False
                    row["abnormal"] = False
                    row["sealing_receipt_no"] = seal_no
                    row["obs_receipt_no"] = obs_receipt["receipt_no"]
                    break
        flow_store.add_event("seal_execute", seal_no, seal["actor"],
                             f"钻孔 {code} 完成封孔，关联观测回执 {obs_receipt['receipt_no']}，"
                             f"实际观测凭据 {'、'.join(seal['linked_credentials'])}")
        return {
            "ok": True,
            "borehole": code,
            "already_sealed": False,
            "message": f"钻孔 {code} 封孔完成；封孔回执 {seal_no} 已关联当次实际采用的"
                       f" {len(seal['linked_credentials'])} 条观测"
                       f"（观测回执 {obs_receipt['receipt_no']}）",
            "sealing_receipt": seal,
            "precheck": pre,
        }


obs_flow = ObsWorkflowService()

# 导入即幂等确保演练场景（K12/G7 两页数据、K13 诱饵、K11 历史回执）就绪。
sc.ensure_scenario()
