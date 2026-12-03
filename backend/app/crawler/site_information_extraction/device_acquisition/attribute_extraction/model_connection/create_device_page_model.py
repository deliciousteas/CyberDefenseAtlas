"""使用项目已有的 DeepSeek 配置和密钥读取接口创建模型。"""
from pathlib import Path

from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.deepseek import DeepSeekProvider


from backend.app.shared.project_rules import REPOSITORY_ROOT

APP_DIR = REPOSITORY_ROOT / "backend" / "app"
KEY_PATH = APP_DIR / 'config' / 'llm_config' / 'deepseek.key'


def create_device_page_model(model_name_override=None):
    """运行时读取项目模型配置和密钥文件。"""
    from backend.app.integrations.llm.deepseek_client import load_config, resolve_api_key, validate_key

    config = load_config()
    key, _source, errors = resolve_api_key(config)
    if not key or validate_key(key):
        raise ValueError('DeepSeek API key is missing or invalid; configure DEEPSEEK_API_KEY or the project key file')
    model_name = (model_name_override or config.get('model') or '').removeprefix('deepseek:')
    base_url = (config.get('base_url') or '').rstrip('/')
    if not model_name or not base_url:
        raise ValueError('项目模型配置缺少 model 或 base_url')
    provider = DeepSeekProvider(api_key=key, base_url=base_url)
    return OpenAIChatModel(model_name, provider=provider)
