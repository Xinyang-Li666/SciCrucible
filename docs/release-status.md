# v2.1.0-rc.1 本地候选状态（2026-12-08）

本候选基于公开版本在隔离目录构建，尚未推送、创建 Release 或修改既有标签，等待用户确认。

## 候选范围

包含通用材料文献建库核心 init/template/prepare/stage/commit/export/query/capabilities、来源定位的可替换正则候选提取、领域配置和合成 PDF 验收。prepare 自动生成绑定复核请求。复用既有证据/门禁/store，不通过另造简单数据库绕过审核。

不包含完整 collection、MP、实验/计算模型写入、私有逐篇规则；不支持的 source_kind 明确拒绝。三个现有材料库、共享 wiki、私人来源、凭据与历史运行状态不随包；不承诺候选能读取全部生产数据库。

## 验收分层

- 候选42项测试通过；合成PDF closed loop通过，包括待审导出为零、合成模拟批准后导出、重复提交不新增。
- 客户端 adapter query/export 通过；正式MCP summary query通过，逐记录请求按策略返回 ACCESS_DENIED。
- 合成批准是模拟，不代表真实人工或模型审核、科研准确率或生产库兼容性。
- trial binary 未联验。HTTP intake 正在验收，尚不标记成功。
- 正式库只允许安装目录下 database/datasets/<id>，系统TEMP仅用于合成验收；不支持任意外部持久库目录。

实际回执、路径范围与剩余限制见[独立验收记录](release-candidate-notes.md)。此前公开版本测试数字不作为本候选结论。本轮未授权生产入库、真实模型调用或公开发布。

正式源码HTTP intake材料表/详情与重复导入已联验通过；Windows试装二进制仍未联验，HTTP没有PDF原页链接。详见[候选验收说明](release-candidate-notes.md)。
