"""Read current site cards while retaining the metadata needed by legacy probes."""
import yaml
from backend.app.crawler.shared.web_access.normalize_urls import normalize_url

from backend.app.crawler.site_capture.site_input.load_site_entries import load_sites

def load_site_cards(path):
    entries,_invalid=load_sites(path)
    payload=yaml.safe_load(path.read_text(encoding='utf-8-sig'))
    original={}
    for card in payload['sites']:
        if isinstance(card,dict) and isinstance(card.get('url'),str):
            url=normalize_url(card['url'])
            if url:original.setdefault(url,card)
    cards=[]
    for entry in entries:
        card={**original[entry['url']],**entry}
        card.setdefault('site_type',None)
        card.setdefault('region',None)
        cards.append(card)
    return cards
