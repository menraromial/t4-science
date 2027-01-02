# T4 Science

[English](README.md)

T4 Science est une application locale qui analyse des données de recherche et produit des figures au format exact d'une conférence ou d'une revue (SIGMETRICS, ACM, OSDI, Nature), ou dans un style personnel. On décrit la figure voulue, un agent IA écrit le script Python, puis l'application l'exécute dans un bac à sable et contrôle le résultat. Elle fait ensuite des figures un rapport PDF, une présentation ou un article en LaTeX.

Elle fonctionne sous Linux. L'interface est en anglais ou en français ; le choix se fait dans les réglages, comme celui du thème (système, clair ou sombre).

## Installer l'application de bureau

Télécharge un paquet depuis la [page des versions](https://github.com/menraromial/t4-science/releases). Python est inclus.

Sous Ubuntu et Debian :

```bash
sudo apt install ./t4-science-0.6.1-amd64.deb
```

Ailleurs, installe `bubblewrap` et `fontconfig` avec ton gestionnaire de paquets, puis lance l'AppImage :

```bash
chmod +x t4-science-0.6.1-x86_64.AppImage
./t4-science-0.6.1-x86_64.AppImage
```

Ubuntu 24.04 bloque `bubblewrap` par défaut. Si une figure échoue avec `setting up uid map: Permission denied`, charge le profil fourni par Ubuntu :

```bash
sudo apt install apparmor-profiles
sudo cp /usr/share/apparmor/extra-profiles/bwrap-userns-restrict /etc/apparmor.d/
sudo apparmor_parser -r /etc/apparmor.d/bwrap-userns-restrict
```

Cette étape est inutile sous Ubuntu 26.04.

Les rapports, les présentations et les articles demandent un compilateur LaTeX, que les paquets ne contiennent pas. Les figures s'en passent. Si tu as déjà TeX Live, l'application le trouve. Sinon, la rubrique **LaTeX** des **Réglages** propose deux solutions :

- télécharger Tectonic, un compilateur en un seul fichier qui va chercher les paquets LaTeX d'un document la première fois qu'il en a besoin ;
- installer TeX Live avec la commande affichée pour ta distribution. Sous Ubuntu et Debian, elle télécharge environ 1 Go :

```bash
sudo apt install latexmk biber texlive-latex-extra texlive-plain-generic \
  texlive-bibtex-extra texlive-fonts-extra texlive-science \
  texlive-publishers texlive-luatex texlive-xetex texlive-lang-french
```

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

L'application s'ouvre sur tes projets, avec une zone de message en dessous. Écris-y ce que tu veux ; l'application crée un projet et l'agent lui donne un titre. Pour continuer un projet existant, choisis-le à côté du modèle, sous le message.

Un projet n'a pas besoin de dossier au départ, car un schéma ou un rapport se passe de données. Il reçoit alors un dossier à lui, dans `T4 Science` parmi tes documents, ou à l'endroit choisi dans les réglages généraux. **Ajouter un dossier**, dans le menu du projet, lui donne des données à tout moment.

**Nouveau projet** en crée un à la main, avec un nom et des dossiers si tu veux. Les figures vont dans le premier dossier, les autres sont seulement lus. Dans un script ou un message, un fichier d'un dossier ajouté s'écrit `@dossier/fichier.csv`.

La barre latérale montre tous les projets avec leurs conversations. Plusieurs agents peuvent travailler en même temps, dans un projet ou dans plusieurs. Retirer un projet de la liste n'efface rien sur le disque.

**Ctrl+K** ouvre un projet, une conversation, une figure, un document, un fichier de données ou un réglage à partir de son nom. **Ctrl+B** masque la barre latérale.

Les réglages d'un projet contiennent ses dossiers, ce que l'agent peut voir, le style des nouvelles figures et des consignes jointes à chaque message.

## Choisir le fournisseur d'IA, le modèle et l'effort

Sous la zone de message, choisis pour chaque message le fournisseur, l'un de ses modèles et son temps de réflexion. La liste des modèles vient du fournisseur ; on peut aussi saisir un identifiant. Ouvre **Réglages** pour ajouter, tester, désactiver ou retirer un fournisseur.

Les nouveaux modèles apparaissent tout seuls : la liste est relue quand l'agent change de version, et sinon toutes les douze heures. **Réglages > Fournisseurs** signale une nouvelle version de Claude Code, Codex, Antigravity, Kimi Code, Copilot CLI ou Auggie, avec un bouton pour l'installer. L'agent se met alors à jour avec sa propre commande.

Il y a quatre sortes de fournisseurs :

- Claude Code, avec le compte de cette machine ou un autre ;
- Codex, avec le compte de cette machine ou un autre ;
- tout agent qui parle l'[Agent Client Protocol](https://agentclientprotocol.com) (Antigravity, Kimi Code, Mistral Vibe, OpenCode, GitHub Copilot CLI et d'autres sont préremplis), ou ta propre commande ;
- tout serveur qui propose `/chat/completions` au format d'OpenAI, en ligne (OpenAI, Mistral, DeepSeek, OpenRouter) ou sur ta machine (Ollama, LM Studio, vLLM), ou ta propre adresse.

**Se connecter** ouvre la page du fournisseur dans ton navigateur, et l'application suit quand tu as terminé. Cela marche avec Claude Code, Codex, OpenRouter et les agents ACP qui le proposent, comme Antigravity, Kimi Code, Mistral Vibe et Auggie. Si un agent manque, sa page donne la ligne qui l'installe. La commande installée fait la connexion et la garde dans un dossier à part, sous `~/.local/share/t4-science/accounts` ; OpenRouter, lui, donne une clé à l'application. La connexion de ton terminal peut aussi servir, et T4 Science ne la modifie jamais. Supprimer un fournisseur efface la connexion faite pour lui. La même commande peut être ajoutée plusieurs fois, chacune avec son compte. Tu peux aussi saisir toi-même une clé, une commande ou des variables d'environnement. C'est la seule façon pour les autres API, dont le formulaire contient un lien vers la page de création des clés, et pour GitHub Copilot CLI, qui demande un jeton dans `COPILOT_GITHUB_TOKEN`, car sa propre connexion va dans le trousseau du système, masqué par le bac à sable.

Anthropic [n'autorise pas une autre application à proposer la connexion claude.ai](https://code.claude.com/docs/en/legal-and-compliance) comme la sienne. T4 Science lance la commande `claude auth login` telle quelle et n'en reçoit jamais le résultat. Si ton usage dépasse l'usage personnel, passe par la Console Anthropic ou par une clé d'API.

Antigravity demande sa commande `agy`, puis une connexion faite dans T4 Science ou une clé dans `GEMINI_API_KEY`, car la connexion du terminal est dans le trousseau du système, masqué par le bac à sable. Il remplace Gemini CLI, que Google [a fermé aux comptes personnels](https://developers.google.com/gemini-code-assist/docs/deprecations/code-assist-individuals) en juin 2026. Gemini CLI marche encore avec une clé d'API payante ou un compte d'entreprise, par la commande `gemini --acp`.

Un modèle appelé par API doit savoir appeler des outils. Les clés sont enregistrées dans `~/.config/t4-science/secrets.json`, lisible par ton seul compte et non chiffré. L'interface ne les réaffiche jamais.

Codex et les agents ACP s'exécutent dans un bac à sable qui masque le dossier personnel, sauf les dossiers indiqués dans leurs réglages. L'agent accède au projet par les outils de T4 Science.

## Langue des réponses

L'agent répond dans la langue que tu demandes. Si tu n'en demandes aucune, il suit celle des réglages, qui est au départ la langue de ton message.

## Dicter un message

Le bouton du micro écrit ce que tu dis dans la zone de message, où tu peux le corriger. Au départ, un modèle Whisper transcrit sur ta machine et ta voix n'en sort pas ; les réglages proposent trois tailles à télécharger, de 60 à 574 Mo. Tu peux aussi choisir un fournisseur d'API qui propose `/audio/transcriptions`.

## Les documents, les autres fichiers et le web

L'agent lit les PDF et les textes page par page, et peut regarder une page comme une image, pour un scan ou une équation. Il suffit de le demander dans la conversation, par exemple « Quelle énergie donne `papers/article.pdf` ? ». Dans un projet protégé, il te demande d'abord l'accord, car le texte part chez le fournisseur.

Tu peux aussi l'envoyer hors du projet :

- Pour lui faire lire un fichier ou un dossier ailleurs sur ta machine, écris son chemin complet, comme `~/papers`. Si ton message n'en contient pas, l'agent te demande l'accord et attend ta réponse.
- Pour chercher une information sur internet, dis-le-lui. L'agent demande l'accord avant sa première recherche, et avant de lire un site qui ne vient ni de toi, ni de la recherche, ni d'une page déjà lue. Il cite les pages utilisées.
- Pour utiliser dans une figure les données d'un autre dossier, l'agent demande à ajouter ce dossier au projet.

Ces accords valent pour une conversation et sont oubliés à la fermeture de l'application, sauf l'ajout d'un dossier, qui reste jusqu'à ce que tu le retires dans les réglages du projet. Les dossiers qui peuvent contenir des mots de passe ou des clés, comme `~/.ssh`, ne sont jamais lus.

La recherche est faite par Claude Code, Codex ou Antigravity, dans une session à part qui reçoit la requête et rien du projet. Le format d'OpenAI n'a pas de moyen commun de chercher ; un fournisseur de ce type peut seulement lire les pages dont tu donnes l'adresse.

## Ce que l'agent peut voir

Un projet est **protégé** au départ. L'agent reçoit alors les noms de fichiers et de champs, les types, des statistiques et les nombres enregistrés par les scripts. Il ne reçoit ni valeur textuelle, ni message d'erreur, ni image, sauf si tu choisis de lui montrer une figure ou de lui laisser lire un document. Les schémas font exception, car ils sont dessinés sans accès aux données ; l'agent les voit donc.

En mode **ouvert**, il lit aussi des extraits des données, les messages d'erreur et les images.

Les noms de fichiers et de champs, les documents que tu lui laisses lire et ce que tu écris dans la conversation sont envoyés dans les deux modes.

## Les styles de figure

Tu n'as pas de style à choisir avant de commencer. Avec le style **Automatique**, celui d'un nouveau projet, l'agent décide de la forme, de la taille et de l'aspect d'après ta question, tes données et l'endroit où ira la figure. Tu changes ensuite ce que tu veux.

Les autres styles fixent les largeurs, les polices, les couleurs, les traits, les axes et la grille. Trois sont généraux (article, thèse ou rapport, présentation) et quatre suivent les consignes d'une publication (SIGMETRICS, ACM, OSDI, Nature). Les dimensions des styles généraux ne sont qu'un point de départ.

Il y a quatre façons de créer le tien :

- dans les réglages, à la rubrique **Styles de figure**, à partir d'un style général ou d'une copie de n'importe quel autre ;
- au-dessus d'une figure, avec **Faire un style de cette figure**, qui reprend tes retouches à la souris ;
- dans les réglages, avec **À partir d'images, de documents ou de pages web** : tu donnes des figures que tu aimes, un article, un modèle ou les consignes d'une conférence, et tu dis ce que tu veux d'autre ;
- dans une conversation, en décrivant ce que tu veux, en ajoutant des fichiers ou en collant des adresses.

Dans les deux derniers cas, l'agent étudie ce que tu donnes, te dit ce qu'il y a trouvé et ce qu'il a choisi lui-même, puis attend ton accord pour enregistrer le style. L'application mesure les couleurs principales d'une image, ainsi que les polices, les tailles de texte et les épaisseurs de trait d'un PDF, si bien qu'une figure en PDF donne le résultat le plus proche. Tu peux ensuite demander des changements dans la même conversation, ou reprendre le style plus tard avec **L'améliorer avec l'agent**. Le style garde les noms de ses fichiers, les adresses de ses pages et la date de lecture.

Une figure peut utiliser n'importe quelle police installée sur ta machine, la même partout ou une autre pour le titre, les noms des axes, les nombres des axes, la légende et les annotations. La liste montre d'abord les polices que les publications demandent le plus souvent, et les styles de publication partent de celle qui est recommandée. Si une police manque sur la machine qui dessine la figure, une autre la remplace et un défaut le signale. Matplotlib ne sait pas dessiner le gras d'une police fournie en un seul fichier variable.

Un style a aussi un champ pour ce qu'aucun réglage ne permet de dire, par exemple « un seul message par figure, les noms à côté des courbes, notre méthode en bleu ». Ce texte est envoyé à ton fournisseur d'IA avec chaque demande sur une figure de ce style. Tes styles sont disponibles dans tous les projets, et chaque projet en garde une copie dans `t4-figures/kit/`, si bien que ses scripts tournent encore sans l'application. Quand tu modifies un style, ses figures gardent leur dessin jusqu'à ce que tu choisisses **Redessiner**.

## L'explication et les retouches

Sous chaque figure, un texte décrit les axes, les données, les transformations avec leurs formules, et ce que la figure montre. Ses nombres viennent du script, qui les enregistre avec `t4.result("median", valeur, "ms", group="A")`. L'application signale quand le code a changé depuis la rédaction de l'explication.

Tu modifies une courbe sur son image, dans un éditeur qui fonctionne comme celui des schémas. Tu peux :

- cliquer sur une courbe, des barres, un axe, un texte ou la légende pour en changer la couleur, le trait, le marqueur, la police ou la place, et faire glisser un texte ou la légende ;
- donner une autre forme à une courbe (droite, lissée, en escalier), une surface en dessous, des marqueurs vides ou moins nombreux ;
- tirer les bords de la feuille pour changer la taille de la figure, et régler les limites, l'échelle (linéaire ou logarithmique) et les nombres de chaque axe ;
- écrire sur la figure, tracer des flèches, des lignes, des accolades, des cadres, des ellipses, des étoiles, des bandes et des lignes de repère, dessiner à main levée, ou ajouter n'importe quel objet dessiné des schémas.

Chaque modification s'écrit aussitôt à la fin du script, sur une ligne `t4.change(...)` ou `t4.add(...)`, et la figure est redessinée en moins d'une seconde. Ces lignes se modifient, se déplacent ou s'effacent dans l'onglet **Code**. L'agent les laisse en place quand il réécrit le script, sauf si tu lui demandes de repartir de zéro. Elles ne changent jamais les données, et une courbe lissée passe toujours par tous ses points.

## Les schémas

Un schéma montre comment une chose fonctionne (architecture d'un système, chaîne de traitement, protocole, réseau, matériel, ordonnancement). Décris-le dans la conversation ou avec **Nouveau schéma**, le bouton en haut des figures, et l'agent le dessine en TikZ. Il choisit la forme, qui peut être un des modèles, plusieurs modèles réunis ou une autre, qu'il peut chercher sur le web avec ton accord. Les schémas demandent LaTeX sur la machine, ou Tectonic, que les réglages peuvent télécharger.

Un schéma est une figure comme les autres. Il prend la police, les tailles de texte, les couleurs et la largeur de son style, garde ses versions précédentes, a une explication, et peut aller dans un rapport, une présentation ou un article. Il s'exporte en PDF, SVG et PNG. L'application repère les traits qui traversent un texte, les textes qui se chevauchent ou sont cachés, et ceux qui sont trop petits pour la publication.

Chaque partie est dessinée comme l'objet qu'elle représente. La bibliothèque contient 240 objets en 20 familles (ordinateurs, réseau, logiciels et sécurité, mais aussi énergie, corps et médecine, sciences, espace, nature, agriculture, maison, outils, industrie, transports, lieux, argent, enseignement). L'agent en dessine d'autres quand un sujet le demande.

Ensuite, tu modifies l'image à la main, sans l'agent. Tu peux faire glisser un élément, double-cliquer pour y écrire, choisir son dessin et sa couleur, tirer son coin pour changer sa taille, amener un objet depuis la palette, relier deux éléments, amener le bout d'une flèche sur un autre bloc, supprimer. Le plan de travail garde sa taille quelle que soit celle du schéma. **Ctrl** et la molette agrandissent l'image à l'écran, et un bouton ouvre l'éditeur dans toute la fenêtre. Chaque modification s'écrit aussitôt dans la source TikZ, et le schéma est redessiné en deux secondes environ. Les voisins du bloc déplacé restent en place ; **Alt** emmène ceux qui sont placés par rapport à lui. Les flèches du clavier déplacent un bloc d'un demi-millimètre et **Ctrl+Z** annule.

**Exporter > Garder comme modèle** ajoute un schéma à tes propres modèles, pour toi et pour l'agent, dans tous tes projets. L'agent peut aussi le proposer. La galerie en contient huit au départ, et les tiens s'affichent en premier.

La source reste modifiable dans l'onglet **Code**. **Ctrl+Entrée** redessine le schéma, et une erreur s'affiche à sa ligne. La source utilise une petite bibliothèque d'objets dessinés, de blocs, de flèches, de régions et de légendes, `t4diagram`, et accepte tout TikZ.

## Les rapports, les présentations et les articles

Au-dessus d'une figure, choisis **Exporter**, puis **Faire un rapport** ou **Faire une présentation**. Tu peux aussi ouvrir l'onglet **Documents**, ou demander le document dans la conversation. Choisis les figures, un style, la langue, et dis ce que l'agent doit savoir, par exemple qui va lire le document et quelle longueur il doit avoir. L'agent rédige le texte à partir des figures, de leurs explications et des nombres qu'elles ont calculés. Sans agent, l'application assemble les figures et leurs explications.

Le document s'ouvre avec son PDF et sa source LaTeX côte à côte. Le PDF est refait quand tu arrêtes d'écrire, et une erreur s'affiche à sa ligne. Un double-clic sur une page mène à sa source ; **Ctrl+Entrée** dans la source montre la ligne sur la page. Tu peux modifier le texte toi-même ou le demander à l'agent. Chaque texte remplacé va dans les versions précédentes.

Les figures restent reliées au projet. Chacune est dessinée à la largeur du texte du document, avec des textes à la bonne taille, et le PDF suit quand une figure change. Les nombres font de même, car `\figvalue{ma-figure}{median}` est la valeur que le script enregistre avec `t4.result`.

Tu peux aussi ajouter tes images et tes PDF. Dépose-les sur la source, colle-les, ou choisis **Insérer**, puis **Image ou PDF…**. Chacun se place là où est le curseur, sur sa propre diapositive ou dans une figure avec une légende. Les images du document s'affichent au-dessus de la source ; un clic en insère une de nouveau, et la croix la supprime. Les photos sont remises à l'endroit, et les images WebP, GIF, BMP et TIFF deviennent des PNG. Les fichiers EPS demandent Ghostscript sur la machine. L'agent peut mettre dans un document une image que tu joins à ton message.

Les styles de présentation **Exposé** et **Formation** ont une place pour des logos sur la page de titre. Ajoute les tiens au document, puis écris `\logos{\logo{images/labo.png}\hfil\logo[0.7cm]{images/equipe.pdf}}` avant `\begin{document}`, ou demande-le à l'agent. Sans logo, cette place reste vide.

Un rapport peut devenir une présentation, et une présentation un rapport. **Exporter** donne le PDF, ou une archive des sources qui se compile sans l'application, par exemple sur Overleaf. **Ouvrir un document LaTeX** reprend un article déjà commencé, donné en zip ou en fichiers.

Il y a deux styles de rapport, quatre de présentation et cinq d'article : ACM en deux colonnes, SIGMETRICS, IEEE, Elsevier et Springer LNCS. Tu peux ajouter les tiens de trois façons :

- dans les réglages, à la rubrique **Styles de document**, à partir de tes fichiers LaTeX (`.tex`, `.sty`, `.cls`, images et polices) ;
- depuis un document, avec **Garder son aspect comme style** ;
- dans une conversation, en donnant un modèle ou un exemple et en disant ce que tu veux.

Tes styles restent sur ta machine, dans `~/.config/t4-science/document-styles`, et servent dans tous tes projets.

LaTeX s'exécute dans un bac à sable qui voit le document, les polices et l'installation de TeX, mais pas tes données. Il n'a pas non plus accès au réseau, sauf avec Tectonic, qui télécharge des paquets LaTeX. Dans un projet protégé, l'agent compile et corrige le texte sans voir les pages, sauf si tu acceptes de les lui montrer.

### Qui compile, et avec quoi

L'application cherche les compilateurs de ta machine, parmi pdfLaTeX, LuaLaTeX, XeLaTeX et Tectonic. À la rubrique **LaTeX** des **Réglages**, tu peux choisir :

- qui compile, soit l'application chaque fois que tu arrêtes d'écrire, soit l'agent quand tu le lui demandes ou que tu cliques sur **Compiler** ;
- le compilateur que tu préfères, ou celui qui convient à chaque document. Un document peut aussi avoir le sien ;
- le dossier de ton TeX Live, s'il n'est pas à un endroit habituel.

L'agent utilise les mêmes compilateurs que l'application, il en faut donc un sur la machine dans les deux cas. Si un document demande un compilateur que tu n'as pas, un autre le remplace et le document le signale.

Les polices viennent aussi de ta machine. Quand un style en nomme une qui n'est pas installée, la plus proche de celles que tu as la remplace, dans les figures comme dans les documents, et l'application te dit laquelle.

## Ce qui est écrit sur le disque

L'application crée un dossier `t4-figures` dans le dossier principal du projet et n'écrit nulle part ailleurs dans tes dossiers. Les conversations y sont aussi, dans `conversations/`. Chaque figure y a son dossier, avec `figure.py` (`figure.tex` pour un schéma), les versions précédentes, les explications et les exports dans `out/`. Chaque document a le sien dans `documents/`, avec ses sources, ses versions précédentes et son PDF.

Un script se relance sans l'application :

```bash
PYTHONPATH=t4-figures/kit python t4-figures/ma-figure/figure.py
```

Un schéma aussi, depuis son dossier :

```bash
TEXINPUTS=../kit: lualatex figure.tex
```

## Le nom

Le nom est un clin d'œil à [T3 Code](https://github.com/pingdotgg/t3code), une application qui pilote des agents IA pour programmer. T4 Science reprend cette idée pour la recherche. Les quatre T suivent le chemin des données à l'article : Tables (les données), Tracés (les courbes et les graphiques), TikZ (les schémas) et TeX (les rapports, les présentations et les articles). Les deux projets sont indépendants.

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
