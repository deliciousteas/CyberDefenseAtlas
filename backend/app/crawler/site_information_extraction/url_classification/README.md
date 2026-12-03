# 候选设备页面筛选

本模块从网站一层链接采集结果中筛选 URL 路径包含 `product` 或 `products` 的页面，供后续设备采集使用。关键词命中只表示候选页面，不表示页面一定包含设备。

输入默认由网站采集模块选择：优先读取新采集批次，不存在时读取历史批次。默认输出为本目录 `results/selected_product_url_pages.json`；历史 JSON 随目录迁移保留，文件内容不改写。

在项目根目录激活 `.venv` 后运行：

```powershell
.\.venv\Scripts\python.exe -m backend.app.crawler.site_information_extraction.url_classification.filter_product_url_edges
```

`--input`、`--output` 可指定其他文件。默认筛选结果可重新生成；需要保留已有结果时指定新的输出文件。设备字段与整体流程见[上级说明](../README.md)，后续执行[设备采集](../device_acquisition/README.md)。
