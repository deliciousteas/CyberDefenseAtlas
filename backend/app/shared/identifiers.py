"""Stable identifiers shared by taxonomy records and RDF construction."""
import hashlib


def stable_id(prefix, value):
    return prefix+hashlib.sha256(value.encode('utf-8')).hexdigest()[:20]
