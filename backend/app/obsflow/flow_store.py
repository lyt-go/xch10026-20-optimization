"""观测编录工作流持久化。

工作流状态（编录单、选择回执、复测凭据流转、封孔回执）放在独立的
``obs_flow.sqlite3`` 中，与主仓库 ``workbench.sqlite3`` 分离，避免在
``Store.edit`` 事务内跨连接写同一数据库文件导致 ``database is locked``。
"""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import closing
from pathlib import Path
from typing import Any

from app.store import store


class FlowStore:
    """线程安全的小型 JSON 文档存储（每张表一行一文档）。"""

    def __init__(self) -> None:
        self.path: Path = Path(store.path).parent / "obs_flow.sqlite3"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=10000")
        return conn

    def _init_schema(self) -> None:
        with self._lock, closing(self._connect()) as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS of_meta (
                    k TEXT PRIMARY KEY, v TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS of_compilations (
                    comp_no TEXT PRIMARY KEY,
                    borehole TEXT NOT NULL,
                    status TEXT NOT NULL,
                    latest_receipt_no TEXT,
                    payload TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS of_receipts (
                    receipt_no TEXT PRIMARY KEY,
                    kind TEXT NOT NULL,
                    borehole TEXT NOT NULL,
                    comp_no TEXT,
                    version INTEGER NOT NULL DEFAULT 1,
                    state TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS of_rechecks (
                    rc_no TEXT PRIMARY KEY,
                    borehole TEXT NOT NULL,
                    source_credential TEXT NOT NULL,
                    credential TEXT NOT NULL UNIQUE,
                    status TEXT NOT NULL,
                    delivery_state TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS of_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    ref TEXT,
                    actor TEXT,
                    detail TEXT
                );
                """
            )
            db.execute(
                "INSERT OR IGNORE INTO of_meta(k, v) VALUES('seq', '0')"
            )
            db.commit()

    # ---- 通用 ----

    def next_seq(self) -> int:
        with self._lock, closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT v FROM of_meta WHERE k='seq'").fetchone()
            seq = int(row["v"]) + 1 if row else 1
            db.execute(
                "UPDATE of_meta SET v=? WHERE k='seq'", (str(seq),)
            )
            db.commit()
            return seq

    def add_event(
        self, kind: str, ref: str | None, actor: str | None, detail: str
    ) -> None:
        from datetime import datetime

        with self._lock, closing(self._connect()) as db:
            db.execute(
                "INSERT INTO of_events(ts, kind, ref, actor, detail) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    datetime.now().isoformat(timespec="seconds"),
                    kind,
                    ref,
                    actor,
                    detail,
                ),
            )
            db.commit()

    def list_events(self, limit: int = 100) -> list[dict[str, Any]]:
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT ts, kind, ref, actor, detail FROM of_events "
                "ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def clear_all(self) -> None:
        """重置演练数据：清空全部工作流文档与事件。"""
        with self._lock, closing(self._connect()) as db:
            db.executescript(
                """
                DELETE FROM of_compilations;
                DELETE FROM of_receipts;
                DELETE FROM of_rechecks;
                DELETE FROM of_events;
                UPDATE of_meta SET v='0' WHERE k='seq';
                """
            )
            db.commit()

    # ---- 编录单 ----

    def upsert_compilation(self, comp: dict[str, Any]) -> None:
        with self._lock, closing(self._connect()) as db:
            db.execute(
                "INSERT INTO of_compilations(comp_no, borehole, status, "
                "latest_receipt_no, payload, created_at, updated_at) "
                "VALUES (?,?,?,?,?,?,?) "
                "ON CONFLICT(comp_no) DO UPDATE SET "
                "borehole=excluded.borehole, status=excluded.status, "
                "latest_receipt_no=excluded.latest_receipt_no, "
                "payload=excluded.payload, updated_at=excluded.updated_at",
                (
                    comp["comp_no"],
                    comp["borehole"],
                    comp["status"],
                    comp.get("latest_receipt_no"),
                    json.dumps(comp, ensure_ascii=False),
                    comp["created_at"],
                    comp["updated_at"],
                ),
            )
            db.commit()

    def get_compilation(self, comp_no: str) -> dict[str, Any] | None:
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT payload FROM of_compilations WHERE comp_no=?",
                (comp_no,),
            ).fetchone()
        return json.loads(row["payload"]) if row else None

    def list_compilations(self, borehole: str | None = None) -> list[dict[str, Any]]:
        sql = "SELECT payload FROM of_compilations"
        params: tuple[Any, ...] = ()
        if borehole:
            sql += " WHERE borehole=?"
            params = (borehole,)
        sql += " ORDER BY created_at DESC, comp_no DESC"
        with closing(self._connect()) as db:
            rows = db.execute(sql, params).fetchall()
        return [json.loads(r["payload"]) for r in rows]

    def latest_compilation(self, borehole: str) -> dict[str, Any] | None:
        comps = self.list_compilations(borehole)
        return comps[0] if comps else None

    # ---- 回执（观测选择回执 / 封孔回执） ----

    def insert_receipt(self, receipt: dict[str, Any]) -> None:
        with self._lock, closing(self._connect()) as db:
            db.execute(
                "INSERT INTO of_receipts(receipt_no, kind, borehole, comp_no, "
                "version, state, payload, created_at) VALUES (?,?,?,?,?,?,?,?)",
                (
                    receipt["receipt_no"],
                    receipt["kind"],
                    receipt["borehole"],
                    receipt.get("comp_no"),
                    int(receipt.get("version", 1)),
                    receipt["state"],
                    json.dumps(receipt, ensure_ascii=False),
                    receipt["created_at"],
                ),
            )
            db.commit()

    def get_receipt(self, receipt_no: str) -> dict[str, Any] | None:
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT payload FROM of_receipts WHERE receipt_no=?",
                (receipt_no,),
            ).fetchone()
        return json.loads(row["payload"]) if row else None

    def list_receipts(
        self, borehole: str | None = None, kind: str | None = None
    ) -> list[dict[str, Any]]:
        sql = "SELECT payload FROM of_receipts WHERE 1=1"
        params: list[Any] = []
        if borehole:
            sql += " AND borehole=?"
            params.append(borehole)
        if kind:
            sql += " AND kind=?"
            params.append(kind)
        sql += " ORDER BY created_at DESC, receipt_no DESC"
        with closing(self._connect()) as db:
            rows = db.execute(sql, params).fetchall()
        return [json.loads(r["payload"]) for r in rows]

    def latest_sealing_receipt(self, borehole: str) -> dict[str, Any] | None:
        receipts = self.list_receipts(borehole=borehole, kind="sealing")
        return receipts[0] if receipts else None

    # ---- 复测凭据流转 ----

    def upsert_recheck(self, rc: dict[str, Any]) -> None:
        with self._lock, closing(self._connect()) as db:
            db.execute(
                "INSERT INTO of_rechecks(rc_no, borehole, source_credential, "
                "credential, status, delivery_state, payload, created_at, "
                "updated_at) VALUES (?,?,?,?,?,?,?,?,?) "
                "ON CONFLICT(rc_no) DO UPDATE SET "
                "status=excluded.status, delivery_state=excluded.delivery_state, "
                "payload=excluded.payload, updated_at=excluded.updated_at",
                (
                    rc["rc_no"],
                    rc["borehole"],
                    rc["source_credential"],
                    rc["credential"],
                    rc["status"],
                    rc.get("delivery_state", "待送达"),
                    json.dumps(rc, ensure_ascii=False),
                    rc["created_at"],
                    rc["updated_at"],
                ),
            )
            db.commit()

    def get_recheck(self, rc_no: str) -> dict[str, Any] | None:
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT payload FROM of_rechecks WHERE rc_no=?", (rc_no,)
            ).fetchone()
        return json.loads(row["payload"]) if row else None

    def get_recheck_by_source(self, source_credential: str) -> dict[str, Any] | None:
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT payload FROM of_rechecks WHERE source_credential=? "
                "ORDER BY created_at DESC LIMIT 1",
                (source_credential,),
            ).fetchone()
        return json.loads(row["payload"]) if row else None

    def get_recheck_by_credential(self, credential: str) -> dict[str, Any] | None:
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT payload FROM of_rechecks WHERE credential=?",
                (credential,),
            ).fetchone()
        return json.loads(row["payload"]) if row else None

    def list_rechecks(self, borehole: str | None = None) -> list[dict[str, Any]]:
        sql = "SELECT payload FROM of_rechecks"
        params: tuple[Any, ...] = ()
        if borehole:
            sql += " WHERE borehole=?"
            params = (borehole,)
        sql += " ORDER BY created_at ASC, rc_no ASC"
        with closing(self._connect()) as db:
            rows = db.execute(sql, params).fetchall()
        return [json.loads(r["payload"]) for r in rows]


flow_store = FlowStore()
