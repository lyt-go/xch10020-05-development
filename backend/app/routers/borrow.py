"""报告借阅域路由：项目借阅权限、报告借阅回执、调卷请求与负责人交接。

与通用资源路由并列注册，路径前缀 /api/borrow 不与 /api/{module} 冲突。
业务拒绝统一返回 200 + ok=False（与动作接口约定一致），code 供前端稳定判断。
"""
from __future__ import annotations

from typing import Any, Callable

from fastapi import APIRouter, Query

from app.borrow_schemas import (
    ChapterReadPayload,
    HandoverPayload,
    PermitPayload,
    ReceiptPayload,
    RetrievalOpenPayload,
)
from app.services.borrow_service import BorrowError, borrow_service

router = APIRouter(prefix="/api/borrow", tags=["报告借阅"])


def _guard(call: Callable[[], dict[str, Any] | list[dict[str, Any]]]):
    try:
        data = call()
    except BorrowError as exc:
        return {"ok": False, "message": exc.message, "code": exc.code, "data": None}
    return {"ok": True, "message": "ok", "code": None, "data": data}


# ---------------------------------------------------------------- 项目借阅权限
@router.post("/permits")
def create_permit(payload: PermitPayload) -> dict[str, Any]:
    return _guard(
        lambda: borrow_service.create_permit(
            {
                "项目ID": payload.项目ID,
                "项目编号": payload.项目编号,
                "授权截止": payload.授权截止,
                "是否离岸": payload.是否离岸,
                "授权说明": payload.授权说明,
            }
        )
    )


@router.get("/permits")
def list_permits() -> dict[str, Any]:
    return _guard(borrow_service.list_permits)


@router.get("/permits/{permit_id}")
def get_permit(permit_id: int) -> dict[str, Any]:
    return _guard(lambda: borrow_service.get_permit(permit_id))


@router.post("/permits/{permit_id}/handover")
def handover(permit_id: int, payload: HandoverPayload) -> dict[str, Any]:
    return _guard(
        lambda: borrow_service.handover(
            permit_id,
            payload.新负责人,
            reason=payload.交接原因 or "",
        )
    )


# ---------------------------------------------------------------- 报告借阅回执
@router.post("/receipts")
def issue_receipt(payload: ReceiptPayload) -> dict[str, Any]:
    return _guard(
        lambda: borrow_service.issue_receipt(
            project_id=payload.项目ID,
            report_id=payload.报告ID,
            borrower=payload.借阅人,
            chapters=payload.可借章节,
            archive_id=payload.归档档案ID,
        )
    )


@router.get("/receipts")
def list_receipts(
    project_id: int | None = None,
    project_id_alias: int | None = Query(default=None, alias="项目ID"),
) -> dict[str, Any]:
    target = project_id if project_id is not None else project_id_alias
    return _guard(lambda: borrow_service.list_receipts(project_id=target))


@router.get("/receipts/{receipt_id}")
def get_receipt(receipt_id: int) -> dict[str, Any]:
    return _guard(lambda: borrow_service.get_receipt(receipt_id))


# ---------------------------------------------------------------- 调卷请求
@router.post("/retrievals")
def open_retrieval(payload: RetrievalOpenPayload) -> dict[str, Any]:
    return _guard(
        lambda: borrow_service.open_retrieval(
            receipt_id=payload.回执ID,
            project_id=payload.项目ID,
            report_id=payload.报告ID,
            reader=payload.借阅人 or "",
        )
    )


@router.get("/retrievals")
def list_retrievals(
    receipt_id: int | None = None,
    receipt_id_alias: int | None = Query(default=None, alias="回执ID"),
) -> dict[str, Any]:
    target = receipt_id if receipt_id is not None else receipt_id_alias
    return _guard(lambda: borrow_service.list_retrievals(receipt_id=target))


@router.get("/retrievals/{retrieval_id}")
def get_retrieval(retrieval_id: int) -> dict[str, Any]:
    return _guard(lambda: borrow_service.get_retrieval(retrieval_id))


@router.post("/retrievals/{retrieval_id}/chapters")
def read_chapter(retrieval_id: int, payload: ChapterReadPayload) -> dict[str, Any]:
    return _guard(
        lambda: borrow_service.read_chapter(
            retrieval_id=retrieval_id,
            chapter=payload.章节,
            project_id=payload.项目ID,
            report_id=payload.报告ID,
        )
    )


@router.post("/retrievals/{retrieval_id}/close")
def close_retrieval(retrieval_id: int) -> dict[str, Any]:
    return _guard(lambda: borrow_service.close_retrieval(retrieval_id))
