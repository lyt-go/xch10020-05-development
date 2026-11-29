# 岩土工程勘察数据管理系统

岩土工程师、钻探技师和试验员共同管理勘察钻孔数据，记录岩土样品试验结果，核验地层分层后按勘察规范编制报告。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/views/BorrowCenter.vue       报告借阅与调卷工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/routers/borrow.py    报告借阅域接口（权限/回执/调卷/交接）
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/borrow_service.py  借阅权限、回执、调卷、交接规则
│   ├── app/borrow_registry.py   借阅域持久化（permit/receipt/retrieval）
│   ├── app/services/base.py     共享服务骨架
│   ├── app/store.py          SQLite 数据仓库与示例数据
│   └── tests/                借阅域验收测试（unittest）
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 项目登记 | `project_register` | 勘察项目 | 项目编号、项目名称、工程地点 |
| 钻孔记录 | `borehole_record` | 钻孔档案 | 钻孔编号、所属项目、钻孔深度 |
| 地层划分 | `stratum_layer` | 地层记录 | 所属钻孔、层序编号、层底深度 |
| 土样采集 | `soil_sample` | 土样档案 | 样品编号、取样钻孔、取样深度 |
| 室内试验 | `lab_test` | 试验记录 | 试验编号、样品编号、试验项目 |
| 原位测试 | `in_situ_test` | 测试记录 | 测试编号、测试钻孔、测试类型 |
| 岩样鉴定 | `rock_sample` | 岩样档案 | 岩样编号、取样钻孔、岩石名称 |
| 水文观测 | `groundwater_obs` | 水文记录 | 钻孔编号、初见水位、稳定水位 |
| 钻探日志 | `drilling_log` | 钻探记录 | 钻孔编号、钻进回次、进尺深度 |
| 测绘布点 | `survey_point` | 测点档案 | 测点编号、所属项目、坐标X |
| 剖面图编绘 | `profile_section` | 剖面资料 | 剖面编号、所属项目、剖面起点 |
| 承载力分析 | `bearing_capacity` | 分析结果 | 分析对象、持力层深度、承载力特征值 |
| 物探测试 | `seismic_survey` | 物探数据 | 测线编号、测试方法、测线长度 |
| 参数统计 | `parameter_stat` | 统计成果 | 统计范围、参数名称、样本数量 |
| 勘察报告 | `survey_report` | 报告编制 | 报告编号、所属项目、报告章节 |
| 质量审查 | `quality_check` | 审查记录 | 审查对象、审查类型、审查标准 |
| 仪器标定 | `equipment_calib` | 标定记录 | 仪器名称、仪器编号、标定日期 |
| 数据归档 | `data_archive` | 归档档案 | 归档对象、归档类型、数据量 |

## 报告借阅与调卷

数据归档的「借阅登记」不再只改变档案状态，受理时必须核对**项目借阅权限**并签发
**报告借阅回执**；后续调卷按「项目身份 + 授权期限 + 回执」三重核对报告能否下载。

领域对象（存于 SQLite `borrow_registry` 表，前端入口「报告借阅与调卷」）：

| 对象 | 含义 | 关键约束 |
| --- | --- | --- |
| 项目借阅权限 `permit` | 项目身份、授权期限、是否离岸、批准/当前负责人、交接记录 | 按项目 id 授权；同编号项目身份独立 |
| 报告借阅回执 `receipt` | 绑定归档所指项目 id 与报告 id，含受理时间、授权截止、可借章节 | 两个项目同号也不能互相调卷；过期后原受理时间与报告身份仍可查 |
| 调卷请求 `retrieval` | 一次开卷，含已取章节、未交付章节、批准与接续负责人 | 离岸项目一次借阅有效到当日 17:00 |

规则要点：

- 离岸项目回执授权截止取「受理当日 17:00」与权限截止的较早者；17:00 后不能开启新调卷。
- 回执按项目 id / 报告 id 绑定，同一回执读取其他项目同编号报告返回 `RECEIPT_PROJECT_MISMATCH`。
- 调卷进行中负责人交接不打断原请求：已取章节保留，借阅人按原调卷号继续读取，
  响应给出原批准负责人与接续负责人；调卷详情可说明批准人、已取与未交付章节。
- 调卷结束或授权过期后，已取章节与交付记录仍保留在借阅历史。
- 验收时钟可用环境变量 `WORKBENCH_NOW=2026-11-29T16:50:00` 固定，库路径用 `WORKBENCH_DB` 指定。

接口前缀 `/api/borrow`：`permits`、`permits/{id}/handover`、`receipts`、
`retrievals`、`retrievals/{id}/chapters`、`retrievals/{id}/close`，
业务拒绝返回 `{ ok:false, code, message }`。

后端测试（仅依赖标准库 unittest）：

```bash
cd backend
.venv/bin/python -m unittest discover -s tests -v
```

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。
