# 设备分类与能力证据

读取设备属性及来源正文，依据输入词表生成分类和能力建议。分类理由、置信度、逐字引文和来源 URL 必须可追溯；建议与独立人工审核文件分开保存。此阶段不查询 CVE。

公开版本默认读取根目录 examples/demo/taxonomy.md，这是完全虚构的结构样例，并非真实研究词表。当前解析器要求 6 个一级类、26 个二级类及非空能力词表。正式分类前须自行准备适用词表并在本地替换示例，避免提交私有词表。

device_records/ 负责读取及兼容；category_and_capability/ 维护解析、提示词、校验和模型调用；review/ 保存、校验并应用实际审核；result_storage/ 输出检查表及统计；results/ 存放不入 Git 的批次。

在根目录激活 .venv 后，查看入口 --help。--input 指定设备 JSON，--output-dir 指定新空目录，--sample-size 0 处理全部输入，--model-concurrency 控制模型并发。真实模型调用需要本地密钥。
--skip-classification 用于离线验证；--convert-classification 转换已有分类格式；--resume 仅接续同一输入的同一批次；--reviews 应用独立审核工作表。所有格式转换保留原始来源和 UUID。

离线建库使用 examples/demo/classified/，运行方法见[知识库说明](../../../knowledge_base/README.md)。字段约定见[上级说明](../README.md)。
