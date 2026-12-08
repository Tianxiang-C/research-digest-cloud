# OpenAlex 用量与成本控制

本文说明 Research Digest 如何使用 OpenAlex 的每日免费 API 额度，以及如何避免开发预览反复下载全文导致额度耗尽。

## 官方计费口径

OpenAlex 免费 API Key 每日提供 $1 的 API 用量，按 UTC 午夜重置。当前官方文档列出的典型成本：

| 操作 | 费用 |
| --- | ---: |
| 按 Work ID 查询单篇作品 | 免费 |
| 普通列表／筛选请求 | $0.0001 / 页 |
| 关键词搜索请求 | $0.001 / 页 |
| OpenAlex 缓存 PDF 下载 | $0.01 / 文件 |
| OpenAlex 缓存 TEI XML 下载 | $0.01 / 文件 |

来源：
- [OpenAlex API 定价与端点成本](https://help.openalex.org/api/llm-quick-reference/)
- [OpenAlex 全文 API](https://help.openalex.org/access/fulltext/)
- [OpenAlex API 认证、额度和限流](https://help.openalex.org/api/authentication/)
- [OpenAlex API 错误与 429 处理](https://help.openalex.org/api/errors/)

`/rate-limit` 查询本身免费，返回每日预算、已用金额、剩余额度和重置时间。应用不得把 HTTP 429 一概当作可立即重试的瞬时故障：`daily_budget` 表示当日额度已用完，应等待 UTC 午夜重置。

## 额度耗尽的代码路径

Research Digest 的 OA 全文优先顺序包含 OpenAlex 缓存 TEI XML/PDF、Europe PMC/PMC JATS 和经过验证的出版商 OA PDF。OpenAlex 缓存文件每次下载都会计入每日额度。对于同一篇论文，旧实现可能先尝试 TEI XML；若未能解析出足够正文，再尝试 PDF，因此一次论文全文获取最多可能触发两次收费下载。

旧版 `openalex_max_content_files=12` 是每个 Python 进程的上限，而不是跨进程的每日上限。AI 预览每次启动新进程都会重新初始化预算；反复运行预览因此可能重复花费额度，即使每次都不发送邮件。

## 当前保护策略

### 1. AI 预览默认不下载 OpenAlex 缓存全文

`preview-daily-ai` 和 `preview-editorial` 在内存配置副本中将 OpenAlex Content API 下载上限设为 0。以下功能仍可用：

- OpenAlex 单篇作品元数据查询（免费）。
- 已有摘要和缓存元数据。
- Europe PMC / PMC JATS 全文。
- 经过安全校验的出版商 OA PDF 及其他公开 OA 来源。

如确需单独测试 OpenAlex 缓存全文，可在**私人配置**的 `settings.fulltext.preview_openalex_max_content_files` 中设置小的正整数。默认值为 0；预览覆盖不会写回私人配置。

### 2. 正式运行保留额度缓冲

正式 AI 全文获取继续受 `openalex_max_content_files` 每进程上限控制（当前配置为 12 次尝试），并默认保留 $0.20 给文献发现与其他 OpenAlex 元数据操作。

每次首次准备全文时，程序使用免费 `/rate-limit` 查询额度，并按下式缩减可用文件数：

```text
允许的文件尝试数 =
min(每进程配置上限, floor(max(0, 剩余额度 - $0.20) / $0.01))
```

如果额度查询不可用、API Key 未验证或剩余额度低于保留线，则停止 OpenAlex Content API 下载；Europe PMC 和合法出版商 OA 回退仍可继续。正式邮件不因 OA 全文源不可用而失败，AI 可退回摘要或标题级证据。

### 3. 统一会话和用量观测

扫描与 AI 全文准备共用一个 `CountingSession`：

- `api.openalex.org`：记录请求数，并读取成功响应的 `meta.cost_usd`。
- `content.openalex.org`：记录请求数；成功的 200/206 文件响应按官方 $0.01/文件计入进程估算。
- 其他来源：仅记录请求数，不推断其成本。
- OpenAlex API 与 Content API 的 429 均不进入可能等待至午夜的通用自动重试。

每次运行结束，在**私人数据仓库**的 `reports/openalex-usage-latest.json` 覆盖写入最新聚合诊断，包含运行前后账号额度、账号额度变化、共享会话请求数和可识别的估算成本。文件不包含 API Key、URL、查询、论文题名、DOI 或全文。

注意：账号级额度前后差值可能包含同一 API Key 被其他进程同时使用的费用；进程请求计数也不包括所有独立 HTTP 客户端或底层适配器重试。因此，账号级 `/rate-limit` 余额变化是账户总用量的主要依据，进程估算用于定位本程序的主要成本来源，二者不能互相替代。

## 运维检查

1. 查看 OpenAlex 的 usage 页面或免费 `/rate-limit` 接口，确认当日已用/剩余金额和 UTC 重置时间。
2. 查看私人仓库 `reports/openalex-usage-latest.json`，对比运行前后余额与 Content API 文件数。
3. 如果账号级用量明显大于进程估算，检查是否有其他脚本、浏览器、开发环境或并行任务使用同一 API Key。
4. 不要为反复验证编辑综述而重复运行高全文预算预览。默认 AI 预览不会使用收费 OpenAlex 内容文件；只有明确测试全文缓存时才临时开放小额度。
5. 不要将私人 usage JSON、订阅、AI 缓存或报告复制到公开源码仓库。

## 变更范围

成本保护只影响 OpenAlex 全文缓存下载和用量诊断，不改变：

- OpenAlex 主题、期刊、学者检索条件；
- Crossref、Europe PMC、PubMed 补充数据源；
- 正式日报/周报时间、订阅、邮件与投递回执；
- OpenAlex API Key、预付余额或 Cloudflare 配置。
