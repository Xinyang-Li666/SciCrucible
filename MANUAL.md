# SciCrucible v2.1.0 用户手册

本手册适用于 v2.1.0。安装前可查看 [发布状态](docs/release-status.md) 和工作台兼容范围。

## 安装、Python 与数据目录

从 [GitHub Release](https://github.com/Xinyang-Li666/SciCrucible/releases/tag/v2.1.0) 下载源码包并解压到自己的安装目录，在该目录执行（Windows PowerShell）：

```powershell
py -3.11 -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements-dataset.txt
.venv/Scripts/python.exe -B scripts/material_dataset.py --help
.venv/Scripts/python.exe -B scripts/material_dataset.py capabilities
```

其他平台使用 Python 3.11+ 的 `python -m venv .venv` 与 `.venv/bin/python`。核心 PDF 依赖为 PyMuPDF；包管理安装本身需要网络，核心数据流程可离线执行。选定同一个绝对 Python 路径供 CLI 和工作台使用，避免宿主 Python 缺依赖。

数据库根目录由每次 `--dataset` 显式指定，正式库限安装根下 database/datasets/<id>，系统临时目录仅用于合成验收。原始 PDF、冻结文本、prepared、stage、export 使用明确且相互隔离的目录，输出选全新目录，不覆盖历史运行；输出路径还受来源重叠和工作台 artifact_root 约束。三个现有材料库与共享 wiki 不随包，不能把本地已有科研数据当作新安装附带内容。

## 合成验收与自己的 PDF 候选提取

```text
python -B examples/synthetic-materials/demo.py --output <系统临时目录下的全新子目录> --approve-synthetic
```

脚本生成合成 PDF，检验待审导出为零、显式模拟批准后导出一条、重复提交不重复，并生成 receipt.json。`--approve-synthetic` 是合成验收模拟，不是真实人工审阅，禁止用于替代生产审核。不加该标志时停在 awaiting_human_review，生成 human-response-template.json 与 prepared/review-request.json，供逐项人工填写。

自己的 PDF 可先运行：

```text
python -B scripts/public_pdf_extract.py --pdf <自己的PDF> --rule <rule.json> --output-dir <新提取目录>
```

rule.json 的 pattern 为可替换正则，需命名组 label/value/unit/temperature；合成示例不适用于任意版式。输出 raw.json、evidence.json、冻结 source/paper.pdf 与 paper.txt，以及带 physical_page/start/end/quote 的 source-locations.json。它们只是候选和来源定位，必须逐字段人工核对；再按下面 prepare 流程处理。不要把零匹配、缺证或冲突当作通过。

## 用自己的 PDF 与字段配置建库

本版核心命令为 init、template、prepare、stage、commit、export、query、capabilities；以实际 `--help` 为准。prepare 自动生成 review-request.json，不需要另外猜造 review-request 子命令。

1. 预检 PDF：`python -B scripts/ingest_prepare.py <自己的PDF>`。预检仅给页数/文本/DOI警告，不代表已提取科学事实。固定 PDF 和解析文本哈希、解析版本、文档/snapshot ID。
2. 配置领域 profile（目标性质、单位、关键条件、可空性）和 mapping（原字段 JSON Pointer）。examples/synthetic-materials 中的配置只说明合成样例，不是任意领域的科学标准。
3. 准备提取 JSON 与 evidence：逐字段 quote 必须能在冻结文本中回放，绑定 documents、parse_snapshots、evidence、coverage_scopes。先人工定位，不能猜值；图内取值或未知规则不自动放行。
4. 运行 prepare，保留原输入、profile、mapping 与证据绑定：

```text
python -B scripts/material_dataset.py prepare --input <提取JSON> --profile <profile.json> --mapping <mapping.json> --evidence <evidence.json> --source-root <来源根> --output-dir <新准备目录>
```

5. 人工读取 prepared 与 review-request.json，逐问题核对原文、条件、单位、来源及覆盖范围。按请求契约保存 request/response 回答，保持 request_id、payload_sha256、问题与 evidence_ids 一致；supported、conflict、insufficient 如实记录。没有 reviews 不等于默认批准。人工审阅不是模拟模型调用，也不自动构成入库授权。
6. 暂存并核对 accepted/quarantined/excluded 和原因：

```text
python -B scripts/material_dataset.py stage --prepared <准备目录> --reviews <reviews.json> --output-dir <新暂存目录>
```

7. 获明确授权后在新库初始化并提交，使用当前 catalog 指纹，勿覆盖已有库：

```text
python -B scripts/material_dataset.py init --dataset <新库根> --dataset-id <名称> --profile-version <版本>
python -B scripts/material_dataset.py commit --batch <暂存目录> --dataset <库根> --expected-catalog-sha256 <当前指纹>
python -B scripts/material_dataset.py export --dataset <库根> --requirements <筛选JSON> --output-dir <新导出目录>
```

入库会重新检查来源/回执/catalog；失败应保留原状态，不能通过放宽门禁求通过。导出只交付符合条件的记录；空结果不是批准待审记录的理由。requirements 使用 JSON Pointer→精确值，不能视为 SQL 或任意表达式。

## 定向查证与查询

先 `python -B scripts/evidence_query.py probe --query "问题"`，采用相关候选 read_args；不要猜 source ID 或全库展开。expand 的字段路径使用 dotted 形式。数据库 query 的 columns/where 使用 JSON Pointer，例如 `/record_id`，where 是 JSON 对象精确匹配。不可互换两种路径语法。

```text
python -B scripts/material_dataset.py query --dataset <库根> --record-id <ID> --columns /record_id --where {} --limit 5 --max-chars 3000
```

记录 ID、匹配数、返回数、截断原因都要核对。错误不是无数据，未支持 source_kind 必须报错，不能伪装成成功读取现有生产库。证据页/行或字符区间用于回查原 PDF，不能以汇总值替代逐字段来源。

## 工作台接入边界

正式适配器是 SciCrucibleClient.execute，MCP 外层是 SciCrucibleTools。绑定项 knowledge.scicrucible_project_root 指向安装根，knowledge.scicrucible_python 指向该虚拟环境 Python；同时配置允许的数据库/来源/工件目录，不能只改根路径就声称联通。

trial 的 first_release_bound_read 只开放 capabilities/query，且正式策略限制 summary query；记录选择可能 ACCESS_DENIED。probe/expand/export 属于客户端适配器路径，不代表 trial 端全部开放。export 适配器要求 requirements_ref ArtifactRef，且 output_dir 位于允许的 artifact_root。使用修订安装版的正式导入入口发布冻结导出时，传入证据清单 `--source-evidence` 并显式绑定原件目录，可从记录详情打开 PDF 原页。旧快照需补录对应来源信息。完整调用与版本边界见[接入指南](docs/agent-quickstart.md)。

## 外部服务何时配置

人工离线路径不需要模型服务。真实自动提取/复核前先核本版是否支持该入口，再配置模型提供方、凭据、授权与预算；本版不发布完整 collection/MP/实验模型写入管线。不得把未支持路径自动补装或转生产库。

下载工具可选安装 requests、pymupdf；浏览器另需 playwright 和本机浏览器。Elsevier 使用 ELSEVIER_API_KEY，Unpaywall 使用 UNPAYWALL_EMAIL，缺失明确跳过或拒绝；见 [下载手册](docs/paper-download.md)。期刊表读取可选 openpyxl，发现工具按需配置，不是本地建库前置。

## 会话、授权与验证

一篇/小批次一会话，完成后用 session_handoff.py write 留交接；下一批全新会话先 check 再读 next_command。模型调用、额度、门禁放宽、正式入库各守授权；只发送 pending，不发 held，失败不自动重试，conflict/insufficient 不自动重问。本次只允许合成验收入库，不授权生产数据写入。

测试结果、已联验的工作台版本和剩余限制见[版本验收说明](docs/release-candidate-notes.md)。

正式用户库必须位于安装目录的 `database/datasets/<id>`；合成 demo 的 output 使用系统临时目录中的全新子目录（Python 可用 `tempfile.gettempdir()` 获取）。dataset 门禁不支持任意外部持久目录，勿通过放宽门禁迁就路径。来源、提取与 prepared 可使用另建的合理目录，但仍遵守输出/来源重叠检查。
