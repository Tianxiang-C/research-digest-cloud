# PROJECT_STATE.md — Research Digest 当前状态

最后核对：2026-12-11（UTC+8）。本文件是当前状态的唯一权威入口；历史过程见 [docs/DEVELOPMENT_HISTORY.md](docs/DEVELOPMENT_HISTORY.md)。本文件只记录可公开的技术信息，不包含真实订阅、私人报告、缓存、运行日志或凭据。

## 1. 当前代码与运行基线

- 公开源码仓库：`Tianxiang-C/research-digest-cloud`，默认分支 `main`。
- 当前 `main` HEAD：`fedef46ee539abcfb4f99d00824af7746241d3de`，为第 20 次受控预览请求提交；其父提交 `7c2e8dcfc2438a57a42cb15fd1afcfc74b2a3d4b` 已合并 PR #32。PR #32 CI [run 48740533297](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48740533297) 与合并后 main CI [run 48740660024](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48740660024) 均 completed/success。
- PR #31：[段落 Schema 与不完整解读修正](https://github.com/Tianxiang-C/research-digest-cloud/pull/31) 已于 2026-12-11 Squash Merge，合并提交 `d6caa55af1381de25ef1721994205fa91f9b65cf`；PR CI 与合并后 main CI 均通过。
- PR #32：[开发流程与编辑质量验收优化](https://github.com/Tianxiang-C/research-digest-cloud/pull/32) 已于 2026-12-11 Squash Merge，合并提交 `7c2e8dcfc2438a57a42cb15fd1afcfc74b2a3d4b`；PR CI 与合并后 main CI 均通过。
- 私人数据仓库：`Tianxiang-C/research-digest`，始终保持 Private；真实订阅、报告、缓存、投递回执和私人配置仅存于该仓库。
- Cloudflare 控制台继续使用既有 Worker、OAuth、ASSETS 及私人仓库写入目标；当前已部署版本为 `18eb375a-2e12-446f-b83f-4277f5b7a6a4`，100% 流量。未经单独验收不改动控制台或认证。
- 最近一次正式定时工作流 [run 48734856015](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48734856015) 于 2026-12-11 15:15（UTC+8）completed/failure，失败发生在 digest 执行步骤；公开日志按设计隐藏私人程序输出，暂不能从公开证据确定具体异常原因。故障监测工作流 [run 48734956492](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48734956492) completed/success。第 20 次无邮件预览随后运行成功，但不代表该正式发送故障已解决。未修改生产调度、SMTP 或私人配置。

## 2. 功能与安全边界

- 已实现 OpenAlex 检索、Crossref/Europe PMC 补充、DOI/OpenAlex ID 去重、期刊与学者追踪、每日 AI 快读、每周综述、APA 参考文献、历史报告和邮件投递。
- OA 正文仅从合法开放来源获取；非 OA 回退到摘要/标题。全文不持久化。
- AI 预览默认不下载收费的 OpenAlex Content API 文件；正式运行保留额度保护。预览、日志及公开仓库不得包含私人订阅、论文级私人报告、缓存或凭据。
- 公开仓库只保存脱敏源码、测试、文档和受控工作流；私人仓库永不公开。生产调度、邮件、私人配置及 Cloudflare 绑定保持现状。

## 3. 编辑质量：当前阻塞

- 第 19 次受控无邮件预览 [run 48525858837](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48525858837) 未形成可验收的跨文献综合，并暴露单篇解读文本完整性问题；私人报告和缓存仅保留在 Private 仓库。
- 第 20 次受控无邮件预览 [run 48740772292](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48740772292) 在 PR #31、#32 合并后 completed/success。高层结果：15 篇入选，12 篇完成单篇 AI 解读，9 篇通过来源核验并进入综合流程；0/9 篇成功跨文献综合，8 篇作为独立研究摘要呈现，仍有跨文献结果表述与具体性校验拒绝。报告、论文清单、缓存和详细诊断仅保留在 Private 仓库。
- 第 20 次预览的私人提交仅新增 AI 缓存、预览报告和用量记录；`data/state.json` 未改变，未修改扫描基线、正式投递回执、订阅或生产配置。OpenAlex Content API 文件下载数为 0；私人用量报告留在 Private 仓库。
- PR #31 已修正段落数量契约和不完整单篇解读拦截，但真实跨文献综合仍未达标；PR #32 已优化 CI 与开发流程。自动 CI 成功不等于编辑质量验收通过。
- 新版整期综述式推送仍为 staged/opt-in；正式日报/周报继续使用现有生产版式。
- 目标报告采用四层组织：本期导读、可证据支持的主题综述、独立研究速览、引用追踪。只有存在真实可比较的发现时才形成跨文献综合；不强制无关论文合并，也不降低原文证据标准。

## 4. 开发与验收流程

- 自动化 CI 负责代码、回归测试和公开源码安全检查；真实模型质量另按 [编辑质量验收标准](docs/EDITORIAL_ACCEPTANCE.md) 评估。
- 先用确定性测试覆盖结构、来源归属、研究设计、方向/显著性、完整性及回退逻辑；功能代码合并后，再按需运行一次受控无邮件预览。没有相关代码变化时，不重复触发真实预览。
- 受控预览只通过可信 `main` 上的 `.github/editorial-preview-request.txt` 触发。通用 CI 已配置忽略该标记文件，避免一次预览额外运行整套代码测试。
- PR 内集中提交完整功能修改；不要在打开的代码 PR 中反复提交“记录 CI 已通过”的文档提交。PR CI 会按整个 PR 的变更范围判断，单独追加 Markdown 提交仍可能再次触发整套测试。合并或完成重要阶段后再统一更新状态。
- 长任务采用小批量读取和阶段性检查点：先读元数据和相关文件，只获取需要的 patch；仅在 job 失败时读取对应日志；不批量拉取所有运行日志、完整仓库树或私人报告。

## 5. 下一步

1. 为跨文献结果句与具体性校验失败增加一次有上限的定向修复尝试；保留原文核验与 fail-closed 回退，不降低证据门槛。
2. 将报告渲染拆分为本期导读、主题综述、独立研究速览、引用追踪和 APA 7 参考文献，避免独立摘要混在同一综述段落中。
3. 增加确定性合成测试，覆盖不同变量路径比较、仅共享方法、异质/相反发现、单篇研究、不完整解读及引用事件。
4. 完成代码审查、回归测试并合并后，再触发下一次受控无邮件预览；没有相关代码变化时不重复消耗真实模型调用。
5. 新版格式只有在编辑质量达标、用户明确确认后才进入正式生产配置；不得改变当前调度、邮件量或私人订阅以“清理积压”。

## 6. 文档职责

- `README.md`：项目用途、架构、安全边界、开发入口。
- `AGENTS.md`：跨对话长期开发规范、权限与工具使用约束。
- `PROJECT_STATE.md`：当前状态、阻塞问题、验证证据和下一步。
- `docs/DEVELOPMENT_HISTORY.md`：旧状态文档的完整历史归档，仅作追溯，不作为当前状态来源。
- `docs/EDITORIAL_ACCEPTANCE.md`：编辑质量的固定评测场景、硬性门槛和人工评分标准。
- `docs/MIGRATION.md`：双仓库迁移、生产切换和回滚说明。

新对话先读取 README、AGENTS、PROJECT_STATE 和本任务相关文档，再核对当前分支、代码与 Actions 实际状态。不得依据历史记录推断当前运行情况。
