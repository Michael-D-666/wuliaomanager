# 物料管理系统

按《物料管理系统使用说明（简版）》实现的项目物料借用管理系统：Flask + SQLite 后端，Vue 3 + Element Plus 前端。

## 快速启动

```powershell
# 1) 一键启动（缺少虚拟环境/前端构建产物时会自动准备）
.\start.ps1
# 浏览器打开 http://127.0.0.1:5000
```

手动启动：

```powershell
# 后端依赖（已内置 backend\.venv 可跳过）
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt

# 前端构建（产物由 Flask 同端口托管）
cd frontend; npm install; npm run build; cd ..

# 启动（首启自动建库并写入演示数据）
backend\.venv\Scripts\python.exe backend\run.py
```

开发模式（前端热更新）：终端 A `backend\.venv\Scripts\python.exe backend\run.py`，终端 B `cd frontend; npm run dev`，
访问 http://127.0.0.1:5173（Vite 代理 `/api` → 5000）。

## 演示账号

密码规则为「账号 + 123」。

| 账号 | 密码 | 角色 | 说明 |
|---|---|---|---|
| admin | admin123 | 系统管理员 | 总看板、部门/用户/项目/参数、操作日志、定时任务 |
| pm1 | pm1123 | 项目 PM | NB557-P1（张伟） |
| pm2 | pm2123 | 项目 PM | NB557-P2（刘敏） |
| emp1 | emp1123 | 普通员工 | NB557-P1 成员，含 1 张在借单据 |
| emp3 | emp3123 | 普通员工 | NB557-P1 成员，含 1 张待确认申请 |
| emp2 | emp2123 | 普通员工 | NB557-P2 成员 |

演示数据：2 个项目、4 个料号（主板/摄像头模组按 SN 管理）、P1 清单 8/10/20/6、P2 主板 4、22 个 SN、
1 张已借出单据与 1 张待 PM 确认的申请。

## 目录结构

```
backend/
  app/
    __init__.py         应用工厂（CORS、错误处理、建库、seed、托管前端 dist 与 SPA 回退）
    models.py           数据模型（项目×料号库存行、SN、单据、流水、调整、通知、日志…）
    security.py         JWT 鉴权、角色校验、项目归属校验
    services/           单据编号、库存条件更新、借还业务、定时任务、幂等、通知、日志
    api/                auth / meta / requests / stock / reports / dashboard / admin / notifications
  seed.py               演示数据（库为空时自动执行）
  run.py                启动入口（127.0.0.1:5000）
  tests/test_flow.py    接口与业务规则测试（25 例）
  data/material.db      SQLite 数据库（可删除后重启重建）
frontend/
  src/api/              axios 封装与按模块 API
  src/stores/           登录态与元数据
  src/router/           路由与角色守卫
  src/layout/           侧边栏 + 顶栏布局
  src/views/            22 个页面（看板、申请、待办、清单、库存、入库、流水、调整、报表、管理端）
docs/api.md             接口文档
docs/审查处理说明.md    审查意见逐条处理结论
start.ps1               一键启动脚本
```

## 功能范围（对应简版说明）

- **普通员工**：个人看板（我的申请/在借/在借明细/近 30 天趋势）、借料申请（仅本人参与项目）、
  我的申请与单据详情、撤回、还料告知、我的借用（在借天数、SN 明细）。
- **项目 PM**：项目看板（库存概览、待办、在借最久、在借时长分布、料号额度占用）、项目物料清单
  （CSV 模板下载/导入、行级增改、变更留痕、在借占用拦截）、入库单（SN 多行粘贴）、
  库存与额度视图、SN 台账、待办中心（确认借出含 SN 选择与部分数量 / 拒绝必填理由 / 确认归还）、
  冲正与调整单、库存流水、项目报表（在借未还明细、在借时长排行、库存汇总，可导出 CSV）。
- **系统管理员**：总看板（全局总量、项目对比排行）、部门/账号/项目与成员维护、系统参数
  （超时退回天数、提醒间隔、看板刷新频率、清单硬限制、SMTP 开关）、操作日志、手动运行定时任务。
- **借还流程**：提交申请 → PM 确认借出（同时审批与交付、扣减可借）→ 员工还料告知 → PM 确认归还（全额入账、
  恢复可借）；申请超过 3 天未处理自动退回；在借每满 3 天提醒双方；
  库存只经单据变动，流水只增不改，确认类操作幂等。

## 关键约束

- 库存恒等：`账面总量 = 可借 + 在借`；借出/归还在数据库事务内用条件更新（`available_qty >= qty`），
  并发失败整单回滚，不出现负库存。
- 项目隔离：接口逐条校验项目归属（管理员除外），越权返回 403。
- 看板只读，卡片数字与明细列表同一口径，页面显示数据截至时间并可按参数自动刷新。
- 系统不提供直接改库存的入口，账面差异只能通过入库、冲正与调整单处理。

## 测试

```powershell
backend\.venv\Scripts\python.exe -m pytest backend -q     # 26 passed
cd frontend; npm run build                                # 构建产物 dist/
```

覆盖：登录与越权、额度/库存不足拒绝、确认借出（库存+SN+流水）、部分借出、并发条件更新失败、
拒绝、撤回、还料告知、确认归还全额入账（不做验收）、清单减量拦截、幂等、超时退回、
看板口径一致、入库/调整/导入、定时任务执行记录。

## 说明

- 生产部署请设置 `SECRET_KEY`（≥32 字节）与 `DATABASE_URL`；开发默认使用 SQLite `backend/data/material.db`。
- 重置演示数据：删除 `backend/data/material.db` 后重启。
- 邮件通知仅留参数与站内消息，未接入真实 SMTP；跨项目转移单、盘点、审批流程模板属后续版本。