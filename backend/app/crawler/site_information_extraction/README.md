# 网络防御设备信息提取与漏洞关联

## 目标与处理流程

本目录负责 URL 筛选、设备属性提取，以及设备分类关系构建。
知识库由并列的独立模块维护。
各模块通过字段统一、来源可追溯的 JSON 传递数据。

```mermaid
flowchart TD
    A[筛选 URL] --> B[抓取网页、提取基本属性]
    B --> C[保存设备基本属性信息]
    C --> D[查询 CVE、核验 CNA 产品名称并保存状态]
    D --> E[依据已有分类体系归集设备]
    E --> F[构建知识库]
    F --> G[构建交互界面]
```

- `url_classification/`：基于关键词匹配方法过滤链接。
- `device_acquisition/`：基本属性和防御能力采集；[运行说明](device_acquisition/README.md)。
- `device_taxonomy_construction/`：依据已有分类体系(设备JSON结构)确定设备分类；[运行说明](device_taxonomy_construction/README.md)。
-  `app/knowledge_base/`：使用上述设备分类结果建库和提供查询。[运行说明](../../knowledge_base/README.md)。


## 设备 JSON 结构

以下示例说明单条设备记录的结构。占位文字仅用于解释字段，不代表真实设备或审核结果。设备集合中的每条记录都采用这一结构。

新采集主文件为 `devices.json`，顶层直接使用设备数组。批次信息、页面处理状态和缺少必填信息的产品拒绝日志单独保存，不在主文件中按网站或页面嵌套设备。`products`、`rejected_products` 是模型中间输出，程序组装后仅将完整设备写入主数组。

```json
{
  "name": "设备名称",
  "device_form": "软件",
  "region": "美国",
  "vendor": "厂商名称",
  "device_specs": "产品介绍、防御用途，以及原文明确提供的型号、版本、性能、接口和运行要求",
  "cve": [
    {
      "cve_id": "CVE-YYYY-NNNN",
      "cve_description": "官方漏洞描述文本",
      "affected_devices": [
        {
          "name": "官方记录中的产品名称",
          "vendor": "官方记录中的厂商名称",
          "affected_ranges": "以文字说明官方记录中的受影响状态、版本范围及适用条件"
        }
      ],
      "CWE": ["CWE 编号及名称"],
      "CVSS": [
        {
          "score": 7.1,
          "severity": "HIGH",
          "specification": "4.0",
          "vector": "官方提供的 CVSS 向量",
          "source": "评分提供方"
        }
      ],
      "references": ["https://example.com/security-advisory"],
      "source": "https://www.cve.org/CVERecord?id=CVE-YYYY-NNNN",
      "product_matches": ["核验命中的官方产品名称"]
    }
  ],
  "metadata": {
    "device_id": "首次入库生成并持久化的 UUID",
    "confidence": "高",
    "sources": [
      {
        "url": "https://example.com/product",
        "markdown_file": "pages/product.md",
        "description": "润色前的原始技术描述"
      }
    ],
    "region_evidence": {
      "method": "vendor_page",
      "source": "https://example.com/contact",
      "quote": "支持地区判断的官网实体地址原文",
      "ip": null,
      "queried_at": null
    },
    "cve_search": {
      "status": "matched"
    }
  }
}
```

### 设备业务字段与必选性

顶层字段中，只有 `cve` 可选，五项基本属性和 `metadata` 均为必填。
必填字段必须填写有效值，不能仅保留字段名，也不能用 `null`、空字符串或“未知”“未找到”等占位内容代替。

| 字段 | 必选性 | 含义与记录规则 |
| --- | --- | --- |
| `name` | 必填 | 设备名称，对应旧字段 `product_name`，必须能够从来源中确认。 |
| `device_form` | 必填 | 单选，仅允许“软件”“硬件”。 |
| `region` | 必填 | 单选，仅允许“美国”“台湾”。 |
| `vendor` | 必填 | 设备所在公司名称，统一使用此拼写，替代 `manufacturer` 。 |
| `device_specs` | 必填 | 对应旧字段 `product_description`，保存产品介绍、功能，以及明确提供的型号、版本和规格信息。1-2句话 |
| `cve` | 可选 | 该设备关联的漏洞数组。未查询或查询失败时可以省略；查询完成但无匹配时可为 `[]`，具体状态记录在 metadata 中。只保存产品核验通过的记录。 |
| `metadata` | 必填 | 保存内部标识、综合置信度、来源及处理信息。其中的条件性字段按实际情况填写，不要求所有子字段都有值。 |

### CVE 字段

| 字段 | 含义与记录规则 |
| --- | --- |
| `cve_id` | 官方漏洞编号，用于识别和关联。 |
| `cve_description` | 漏洞描述字符串，不设置 `lang` 子字段。不得补充官方记录未说明的结论。 |
| `affected_devices` | 官方影响信息数组，包含产品名称、厂商及影响范围。厂商和产品名称按官方记录保留，不用设备记录中的值覆盖。 |
| `affected_devices[].name` | 官方影响信息中的产品名称。 |
| `affected_devices[].vendor` | 官方影响信息中的厂商名称。 |
| `affected_devices[].affected_ranges` | 文字形式的影响范围，保留版本边界、受影响或不受影响状态、默认状态及适用条件。不拆成多个版本边界字段，也不在 CVE 顶层单列版本。 |
| `CWE` | 弱点类型字符串数组，每项保留编号及名称；缺失时为空数组。 |
| `CVSS` | 风险评分数组。每项保留分数、严重程度、规范版本、向量及来源，不同来源的评分分别保存。 |
| `CVSS[].specification` | CVSS 评分规范版本，例如“4.0”，不是设备版本。 |
| `references` | 厂商公告、修复说明或其他参考资料的 URL 数组。 |
| `source` | CVE 官方详情页 URL。 |
| `product_matches` | 核验命中的官方产品名称数组。只记录产品匹配依据，不另加 `association_status`、`version_assessment` 字段。 |

### Metadata 字段

| 字段 | 含义与记录规则 |
| --- | --- |
| `device_id` | 内部标识，使用 UUID 在首次入库时生成，可用于 RDF 节点标识。 |
| `confidence` | LLM 对整条设备属性提取结果的综合评估，仅允许“高”“中”“低”。每条设备只保存一个置信度。 |
| `sources` | 来源数组，保留每个来源 URL 及 Markdown 正文文件相对路径。合并同一设备的多个来源时，不得覆盖原始证据。 |
| `region_evidence` | 地区判断依据，记录官网证据或 IP 查询来源。 |
| `region_evidence.method` | `vendor_page` 表示官网实体地址；`website_ip` 表示网站 IP；`assumed_us` 表示按项目约定默认美国，未核验实际位置。 |
| `region_evidence.source` | 官网证据页面或 IP 地理位置查询服务的来源地址。 |
| `region_evidence.quote` | 官网实体地址原文；没有此类证据时为 `null`。 |
| `region_evidence.ip` | IP 回退时实际查询的地址；官网判断时可为空。 |
| `region_evidence.queried_at` | IP 查询时间；未执行 IP 查询时可为空。 |
| `cve_search` | 仅含 `status`：`matched` 或 `not_matched`。查询过程另存 `cve_search_log.jsonl`，不记录 `matched_count` 或 `filtered_records`。 |

## 提取与关联思路

### 属性提取

LLM 结合提示词模板，从正文页面中提取网络防御设备，输出五项必填基本属性及一个综合置信度。提示词、结构校验与示例必须采用相同字段名称。不能把产品的保护对象、通用安全特性或笼统的解决方案当作独立产品。

设备型号、版本等信息统一写入 `device_specs`。五项基本属性缺少有效值时，提取结果不符合设备记录要求，不能用占位值填补，也不另设待补全记录类别。
模型不得自行生成漏洞编号或漏洞内容。

程序另行润色 `device_specs`，以设备名称为主语，优先采用一至两句主动句，减少状语。润色保留原有事实、型号、版本、数字和单位；原始描述保存在 `metadata.sources[].description`。校验或模型调用失败时保留原描述，并将原因写入 `specs_polish_log.jsonl`。数字与缩写检查不能代替人工核对技术语义。

### 地区判定

先访问官网厂商介绍、联系地址等页面，依据实体地址判断地区；无法确定时，再查询网站 IP 的地理位置。同一站点复用地区判定结果，避免为每台设备重复查询官网。

地区判断结果为单选，只能是美国或者台湾。

官网和 IP 均未提供证据时，按项目约定默认美国，标记 `assumed_us`，整条记录的置信度设为低。此时 `source`、`quote`、`ip` 均为空，不伪造地址。已知其他地区或证据冲突时不得默认美国，应在提取问题日志中记录原因。

### CVE 查询

使用官方 CVE Search API：`POST https://search.cve.org/search`。以设备名称作为关键词。

关键词查询用于获取待核验的记录。程序检查 `containers.cna.affected[].product`，规范化大小写、全半角和空白后，要求设备完整名称以词边界形式出现在官方产品名称中。

仅描述匹配、产品字段缺失或不匹配，以及已撤销的 CVE 记录，均不写入设备 `cve`。
同一 CVE 按编号去重。
产品匹配表示官方影响信息中存在相应产品，不等于已核实当前设备具体版本受影响；影响范围必须按官方记录保留，不能扩大。

CVE 数据由程序填充，设备提取 LLM 不负责生成。原始分页响应独立缓存以便追溯，设备记录保存整理后的业务字段。

| `metadata.cve_search.status` | 含义 |
| --- | --- |
| `matched` | 当前保存了至少一条产品核验通过的 CVE 关联。 |
| `not_matched` | 当前没有保存的 CVE 关联，包括未查询、查询失败、不完整或无匹配的情况；不能解释为设备没有漏洞。 |

查询是否执行、是否完整、查询时间、错误和重试依据存入 `cve_search_log.jsonl`。原始响应保存在 CVE 缓存，不在设备记录中列出过滤项。

页面状态仅为 `success` 和 `unsuccess`：取得有效的 2xx HTML 即为 `success`。访问失败时保存 `failure_reason`，人工检查报告显示为 `unsuccess(失败原因)`。模型失败、正文为空、没有设备或属性缺失均不改变页面访问状态，分别记录在 `extraction_issues.jsonl` 或 `rejected_products.jsonl`。


## 与本体的对应

设备 JSON 的 `name`、`device_form`、`region`、`vendor`、`device_specs` 分别对应设备本体中的同名属性。`cve` 对应设备到漏洞记录的关系，其内部字段对应漏洞及影响信息。可选的 `cve` 缺省时不创建漏洞关联关系。

UUID、置信度、来源和查询过程属于 metadata，与基本业务属性分开管理。

设备进入分类阶段后，`classification` 只包含 `category` 类别对象和 `capability` 能力数组。类别通过 `first_devices_class`、`second_devices_class` 直接显示中文名称，每项能力通过 `capability_name` 显示中文名称，分别记录置信度、自由表达的 `classification_reason` 和可用引文。类别及能力限于已有词表，推断使用低置信度；程序不通过理由关键词自动识别推断。处理进度和审核信息分别保存在独立文件中，不写入分类业务字段。分类置信度不覆盖 `metadata.confidence`，也不表示实际防御效果。字段示例见[分类模块说明](device_taxonomy_construction/README.md)。
