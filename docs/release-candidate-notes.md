# v2.1.0-rc.1 发布候选验收说明

本候选仅保存在本地，未推送、未创建Release。建议正式版本v2.1.0，待用户确认发布范围。

## 随包入口与依赖
- `.agents/skills/forge-db/SKILL.md` 与 `forge-extract/SKILL.md`：通用人工复核建库入口。
- `scripts/public_pdf_extract.py`：用户PDF和可替换JSON正则规则生成候选及字面定位；不是任意版式自动理解器。
- `scripts/material_dataset.py`：init/template/prepare/stage/commit/export/query/capabilities；prepare自带人工请求，使用通用gate/store。
- `scripts/evidence_query.py`：有界probe/expand文献证据查询，和正式库query/export分开。
- `examples/synthetic-materials/`：合成PDF生成及正反门禁验收。`requirements-dataset.txt`为最小PDF依赖；既有下载功能另需requests及可选playwright。
- 不调用模型即可完成手工审阅路线；外部模型、文献检索/下载和MP/计算适配不作为本次建库依赖。三个生产材料库和共享wiki不随包。

## 已实际验证
- 从Git归档干净副本及新Python环境安装，合成PDF提取到待审/显式批准模拟/提交/导出/查询完成。
- 未审导出0；批准模拟导出1；重复commit返回already_committed；源文本变更被拒绝。
- 查询中的data.material_identity.origin按字符偏移回放引文，并匹配合成PDF物理第1页；保留300 K、3.6 um/s及复核状态。
- 候选全量42项测试通过，其中30项文献证据查询回归。原完整工作区基线1053项、1个缺pdfplumber错误、5跳过；候选是更窄的公开闭包，测试数不可混作覆盖率比较。
- 工作台正式源码适配器probe/expand/单条query/export通过；正式MCP汇总查询通过、逐条查询按既有权限策略ACCESS_DENIED。
- 工作台正式intake命令及临时HTTP宿主材料表/详情通过；重复导入1个来源1条记录。测试隔离于生产注册表，不声称试装二进制已通过。

## 限制与待办
- Windows 0.1.0-trial.4已安装二进制未联验；测试的是当前工作台源码正式服务入口，含测试权限fixture及临时HTTP宿主。
- HTTP详情提供导出JSON属性指针/哈希，并未提供可点击PDF原页。要在trial实时逐记录查询，需最小扩展既有只读SourceScope策略；不得全局放开。
- 本候选支持普通literature_observation；旧graded/MP/计算/实验来源适配器明确拒绝，独立分发的三库不可直接假定兼容。
- 不包含program_rule_prose_five及任何逐篇模板。公开可替换规则接口只生成候选，不能跳过原门禁。
- 合成批准是显式协议模拟，不是对真实论文的人工审核或科学准确率结论。真实使用必须逐项填写绑定请求并取得入库授权。
- 正式库必须位于安装根database/datasets下，测试库可在系统TEMP；任意外部路径不会自动获准。

精确文件清单、哈希、环境和含本机路径的运行回执放在候选之外，供发布审核，不进入公开源码包。
