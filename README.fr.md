# T4 Science

[English](README.md)

T4 Science est une application locale qui analyse des données de recherche et produit des figures au format exact d'une conférence ou d'une revue (SIGMETRICS, ACM, OSDI, Nature). On décrit la figure voulue, un agent IA écrit le script Python, puis l'application l'exécute dans un bac à sable et contrôle le résultat.

Elle fonctionne sous Linux. L'interface est en anglais ou en français ; le choix se fait dans les réglages, comme celui du thème (système, clair ou sombre).

## Installer l'application de bureau

Télécharge un paquet depuis la [page des versions](https://github.com/menraromial/t4-science/releases). Python est inclus.

Sous Ubuntu et Debian :

```bash
sudo apt install ./t4-science-0.4.1-amd64.deb
```

Ailleurs, installe `bubblewrap` et les polices Liberation avec ton gestionnaire de paquets, puis lance l'AppImage :

```bash
chmod +x t4-science-0.4.1-x86_64.AppImage
./t4-science-0.4.1-x86_64.AppImage
```

Ubuntu 24.04 bloque `bubblewrap` par défaut. Si une figure échoue avec `setting up uid map: Permission denied`, charge le profil fourni par Ubuntu :

```bash
sudo apt install apparmor-profiles
sudo cp /usr/share/apparmor/extra-profiles/bwrap-userns-restrict /etc/apparmor.d/
sudo apparmor_parser -r /etc/apparmor.d/bwrap-userns-restrict
```

Cette étape est inutile sous Ubuntu 26.04.

Quand une nouvelle version est publiée, **Mise à jour disponible** apparaît en bas de la barre latérale. Clique dessus pour télécharger la mise à jour ou pour ignorer cette version ; rien n'est téléchargé avant. L'application propose ensuite de redémarrer. Le paquet deb demande ton mot de passe, et l'AppImage remplace son propre fichier. Pour chercher une version tout de suite, ouvre **Réglages**, puis **À propos**.

## Lancer depuis le code source

Il faut [uv](https://docs.astral.sh/uv/), Node.js 22 ou plus récent et `bubblewrap`.

```bash
uv sync
cd web && npm ci && npm run build && cd ..
uv run t4 examples/test-data
```

La commande ajoute le dossier à la liste des projets, puis ouvre le navigateur sur une adresse qui contient un jeton d'accès. Le serveur n'écoute que sur `127.0.0.1` et refuse toute requête sans ce jeton.

Le dossier `examples/test-data` contient des données fictives. [examples/GUIDE.fr.md](examples/GUIDE.fr.md) propose des demandes et donne les résultats attendus.

## Projets et conversations

L'application s'ouvre sur la liste de tes projets. Un projet a un ou plusieurs dossiers ; les figures vont dans le premier, les autres sont seulement lus. Dans un script ou un message, un fichier d'un dossier ajouté s'écrit `@dossier/fichier.csv`.

La barre latérale montre tous les projets avec leurs conversations. Plusieurs agents peuvent travailler en même temps, dans un projet ou dans plusieurs. Retirer un projet de la liste n'efface rien sur le disque.

Les réglages d'un projet contiennent ses dossiers, ce que l'agent peut voir, le gabarit des nouvelles figures et des consignes jointes à chaque message.

## Choisir le fournisseur d'IA, le modèle et l'effort

Sous la zone de message, choisis pour chaque message le fournisseur, l'un de ses modèles et son temps de réflexion. La liste des modèles vient du fournisseur ; on peut aussi saisir un identifiant. Ouvre **Réglages** pour ajouter, tester, désactiver ou retirer un fournisseur.

Il y a quatre sortes de fournisseurs :

- Claude Code, avec le compte de cette machine ou un autre ;
- Codex, avec le compte de cette machine ou un autre ;
- tout agent qui parle l'[Agent Client Protocol](https://agentclientprotocol.com) (Gemini CLI, OpenCode, GitHub Copilot CLI et d'autres sont préremplis), ou ta propre commande ;
- tout serveur qui propose `/chat/completions` au format d'OpenAI, en ligne (OpenAI, Mistral, DeepSeek, OpenRouter) ou sur ta machine (Ollama, LM Studio, vLLM), ou ta propre adresse.

**Se connecter** ouvre la page du fournisseur dans ton navigateur, et l'application suit quand tu as terminé. Cela marche avec Claude Code, Codex, OpenRouter et les agents ACP qui le proposent, comme Gemini CLI et Auggie. La commande installée fait la connexion et la garde dans un dossier à part, sous `~/.local/share/t4-science/accounts` ; OpenRouter, lui, donne une clé à l'application. La connexion de ton terminal peut aussi servir, et T4 Science ne la modifie jamais. Supprimer un fournisseur efface la connexion faite pour lui. La même commande peut être ajoutée plusieurs fois, chacune avec son compte. Tu peux aussi saisir toi-même une clé, une commande ou des variables d'environnement. C'est la seule façon pour les autres API, dont le formulaire contient un lien vers la page de création des clés, et pour GitHub Copilot CLI, qui demande un jeton dans `COPILOT_GITHUB_TOKEN`, car sa propre connexion va dans le trousseau du système, masqué par le bac à sable.

Anthropic [n'autorise pas une autre application à proposer la connexion claude.ai](https://code.claude.com/docs/en/legal-and-compliance) comme la sienne. T4 Science lance la commande `claude auth login` telle quelle et n'en reçoit jamais le résultat. Si ton usage dépasse l'usage personnel, passe par la Console Anthropic ou par une clé d'API.

Un modèle appelé par API doit savoir appeler des outils. Les clés sont enregistrées dans `~/.config/t4-science/secrets.json`, lisible par ton seul compte et non chiffré. L'interface ne les réaffiche jamais.

Codex et les agents ACP s'exécutent dans un bac à sable qui masque le dossier personnel, sauf les dossiers indiqués dans leurs réglages. L'agent accède au projet par les outils de T4 Science.

## Langue des réponses

L'agent répond dans la langue que tu demandes. Si tu n'en demandes aucune, il suit celle des réglages, qui est au départ la langue de ton message.

## Dicter un message

Le bouton du micro écrit ce que tu dis dans la zone de message, où tu peux le corriger. Au départ, un modèle Whisper transcrit sur ta machine et ta voix n'en sort pas ; les réglages proposent trois tailles à télécharger, de 60 à 574 Mo. Tu peux aussi choisir un fournisseur d'API qui propose `/audio/transcriptions`.

## Ce que l'agent peut voir

Un projet est **protégé** au départ. L'agent reçoit alors les noms de fichiers et de champs, les types, des statistiques et les nombres enregistrés par les scripts. Il ne reçoit ni valeur textuelle, ni message d'erreur, ni image, sauf si tu choisis de lui montrer une figure.

En mode **ouvert**, il lit aussi des extraits des données, les messages d'erreur et les images.

Les noms de fichiers et de champs ainsi que ce que tu écris dans la conversation sont envoyés dans les deux modes.

## L'explication et le style

Sous chaque figure, un texte décrit les axes, les données, les transformations avec leurs formules, et ce que la figure montre. Ses nombres viennent du script, qui les enregistre avec `t4.result("median", valeur, "ms", group="A")`. L'application signale quand le code a changé depuis la rédaction de l'explication.

Un clic sur une courbe, un axe, un texte ou la légende permet d'en changer la couleur, le trait, le marqueur, la police ou la position. Ces retouches sont écrites dans `style.json` et appliquées après le script, si bien qu'elles restent quand le script change.

## Ce qui est écrit sur le disque

L'application crée un dossier `t4-figures` dans le dossier principal du projet et n'écrit nulle part ailleurs dans tes dossiers. Les conversations y sont aussi, dans `conversations/`. Chaque figure y a son dossier, avec `figure.py`, `style.json`, les versions précédentes, les explications et les exports dans `out/`.

Un script se relance sans l'application :

```bash
PYTHONPATH=t4-figures/kit python t4-figures/ma-figure/figure.py
```

## Développer

```bash
uv run pytest
uv run mypy
uv run ruff check
cd desktop && npm test
```

Après une modification dans `web/`, lance `npm run build` dans ce dossier et recharge la page.

Pour construire les paquets de bureau, qui arrivent dans `desktop/dist` :

```bash
cd web && npm ci && npm run build
cd ../desktop && npm ci && npm run python && npm run dist
```

Une étiquette `v*` poussée sur GitHub construit les mêmes paquets et les publie. Elle doit correspondre à la version de `pyproject.toml` et de `desktop/package.json`. La version publiée contient aussi `latest-linux.yml`, que les applications installées lisent pour savoir qu'une nouvelle version existe.

Les messages sont écrits en anglais dans le code. Le français se trouve dans `src/t4science/locales/fr.json` pour le serveur et dans `web/src/fr.ts` pour l'interface ; les tests et le contrôle des types signalent une traduction manquante.

T4 Science est sous [licence MIT](LICENSE). Les logos des fournisseurs viennent de [Lobe Icons](https://github.com/lobehub/lobe-icons) (licence MIT) et appartiennent à leurs propriétaires.

Le cahier des charges est dans [docs/specification.fr.md](docs/specification.fr.md).
