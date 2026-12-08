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
- 工作台正式intake命令及临时HTTP宿主材料表/详情通过；重复导入1个来源1条记录。源码联验使用临时注册表。

## 限制与待办
- 原版 Windows `0.1.0-trial.4` 使用另行提供的正式导入脚本通过材料表与详情联验。修订版 `0.1.0-trial.4.scicrucible.1` 从 ZIP 全新安装，包内导入入口重复导入仍只有一条记录。在 Edge 查看引文并打开 PDF 第 1 页，匿名访问、越界路径及被改动的 PDF 均被拒绝。
- 修订版通过冻结导出提供详情和原页回查，实时查询仍只开放汇总。旧快照需要补齐证据清单并显式绑定来源目录才能跳转。工作台定向回归 70 项通过，另有 1 项既有 MCP HTTP 测试因 SDK 参数不兼容失败，该路径未参与导入和回查。
- 本候选支持普通literature_observation；旧graded/MP/计算/实验来源适配器明确拒绝，独立分发的三库不可直接假定兼容。
- 不包含program_rule_prose_five及任何逐篇模板。公开可替换规则接口只生成候选，不能跳过原门禁。
- 合成批准是显式协议模拟，不是对真实论文的人工审核或科学准确率结论。真实使用必须逐项填写绑定请求并取得入库授权。
- 正式库必须位于安装根database/datasets下，测试库可在系统TEMP；任意外部路径不会自动获准。

精确文件清单、哈希、环境和含本机路径的运行回执放在候选之外，供发布审核，不进入公开源码包。
