# v2.1.0-rc.1 Agent 接入与验证

先读 [手册](../MANUAL.md) 与 [发布状态](release-status.md)。此为本地候选，不是已公开版本；三个生产材料库与共享 wiki 均不随包。

## 独立安装验证

从候选安装根创建 Python 3.11+ venv，安装 requirements-dataset.txt；将所选解释器的绝对路径用于所有命令。先执行 material_dataset.py capabilities，再运行 examples/synthetic-materials/demo.py --output <系统临时目录下的全新子目录> --approve-synthetic 并检查 receipt.json。此标志只模拟合成审核，不证明真实人工审阅或科研准确率。

自己的 PDF 用 public_pdf_extract.py 绑定可替换 regex 配置生成候选，再 prepare、逐字段人工核对请求、stage、授权 commit、export。详细命令见手册，禁止复制合成批准标志为生产审核捷径。

## 工作台绑定

正式客户端为 SciCrucibleClient.execute，MCP 封装为 SciCrucibleTools。knowledge.scicrucible_project_root 指向安装根；knowledge.scicrucible_python 指向该安装的虚拟环境解释器。数据库路径、来源根与 artifact_root 必须按官方绑定契约配置，不能指向原研究目录或放宽路径边界。

通用客户端配置示意（替换占位符为自己的绝对路径，合并到宿主已有配置）：

```json
{"knowledge":{"scicrucible_project_root":"<安装根>","scicrucible_python":"<虚拟环境Python>","scicrucible_source":"<安装根>/wiki"}}
```

source 仅用于根目录后备推导，显式 project_root 优先。trial 的项目 pin 另用以下结构，须合并到正式项目注册表；它不是完整独立配置文件：

```json
{"evidence":{"root":"<安装根>","dataset":"database/datasets/<库名>","python":"<虚拟环境Python>"}}
```

trial 的 dataset 为相对 root 的路径，客户端 dataset 请求使用明确库路径。改配置后先检查 capabilities，再在允许的项目 pin 下发 summary query。若库不在允许路径、source_kind 未支持或策略拒绝，停止并报告，不能改成生产库求通过。

trial 正式入口 first_release_bound_read 的只读路由为 capabilities/query，策略仅允许 summary query；带记录选择可能返回 ACCESS_DENIED。probe/expand/export 已在客户端适配器联验，Windows 实时入口仍只允许汇总。修订安装版的导入和原页回查使用冻结导出，发布时以 `--source-evidence` 提供证据清单，并显式绑定 PDF 来源目录。export 适配器需要 requirements_ref 为 ArtifactRef，且 output_dir 在允许 artifact_root 内。

数据库 query 的 columns 与 where 使用 JSON Pointer；evidence_query expand 使用 dotted 路径。候选 read_args 优先原样使用，不猜 source ID。响应必须核对 status、返回/匹配数、截断和来源定位。

## Agent 工作纪律

读取项目 .agents/skills 中同名技能，技能不能扩大本候选 CLI 支持范围。主代理冻结审计与执行计划，执行者按范围操作，主代理独立验收。失败与未支持源类型如实报告，不修改生产库、不外发私人证据、不将命令存在写成联验通过。

## 客户端 export 的工件引用

适配器请求遵循 `llm-mc-scicrucible-request/1.0` 契约、action `export`、artifact_root 与 payload。payload 包含 route `dataset`、dataset、requirements_ref 和 output_dir。requirements_ref 的 relative_path、size_bytes、sha256、media_type 必须指向本次 artifact_root 下真实 requirements.json；字节数和摘要由真实文件计算，不能复制占位摘要。output_dir 也须位于该 artifact_root 内且为新目录。

```python
from pathlib import Path
import hashlib
p = Path("<本次artifact_root>") / "requirements.json"
raw = p.read_bytes()
requirements_ref = {"relative_path": "requirements.json", "size_bytes": len(raw),
                    "sha256": hashlib.sha256(raw).hexdigest(), "media_type": "application/json"}
```

这段仅构建真实 ArtifactRef，不自动发请求或代表正式 trial 已开放 export。验收必须分别记录适配器执行、正式 trial 策略与返回工件来源。

正式用户库必须位于安装目录的 `database/datasets/<id>`；合成 demo 的 output 使用系统临时目录中的全新子目录（Python 可用 `tempfile.gettempdir()` 获取）。dataset 门禁不支持任意外部持久目录，勿通过放宽门禁迁就路径。来源、提取与 prepared 可使用另建的合理目录，但仍遵守输出/来源重叠检查。
