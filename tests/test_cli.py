from findme.cli import format_search_text


def test_search_text_warns_on_low_confidence():
    results = [{
        "score": 0.1192, "label": "scene", "media_path": "videos/a.mp4",
        "t_start": 4.0, "t_end": 8.0,
    }]
    low = format_search_text(
        "une scène absente", results, 87.4,
        {"level": "low", "top_score": 0.119, "threshold": 0.125})
    assert low.startswith("1 résultats en 87 ms pour « une scène absente »")
    assert "Correspondance ténue" in low
    assert "0.119" in low and "0.125" in low
    assert " 1. 0.119  scene" in low

    normal = format_search_text(
        "une scène présente", results, 42.0,
        {"level": "normal", "top_score": 0.2, "threshold": 0.125})
    assert "Correspondance ténue" not in normal
