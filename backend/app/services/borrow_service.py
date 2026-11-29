"""报告借阅与调卷领域服务。

领域规则（来自档案借阅业务约定）：
1. 调卷按三重身份核对：项目借阅权限（项目身份 + 授权期限）+ 报告借阅回执
   （绑定归档指向的具体项目与报告）。
2. 回执只对归档所指的项目 id / 报告 id 有效；两个项目编号相同也不得互相调卷。
3. 超过授权截止时间不得再开启调卷；过期回执仍保留原受理时间与报告身份可查。
4. 离岸项目一次报告借阅有效到受理当日 17:00。
5. 调卷进行中负责人交接不打断原请求：已取章节保留，借阅人按原调卷号继续核对，
   响应说明原批准负责人与接续负责人。
6. 交接时调卷记录可说明由谁批准、已取得哪些章节、还有哪些未交付。
7. 同一回执读取其他项目同编号报告一律拒绝。
"""
from __future__ import annotations

from datetime import datetime, time
from typing import Any

from app.borrow_registry import borrow_registry
from app.store import store

OFFSHORE_CUTOFF = time(17, 0, 0)


class BorrowError(Exception):
    """业务拒绝：code 供接口层稳定判断，message 供页面展示。"""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def now() -> datetime:
    """当前时间；可用 WORKBENCH_NOW 环境变量固定（验收离岸 17:00 场景）。"""
    import os

    override = os.environ.get("WORKBENCH_NOW")
    if override:
        return datetime.fromisoformat(override)
    return datetime.now()


def _iso(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds")


def _next_id(rows: list[dict[str, Any]]) -> int:
    return max((int(row.get("id", 0)) for row in rows), default=0) + 1


def _effective(cutoff: str, moment: datetime) -> bool:
    return moment <= datetime.fromisoformat(cutoff)


class BorrowService:
    """项目借阅权限、报告借阅回执、调卷请求的统一领域入口。"""

    # ------------------------------------------------------------------ 权限
    def create_permit(self, values: dict[str, Any], *, moment: datetime | None = None) -> dict[str, Any]:
        moment = moment or now()
        missing = [field for field in ("授权截止",) if not str(values.get(field) or "").strip()]
        if values.get("项目ID") in (None, "") and not str(values.get("项目编号") or "").strip():
            missing.append("项目编号")
        if missing:
            raise BorrowError("PERMIT_FIELD_MISSING", f"缺少必填字段：{'、'.join(missing)}")
        try:
            cutoff = datetime.fromisoformat(str(values["授权截止"]).strip())
        except ValueError:
            raise BorrowError(
                "PERMIT_DEADLINE_INVALID",
                "授权截止时间格式无效，应为 ISO 日期时间（如 2026-11-29T18:00:00）",
            )
        project_id = values.get("项目ID")
        project = self._load_project(project_id, values.get("项目编号"))
        with borrow_registry.edit() as data:
            permit = {
                "id": _next_id(data["permit"]),
                "权限编号": f"QX-{_next_id(data['permit']):04d}",
                "项目ID": project["id"],
                "项目编号": project["项目编号"],
                "项目名称": project.get("项目名称", ""),
                "是否离岸": bool(values.get("是否离岸", False)),
                "授权截止": _iso(cutoff),
                "批准负责人": project.get("项目负责人", ""),
                "当前负责人": project.get("项目负责人", ""),
                "授权说明": str(values.get("授权说明", "") or ""),
                "受理时间": _iso(moment),
                "交接记录": [],
                "状态": "有效",
            }
            data["permit"].append(permit)
        return self._permit_view(permit, moment)

    def list_permits(self, *, moment: datetime | None = None) -> list[dict[str, Any]]:
        moment = moment or now()
        return [self._permit_view(row, moment) for row in borrow_registry.list("permit")]

    def get_permit(self, permit_id: int, *, moment: datetime | None = None) -> dict[str, Any]:
        moment = moment or now()
        permit = borrow_registry.find("permit", permit_id)
        if permit is None:
            raise BorrowError("PERMIT_NOT_FOUND", f"借阅权限 {permit_id} 不存在")
        return self._permit_view(permit, moment)

    def handover(
        self,
        permit_id: int,
        new_owner: str,
        *,
        moment: datetime | None = None,
        reason: str = "",
    ) -> dict[str, Any]:
        """负责人交接：写交接记录，同步项目登记负责人，并给在途调卷接续信息。"""
        moment = moment or now()
        new_owner = str(new_owner or "").strip()
        if not new_owner:
            raise BorrowError("HANDOVER_OWNER_REQUIRED", "交接必须指定新的项目负责人")
        # 先开模块事务，borrow_registry.edit 会复用同一连接，
        # 保证项目负责人、权限交接与在途调卷标记在同一数据库事务内提交。
        with store.edit("project_register"):
            with borrow_registry.edit() as data:
                permit = next((row for row in data["permit"] if row["id"] == permit_id), None)
                if permit is None:
                    raise BorrowError("PERMIT_NOT_FOUND", f"借阅权限 {permit_id} 不存在")
                previous = permit["当前负责人"]
                if previous == new_owner:
                    raise BorrowError(
                        "HANDOVER_SAME_OWNER",
                        f"新负责人与现任负责人相同（{new_owner}），无需交接",
                    )
                permit["交接记录"].append(
                    {
                        "时间": _iso(moment),
                        "原负责人": previous,
                        "新负责人": new_owner,
                        "交接原因": reason,
                    }
                )
                permit["当前负责人"] = new_owner
                # 项目登记同步更换负责人，保持项目身份与域内负责人一致。
                target_project = store.find("project_register", permit["项目ID"])
                if target_project is not None:
                    target_project["项目负责人"] = new_owner
                affected = []
                for retrieval in data["retrieval"]:
                    if retrieval["项目ID"] == permit["项目ID"] and retrieval["状态"] == "调卷中":
                        retrieval["接续负责人"] = new_owner
                        retrieval["权限冲突"] = True
                        affected.append(self._retrieval_view(retrieval, moment))
                view = self._permit_view(permit, moment)
                view["受影响调卷"] = affected
                return view

    # ------------------------------------------------------------------ 回执
    def issue_receipt(
        self,
        *,
        project_id: int,
        report_id: int,
        borrower: str,
        chapters: list[str] | None = None,
        archive_id: int | None = None,
        moment: datetime | None = None,
    ) -> dict[str, Any]:
        """借阅登记时签发报告借阅回执，并完成权限/期限/身份核对。"""
        moment = moment or now()
        borrower = str(borrower or "").strip()
        if not borrower:
            raise BorrowError("BORROWER_REQUIRED", "借阅登记必须填写借阅人")
        project = store.find("project_register", int(project_id))
        if project is None:
            raise BorrowError("PROJECT_NOT_FOUND", f"项目 {project_id} 不存在，无法建立借阅身份")
        report = store.find("survey_report", int(report_id))
        if report is None:
            raise BorrowError("REPORT_NOT_FOUND", f"报告 {report_id} 不存在，无法绑定借阅回执")
        # 回执限定在归档所指的项目和报告：报告身份必须挂在该项目下。
        report_project = report.get("所属项目ID")
        if report_project not in (None, "") and int(report_project) != project["id"]:
            raise BorrowError(
                "REPORT_PROJECT_MISMATCH",
                f"报告 {report.get('报告编号')} 不属于项目 {project['项目编号']}，回执不能跨项目绑定报告",
            )
        archive = None
        if archive_id is not None:
            archive = store.find("data_archive", int(archive_id))
            if archive is None:
                raise BorrowError("ARCHIVE_NOT_FOUND", f"归档档案 {archive_id} 不存在")
            if archive.get("status") not in ("已归档", "已备份", "已借阅"):
                raise BorrowError(
                    "ARCHIVE_NOT_READY",
                    f"归档档案 {archive_id} 尚未完成归档（当前状态：{archive.get('status')}），不能借阅",
                )
            archive_project = archive.get("关联项目ID")
            archive_report = archive.get("关联报告ID")
            if archive_project not in (None, "") and int(archive_project) != project["id"]:
                raise BorrowError(
                    "RECEIPT_PROJECT_MISMATCH",
                    f"归档档案 {archive_id} 指向其他项目，不能为项目 {project['项目编号']} 签发回执",
                )
            if archive_report not in (None, "") and int(archive_report) != report["id"]:
                raise BorrowError(
                    "RECEIPT_REPORT_MISMATCH",
                    f"归档档案 {archive_id} 指向其他报告，回执必须与归档所指报告一致",
                )
        chapters = [str(item).strip() for item in (chapters or []) if str(item or "").strip()]
        if not chapters:
            # 未显式给出章节时，以报告登记的章节字段作为本次借阅范围。
            raw_chapters = str(report.get("报告章节", ""))
            for separator in ("，", "、", ";", "；", ","):
                raw_chapters = raw_chapters.replace(separator, "|")
            chapters = [part.strip() for part in raw_chapters.split("|") if part.strip()]
        if not chapters:
            raise BorrowError("CHAPTER_REQUIRED", "回执必须限定可借阅的报告章节")

        with borrow_registry.edit() as data:
            permit = self._match_permit(data["permit"], project["id"], moment)
            cutoff = self._receipt_cutoff(permit, moment)
            if not _effective(_iso(cutoff), moment):
                raise BorrowError(
                    "RECEIPT_EXPIRED",
                    f"当前时间 {_iso(moment)} 已超过本次借阅授权截止 {_iso(cutoff)}，"
                    "不能受理新的报告借阅（离岸项目一次借阅有效到当日 17:00）",
                )
            receipt_id = _next_id(data["receipt"])
            receipt = {
                "id": receipt_id,
                "回执编号": f"HZ-{receipt_id:04d}",
                "项目ID": project["id"],
                "项目编号": project["项目编号"],
                "报告ID": report["id"],
                "报告编号": report["报告编号"],
                "归档档案ID": archive["id"] if archive else None,
                "借阅人": borrower,
                "受理时间": _iso(moment),
                "授权截止": _iso(cutoff),
                "是否离岸": bool(permit["是否离岸"]),
                "权限编号": permit["权限编号"],
                "批准负责人": permit["当前负责人"],
                "可借章节": chapters,
                "状态": "有效",
            }
            data["receipt"].append(receipt)
            if archive is not None:
                archive["回执编号"] = receipt["回执编号"]
                archive["借阅回执ID"] = receipt["id"]
                archive["借阅人"] = borrower
            return self._receipt_view(receipt, moment)

    def list_receipts(
        self,
        *,
        project_id: int | None = None,
        moment: datetime | None = None,
    ) -> list[dict[str, Any]]:
        moment = moment or now()
        rows = borrow_registry.list("receipt")
        if project_id is not None:
            rows = [row for row in rows if row["项目ID"] == int(project_id)]
        return [self._receipt_view(row, moment) for row in rows]

    def get_receipt(self, receipt_id: int, *, moment: datetime | None = None) -> dict[str, Any]:
        moment = moment or now()
        receipt = borrow_registry.find("receipt", receipt_id)
        if receipt is None:
            raise BorrowError("RECEIPT_NOT_FOUND", f"借阅回执 {receipt_id} 不存在")
        return self._receipt_view(receipt, moment)

    # ------------------------------------------------------------------ 调卷
    def open_retrieval(
        self,
        *,
        receipt_id: int,
        project_id: int,
        report_id: int,
        reader: str,
        moment: datetime | None = None,
    ) -> dict[str, Any]:
        """开启调卷：核对回执身份与授权期限，过期或跨项目/跨报告一律拒绝。"""
        moment = moment or now()
        receipt = borrow_registry.find("receipt", receipt_id)
        if receipt is None:
            raise BorrowError("RECEIPT_NOT_FOUND", f"借阅回执 {receipt_id} 不存在")
        if int(project_id) != receipt["项目ID"]:
            raise BorrowError(
                "RECEIPT_PROJECT_MISMATCH",
                "回执限定于归档所指项目，不能用于其他项目调卷（即使项目编号相同）",
            )
        if int(report_id) != receipt["报告ID"]:
            raise BorrowError(
                "RECEIPT_REPORT_MISMATCH",
                "回执限定于归档所指报告，不能用于同编号的其他报告",
            )
        if not _effective(receipt["授权截止"], moment):
            raise BorrowError(
                "RECEIPT_EXPIRED",
                f"回执 {receipt['回执编号']} 已于 {receipt['授权截止']} 过期，不能开启新的调卷",
            )
        with borrow_registry.edit() as data:
            # 同一回执同时只允许一条在途调卷，结束后仍可凭历史记录追溯。
            existing = next(
                (
                    row
                    for row in data["retrieval"]
                    if row["回执ID"] == receipt_id and row["状态"] == "调卷中"
                ),
                None,
            )
            if existing is not None:
                return self._retrieval_view(existing, moment)
            project = store.find("project_register", receipt["项目ID"])
            retrieval_id = _next_id(data["retrieval"])
            retrieval = {
                "id": retrieval_id,
                "调卷号": f"RJ-{retrieval_id:04d}",
                "回执ID": receipt["id"],
                "回执编号": receipt["回执编号"],
                "项目ID": receipt["项目ID"],
                "项目编号": receipt["项目编号"],
                "报告ID": receipt["报告ID"],
                "报告编号": receipt["报告编号"],
                "借阅人": str(reader or "").strip() or receipt["借阅人"],
                "开卷时间": _iso(moment),
                "授权截止": receipt["授权截止"],
                "批准负责人": receipt["批准负责人"],
                "接续负责人": project.get("项目负责人", receipt["批准负责人"]) if project else receipt["批准负责人"],
                "章节清单": list(receipt["可借章节"]),
                "已取章节": [],
                "交付记录": [],
                "权限冲突": False,
                "状态": "调卷中",
                "结束时间": None,
            }
            data["retrieval"].append(retrieval)
            return self._retrieval_view(retrieval, moment)

    def read_chapter(
        self,
        *,
        retrieval_id: int,
        chapter: str,
        project_id: int | None = None,
        report_id: int | None = None,
        moment: datetime | None = None,
    ) -> dict[str, Any]:
        """按原调卷号读取章节：身份不符拒绝；交接冲突时给出接续负责人。"""
        moment = moment or now()
        chapter = str(chapter or "").strip()
        with borrow_registry.edit() as data:
            retrieval = next((row for row in data["retrieval"] if row["id"] == retrieval_id), None)
            if retrieval is None:
                raise BorrowError("RETRIEVAL_NOT_FOUND", f"调卷请求 {retrieval_id} 不存在")
            # 同一回执拿去读其他项目同编号 R-12：身份核对先于一切。
            if project_id is not None and int(project_id) != retrieval["项目ID"]:
                raise BorrowError(
                    "RECEIPT_PROJECT_MISMATCH",
                    f"调卷 {retrieval['调卷号']} 限定项目 {retrieval['项目编号']}，"
                    "不能用同一回执读取其他项目的同编号报告",
                )
            if report_id is not None and int(report_id) != retrieval["报告ID"]:
                raise BorrowError(
                    "RECEIPT_REPORT_MISMATCH",
                    f"调卷 {retrieval['调卷号']} 限定报告 {retrieval['报告编号']}，不能跨报告读取",
                )
            if retrieval["状态"] != "调卷中":
                raise BorrowError(
                    "RETRIEVAL_CLOSED",
                    f"调卷 {retrieval['调卷号']} 已结束，不能继续读取章节",
                )
            if not _effective(retrieval["授权截止"], moment):
                raise BorrowError(
                    "RECEIPT_EXPIRED",
                    f"授权已于 {retrieval['授权截止']} 截止，未交付章节不能再读取；"
                    "已取章节与受理记录仍可在借阅历史查询",
                )
            if chapter not in retrieval["章节清单"]:
                raise BorrowError(
                    "CHAPTER_NOT_IN_RECEIPT",
                    f"章节「{chapter}」不在回执 {retrieval['回执编号']} 授权范围内",
                )
            already = chapter in retrieval["已取章节"]
            if not already:
                retrieval["已取章节"].append(chapter)
                retrieval["交付记录"].append({"章节": chapter, "交付时间": _iso(moment)})
            view = self._retrieval_view(retrieval, moment)
            view["本次章节"] = chapter
            view["本次是否重复读取"] = already
            view["可否读取"] = True
            if retrieval["权限冲突"]:
                view["接续提示"] = (
                    f"项目负责人已由 {retrieval['批准负责人']} 交接给 {retrieval['接续负责人']}，"
                    f"本次调卷按原请求继续，后续章节请联系 {retrieval['接续负责人']} 接续办理"
                )
            else:
                view["接续提示"] = f"本次调卷由 {retrieval['批准负责人']} 批准，可继续读取剩余章节"
            return view

    def get_retrieval(self, retrieval_id: int, *, moment: datetime | None = None) -> dict[str, Any]:
        moment = moment or now()
        retrieval = borrow_registry.find("retrieval", retrieval_id)
        if retrieval is None:
            raise BorrowError("RETRIEVAL_NOT_FOUND", f"调卷请求 {retrieval_id} 不存在")
        return self._retrieval_view(retrieval, moment)

    def list_retrievals(
        self,
        *,
        receipt_id: int | None = None,
        moment: datetime | None = None,
    ) -> list[dict[str, Any]]:
        moment = moment or now()
        rows = borrow_registry.list("retrieval")
        if receipt_id is not None:
            rows = [row for row in rows if row["回执ID"] == int(receipt_id)]
        return [self._retrieval_view(row, moment) for row in rows]

    def close_retrieval(self, retrieval_id: int, *, moment: datetime | None = None) -> dict[str, Any]:
        """结束调卷：已取章节记录保留，未交付章节不再随本请求交付。"""
        moment = moment or now()
        with borrow_registry.edit() as data:
            retrieval = next((row for row in data["retrieval"] if row["id"] == retrieval_id), None)
            if retrieval is None:
                raise BorrowError("RETRIEVAL_NOT_FOUND", f"调卷请求 {retrieval_id} 不存在")
            if retrieval["状态"] != "调卷中":
                return self._retrieval_view(retrieval, moment)
            retrieval["状态"] = "已结束"
            retrieval["结束时间"] = _iso(moment)
            return self._retrieval_view(retrieval, moment)

    # ------------------------------------------------------------------ 内部
    def _load_project(self, project_id: Any, project_code: Any) -> dict[str, Any]:
        if project_id not in (None, ""):
            project = store.find("project_register", int(project_id))
            if project is None:
                raise BorrowError("PROJECT_NOT_FOUND", f"项目 {project_id} 不存在")
            return project
        rows = [
            row
            for row in store.rows("project_register")
            if row.get("项目编号") == str(project_code or "").strip()
        ]
        if not rows:
            raise BorrowError("PROJECT_NOT_FOUND", f"项目编号 {project_code} 未登记")
        if len(rows) > 1:
            raise BorrowError(
                "PROJECT_IDENTITY_AMBIGUOUS",
                f"项目编号 {project_code} 存在多个项目，必须用项目ID明确身份",
            )
        return rows[0]

    @staticmethod
    def _match_permit(
        permits: list[dict[str, Any]], project_id: int, moment: datetime
    ) -> dict[str, Any]:
        candidates = [
            row
            for row in permits
            if row["项目ID"] == project_id and _effective(row["授权截止"], moment)
        ]
        if not candidates:
            raise BorrowError(
                "PERMIT_NOT_FOUND",
                f"项目 {project_id} 没有在授权期限内的项目借阅权限，不能受理报告借阅",
            )
        return max(candidates, key=lambda row: row["id"])

    @staticmethod
    def _receipt_cutoff(permit: dict[str, Any], moment: datetime) -> datetime:
        if permit["是否离岸"]:
            offshore_deadline = datetime.combine(moment.date(), OFFSHORE_CUTOFF)
            permit_deadline = datetime.fromisoformat(permit["授权截止"])
            return min(offshore_deadline, permit_deadline)
        return datetime.fromisoformat(permit["授权截止"])

    @staticmethod
    def _permit_view(permit: dict[str, Any], moment: datetime) -> dict[str, Any]:
        view = dict(permit)
        view["有效期状态"] = "有效" if _effective(permit["授权截止"], moment) else "已过期"
        return view

    @staticmethod
    def _receipt_view(receipt: dict[str, Any], moment: datetime) -> dict[str, Any]:
        view = dict(receipt)
        view["有效期状态"] = "有效" if _effective(receipt["授权截止"], moment) else "已过期"
        # 过期回执仍可查原受理时间与报告身份（字段原样保留，仅状态变化）。
        return view

    @staticmethod
    def _retrieval_view(retrieval: dict[str, Any], moment: datetime) -> dict[str, Any]:
        view = dict(retrieval)
        view["未交付章节"] = [
            chapter for chapter in retrieval["章节清单"] if chapter not in retrieval["已取章节"]
        ]
        view["有效期状态"] = "有效" if _effective(retrieval["授权截止"], moment) else "已过期"
        return view


borrow_service = BorrowService()
