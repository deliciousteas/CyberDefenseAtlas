"""Only explicit response or document declarations are language evidence."""
from html.parser import HTMLParser
import re

class HtmlLanguageParser(HTMLParser):
    language=None
    def handle_starttag(self,tag,attrs):
        if tag.casefold()=='html':
            self.language=dict(attrs).get('lang') or dict(attrs).get('xml:lang')

def language_code(value):
    if not value:return None
    first=value.split(',',1)[0].strip().replace('_','-').casefold()
    return first.split('-',1)[0] if re.fullmatch(r'[a-z]{2,3}(?:-[a-z0-9]{2,8})*',first) else None

def detect_language(html, content_language=None):
    header=language_code(content_language)
    if header:return header,'Content-Language: '+content_language
    parser=HtmlLanguageParser()
    parser.feed(html)
    declared=language_code(parser.language)
    if declared:return declared,'html lang: '+parser.language
    return 'unknown','No explicit language declaration'
