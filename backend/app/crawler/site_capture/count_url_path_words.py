"""兼容导入；采集汇总和离线分析使用同一词频实现。"""
from backend.app.crawler.site_capture.result_processing.url_word_analysis.url_parsing.parse_url_path import tokenize_url_path
from backend.app.crawler.site_capture.result_processing.url_word_analysis.frequency_count.count_url_words import count_url_words
