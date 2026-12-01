import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tags_store import LEGACY_GUILD, TagError, TagStore, paginate  # noqa: E402

G1, G2 = 111, 222
ALICE, BOB = 1, 2


@pytest.fixture()
def store():
    return TagStore(":memory:")


def test_tags_isoles_par_serveur(store):
    store.add(G1, "regles", "Soyez sympas", ALICE)
    assert store.get(G1, "regles")["content"] == "Soyez sympas"
    assert store.get(G2, "regles") is None
    assert store.list_titles(G2) == []


def test_titre_insensible_a_la_casse(store):
    store.add(G1, "Regles", "x", ALICE)
    assert store.get(G1, "regles") is not None
    with pytest.raises(TagError):
        store.add(G1, "REGLES", "y", BOB)


def test_permissions(store):
    store.add(G1, "faq", "contenu", ALICE)
    assert store.can_modify(G1, "faq", ALICE, is_moderator=False)
    assert not store.can_modify(G1, "faq", BOB, is_moderator=False)
    assert store.can_modify(G1, "faq", BOB, is_moderator=True)


def test_rename_refuse_d_ecraser(store):
    store.add(G1, "a", "1", ALICE)
    store.add(G1, "b", "2", ALICE)
    with pytest.raises(TagError):
        store.rename(G1, "a", "b")
    store.rename(G1, "a", "c")
    assert store.get(G1, "c")["content"] == "1"
    assert store.get(G1, "a") is None


def test_contenu_et_titre_valides(store):
    with pytest.raises(TagError):
        store.add(G1, "  ", "x", ALICE)
    with pytest.raises(TagError):
        store.add(G1, "t", "x" * 2001, ALICE)
    with pytest.raises(TagError):
        store.add(G1, "t", "   ", ALICE)


def test_import_json_herite(tmp_path, store):
    legacy = tmp_path / "tags.json"
    legacy.write_text(json.dumps({"ancien": "contenu historique", "": "ignoré"}), encoding="utf-8")
    assert store.import_legacy_json(str(legacy)) == 1
    assert not legacy.exists() and (tmp_path / "tags.json.imported").exists()
    assert store.get(G1, "ancien")["guild_id"] == LEGACY_GUILD
    assert store.get(G2, "ancien") is not None
    assert not store.can_modify(G1, "ancien", ALICE, is_moderator=False)
    store.edit(G1, "ancien", "version locale", ALICE)
    assert store.get(G1, "ancien")["content"] == "version locale"
    assert store.get(G2, "ancien")["content"] == "contenu historique"
    with pytest.raises(TagError):
        store.remove(G2, "ancien")
    assert store.import_legacy_json(str(legacy)) == 0


def test_paginate():
    lines = [f"• tag{i:04d}" for i in range(1000)]
    pages = paginate(lines, limit=4000)
    assert len(pages) > 1
    assert all(len(p) <= 4000 for p in pages)
    assert sum(p.count("\n") + 1 for p in pages) == 1000
