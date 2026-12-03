# URL 路径词频与图表

本模块从已有链接采集结果中重新解析 URL，生成词云、前 20 高频词柱状图和可追溯统计。不重新访问网站，不依赖原 JSON 中可能过时的 word_frequency 表。

## 目录与数据流

```text
url_word_analysis/
├── run_word_frequency_charts.py
├── url_parsing/             # URL 路径解析和关键词黑名单
├── frequency_count/         # 读取链接、去重和词频统计
└── visualization/           # 单色词云和前 20 柱状图
```

采集 JSON → 读取并去重 target URL → 解析路径及黑名单过滤 → 统计词频 → 绘图并保存批次。上级目录的绘图入口转发到本模块，不保留第二份绘图实现。

## URL 解析规则

只统计 http、https URL 的路径，不统计协议、域名、查询参数和片段。路径经百分号解码、全半角规范化和大小写统一后，按标点、斜杠及下划线等边界拆词，排除纯数字。不做词干化或单复数合并。

黑名单以 JSON 分类维护，按完整词项全局匹配：

- 184 个 ISO 两字母语言代码和 249 个国家／地区代码，以及常见 URL 别名；en-us 等组合拆分后分别过滤。
- 协议和网络标记，例如 http、https、www。
- 英文介词、连词、冠词及其他语法词，例如 and、about、the。
- 文件后缀和技术停用词，例如 html、php、index，以及本项目指定的 aout。

全局过滤会删除路径任何位置的 ai、it 等歧义代码，这是当前选定的口径；不会删除 encryption 等单词中的部分字母。products、solutions、security 等业务词保留。需要调整时修改黑名单，新批次保存规则副本及哈希。

## 统计口径

`occurrences` 是词在全部去重 URL 路径中的出现次数。同一 URL 内重复出现两次就计两次。`url_count` 是包含该词的去重 URL 数，同一 URL 对该词最多计一次。图表使用 occurrences，降序排列，同频按词名排序。

输入优先采用网站采集模块根目录 `results/site_links/latest_capture/` 中的 JSON，不存在时读取 `results/site_links/historical_capture/`。解析失败的目标链接单独计数，不进入统计。

## 图表形式

词云使用白底和单一深蓝色 `#17365d`，最多展示前 80 个词，字号随频次增大。颜色由白色与深蓝色混合，深蓝权重在线性区间 0.35～1.0 内变化：

```text
权重 = 0.35 + 0.65 × (词频 − 最小词频) / (最大词频 − 最小词频)
```

最小值和最大值取自展示词项；全部同频时统一深蓝。固定随机种子，使同样输入和运行环境下的布局可复现。柱状图使用相同深蓝色，最多显示前 20 项，直接标注次数。图注说明过滤口径与颜色含义。

## 结果与历史图

网站采集模块根目录的 `results/url_word_analysis/historical/` 保存原来的两张 PNG，图像内容不变。新运行默认在同级的 `results/url_word_analysis/` 下创建独立结果批次，不覆盖已有批次，包含：

| 文件 | 内容 |
| --- | --- |
| `url_word_cloud.png` | 单色词云 |
| `url_word_frequency_top.png` | 高频词柱状图 |
| `word_frequency.json`、`word_frequency.csv` | 过滤后的词频和 URL 数 |
| `filter_report.json` | 原始与保留词项、过滤词及次数、无效目标计数 |
| `manifest.json` | 输入哈希、黑名单副本与哈希、绘图参数和前 20 排名 |

公开版本不提供真实词频结果，需自行准备输入并生成新批次。

## 运行入口

在项目根目录激活 `.venv` 后执行：

```powershell
.\.venv\Scripts\python.exe -m backend.app.crawler.site_capture.result_processing.url_word_analysis.run_word_frequency_charts
```

`--input` 可指定其他采集 JSON，`--output-dir` 可指定一个新的空批次目录，相对路径均以项目根目录为基准；`--top` 设置柱状图展示数量，范围为 1～20。总流程及可访问性检查说明见[网站采集 README](../../README.md)。
