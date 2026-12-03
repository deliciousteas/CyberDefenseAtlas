"""DeepSeek API 调用封装（独立文件，可单独测试）。

用法:
    python deepseek_client.py --check              # 检查配置与密钥，不发请求
    python deepseek_client.py --ping               # 发一次最小请求，验证连通
    python deepseek_client.py --prompt "你好"      # 自由提问

配置来源: config/llm.yaml
密钥来源（按优先级，脚本不硬编码任何密钥）:
    1. 环境变量 DEEPSEEK_API_KEY
    2. 本地文件 config/deepseek.key（已在 .gitignore 中）
"""
from pathlib import Path as _BootstrapPath
import sys as _bootstrap_sys
_bootstrap_root = next(parent for parent in _BootstrapPath(__file__).resolve().parents if (parent/'backend/app/shared/project_paths.py').is_file() and (parent/'frontend/package.json').is_file())
if str(_bootstrap_root) not in _bootstrap_sys.path:
    _bootstrap_sys.path.insert(0, str(_bootstrap_root))
from backend.app.shared.project_paths import REPOSITORY_ROOT


import argparse
import json
import os
import sys
from pathlib import Path

import requests
import yaml

CONFIG_DIR = Path(__file__).resolve().parents[2] / "config" / "llm_config"
CONFIG_FILE = CONFIG_DIR / "llm.yaml"

DEFAULTS = {
    "provider": "deepseek",
    "base_url": "https://api.deepseek.com",
    "model": "deepseek-chat",
    "api_key_env": "DEEPSEEK_API_KEY",
    "api_key_file": "config/deepseek.key",
    "temperature": 0,
    "max_tokens": 8192,
    "timeout": 180,
}


def load_config():
    config = dict(DEFAULTS)
    if CONFIG_FILE.exists():
        loaded = yaml.safe_load(CONFIG_FILE.read_text(encoding="utf-8")) or {}
        config.update(loaded)
    return config


def resolve_api_key(config):
    """返回 (密钥, 来源说明, 警告)。找不到密钥时密钥为 None。"""
    env_name = config["api_key_env"]
    key = (os.environ.get(env_name) or "").strip()
    if key:
        return key, f"环境变量 {env_name}", validate_key(key)

    key_path = Path(config["api_key_file"])
    # ??????? config/deepseek.key?
    path = CONFIG_DIR / key_path.name if key_path.as_posix() == "config/deepseek.key" else CONFIG_DIR / key_path
    if path.exists():
        key = read_key_file(path)
        if key:
            return key, f"文件 {config['api_key_file']}", validate_key(key)
    return None, None, None


def read_key_file(path):
    """读密钥文件。

    中文 Windows 上 Set-Content 默认按 GBK 或带 BOM 写入，
    直接按 UTF-8 读会抛 UnicodeDecodeError，故逐个编码尝试。
    同时兼容把密钥写成 `DEEPSEEK_API_KEY=sk-xxx` 或带引号的形式。
    """
    raw = path.read_bytes()
    text = None
    for encoding in ("utf-8-sig", "utf-16", "utf-16-le", "gbk", "latin-1"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        return ""

    text = text.strip().strip("\ufeff").strip()
    # 允许写成 KEY=VALUE 或带引号
    if "=" in text and text.split("=", 1)[0].strip().upper().endswith("KEY"):
        text = text.split("=", 1)[1].strip()
    return text.strip().strip('"').strip("'").strip()


def validate_key(key):
    """返回警告文本；正常时返回 None。用于尽早发现占位符之类的错误值。"""
    if not key.isascii():
        bad = "".join(ch for ch in key if not ch.isascii())
        return (
            f"密钥含非 ASCII 字符（{bad!r}），像是中文占位符而不是真实密钥。"
            "请到 platform.deepseek.com 生成真实密钥"
        )
    if len(key) < 20:
        return f"密钥只有 {len(key)} 个字符，长度明显不足，像是占位符"
    return None


class DeepSeekError(RuntimeError):
    pass


class DeepSeekClient:
    """DeepSeek 的 OpenAI 兼容接口封装。"""

    def __init__(self, config=None, api_key=None):
        self.config = config or load_config()
        if api_key:
            self.api_key, self.key_source = api_key, "显式传入"
            self.key_warning = validate_key(api_key)
        else:
            self.api_key, self.key_source, self.key_warning = resolve_api_key(self.config)
        if not self.api_key:
            raise DeepSeekError(
                f"未找到 DeepSeek 密钥。请设置环境变量 {self.config['api_key_env']}，"
                f"或把密钥写入 {self.config['api_key_file']}"
            )

    @property
    def endpoint(self):
        return self.config["base_url"].rstrip("/") + "/chat/completions"

    def chat(self, messages, json_mode=False, **overrides):
        """messages 为 [{"role": "user", "content": "..."}] 形式。"""
        from backend.app.shared.project_rules import load_project_rules
        rules, _ = load_project_rules()
        messages = list(messages)
        if not any(message.get('role') == 'system' and rules in message.get('content', '')
                   for message in messages):
            messages.insert(0, {'role': 'system', 'content': rules})
        payload = {
            "model": overrides.get("model", self.config["model"]),
            "messages": messages,
            "temperature": overrides.get("temperature", self.config["temperature"]),
            "max_tokens": overrides.get("max_tokens", self.config["max_tokens"]),
            "stream": False,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        try:
            response = requests.post(
                self.endpoint,
                headers={
                    "content-type": "application/json",
                    "authorization": f"Bearer {self.api_key}",
                },
                json=payload,
                timeout=self.config["timeout"],
            )
        except requests.RequestException as exc:
            raise DeepSeekError(f"网络请求失败：{type(exc).__name__}: {exc}") from exc

        if response.status_code != 200:
            detail = response.text[:300]
            raise DeepSeekError(f"HTTP {response.status_code}：{detail}")

        try:
            return response.json()["choices"][0]["message"]["content"]
        except (KeyError, IndexError, ValueError) as exc:
            raise DeepSeekError(f"响应格式异常：{response.text[:300]}") from exc

    def ask(self, prompt, json_mode=False):
        return self.chat([{"role": "user", "content": prompt}], json_mode=json_mode)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="只检查配置与密钥")
    parser.add_argument("--ping", action="store_true", help="发一次最小请求验证连通")
    parser.add_argument("--prompt", help="自由提问")
    args = parser.parse_args()

    config = load_config()
    print("=== 配置 ===")
    print(f"  endpoint : {config['base_url'].rstrip('/')}/chat/completions")
    print(f"  model    : {config['model']}")
    print(f"  temperature: {config['temperature']}")

    key, source, warning = resolve_api_key(config)
    if not key:
        print(f"  密钥     : 未找到（环境变量 {config['api_key_env']} / 文件 {config['api_key_file']}）")
        return 1
    print(f"  密钥     : 已找到，来自{source}，长度 {len(key)}")

    if warning:
        print(f"\n  ✗ 密钥无效：{warning}")
        print("    修好后重跑本命令。")
        return 1

    if args.check:
        return 0

    try:
        client = DeepSeekClient(config, api_key=key)
    except DeepSeekError as exc:
        print(f"初始化失败：{exc}")
        return 1

    if args.ping:
        print("\n=== 连通性测试 ===")
        try:
            reply = client.ask("只回复两个字：正常", json_mode=False)
            print(f"  模型回复：{reply.strip()[:100]}")
            print("  连通正常")
        except DeepSeekError as exc:
            print(f"  失败：{exc}")
            return 1
        return 0

    if args.prompt:
        try:
            print(client.ask(args.prompt))
        except DeepSeekError as exc:
            print(f"失败：{exc}")
            return 1
        return 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
