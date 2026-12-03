# 设备采集与官方 CVE 产品核验

本模块读取候选 URL，抓取正文并提取设备基本属性，补充 UUID、来源、地区证据，再查询官方 CVE Search API，并仅保留 CNA 产品字段核验通过的候选关联。产品命中不表示具体版本已确认受影响。

candidate_input/、webpage_capture/、content_extraction/ 分别处理候选输入、受限网页请求和 Markdown 正文；attribute_extraction/ 维护通用提示词和字段校验；region_resolution/ 保存地区证据；cve_enrichment/ 负责官方查询与失败重试；result_storage/ 保存结果。

真实候选清单、正文、设备、缓存、日志及结果均不随公开版本提供。新输出集中放在本模块 results/，使用新空目录，不覆盖原始记录。

在根目录激活 .venv 后执行入口 --help。--input 为自有候选 URL JSON，--output-dir 为新空目录，--max-sites 和 --max-pages 限定范围，--model-concurrency 限制模型并发，--skip-cves 跳过官方漏洞查询。真实提取需要环境变量 DEEPSEEK_API_KEY。
保留 robots、主机边界、并发和请求延迟限制。首次真实验证应显式设置 --max-sites 1 --max-pages 2 --model-concurrency 1 --skip-cves。

--resume-preview 离线盘点；--prepare-resume 保存快照；--resume 仅接续同一输入和规则的原批次。页面状态与提取失败、CVE 查询错误分别记录，失败不被当作成功但无产品。

完整字段约定见[上级 README](../README.md)。无需网络和密钥的演示使用根目录 examples/demo/classified/，按根 README 离线建库。
