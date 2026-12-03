# Research Digest 公开运行迁移清单

**状态（2026-12-03）：新源码仓库已公开并启用生产调度；旧私人仓库三个 Actions 已停用（用户 CLI 确认）。公开预览已通过，首次正式定时运行及邮件投递待验收。**

### 一、当前已实现

- 独立新仓库、全新 Git 提交历史；未复制旧 Private 仓库历史。
- 78 个白名单源码和测试文件；私人订阅被替换为 `subscriptions: []`，不包含 `data/`、`reports/`、AI checkpoint 或真实 `console/wrangler.jsonc`。
- `DIGEST_DATA_ROOT` 将订阅、投递记录、报告和 AI 缓存放在原私人仓库的独立 Git checkout。
- `.github/workflows/digest.yml` 的生产定时任务默认未启用；可手动执行不会发邮件的预览。
- `.github/workflows/failure-alert.yml` 只响应受信任的正式定时任务失败，告警历史写回旧私人仓库。
- `scripts/check_public_source.py`、隔离运行器和安全回归测试，用于发现误上传敏感数据的常见错误。

### 二、你需要配置的新仓库 GitHub Actions Secrets

到 **research-digest-cloud → Settings → Secrets and variables → Actions**：

**最关键：** 创建 `DIGEST_PRIVATE_REPO_TOKEN`。建议使用 GitHub **fine-grained personal access token**：
1. 在 [GitHub Personal access tokens](https://github.com/settings/personal-access-tokens/new) 创建新 token（不要公开）；
2. Resource owner 选择 `Tianxiang-C`，Repository access 只选择旧私人仓库 `research-digest`；
3. Repository permissions 只需 `Contents: Read and write`（Metadata read 默认），不授予组织级或全仓库权限；
4. 设置合理的过期时间，并把 token **仅粘贴到新仓库 Secret 的 Value**，不要提交代码或发聊天。

然后配置原系统运行必需的模型和 SMTP Secrets：

`OPENALEX_API_KEY`、`GEMINI_API_KEY`（或已配置的其他模型 Key）、
`SMTP_HOST`、`SMTP_PORT`、`SMTP_USER`、`SMTP_PASSWORD`、`EMAIL_FROM`、`EMAIL_TO`。

可选保留 `OPENALEX_EMAIL`、`SPRINGER_OPENACCESS_API_KEY`、`DEEPSEEK_API_KEY`、`OPENROUTER_API_KEY`、`OPENAI_API_KEY`。旧仓库的 Secret 值无法通过 GitHub API 重新读取，如本地没有备份，需重新申请或从密码管理器查找。绝不能把真实值放进 YAML、Issue 或聊天。

如果旧仓库使用了 Actions Variables `AI_PROVIDER`、`AI_MODEL`，可在新仓库中按原值配置。**暂时不要设置 `DIGEST_PRODUCTION_ENABLED`。**

### 三、先做没有邮件的验证

1. 在新仓库 Actions 里找到 **Personal Academic Digest (isolated public runner)**。
2. 点击 **Run workflow → main → preview-daily**。默认是安全的无发送预览。
3. 检查运行是否成功；新仓库 Git 路径不得出现 `data/`、`reports/`、私人订阅。
4. 检查旧私人仓库的 `data/` 和 `reports/`（可能有新的只读预览），确认新工作流只写入旧私人仓库。
5. 验证失败时，不应把私人订阅或原始 AI 全文粘贴到公开 Issue 或 Actions 日志。

### 四、正式切换（严格按顺序）

1. 确认新仓库所有提交、文件树及独立密钥扫描、CI 和预览均通过；检查 Settings → Collaborators 仅有可信写入者、Actions 权限默认只读，外部 PR 不获生产 Secrets，且新生产开关未启用。经用户确认才将 **新仓库** 改为 Public。若当前 Private 套餐不支持分支保护，公开后立即设置 main 保护（禁止强推和删除、要求可信合并及 CI，个人仓库避免要求无法满足的独立审查）；在保护和权限核实前不要启用新生产。**永远不要把旧仓库改为 Public。**
2. **先禁用旧私人仓库的 `Personal Academic Digest` 定时工作流**（Actions → 对应工作流 → `...` → Disable workflow）。同时停用旧私人仓库的 `Verify Academic Digest` 自动 CI，避免控制台以后提交订阅配置时仍消耗 Private Actions 分钟。原 `Research Digest Failure Alert` 在新告警工作流确认正常后也可禁用。控制台继续保留，不用修改 Cloudflare Worker。
3. 在新仓库 **Settings → Secrets and variables → Actions → Variables** 新增 `DIGEST_PRODUCTION_ENABLED`，Value = `true`。这才会激活公开仓库的自动调度（北京时间 09:37、10:37、14:37、22:37）。
4. 首次成功推送后核对实际收到的邮件、旧私人 `data/state.json` 和单次去重记录，确认新仓库的公开工作树仍不含私有数据。

### 五、故障与回滚

- 如果新工作流不能访问私人仓库，检查细粒度令牌的 **Repository access / Contents: Read and write** 权限以及过期日期。不要扩大到所有仓库。
- 如果新工作流异常，**先**在新仓库把 `DIGEST_PRODUCTION_ENABLED` 改为 `false`，**然后**在旧私人仓库重新启用 `Personal Academic Digest` Actions 工作流。顺序反过来可能导致重复投递。只有需要回退旧版开发流程时才重新启用旧 `Verify Academic Digest` CI。
- 原旧仓库中的订阅、AI checkpoint、历史报告、Git 提交不会因新仓库发布而丢失。
- 新仓库是 public source、旧仓库是 private data；公众能读源码和通用 CI，但不能访问私人数据。不要为处理失败把完整生产日志/邮件/PDF 上传到公开仓库。

**注意：** 公开仓库标准 GitHub-hosted runners 的计算时长通常不计入私人仓库 Actions 分钟额度；新仓库在 Private 阶段运行的测试仍会消耗账户私有分钟。其他费用与使用限制须以 GitHub 当期账单为准。
