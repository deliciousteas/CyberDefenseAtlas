# RDF 构建与本地只读查询

本模块读取分类批次，复制来源正文并构建 RDF，不重新采集网页、不调用模型、不查询 CVE。
ontology/ 维护图谱；query_service/ 提供查询和路径检查；maintenance/ 是显式执行的历史兼容工具；results/ 存放不入 Git 的生成结果。

在根目录激活 .venv 后，使用虚构输入离线建库：

```powershell
. .\.venv\Scripts\Activate.ps1
.\.venv\Scripts\python.exe -m backend.app.knowledge_base.run_pipeline --input-dir examples/demo/classified --output-dir backend/app/knowledge_base/results/graph_batches/demo
.\start_knowledge_workbench.cmd --check
.\start_knowledge_workbench.cmd
```

输出目录必须新建且为空，不覆盖已有批次。默认读取 demo 图谱；自定义路径使用 --output-dir。服务只绑定 127.0.0.1，提供只读 API 及 frontend/dist 页面。
查询包括分类目录、设备筛选、详情、关系、来源正文和聚合统计。来源正文仅可从当前批次证据目录读取。
数据字段规范见[采集与分类约定](../crawler/site_information_extraction/README.md)，前后端开发见[前端说明](../../../frontend/README.md)。
