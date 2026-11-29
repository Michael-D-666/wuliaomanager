# 物料/借还管理系统 后端接口文档

Flask 3 + Flask-SQLAlchemy(SQLAlchemy 2.x) + PyJWT(HS256) + SQLite 实现，源码在 `backend/`。

- 启动：`backend\.venv\Scripts\python.exe backend\run.py`（http://127.0.0.1:5000）
- 建库/演示数据：`cd backend && .venv\Scripts\python.exe -m seed`，重置加 `--reset`
- 测试：`backend\.venv\Scripts\python.exe -m pytest backend -q`
- 空库首次启动会自动写入种子数据（`AUTO_SEED=1`）；`FRONTEND_DIST` 目录存在时同时托管前端并对非 `/api` 路径回退 `index.html`

## 1. 全局约定

| 项目 | 说明 |
|---|---|
| 鉴权 | 请求头 `Authorization: Bearer <token>`；token 为 JWT HS256，payload `{uid, exp}`，有效期 `TOKEN_TTL_HOURS`（默认 12 小时） |
| 列表分页 | query `page`（默认 1）、`page_size`（默认 20，上限 500），返回 `{items, total, page, page_size}` |
| 时间格式 | 所有时间字段均为字符串 `YYYY-MM-DD HH:MM:SS` |
| 错误响应 | HTTP 4xx/5xx + `{code, message, extra}`；`extra` 无附加信息时返回 `null` |
| 成功响应 | 直接返回业务 JSON（无 code/message 包装） |
| 编码 | UTF-8、`ensure_ascii=False`（JSON 中文不转义） |
| CORS | 对 `/api/*` 开放 |

常见错误码：`401 unauthorized/token_expired/bad_credentials`、`403 forbidden`、`404 not_found`、`400 gaps/bad_qty/bad_status/not_enough/over_limit/sn_exists/sn_mismatch/reason_required`。

## 2. 鉴权

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/auth/login` | 入参 `{username,password}`，返回 `{token, user:{id,username,name,role,role_label,dept_name,email,projects:[{id,code,name,is_pm}]}}`；密码错误 401，账号停用 403 |
| GET | `/api/auth/me` | 返回 `{user}`（结构同上） |
| POST | `/api/auth/logout` | 返回 `{ok:true}` |
| POST | `/api/auth/password` | 入参 `{old_password,new_password}`（新密码≥6 位），返回 `{ok:true}` |

## 3. 元数据

- `GET /api/meta` → `{projects:[{id,code,name,status,dept_name,is_pm,is_member}], departments:[{id,name,code,leader,active}], params:{return_timeout_days,remind_interval_days,dashboard_refresh_seconds,server_time}, roles:[{value,label}], statuses:[{value,label}], sn_statuses:[{value,label}], txn_types:[{value,label}]}`
- `GET /api/projects` → 与 `meta.projects` 相同的**数组**（admin 返回全部项目，其他人仅参与项目）

## 4. 借还单据

### 4.1 列表 `GET /api/requests`

query：`scope=mine|project|todo_lend|todo_return|processed`（默认 `mine`）、`status`（可逗号分隔）、`project_id`、`keyword`（单据号/申请人姓名/用途）、`page`、`page_size`。

scope 口径：

| scope | 范围 |
|---|---|
| `mine` | 我发起的单据 |
| `project` | 指定 project_id 的项目单据（需为项目成员；admin 不限）；不传 project_id 时按可见项目汇总 |
| `todo_lend` | 我负责项目（admin 为全部项目）中仍可借出的单据：`status∈{pending,partial_lent}` 且存在未借出数量 |
| `todo_return` | 我负责项目中已报还料待确认的单据：`status∈{pending_return,partial_returned}` |
| `processed` | 我（作为 PM）处理过的单据（`processed_by`） |

分页项字段：`{id,doc_no,project_id,project_name,applicant_name,applicant_dept,status,status_label,total_apply_qty,total_lent_qty,total_returned_qty,open_qty,submitted_at,processed_at,borrow_days,purpose}`（另含 `applicant_id/processor_name/timeout_at/remark/reject_reason/return_notice_at/remind_count/last_remind_at/created_at` 等辅助字段）。

### 4.2 详情 `GET /api/requests/{id}`

上述字段（含 `items`）+ `items:[{id,material_id,pn,name,spec,unit,sn_managed,apply_qty,lent_qty,notice_qty,returned_qty,owed_qty,sns:[],note}]` + `return_records:[{doc_no,operator_name,created_at,items:[{pn,qty,sns}]}]` + `logs:[{action,user_name,detail,created_at}]`。

可见范围：申请人本人、本项目 PM、管理员；其余 403。

### 4.3 提交申请 `POST /api/requests`

入参 `{project_id, purpose, remark, items:[{material_id, apply_qty}], submit:true}`，返回详情。

校验（任一行不满足即整体拒绝、不建单，返回 `400`）：

```json
{"code":"gaps","message":"申请数量校验未通过，请调整数量后重新提交",
 "extra":{"gaps":[{"material_id":1,"pn":"PN-MB-001","need":9,"available":6,"list_remain":6,"reason":"额度不足"}]}}
```

- `reason="额度不足"`：料号不在项目清单/清单数量为 0，或 `在借数量 + 本次数量 > 清单数量`
- `reason="库存不足"`：可借数量不足（SN 物料按本项目该料号在库 SN 数量计）
- 其他：非项目成员 403、项目非 active 400、`apply_qty<=0` 400

同一料号多行申请会自动合并为一行。`submit:false` 时保存为草稿（`draft`）。

### 4.4 撤回 `POST /api/requests/{id}/withdraw` → `{ok:true}`

仅申请人本人；`total_lent==0` 且状态 `pending/partial_lent` → `cancelled`；已借出则 400「已借出部分需走归还流程」。

### 4.5 确认借出 `POST /api/requests/{id}/lend`

入参 `{idempotency_key, items:[{item_id, qty, sns:[]}]}` → `{request:详情}`。仅本项目 PM/admin。

- 状态必须为 `pending/partial_lent` 且存在未借出量；每行 `0<qty<=apply-lent`
- SN 物料：`sns` 数量必须等于 `qty`、不重复、属于本项目该料号且在库
- 库存使用条件更新（`available>=qty`），任一行 `rowcount==0` 或 SN 条件更新失败 → **整单回滚**，返回 `400 extra.gaps`（`reason="库存不足"`、`available` 为当时可借数量）
- 写 `StockTxn(type=lend)`；更新 `lent_qty/sns`；首次写 `processed_by/processed_at`
- 全行 `lent==apply` → `lent`，否则 `partial_lent`；通知申请人
- `idempotency_key` 命中「动作+单据+操作人+明细指纹」时直接返回上次结果（不重复扣减）

### 4.6 拒绝 `POST /api/requests/{id}/reject`

入参 `{reason}`（必填）→ `{ok:true}`。仅本项目 PM/admin；状态 `pending/partial_lent` 且存在未借出量 → `rejected`；库存不变；写日志并通知申请人。

### 4.7 还料告知 `POST /api/requests/{id}/notice-return`

入参 `{items:[{item_id, qty, sns:[]}]}` → `{ok:true}`。仅申请人本人；状态限 `lent/partial_lent/pending_return/partial_returned`；每行 `0<qty<=owed_qty`；SN 物料 `sns` 取自该行已借出且未归还的 SN（数量必须等于 `qty`）。成功后状态 → `pending_return`，写 `return_notice_at`，**不改库存**，通知 PM。

### 4.8 确认归还 `POST /api/requests/{id}/return`

入参 `{idempotency_key, items:[{item_id,qty,sns:[]}]}` → `{request:详情}`。仅本项目 PM/admin，存在 `owed_qty>0` 的行。

- 一律全额入账：条件更新 `borrowed-=q, available+=q`（`borrowed>=q`），SN → `in_stock` 并清空 holder/doc_no，写 `StockTxn(type=return)`，`returned_qty+=q`
- 不做验收：无 `result`/`reason`/`reason_type`/外观等字段（系统不涉及检修，历史 `fail` 分支已删除）
- 每次操作写 `ReturnRecord`+`ReturnItem`（单号 `RT...`）
- 状态：全行 `owed==0` 且 `open_qty==0` → `returned`；全行 `owed==0` 但仍有未借出 → `partial_lent`；否则 `partial_returned`
- 通知申请人；支持幂等键

### 4.9 `GET /api/requests/{id}/sns`

→ `[{item_id, material_id, pn, sns:[{id, sn}]}]`，`sns` 为该料号当前在本项目**在库**的序列号（非 SN 物料为空数组）。

### 4.10 `GET /api/my/borrowings`

→ `[{id,item_id,doc_no,project_name,pn,name,owed_qty,sns:[],borrowed_at,borrow_days,status,status_label,remind_count,can_notice}]`（`id` 为单据 id，`item_id` 为明细 id，供还料告知使用）。

## 5. 库存与单据

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/stock?project_id=&keyword=&category=` | **数组**，项字段 `{id,project_id,pn,name,category,spec,unit,sn_managed,list_qty,total_qty,available_qty,borrowed_qty,remain_list_qty,usage,note,in_stock_sn}`（另含 `material_id/project_name`）；`id` 用于清单行的 PUT/DELETE |
| GET | `/api/sn?project_id=&material_id=&status=&keyword=&page=` | 分页 `{id,sn,pn,name,status,status_label,holder_name,doc_no,note}` |
| GET | `/api/materials` | 物料字典数组 `{id,pn,name,category,spec,unit,sn_managed}` |
| POST | `/api/inbound` | `{project_id,source,remark,items:[{material_id,qty,sns:[]}]}` → `{order:{id,doc_no,project_id,source,operator_name,created_at,items:[{pn,qty,sns}]}}`；PM/admin |
| GET | `/api/inbound?project_id=&page=` | 入库单分页（含 items） |
| POST | `/api/bom/import` | multipart：`project_id` + `file`（CSV，表头 `料号,物料名称,类别,规格,单位,是否按序列号管理,数量,用途,备注`）→ `{created,updated,skipped,errors:[{line,pn,message}],changes:[{pn,action,before_qty,after_qty}]}`；料号不存在则新建字典；`是/否` 控制 SN 管理；减量违规的行进入 `errors` 并计入 `skipped` |
| GET | `/api/bom/template` | CSV 下载（UTF-8 BOM + 1 行示例） |
| POST | `/api/bom` | `{project_id,material_id,list_qty,usage,note}` → 清单行 |
| PUT | `/api/bom/{id}` | 改 `list_qty/usage/note`；`list_qty < 在借数量` 或（`bom_limit_enforce=1` 时）`list_qty < 账面总量` → `400 extra.rows` |
| DELETE | `/api/bom/{id}` | 有在借或账面总量 >0 时 `400 extra.rows` |
| GET | `/api/bom/changes?project_id=` | 清单变更记录数组 `{pn,name,action,before_qty,after_qty,operator_name,remark,created_at}`（最近 200 条） |
| POST | `/api/adjustments` | `{project_id,material_id,qty,direction:"in"\|"out",reason,ref_txn_id?,sn?}` → 调整单；`reason` 必填；有 `ref_txn_id` 记 `reverse` 否则 `adjust`；`out` 受 `available` 条件更新约束 |
| GET | `/api/adjustments?project_id=&page=` | 分页 `{doc_no,project_name,pn,name,direction,qty,reason,operator_name,created_at}` |
| GET | `/api/txns?project_id=&material_id=&txn_type=&doc_no=&date_from=&date_to=&page=&page_size=` | 分页流水 `{id,doc_no,pn,name,sn,txn_type,txn_type_label,qty,before_total,after_total,before_available,after_available,before_borrowed,after_borrowed,operator_name,remark,created_at}` |

清单行/入库/调整/物料字典均按项目隔离校验：非项目成员读 403，非项目 PM 写 403。

## 6. 看板（只读）

- `GET /api/dashboard/personal` → `{as_of,refresh_seconds,cards:{pending_count,notice_pending_count,borrowed_qty,material_kinds,max_borrow_days},borrowings:[{id,doc_no,pn,owed_qty,borrowed_at,borrow_days,status_label}],trend:[{date,lend,return}],pending:[{id,doc_no,pn,apply_qty,submitted_at,status_label}]}`
- `GET /api/dashboard/project?project_id=` → `{as_of,refresh_seconds,project:{id,name},inventory:{material_kinds,total_qty,available_qty,borrowed_qty},todo:{pending_lend,pending_return,overdue},longest:[{doc_no,applicant_name,pn,borrowed_at,days}],trend:[...],sn_dist:{in_stock,borrowed,repair}}`，仅本项目 PM/admin
- `GET /api/dashboard/global` → `{as_of,refresh_seconds,totals:{projects,materials,sns,borrowed_qty},ranking:[{project_id,project_name,borrowed_qty,list_usage_rate,pending_count,timeout_count}]}`，仅 admin

口径说明：`personal.cards.pending_count` 等于 `GET /api/requests?scope=mine&status=pending` 的 `total`；`project.todo.pending_lend` 等于 `scope=todo_lend` 的 `total`；`borrowed_qty` 为未结清在借数量之和；`trend` 为近 30 天借出/归还**流水条数**；`list_usage_rate` 为百分比数值（在借/清单数量×100，保留 1 位小数）。

## 7. 报表（`export=1` 时返回 `text/csv` 附件，UTF-8 BOM）

- `GET /api/reports/borrow-detail?project_id=&export=1` → `[{doc_no,applicant_name,dept_name,project_name,pn,name,qty,borrowed_at,days,pm_name}]`（`qty` 为未归还数量）
- `GET /api/reports/aging?project_id=&by=person|material` → by=person：`[{name,dept_name,qty,max_days,doc_count}]`；by=material：`[{pn,name,qty,max_days,doc_count}]`
- `GET /api/reports/summary?project_id=` → `{stock:[{pn,name,total_qty,available_qty,borrowed_qty,list_qty}],trend:[{date,lend,return}]}`

非管理员访问报表时只统计自己可见范围内的数据（员工仅本人单据）。

## 8. 管理端（仅 admin，403 forbidden）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/admin/users?page=&keyword=` | 分页用户 |
| POST | `/api/admin/users` | `{username,password,name,role,dept_id,email,active}` |
| PUT | `/api/admin/users/{id}` | 同上（`password` 可选，用于重置） |
| GET/POST/PUT | `/api/admin/departments[/{id}]` | `{name,code,leader,active}`，部门编码唯一 |
| GET | `/api/admin/projects` | `[{id,code,name,status,dept_name,pm_names,member_count}]` |
| POST | `/api/admin/projects` | `{code,name,dept_id,status,start_date,end_date,pm_ids:[]}` |
| PUT | `/api/admin/projects/{id}` | 同上（不含 `pm_ids`） |
| GET | `/api/admin/projects/{id}/members` | `[{user_id,name,username,dept_name,is_pm}]` |
| POST | `/api/admin/projects/{id}/members` | `{user_id,is_pm}`（已存在则更新 `is_pm`） |
| DELETE | `/api/admin/projects/{id}/members/{user_id}` | `{ok:true}` |
| GET | `/api/admin/params` | `[{key,value,label,description}]` |
| PUT | `/api/admin/params` | `{key:value,...}`，返回最新参数列表 |
| GET | `/api/admin/logs?user_id=&action=&date_from=&date_to=&page=` | 操作日志分页 |
| POST | `/api/admin/jobs/run` | `{job:"timeout"|"in_borrow_remind"|"return_remind"|"all"}` → `{job,affected}`（`all` 额外返回 `detail:{timeout,in_borrow_remind,return_remind}`） |
| GET | `/api/admin/jobs/logs` | 最近 50 条定时任务执行记录 `{items:[{id,job,affected,detail,created_at}],total}` |

管理端操作（用户、部门、项目、成员、参数、定时任务）均写操作日志。

## 9. 通知

- `GET /api/notifications?unread_only=1&page=` → `{items:[{id,category,title,content,link,is_read,created_at}],total,unread,page,page_size}`
- `POST /api/notifications/{id}/read` → `{ok:true}`（只能读自己的，否则 404）
- `POST /api/notifications/read-all` → `{ok:true,updated:n}`

## 10. 业务规则的代码落点

| 规则 | 实现位置 |
|---|---|
| 项目隔离（R-19） | `app/security.py:require_view_project / require_manage_project / require_applicant_or_pm` |
| 提交两级校验（R-07/R-08） | `app/services/borrow.py:_validate_items`（汇总后整体拒绝，返回 gaps） |
| 条件更新防负库存（R-03/R-10） | `app/services/inventory.py:lend_qty/return_qty/add_qty/out_qty/sn_lend/sn_return`（`rowcount==0` 即失败，调用方 rollback） |
| 变动必须挂单据（R-04） | 所有库存写入都先写 `StockTxn`（`inventory.record_txn`） |
| 幂等（R-11） | `app/services/idempotency.py`：`lend/return/inbound/adjustment` 均支持 `idempotency_key`，未传时按「动作+单据+操作人+明细指纹」自动生成 |
| 拒绝/撤回/还料告知 | `borrow.reject/withdraw/notice_return` |
| 归还全额入账（R-12 已下线） | `borrow.confirm_return`（无 fail 分支，不写 SN 检修状态） |
| 超时退回（R-13） | `app/services/jobs.py:run_timeout`（无借出→`timed_out`；已部分借出→`lent`） |
| 在借提醒（R-15）/ 归还超时提醒（R-14） | `jobs.run_in_borrow_remind` / `jobs.run_return_remind`（后者只提醒 PM） |
| 清单变更留痕与拦截（ST-07） | `app/api/stock.py:_bom_limit_rows` + `BomChange` |
| 操作日志（UM-08） | `app/services/oplog.py:log/diff_detail`（含 IP、变更前后值） |

## 11. 与接口契约的差异/补充

1. **额外接口** `POST /api/requests/{id}/submit`：把草稿单提交为 `pending`（契约只要求 `submit:true` 直接提交，草稿需要一个提交入口）。
2. **额外字段**：单据详情/列表在契约字段之外附加了 `applicant_id/processor_name/timeout_at/remark/reject_reason/return_notice_at/remind_count/last_remind_at/created_at`，`/api/sn` 附加 `project_id/material_id/holder_id` 等；`/api/my/borrowings` 增加 `item_id`（还料告知必需）。所有契约要求的键名与含义保持不变。
3. `GET /api/projects` 返回**数组**（非分页结构）。
4. `todo_return` 口径为 `status∈{pending_return,partial_returned}`（PM 可直接确认归还的单据也可在详情中操作），而 `dashboard.project.todo.pending_return` 只统计 `status=pending_return`，两者含义在字段名中已体现。
5. 流水按**明细行**记录（SN 物料在同一条流水的 `sn` 字段内以逗号拼接、最长 64 字符），因此趋势图按流水条数统计。
6. 冲正/调整 `out` 方向的流水 `qty` 记为负数，`in` 为正数，便于报表直接求和。
7. `list_usage_rate` 为百分比数值（0~100，1 位小数）。
8. 种子账号：`admin/admin123`、`pm1/pm1123`、`pm2/pm2123`、`emp1/emp1123`、`emp2/emp2123`、`emp3/emp3123`（密码=用户名+123）。
9. 默认 `SECRET_KEY` 为 57 字节开发密钥（已消除 PyJWT 的密钥长度告警）；生产部署请通过环境变量 `SECRET_KEY` 配置独立随机密钥。

## 12. 审查整改补充（2026-11-28，对应《代码审查记录.md》问题 2 / 4 / 5）

> 2026-11-29 更新：业务上不涉及检修，原 12.1「待检修物料清单 `GET /api/repair`」与 12.2「验收不通过原因分类」已整体删除。
> 归还不再做验收，一律全额入账并恢复可借；`serial_number.status` 只剩 `in_stock` / `borrowed` 两种。

### 12.3 定时任务执行记录 `GET /api/admin/jobs/logs`

- 仅 `admin`；返回最近 50 条 `JobRun`：`{items:[{id,job,affected,detail,created_at}],total}`。

### 12.4 查询索引

`project_stock(project_id,material_id)`、`project_stock(material_id)`、`serial_number(project_id,material_id,status)`、`serial_number(holder_id)`、`borrow_request(project_id,status,submitted_at)`、`borrow_request(applicant_id,status)`、`borrow_request(status,timeout_at)`、`stock_txn(project_id,created_at)`、`stock_txn(doc_no)`、`notification(user_id,is_read)`、`operation_log(user_id,created_at)`。

`db.create_all()` 不会为已存在的表补建索引：存量库需删除 `backend/data/material.db` 后重启重建，或手工执行对应的 `CREATE INDEX`。
