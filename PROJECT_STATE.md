# PROJECT_STATE.md — Research Digest 开发状态

最后核对：2026-12-10（UTC+8）。本文件只记录可公开的技术状态，不包含个人订阅或真实凭据。

## 1. 版本与架构

- 当前生产基线：**v0.9.7.1**（2026-11-24，旧仓库 README/CHANGELOG）。
- 新源码仓库：`research-digest-cloud`，main；已公开并启用生产调度。截至 2026-12-08 多次 schedule 运行成功，私人运行状态确认日报/周报 SMTP 接受；新版综述式正文策略尚未切换。PR #22 合并后基线：`84c7f8516dea66de90fa5e253c39882e1b8f6bc2`；OpenAlex 每日额度与全文成本保护 PR #23 已于 2026-12-09 通过 Squash Merge，合并提交 `a30538b8629c7b6cffc89de51b5ee97fed1d6237`；合并后 CI 与真实无邮件预览均通过，预览的跨文献综合仍未生成（见第 50 节）。PR #21 合并提交 `589b04ab2d1308f2f223e3ffb781f3c7b38a0a20`，PR #22 合并提交 `5dcef41eedf12ff915009bbae0c35b5e5773dced`。迁移代码基线 `0ea8c07a23e79b98f2fe453e1270672998e31ca1`，迁移文档基线 `8cabc9f8124ad70eae3fdd379aef63ef5f206ab3`。
- 旧仓库：`research-digest`，main，始终 Private；私人数据存储及 Cloudflare 控制台写入目标，旧 Actions 已停用（用户 CLI 确认）。
- 2026-12-03 已通过 GitHub 元数据核实新源码仓库 Public，旧数据仓库 Private。
- Cloudflare 管理控制台继续使用既有 Worker 与旧私人仓库写入目标；已接入公开源码仓库的自动构建。最新部署版本 `18eb375a-2e12-446f-b83f-4277f5b7a6a4`，100% 流量；原 OAuth、ASSETS 与私人仓库绑定已回读核对。学术文摘 favicon 已改为靛蓝色论文＋放大镜，与湖工借阅图标区分。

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
| 旧仓库生产推送 | 2026-12-08 私人状态显示日报 SMTP 接受于 11:44，最近周报 SMTP 接受于 12-06 17:25；见第 41 节 |
| 新仓库 Secrets 配置 | 已核对用户的 CLI 名称清单，10 项齐全；实际值未读取 |
| 跨仓库无邮件预览 | 已通过：run 47113897750，所有步骤 success，旧私人仓库产生报告提交；无公开运行 artifact |
| AI 日报预览 | 已通过：run 47114148488 completed/success；私人报告包含 AI 解读及证据等级，新增两个 AI 缓存；未分别验证模型主备及科学事实正确性 |
| 公开前安全审计 | 已初审 main 文件树、29 个可检索提交的 105 个文件变更及两次预览日志；未发现检查范围内的私有路径/常见密钥格式。用户提供 Gitleaks 独立扫描通过；main 未受保护，其他权限设置待核实 |
| 新仓库 Public、生产切换 | 已公开新仓库，旧仓库仍 Private；旧仓库 Actions 已停用；生产变量 true 已由 main CI 输出布尔状态核实；12-05 至 12-08 多次 schedule success，12-08 私人状态确认日报 SMTP 接受 |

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
- 下一步：用户再次触发 `preview-editorial`，检查真实综合覆盖、失败诊断及文献质量；合并后 CI 与第三次真实试读已核查（见第 27 节）。未启用正式新版、未修改私人配置、生产调度或 Secrets。正式分区数据及实际施引样本仍待验收。

## 27. 第三轮真实试读（2026-12-03）

- 合并后 CI 47135613959 completed/success，Python 269 passed（5 warnings），Node 46 passed，公开源码安全检查通过。真实 [preview-editorial 47135853742](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/47135853742) completed/success，UTC+8 23:13:02 至 23:18:33。私人提交 `614c27783b1c0d3c6f19e372f8a6d10559f847ec` 只含 17 份 AI checkpoint 和两份报告，未变更投递状态；无 artifacts，399 行公开日志未匹配常见凭据、邮箱或 DOI。
- 私人报告实际检查：30/30 篇完成单篇阶段（含 3 篇标题级），无失败批次；5 篇存疑、22 篇可综合，成功纳入 20 篇（20/22=90.9%，20/30=66.7%）。主题分组模型成功，原始 9 组，拆分 2 次，成功组 9、失败组 2，逻辑调用达 12 次上限；诊断 method=1、schema=1、budget=1，两个有基础解读的研究未纳入结果。结构化作者 25/30，候选期刊覆盖 199/239、作者 103/239、正式分区 0；20 条计数事件仍为一句汇总，无真实施引样本。参考文献 30 篇。
- 结论：分批处理与局部成功保留真实有效，第二轮整期综合失败已缓解；但正文仍有 9 个结果段落及一个限制段落，多处是单篇复述，主题分组过细，跨研究综合有限，个别预测性措辞偏因果。基础核验非原文事实核查，不能保证所有研究结论准确。建议下一轮优先控制日报论文规模、相关性、主题组数和冗余，考虑已核验分主题段落的受限整期润色（失败保留成功主题），不要简单无限增加调用预算。是否调整日常论文上限及启用新格式由用户决定；未改私人配置、生产开关、调度或代码。

## 28. 第四轮精选推送与整期润色（2026-12-03）

- [PR #4](https://github.com/Tianxiang-C/research-digest-cloud/pull/4) 功能提交 `f85630239a5746b729c0de8682b84b6f656975ca` 已通过 [CI 47138056903](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/47138056903)：Python 274 passed（5 warnings），Node 46 passed，公开源码安全检查通过，共 320 项。main 合并提交 `c699648c8366ab0f4fc4546246c86da5235314fc`，合并后 CI 47138245296 已通过（Python 274，Node 46，安全检查通过）。
- 用户认可少而精方向。综述模式新增 `dual_delivery.review_daily_max_papers`（1–30，默认 15，并受原 daily_max_records 限制），计数事件独立额度不变；后台发现、待通知队列和未入选回执不变。排序提高现有主题/方法及关注词规则权重，综述模式每订阅三次优先排序一次最早积压，仍保留订阅轮询。影响力/正式分区规则与既有施引加权不变；不是硬过滤，方法学订阅仍可入选，实际相关性待试读。旧模式不变。
- 十五篇及以内模型主题分组最多四组；提示减少重复背景和引文。成功主题段落可进行一次整期润色，限定原已综合引用 ID、既有证据核验及正文长度不增加，保持 12 次逻辑调用和 240 秒软预算，失败保留成功分组。不保证任何运行一定压缩至四个段落；分组重试/限制说明可能增加段落。诊断记录实际润色结果和入选数/上限。自动核验不等于语义级完整事实核查。
- 下一步：再次手动 `preview-editorial`，核对精选 15 篇、实际主题匹配、综述段落与引用完整性、润色是否通过、耗时和指标覆盖。正式新版未启用，未修改私人 YAML、生产调度、Secrets 或 Cloudflare；周报原上限保留，真实施引样本和正式分区数据仍待验收。

## 29. 第四轮精选日报真实试读（2026-12-03）

- [preview-editorial 47138574527](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/47138574527) completed/success，UTC+8 23:26:31 至 23:29:33（182 秒，较上一轮 331 秒减少约 45%）。main CI 47138245296 通过（Python 274 passed、5 warnings，Node 46 passed）。私人提交 `f39c86303b93aa74b12458ce9f9c909a9c9132dc` 只新增 8 份 AI checkpoint 及两份报告，未变更投递状态；无 artifacts，399 行公开日志未匹配常见凭据、邮箱或 DOI。
- 实际入选 15/15 篇，候选 239 篇，期刊指标 199、作者指标 103、正式分区 0。结构化作者 15/15；15/15 完成单篇处理，无失败批次或标题级，3 篇核验存疑，12 篇可综合，实际综合 8 篇（66.7% 可综合、53.3% 全部）。模型分两组（8/4），拆分 2 次，成功组 3、失败组 1，逻辑调用 8；method=1、references=1、schema=2。整期润色未通过，保留合格组。正文三个结果段落及一个限制段落，20 条计数事件简短汇总，无实际施引论文样本。
- 编辑评价：篇幅和运行时间下降，主题相关性筛选引入更多核心领域文献，但高相关性结果覆盖仍不足：按题名识别的 6 篇身体意象／外貌比较／进食相关论文中，只有 1 篇纳入结果综合；3 篇单篇核验存疑、2 篇有单篇解读却综合未通过。仍见跨不相干主题机械拼接及重复引文。四篇有基础解读却未综合的文献可考虑采用精简的已核验单篇句子作为独立保底（明确标注而非声称完成综合），优先处理核心主题；对存疑解读可在限定预算内仅依据原材料重试并重新核验，不放宽标准。建议下一轮以覆盖与证据准确为主，不再单纯调整额度或重写架构；真实期刊分区、施引追踪覆盖、正式推送均未验收。未改私人设置、生产开关或源码。

## 30. 第五轮研究发现保留与保守重试（2026-12-03）

- [PR #5](https://github.com/Tianxiang-C/research-digest-cloud/pull/5) 功能提交 `e1c19db49297ca092cf96604da4421e9803223b1` 已通过 [CI 47140396775](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/47140396775)：Python 277 passed（5 warnings），Node 46 passed，公开源码安全检查通过，共 323 项。main 合并提交 `414ef7a76a1319ce8de26ce36f34758556efba44`；合并后 CI 47140588950 已成功。
- 保持综述日报 15 篇默认上限、后台检索及待通知队列不变。已入选论文的 AI 解读优先考虑核心主题题名、已配置关注词及实际施引上下文；综述分组也按该顺序优先处理。仅是处理优先级，不额外删除文献。
- 单篇核验存疑时，在已有软时间预算内最多增加 3 次单篇重新解读逻辑调用，复用原始摘要／OA 正文材料，不复用被拒绝的模型断言；要求保守、简短、不写具体统计数字、显著性及强因果措辞，通过原证据核验与额外方法检查才替换存疑解读。失败保留原隐藏状态，成功缓存，诊断分别记录重试和恢复数。基础核验不是完整事实核查。
- 跨论文综合失败时，对已有合格单篇解读的研究发现追加方法学和基本证据检查，合格则原样保留于补充段落，明确区分单篇保底与跨论文综合成功；不通过者仍隐藏结果。无额外保底模型调用，综合 12 次逻辑调用上限不变。新增合成测试覆盖保守重试、失败后保底以及主题优先。
- 下一步：用户手动运行 `preview-editorial`，检查实际恢复数、单篇保底数、核心主题研究发现保留率、综合质量与总耗时。正式新版尚未启用，未修改私人 YAML、生产调度、Secrets 或 Cloudflare。正式分区数据和真实施引论文样本仍待验收。

## 31. 受控免手动预览入口（2026-12-04）

- 用户希望无需重复操作终端或 Actions。现有连接器无 workflow_dispatch 能力；新增仅由可信 main 的固定请求文件路径变更启动的 `preview-editorial` 入口。请求内容不作为命令或参数读取。提交触发时强制无生产授权、无 SMTP 凭据、只持久化私人报告及缓存；失败提醒仍仅对正式 schedule 失败发送。沿用现有并发锁、隔离 checkout、日志抑制及生产调度。不增加密钥、权限或对外服务。
- 入口需经 PR 安全测试及真实提交触发验证；未启用新版正式推送。
- PR #6 已通过 CI 47248316022（Python 279 passed、Node 46 passed、安全检查通过，共 325 项）；已合并 main `3ff4d012591746b92312faa1f9b968de91cd0796`。首次请求提交 `e181cae6ec9ec4d5d0f6b78c3ba20e642e6d3a54` 成功推送，GitHub 已创建 [无邮件试读 run 47248477711](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/47248477711)，当前 queued，报告及私人写入尚待验收。另有正常无密钥 CI。今后用户要求试读时只更新请求序号一次，先确认无同类进行中运行，不需要用户手动操作；不得把请求文件用于正式发送。

## 32. 第五轮真实试读及免手动入口验收（2026-12-04）

- [自动触发 run 47248477711](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/47248477711) success，UTC+8 10:02:31–10:05:32（181 秒）；请求提交 `e181cae6ec9ec4d5d0f6b78c3ba20e642e6d3a54` 的 CI 47248477576 成功，前一个合并 CI 因并发取消。私人提交 `afa54b7c1d52c9c78710754d1f075bf36cb1fe5f` 只含 11 份 AI 缓存及两份报告；无 artifacts，404 行公开日志未匹配常见凭据、邮箱或 DOI。免手动触发已实测成功，失败提醒未执行。
- 私人报告 `preview-editorial-2026-12-04_1002.md`：15/15 完成单篇处理，2 篇存疑重试恢复 1 篇，最终 14/14 可综合论文均纳入，核心主题 6/6，结构化作者 15/15。5 个结果段落加限制段落，整期润色未通过并回退，保底未使用；仍有重复和个别预测性措辞问题，自动核验非完整事实核查。正式格式未启用，建议结束核心架构反复迭代。计数事件 20，真实施引仍无样本；正式分区 0。当前私人配置四处计数开关开启，具体施引仅一处开启。正式定时运行未在当前查询结果中找到，不声称已验收。

## 33. 近期施引追踪（已合并）

- 新增可选 `scholar_citing_strategy: recent_window`：不受累计被引 100 次限制，默认监测每位学者已追踪的高被引前 10 篇作品，查询近 90 天发表的实际施引文章；最多每目标 100 条，查询不完整、关系不符或日期异常不推进基线。首次完整快照静默建立基线，另设累计 ID 注册表并兼容旧回执，避免重复提醒。默认 snapshot 不变；仍需每个来源启用 track_citing_papers。查询按发表日期，不等同于数据库更新日期，会漏掉窗口之外新收录的旧论文。未改变私人配置，需 CI 及真实只读施引样本验收后再考虑启用。
- PR #7 CI 47249456098 通过（Python 282、Node 46，共 328 项），main 合并提交 `2ad1c14b818487c71c42a20384f1146309583e89`。

## 34. 真实施引样本无邮件试读（2026-12-04）

- 增加独立 `preview-citing` 模式与固定 `.github/citing-preview-request.txt` 触发入口。只读取当前已启用具体施引追踪的学者（最多 2 位）、每位高被引前 3 篇作品，核验近 90 天真实引用关系，至多 6 篇独立期刊施引论文进入现有 AI 综述。只用临时内存，样本不冒充新发现提醒，不更新基线或回执。独立工作流共享生产并发锁，不提供 SMTP 凭据或发送权限，仅保存私人报告和缓存。待 CI 及真实样本验收。
- PR #8 CI 47250278595 通过（Python 284、Node 46，共 330 项；5 条旧警告；公开源码安全检查通过）。main 合并提交 `4fe4fda983e868504ff8db53ea5c0187339adc4b`。首次请求 `0d769f3a720c2f047ad92720f6dd5000623276d0` 已成功提交，真实 [run 47250431726](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/47250431726) 已触发并运行中；无邮件、无生产配置修改，真实结果及合并后 CI 尚待检查。下一步核对私人报告的样本数、引用关系、作者信息、实际综合覆盖及仅报告/缓存写入；如无足够样本，不能视为内容验收通过。尚未启用新版正式推送或近期施引策略。

## 35. 真实施引样本验收（2026-12-04）

- run 47250431726 成功，私人报告 `preview-citing-2026-12-04_1017.md` 实查：2 位学者、6/6 目标完整核验、171 条近期真实引用关系、6 篇独立期刊论文全部完成解读和综合，作者信息 6/6，重试恢复 1 篇。只表示样本，不是新增提醒。私人提交 `2152891708942f9cea257d44537a4a8aaaaae51b` 仅 4 份 AI 缓存与两份报告；无 artifacts，385 行公开日志未匹配常见密钥、邮箱或 DOI；请求 CI 47250431720 通过（284 Python、46 Node）。综述仍偏笼统、个别团体作者 APA 格式不佳，未证明持续追踪基线或正式 SMTP 实际运行。

## 36. 控制台新版设置（已合并，待部署）

- 新增综述开关、日报 AI 开关、精选篇数、计数独立额度、编辑优先级及 OpenAlex 指标开关、施引策略/窗口/代表作数。沿用认证和 YAML 并发保护；默认关闭综述与影响力排序，原施引模式默认 snapshot；服务器保留正式分区等高级字段，拒绝越界值。仅公开源码开发，未改变私人生产配置或 Cloudflare 部署。待 CI、部署及实际配置回读验收。
- PR #9 CI 47251478716 成功，Python 284 passed（5 warnings）、Node 48 passed、公开源码安全检查通过，共 332 项；main 合并提交 `c4bff372b86564a495593819595bb7c73fdac452`，合并 CI 47252640787 成功。

## 37. 控制台部署准备及正式运行核查（2026-12-04）

- Cloudflare 已核实既有 `research-digest-console` Worker 及原 GitHub OAuth、ASSETS、私人仓库配置绑定存在；当前版本 `fe5630dd-baf6-487d-9f40-739fec5d065a`，100% 流量。按 Worker tag 查询无 Workers Builds 触发器。未改 Worker、认证、密钥或连接权限；无可直接调用的现有部署链路，暂不使用其他项目的构建令牌或尝试绕过静态资源上传认证。
- 原私人仓库 4 个控制台文件与公开迁移基线逐一比对一致后，将已验收的 `console/public/app.js`、`console/public/index.html`、`console/src/schema.mjs`、`console/tests/schema.test.mjs` 同步到私人 main 提交 `ce3533db1491649ad46678b6e482424540e4c397`（仅此四文件）。原私人 wrangler.jsonc、订阅、数据、缓存、密钥均未改。可由现有私仓本地 clone 的 console 目录执行 `npm install && npm run deploy`，保留现有登录和仓库指向；或一次性配置该 Worker 的专用 Git 自动构建（权限需核实）。尚未部署，不能声称新网页已上线。
- 另发现公开 digest workflow 状态 active，但截至此次查询无 schedule 运行记录；私人 status 最近扫描及日报时间均为 2026-12-03 16:07:19 +08:00，最近周报 2026-12-01 12:57:13 +08:00。连接器不支持读取该 Actions variable endpoint；无法重新验证 DIGEST_PRODUCTION_ENABLED 或判断无定时事件的确切原因。之前用户已设置 true 的记录不等同于本次实测。正式调度及 SMTP 仍需验收，未修改生产配置或调度。下一步优先部署现有 Worker、回读登录和设置，再核查定时任务与正式新版启用；不新增重复发信任务。

## 38. 部署与定时诊断（2026-12-04）

- 公共源码新增 `console/wrangler.build.jsonc`：现有 Worker 名称、原兼容日期、ASSETS worker-first、keep_vars，不含私有变量或秘密。拟使用公开仓库 main、console 根目录、仅 console/** 构建，npm test 后 Wrangler deploy。现有登录及私人数据指向保持。
- 将原四个 UTC 检查时段拆成独立 cron 表达式，时刻完全不变，尝试刷新 GitHub 调度登记；无新增发送工作流、生产授权逻辑不变。公开 CI main push 仅输出生产变量是否等于 true（布尔结论，无 Secrets、无私人 checkout），以便验证此前设置。待 CI、构建连接及正式 schedule 验收。
- PR #10 功能提交 `3585d663af9f3396eb712ba27980c62c66d9de16`，CI 47254129248 成功（287 Python、48 Node，共 335 项；安全检查通过）。main 合并 `d31dfa7075046192477a470bfbe454ebfb481b3c`；合并后 CI 47254235294 同样成功，并在实际运行输出 `Production readiness flag: enabled`，确认当前变量为 true。仍无正式 schedule 运行验收；拆分 cron 为尝试刷新，不保证平台已恢复。
- Cloudflare 连接公开源码仓库成功，既有 Worker `research-digest-console` 新增生产构建触发器（main、console/**、/console、npm test、`npx wrangler deploy --config wrangler.build.jsonc --keep-vars`，禁用构建缓存）。采用账户已有通用 Workers Builds 授权，不新建 API token、不读取 token 内容，不修改其他项目。首次精确提交构建 `e5dd1f15-65e2-4446-8f47-a91e00de510d` success，2026-12-04 10:48:18 +08:00 部署新版本 `19eefc3e-0e9e-482f-bcc2-1ef3b5e335b1`，100% 流量；回读 ASSETS、OAuth/会话秘密绑定名称及私人 repo owner/name 均正确。原版本 `fe5630dd-baf6-487d-9f40-739fec5d065a` 可用于回退。登录后实际页面与配置保存尚未验收。生产网站 https://research-digest-console.cuitxpsy.workers.dev 。今后公开 main 的 console/** 提交可触发构建，私人仓库仍仅作为数据配置来源，不需持续同步控制台源码。
- 尚未修改私人订阅或启用新版综述及近期施引策略；先确认调度恢复和登录/设置回读，再切换生产内容。正式期刊分区尚无授权数据。

## 39. 控制台品牌图标（2026-12-04）

- 按用户要求新增本地 SVG favicon：沿用控制台青绿色，白色打开书本与简化文字线条；页头同步使用同一图标。HTML 使用带版本查询参数的图标地址减少缓存影响，不引入外部资源。仅修改静态界面及测试，不改登录、推送或私人配置。待 CI 及 Cloudflare 自动构建验收。
- PR #11 已合并 `c9c2d504788847b8606e9ba2da79088c94d70136`，CI 47266393776 成功（287 Python、49 Node，共 336 项，安全检查通过）。首次青绿色书本图标 build `6e91f95d-17fc-4f21-b22c-d74909ea847f` success，后因用户反馈与湖工借阅图标相似而被下一版替代。

## 40. 学术文摘与湖工借阅图标区分（2026-12-04）

- 用户指出前版青绿色书本与湖工借阅图标相似。学术文摘改为靛蓝色论文与放大镜图形，页头与 favicon 同步，缓存版本 v=2，页头底色同步；不调整全站配色、湖工借阅或任何生产数据设置。
- PR #12 合并提交 `f0eb36b1037e8550a8129c4959eda8ca2be641ff`；CI 47266780641 success（287 Python、49 Node，共 336 项，安全检查通过）。Cloudflare build `54cc7f7d-8479-4d3e-8016-130e337b8734` success；部署版本 `18eb375a-2e12-446f-b83f-4277f5b7a6a4` 已承接 100% 流量。

## 41. 正式调度恢复与新对话交接（2026-12-08）

- 新公开仓库 main 当前提交：`f0eb36b1037e8550a8129c4959eda8ca2be641ff`。该提交 CI run 47266885653 success；Python 287 passed、Node 49 passed，公开源码安全检查通过。
- 正式 schedule 已恢复：2026-12-05 至 2026-12-08 可见多次 schedule runs success；最新 run 47981163441 于 2026-12-08T03:44:29Z 完成 success。生产启用变量在 12-04 main CI 已通过布尔诊断确认 enabled。旧私人仓库 Actions 仍保持停用。
- 私人状态文件（不复制到公开仓库）显示：最近扫描 2026-12-08 04:08:02 +08:00，健康状态 complete；`last_daily_at` 为 2026-12-08 11:44:46 +08:00，`last_weekly_at` 为 2026-12-06 17:25:07 +08:00。代码仅在 SMTP 确认后更新相应投递时间，且存在 12-08 日报及 12-06 周报记录。日报实际 SMTP 接受可确认。
- 当前生产内容格式仍为逐篇列表：12-08 日报按订阅分组列论文、逐篇 AI 快读和 APA 参考文献；未切换为用户要求的整期综述式正文。新控制台的综述、精选篇数、期刊/作者影响力排序、施引追踪设置界面已部署，但登录后的实际交互和保存尚未验收；这些设置尚未写入私人生产 YAML。不得将预览结果误认为正式配置已启用。
- 当前私人运行状态另显示待处理队列共 280 条、最早待处理约 6 天；此为私有运行数据，禁止写入公开仓库或公开日志。新对话应评估积压处理策略，避免为清理积压而突然增加邮件量或丢弃待处理记录。
- 私人配置仍为每日简报＋每周深度综述（dual）；日报 AI 快读开启。YAML 中 daily_max_records 与 daily_ai_max_records 仍为 30；用户期望的精选 15 篇、整期综述式正文、期刊/作者优先排序、近期施引论文纳入综合等目标设置尚未正式启用。正式 JCR/中科院分区数据接入仍未完成；OpenAlex 指标不能等同于正式分区。
- Scholar citing works 的真实样本预览已通过（2 位学者、6 篇施引论文、171 条关系核验），但近期窗口策略尚未应用到生产订阅；各学者订阅是否启用具体施引追踪仍需在私人配置中逐项核实。
- Cloudflare 控制台自动构建已配置：公开仓库 main、`console/**` 变更触发，根目录 `/console`，先 `npm test` 后 Wrangler 部署；保留 Worker 原有变量、Secrets、OAuth 和私人仓库写入目标。最新版本已部署，favicon 为靛蓝论文＋放大镜。
- 下一步优先级：①登录控制台验收新增设置的显示、加载、保存及重新读取；②在不改变现有投递节奏的前提下，设计并验收 15 篇以内的精选整期综述；③制定期刊影响力与知名作者排序的可靠指标，区分 OpenAlex 指标与正式分区；④确认近期施引策略与学者追踪开关；⑤处理 280 条积压的节流方案；⑥对正式生产配置做小范围切换、无邮件预览和实际邮件验收。未经用户确认不大幅改变生产投递量、订阅、调度或数据。

## 42. 跨研究综合与保守分组迭代（2026-12-08）

- 第二轮内容核验确认：方向性修正有效（Liu et al. 的反向路径仍明确为不显著）；但整期润色不能仅凭字数缩短验收。PR #15 已合并，要求润色至少减少句子数或增加跨文献引文句；非综述模式的恢复检查保持旧行为。回归测试覆盖“仅缩短、不综合”的失败情形。
- PR #16 已合并：主题规划不再把不同领域论文塞进少数宽泛分组；多篇组必须至少生成一句引用两篇及以上来源的综合判断，否则校验失败并拆为独立研究。无共同主题的单篇研究保留为独立摘要，不强行建立联系。分组最多四篇；单篇组不额外调用模型。整期润色只在已有跨文献综合时运行。
- PR #17 已合并：允许核心构念或研究关系相同的论文跨年龄、性别、地区及样本群体比较，并要求综述明确交代样本、设计与测量差异；仅共享宽泛领域或统计方法仍不足以合并。
- [PR #16 CI 48031234156](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48031234156) 与 [PR #17 CI 48031973524](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48031973524) 均 success；Python 296 passed（5 warnings），Node 49 passed，公开源码安全检查通过。PR #17 合并后 main 为 `d46d233fb032b825b545afa25033e246e21dc430`，合并后 CI 48032086756 success。
- [真实无邮件预览 48031512796](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48031512796) success，私人报告 `reports/preview-editorial-2026-12-08_1738.md`。精选 15 篇；12 篇具备可综合解读；其中 2 篇进入一个跨研究主题组，10 篇作为独立研究摘要；跨文献综合句 1/4，单篇引文句 3。Zhou et al. 与 Liu et al. 的 RI-CLPM 研究被整合，比较了抑郁症状与身体活动对后续情绪性进食的方向性预测。仍偏保守，未充分比较跨人群相同构念。
- 已提交新的无邮件预览请求，等待 [run 48032199030](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48032199030) 验证跨人群分组提示；请求只保存私人报告和 AI 缓存，不发送邮件、不写投递回执或扫描基线。结果尚未验收。
- 所有修改均限公开源码和测试；私人订阅 YAML、生产推送频率、SMTP、投递状态及 Cloudflare 控制台配置未修改。新版综述仍未正式启用。控制台实际 GitHub 登录及设置保存/重新读取仍待用户配合验收。

## 43. 跨文献综合的结果层级校验（2026-12-08）

- [无邮件预览 48032199030](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48032199030) success，私人报告 `reports/preview-editorial-2026-12-08_1742.md`。15 篇精选、12 篇有可综合解读；模型将 Kim & Park 与 Zhou et al. 分入同一组，但生成的唯一跨文献句只概述两篇都采用 RI-CLPM 并剥离稳定个体间差异，没有比较实际研究发现。因此不能算作合格的学术综合；正文诊断 1/3 多引文句虽通过旧校验，语义层级仍不达标。
- PR #18 已补充结果层级校验：多引文句必须包含经验性发现、方向或关系，不能仅描述模型、方法、样本或数据。提示词同步强调“共同方法不等于共同发现”，新增回归测试。PR #18 CI [48033131826](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48033131826) success（Python 297 passed、Node 49 passed、安全检查通过）；合并后 main 提交 `99aea8a3f024a414fa999415dc4cf65ae348b429`，CI [48033331307](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48033331307) success（Python 297、Node 49）。
- 下一次无邮件 Editorial Preview 应使用新提示与校验指纹，重新检查是否生成真正比较研究结果的跨文献句；若无法通过，宁可保留独立研究摘要，不将方法相似冒充结果综合。尚未验收新规则下的真实模型输出。
- 新版综述仍未写入私人生产订阅；未修改正式邮件频率、SMTP、投递回执、扫描状态或 Cloudflare。控制台实际登录及设置保存/重新读取仍待验收。

## 44. 原文独立核验与综述事实校验（2026-12-08）

- 对照 12-08 17:51 私人无邮件预览进行原文核查，发现两处实质性错误：Kim & Park 的传统纵向中介结果被错误归为 RI-CLPM 个体内路径；原文 RI-CLPM 中感知体重状态对身体意象及抑郁症状的个体内前瞻关联均不显著（p=.135、p=.594）。Zhou et al. 的表达抑制对后续抑郁症状存在显著正向预测（β=.066–.072），旧预览误写为不显著。由此确认原有数字/设计校验不足以保证纵向路径的方向与显著性准确。
- PR #19 已合并，main 提交 758bd51f8c022e2d4252c8f3d1b58fd2c51cbe1e。Editorial 模式单篇摘要输入扩展至 4,000 字符，结果提示扩展至 700 字符；issue review 获得每篇论文自己的摘要和合法 OA 正文节选（最多 8,000 字符），并在分组前进行独立原文核验。核验要求 1–4 条可在同一来源中逐字匹配的证据句；支持、矛盾或不确定三类结果中，矛盾/不确定/引句无法匹配/核验不可用的解读均不进入综述。跨文献综合也接收原文材料，并将单篇解读视为初稿。
- OA 正文与核验引句仅在当前运行内存中传递；不写入公开日志、报告、持久状态或 AI checkpoint。仅影响 Editorial 模式，不改变现有正式日报、邮件、订阅、投递回执、生产调度或 Cloudflare 配置。
- PR 分支 CI run 48047326038 success；Python 305 passed（5 warnings），Node 49 passed，公开源码安全检查通过。合并后 main CI run 48047477749 同样 success（Python 305、Node 49，安全检查通过）；main protected=true。
- 尚未完成：新代码合并后的真实无邮件 Editorial Preview。下一步使用受控预览入口，重点检查 Kim & Park、Zhou et al. 是否被正确纠正或保守隐藏、其他论文是否出现误拒绝、原文核验覆盖及报告诊断是否合理。预览通过不代表正式生产启用；新版综述继续保持未启用，生产日报仍为逐篇列表。

## 45. 跨文献综合逐句原文核验（2026-12-08）

- PR #20 已由用户明确同意后合并，Squash merge commit：`e7021c28bd0920718993c0eeb0937205d4838be3`。PR 分支 CI [run 48050327639](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48050327639) success：Python 309 passed（5 warnings）、Node 49 passed、公开源码安全检查通过。早先一次 CI 因两个旧测试 fixture 缺少 note 字段而失败，已修正并重新通过。合并后 main push CI [run 48058666240](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48058666240) success。
- 新增语义分组保护：多篇研究不能仅凭统计方法或样本描述相同而合并；新增逐句跨文献原文核验，每条多引文综合判断必须分别获得每一篇被引论文原文的直接支持。矛盾、不确定、引文不能匹配或核验失败时，撤下该综合句并回退为独立摘要/分组。来源内容和引句仅在当前运行内存中使用，不持久化至公开报告、日志或缓存。
- 新代码真实无邮件 Editorial Preview [run 48058776494](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48058776494) completed/success，私人报告 `reports/preview-editorial-2026-12-08_2021.md`，私人提交 `34e1c9835a29226e61cdf537e7424db8bfbc6d09`。精选 15 篇；单篇解读输入 13、完成 13，存疑 1、标题级 1；原文独立核验候选 11 篇，通过 10 篇、未通过 1 篇、核验失败 0。仅生成 10 篇独立研究摘要，模型分组结果为 10 个单篇组，成功综合组 0，跨文献综合句 0/0；因此跨文献逐句核验在本轮没有真实候选句，尚不能据此宣称该新核验器已通过真实多引文场景验收。
- 私人提交仅包含 2 个 AI 缓存文件和本轮 HTML/Markdown 预览报告；未改订阅、生产 YAML、投递回执或扫描基线。push 触发模式明确设置 `PRODUCTION_ENABLED=false`，SMTP 环境变量为空；不发送邮件。正式日报/周报和生产设置未修改，新版综述仍未正式启用。
- 本轮说明新保护能避免错误合并，但分组模型过度保守。后续优化方向是允许“共享核心构念、不同关系路径”的比较性主题组（例如青少年抑郁症状分别与身体意象、睡眠/孤独感、情绪表达抑制/饮食行为的关系），同时要求综合句逐项比较不同路径、每篇论文分别提供原文证据；不得放松“仅共享 RI-CLPM”等方法相似不足以合并的限制。

## 46. 比较性主题分组提示优化（2026-12-08）

- PR #21 [Allow evidence-based comparative themes around shared constructs](https://github.com/Tianxiang-C/research-digest-cloud/pull/21) 已合并，Squash commit：`589b04ab2d1308f2f223e3ffb781f3c7b38a0a20`。PR CI [run 48059860447](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48059860447) success：Python 311 passed（5 warnings）、Node 49 passed、公开源码安全检查通过。
- 合并后真实无邮件预览 [run 48061902775](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48061902775) completed/success；main push CI [run 48061902923](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48061902923) success。私人报告：`reports/preview-editorial-2026-12-08_2039.md`；私人提交 `d9848691ab5d37e8f88b90a32762cda705271b0b`。
- 本轮精选 15 篇，单篇解读 13 篇完成，原文独立核验 9/11 通过、2 篇未通过；9 篇进入综合流程，2 篇组成一个比较组，7 篇保留独立摘要。跨文献句原文核验 1/1 通过。
- 内容质量复核发现：唯一多引文句仍主要概括两篇都采用 RI-CLPM、某些路径“有选择性或不再显著”，未在该句中具体比较 Kim & Park 的“身体意象↔抑郁症状”与 Zhou et al. 的“抑郁症状→情绪表达抑制/饮食行为、反向路径不显著”。后两句虽分别提供单篇发现，但不能弥补跨文献综合句本身过于泛化。因此本轮只证明分组不再全部单篇、逐句原文核验可运行；不代表跨文献综述质量验收通过。
- 本轮私人提交仅含 2 个 AI 缓存文件和 HTML/Markdown 预览报告；push 预览的 `PRODUCTION_ENABLED=false` 且 SMTP 环境变量为空，不发邮件。未修改私人订阅、正式投递回执、扫描基线、生产调度或 Cloudflare。新版综述仍未启用。

## 47. 具体变量路径比较约束（PR #22，已合并）

- 最新预览暴露了“原文逐篇支持”与“真正有信息价值的综合”之间的差距：模型可生成一个事实正确、逐篇可引证、但仅概括共同方法和宽泛路径模式的多引文句。
- PR #22 [Require specific variable-path comparisons in editorial synthesis](https://github.com/Tianxiang-C/research-digest-cloud/pull/22) 已由用户明确同意后合并，Squash commit：`5dcef41eedf12ff915009bbae0c35b5e5773dced`。综合提示和跨文献核验提示要求每条多引文句明确呈现各来源的具体构念/变量关系并比较方向或差异；新增确定性构念别名检查，当论文有不同核心构念时，要求句子分别点出各来源的特异构念；同一关系的论文组至少点出两个核心构念。同步扩充“体力活动”“情绪性饮食”等中文别名，并增加“泛化路径总结拒绝、具体差异比较接受”的回归测试。
- PR #22 CI [run 48063877498](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48063877498) success：Python 314 passed（5 warnings）、Node 49 passed、公开源码安全检查通过。合并后 main push CI [run 48078670063](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48078670063) 同样 success：Python 314 passed（5 warnings）、Node 49 passed、安全检查通过。
- 下一步使用受控入口运行真实无邮件 Editorial Preview，重点确认跨文献句能否具体比较变量路径，且每篇论文的独立原文引句均支持其对应分句。若综合质量仍不达标，宁可回退独立摘要，不降低证据标准。
- 正式日报/周报、SMTP、私人订阅、投递回执、生产调度及 Cloudflare 均未修改；新版综述仍未启用。

## 48. PR #22 合并后的真实预览结果（2026-12-08）

- 用户同意后，PR #22 已合并；合并后 main CI [run 48078670063](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48078670063) success：Python 314 passed（5 warnings）、Node 49 passed、公开源码安全检查通过。
- 受控入口第 11 次无邮件 Editorial Preview [run 48078973357](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48078973357) completed/success。私人预览报告已保存于旧 Private 仓库；私人提交 `652877f62fe0fd018185819f980ebb7b15ad0d42`。公开仓库只记录汇总诊断，不保存报告或缓存。
- 本轮精选 15 篇；单篇解读输入 13、完成 13，存疑 1、标题级 1；原文独立核验候选 11 篇，通过 8 篇、未通过 3 篇、核验失败 0。
- 模型分组阶段成功返回 5 组：其中 1 个四篇比较组（缓存分组结果 IDs R1/R2/R3/R9）及 4 个单篇组。随后主题组综合生成未成功：generation attempts 5、splits 3、successful groups 0、independent summaries 8；错误类别为 JSON 2 次、schema 1 次。最终跨文献综合句 0/0，整期润色未尝试。由此可知分组规划并非完全失败，主要阻塞发生在组内综述生成/校验阶段。
- 本轮没有形成可交付的跨文献综合，因此 PR #22 新增的“具体变量路径比较”要求尚未在真实跨文献句上完成验收；也没有有效候选句进入独立逐句原文核验。仅凭 CI 通过不能判定真实综述质量合格。当前日志仅保留有限错误类别，未持久化模型原始失败响应；尚不能确定 schema 错误是否由新增构念检查直接触发。
- 运行日志确认 push 触发模式为 `preview-editorial`、`PRODUCTION_ENABLED=false`，SMTP 环境变量为空；报告及 AI 缓存仅写入原私人仓库。未发送邮件，未修改私人订阅、投递回执、扫描基线、生产调度或 Cloudflare。新版整期综述仍未启用。
- 下一步：针对组内生成阶段排查 JSON/schema 失败原因，特别检查多论文组的输出结构、句长/字符限制、证据校验与构念别名守卫之间的交互；增加不包含原文或私人内容的有限诊断，避免将原始模型响应写入公开日志或持久缓存。修复后先运行针对性测试，再进行下一次真实无邮件预览。

## 49. OpenAlex 每日额度与全文下载成本保护（已合并，2026-12-09）

- 用户收到 OpenAlex 邮件，确认免费 API Key 当日 $1 额度已用完；额度在 UTC 午夜重置，超额收费请求返回 429。官方说明：单篇作品 ID 查询免费、列表/筛选约 $0.0001/页、关键词搜索约 $0.001/页；OpenAlex Content API 的 PDF/TEI XML 下载各 $0.01/文件（见 [API 定价说明](https://help.openalex.org/api/llm-quick-reference/)、[全文 API](https://help.openalex.org/access/fulltext/) 和 [额度/限流说明](https://help.openalex.org/api/authentication/)）。
- 复核私有配置确认全文获取已启用，`openalex_max_content_files=12` 是每次运行的上限；同一篇论文可能先尝试 TEI XML，再尝试 PDF，且成功响应的文件下载可能产生费用。旧预算在每次预览进程中重新初始化。
- 2026-12-08 当天共触发 10 次公开受控 Editorial Preview。旧实现每次最多尝试 12 个 OpenAlex 内容文件，理论上每次最高约 $0.12，十次累计上限约 $1.20；实际每次成功下载数未记录，因此不能声称已精确核算。旧全文模块创建独立 HTTP Session，未被常规扫描请求计数完整覆盖。
- PR #23 [Protect OpenAlex daily credits during AI previews](https://github.com/Tianxiang-C/research-digest-cloud/pull/23) 已于 2026-12-09 Squash Merge，合并提交 [a30538b](https://github.com/Tianxiang-C/research-digest-cloud/commit/a30538b8629c7b6cffc89de51b5ee97fed1d6237)。合并后的实现包括：
  1. `preview-daily-ai` 和 `preview-editorial` 默认将 OpenAlex Content API 文件下载上限设为 0；免费 OpenAlex 单篇元数据查询、Europe PMC/PMC 及合法出版商 OA 全文来源仍可用。私有配置可通过 `preview_openalex_max_content_files` 显式开放小额测试下载额度；预览覆盖只作用于内存副本，不修改私有配置。
  2. 正式全文下载保留每进程原有上限 12，并默认保留 $0.20 日额度。额度检查使用免费 `/rate-limit`；若额度查询不可用则对收费 Content API 采取 fail-closed，若剩余额度不足则按 $0.01/文件动态缩减本次允许下载数。Europe PMC/出版商 OA 回退不受该 OpenAlex 下载上限影响。
  3. 扫描与 AI 全文获取共用一个 `CountingSession`，记录 `api.openalex.org` 与 `content.openalex.org` 请求；元数据成本读取响应 `meta.cost_usd`，成功的 Content API 文件响应按 $0.01 估算。Content API 的每日额度 429 不再进入通用长时间重试。
  4. 每周 AI 综述也保留同一个运行时对象，共享额度预算、HTTP 计数器和成本统计，避免配置深拷贝导致用量漏计。
  5. 每次扫描/AI 运行在私人 `reports/openalex-usage-latest.json` 写入只含聚合数字的报告：运行前后账号额度、额度变化、共享会话请求数、可识别的元数据成本及 Content API 成功文件数。报告不保存 API Key、URL、查询、论文元数据或全文。账号额度差值可能包含同一 Key 的其他进程用量。
- 回归测试覆盖 Content API 成本计数、元数据 `meta.cost_usd`、$0.20 保留策略、额度查询失败时停止收费下载、共享会话、AI 预览默认零下载、每周运行时共享及私人用量报告脱敏。
- 验证结果：
  - PR 最新 head `396f06d00e04978cf5d5b6889282b735278c8fa1` 的 CI [run 48091631781](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48091631781) completed/success：Python 322 passed（5 warnings），Node 49 passed，公开源码安全检查通过。
  - 合并后 main CI [run 48212882429](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48212882429) completed/success：Python 322 passed（5 warnings），Node 49 passed，公开源码安全检查通过。
- 本轮未修改私人订阅、OpenAlex API Key、预付额度、生产调度时间、正式邮件内容、投递回执、Cloudflare 或旧私人仓库配置；未购买额度、未发送正式邮件。PR 不包含 Cloudflare 控制台/Worker 变更，因此本次无需单独部署 Worker。真实无邮件预览已完成，具体结果见第 50 节。生产定时任务的下一次实际运行尚未验收。


## 50. PR #23 合并后真实无邮件预览验收（2026-12-09）

- 合并后通过更新公开仓库 `.github/editorial-preview-request.txt` 的请求编号，按既有 push-only 安全机制触发 [preview-editorial run 48213291790](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48213291790)。使用 main 上 PR #23 合并后的代码；日志确认 `RUN_MODE=preview-editorial`、`PRODUCTION_ENABLED=false`，SMTP 环境变量为空。公开源码 checkout、依赖安装、私人仓库独立 checkout、程序执行及仅向私人仓库持久化均成功；run completed/success。未发送正式邮件。
- 私人仓库提交 [523148002a036b12adf49af30d374135d6b136cd](https://github.com/Tianxiang-C/research-digest/commit/523148002a036b12adf49af30d374135d6b136cd) 仅新增 4 个 AI 缓存、两份预览报告及 `reports/openalex-usage-latest.json`；未修改投递回执/扫描状态文件。公开仓库没有接收这些私人报告或缓存。
- 用量报告（2026-12-09 10:28 UTC+8）：
  - `openalex_content_files=0`，`estimated_openalex_content_cost_usd=0`；本次真实预览未下载任何收费 OpenAlex 全文文件。
  - 共享会话请求数：OpenAlex 12、Europe PMC 7、Other 13。
  - 账号级 /rate-limit 快照：运行前已用 $0.0051、剩余 $0.9949；运行后已用 $0.0058、剩余 $0.9942，账号差值 $0.0007。进程级可识别 OpenAlex 成本为 $0；账号差值可能包含其他进程或独立客户端用量，不能直接归因于本次预览。后续持续观察账号级额度与进程估算差异。
  - 以上确认 AI 预览默认零 OpenAlex Content API 下载生效；OpenAlex 免费元数据及 Europe PMC/其他 OA 来源仍有请求。
- 内容质量仍有独立阻塞：[私人预览报告](reports/preview-editorial-2026-12-09_1028.md)显示本期入选 15 篇，形成 7 篇单篇研究摘要，但“综合未生成”；诊断为 0/7 篇可综合论文、7 个独立研究组、5 次综合生成调用，失败类型包括 JSON 2 次、schema 1 次；整期润色未尝试，跨文献综合句为 0。另有 8 篇未获得通过核验的单篇解读。技术运行 success 不等于编辑目标达成。
- 下一步优先排查综述综合阶段的 JSON/schema 失败：检查分组提示、输出 schema、拆分/重试后的结构兼容性和验证器约束；保持现有证据核验，不因修复而放宽引用或事实约束。修复后先做针对性测试，再进行受控无邮件预览。正式整期综述格式仍未达到启用条件；生产定时任务的下一次运行和正式邮件仍待独立验收。


## 51. 2026-12-10 交接核查：综述核验迭代与生产运行

### 代码主线与验证

- 当前公开源码主线为 `main`，HEAD：`d371937068303f2271f08388a671a80f99e65380`（`fix: expand multilingual research construct aliases`）。该提交扩充中英文构念别名，覆盖身体意象/身体不满、饮食行为、睡眠障碍、体重感知、抑郁、情绪抑制等常见表述；别名只用于识别候选构念重叠，不代替逐篇原文证据核验。
- 对应主线 CI run `48228372067` 已 completed/success：Python 331 passed（5 warnings）、Node 49 passed，公开源码安全检查通过。
- PR #26–#29 均已合并：#26 由独立跨文献核验器生成逐来源 claim map；#27 增加不保存原始响应的 JSON 解析诊断；#28 增加解析错误边界字符类别诊断；#29 仅在扫描器证明 JSON 末尾缺少 1–3 个闭合容器时追加对应闭合符。缺逗号、字符串损坏、括号不匹配等其他 JSON 错误仍拒绝，原有 schema、来源引用及证据核验不放宽。
- `fix/editorial-construct-aliases` 分支仍存在，但其 `digest/review_digest.py`、`docs/EDITORIAL_REVIEW.md`、`tests/test_editorial_review.py` 与 main 对应文件逐字一致；两分支仅提交历史不同，GitHub compare 显示历史分叉，无待合并 PR。不要再次合并该重复分支或重复提交相同改动。
- 公开仓库不包含 `CHANGELOG.md`；历史版本记录仍保存在私人数据仓库。公开仓库的可变开发状态以本文件为准。

### 编辑质量状态

- 最新一轮无邮件真实综述预览仍是 2026-12-09 12:18（本地时间）生成的私人报告；该预览发生在中英文构念别名扩充之前。
- 私人预览报告显示跨文献综合仍未通过原文核验；失败信号涉及 synthesis schema、来源归属、跨文献具体性及段落结构。详细论文清单、计数和报告内容仅保留在私人仓库，不复制到公开状态文件。
- 尚未在别名扩充提交 `d371937` 之后运行新的 editorial preview。因此，不能把构念别名修复描述为已通过真实模型验证；下一步应执行一次受控无邮件预览，检查主题分组、逐篇子句归属、方向与证据核验、JSON 修复计数及最终综合质量。
- 新版整期综述式推送仍处于 staged/opt-in 状态，未切换私人正式配置或生产邮件版式；保持现有日报/周报行为，不能因单元测试通过而启用新格式。

### 最近生产运行

- 主线定时工作流 run `48477756747` 于 2026-12-10 13:12（UTC+8）completed/success；运行模式为 `auto`，生产开关为 true，私有数据仓库 checkout 和私有状态持久化步骤均成功。
- 该次运行对应的私人日报与状态已写入旧私人仓库。公开日志中的 SMTP 配置值被遮蔽；本次核查未取得该次 SMTP 接受回执的独立证据，因此只确认工作流及私有持久化成功，不单独声称该次邮件已送达。
- 私人订阅、报告、缓存、额度快照及任何凭据仍仅保存在 `research-digest`（Private）；不得把这些内容或具体用量复制到本公开状态文件。

### 下一步

1. 在当前 main 上触发一次受控 `preview-editorial`（仅更新指定请求序号文件），确认构念别名扩充后的真实模型分组和跨文献综合表现；保持无邮件、无生产配置变更。
2. 如果仍然失败，先按私人报告中的有限诊断定位具体阶段：分组、JSON/schema、来源 claim map、具体性/方向核验或段落结构；不得通过放宽逐篇原文证据要求来追求有综合段落。
3. 核对本次预览的私人报告和缓存写回、OpenAlex 用量与 Content API 下载数；确认成本在预算范围内。
4. 只有在真实预览达到编辑质量标准、引用与来源核验通过后，才讨论是否启用新版整期综述格式；正式配置和生产邮件切换须单独评估。


## 52. 2026-12-10 真实预览 #19 与综述生成质量修正

本节更新第 51 节中的下一步状态。这里只记录公开代码和高层技术状态；私人报告、论文清单、详细诊断、缓存、运行日志和额度明细继续留在 Private 仓库。

### 主线与受控预览

- 预览触发前，main 的功能代码仍为 d371937068303f2271f08388a671a80f99e65380；请求序号文件更新提交为 38fa52963144e34d1f97b8beaf5f04d3baf03a4a。该提交仅用于触发第 19 次受控预览。
- [preview-editorial run 48525858837](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48525858837) completed/success；[同步 CI run 48525858873](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48525858873) 通过。预览使用无邮件模式，不提供 SMTP 凭据，也不启用生产授权。
- 真实模型输出仍未达到跨文献综合验收标准。详细报告和缓存只保存在私人仓库；本文件不复制其论文清单、计数或报告内容。
- 本次私人持久化只写入预览相关报告、AI 缓存及用量记录；未修改正式订阅、扫描状态或投递回执。没有切换生产邮件、调度或正式版式。

### 代码层诊断

- 构念别名更新后，主题分组阶段能够形成比较性候选组，但组内综述生成仍未通过验收；不能把分组成功等同于综合成功。
- 确认原提示词与验证器存在段落数量契约不一致：通用提示允许二至六段，而两篇论文的子组验证器只允许一段。
- 单篇事实核验与文本完整性是不同检查；明显未完成的谓语或连接词不应仅因事实片段可核验就进入综述。
- 不修改逐篇原文证据、来源归属、方向、显著性或研究设计标准。

### PR #31：针对性修正

- PR：[fix: align editorial paragraph schema and withhold incomplete notes](https://github.com/Tianxiang-C/research-digest-cloud/pull/31)，分支 fix/editorial-schema-contract-and-note-completeness，当前 open、尚未合并。
- 综合生成与最终润色现在从同一段落限制函数生成提示，并由同一函数驱动验证器；两篇论文固定一段，三篇及以上为一至 min(6, 论文数) 段。
- 独立原文核验仍先检查原始初稿；核验后仅移除明显未完成的字段，不自动补写。若没有完整的 findings 或 summary，则将该解读排除；仅有 method/limitations 的记录也不作为研究发现进入综合。无原文核验路径也不会把明显不完整的单篇文字放入回退结果。
- 增加段落契约、实际提示内容、原文核验后不完整文本拦截及回退路径的回归测试，并更新 docs/EDITORIAL_REVIEW.md。
- PR 最新 head 的 CI：[run 48531906436](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48531906436)，Python 337 passed、5 warnings，Node 49 passed，公开源码安全检查通过。
- PR 尚未合并；main 的功能代码与生产配置均未因 PR 改动。新版整期综述继续保持 staged/opt-in。

### 下一步

1. 核对 PR #31 最新 head 的 CI 与最终 diff；合并前保持 main 和生产配置不变。
2. PR 合并后，将受控预览请求序号从 19 更新至 20，再运行一次无邮件 preview-editorial，验证段落契约修复和不完整单篇文本拦截是否有效。
3. 重点检查真实模型能否形成信息价值明确的跨文献比较，并通过逐篇 claim map、原文引句、方向及研究设计核验。若仍失败，继续定位具体拒绝环节，不降低证据标准。
4. 只有真实预览达到编辑质量标准后，才讨论新版整期综述是否进入正式推送；不得提前切换生产配置。
