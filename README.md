# T4 Science

Application locale pour analyser des données de recherche et produire des figures au format des conférences (SIGMETRICS, ACM, OSDI, Nature). On décrit la figure voulue, Claude Code écrit le script, l'application l'exécute et contrôle le résultat.

## Installer

Il faut Linux, [uv](https://docs.astral.sh/uv/), Node.js 22 ou plus récent, `bubblewrap` et Claude Code déjà connecté.

```bash
uv sync
cd web && npm install && npm run build && cd ..
```

## Lancer

```bash
uv run t4 exemples/donnees-test
```

Ce dossier contient des données fictives ; `exemples/GUIDE.md` propose des demandes et donne les résultats attendus. Remplace-le par ton propre dossier quand tu le souhaites.

Sans chemin, l'application propose de choisir un dossier. Elle s'ouvre dans le navigateur à l'adresse http://127.0.0.1:4747.

## L'explication sous la figure

Chaque figure est suivie d'un texte qui décrit les axes, les données, les transformations avec leurs formules, et ce que la figure montre. Les nombres cités sont ceux que le script enregistre avec `t4.resultat("mediane", valeur, "ms", groupe="A")`. L'explication est attachée à la version du script ; l'application signale quand le code a changé depuis.

## Le style à la souris

Un clic sur une courbe, un axe, un texte ou la légende ouvre ses réglages dans l'onglet « Style ». On y change les couleurs, les traits, les marqueurs, la grille, le cadre, la police et les proportions. Les textes et la légende se déplacent en les faisant glisser. Les données et le script ne changent pas : les retouches sont écrites dans `style.json`, à côté du script, et appliquées après lui. Elles restent quand l'agent modifie le script.

## Ce qui est écrit sur le disque

L'application crée un dossier `t4-figures` dans le dossier de données et n'écrit nulle part ailleurs dans le projet. Chaque figure y a son dossier, avec `figure.py`, `style.json`, les versions précédentes, les explications et les exports dans `out/`.

Un script se relance sans l'application :

```bash
PYTHONPATH=t4-figures/kit python t4-figures/ma-figure/figure.py
```

## Développer

```bash
uv run pytest
uv run mypy
uv run ruff check src tests
```

Le cahier des charges est dans `docs/cahier-des-charges.md`.
