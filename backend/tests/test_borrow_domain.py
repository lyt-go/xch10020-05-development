"""报告借阅域验收测试。

覆盖：
- 项目借阅权限建立与授权期限
- 离岸项目一次借阅有效到 17:00
- 借阅登记签发报告借阅回执并改变档案状态
- 回执限定项目 id / 报告 id，同编号两项目不得互相调卷
- 授权截止后不能开启调卷，过期回执仍可查受理时间与报告身份
- 负责人交接不打断在途调卷，可继续核对章节并提示接续负责人
- 交接时可说明批准人、已取章节、未交付章节
- 调卷结束后已取章节记录保留
"""
from __future__ import annotations

import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path


class BorrowDomainTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        os.environ["WORKBENCH_DB"] = str(Path(cls._tmp.name) / "test.sqlite3")
        os.environ.pop("WORKBENCH_NOW", None)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()
        os.environ.pop("WORKBENCH_DB", None)

    def setUp(self) -> None:
        # 每个用例使用独立库文件，保证种子数据与借阅记录互不干扰。
        db_path = Path(self._tmp.name) / f"{self._testMethodName}.sqlite3"
        os.environ["WORKBENCH_DB"] = str(db_path)
        # 延迟导入，使模块级单店绑定到本用例的库路径。
        import importlib

        import app.store as store_module
        import app.borrow_registry as registry_module
        importlib.reload(store_module)
        importlib.reload(registry_module)
        import app.services.borrow_service as service_module
        importlib.reload(service_module)
        import app.services.data_archive as archive_module
        importlib.reload(archive_module)
        self.bs = service_module.borrow_service
        self.archive_service = archive_module.DataArchiveService()
        self.BorrowError = service_module.BorrowError

        self.t1650 = datetime(2026, 11, 29, 16, 50)
        self.t1652 = datetime(2026, 11, 29, 16, 52)
        self.t1655 = datetime(2026, 11, 29, 16, 55)
        self.t1659 = datetime(2026, 11, 29, 16, 59)
        self.t1700 = datetime(2026, 11, 29, 17, 0)
        self.t1701 = datetime(2026, 11, 29, 17, 1)

    def freeze_clock(self, moment: datetime) -> None:
        """固定服务时钟，让不经 moment 参数的内部调用也可验收时间规则。"""
        os.environ["WORKBENCH_NOW"] = moment.isoformat(timespec="seconds")

    def unfreeze_clock(self) -> None:
        os.environ.pop("WORKBENCH_NOW", None)

    # ------------------------------------------------------------ 权限与期限
    def test_permit_requires_identity_and_deadline(self) -> None:
        with self.assertRaises(self.BorrowError) as ctx:
            self.bs.create_permit({"授权截止": "2026-12-31T18:00:00"})
        self.assertEqual(ctx.exception.code, "PERMIT_FIELD_MISSING")
        with self.assertRaises(self.BorrowError) as ctx:
            self.bs.create_permit({"项目ID": 4, "授权截止": "not-a-time"})
        self.assertEqual(ctx.exception.code, "PERMIT_DEADLINE_INVALID")

    def test_permit_ambiguous_code_requires_project_id(self) -> None:
        with self.assertRaises(self.BorrowError) as ctx:
            self.bs.create_permit(
                {"项目编号": "R-12", "授权截止": "2026-12-31T18:00:00", "是否离岸": True}
            )
        self.assertEqual(ctx.exception.code, "PROJECT_IDENTITY_AMBIGUOUS")

    def test_offshore_receipt_cutoff_is_17h(self) -> None:
        self.bs.create_permit(
            {"项目ID": 4, "授权截止": "2026-12-31T18:00:00", "是否离岸": True},
            moment=self.t1650,
        )
        receipt = self.bs.issue_receipt(
            project_id=4, report_id=4, borrower="借阅人甲", moment=self.t1650
        )
        self.assertEqual(receipt["授权截止"], "2026-11-29T17:00:00")
        self.assertTrue(receipt["是否离岸"])
        self.assertEqual(receipt["有效期状态"], "有效")

    def test_inland_receipt_uses_permit_deadline(self) -> None:
        self.bs.create_permit(
            {"项目ID": 3, "授权截止": "2026-12-15T12:00:00", "是否离岸": False},
            moment=self.t1650,
        )
        # 报告3 挂项目 PROJ-0003，没有所属项目ID字段，不做项目归属拦截。
        receipt = self.bs.issue_receipt(
            project_id=3, report_id=3, borrower="借阅人乙",
            chapters=["第1章"], moment=self.t1650,
        )
        self.assertEqual(receipt["授权截止"], "2026-12-15T12:00:00")
        self.assertFalse(receipt["是否离岸"])

    def test_expired_permit_blocks_receipt(self) -> None:
        self.bs.create_permit(
            {"项目ID": 4, "授权截止": "2026-11-29T16:00:00", "是否离岸": True},
            moment=datetime(2026, 11, 29, 15, 0),
        )
        with self.assertRaises(self.BorrowError) as ctx:
            self.bs.issue_receipt(
                project_id=4, report_id=4, borrower="借阅人甲", moment=self.t1650
            )
        self.assertEqual(ctx.exception.code, "PERMIT_NOT_FOUND")

    def test_offshore_after_17h_cannot_issue_receipt(self) -> None:
        self.bs.create_permit(
            {"项目ID": 4, "授权截止": "2026-12-31T18:00:00", "是否离岸": True},
            moment=self.t1650,
        )
        with self.assertRaises(self.BorrowError) as ctx:
            self.bs.issue_receipt(
                project_id=4, report_id=4, borrower="借阅人甲", moment=self.t1701
            )
        self.assertEqual(ctx.exception.code, "RECEIPT_EXPIRED")

    # ------------------------------------------------------------ 回执与归档
    def test_archive_borrow_issues_receipt_and_marks_borrowed(self) -> None:
        self.freeze_clock(self.t1650)
        self.bs.create_permit(
            {"项目ID": 4, "授权截止": "2026-12-31T18:00:00", "是否离岸": True},
            moment=self.t1650,
        )
        entry, message = self.archive_service.run_action(
            4, "借阅登记", {"借阅人": "借阅人甲"}
        )
        self.unfreeze_clock()
        self.assertIsNotNone(entry)
        self.assertEqual(entry["status"], "已借阅")
        self.assertEqual(entry["关联项目ID"], 4)
        self.assertEqual(entry["关联报告ID"], 4)
        self.assertIn("HZ-", entry["回执编号"])
        self.assertIn("报告借阅回执", message)
        receipt = self.bs.list_receipts(project_id=4)[0]
        self.assertEqual(receipt["项目ID"], 4)
        self.assertEqual(receipt["报告ID"], 4)
        self.assertEqual(receipt["报告编号"], "R-12")
        self.assertEqual(receipt["可借章节"], ["第1章", "第2章"])

    def test_archive_borrow_without_identity_rejected(self) -> None:
        from app.store import store

        with store.edit("data_archive"):
            row = store.find("data_archive", 1)
            row.pop("关联项目ID", None)
            row.pop("关联报告ID", None)
        entry, message = self.archive_service.run_action(
            1, "借阅登记", {"借阅人": "借阅人甲"}
        )
        self.assertIsNone(entry)
        self.assertIn("项目ID与报告ID", message)

    def test_receipt_rejects_report_from_other_project(self) -> None:
        self.bs.create_permit(
            {"项目ID": 4, "授权截止": "2026-12-31T18:00:00", "是否离岸": True},
            moment=self.t1650,
        )
        with self.assertRaises(self.BorrowError) as ctx:
            self.bs.issue_receipt(
                project_id=4, report_id=5, borrower="借阅人甲", moment=self.t1650
            )
        self.assertEqual(ctx.exception.code, "REPORT_PROJECT_MISMATCH")

    def test_receipt_rejects_archive_pointing_elsewhere(self) -> None:
        self.bs.create_permit(
            {"项目ID": 4, "授权截止": "2026-12-31T18:00:00", "是否离岸": True},
            moment=self.t1650,
        )
        with self.assertRaises(self.BorrowError) as ctx:
            self.bs.issue_receipt(
                project_id=4, report_id=4, borrower="借阅人甲",
                archive_id=5, moment=self.t1650,
            )
        self.assertEqual(ctx.exception.code, "RECEIPT_PROJECT_MISMATCH")

    # ------------------------------------------------------------ 调卷身份核对
    def _prepare_offshore_retrieval(self):
        permit = self.bs.create_permit(
            {"项目ID": 4, "授权截止": "2026-12-31T18:00:00", "是否离岸": True},
            moment=self.t1650,
        )
        receipt = self.bs.issue_receipt(
            project_id=4, report_id=4, borrower="借阅人甲", moment=self.t1650
        )
        retrieval = self.bs.open_retrieval(
            receipt_id=receipt["id"], project_id=4, report_id=4,
            reader="借阅人甲", moment=self.t1650,
        )
        return permit, receipt, retrieval

    def test_same_code_projects_cannot_cross_retrieve(self) -> None:
        # 项目4与项目5同编号 R-12，各自有同编号 R-12 报告。
        _permit, receipt, retrieval = self._prepare_offshore_retrieval()
        # 开卷层面：同回执不能用于项目5。
        with self.assertRaises(self.BorrowError) as ctx:
            self.bs.open_retrieval(
                receipt_id=receipt["id"], project_id=5, report_id=5,
                reader="借阅人甲", moment=self.t1652,
            )
        self.assertEqual(ctx.exception.code, "RECEIPT_PROJECT_MISMATCH")
        # 读取层面：同回执调卷中改读项目5的 R-12 被拒绝。
        with self.assertRaises(self.BorrowError) as ctx:
            self.bs.read_chapter(
                retrieval_id=retrieval["id"], chapter="第2章",
                project_id=5, report_id=5, moment=self.t1652,
            )
        self.assertEqual(ctx.exception.code, "RECEIPT_PROJECT_MISMATCH")
        # 同项目但换报告 id 同样拒绝。
        with self.assertRaises(self.BorrowError) as ctx:
            self.bs.read_chapter(
                retrieval_id=retrieval["id"], chapter="第2章",
                project_id=4, report_id=5, moment=self.t1652,
            )
        self.assertEqual(ctx.exception.code, "RECEIPT_REPORT_MISMATCH")
        # 被拒绝后没有产生任何交付记录。
        view = self.bs.get_retrieval(retrieval["id"], moment=self.t1652)
        self.assertEqual(view["已取章节"], [])

    def test_expired_receipt_cannot_open_but_history_remains(self) -> None:
        _permit, receipt, retrieval = self._prepare_offshore_retrieval()
        self.bs.read_chapter(
            retrieval_id=retrieval["id"], chapter="第1章", moment=self.t1650
        )
        # 17:01 发起新的调卷 -> 已过期。
        with self.assertRaises(self.BorrowError) as ctx:
            self.bs.open_retrieval(
                receipt_id=receipt["id"], project_id=4, report_id=4,
                reader="借阅人甲", moment=self.t1701,
            )
        self.assertEqual(ctx.exception.code, "RECEIPT_EXPIRED")
        # 边界语义：授权有效到 17:00，17:00 整点受理的新回执仍可开卷。
        boundary_receipt = self.bs.issue_receipt(
            project_id=4, report_id=4, borrower="借阅人甲", moment=self.t1700
        )
        boundary_retrieval = self.bs.open_retrieval(
            receipt_id=boundary_receipt["id"], project_id=4, report_id=4,
            reader="借阅人甲", moment=self.t1700,
        )
        self.assertEqual(boundary_retrieval["有效期状态"], "有效")
        # 过期回执仍可查原受理时间与报告身份。
        old = self.bs.get_receipt(receipt["id"], moment=self.t1701)
        self.assertEqual(old["有效期状态"], "已过期")
        self.assertEqual(old["受理时间"], "2026-11-29T16:50:00")
        self.assertEqual(old["报告ID"], 4)
        self.assertEqual(old["报告编号"], "R-12")
        self.assertEqual(old["项目ID"], 4)
        # 16:50 受理的调卷仍在借阅历史里。
        history = self.bs.list_retrievals(receipt_id=receipt["id"], moment=self.t1701)
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["开卷时间"], "2026-11-29T16:50:00")
        self.assertEqual(history[0]["已取章节"], ["第1章"])

    def test_expired_retrieval_blocks_undelivered_but_keeps_delivered(self) -> None:
        _permit, _receipt, retrieval = self._prepare_offshore_retrieval()
        self.bs.read_chapter(
            retrieval_id=retrieval["id"], chapter="第1章", moment=self.t1650
        )
        with self.assertRaises(self.BorrowError) as ctx:
            self.bs.read_chapter(
                retrieval_id=retrieval["id"], chapter="第2章", moment=self.t1701
            )
        self.assertEqual(ctx.exception.code, "RECEIPT_EXPIRED")
        view = self.bs.get_retrieval(retrieval["id"], moment=self.t1701)
        self.assertEqual(view["已取章节"], ["第1章"])
        self.assertEqual(view["未交付章节"], ["第2章"])

    # ------------------------------------------------------------ 交接场景
    def test_handover_continues_in_flight_retrieval(self) -> None:
        permit, _receipt, retrieval = self._prepare_offshore_retrieval()
        # 16:50 已取第1章。
        first = self.bs.read_chapter(
            retrieval_id=retrieval["id"], chapter="第1章", moment=self.t1650
        )
        self.assertEqual(first["已取章节"], ["第1章"])
        self.assertEqual(first["未交付章节"], ["第2章"])
        # 16:55 负责人交接。
        handover = self.bs.handover(
            permit["id"], "林工", moment=self.t1655, reason="负责人轮换"
        )
        self.assertEqual(handover["当前负责人"], "林工")
        self.assertEqual(handover["交接记录"][0]["原负责人"], "张工")
        self.assertEqual(len(handover["受影响调卷"]), 1)
        # 项目登记同步更换负责人。
        from app.store import store

        self.assertEqual(store.find("project_register", 4)["项目负责人"], "林工")
        # 借阅人从原请求继续核对第2章。
        second = self.bs.read_chapter(
            retrieval_id=retrieval["id"], chapter="第2章", moment=self.t1655
        )
        self.assertTrue(second["可否读取"])
        self.assertEqual(second["已取章节"], ["第1章", "第2章"])
        self.assertEqual(second["未交付章节"], [])
        self.assertTrue(second["权限冲突"])
        self.assertEqual(second["接续负责人"], "林工")
        self.assertEqual(second["批准负责人"], "张工")
        self.assertIn("林工", second["接续提示"])
        # 调卷详情可说明由谁批准、已取章节、未交付章节。
        detail = self.bs.get_retrieval(retrieval["id"], moment=self.t1655)
        self.assertEqual(detail["批准负责人"], "张工")
        self.assertEqual(detail["接续负责人"], "林工")
        self.assertEqual(detail["已取章节"], ["第1章", "第2章"])
        self.assertEqual(detail["未交付章节"], [])
        self.assertEqual(len(detail["交付记录"]), 2)

    def test_handover_without_in_flight_retrieval(self) -> None:
        permit = self.bs.create_permit(
            {"项目ID": 4, "授权截止": "2026-12-31T18:00:00", "是否离岸": True},
            moment=self.t1650,
        )
        handover = self.bs.handover(permit["id"], "林工", moment=self.t1655)
        self.assertEqual(handover["受影响调卷"], [])
        with self.assertRaises(self.BorrowError) as ctx:
            self.bs.handover(permit["id"], "林工", moment=self.t1659)
        self.assertEqual(ctx.exception.code, "HANDOVER_SAME_OWNER")

    def test_close_retrieval_keeps_delivered_records(self) -> None:
        _permit, _receipt, retrieval = self._prepare_offshore_retrieval()
        self.bs.read_chapter(
            retrieval_id=retrieval["id"], chapter="第1章", moment=self.t1650
        )
        closed = self.bs.close_retrieval(retrieval["id"], moment=self.t1659)
        self.assertEqual(closed["状态"], "已结束")
        self.assertIsNotNone(closed["结束时间"])
        self.assertEqual(closed["已取章节"], ["第1章"])
        self.assertEqual(closed["未交付章节"], ["第2章"])
        # 结束后不能再读。
        with self.assertRaises(self.BorrowError) as ctx:
            self.bs.read_chapter(
                retrieval_id=retrieval["id"], chapter="第2章", moment=self.t1659
            )
        self.assertEqual(ctx.exception.code, "RETRIEVAL_CLOSED")
        # 记录仍保留在借阅历史。
        history = self.bs.list_retrievals(moment=self.t1701)
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["已取章节"], ["第1章"])

    def test_repeat_read_is_idempotent(self) -> None:
        _permit, _receipt, retrieval = self._prepare_offshore_retrieval()
        self.bs.read_chapter(
            retrieval_id=retrieval["id"], chapter="第1章", moment=self.t1650
        )
        again = self.bs.read_chapter(
            retrieval_id=retrieval["id"], chapter="第1章", moment=self.t1652
        )
        self.assertTrue(again["本次是否重复读取"])
        self.assertEqual(again["已取章节"], ["第1章"])
        self.assertEqual(len(again["交付记录"]), 1)

    def test_chapter_outside_receipt_scope_rejected(self) -> None:
        _permit, _receipt, retrieval = self._prepare_offshore_retrieval()
        with self.assertRaises(self.BorrowError) as ctx:
            self.bs.read_chapter(
                retrieval_id=retrieval["id"], chapter="第9章", moment=self.t1652
            )
        self.assertEqual(ctx.exception.code, "CHAPTER_NOT_IN_RECEIPT")

    def test_open_retrieval_returns_existing_in_flight(self) -> None:
        _permit, receipt, retrieval = self._prepare_offshore_retrieval()
        again = self.bs.open_retrieval(
            receipt_id=receipt["id"], project_id=4, report_id=4,
            reader="借阅人甲", moment=self.t1652,
        )
        self.assertEqual(again["id"], retrieval["id"])
        self.assertEqual(len(self.bs.list_retrievals(receipt_id=receipt["id"])), 1)


if __name__ == "__main__":
    unittest.main()
