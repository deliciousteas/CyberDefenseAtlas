"""Count occurrences and document counts using one shared tokenizer."""
from collections import Counter
from backend.app.crawler.site_capture.result_processing.url_word_analysis.url_parsing import parse_url_path as parse

def analyze_url_words(urls):
    unique=sorted(set(urls))
    occurrences,url_counts,removed,raw=Counter(),Counter(),Counter(),Counter()
    for url in unique:
        words=parse.raw_path_tokens(url)
        raw.update(words)
        filtered=[word for word in words if word not in parse.BLACKLIST]
        removed.update(word for word in words if word in parse.BLACKLIST)
        occurrences.update(filtered)
        url_counts.update(set(filtered))
    rows=[{'word':word,'occurrences':count,'url_count':url_counts[word]} for word,count in sorted(occurrences.items(),key=lambda item:(-item[1],item[0]))]
    report={'unique_urls':len(unique),'raw_distinct_words':len(raw),'retained_distinct_words':len(occurrences),'raw_occurrences':sum(raw.values()),'retained_occurrences':sum(occurrences.values()),'filtered_occurrences':sum(removed.values()),'filtered_words':[{'word':word,'occurrences':count} for word,count in sorted(removed.items(),key=lambda item:(-item[1],item[0]))]}
    return rows,report

def count_url_words(urls):
    return analyze_url_words(urls)[0]
