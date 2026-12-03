"""Prefer a new capture result, falling back to the archived source."""
from pathlib import Path
HERE=Path(__file__).resolve().parents[2]

def default_capture_input():
    latest=HERE/'results/site_links/latest_capture/accessible_site_links_and_url_word_counts.json'
    return latest if latest.is_file() else HERE/'results/site_links/historical_capture/accessible_site_links_and_url_word_counts.json'
