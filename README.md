# 1. 项目背景

网络防御设备是网络安全防御体系的重要组成部分，为入侵检测、访问控制、威胁隔离等工作提供技术支持。随着大语言模型（LLM）和智能体（Agent）技术的发展，研究人员开始将其引入网络防御领域，辅助开展入侵检测、威胁分析等任务。在涉及具体设备的任务中，模型需要准确理解设备名称、设备规格和防御能力，才能为后续分析提供可靠的信息依据。

然而，通用大模型对网络防御设备专业知识的掌握可能不够充分，在处理设备相关任务时，可能混淆设备名称或错误描述设备功能。因此，有必要引入外部知识,提升大模型在设备相关下游任务中的表现。

面向具体设备的任务，模型不仅需要设备名称、规格等基本属性，还需要了解设备具备哪些防御能力。因此，外部知识需要包括设备属性、防御能力2类信息。

现有网络安全知识资源已围绕弱点、漏洞、网络攻防技术等维度组织了网络安全领域知识，例如通用弱点枚举（MITRE CWE）、通用漏洞与暴露（CVE）、NIST网络安全框架（NIST CSF）。其中，MITRE D3FEND建立了网络防御技术的统一术语,为设备防御功能的描述与比较提供了依据。

然而，现有研究主要从理论知识维度构建知识库，对设备规格、防御能力等设备对象维度的梳理尚不充分。
因此，需要在上述知识库的基础上，组织网络防御设备的属性信息和防御信息，满足设备相关任务的知识需求。

具体而言，本项目提出一套网络防御设备知识库构建框架。首先，从公开的网络防御设备厂商网站中采集产品信息；其次，构建包含6类防御策略和26类设备类型的分类体系，并从元信息、基本属性和防御属性三个维度定义设备字段；然后，受到LLM-as-a-Judge思想的启发，构建设备信息提取智能体和设备类型分类智能体，依据预定义的分类体系和属性字段抽取并组织设备知识。最后，将结构化设备信息整理为知识库，并通过交互式可视化界面展示设备分布、类型和属性，支持用户开展探索性分析。

# 2. 研究思路

研究目标：
构建一套完整的网络防御设备知识库构建流程，实现网络防御设备的信源采集、网页筛选、设备信息提取和可视化。

![研究思路框架图](./doc/figures/network_defense_kb_framework.png)

# 3. 研究结果

## 3.1 采集结果

本批次共采集并记录2,709台网络防御设备，其中X地区设备2,387台，占总量的88.11%；Y地区设备322台，占总量的11.89%。X设备数量约为Y的7.41倍，采集结果在地区之间存在明显的数量差异。

从设备形态来看，X地区包括软件2,020台、硬件367台，Y地区包括软件220台、硬件102台，两地均为软件多于硬件。软件在X地区设备中占84.63%，在Y地区设备中占68.32%，Y地区设备的硬件占比相对较高。从厂商数量来看，X地区涉及366家厂商，Y地区涉及89家，X地区厂商数量约为Y地区的4.11倍。总体来看，本批次采集结果以X地区设备和软件形态为主，Y地区设备中硬件所占比例更高；这些特征仅反映本次采集样本的覆盖情况。

## 3.2 可视化界面

为了降低网络防御设备知识库的使用门槛，我们构建了交互式可视化界面，支持用户按照所属地区、设备类型等维度概览、筛选和对比网络防御设备信息。

该模块包含设备关系探索页面和设备类型统计页面。

- **设备关系探索页面**
  支持用户查看X地区和Y地区地区的网络防御设备厂商数量，以及厂商与设备之间的关联关系。
  ![设备关系探索页面1](./doc/image.png)

- **设备类型统计页面**
  支持用户按照设备类型、所属地区和设备形态等维度筛选设备，查看设备类型的统计结果及设备详细属性。
  ![设备类型统计页面1](./doc/image-3.png)

# 4. 项目介绍

## 4.1 代码结构

| 目录                                               | 职责                           |
| ------------------------------------------------ | ---------------------------- |
| backend/app/crawler/site_capture/                | 网站可访问性、一层链接采集和 URL 词频分析      |
| backend/app/crawler/site_information_extraction/ | 候选 URL 筛选、设备提取、CVE 产品核验及分类   |
| backend/app/knowledge_base/                      | RDF 建库、证据复制及本地只读查询           |
| backend/app/integrations/llm/                    | 模型客户端；密钥由本地环境提供              |
| backend/app/shared/                              | 路径、通用规则、证据、标识及存储             |
| backend/tools/                                   | 显式执行的资料维护和网站发现工具             |
| frontend/                                        | Vue3、Vite、SCSS、AntV 工作台及前端测试 |
| examples/demo/                                   | 虚构词表、网站配置样例及两台演示设备           |
| tests/                                           | 使用合成样例的 Python unittest 测试   |

## 4.2 环境配置

以下命令在仓库根目录的 Windows PowerShell 中执行。使用 Python 3.12；前端需要 Node.js 20.19 及以上的 20.x，或 Node.js 22.12 及以上版本，并安装 npm。

```powershell
python -m venv .venv
. .\.venv\Scripts\Activate.ps1
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd --prefix frontend ci --ignore-scripts
npm.cmd --prefix frontend run build
```

每次运行代码前激活环境，Python 显式使用项目解释器。若 PowerShell 禁止激活脚本，可通过下面的命令进入已激活的 CMD，再执行安装、构建或 Python 命令，无须修改系统执行策略：

```powershell
cmd.exe /d /k "call .venv\Scripts\activate.bat"
```

离线演示不需要模型密钥。实际模型调用使用本地环境变量 DEEPSEEK_API_KEY；公开 llm.yaml 只包含配置，不包含密钥。真实采集前须自行准备网站输入及适用词表。示例域名 example.invalid 不用于真实采集。

## 4.3 离线建库与启动

演示仅使用 examples/demo/classified/ 的虚构设备和来源正文，不访问厂商网站、不调用模型、不查询 CVE。分类建议保持待审核，不伪造审核人或审核时间。

```powershell
. .\.venv\Scripts\Activate.ps1
.\.venv\Scripts\python.exe -m backend.app.knowledge_base.run_pipeline --input-dir examples/demo/classified --output-dir backend/app/knowledge_base/results/graph_batches/demo
.\start_knowledge_workbench.cmd --check
.\start_knowledge_workbench.cmd
```

浏览器访问 http://127.0.0.1:8766 。输出目录必须为空；示例已构建时可以直接启动，重建则另选新的输出目录并通过 --output-dir 指定。默认读取本地生成的 demo 图谱，仓库不附带预生成图谱。根入口自动激活 .venv，服务仅绑定本机并提供只读 API 和前端页面。

```powershell
.\start_knowledge_workbench.cmd --output-dir 'backend/app/knowledge_base/results/graph_batches/my_demo' --port 9000
```

上述自定义路径须指向实际生成的完整批次。端口优先级为显式参数、KB_API_PORT 环境变量、8766。修改前端时保持后端运行，另开终端激活环境后执行 npm.cmd --prefix frontend run dev，访问 http://127.0.0.1:5173 。自定义后端端口时，两个终端须设置相同的 KB_API_PORT。

## 4.4 数据流程与验证

网站输入 → 可访问性与一层链接 → 候选 URL → 设备属性和来源证据 → 官方 CVE 产品字段核验 → 依据输入词表分类 → RDF 建库 → 只读工作台。模块详细参数见各目录 README 和入口 --help。

默认词表为 examples/demo/taxonomy.md，6 个一级类和 26 个二级类只是解析接口的虚构样例。正式分类前需将该本地文件替换为自行准备的适用词表，不得把演示类别解释为研究结论。CVE 产品名称匹配不表示具体设备版本已确认受影响。

```powershell
. .\.venv\Scripts\Activate.ps1
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
```

启动集成测试需要先完成上述演示建库和前端构建。历史静态页面 frontend/src/views/main_interface.html 仅使用虚构数据，是独立演示，不是当前 Vue 应用入口。

## 4.5 分支发布边界

public-branch 从无父提交的独立历史开始；原本地分支仍可能含私有历史。发布时只显式推送 public-branch，不使用 --all、--mirror 或批量推送标签，不将私有分支合并到本分支。
