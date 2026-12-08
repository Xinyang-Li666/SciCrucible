# v2.1.0 发布状态

v2.1.0 提供可移植的本地文献建库工具。

## 发布范围

包含通用材料文献建库核心 init/template/prepare/stage/commit/export/query/capabilities、来源定位的可替换正则候选提取、领域配置和合成 PDF 验收。prepare 自动生成绑定复核请求。复用既有证据/门禁/store，不通过另造简单数据库绕过审核。

不包含完整 collection、MP、实验/计算模型写入、私有逐篇规则；不支持的 source_kind 明确拒绝。三个现有材料库、共享 wiki、私人来源、凭据与历史运行状态不随包；不承诺候选能读取全部生产数据库。

## 验收分层

- SciCrucible 全量 42 项测试通过。合成 PDF 流程通过，包括待审导出为零、合成模拟批准后导出、重复提交不新增。
- 客户端 adapter query/export 通过；正式MCP summary query通过，逐记录请求按策略返回 ACCESS_DENIED。
- 合成批准是模拟，不代表真实人工或模型审核、科研准确率或生产库兼容性。
- Windows 原安装版使用单独提供的正式脚本验证导入和详情。修订安装版 `0.1.0-trial.4.scicrucible.1` 使用包内入口通过重复导入、详情引文及 PDF 第 1 页回查。详见[版本验收说明](release-candidate-notes.md)。
- 正式库只允许安装目录下 database/datasets/<id>，系统TEMP仅用于合成验收；不支持任意外部持久库目录。

实际回执、路径范围与剩余限制见[独立验收记录](release-candidate-notes.md)。生产入库和真实模型调用各自需要授权。
