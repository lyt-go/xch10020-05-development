"""报告借阅域的接口契约：项目借阅权限、回执、调卷、负责人交接。"""
from __future__ import annotations

from pydantic import BaseModel, Field


class PermitPayload(BaseModel):
    项目ID: int | None = None
    项目编号: str | None = None
    授权截止: str
    是否离岸: bool = False
    授权说明: str | None = None


class HandoverPayload(BaseModel):
    新负责人: str
    交接原因: str | None = None


class ReceiptPayload(BaseModel):
    项目ID: int
    报告ID: int
    借阅人: str
    可借章节: list[str] = Field(default_factory=list)
    归档档案ID: int | None = None


class RetrievalOpenPayload(BaseModel):
    回执ID: int
    项目ID: int
    报告ID: int
    借阅人: str | None = None


class ChapterReadPayload(BaseModel):
    章节: str
    项目ID: int | None = None
    报告ID: int | None = None
