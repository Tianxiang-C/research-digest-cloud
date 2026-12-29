# PROJECT_STATE.md — Research Digest 当前状态

最后核对：2026-12-12（UTC+8）。本文件是当前状态的唯一权威入口；历史过程见 [docs/DEVELOPMENT_HISTORY.md](docs/DEVELOPMENT_HISTORY.md)。本文件只记录可公开的技术信息，不包含真实订阅、私人报告、缓存、运行日志或凭据。

## 英文精读的局部修订

基线 d3c34e1。允许 Pro 在原审校响应中修订层级不完整的中文发现标签和比较限定不足的英文导读。修订限于对应字段，按原证据与本地规则复验。已做六篇离线回放和局部降级测试。未调用真实模型，生产开关继续关闭。

## 英文精读的层级与比较限定

基线 4a65285。Flash 和 Pro 提示词增加层级与并列估计要求，增加对来源明确报告的个体内、个体间层级的本地检查。使用模拟响应验证局部降级和原句保留。正式推送继续暂停，未新增整期评测。

## 英文优先的科学速递

基线 d224546，分支 feat/english-digest。目录模式增加英文导读、逐项术语核验和静态邮件。已做离线缓存、摘录、术语、请求上限与兼容性测试。未调整调度，实际质量由私人无邮件演练单独验收。

## 2026-12-28 可选期刊目录

开发基线 3ab3679，分支 feat/journal-selection。增加独立私人期刊目录、电子发表日期核验、分批检索和选稿前去重。已做模拟来源与排序测试。未运行整期评测，新增发现覆盖率待验证。未调整调度或恢复投递。

## 2026-12-27 双轨日报补查与局部修复

开发基线 eda06c1，分支 fix/brief-recovery。复用摘要补查配置，增加精确 DOI 补查、成功缓存及译文单项修复。离线验证来源回退、缓存与审校失败处理。真实召回率及译文修复率待验证。正式推送仍暂停，未调整生产排期。

## 双语日报接入

以 c5934ae 为开发基线。双轨 AI 日报采用 Flash 编译、Pro 审校及分栏。生产开关保持关闭，演练不代表已恢复投递。下方为接入前的历史基线。

## 1. 当前代码与运行基线

- 公开源码仓库：`Tianxiang-C/research-digest-cloud`，默认分支 `main`。
- 本次状态更新前核对的 `main` HEAD 和功能基线为 `a3dac329afd294715f9cecef2a62544c1a9ecba6`。最新分支位置见 [main 提交记录](https://github.com/Tianxiang-C/research-digest-cloud/commits/main/)。
- PR #31：[段落 Schema 与不完整解读修正](https://github.com/Tianxiang-C/research-digest-cloud/pull/31) 已于 2026-12-11 Squash Merge，合并提交 `d6caa55af1381de25ef1721994205fa91f9b65cf`；PR CI 与合并后 main CI 均通过。
- PR #32：[开发流程与编辑质量验收优化](https://github.com/Tianxiang-C/research-digest-cloud/pull/32) 已于 2026-12-11 Squash Merge，合并提交 `7c2e8dcfc2438a57a42cb15fd1afcfc74b2a3d4b`；PR CI 与合并后 main CI 均通过。
- [PR #33](https://github.com/Tianxiang-C/research-digest-cloud/pull/33) 于 2026-12-12 09:25（UTC+8）完成 Squash Merge，合并提交为 `facbc7fb191bf2f71eca4a3fed68922a3ee08628`。PR 最终提交 `65e1e84992ad9bec2e899e102404416736c8e0b5` 的 [CI run 48912594770](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48912594770) 与合并后的 [main CI run 48912734118](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48912734118) 均 completed/success。本地公开源码扫描、Python 编译、Python 356 项测试和控制台 49 项测试通过。
- [PR #34](https://github.com/Tianxiang-C/research-digest-cloud/pull/34) 于 2026-12-12 10:27（UTC+8）完成 Squash Merge，合并提交 `a3dac329afd294715f9cecef2a62544c1a9ecba6`。[PR CI run 48919222529](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48919222529) 与 [main CI run 48919324603](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48919324603) 均 completed/success。本地公开源码扫描、Python 编译、Python 368 项、控制台 49 项测试通过。288 组合成输入的新旧证据校验返回值一致。
- 私人数据仓库：`Tianxiang-C/research-digest`，始终保持 Private；真实订阅、报告、缓存、投递回执和私人配置仅存于该仓库。
- Cloudflare 控制台继续使用既有 Worker、OAuth、ASSETS 及私人仓库写入目标；当前已部署版本为 `18eb375a-2e12-446f-b83f-4277f5b7a6a4`，100% 流量。未经单独验收不改动控制台或认证。
- 最近一次正式定时工作流 [run 48901435317](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48901435317) 于 2026-12-12 07:52（UTC+8）启动，运行于 `d014be1098c83d7a8a35d3e0fa21df488454fb86`，completed/success。已核实 digest 执行及私人持久化步骤均成功，实际邮件投递未单独核验。此前 [run 48734856015](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48734856015) 的 digest 失败原因仍未确认。

## 2. 功能与安全边界

- 已实现 OpenAlex 检索、Crossref/Europe PMC 补充、DOI/OpenAlex ID 去重、期刊与学者追踪、每日 AI 快读、每周综述、APA 参考文献、历史报告和邮件投递。
- OA 正文仅从合法开放来源获取；非 OA 回退到摘要/标题。全文不持久化。
- AI 预览默认不下载收费的 OpenAlex Content API 文件；正式运行保留额度保护。预览、日志及公开仓库不得包含私人订阅、论文级私人报告、缓存或凭据。
- 公开仓库只保存脱敏源码、测试、文档和受控工作流；私人仓库永不公开。生产调度、邮件、私人配置及 Cloudflare 绑定保持现状。

## 3. 编辑质量：当前阻塞

- 第 19 次受控无邮件预览 [run 48525858837](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48525858837) 未形成可验收的跨文献综合，并暴露单篇解读文本完整性问题；私人报告和缓存仅保留在 Private 仓库。
- 第 20 次受控无邮件预览 [run 48740772292](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48740772292) 在 PR #31、#32 合并后 completed/success。高层结果：15 篇入选，12 篇完成单篇 AI 解读，9 篇通过来源核验并进入综合流程；0/9 篇成功跨文献综合，8 篇作为独立研究摘要呈现，仍有跨文献结果表述与具体性校验拒绝。报告、论文清单、缓存和详细诊断仅保留在 Private 仓库。
- 第 20 次预览的私人提交仅新增 AI 缓存、预览报告和用量记录；`data/state.json` 未改变，未修改扫描基线、正式投递回执、订阅或生产配置。OpenAlex Content API 文件下载数为 0；私人用量报告留在 Private 仓库。
- 第 21 次受控无邮件预览 [run 48917902216](https://github.com/Tianxiang-C/research-digest-cloud/actions/runs/48917902216) 于 2026-12-12 10:16（UTC+8）completed/success。15 篇入选，10 篇通过单篇原文核验并进入独立研究速览，5 篇暂不纳入结果，0 篇进入跨文献综合。HTML 和 Markdown 分区及参考文献数量一致，独立速览中未检出明显截断。综合草稿止于确定性证据校验，未触发定向重写，逐篇跨文献核验阶段未运行。编辑质量验收仍待完成。
- 第 21 次预览实测 OpenAlex Content API 文件下载数为 0。预览提交仅包含私人报告、AI 缓存和用量记录，未写入订阅或投递状态。公开工作流未上传产物。
- PR #31 已修正段落数量契约和不完整单篇解读拦截，但真实跨文献综合仍未达标；PR #32 已优化 CI 与开发流程。自动 CI 成功不等于编辑质量验收通过。
- 新版整期综述式推送仍为 staged/opt-in；正式日报/周报继续使用现有生产版式。
- PR #33 为三类确定性措辞拒绝增加一次定向重写，受整期调用预算及软时限约束，并为必要的逐篇来源核验预留调用。整期润色仅处理核验通过的主题综述。HTML 和 Markdown 均提供本期导读、主题综述、独立研究速览、引用追踪、自动核验与说明及 APA 7 参考文献，有暂不纳入结果的文献时单独列出。
- PR #34 为现有证据校验增加八类固定拒绝原因。无邮件 Editorial Preview 的私人报告按阶段汇总规则命中次数，便于区分设计、双向表述、显著性、因果措辞等问题。证据门槛、定向重写条件和模型调用额度保持一致。第 21 次草稿的具体拒绝原因仍无法从已保留的粗分类追溯。

## 4. 开发与验收流程

- 自动化 CI 负责代码、回归测试和公开源码安全检查；真实模型质量另按 [编辑质量验收标准](docs/EDITORIAL_ACCEPTANCE.md) 评估。
- 先用确定性测试覆盖结构、来源归属、研究设计、方向/显著性、完整性及回退逻辑；功能代码合并后，再按需运行一次受控无邮件预览。没有相关代码变化时，不重复触发真实预览。
- 受控预览只通过可信 `main` 上的 `.github/editorial-preview-request.txt` 触发。通用 CI 已配置忽略该标记文件，避免一次预览额外运行整套代码测试。
- PR 内集中提交完整功能修改；不要在打开的代码 PR 中反复提交“记录 CI 已通过”的文档提交。PR CI 会按整个 PR 的变更范围判断，单独追加 Markdown 提交仍可能再次触发整套测试。合并或完成重要阶段后再统一更新状态。
- 长任务采用小批量读取和阶段性检查点：先读元数据和相关文件，只获取需要的 patch；仅在 job 失败时读取对应日志；不批量拉取所有运行日志、完整仓库树或私人报告。

## 5. 下一步

1. 代码和确定性验证已完成。第 22 次受控无邮件预览待用户明确要求。新增诊断在本地执行，额外模型调用为 0；预览沿用现有调用预算和 OpenAlex Content API 默认零下载上限。
2. 在私人报告核查各阶段的证据拒绝分类和逐篇核验结果，判断是否存在来源充分的可比研究。仅针对得到证据的失败原因准备下一轮修正。
3. 新版格式须通过编辑质量验收并经用户明确确认后方可进入正式配置。

## 6. 文档职责

- `README.md`：项目用途、架构、安全边界、开发入口。
- `AGENTS.md`：跨对话长期开发规范、权限与工具使用约束。
- `PROJECT_STATE.md`：当前状态、阻塞问题、验证证据和下一步。
- `docs/DEVELOPMENT_HISTORY.md`：旧状态文档的完整历史归档，仅作追溯，不作为当前状态来源。
- `docs/EDITORIAL_ACCEPTANCE.md`：编辑质量的固定评测场景、硬性门槛和人工评分标准。
- `docs/MIGRATION.md`：双仓库迁移、生产切换和回滚说明。

新对话先读取 README、AGENTS、PROJECT_STATE 和本任务相关文档，再核对当前分支、代码与 Actions 实际状态。不得依据历史记录推断当前运行情况。
