"""借阅域持久化仓库。

借阅权限、报告借阅回执和调卷请求不属于 18 个通用业务模块，单独存放于
SQLite 的 borrow_registry 表，按集合（permit / receipt / retrieval）保存 JSON。
写操作通过 edit 上下文持锁，保证受理、调卷和交接并发时记录一致。
"""
from __future__ import annotations

from contextlib import closing, contextmanager
from contextvars import ContextVar
import json
from pathlib import Path
import sqlite3
from typing import Any, Iterator

from app.store import store

COLLECTIONS = ("permit", "receipt", "retrieval")


class BorrowRegistry:
    def __init__(self) -> None:
        self.path: Path = store.path
        self.active: ContextVar[tuple[sqlite3.Connection, dict[str, list[dict[str, Any]]]] | None] = (
            ContextVar("borrow_registry_txn", default=None)
        )
        with closing(self._connect()) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS borrow_registry "
                "(collection TEXT PRIMARY KEY, records TEXT NOT NULL)"
            )
            db.executemany(
                "INSERT OR IGNORE INTO borrow_registry VALUES (?,?)",
                [(name, "[]") for name in COLLECTIONS],
            )

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, timeout=10)

    @staticmethod
    def _load(db: sqlite3.Connection) -> dict[str, list[dict[str, Any]]]:
        rows = db.execute("SELECT collection, records FROM borrow_registry").fetchall()
        return {name: json.loads(payload) for name, payload in rows}

    @contextmanager
    def edit(self) -> Iterator[dict[str, list[dict[str, Any]]]]:
        active = self.active.get()
        if active is not None:
            # 嵌套写入复用外层事务，归档动作在同一事务里签发回执。
            yield active[1]
            return
        store_txn = store.active.get()
        if store_txn is not None:
            # 复用模块事务的同一连接，避免在已 BEGIN IMMEDIATE 的库上
            # 再开连接造成写锁互等；提交随外层事务一并完成。
            db, _module, _records = store_txn
            data = self._load(db)
            token = self.active.set((db, data))
            try:
                yield data
                db.executemany(
                    "UPDATE borrow_registry SET records=? WHERE collection=?",
                    [
                        (json.dumps(records, ensure_ascii=False), name)
                        for name, records in data.items()
                    ],
                )
            finally:
                self.active.reset(token)
            return
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            data = self._load(db)
            token = self.active.set((db, data))
            try:
                yield data
                db.executemany(
                    "UPDATE borrow_registry SET records=? WHERE collection=?",
                    [
                        (json.dumps(records, ensure_ascii=False), name)
                        for name, records in data.items()
                    ],
                )
            finally:
                self.active.reset(token)

    def _snapshot(self) -> dict[str, list[dict[str, Any]]]:
        active = self.active.get()
        if active is not None:
            return active[1]
        with closing(self._connect()) as db:
            return self._load(db)

    def list(self, collection: str) -> list[dict[str, Any]]:
        return list(self._snapshot()[collection])

    def find(self, collection: str, entry_id: int) -> dict[str, Any] | None:
        return next(
            (row for row in self._snapshot()[collection] if row["id"] == entry_id),
            None,
        )

    def find_by_key(self, collection: str, field: str, value: Any) -> dict[str, Any] | None:
        return next(
            (row for row in self._snapshot()[collection] if row.get(field) == value),
            None,
        )


borrow_registry = BorrowRegistry()
