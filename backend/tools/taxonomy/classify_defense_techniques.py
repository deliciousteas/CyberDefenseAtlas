"""把防御技术按用户给的二级分类归入子类。

输入：data/d3fend/detail.json
输出：data/d3fend/detail.json（追加 subcat 字段）
不确定的记为「不确定」，供人工复核。
"""
from pathlib import Path as _BootstrapPath
import sys as _bootstrap_sys
_bootstrap_root = next(parent for parent in _BootstrapPath(__file__).resolve().parents if (parent/'backend/app/shared/project_paths.py').is_file() and (parent/'frontend/package.json').is_file())
if str(_bootstrap_root) not in _bootstrap_sys.path:
    _bootstrap_sys.path.insert(0, str(_bootstrap_root))
from backend.app.shared.project_paths import REPOSITORY_ROOT


import hashlib
import json
import sys
import time
from pathlib import Path

from backend.app.shared.project_paths import APP_DIRECTORY, CONFIG_DIRECTORY
from backend.app.integrations.llm.deepseek_client import DeepSeekClient, DeepSeekError
ROOT = APP_DIRECTORY

SRC = CONFIG_DIRECTORY / "network_devices_taxonomy" / "d3fend" / "detail.json"
CACHE = CONFIG_DIRECTORY / "network_devices_taxonomy" / "d3fend" / "subcat_cache.json"

def load_subcategories(path):
    """Read a user-supplied mapping; no research taxonomy is embedded."""
    value = json.loads(Path(path).read_text(encoding='utf-8'))
    if not isinstance(value, dict) or not value:
        raise ValueError('Mapping must be a non-empty object')
    for key, children in value.items():
        if (not isinstance(key, str) or not key.strip() or not isinstance(children, list)
                or not children or any(not isinstance(child, str) or not child.strip() for child in children)):
            raise ValueError('Mapping values must be non-empty lists of category names')
    return value

SYSTEM = (
    "你是网络安全防御技术分类专家。把每项技术归入给定的二级分类之一。"
    "依据技术的名称与定义判断它最贴合的类别。若某项无法明确归入任何一类，"
    "则标记为「不确定」，不要强行归类。只输出 JSON，不要解释。"
)


def mapping_cache_path(subcategories):
    """Different input mappings must never reuse each other's classifications."""
    encoded = json.dumps(subcategories, ensure_ascii=True, sort_keys=True).encode('utf-8')
    fingerprint = hashlib.sha256(encoded).hexdigest()
    return CACHE.with_name(f'{CACHE.stem}-{fingerprint}{CACHE.suffix}')


def main(subcategories):
    data = json.loads(SRC.read_text(encoding="utf-8"))
    cache_path = mapping_cache_path(subcategories)
    cache = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}
    client = DeepSeekClient()

    defensive = [r for r in data["techniques"] if r["tactic"]]
    for tac, opts in subcategories.items():
        todo = [r for r in defensive if r["tactic"] == tac and r["id"] not in cache]
        if not todo:
            continue
        print(f"{tac} 待分类: {len(todo)}")
        for i in range(0, len(todo), 15):
            batch = todo[i:i + 15]
            payload = [
                {"id": r["id"], "name_zh": r.get("name_zh") or r["name"],
                 "en": r["name"], "definition_zh": (r.get("definition_zh") or "")[:240]}
                for r in batch
            ]
            prompt = (
                "把下面这些防御技术归入下列二级分类之一：\n"
                + "、".join(opts)
                + "\n只能输出这些类别或「不确定」。\n"
                + json.dumps(payload, ensure_ascii=False)
                + "\n请返回 JSON 对象：{\"items\":[{\"id\":..., \"subcat\":...}]}"
            )
            try:
                rows = ask_json(client, prompt)
            except DeepSeekError as exc:
                print(f"  批次失败: {exc}")
                break
            for r in rows:
                if r.get("id"):
                    cache[r["id"]] = r.get("subcat") or "不确定"
            cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"  {min(i + 15, len(todo))}/{len(todo)}")
            time.sleep(0.3)

    for r in data["techniques"]:
        r["subcat"] = cache.get(r["id"], "") if r["tactic"] else ""

    SRC.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    from collections import Counter
    dist = Counter(r.get("subcat") for r in defensive)
    print("\n分类分布:")
    for k, v in dist.most_common():
        print(f"  {k or '(空)':12s} {v}")
    unc = [r for r in defensive if r.get("subcat") in ("不确定", "")]
    print("\n不确定条数:", len(unc))
    for r in unc:
        print(f"  {r['id']}  {r.get('name_zh')}  [{r['tactic']}]")


def ask_json(client, prompt):
    resp = client.ask(prompt, json_mode=True)
    text = resp if isinstance(resp, str) else json.dumps(resp, ensure_ascii=False)
    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        s, e = text.find("["), text.rfind("]")
        obj = json.loads(text[s:e + 1]) if s >= 0 else {}
    if isinstance(obj, dict):
        return obj.get("items") or obj.get("result") or []
    return obj


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mapping', type=Path, required=True, help='Local JSON mapping; not included in this distribution')
    arguments = parser.parse_args()
    main(load_subcategories(arguments.mapping))
