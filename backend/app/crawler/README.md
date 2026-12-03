# 网站采集与设备信息处理

采集代码按职责组织，执行顺序由各运行入口和模块 README 说明。

```text
crawler/
├── scrapy.cfg、settings.py
├── site_capture/                   # 可访问性检查、一层链接及 URL 词频
├── site_information_extraction/
│   ├── url_classification/         # 筛选设备页面
│   ├── device_acquisition/         # 属性、来源、地区和 CVE 采集
│   └── device_taxonomy_construction/ # 分类、能力证据和审核
└── shared/                         # URL、访问边界和站点元数据
```

网站配置 → [网站链接采集](site_capture/README.md) → URL 筛选 → [设备属性与 CVE 采集](site_information_extraction/device_acquisition/README.md) → [分类与能力整理](site_information_extraction/device_taxonomy_construction/README.md) → [独立知识库](../knowledge_base/README.md)。

设备字段和 CVE 语义统一维护在[设备信息约定](site_information_extraction/README.md)，URL 黑名单和图表口径见[词频分析](site_capture/result_processing/url_word_analysis/README.md)。各业务模块使用自己的 `results/` 保存结果与缓存，正文引用随批次保留。

Scrapy 工程设置和各入口原有限速规则保持不变。公共访问策略位于 `shared/web_access/`。配置资料在 `app/config/`，独立维护脚本在[tools](../../tools/README.md)。运行前激活根目录 `.venv`，Public distribution uses built-in rules and fictional examples; see the root README.
