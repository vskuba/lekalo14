"""Every sign kind in patterns.json has its parts and its role in export."""
import json
from pathlib import Path

from lekalo14_analyzer.steps import export


def test_every_sign_kind_has_parts_and_role():
    data = json.loads((Path(__file__).resolve().parents[1] / 'patterns.json').read_text(encoding='utf-8'))
    kinds = {entry['kind'] for entries in data['signs'].values() for entry in entries}
    assert kinds
    for kind in sorted(kinds):
        assert kind in export.PARTS, kind
        assert kind in export.ROLE, kind


def test_the_name_of_a_module_is_its_last_part_also_under_a_folder_with_a_dash():
    """A dash in the name of a folder does not bring the whole path into the name."""
    assert export.head('shop.trees.class_signs') == 'Class signs'
    assert export.head('shop-tools.trees.class_signs') == 'Class signs'
