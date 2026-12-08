# SciCrucible v2.1.0 — 科学智能知识库

> 从文献摄入—知识分析—科学讨论—学术写作的全闭环。

v2.1.0 新增可移植的材料文献建库核心：冻结来源、配置字段、人工审阅、暂存、显式入库与有界查询/导出。它复用原数据管线的证据与门禁，不随包附送个人研究数据。

**一句话部署：** 从 GitHub Release 下载 v2.1.0 源码包并解压到自己的目录，创建 Python 3.11+ 虚拟环境并安装 `requirements-dataset.txt`，按 [手册](MANUAL.md) 验证合成流程，再把工作台的项目根与 Python 绑定到该安装。

可从 [GitHub Release](https://github.com/Xinyang-Li666/SciCrucible/releases/tag/v2.1.0) 获取固定版本。支持范围和联验结果见 [发布状态](docs/release-status.md)。

## 从自己的 PDF 开始

准备自己的 PDF、领域 profile 与 mapping，固定来源/文本指纹和逐字段原文定位；执行 prepare 后人工逐项审阅 review-request.json，保留 conflict/insufficient；通过门禁后暂存，经明确授权 commit，最后按用途导出。没有批准的候选不能作为已审数据交付。完整参数和配置约束见 [MANUAL.md](MANUAL.md)。

核心本地路径无需外部模型 Key。自动提取/外部复核、下载、MP 等能力分别依赖配置和本版支持范围，不能把可选插件当作默认已启用。

## 四阶段路由

| 任务 | 技能/入口 |
|---|---|
| 文献摄入 | forge-ingest，PDF预检后编译知识 |
| 知识分析 | forge-search，probe 后按候选 read_args 定向读取 |
| 科学讨论 | forge-think，以本地证据讨论机制与假设 |
| 学术写作 | forge-writing，文献锚定、先大纲后逐段写作 |
| 材料建库 | forge-db / forge-extract；本版只提供手册列出的核心 CLI |
| 全文与SI下载 | forge-download，可选依赖与访问授权见 [下载手册](docs/paper-download.md) |

其他 Agent 直接读取 `.agents/skills/<技能>/SKILL.md`，使用 [公共指令模板](AGENTS.public.md) 与 [接入指南](docs/agent-quickstart.md)。

## 范围与隐私

包中只包含通用代码、配置和合成样例。三个现有材料库、共享 wiki、私人 PDF、逐篇规则、凭据、授权账本、浏览器登录态均不随包。本版不承诺读取所有现有生产库的 source_kind；未支持类型应明确拒绝。

Windows 修订试装版已用合成数据验证导入、详情与 PDF 原页回查。实时查询仅提供汇总。版本和来源绑定要求见[版本验收说明](docs/release-candidate-notes.md)。

版本变更见 [CHANGELOG](CHANGELOG.md)。许可为 [GPL v3](LICENSE)。

正式用户库必须位于安装目录的 `database/datasets/<id>`；合成 demo 的 output 使用系统临时目录中的全新子目录（Python 可用 `tempfile.gettempdir()` 获取）。dataset 门禁不支持任意外部持久目录，勿通过放宽门禁迁就路径。来源、提取与 prepared 可使用另建的合理目录，但仍遵守输出/来源重叠检查。
