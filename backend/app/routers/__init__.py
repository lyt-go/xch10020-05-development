"""业务路由汇总：通用模块资源路由与报告借阅域路由。"""
from __future__ import annotations

from app.routers import borrow, resource

ROUTERS = [borrow, resource]
