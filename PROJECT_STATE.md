# PROJECT_STATE.md — Research Digest 当前状态

最后核对：2026-12-10（UTC+8）。本文件是当前状态的唯一权威入口；历史过程见 [docs/DEVELOPMENT_HISTORY.md](docs/DEVELOPMENT_HISTORY.md)。本文件只记录可公开的技术信息，不包含真实订阅、私人报告、缓存、运行日志或凭据。

## 1. 当前代码与运行基线

- 公开源码仓库：`Tianxiang-C/research-digest-cloud`，默认分支 `main`。
- 当前 `main` HEAD：`38fa52963144e34d1f97b8beaf5f04d3baf03a4a`。该提交用于触发第 19 次受控无邮件预览；预览功能代码基于此前的主线实现。
- 当前功能开发 PR #31：[段落 Schema 与不完整解读修正](https://github.com/Tianxiang-C/research-digest-cloud/pull/31)，分支 `fix/editorial-schema-contract-and-note-completeness`，head `b6d5d9b4dad92b93db2de6a1630a1f356c915d0a`，尚未合并。最新 CI run [48532658977](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48532658977) 通过：Python 337 passed（5 warnings）、Node 49 passed，公开源码安全检查通过。CI 通过只证明自动化检查通过，不代表真实模型综述质量已验收。
- 私人数据仓库：`Tianxiang-C/research-digest`，始终保持 Private；真实订阅、报告、缓存、投递回执和私人配置仅存于该仓库。
- Cloudflare 控制台继续使用既有 Worker、OAuth、ASSETS 及私人仓库写入目标；当前已部署版本为 `18eb375a-2e12-446f-b83f-4277f5b7a6a4`，100% 流量。未经单独验收不改动控制台或认证。
- 最近一次核查的正式定时工作流 [run 48477756747](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48477756747) 于 2026-12-10 13:12（UTC+8）completed/success，私人仓库 checkout 与状态持久化步骤成功；该次 SMTP 接受未取得独立证据，因此不据此声称邮件已送达。

## 2. 功能与安全边界

- 已实现 OpenAlex 检索、Crossref/Europe PMC 补充、DOI/OpenAlex ID 去重、期刊与学者追踪、每日 AI 快读、每周综述、APA 参考文献、历史报告和邮件投递。
- OA 正文仅从合法开放来源获取；非 OA 回退到摘要/标题。全文不持久化。
- AI 预览默认不下载收费的 OpenAlex Content API 文件；正式运行保留额度保护。预览、日志及公开仓库不得包含私人订阅、论文级私人报告、缓存或凭据。
- 公开仓库只保存脱敏源码、测试、文档和受控工作流；私人仓库永不公开。生产调度、邮件、私人配置及 Cloudflare 绑定保持现状。

## 3. 编辑质量：当前阻塞

- 第 19 次受控无邮件预览 [run 48525858837](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48525858837) 的 GitHub 工作流 completed/success，但私人报告没有形成可验收的跨文献综合，并暴露了单篇解读文本完整性问题。具体论文清单、报告、缓存和诊断留在 Private 仓库。
- PR #31 针对两项代码问题进行修正：统一两篇论文子组的提示词/段落数量契约；在原文核验后拦截明显不完整的单篇解读。它尚未通过合并后的真实预览，不能视为编辑质量问题已解决。
- 新版整期综述式推送仍为 staged/opt-in；正式日报/周报继续使用现有生产版式。
- 目标报告采用四层组织：本期导读、可证据支持的主题综述、独立研究速览、引用追踪。只有存在真实可比较的发现时才形成跨文献综合；不强制无关论文合并，也不降低原文证据标准。

## 4. 开发与验收流程

- 自动化 CI 负责代码、回归测试和公开源码安全检查；真实模型质量另按 [编辑质量验收标准](docs/EDITORIAL_ACCEPTANCE.md) 评估。
- 先用确定性测试覆盖结构、来源归属、研究设计、方向/显著性、完整性及回退逻辑；功能代码合并后，再按需运行一次受控无邮件预览。没有相关代码变化时，不重复触发真实预览。
- 受控预览只通过可信 `main` 上的 `.github/editorial-preview-request.txt` 触发。通用 CI 已配置忽略该标记文件，避免一次预览额外运行整套代码测试。
- PR 内集中提交完整功能修改；不要在打开的代码 PR 中反复提交“记录 CI 已通过”的文档提交。PR CI 会按整个 PR 的变更范围判断，单独追加 Markdown 提交仍可能再次触发整套测试。合并或完成重要阶段后再统一更新状态。
- 长任务采用小批量读取和阶段性检查点：先读元数据和相关文件，只获取需要的 patch；仅在 job 失败时读取对应日志；不批量拉取所有运行日志、完整仓库树或私人报告。

## 5. 下一步

1. 审查 PR #31 的完整代码和回归测试；保持其未合并状态，直到代码审查完成。
2. 在 PR #31 合并并确认用户授权后，触发一次受控无邮件 Editorial Preview，按验收标准检查单篇完整性、主题分组、跨文献句、来源 claim map、方向/显著性和参考文献。
3. 建立可重复使用的合成评测样本，覆盖真正可比较的研究、仅共享方法的研究、异质/相反发现、单篇研究及不完整或证据不足的解读。
4. 根据验收结果调整报告组织和内容生成；真实预览失败时按失败阶段批量修复，不对单一模型输出进行无限次局部补丁。
5. 新版格式只有在编辑质量达标、用户明确确认后才进入正式生产配置；不得改变当前调度、邮件量或私人订阅以“清理积压”。

## 6. 文档职责

- `README.md`：项目用途、架构、安全边界、开发入口。
- `AGENTS.md`：跨对话长期开发规范、权限与工具使用约束。
- `PROJECT_STATE.md`：当前状态、阻塞问题、验证证据和下一步。
- `docs/DEVELOPMENT_HISTORY.md`：旧状态文档的完整历史归档，仅作追溯，不作为当前状态来源。
- `docs/EDITORIAL_ACCEPTANCE.md`：编辑质量的固定评测场景、硬性门槛和人工评分标准。
- `docs/MIGRATION.md`：双仓库迁移、生产切换和回滚说明。

新对话先读取 README、AGENTS、PROJECT_STATE 和本任务相关文档，再核对当前分支、代码与 Actions 实际状态。不得依据历史记录推断当前运行情况。
