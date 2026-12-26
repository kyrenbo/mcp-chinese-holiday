# 更新日志

## [0.7.0] - 2026-12-26

主题发布：「北京时间时钟」——相对日期不再依赖部署机器的时区。

### 修复
- **「今天 / 明天 / 本月」按北京时间解析**：`parse_date` 此前取机器本地时区（`date.today()`）——服务装到海外服务器 / 云主机上时，北京时间的早上会答错一天；`month_brief` 的「本月」同理可能取错月份。现统一走固定 UTC+8 时钟（中国大陆自 1991 年起无夏令时，固定偏移即可，零新依赖）；显式传入 `today` 的调用方行为不变。时钟为可注入函数 `_now_cn`，UTC 15:59 / 16:01 跨北京午夜边界有对照用例

### 测试
- **时钟契约 7 项**：UTC 时刻 ↔ 北京日期换算（含午夜翻转）/ 明天同钟 / 显式注入优先 / `get_today` 与 `month_brief` 默认走北京时间
- **2027 场景测试增强**：leave_planner 5 项（除夕起点已在假期中/跨年拼假调休提示/不调休元旦/春节月速览含除夕/端午单天月速览）+ 跨年查询 4 项（2026→2027 跨年区间工作日/元旦/春节除夕/调休上班日判定）——82 → 91 tests

## [0.6.0] - 2026-12-10

主题发布：「双语原语 × 2027 日历」。

### 新增
- **docstring 双语化**：全部 10 个工具 + 2 resources + 2 prompts 的说明中文首行后补英文摘要行——docstring 是模型可见的工具说明，双语提升非中文查询的可发现性；双语守口测试（公开原语必含英文摘要行/首行保持中文/14 原语全覆盖）
- **2027 年法定节假日数据入库**：国办发明电〔2026〕7 号（2026-11-05 发布）——HOLIDAYS / ADJUSTED_WORKDAYS / HOLIDAY_PERIODS 三处 2027 段（元旦 3 天不调休、春节 9 天除夕 2/5 起调休 1/31+2/14、清明 3 天不调休、劳动 5 天调休 5/8、端午 1 天、中秋 1 天、国庆 7 天调休 9/26+10/9）；数据来源 docstring 补 2027 通知行；旧「2027 不支持」断言语义更新为 2030 反例，新增 leave_planner 跨年可见 2027 元旦断言（79 → 82 tests）

## [0.5.0] - 2026-12-09

主题发布：「双语原语」——模型可见的工具说明全面中英双语。

### 新增
- **docstring 双语化**：全部 10 个工具 + 2 resources + 2 prompts 的说明中文首行后补英文摘要行——docstring 是模型可见的工具说明，双语提升非中文查询的可发现性
- **双语守口测试**：每个公开原语 docstring 必含 ASCII 英文摘要行 + 首行保持中文 + 14 原语全覆盖清单（新原语只写中文会被咬住）；76 → 79 tests

### 修复
- 英文摘要落位修正：impl 私有函数与薄壳 docstring 同文案，批量替换曾误插 impl 区（守口测试当场咬出）

## [0.4.1] - 2026-12-08

主题发布：「Docker 交付」——容器化运行与 CI 构建冒烟。

### 新增
- **Docker 交付**：Dockerfile（python:3.12-slim 非 root、层缓存、stdio 入口）+ .dockerignore + CI Docker 构建 job（build + initialize 应答冒烟）+ README Docker 部署章节（supergateway 桥 SSE 示例）

## [0.4.0] - 2026-12-07

主题发布：「对话模板」——MCP prompts 原语落地。

### 新增
- **MCP Prompts（`leave_planner`）**：拼假规划提示模板——注入下一个假期（名称/区间/倒计时）与未来 30 天逐日休/班/补班标注，节假日事实由 server 计算，模型只做规划不做推断；越界与坏参数回 _error 负载
- **MCP Prompts（`month_brief`）**：月度假期速览——整月逐日休/班/补班构成 + 假期区间注入，按周排版并高亮补班日；年末无后续假期数据为正常态不报错
- **MCP Resources**：data://holidays/{year}（全年数据）与 data://supported-years 只读资源
- **错误结构统一**：_error() 负载（error/hint）覆盖全部工具错误返回

### 文档
- README 新增 MCP Prompts 章节（两 prompt 参数表 + 调用示例）；修复合并残留的重复 Resources 标题

### 准备
- **PyPI 发布 workflow**：build + twine check + upload（需 PYPI_API_TOKEN secret，手动触发）

### 测试
- 62 → 76 tests（prompts 注册级与渲染断言 14 项新增）


## [0.3.0] - 2026-12-05

主题发布：「实用增强」。

### 新增
- **workdays_between_range 工具**：区间内全部工作日日期列表（补班日计入）
- **week_status 工具**：本周工作日状态（已过/剩余/合计 + 剩余日期列表）
- **PyPI 发布准备**：build + twine upload workflow（需配置 PYPI_API_TOKEN secret 后激活）
- README 工具表补录两个新工具

[0.3.0]: https://github.com/kyrenbo/mcp-chinese-holiday/compare/v0.2.0...v0.3.0


格式基于 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，
版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [0.2.0] - 2026-12-03

主题发布：「数据扩展」。

### 新增
- **batch_check 工具**：单次最多 31 个日期批量查询，单项失败隔离标注不影响其他项
- **get_today 工具**：无参数返回今天的类型 + 下一个假期名称/日期/倒计时（假期中返回当前假期）
- README FAQ 五问：支持年份、2027 报错原因、日期写法、batch 上限、数据准确性保证

[0.2.0]: https://github.com/kyrenbo/mcp-chinese-holiday/compare/v0.1.0...v0.2.0

## [0.1.0] - 2026-12-02

首个发布版本。

### 新增
- 6 个 MCP 工具：`check_date`、`is_workday`、`next_holiday`、`next_workday`、`get_holidays`、`count_workdays`
- 内置官方数据：2024 / 2025 / 2026 年国务院办公厅放假调休安排（逐条对照通知原文录入）
- 日期解析支持多种写法（`2026-01-01` / `2026/1/1` / `20260101` / 今天 / 明天）
- 数据完整性测试：调休总账平衡校验（周内放假日 − 补班日 = 法定假日总数）、区间-扁平表一致性、官方通知逐条对照
- GitHub Actions CI：Ubuntu/Windows × Python 3.10-3.13
- 双语文档与各 MCP 客户端配置示例
- 依赖锁定 `mcp>=1.2.0,<2`（mcp 2.x 将 FastMCP 改名为 MCPServer，API 不兼容，待生态稳定后迁移）
