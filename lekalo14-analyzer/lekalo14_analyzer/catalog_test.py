"""Criteria of the abstract factory words, not a sign test."""
import json
from pathlib import Path


def test_abstract_factory_words_live_in_php_and_cs_only(tmp_path):
    """No true find in Java, so Java has no abstract_factory words; PHP and C# keep them."""
    data = json.loads((Path(__file__).resolve().parents[0] / 'patterns.json').read_text(encoding='utf-8'))
    kinds = {lang: {entry['kind'] for entry in entries} for lang, entries in data['signs'].items()}
    assert 'abstract_factory' not in kinds['java']
    assert 'abstract_factory' in kinds['php']
    assert 'abstract_factory' in kinds['cs']
