# Backend

后端按网站采集、设备信息处理和知识库职责组织。
业务流程为：网站采集 → 设备页面筛选 → 基本属性与防御属性采集 → 设备分类与能力证据 → RDF 建库与查询。

```text
backend/
├── app/
│   ├── config/                  # 配置、词表和参考资料
│   ├── crawler/
│   │   ├── site_capture/
│   │   ├── site_information_extraction/
│   │   │   ├── url_classification/
│   │   │   ├── device_acquisition/
│   │   │   └── device_taxonomy_construction/
│   │   └── shared/              # 共用爬虫策略
│   ├── knowledge_base/          # 本体构建与本地查询
│   ├── integrations/llm/        # 模型客户端
│   └── shared/                  # 路径、规则、标识、记录、证据和存储
└── tools/                       # 独立资料维护工具
```

入口和输出位置分别见[采集流程](app/crawler/README.md)、[知识库](app/knowledge_base/README.md)和[工具说明](tools/README.md)。运行前激活根目录 `.venv`；工作台使用根目录 `start_knowledge_workbench.cmd`，先加 `--check` 可验证配置。
