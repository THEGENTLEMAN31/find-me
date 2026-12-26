# Polices — Find-me

Trois familles libres sont auto-hébergées dans `frontend/src/assets/fonts/` (sous-ensembles
latin et latin-ext en WOFF2, téléchargés depuis Google Fonts puis servis localement par
`findme/webui/assets/`). **Aucun appel réseau n'est fait à l'exécution** ; la CSP
`font-src 'self'` interdit toute police distante.

| Famille | Rôle | Graisses / styles | Source | Licence |
|---|---|---|---|---|
| Bricolage Grotesque | titres, chiffres forts | 400–800, normal | [Google Fonts](https://fonts.google.com/specimen/Bricolage+Grotesque) · [dépôt](https://github.com/ateliertriay/bricolage) | SIL OFL 1.1 |
| Instrument Sans | corps de texte | 400–700, normal + italique | [Google Fonts](https://fonts.google.com/specimen/Instrument+Sans) · [dépôt](https://github.com/Instrument/instrument-sans) | SIL OFL 1.1 |
| IBM Plex Mono | métadonnées, scores, timestamps | 400 et 500, normal | [Google Fonts](https://fonts.google.com/specimen/IBM+Plex+Mono) · [dépôt](https://github.com/IBM/plex) | SIL OFL 1.1 |

Les textes complets des licences sont versionnés à côté des fichiers :
`frontend/src/assets/fonts/licenses/OFL-BricolageGrotesque.txt`,
`OFL-InstrumentSans.txt`, `OFL-IBMPlexMono.txt`.

Les fichiers WOFF2 sont produits par Vite avec un nom haché dans
`findme/webui/assets/` et référencés par `@font-face` avec `font-display: swap` et
`unicode-range` (latin / latin-ext). Le navigateur retombe sur `ui-sans-serif` /
`ui-monospace` si une police n'est pas chargée.
