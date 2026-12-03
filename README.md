# 岩土工程勘察数据管理系统

岩土工程师、钻探技师和试验员共同管理勘察钻孔数据，记录岩土样品试验结果，核验地层分层后按勘察规范编制报告。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台（水文页内嵌观测编录台、钻孔页内嵌封孔核验）
│   ├── src/views/ObsWorkflowPage.vue    /obs-workflow 独立观测编录复测封孔工作台
│   ├── src/obs/              观测闭环专属组件与 API 封装（ObsConsole/RecheckPanel/ReceiptPanel/SealingConsole）
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py          通用查询/导出/登记/动作接口
│   ├── app/routers/obs_workflow.py     观测筛选/编录回执/复测流转/封孔核验接口（/api/obs/*，先于通用路由注册）
│   ├── app/obsflow/         观测闭环领域服务、独立工作流库与 K12/G7 场景种子
│   ├── app/services/<key>.py    每个模块独立领域逻辑（水文/钻孔动作已桥接观测闭环）
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据（SQLite 持久化）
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

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 观测筛选—跨页选择—编录回执—复测交回—封孔闭环

针对“工长按一口钻孔和观测日期范围挑待复测记录、跨页保持选择、编录提交出观测选择回执、
复测凭据核准/交回/送达、封孔入口核对原编录是否真正采用已核复测”的完整链路，
新增了独立工作流（`app/obsflow/` + `frontend/src/obs/`），并与通用水文观测/钻孔记录页面打通。

### 演练场景（启动即幂等播种，`POST /api/obs/reset` 可还原）

| 坐标 | 数据 | 用途 |
| --- | --- | --- |
| K12 孔 | 7 条观测（2026-11-05 ~ 11-20），`size=5` 时正好两页；第 2 页含异常凭据 **G7**（稳定水位 3.15m，异常偏高） | 主流程孔；G7 跨页选中后由另一人复测生成独立凭据 **G7-R**（默认复测结果 8.88m） |
| K13 孔 | 同期数据与 `K13-G2 → K13-G2-R` 已核准/交回/送达/采用/封孔全链路 | 跨孔诱饵：K13 的复测不能补 K12 的封孔 |
| K11 孔 | 历史编录 `BL-K11-20261021-01` + 已确认回执 `OBSRCP-K11-20261021-01`（G01/G02，含观测日期与采用结果） | 按原回执核对历史编录 |

### 前端入口

- 侧边栏「水文观测」(`/groundwater_obs`)：页面顶部嵌入 `ObsConsole` —— 钻孔+日期范围筛选、
  真实分页（默认 5 条/页，排序固定为观测日期+id，翻页不漂移）、按**凭据编号**的跨页选择
  （模块级单例 + localStorage 保持）、选择有效性/退出原因核对、登记采用、提交回执、
  冲突后“保留其他已选改采复测凭据并重新确认”、复测流转操作、回执归档核对。
- 侧边栏「钻孔记录」(`/borehole_record`)：嵌入 `SealingConsole`（默认 K12）——
  封孔预检逐项给出 `ok/阻断码/文案/补办指引`，通过后执行封孔并出具关联当次观测回执的封孔回执。
- 侧边栏「观测编录台」(`/obs-workflow`)：同一页面串联两个控制台，适合完整演练。

### 后端接口（前缀 `/api/obs`，路由先于 `/api/{module}` 注册）

| 方法与路径 | 说明 |
| --- | --- |
| `GET /context` | 演练坐标、各孔观测/编录/封孔概况、事件流 |
| `POST /reset` | 还原 K12/K13/K11 场景到初始状态 |
| `GET /observations?borehole=&date_from=&date_to=&page=&size=&selected=` | 稳定分页候选；每条带 `valid/reason_code/exit_reason/replacement` |
| `POST /selection/inspect` | 核对一组凭据当前仍有效项与每项退出原因 |
| `POST /compilations` / `GET /compilations/{no}` | 创建编录单并登记**具体凭据** / 编录详情（含历次回执与选择有效性） |
| `POST /compilations/{no}/adopt` | 编录员采用凭据（重复凭据幂等跳过；跨孔/超日期范围拒绝） |
| `POST /compilations/{no}/submit` | 提交并出具观测选择回执；冲突时 `review_required=true` + `conflicts` |
| `POST /compilations/{no}/reconfirm` | 调整冲突凭据（可保留其他已选）后重新确认出回执 |
| `GET /receipts` / `GET /receipts/{no}` | 回执清单 / 按原回执核对观测日期与采用的实际结果快照 |
| `GET /rechecks?borehole=` / `POST /rechecks` | 复测单列表 / 执行复测并确认（生成 G7-R 类新凭据，旧凭据标记 `superseded`） |
| `POST /rechecks/{rc}/approve` | 现场复测负责人核准（仅核准） |
| `POST /rechecks/{rc}/return` | 正式交回原编录（不自动改写编录采用项） |
| `POST /rechecks/{rc}/delivery` `{delivered:false|true}` | 封孔端送达确认：签收或记录“确认没送达” |
| `GET /sealing/{borehole}/precheck` | 封孔核验：异常关注项、复测执行/核准/交回/送达、**本孔最新回执是否已确认采用本孔复测凭据**、跨孔隔离、补办指引 |
| `POST /sealing/{borehole}/execute` | 核验通过才封孔；封孔回执 `SEAL-...` 关联观测回执号与全部实际观测快照 |

关键不变量：同一凭据（同一观测）在一次编录中只计一次（重复返回 409 `duplicate_credential`）；
候选与采用严格限定本孔与日期范围（复测凭据经原凭据链判定范围）；
“已核准未交回”阻断码 `concern_G7_returned`，“交回但未送达”阻断码 `concern_G7_delivered`，
“回执仍用旧 G7/须复核”阻断码 `concern_G7_adopted`；通用 `POST /api/borehole_record/{id}/actions`
的 `执行封孔` 与 `POST /api/groundwater_obs/{id}/actions` 的 `复测水位`/`标记异常`
也桥接到同一套守卫与流转（并修复了水文“标记异常”在事务内嵌套写钻孔库导致 `database is locked` 的问题）。

