---
name: forge-extract
description: 可移植候选的材料文献建库核心；冻结来源、逐字段人工审阅、暂存、授权提交与查询导出。
---

# forge-extract — v2.1.0-rc.1 候选入口

先读 [用户手册](../../../MANUAL.md)、[候选状态](../../../docs/release-status.md) 与[独立验收记录](../../../docs/release-candidate-notes.md)。只允许实际发布的8个 material_dataset.py 子命令：init、template、prepare、stage、commit、export、query、capabilities。参数以该候选 --help 为准。

## 文献到库

1. 自己的 PDF 使用 scripts/public_pdf_extract.py --pdf <PDF> --rule <rule.json> --output-dir <新提取目录>。规则需 label/value/unit/temperature 命名组，仅是可替换正则候选，不是任意版式自动提取。保留冻结 PDF/文本哈希、物理页、quote 与字符区间，人工核对每个字段。
2. 以自己的领域 profile、mapping、raw.json、evidence.json 运行 prepare。prepare 自动生成 prepared.json 与 review-request.json；没有独立 review-request 命令。
3. 人工逐问题核对原文和关键条件，按请求契约填 response，保留 request_id/payload_sha256/evidence_ids，构造 [{request,response}] 给 stage --reviews。缺证、冲突必须如实 quarantine，不默认批准、不模拟真实模型或人工实审。
4. 主代理独立验收 accepted/quarantined/excluded、来源和计数。正式库必须在安装根 database/datasets/<id>；先获明确授权，再 init 新库、使用当前 catalog 哈希 commit、按 requirements 显式 export。不覆盖旧库、来源或历史运行目录。
5. query 的 columns/where 使用 JSON Pointer，where 为精确匹配；evidence expand 使用 dotted 路径，不全库展开。未知 source_kind 拒绝，不冒充读取三个生产库。

## 明确禁用的未发布入口

本候选不开放 collection、review-cycle/review-cycle-finish、发送器、MP、实验/计算模型写入和私有程序规则。不得依据旧版技能调用这些路径，不能自动安装或使用原生产工作区补齐。外部模型不是人工核心流程的必需依赖。

## 验证、会话与授权

合成验收使用 examples/synthetic-materials/demo.py --output <系统临时目录下全新子目录> --approve-synthetic；该标志只用于合成模拟，不替代真实人工审阅或生产授权。安装外任意持久库路径不支持，不能放宽门禁。

一篇/小批次一会话，完成后 session_handoff.py write；下一会话先 check，再读 next_command。模型调用、额度、门禁放宽和生产入库分别授权；只发送 pending，held 不发，失败不自动重试，conflict/insufficient 不自动重问。当前任务禁止生产入库、推送与创建 Release；本地候选留用户确认。
