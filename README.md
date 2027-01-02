# 🗓️ mcp-chinese-holiday

<div align="center">

[![CI](https://github.com/kyrenbo/mcp-chinese-holiday/actions/workflows/ci.yml/badge.svg)](https://github.com/kyrenbo/mcp-chinese-holiday/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.10%2B-blue)
![License](https://img.shields.io/badge/License-MIT-green)
![MCP](https://img.shields.io/badge/Protocol-MCP-orange)

**中国法定节假日与调休查询 MCP Server**

Chinese statutory holidays & adjusted workdays query server for the [Model Context Protocol](https://modelcontextprotocol.io).

让 AI 助手准确回答"下周五是工作日吗""春节放几天""请 2 天假能连休几天"这类问题——内置官方调休数据，自动处理周末补班日。

[功能](#-功能) · [快速开始](#-快速开始) · [工具列表](#-工具列表) · [English](#english)

</div>

---

## ✨ 功能

- **6 个查询工具**：单日判定、工作日判断、假期倒计时、下一工作日、全年假期、区间工作日统计
- **官方数据**：收录国务院办公厅年度通知的完整放假调休安排（2024-2027），逐条对照原文录入
- **懂调休**：全国独有痛点——春节后的周六要上班、清明节借的周日要还，统统算对
- **容错输入**：`2026-01-01`、`2026/1/1`、`20260101`、`今天`、`明天` 均可解析；相对日期按北京时间（UTC+8），海外服务器部署同样正确
- **数据校验**：40+ 单元测试含「调休总账平衡」校验（周内放假日数 − 补班日数必须等于法定假日总数），录入错误直接测试失败
- **纯本地**：无外部 API 依赖，无网络请求，数据内置

## 🚀 快速开始

### 安装

```bash
# 方式一：pip 直接安装（PyPI 上架流程已就绪，workflow 见 .github/workflows/publish.yml）
pip install git+https://github.com/kyrenbo/mcp-chinese-holiday.git

# 方式二：源码运行
git clone https://github.com/kyrenbo/mcp-chinese-holiday.git
cd mcp-chinese-holiday
pip install .
```

### MCP 客户端配置

<details open>
<summary><b>Claude Desktop / Qoder</b></summary>

编辑配置文件（macOS: `~/Library/Application Support/Claude/claude_desktop_config.json`；Windows: `%APPDATA%\Claude\claude_desktop_config.json`）：

```json
{
  "mcpServers": {
    "chinese-holiday": {
      "command": "python",
      "args": ["-m", "chinese_holiday_mcp.server"]
    }
  }
}
```

</details>

<details>
<summary><b>Cursor / Cline / 其他通用 JSON 配置</b></summary>

```json
{
  "mcpServers": {
    "chinese-holiday": {
      "command": "python",
      "args": ["-m", "chinese_holiday_mcp.server"]
    }
  }
}
```

</details>

### 命令行直接运行

```bash
chinese-holiday-mcp --version   # 或 python -m chinese_holiday_mcp.server
```

## 🛠️ 工具列表

| 工具 | 说明 | 示例提问 |
| --- | --- | --- |
| `check_date` | 单日类型判定（工作日/周末/节假日/调休上班日） | "2026-02-28 是什么日子？" |
| `is_workday` | 是否需要上班 | "下周五要上班吗？" |
| `next_holiday` | 距下一个假期还有几天 | "离春节还有多少天？" |
| `next_workday` | 下一个工作日 | "春节后哪天上班？" |
| `get_holidays` | 全年假期安排 | "2026 年春节放几天？" |
| `count_workdays` | 区间实际工作日统计 | "请 3 天假能连休几天？" |
| `workdays_between_range` | 区间内全部工作日日期列表 | "接下来两周哪几天要上班？" |
| `week_status` | 本周工作日状态（已过/剩余） | "这周还剩几天班？" |
| `workdays_between_range` | 区间内全部工作日日期列表 | "接下来两周哪几天要上班？" |
| `week_status` | 本周工作日状态（已过/剩余） | "这周还剩几天班？" |
| `week_status` | 本周工作日状态（已过/剩余） | "这周还剩几天班？" |

### 对话示例

> **用户**：2026 年春节后第一个周六要不要上班？
>
> **AI**（调用 `is_workday`）：要上班。2026-02-28 是周六，但属于「春节调休上班日」——2026 年春节假期为 2 月 15 日至 23 日共 9 天，需在 2 月 14 日和 2 月 28 日两个周六补班。

## 📦 MCP Resources

除工具外，server 还暴露只读数据资源（支持订阅）：

| URI | 内容 |
| --- | --- |
| `data://holidays/{year}` | 某年全部假期与调休 JSON（模板参数，如 2024-2026） |
| `data://supported-years` | 当前已收录数据的年份列表 |

## 🗣️ MCP Prompts

第三类原语：可复用的对话模板。节假日日期由 server 计算注入（模型不做日历推断）：

| Prompt | 参数 | 用途 |
| --- | --- | --- |
| `leave_planner` | `start_date`（默认"今天"）、`days`（默认 1） | 拼假规划：注入下一个假期（名称/区间/倒计时）与未来 30 天逐日休班/补班标注，让 AI 给出贴合长假的请假方案 |
| `month_brief` | `month`（默认"本月"，YYYY-MM） | 月度速览：整月逐日休/班/补班构成 + 假期区间，按周排版并高亮补班日 |

客户端调用示例（MCP 协议 `prompts/get`）：

```json
{"name": "leave_planner", "arguments": {"start_date": "2026-09-28", "days": 2}}
```

## 🐳 Docker 部署

镜像内置 stdio server；远程访问经 [supergateway](https://github.com/szisuperx/supergateway) 桥接为 SSE/WS：

```bash
docker build -t chinese-holiday-mcp .

# 本地 stdio（管道调试）
echo '{"jsonrpc":"2.0","id":"1","method":"initialize","params":{}}' | docker run -i --rm chinese-holiday-mcp

# 远程 SSE（默认 8000 端口）
docker run -i -p 8000:8000 --rm chinese-holiday-mcp \
  sh -c "npx -y supergateway --stdio 'chinese-holiday-mcp' --outputTransport sse"
```

客户端（Claude Desktop 等）连 `http://localhost:8000/sse` 即可。CI 中含 Docker 构建 + initialize 应答冒烟。

## 🚀 发布到 PyPI

`.github/workflows/publish.yml` 已就绪（build + twine check + upload）：
配置 `PYPI_API_TOKEN` secret 后在 Actions 页手动触发 `Publish to PyPI` 即完成上架。

## 📊 数据来源与更新

| 年份 | 依据 | 状态 |
| --- | --- | --- |
| 2024 | 国办发明电〔2023〕7 号 | ✅ 已收录 |
| 2025 | 国办发明电〔2024〕7 号 | ✅ 已收录 |
| 2026 | [国办发明电〔2025〕7 号](https://m.12371.gov.cn/content/2025-11/04/content_501868.html) | ✅ 已收录 |

- 国务院办公厅通常于每年 **10-11 月**发布次年安排（[中国政府网](https://www.gov.cn)）
- 更新数据只需修改 `src/chinese_holiday_mcp/data.py`（结构说明见文件头注释），测试套件中的「调休总账」校验会自动检查录入是否自洽
- 欢迎提交 PR 帮助补充新年份数据

## 🧪 开发与测试

```bash
git clone https://github.com/kyrenbo/mcp-chinese-holiday.git
cd mcp-chinese-holiday
pip install -e .[dev]

pytest        # 40+ 测试，含数据完整性与调休平衡校验
ruff check .  # 代码检查
```

## ❓ FAQ

**支持哪些年份？**
2024-2026。国务院办公厅通常于每年 10-11 月发布次年安排，发布后本工具会跟进收录（欢迎 PR）。

**为什么查 2027 年返回错误？**
属预期行为——官方尚未发布 2027 年安排时，工具明确返回"暂无数据"而不是猜测，这是刻意设计（数据纪律）。

**日期支持哪些写法？**
`2026-01-01`、`2026/1/1`、`2026.1.1`、`20260101`、`今天`、`明天` 均可。

**「今天」按哪个时区算？**
北京时间（UTC+8）。服务跑在海外服务器 / 云主机上时，机器的本地日期不等于用户的日历——相对日期统一按北京时间的「今天」解析，部署位置不影响结果。

**`batch_check` 最多查多少个？**
单次 31 个（覆盖一整月）；单项解析失败只标注该项，不影响其他结果。

**数据准确性如何保证？**
数据逐条对照国务院通知原文录入；测试套件含「调休总账平衡」校验（周内放假日 − 补班日 = 法定假日总数），录入错误会直接导致 CI 失败。

## 🔄 版本历史

当前版本 **v0.7.3**（2027-01-02）——错误 hint 一致性收口（check_date / holidays 资源 / count_workdays / week_status 全部指路）。
上一版 v0.7.2（2027-01-01）——年末拼假的错误 hint 对齐 NextYear 语义（leave_planner 与 next_holiday / next_workday 同语义同提示）。
上一版 v0.7.1（2027-01-01）——年底问「下一个假期」时说清楚是明年的安排还没发布，并告诉模型不要重试。
上一版 v0.7.0「北京时间时钟」（2026-12-26）——「今天 / 明天 / 本月」按北京时间解析，海外服务器部署不再答错日子。
完整历史详见 [CHANGELOG.md](CHANGELOG.md)。

## 📄 许可证

[MIT](LICENSE)

---

<a id="english"></a>
## English

**mcp-chinese-holiday** is a [Model Context Protocol](https://modelcontextprotocol.io) server that answers Chinese statutory holiday and adjusted-workday questions, so AI assistants can correctly handle China's unique "swap weekends for longer holidays" (调休) system.

### Tools

`check_date` · `is_workday` · `next_holiday` · `next_workday` · `get_holidays` · `count_workdays`

### Why

China's holiday schedule shifts weekends around holidays (e.g., working on a Saturday after Spring Festival). Generic calendar answers are wrong; this server embeds the official annual schedules published by the State Council (2024-2026) and handles all edge cases.

### Data quality

Unit tests enforce an **annual balance invariant**: (weekdays off inside holiday periods) − (compensating weekend workdays) must equal the statutory paid-holiday total (13 days since 2025, 11 before). Data entry mistakes break the build.

### Install

```bash
git clone https://github.com/kyrenbo/mcp-chinese-holiday.git
cd mcp-chinese-holiday && pip install .
```

Then register in your MCP client config:

```json
{ "mcpServers": { "chinese-holiday": { "command": "python", "args": ["-m", "chinese_holiday_mcp.server"] } } }
```

Licensed under MIT.
