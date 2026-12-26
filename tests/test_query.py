"""Tests de l'expansion locale FR → EN et de l'embedding de requête."""
import numpy as np

from findme.query import embed_query, expand_query, normalize_text
from tests.conftest import FakeEmbedder

from findme import query as query_mod


def test_expand_query_identity_and_accents():
    assert expand_query("") == []
    assert expand_query("  ") == []
    # texte déjà anglais / inconnu : pas de variante
    assert expand_query("red bicycle") == ["red bicycle"]
    # pliage des accents et élision
    assert expand_query("une bicyclette blanche")[1] == "white bicycle"
    assert expand_query("l'étoile de mer")[1] == "starfish"
    assert expand_query("un chat tigré dessous")[1] == "tabby cat underneath"


def test_expand_query_phrases_and_adjectives():
    assert expand_query("un feu de camp sur la neige au coucher du soleil")[1] == \
        "campfire on snow sunset"
    assert expand_query("des enfants qui dansent en costume traditionnel sur scène")[1] == \
        "children dancing in traditional costume on stage"
    assert expand_query("un marché aux fleurs")[1] == "flower market"
    assert expand_query("un passage piéton")[1] == "pedestrian crossing"


def test_expand_query_english_articles_untouched():
    # les articles anglais ne doivent pas être traduits comme du français
    assert expand_query("the red dress") == ["the red dress"]
    assert expand_query("a black dog on the bench") == ["a black dog on the bench"]
    assert expand_query("the red bicycle") == ["the red bicycle"]


def test_expand_query_returns_original_spacing():
    out = expand_query("  un   chien   noir  ")
    assert out[0] == "un chien noir"
    assert out[1] == "black dog"


def test_normalize_text():
    assert normalize_text("  L'Été à Noël ! ") == "l'été à noël"
    assert normalize_text("") == ""


def test_embed_query_mixing_and_disable(monkeypatch):
    emb = FakeEmbedder()
    # avec expansion : moyenne pondérée normalisée de deux vecteurs
    captured = []

    def fake_embed(texts):
        captured.append(list(texts))
        vecs = []
        for t in texts:
            vecs.append(np.array([1.0, 0.0, 0.0, 0.0], np.float32)
                        if "chien" in t else np.array([0.0, 1.0, 0.0, 0.0], np.float32))
        return np.stack(vecs)

    monkeypatch.setattr(emb, "embed_text", fake_embed)
    vec, expansions = embed_query(emb, "un chien", expansion=True, expansion_weight=0.7)
    assert len(expansions) == 2 and captured[-1] == expansions
    norm = float(np.hypot(0.3, 0.7))
    assert abs(vec[0] - 0.3 / norm) < 1e-5
    assert abs(vec[1] - 0.7 / norm) < 1e-5
    assert abs(float(np.linalg.norm(vec)) - 1.0) < 1e-5
    # désactivée : un seul appel, vecteur unitaire
    vec2, expansions2 = embed_query(emb, "un chien", expansion=False)
    assert expansions2 == ["un chien"] and len(captured[-1]) == 1
    assert np.allclose(vec2, [1, 0, 0, 0])
    # sans expansion, un seul vecteur est renvoyé
    assert len(expansions2) == 1
