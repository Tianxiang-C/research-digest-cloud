# Research Digest Cloud

个人学术文摘系统的安全源码仓库。支持 OpenAlex 检索、跨出版社 OA 正文、Gemini/DeepSeek 解读、日报/周报及 Cloudflare 管理界面源码。

> 当前代码状态、验证证据、已知问题和下一步以 [PROJECT_STATE.md](PROJECT_STATE.md) 为准；历史阶段记录见 [docs/DEVELOPMENT_HISTORY.md](docs/DEVELOPMENT_HISTORY.md)，编辑质量验收标准见 [docs/EDITORIAL_ACCEPTANCE.md](docs/EDITORIAL_ACCEPTANCE.md)。归档历史不代表当前实时状态。

## 两个仓库的职责

| 仓库 | 内容 | 可见性 |
| --- | --- | --- |
| `Tianxiang-C/research-digest-cloud` | 脱敏源码、单元测试、只读公开 CI、受控生产工作流 | Public（生产已切换，首次正式投递待验收） |
| `Tianxiang-C/research-digest` | 真实订阅、已发送记录、历史报告、AI 缓存及控制台写入目标 | **始终 Private** |

本仓库的 `config/subscriptions.yaml` 只有空的 `subscriptions: []`，不能在这里保存实际个人订阅。没有继承旧仓库的 Git 历史，也没有复制 `data/` 和 `reports/`。

## Actions 的安全机制

- 生产工作流 `.github/workflows/digest.yml` 只从受信任的 `main` 分支运行；没有 PR 触发入口。
- 没有变量 `DIGEST_PRODUCTION_ENABLED=true` 时，自动 cron 的 Job **跳过**；手动模式默认 `preview-daily`，不会发邮件。
- 生产运行通过 `DIGEST_PRIVATE_REPO_TOKEN` 仅 checkout 旧私人仓库到单独的 `private-data/`；公开源码保持只读。
- Python 的 `DIGEST_DATA_ROOT` 指向私人目录；正文处理、报告、去重状态、AI checkpoint 均写回私人目录。绝不对新公开源码仓库提交真实数据。
- 私人订阅与论文日志不会打印到公开 Actions 日志中，故障告警的冷却状态也保存在旧私人仓库。
- Cloudflare 现有 GitHub App、登录和控制台仍指向旧私人仓库，不需要重新部署或更换 OAuth。

## OpenAlex API 额度与全文成本控制

OpenAlex 免费 API Key 每日包含 $1 额度，按 UTC 午夜重置。单篇作品 ID 查询免费；列表/筛选约 $0.0001/页，关键词搜索约 $0.001/页；OpenAlex 缓存 PDF 或 TEI XML 每个文件 $0.01。详见 [官方价格与示例](https://help.openalex.org/api/llm-quick-reference/) 和 [全文 API 说明](https://help.openalex.org/access/fulltext/)。

当前实现的成本保护原则：

- 重复执行的 `preview-daily-ai` / `preview-editorial` 默认不调用收费的 OpenAlex Content API；仍可使用免费单篇元数据查询、Europe PMC/PMC 与经过验证的出版商 OA 来源。需要专门验证 OpenAlex 全文时，可在私有配置中设置 `fulltext.preview_openalex_max_content_files` 为一个小的正整数。
- 正式 AI 全文获取仍受 `openalex_max_content_files` 每进程上限约束，并默认保留 $0.20 给文献检索；实际允许下载数按实时剩余额度动态缩减。
- `/rate-limit` 查询免费。共享会话记录 OpenAlex 元数据响应的 `meta.cost_usd` 和成功的 Content API 文件下载估算成本；每次运行在**私人** `reports/openalex-usage-latest.json` 写入仅含汇总数字的前后额度快照。
- 私人用量报告不包含 API Key、请求 URL、查询内容、论文题名、DOI 或全文。账号额度前后差值可能包含同一 API Key 的其他进程用量；独立 HTTP 客户端的请求数也可能不在进程内计数中。

实现细节与验收范围见 [OpenAlex 用量与成本控制说明](docs/OPENALEX_USAGE.md)。

## 开发与验证

代码 CI 与编辑质量验收是两条独立的检查线。请先运行确定性回归测试，再按 [编辑质量验收标准](docs/EDITORIAL_ACCEPTANCE.md) 评估真实预览；GitHub Actions completed/success 不等于学术综述质量合格。

```bash
pip install -r requirements-dev.txt
python scripts/check_public_source.py
python -m pytest -q

cd console
npm install --omit=dev
npm test
```

使用 `config/subscriptions.yaml` 空订阅模板执行测试。仓库源码公开并不代表任意人可以调用生产 API、读取私人订阅或使用新仓库的 Secrets。

**迁移激活步骤、私有令牌权限、回滚办法请看 [docs/MIGRATION.md](docs/MIGRATION.md)。**

## 长期开发与交接

每次开始新开发对话，先阅读 [AGENTS.md](AGENTS.md) 和 [PROJECT_STATE.md](PROJECT_STATE.md)，结合本 README、最新提交及测试/部署记录确定实际状态。重要功能、版本、部署和技术决策完成后同步更新状态文档；不要依赖单一聊天历史。迁移期间另读 [docs/MIGRATION.md](docs/MIGRATION.md)。

### 受控的免手动编辑预览

受信任的 `main` 分支上仅变更 `.github/editorial-preview-request.txt` 可启动无邮件 `preview-editorial`；通用 `verify.yml` 忽略该标记文件，避免预览请求额外运行整套代码 CI。该文件只保存无敏感信息的请求序号，不读取文件内容作命令，不接受任意运行模式。此入口禁用生产授权、不提供 SMTP 凭据，仅将报告及 AI 缓存写入私人仓库；普通代码提交、PR、其他分支不会通过此入口执行预览。原定时任务与手动触发入口保留。仅对用户明确要求的试读提交一次请求。

### 双语科学速递

双轨模式下开启 daily_ai_enabled 后，auto 和 daily-brief 的日报使用 DeepSeek Flash 编译、Pro 逐项审校和分栏。每批最多 15 篇，每篇至多两次请求，每批至多一次分栏。缺摘要、缺密钥或服务故障时保留书目及可用链接。补齐比较句后不复用失配译文。缓存仅保存通过校验且已分栏的完整稿，按摘要、标题、链接、模型及提示版本区分。

邮件使用静态 HTML 和纯文本。内部 rehearse-daily 模式仅生成文件，调用方应使用隔离的数据副本和临时缓存，不提供发信凭据。此模式不会扫描、投递或登记回执。

双轨 AI 日报在生成前按 abstract_enrichment 设置对缺失摘要的合格论文补查。max_lookups_per_report 限制候选论文数，非 HTTP 次数。按 DOI 精确匹配 Crossref、Europe PMC 和批量 PubMed。启用缓存时仅缓存成功结果，查不到仍保留书目。Pro 在同一次审校中可以单独修复译文，必须通过引文、修订标记和本地检查。进程内 _science_stats 提供来源计数及匿名编号的译文处理原因，不记录候选正文。

### 可选私人期刊目录

在私人订阅配置旁放置 journal-catalog.json，target 指向已启用的期刊订阅，journals 各项含 name、issn、aliases（含主刊号）、tier（1–5）及可选 europe。terms 为主题短语，secondary_prefixes 为补充来源 DOI 前缀。未提供目录时沿用原流程。禁止将实际目录放入公开源码。

补充查询覆盖近 14 天的电子发表日期，分批核对 ISSN、DOI 和完整日期。第一类专业刊、第三类方法刊及第四类独立兴趣刊按刊发现，其他类别按主题过滤。双轨日报在分配名额前合并 DOI，优先保留合格期刊文章并兼顾来源多样性。刊物优先级仅代表阅读偏好。增量查询失败不影响已有来源，后续扫描在滚动窗口内补查。

### 英文科学速递

私人期刊目录生效时，双轨 AI 日报从选稿中按优先级选取至多六篇可用摘要。Flash 输出英文标题、简短导读、原句编号和双语术语。Pro 按项核验并分栏，术语需有原文依据和独立通过标记。邮件直接展示原句，未精读的文献保留来源链接。两种格式的完整稿缓存分开。每次最多 13 个模型请求，按实际返回用量分模型计数。

英文精读还可显示按样本、方法、变量和发现分组的中文关键词。每项须附原摘要的句号编号，并通过 Pro 单项核验。样本信息以原文明确报告为准。关键词缺失或被拒时保留合格导读、原句和术语。

英文精读的中文发现标签保留原句明确报告的个体内及个体间层级，并由 Pro 核对层级与结果对象的对应。标题和导读如果呈现排序，须保留在报告精度下的并列估计、不同结局定义及比较不确定性。审校拒绝仅影响对应字段。

同一次 Pro 审校可返回英文导读和中文发现标签的局部修订。只有标明通过复核且满足本地检查的修订才可替换被拒字段。标签修订沿用原证据句，导读修订核对摘要所报数字。合格字段和原句摘录不受局部修订失败影响。

双轨正式邮件可在私人配置中通过 daily_weekdays 与 daily_time 限定发送日和时间。双轨 weekly_enabled 可单独暂停定时深度周报。手动 daily-brief 只处理当前待投队列，正式开关关闭时不可调用。工作流保留原有扫描检查，并增加周一、三、五北京时间 08:00 的候选执行时间。

正式速递邮件使用「Research Digest｜学术速递｜日期」作为主题。科学速递将新发现的施引论文单列，展示施引论文的发表日期和双方链接。每期最多五条，沿用正式总名额。只有计数变化的记录保留在私人追踪数据中。首次完整检查每个被引目标时建立基线，不发送历史引用。引用栏目不调用模型。
