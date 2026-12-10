# Research Digest Cloud

个人学术文摘系统的安全源码仓库。支持 OpenAlex 检索、跨出版社 OA 正文、Gemini/DeepSeek 解读、日报/周报及 Cloudflare 管理界面源码。

> **2026-12-10：公开仓库 main 已合并 PR #23 及 PR #26–#29；main CI 为 Python 331 passed、Node 49 passed，公开源码安全检查通过。12-10 的第 19 次受控无邮件综述预览已完成，但仍未达到跨文献综合验收标准；论文级报告、缓存和运行细节仅保存在 Private 仓库。PR #31 正在修正综述提示词与段落 Schema 不一致，以及明显不完整的单篇解读未被拦截的问题；PR 最新 CI run 48532170219 为 Python 337 passed、5 warnings，Node 49 passed，公开源码安全检查通过，尚未合并。新版整期综述式推送继续保持 staged/opt-in，未切换生产配置。12-10 13:12 的正式定时工作流 completed/success，私人状态持久化成功；旧数据仓库始终保持 Private。OpenAlex 额度与全文成本保护继续生效。**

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

受信任的 `main` 分支上仅变更 `.github/editorial-preview-request.txt` 可启动无邮件 `preview-editorial`。该文件只保存无敏感信息的请求序号，不读取文件内容作命令，不接受任意运行模式。此入口禁用生产授权、不提供 SMTP 凭据，仅将报告及 AI 缓存写入私人仓库；普通代码提交、PR、其他分支不会通过此入口执行预览。原定时任务与手动触发入口保留。仅对用户明确要求的试读提交一次请求。
