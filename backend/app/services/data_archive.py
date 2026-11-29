"""数据归档领域服务。

借阅登记不再只改变档案状态：受理时必须核对项目借阅权限并签发「报告借阅回执」，
回执绑定归档所指的具体项目与报告，作为后续调卷下载的身份凭证。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.borrow_service import BorrowError, borrow_service
from app.store import store


class DataArchiveService(BaseModuleService):
    MODULE = "data_archive"
    ENTITY = "归档档案"
    OPERATION_TERM = "确认归档"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "归档对象", "归档类型", "数据量", "归档日期", "保管期限", "归档人",
        "归档状态", "关联项目ID", "关联报告ID", "借阅人", "回执编号", "备注说明",
    ]
    REQUIRED_FIELDS = ["归档对象", "归档类型", "数据量"]
    STATUS_ORDER = ["待归档", "已归档", "已备份", "已借阅"]
    ACTION_RULES = {"确认归档": "已归档", "执行备份": "已备份", "借阅登记": "已借阅"}
    NEGATIVE_ACTIONS = []

    def _run_action(
        self,
        entry_id: int,
        action: str,
        values: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        values = values or {}
        if action != "借阅登记":
            return super()._run_action(entry_id, action, values)

        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"

        project_id = values.get("项目ID", entry.get("关联项目ID"))
        report_id = values.get("报告ID", entry.get("关联报告ID"))
        borrower = values.get("借阅人", entry.get("借阅人"))
        chapters = values.get("可借章节") or entry.get("可借章节")
        if isinstance(chapters, str):
            chapters = [part.strip() for part in chapters.replace(";", "，").split("，") if part.strip()]
        if project_id in (None, "") or report_id in (None, ""):
            return None, "借阅登记必须指定归档所指的项目ID与报告ID，否则无法限定借阅回执"
        try:
            receipt = borrow_service.issue_receipt(
                project_id=int(project_id),
                report_id=int(report_id),
                borrower=str(borrower or ""),
                chapters=list(chapters or []),
                archive_id=entry_id,
            )
        except BorrowError as exc:
            return None, exc.message
        entry["关联项目ID"] = receipt["项目ID"]
        entry["关联报告ID"] = receipt["报告ID"]
        entry["status"] = self.ACTION_RULES[action]
        entry["pending"] = False
        entry["abnormal"] = False
        return entry, (
            f"档案已借阅并签发报告借阅回执 {receipt['回执编号']}，"
            f"授权截止 {receipt['授权截止']}，可借章节：{'、'.join(receipt['可借章节'])}"
        )
