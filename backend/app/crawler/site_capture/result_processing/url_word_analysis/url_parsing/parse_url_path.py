"""Only path words count; blacklist matches whole tokens globally."""
import json
import re
import unicodedata
from pathlib import Path
from urllib.parse import unquote, urlsplit

BLACKLIST_PATH = Path(__file__).with_name('url_token_blacklist.json')

def load_blacklist(path=BLACKLIST_PATH):
    payload = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    categories = payload['categories']
    if not isinstance(categories, dict) or not all(isinstance(values,list) and all(isinstance(word,str) for word in values) for values in categories.values()):
        raise ValueError('Blacklist categories must contain lists of words')
    return {unicodedata.normalize('NFKC',word).casefold() for values in categories.values() for word in values}

BLACKLIST = frozenset(load_blacklist())

def raw_path_tokens(url):
    if not isinstance(url,str):return []
    try:
        parts=urlsplit(url)
        if parts.scheme.casefold() not in ('http','https') or not parts.hostname:return []
        path=unicodedata.normalize('NFKC',unquote(parts.path)).casefold()
        return [word for word in re.findall(r'[^\W_]+',path,flags=re.UNICODE) if not word.isdecimal()]
    except ValueError:
        return []

def tokenize_url_path(url, blacklist=None):
    blocked=BLACKLIST if blacklist is None else blacklist
    return [word for word in raw_path_tokens(url) if word not in blocked]
