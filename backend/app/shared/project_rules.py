"""公开发行版的通用运行约束，不读取私有规则文档。"""
import hashlib
from backend.app.shared.project_paths import REPOSITORY_ROOT

PUBLIC_RULES = """Public distribution rules:
Use only supplied source evidence. Preserve exact quotes and source URLs.
Do not invent product specifications, versions, vulnerabilities or citations.
Model suggestions remain pending review; do not invent reviewers or review dates.
Use only the taxonomy supplied with the current input. Demonstration data is fictional.
Never include credentials in prompts, output files or logs.
"""


def load_project_rules(root=REPOSITORY_ROOT):
    """Keep the caller interface; root is unused and no external files are read."""
    return PUBLIC_RULES, {'public_rules': hashlib.sha256(PUBLIC_RULES.encode('utf-8')).hexdigest()}
