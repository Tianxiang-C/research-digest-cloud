# PROJECT_STATE.md — Research Digest 开发状态

最后核对：2026-12-03（UTC+8）。本文件只记录可公开的技术状态，不包含个人订阅或真实凭据。

## 1. 版本与架构

- 当前生产基线：**v0.9.7.1**（2026-11-24，旧仓库 README/CHANGELOG）。
- 新源码仓库：`research-digest-cloud`，main；已公开并启用生产调度，首次正式邮件待验收，尚未正式发布独立版本。迁移代码基线 `0ea8c07a23e79b98f2fe453e1270672998e31ca1`，迁移文档基线 `8cabc9f8124ad70eae3fdd379aef63ef5f206ab3`。
- 旧仓库：`research-digest`，main，始终 Private；私人数据存储及 Cloudflare 控制台写入目标，旧 Actions 已停用（用户 CLI 确认）。
- 2026-12-03 已通过 GitHub 元数据核实新源码仓库 Public，旧数据仓库 Private。
- Cloudflare 管理控制台继续使用既有部署及旧仓库写入目标；本轮未改动部署或认证，在线部署版本未独立核验。

## 2. 已实现功能

- OpenAlex 检索，Crossref/Europe PMC 补充元数据，布尔检索、期刊、学者订阅；DOI/OpenAlex ID 去重。
- 每日 AI 快读、每周 AI 深度综述、APA 参考文献，邮件与历史文摘；Gemini/DeepSeek 等可切换模型。
- OA 全文优先（OpenAlex TEI/PDF、Europe PMC、合法 OA 位置等），证据等级标注和保守的 AI 结果核验；非 OA 回退摘要/标题。
- v0.9.7.1：每日四次调度检查（UTC+8 09:37、10:37、14:37、22:37），精简 CI 触发，检索安全上限 300；既有投递去重和失败告警保留。
- 新仓库已实现独立 Git 历史、脱敏源码迁移、空订阅模板、隔离私人数据路径、受控生产工作流、失败告警、日志抑制与公开源码扫描。参见迁移清单及提交记录。
- 2026-12-03：建立持久开发规范和状态文档，不依赖单一聊天。

## 3. 测试、部署与验收

| 项目 | 状态与证据 |
| --- | --- |
| 新源码仓库及迁移代码 | 已实现；GitHub 提交记录已核对 |
| 新仓库公开安全 CI | 已验证：提交 `0ea8c07a23e79b98f2fe453e1270672998e31ca1` 的 push 工作流 Verify Research Digest Public Source 完成且 success |
| 最新迁移文档提交 | 已核对内容；未发现对应 push 工作流记录，不声称本提交重新运行了测试 |
| 旧仓库生产推送 | 用户报告 12 月恢复；本次未独立核验真实邮件或最新生产运行日志 |
| 新仓库 Secrets 配置 | 已核对用户的 CLI 名称清单，10 项齐全；实际值未读取 |
| 跨仓库无邮件预览 | 已通过：run 47113897750，所有步骤 success，旧私人仓库产生报告提交；无公开运行 artifact |
| AI 日报预览 | 已通过：run 47114148488 completed/success；私人报告包含 AI 解读及证据等级，新增两个 AI 缓存；未分别验证模型主备及科学事实正确性 |
| 公开前安全审计 | 已初审 main 文件树、29 个可检索提交的 105 个文件变更及两次预览日志；未发现检查范围内的私有路径/常见密钥格式。用户提供 Gitleaks 独立扫描通过；main 未受保护，其他权限设置待核实 |
| 新仓库 Public、生产切换 | 已公开新仓库，旧仓库仍 Private；main 基础保护已生效；用户 CLI 确认旧工作流全部 disabled_manually，新生产变量 true；首次正式运行及邮件待验收 |

## 4. 重要约束与未解决问题

- 旧私人仓库永不公开；源码仓库不得保存真实订阅、报告、缓存、私人配置或凭据。
- 仅使用最小权限的跨仓库凭据；不把密钥值写入任何文档。公开 CI 不使用生产 Secrets；生产只允许可信 main。
- 保留现有 Cloudflare 控制台与历史记录；生产切换严格避免双重调度和重复邮件。
- 只获取 OA 正文；不开发学校 SSO 或非 OA 获取。全文不持久化，AI 数字核验不是完整科研事实核查。
- GitHub cron 非精确时钟，免费额度及外部 API 限额仍需监控；迁移期间私人 CI 仍可能消耗额度。

## 5. 下一步（按顺序）

1. 已完成：10 项 Secrets 名称核对及 `preview-daily` 验收。
2. 已完成：`preview-daily-ai` 运行及私人报告/AI 缓存验收。SMTP 实际发送、模型主备分别验证、生产开关及旧调度状态仍待核实。
3. 已完成独立 Gitleaks 最终扫描、安全加固 CI 及无邮件预览复验；下一步检查仓库可信写入者和 Actions 策略，公开后配置 main 保护，确认 SMTP 和生产切换。
4. 已完成公开及生产开关切换（用户 CLI 确认）；公开状态预览通过。下一步核实首次正式定时运行、实际邮件、旧仓库状态及去重，必要时按迁移清单回滚。
5. 迁移验收后恢复常规功能开发，按用户优先级确定后续迭代，不预先承诺未确认功能。

## 6. 开发交接

新对话先读 README、AGENTS、本文件和迁移清单，再核对最新提交及 Actions。每次重要进展更新本文件，保留具体证据。不要根据本文的历史快照推断此刻的运行状态。

## 7. Secrets 迁移进展（2026-12-03）

- 用户希望减少逐项配置操作，选择评估一次性凭据迁移。自动迁移工作流的提交被当前开发连接器的安全检查拦截，未创建或运行；没有读取、转移或记录任何真实凭据。
- 当时仍需完成新仓库 Secrets 配置（现已完成，见第 9 节）。可使用 GitHub CLI 从用户本地已有的安全配置批量导入，或在 GitHub 设置界面录入；旧仓库的 Secret 原始值不能通过 GitHub API 读取。若无本地备份，需从对应服务获取或重新生成。切换前保留旧生产运行，不启用新生产变量。

## 8. 凭据配置进展（2026-12-03）

- 用户提供的新仓库 `gh secret list` 输出已确认四项名称存在：`OPENALEX_API_KEY`、`GEMINI_API_KEY`、`DEEPSEEK_API_KEY`、`DIGEST_PRIVATE_REPO_TOKEN`。仅验证存在，尚未验证值、权限或服务连通性。
- 当时邮件六项配置仍待添加（现已完成，见第 9 节）；用户已找到可能适用的本地配置来源，须先确认发件、收件账户与现有学术文摘一致。不记录其路径或实际值。
- 下一步：完成邮件设置，核对生产开关仍未启用，运行无邮件预览，再开展完整安全审计。未切换生产或仓库可见性。

## 9. 首次跨仓库预览验收（2026-12-03）

- 用户 CLI 输出确认 10 项 Secrets 名称均已配置；无需再重复添加。未读取任何值。
- 手动 `preview-daily`：[run 47113897750](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/47113897750)，源码提交 `db9644140e0d6e8dfce31593ee6c0287b550e2ee`。GitHub API 核实 completed/success，各步骤均成功。
- 旧私人仓库新增报告提交 `6cfdd6335997753d78c6ff5342e0dbb601a8beac`，仅涉及两份 reports 文件；新仓库该运行无 artifact。证明此次预览的跨仓库读写路径成功，不能替代完整历史及日志审计。
- 非 AI、非发送模式通过；AI 模型、SMTP 实际发送、生产开关状态和分支保护仍待验证。未公开仓库，未切换生产。

## 10. AI 预览验收（2026-12-03）

- `preview-daily-ai` [run 47114148488](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/47114148488) 于 UTC+8 21:19:02 completed/success，所有步骤通过，源码提交 `ee4b1fe36116cc6c88fd29346fc935e6deca8ee0`。
- 旧私人仓库提交 `4ff111407aad70ceff6b22a11a07fa2a8c337a7e` 新增两份报告（HTML/Markdown）及两个 AI 缓存 JSON。已检查 Markdown 包含 AI 解读、全文节选级/摘要级与自动核验标记；未复核每篇论文事实，也未独立确认本次具体模型及备用切换。无运行 artifact。
- 下一阶段：完整公开前安全审计（文件树、全新仓库历史、公开日志、权限、可信 main），并核对生产开关和旧工作流状态；SMTP 真实发送仍待验收。暂不公开仓库，不切换生产。此次仅更新状态文档。

## 11. 公开前安全审计第一轮（2026-12-03）

- GitHub main 文件树返回完整列表（truncated=false）；真实订阅为空，只有示例环境及 Worker 配置，未发现私人数据目录。仅发现 main 分支，GitHub 返回 protected=false。
- 核对 29 个可检索提交、105 个文件变更的可用 patch；均成功取得，未匹配私人目录/实际配置路径或常见 GitHub/Google/OpenAI 密钥格式。此为有限规则扫描，不等于独立全历史密钥扫描；tags、其他 refs、提交元数据、任意格式 SMTP 密码及不可见历史仍未充分核实。
- 扫描两次预览的完整 job 日志（各 408 行），未匹配上述密钥格式、邮箱地址、DOI、私人报告和 AI 缓存文件名；均有私有输出抑制提示。仅覆盖两次成功路径；失败时 git rebase/push 输出等仍需审查。
- 审阅三个工作流：PR CI 只读且未引用生产 Secrets；生产限定 main 且有显式开关；故障告警限定正式定时失败。两次手动预览触发的告警均 skipped。依赖和 Actions 版本固定/供应链加固、异常日志路径、分支保护、仓库 Actions 策略尚待处理或核实。
- rulesets 查询返回当前 Private 仓库需升级或公开；branch protection 详情受连接器权限限制。生产变量、实际旧工作流启停、SMTP 发送仍未核实。保持两个仓库 Private，不启用新生产，不停止旧生产。公开前应进行本地独立历史扫描并确认仅受信任写入者；公开后立即配置可用的 main 保护，再按顺序切换生产。

## 12. 独立扫描及工作流加固（2026-12-03）

- 用户在 Mac 新克隆源码仓库，使用 Gitleaks 8.30.1 执行 `gitleaks git --redact`：30 commits scanned，约 783 KB，no leaks found。扫描时基线为 `0655ad987e21cb73bebc2b827784c90932757509`；之后的变更仍需复核。
- 本轮将三个工作流的官方 Actions 固定到当前已核对的完整提交 SHA，特权运行不使用 pip 缓存，先安装依赖再 checkout 私人仓库；私人 checkout 明确限定 main。
- 新增受限的私人 Git 持久化脚本，严格限制暂存路径、拒绝已有暂存变更、隐藏 Git 命令 stdout/stderr 并保留失败退出状态。新增回归测试；CI 和真实预览复验均已通过（见第 13、15 节）。
- 仍需验证新 CI、无邮件预览、最终全历史扫描、Actions 策略/分支保护、SMTP 真实发送及生产切换。不扩大凭据权限，不更改可见性，不停止旧生产。

## 13. 安全加固 CI 验收（2026-12-03）

- 安全加固提交 `309734497f8d6a1676dd519c922d68e8bec5454d` 的 [CI run 47115966486](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/47115966486) 已核实 completed/success。公开源码安全检查通过；Python 250 passed（5 warnings，未逐条评估），Node 46 passed / 0 failed；各执行步骤均 success。
- 下一步：用户在本地更新新仓库，再运行 Gitleaks 脱敏扫描，并在确认 `DIGEST_PRODUCTION_ENABLED` 不为 true 后执行一次 `preview-daily`，复验新持久化脚本、跨仓库写入及日志。旧生产保持不变；公开与生产切换仍需确认，SMTP 实际发送、仓库权限和分支保护待验收。

## 14. 最终扫描及生产开关核对（2026-12-03）

- 用户 CLI 确认本地 fast-forward 到 `74f8c09a57872433f24d64c0bee046d6a8ec5ae6`，Gitleaks 8.30.1 扫描 32 个提交、约 792 KB，no leaks found。
- 用户 CLI 确认新建 `DIGEST_PRODUCTION_ENABLED=false`；连接器未独立读取变量值。两个仓库的 visibility 经 GitHub 元数据再次核实均为 private。
- 加固后的无邮件预览 [run 47119724620](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/47119724620) 已由用户触发；仍须核对运行结论、私人仓库写入及日志。
- 未改变生产调度、仓库可见性及 Secrets。公开前需确认可信写入者、Actions 策略，公开后配置分支保护，再验收 SMTP 与生产切换。

## 15. 安全加固后的无邮件预览复验（2026-12-03）

- [run 47119724620](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/47119724620) completed/success，源码 `74f8c09a57872433f24d64c0bee046d6a8ec5ae6`。新隔离持久化步骤成功；旧私人仓库产生提交 `f7405bf37cee7725d0ee09e6c2482f9c1aba40f1`；无运行 artifacts。
- 检查完整 job 日志 399 行，未匹配常见密钥格式、邮箱、DOI、私人报告及缓存文件名。日志抑制和持久化成功标记存在。此次为成功路径复验，不代表所有错误路径、依赖供应链风险已消除。
- 剩余发布门槛：确认可信写入者及 Actions 策略，经用户明确确认后仅公开新仓库，配置 main 保护；旧工作流启停、SMTP 实际发送及正式切换仍待验证。新生产变量由用户设为 false；不停止旧生产，不改变可见性。

## 16. 新源码仓库公开（2026-12-03）

- 用户已手动公开新仓库；GitHub 元数据核实新仓库 public、旧仓库 private。main 仍 protected=false，rulesets 返回空列表。
- 旧生产仓库最新可见定时运行 47063658082 为 success；未确认实际收到邮件或当前工作流启停设置。新生产此前由用户设为 false，本轮未修改。
- 用户公开前提供 Actions 设置截图，默认 token 只读、不允许 Actions 创建/批准 PR，私人 fork PR 工作流未启用。随后建议限制官方 Actions、要求完整 SHA；保存情况和公开后的权限尚未核实。协作者完整列表受连接器限制，仍须用户核实。
- 下一步：配置 main 保护及公开后的 Actions 策略，确认可信写入者；再按迁移顺序停止旧调度、验证邮件及启用新生产。此次只更新公开状态文档。

## 17. main 基础分支保护验收（2026-12-03）

- GitHub API 核实规则 `Protect main`（ID 28663502）处于 active，目标默认分支，规则 deletion / non_fast_forward，无 bypass actors；main protected=true。仅禁止删除和非快进推送，不要求 PR 或 CI；可信写入者仍是安全前提。
- 用户报告公开后的权限设置已完成；连接器不能独立读取完整协作者及 Actions 策略，最终由用户核实。两个仓库可见性再次核实为新 public、旧 private。
- 已核对旧仓库工作流文件为 digest.yml、tests.yml、failure-alert.yml。切换前建议先在公开状态下执行一次不发邮件的预览以确认新 Actions 策略与运行环境；确认成功且无旧运行尚未结束后，依序停用旧工作流并启用新生产。未执行任何生产切换；SMTP 实际投递待验收。

## 18. 生产调度切换（2026-12-03）

- 公开状态下无邮件预览 [run 47124516266](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/47124516266) 已核实 completed/success，全部步骤成功。旧私人仓库提交 `7b3b25b7923b3d8a39eb224c432ad274f0e6456d` 新增两份报告；无 artifacts。399 行完整运行日志未匹配常见密钥格式、邮箱、DOI、私人报告或 AI 缓存文件名，存在私有日志抑制及持久化成功标记。故障告警正确跳过。
- 用户提供 CLI 回显：旧 `digest.yml`、`tests.yml`、`failure-alert.yml` 全部 disabled_manually，所列最近五次旧运行均已结束；随后设置新 `DIGEST_PRODUCTION_ENABLED=true` 成功。连接器无法独立读取变量和工作流启停设置；以用户 CLI 为证据。旧仓库不再承担生产调度；新仓库成为生产执行端。
- 新生产 cron 保持 UTC+8 09:37、10:37、14:37、22:37，实际触发可能延迟，按配置与投递记录决定是否发信。尚未观察到切换后的正式定时运行，SMTP、实际邮件与去重验收待完成。旧控制台源码静态检查未发现 Actions dispatch 路径，未对实际在线控制台做功能测试；未修改 Cloudflare、密钥、业务逻辑或仓库权限。
- 若正式运行失败，先关闭新生产变量、确认无在途新生产任务后再启用旧 digest 与故障告警；避免双调度。首次投递验收完成后恢复常规开发。

## 19. 文献编辑优先级与整期综述（2026-12-03，开发分支）

- 新需求：优先高分区期刊/高影响力或关注作者；日报和周报改为连续综合正文、正文引文和统一 APA 参考文献，实际施引论文与普通论文同等分析。单纯引用计数变化不虚构施引文章。
- 已在 `feat/editorial-review` 建立 [draft PR #1](https://github.com/Tianxiang-C/research-digest-cloud/pull/1)，最新功能提交 `785fa13b8623a1def9d81c9eb448681df6130e89`。实现可选期刊/作者优先级（已核实的 ISSN 分区数据可配置；OpenAlex 两年平均被引及作者 h-index 仅作代理指标）、保留旧记录的公平槽位、全局综述的来源 ID 验证、真实书目渲染、施引论文真实发表日期及来源保留。最多六次附加批量指标查询，失败降级；AI 综合失败明确标注并保留已核验信息/题名及书目。
- 首版提交 `8148cd0cbefb1f104fd150fc72be525993f72588` 的 PR CI 47128397378 已通过：Python 255 passed（5 warnings），Node 46 passed。后续提交 CI 已通过（见第 20 节）；真实无邮件预览尚未执行，不声称新版已部署。
- 两个功能开关默认关闭，尚未修改私人订阅配置、生产 main 业务代码、Secrets 或 Cloudflare 部署。下一步：通过最新 CI 后审查合并、为不发邮件的试读配置新格式，验证整期引文覆盖/施引论文/排序，再启用正式格式。尚无授权的 JCR/中科院分区数据集，不能自动声称正式分区；控制台设置与指标缓存、历史元数据覆盖、真实 AI 效果及首次迁移正式投递待验收。

## 20. 编辑综述开发分支 CI 验收（2026-12-03）

- 最新提交 `785fa13b8623a1def9d81c9eb448681df6130e89` 的 [PR CI 47128791900](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/47128791900) completed/success；Python 258 passed（5 warnings，日志显示 OA XML 元素真值判断弃用警告），Node 46 passed/0 failed；公开源码检查及全部步骤通过。较迁移基线新增 8 项测试，覆盖优先级、旧记录公平性、引用 ID、施引论文去重及日期、全局综合和保守降级。
- PR #1 仍为 draft、未合并；测试使用模拟输入与模型输出，未验证真实 OpenAlex 指标响应、实际 AI 综合质量或正式分区数据库。待审查合并策略、试读配置及无邮件预览，再启用新版。此次仅更新状态文档，不改变正式推送格式或调度。

## 21. 编辑综述源码合并及独立试读入口（2026-12-03）

- 用户同意合并已测试的新功能，正式格式暂不开启。新增 `preview-editorial` 模式（功能提交 `bfde5819d277e345cb8f6b11342690551b50c3c9`），仅在该次无邮件运行的内存配置启用综述、日报 AI 和编辑优先级，强制保存私人预览报告，不修改 YAML、投递回执、激活状态或生产开关；无待通知记录时取至多 5 篇历史已通知样本试读。
- [PR CI 47130054257](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/47130054257) completed/success：Python 259 passed（5 warnings），Node 46 passed/0 failed，源码安全检查通过。PR #1 已合并，main merge commit `3a8cf474562a61e6bb0e03b4c7ec689ba1895848`。合并后 CI 47130220582 已通过（Python 259 passed，Node 46 passed，安全检查通过）。
- 下一步由用户手动触发 `gh workflow run digest.yml -R Tianxiang-C/research-digest-cloud --ref main -f mode=preview-editorial`，核对真实私人报告、正文引文、来源和排序指标覆盖。未实际执行真实 AI 试读；正式分区数据、历史作者/期刊 ID 覆盖、控制台设置及首次迁移正式投递仍待验收。保留现行生产调度和默认旧格式，不修改 Secrets 或 Cloudflare。

## 22. 合并后 CI 及首次真实试读（2026-12-03）

- [main CI 47130220582](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/47130220582) completed/success：305 项测试通过（Python 259，Node 46），5 项原有 Python 警告；公开源码安全检查通过。
- 用户已触发 [preview-editorial 47130576836](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/47130576836)，源码 `b3dc8a82ecf605ef72d0228c8eb80ba59b632721`。首次核查时授权、依赖安装和私人数据 checkout 成功，文摘执行中，尚未确认报告写回或 AI 综合结果。不改变正式格式及生产设置。

## 23. 首次整期综述真实试读验收（2026-12-03）

- [run 47130576836](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/47130576836) completed/success，UTC+8 22:46:36 至 22:48:07，所有步骤成功。旧私人仓库提交 `92fe749f697c3fab616799d3c00010e5a2800301` 仅新增两份预览报告及三个 AI checkpoint，无投递状态文件变更。
- 私人 Markdown 和三份 AI checkpoint 实际核对：15 篇论文、15 条被引计数动态；13 篇通过单篇基础核验进入跨论文综合，2 篇解读被隐藏并退回题名提示。参考文献覆盖全部 15 篇，未发现重复书目。全文节选级 11 篇、摘要级 4 篇。该次没有实际施引论文样本，不能验收真实施引分析；公开日志抑制使本次指标请求及真实排序效果无法独立确认。自动检查非完整事实核查。
- 内容评价：整期综合及引用链已实现，但过长单段仍接近逐篇拼接，开头同时引用 11 篇且将传统 CLPM 与 RI-CLPM 的个体内外分离能力混为一谈；应按主题/方法组织，控制一处引文数量、增强跨研究比较，并核验复合断言对应每篇证据。原书目作者多为 OpenAlex literal 全名，未达到理想 APA 作者姓氏/首字母格式；需有界补全结构化作者。两篇核验失败应明确标示而非让读者误以为没有摘要。被引次数变化占据较多正文，应折叠/压缩，实际施引论文优先，单纯计数不占用过多论文配额。以上为建议，尚未实施。
- 首次真实试读技术通过、编辑质量需进一步优化；暂不启用新版正式格式，不修改私人配置或生产调度。

## 24. 第二轮编辑质量改进（2026-12-03）

- [PR #2](https://github.com/Tianxiang-C/research-digest-cloud/pull/2) 功能提交 `2cce61c2812b472092445c3f9aa619a558b7e634` 已通过 [CI 47132256042](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/47132256042)：Python 264 passed（5 warnings），Node 46 passed，公开源码安全检查通过，共 310 项。已合并 main `8b6c35bce91f3f690d23262e5a044126c2399f25`；合并后 CI 47132492102 已通过（Python 264 passed，Node 46 passed，安全检查通过）。
- 综述改用主题自然段结构，每句最多四篇真实引用；新增针对 CLPM 与 RI-CLPM 混淆及个体内外效应依据不足的保守检查；AI 核验失败的论文明确标记，保留真实书目。自动核验仍不是完整事实核查。
- 引文优先使用 Crossref 结构化作者信息（精确 DOI 核对，单期最多 25 次、40 秒时间预算，单次请求超时不超过 5 秒）；未获可靠姓名时保留原始姓名。同一作者年份冲突仍采用明确的编号区分，尚未实现完整 APA 年份后缀消歧。
- 综述模式下论文和单纯被引计数分别限额（论文沿用现有上限、计数默认 20 条，按学者合并展示）；真实施引论文加少量优先分。历史 OpenAlex 作品 ID 补齐作者和期刊 ID 最多两次批量请求，影响力指标最多六次批量请求；结合已有主题相关性及积压公平策略。私人报告附候选期刊/作者指标覆盖及正式分区覆盖。正式分区数据集仍未接入。
- 下一步：在 main 使用 `preview-editorial` 再次试读，验证主题段落、真实姓名、指标覆盖和引用计数压缩。真实施引论文仍需有对应样本；计数追踪不能等同于施引关系追踪，现有施引检索上限亦限制覆盖。未修改私人配置、生产调度、Secrets 或 Cloudflare；新版正式格式保持未启用。首次迁移正式投递仍待验收。

## 25. 第二轮真实试读：技术通过，综合未通过（2026-12-03）

- [preview-editorial 47133590099](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/47133590099) completed/success，UTC+8 23:01:47 至 23:04:59，源码 `d71871ae8f62bcb34a17deb4ce34cd5a54d4621d`。私人提交 `c6c7726c7222b58e1827b6125da8da18b15810b9` 仅有两份报告和三份单篇 AI checkpoint，无投递状态变更；无 artifacts，399 行公开日志未匹配常见密钥格式、邮箱或 DOI。
- 私人报告及新增 checkpoint 实查：30 篇真实论文及独立 20 条计数事件；结构化作者 25/30，候选 239 篇中期刊指标 199、作者指标 103、正式分区 0。计数事件已压缩为一句学者汇总；本期仍无实际施引论文样本。参考文献 30 条，同作者同年仍采用编号消歧。
- 重要失败：报告明确显示“综合未生成”，实际回退为分段逐篇解读/题名，不符合用户所需综述。三个新增单篇 checkpoint 含 22 条解读（4 条核验警告、3 条标题级，其余 15 条可综合）；报告另外 8 篇未获得单篇解读。没有新增综合 checkpoint。公开日志仅显示进程成功，无法判断具体模型失败或 schema/证据校验原因，不能把技术成功等同于内容成功。候选指标覆盖证明获得指标，但不证明排序权重最佳。
- 下一步建议：增加仅保存在私人报告中的无敏感内容分阶段诊断（批次数/完成率/综合失败类型）；降低单批负荷并有界拆分失败批次；大型综述使用分主题小批综合及有界重试，保留证据核验和引用覆盖；改善回退内容和中文术语，并检验高相关性筛选及实际施引样本。未实施后续修复，不启用正式新格式；不修改私人配置或生产调度。

## 26. 第三轮生成架构优化（2026-12-03）

- [PR #3](https://github.com/Tianxiang-C/research-digest-cloud/pull/3) 功能提交 `2d2335efd3de54d9da8b98219157b57a71bbc2db` 已通过 [CI 47135431390](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/47135431390)：Python 269 passed（5 warnings），Node 46 passed，公开源码安全检查通过，共 315 项；main 合并提交 `339f0182c8ae9eef0e4817cb553c1238ec9ac061`。
- 综述模式单篇快读每批最多 4 篇，优先无具体统计数值的研究发现概述；标题级不额外调用模型，失败批次最多增加 4 次拆分逻辑调用（软时间预算 360 秒，不是硬超时）。保留原有模型 fallback 及缓存，legacy 快读不变。
- 可综合论文多于 8 篇时使用严格 ID 分组校验，主题分组失败退回本地题名相似度分组。各组最多 8 篇，独立综合并保持既有证据核验，失败可拆分（至多 4 次额外拆分调用；整个综合逻辑调用最多 12 次，软预算 240 秒）。成功组保留；未成功的引用只如实说明未纳入结论，全部失败仍标注降级。没有额外全局润色模型调用，避免重现整期单点失败；不声称已完成跨主题比较。现有 provider fallback/SDK 重试会使实际请求数高于逻辑调用数。
- 私人报告新增单篇完成率、失败批次、拆分次数、主题分组方式、成功/失败组与有限错误分类（无原始错误、密钥、模型响应）。校验原因能分类，其他 provider/transport 失败仍不能区分具体 HTTP 原因。只有计数事件时预览允许选取历史论文，不写回执。
- 下一步：用户再次触发 `preview-editorial`，检查真实综合覆盖、失败诊断及文献质量；合并后 CI 和第三次真实试读待验收。未启用正式新版、未修改私人配置、生产调度或 Secrets。正式分区数据及实际施引样本仍待验收。
