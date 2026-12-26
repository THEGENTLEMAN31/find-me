"""Indice de confiance doux d'une recherche (aucun rejet de résultat)."""
from __future__ import annotations

from .config import LOW_CONFIDENCE_SCORE


def assess_confidence(results: list[dict],
                      threshold: float = LOW_CONFIDENCE_SCORE) -> dict:
    """Classe une recherche en ``normal`` / ``low`` / ``none``.

    Le score retenu est le meilleur score de similarité parmi les résultats
    renvoyés (indépendamment du tri demandé). Il est arrondi à 3 décimales,
    comme dans l'interface, avant la comparaison au seuil : un score affiché
    égal au repère n'est jamais classé ``low``. Sous ``threshold``, l'interface
    affiche un avertissement « correspondance ténue » sans masquer le top-k.
    """
    scores = [float(r.get("score", 0.0)) for r in results
              if r.get("score") is not None]
    if not scores:
        return {"level": "none", "top_score": None,
                "threshold": float(threshold)}
    top = round(max(scores), 3)
    return {
        "level": "low" if top < threshold else "normal",
        "top_score": top,
        "threshold": float(threshold),
    }


__all__ = ["assess_confidence"]
