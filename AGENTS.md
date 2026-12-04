# AGENTS.md

供 AI 编码助手（Claude Code / Codex / Cursor / Qoder 等）了解本仓库约定。

## 项目速览

- **这是什么**：中国法定节假日/调休查询 MCP Server（FastMCP）。AI 助手问"明天上班吗/春节放几天"的数据后端
- **测试**：`pytest tests/ -q`（49 用例）
- **协议冒烟**：CI 的 smoke job 真实启动 server 走 MCP 协议调工具
- **运行**：`python -m chinese_holiday_mcp.server`

## 核心约定

1. **分层铁律**：工具逻辑写在 `server.py` 的 `_<tool>_impl` 纯函数，`@mcp.tool()` 薄壳只转发——impl 可脱离 MCP 单测
2. **数据纪律**：官方未发布的年份返回明确错误（"暂无数据"），**绝不猜测**——这是刻意设计不是缺陷
3. **改数据必跑平衡校验**：`data.py` 增改年份后，测试里的「调休总账」校验（周内放假日 − 补班日 = 法定假日数）必须全绿
4. 依赖锁定 `mcp>=1.2,<2`（2.x 改名 MCPServer 不兼容）
5. 新增工具三步：`_impl` 纯函数 → `@mcp.tool()` 薄壳（docstring 面向模型）→ 测试（impl + 注册断言）

## 数据更新流程（每年 10-11 月）

1. 等国务院办公厅通知（gov.cn），逐条对照原文
2. 更新 `data.py` 三个结构：HOLIDAYS / ADJUSTED_WORKDAYS / HOLIDAY_PERIODS
3. 在 `tests/test_data_integrity.py` 的官方通知对照测试里补新年份断言
4. 提交 PR，全绿后合并

提交信息：中文，`feat:/fix:/docs:` 前缀。一切改动走分支 + PR。
