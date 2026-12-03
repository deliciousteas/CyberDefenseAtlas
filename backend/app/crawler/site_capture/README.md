# 网站可访问性检查与一层链接采集

本模块读取网站配置，筛选可访问网站，采集入口页面中的站内一层链接，再整理链接关系和 URL 词频。目录按职责组织，执行顺序由 `run_pipeline.py` 统一控制。

## 目录与阅读顺序

```text
site_capture/
├── run_pipeline.py
├── site_input/                 # 配置读取、校验、去重和可访问性检查
├── link_capture/               # 一层链接采集及共用采集配置
├── result_processing/
│   ├── site_links/             # 整理、保存网站状态与 source/target 关系
│   └── url_word_analysis/      # URL 解析、词频统计与绘图
└── results/
    ├── site_links/             # 历史与新采集批次
    ├── site_checks/            # 辅助站点检查报告，运行时生成
    └── url_word_analysis/      # 历史图片和词频分析批次
```

先看总入口和本说明，再按职责阅读实现。URL 规范化、robots 和重定向边界复用上级的 `shared/web_access/`，不在本模块重复实现。

## 处理流程

网站配置 → 校验和入口去重 → 可访问性检查 → 保存可访问网站清单 → 采集站内一层链接 → 整理访问状态、链接关系和词频 → 保存 JSON。

可访问性检查以最终 HTTP 响应为 2xx 为准；非 2xx 和请求失败保留状态及错误，不进入链接采集。

链接采集只提取入口页面中的站内链接，不继续请求子页面。可访问但不是 HTML 的入口，以及链接采集阶段失败的入口，均保留记录。不会将它们当作成功但无链接的页面。

词频统计在 JSON 中保留 `word_frequency`，供现有使用方读取。图表由[离线词频分析入口](result_processing/url_word_analysis/README.md)根据实际链接重新统计，不重新访问网站，也不依赖旧词频表。

## 输入与结果

输入默认为 `backend/app/config/sites_reference_config/sites.yaml`。新采集默认写入 `results/site_links/latest_capture/`，包含：

- `accessible_sites.yaml`：可访问网站清单。
- `accessible_site_links_and_url_word_counts.json`：`summary`、`sites`、`invalid_sites` 和 `word_frequency`；网站记录包含访问状态、错误及 `source`、`target` 链接关系。

历史 JSON 和 YAML 保存在 `results/site_links/historical_capture/`。离线分析和后续 URL 分类默认优先使用新采集 JSON，不存在时读取历史批次。
迁移保留历史文件内容，历史 manifest 中记录的原始路径不改写。


后续页面筛选和设备信息流程见[设备信息采集说明](../site_information_extraction/README.md)。
