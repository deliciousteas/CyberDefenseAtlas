# 网络防御设备工作台前端

Vue3 + Vite + Vue 单文件组件，SCSS 管理全局视觉变量，G6 绘制关系图，G2 绘制统计图。旧的 `src/views/main_interface.html` 为历史静态页面，不是当前应用入口。

## 启动

以下命令在项目根目录执行。先安装前端依赖并构建页面；仅在依赖或构建结果需要更新时执行：

```powershell
npm.cmd --prefix frontend ci --ignore-scripts
npm.cmd --prefix frontend run build
```

启动前可先检查虚拟环境、知识库批次和页面路径。检查成功会显示实际使用的数据目录、Python 解释器和端口，不启动服务：

```powershell
.\start_knowledge_workbench.cmd --check
```

查看构建后的工作台，只需启动后端。该入口自动切换到项目根目录并激活 `.venv`：

```powershell
.\start_knowledge_workbench.cmd
```

默认访问 http://127.0.0.1:8766 。后端只绑定本机，提供只读 API 和 frontend/dist 页面。公开版本默认读取本地生成的 backend/app/knowledge_base/results/graph_batches/demo。先按根 README 使用 examples/demo/classified/ 离线建库；不随仓库提供真实批次。

开发 Vue 或 SCSS 时，另开终端，激活同一个虚拟环境并启动 Vite：

```powershell
. .\.venv\Scripts\Activate.ps1
npm.cmd --prefix frontend run dev
```

访问 http://127.0.0.1:5173 。Vite 将 `/api` 转发到本机后端，不提供知识库数据。前端开发服务和后端服务需要同时运行。

PowerShell 根入口支持相同功能；若系统执行策略限制脚本，使用 CMD 入口，不必修改系统策略：

```powershell
.\start_knowledge_workbench.ps1 -Check
.\start_knowledge_workbench.ps1 -OutputDirectory 'backend/app/knowledge_base/results/graph_batches/demo' -Port 8766
```

CMD 对应参数为 `--output-dir`、`--port`、`--check`，帮助参数为 `--help`。PowerShell 使用 `-OutputDirectory`、`-Port`、`-Check`、`-Help`。相对数据目录均按项目根目录解析；从其他工作目录启动时，应使用根脚本的完整路径。

## 自定义后端端口

后端端口按“显式参数 → KB_API_PORT 环境变量 → 8766”选择。Vite 读取相同的进程环境变量，前端页面端口仍为 5173。在两个终端分别设置相同值，再启动各自服务：

```powershell
# 后端终端
$env:KB_API_PORT = '9000'
.\start_knowledge_workbench.cmd
```

```powershell
# 前端终端
$env:KB_API_PORT = '9000'
. .\.venv\Scripts\Activate.ps1
npm.cmd --prefix frontend run dev
```

若后端单独使用 `--port` 或 `-Port`，前端终端也要设置对应的 KB_API_PORT。该配置不依赖前端 .env 文件。端口须为 1～65535 的整数。后端只读工作台与旧聊天服务无关，旧 `serve_kb.py` 已移除，不应作为当前启动入口。

## 验证

关系探索按地区独立计算力导向位置后合并到同一画布。底部仅保留地区和形态筛选；厂商从矩阵名单或图节点选择。设备列表使用限高纵向滚动，每批最多 50 条。G2 精简库显式使用已注册的 classic 主题。

设备类型统计页的厂商选项按所选类型统计并按设备数降序显示。设备关系探索页使用力导向布局按地区展示厂商，节点半径采用平方根映射，中心距离反映设备数量，碰撞避让可能改变实际距离。右侧厂商分布按地区与单厂商设备数区间显示矩阵；选择厂商后在矩阵下方显示分页设备及详情，并与图中厂商节点联动。筛选栏位于画布下方；图、矩阵和设备详情按需加载。

```powershell
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
```

## 文件职责

- `src/App.vue`：分类树、筛选、设备列表和详情布局。
- `src/components/RelationshipGraph.vue`：图实例生命周期、交互和节点选择。
- `src/components/VulnerabilityPanel.vue`：限高滚动、单卡展开的漏洞信息。
- `src/components/SourceEvidence.vue`：描述与链接去重、置信度展示。
- 设备目录支持按国别、软件/硬件形态、厂商、分类、审核状态和 CVE 状态筛选；来源卡片可打开原始网页或查看本批次保存的 Markdown 正文。
- `src/styles/_tokens.scss`：三色基础色板、语义颜色、全局字体。修改颜色只需编辑这里，图也读取导出的 CSS 变量。
- `src/styles/workspace.scss`：布局和组件外观，使用语义颜色变量。

## 当前设备批次的字段映射

| 设备 JSON 字段 | 工作台位置 | 交互 |
| --- | --- | --- |
| `metadata.device_id` | 列表键、设备详情和关系查询 | 选择列表行后按 UUID 加载详情 |
| `name`、`vendor` | 设备列表、详情标题和搜索 | 按名称或厂商搜索 |
| `region`、`device_form` | 列表与筛选栏 | 按美国/台湾、软件/硬件筛选 |
| `classification.category` | 左侧分类树、列表分类和详情分类依据 | 按一级或二级分类筛选 |
| `classification.capability[]` | 设备详情中的防御能力与引文 | 查看能力理由和原始证据链接 |
| `device_specs` | 设备详情基本信息 | 只读查看 |
| `cve[]`、`metadata.cve_search.status` | 漏洞详情与列表状态 | 按 CVE 编号或匹配状态筛选，展开 CVE 卡片 |
| `metadata.sources[]` | 信源依据 | 新标签页打开来源 URL，或读取当前图谱批次内的正文 |
| `metadata.confidence`、`metadata.region_evidence` | 设备详情基本信息 | 查看提取置信度和地区判定来源 |

当前批次的分类建议均保持待审核；无分类关系的记录显示为“未分类”，不生成审核结论。

## 漏洞展示格式

卡片收起时：CVE 编号、关联状态、展开按钮。

展开后依次显示：CVE、描述、受影响设备（厂商、名称、影响范围、状态、字段来源）、影响组合条件、CWE、各来源 CVSS（规范版本、评分、严重程度、向量）、信源链接。

新记录展示官方 CVE 的 affected_devices、CWE、CVSS 和匹配名称。历史记录优先展示已有 CVE CNA affected，只有历史数据缺少该信息时才显示保存的 NVD CPE 配置；前端不发起 NVD 查询。版本范围属于漏洞证据，不等于当前设备已确认受影响。缺失字段不猜测。

## 四阶段数据兼容

建库与服务实现位于[独立知识库模块](../backend/app/knowledge_base/README.md)。新结果保留五项基本属性和 metadata，接口兼容旧页面字段。新 CVE 使用 cve_description、affected_devices、CWE、CVSS、references、source 和 product_matches；页面保留历史漏洞显示，不将产品匹配解释为具体版本已确认受影响。型号和版本并入规格，形态兼容新中文值和历史英文值。
