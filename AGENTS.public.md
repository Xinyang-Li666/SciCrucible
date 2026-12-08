# SciCrucible v2.1.0-rc.1 公共 Agent 指令

- 先读 MANUAL.md、docs/agent-quickstart.md、docs/release-status.md。仅操作用户指定安装和数据目录，核心候选范围以实际 capabilities/--help 为准。
- 用户提供自己的 PDF 和字段配置；先冻结源文件与文本指纹，保留页码/quote/字符区间。正则候选不是通用智能提取，缺失与冲突必须留痕。
- prepare 自动生成 review-request.json。人工逐项核对后以绑定的 request/response 回答暂存；没有审核不放行，正式 commit 仍须明确授权。合成模拟不得冒充人工或模型实审。
- 查询先 probe，再按 read_args 定向读取。query columns/where 使用 JSON Pointer，expand 使用 dotted 字段；核对匹配数、返回数和截断原因，不全库倾倒。
- 正式工作台 trial 只开放受策略约束的 capabilities/summary query；记录选择被拒绝时明确报告。适配器接口存在不等于联验成功。
- 三个现有材料库、共享 wiki、私人 PDF、逐篇规则、凭据、账本和浏览器状态不随包。未知 source_kind 明确拒绝，不能伪造生产库读取成功。
- 一篇或小批次一会话，按 session_handoff 交接；模型调用、额度、门禁放宽、正式入库守各自授权，pending 可发、held 不发，不自动重试或重复问 conflict/insufficient。
- 本轮只允许合成验收目标库写入，不触碰生产数据；本地候选待用户确认，禁止推送、Release或改已有标签。
