# T4 Science : cahier des charges

[English](specification.md)

Version 0.4, 1er janvier 2027. « T4 Science » est un nom de travail, repris du dossier du projet.

## 1. But

Une application locale où un chercheur réunit des dossiers de données dans un projet, demande une analyse ou une figure en français ou en anglais, retouche la figure à la souris, puis l'exporte au format exact de la conférence visée. Le code qui produit chaque figure reste lisible et relançable sans l'application.

Elle sert d'abord à son auteur, sous Linux. Une mise en ligne pour d'autres chercheurs viendra plus tard s'ils sont intéressés.

La qualité des figures passe avant le nombre de fonctions. C'est le point sur lequel les outils existants, Open-Science compris, n'ont pas convaincu.

## 2. Hors périmètre

- Entraînement ou fine-tuning de réseaux de neurones, calcul sur GPU, cluster.
- Comptes utilisateurs, hébergement, édition à plusieurs.
- Revue de littérature systématique, et article écrit entièrement par l'IA. L'agent rédige des rapports et des présentations à partir des figures du projet ; dans un article, il écrit les parties qu'on lui demande.

## 3. Interface

L'écran a trois zones :

- à gauche, tous les projets avec leurs conversations ;
- au centre, la conversation avec l'agent ;
- à droite, les figures et les données du projet.

L'application s'ouvre sur la liste des projets, sans en choisir un, avec une zone de message en dessous. Un message écrit là commence un nouveau projet, ou une conversation dans le projet choisi sous le message. Les zones de gauche et de droite se masquent ; celle de droite se redimensionne ou prend toute la largeur.

Ctrl+K retrouve par son nom tout ce qui peut s'ouvrir : projets, conversations, figures, documents, fichiers de données et réglages.

Le code de la figure s'ouvre en un clic sous la figure. Il n'y a pas de cellules de notebook. Des règles autour du plan de travail comptent les millimètres de la figure imprimée, à partir du coin supérieur gauche de l'image.

L'interface est dessinée en gris pour que les figures apportent la couleur. Sa seule couleur d'accent signale ce qui est sélectionné ou en cours. Les coins sont presque droits, et des filets séparent les zones, sans boîtes ni ombres.

Le thème est clair, sombre ou celui du système. Une figure garde toujours son fond blanc de papier.

## 4. Fonctions

### 4.1 Projets et données

- Un projet peut être créé sans dossier, à la main ou par un premier message. Il en reçoit alors un dans `T4 Science`, dans le dossier des documents du système ou à l'endroit choisi dans les réglages. Son nom est le début du message jusqu'à ce que l'agent lui donne un titre avec `name_project`, une seule fois et jamais à la place d'un nom donné par l'utilisateur. Des dossiers peuvent être ajoutés à tout moment.
- Un projet peut avoir plusieurs dossiers. Le premier reçoit le dossier `t4-figures` ; les autres sont seulement lus, et un fichier y est désigné par `@dossier/fichier.csv`.
- Un projet garde plusieurs conversations, et des agents peuvent travailler dans plusieurs d'entre elles en même temps.
- Formats lus : CSV, TSV, Parquet, JSON, JSONL, YAML, Excel, logs et texte, seuls ou compressés (gzip, zstd, zip, tar).
- Un log sans structure passe par une règle d'extraction proposée par l'agent, affichée sur un échantillon, puis validée par l'utilisateur.
- À l'ouverture, l'application montre les colonnes, les types, les valeurs manquantes et la plage de chaque variable.
- Les gros fichiers sont lus par morceaux. L'affichage ne charge jamais tout le fichier en mémoire.
- Les données d'origine ne sont jamais modifiées. Toute transformation écrit un nouveau fichier.

### 4.2 Figures

Une figure est un dossier qui contient le script, la liste des données lues et les exports (PDF, SVG, PNG). Il y a deux moteurs :

- matplotlib pour les résultats chiffrés, avec `paperfig.py` comme bibliothèque de base ;
- LaTeX (TikZ) pour les schémas, avec `t4diagram.sty` comme bibliothèque de base et `t4objects.tex` pour ses objets dessinés.

La galerie contient huit scripts de courbes et huit schémas. Pour une courbe, on choisit un modèle dans la galerie, on y branche ses données, et l'agent adapte le script. Pour un schéma, aucun modèle n'est demandé, car on décrit et l'agent choisit ou invente la forme. Tout schéma peut être gardé comme modèle, dans le dossier `models` des réglages, commun à tous les projets (`save_model` pour l'agent, avec l'accord de l'utilisateur).

Retouche à la souris, pour les figures matplotlib : un clic sur une courbe, un axe, un texte ou la légende ouvre ses réglages. Les textes et la légende se déplacent en les faisant glisser, les bords de la feuille donnent la taille de la figure, et des formes ou des objets dessinés peuvent y être ajoutés. Les éléments d'une même couleur d'origine forment une série et changent ensemble, ou un par un si on le demande. Chaque modification est écrite dans le script, qui reste la seule source de vérité, sur une ligne `t4.change(cible, ...)` ou `t4.add(forme, ...)` avant `t4.export(fig)`. L'application ne réécrit que les lignes de premier niveau dont les valeurs sont des constantes ; les autres appartiennent à l'auteur du script. `write_figure` remet ces lignes dans le script que l'agent écrit, sauf si l'utilisateur demande de repartir de zéro. Le `style.json` des versions antérieures à la 0.6.1 est encore lu, et rejoint le script à la première modification. Aucune ne touche aux données, et une courbe lissée est une interpolation monotone qui passe par tous les points. Le script est exécuté une fois et la figure reste en mémoire dans le bac à sable ; un changement se redessine en 0,3 à 0,4 s sans relire les données.

Un schéma est un dossier de figure dont la source est `figure.tex` au lieu de `figure.py`. Il a les mêmes versions, styles, largeurs, explication et exports, et la même place dans les documents. Son apparence vient de son style par le fichier `t4diagram-style.tex`, que l'application écrit (police, tailles de texte, couleurs, largeur). Un schéma plus large ou plus haut que son style est réduit, et un défaut indique de combien.

Un schéma se modifie sur son image, et la source TikZ reste la seule référence. Pendant la compilation, LaTeX écrit dans son journal la position de chaque nœud et le tracé de chaque trait (`diagram-nodes.tex`) ; `sketch.py` les rattache aux instructions que `tikz.py` a lues dans la source, par le nom, puis par la ligne et l'ordre. Une modification (`POST /api/diagrams/edit`) change une option, un texte ou une instruction et rend la nouvelle source, sans compilation ni appel à l'agent. Un déplacement ajoute `shift={(..mm,..mm)}` au bloc, et l'opposé aux blocs que TikZ place par rapport à lui. Ce que l'analyse ne reconnaît pas se change seulement dans l'éditeur. Les modifications à la main qui se suivent forment une seule version, et celles de position ou de taille laissent l'explication à jour.

Les objets dessinés sont des nœuds d'une forme PGF propre à la bibliothèque. Le dessin est en haut et le texte en dessous ; les flèches s'arrêtent au dessin, qui garde ses proportions quand on change sa taille. Une source en ajoute avec `\newobject{nom}{couleur}{largeur}{hauteur}{dessin}`, et l'éditeur les propose alors dans sa palette. Les vignettes de la palette viennent de la bibliothèque, par `scripts/object_icons.py`, qui écrit aussi les contours utilisés par les courbes (`t4objects.json`).

Le bac à sable d'un schéma contient sa source et la bibliothèque, sans aucune donnée. L'agent voit donc l'image et les erreurs d'un schéma même dans un projet protégé. Il en écrit un avec `write_diagram`, après `diagram_help`, qui donne les styles de la bibliothèque et les modèles.

Un ajout aux nœuds de TikZ écrit leur place et leur ligne dans le journal de LaTeX. Un clic sur un bloc de l'image ouvre alors sa ligne dans la source, ce que SyncTeX ne fait pas à l'intérieur d'un dessin. Un nœud produit par une boucle ou une commande mène à la ligne de cette boucle ou de cette commande. Une erreur de TikZ est dite en mots simples, à sa ligne.

Sous chaque figure, une explication décrit les axes, les données, les transformations et ce que la figure montre, avec les formules en LaTeX. L'agent l'écrit. Les nombres qu'elle cite sont calculés et enregistrés par le script, puis insérés par l'application. Elle est attachée à une version du script et signalée comme dépassée quand le code change.

### 4.3 Styles de figure

Un style (nommé `template` dans les fichiers et l'API) fixe les largeurs, les limites de hauteur et de texte s'il y en a, la taille du texte, la police, les couleurs, les traits, les axes et la grille. Il en existe trois sortes : publication, général (automatique, article, thèse ou rapport, présentation 16:9) et personnel, créé par l'utilisateur. Le style automatique est celui d'un nouveau projet. Il n'impose rien, et l'agent choisit dans le script la forme, la taille et les couleurs d'après la question. Les dimensions des styles généraux sont des choix de ce projet et n'imposent pas de limite de texte.

Les styles de l'utilisateur sont dans `styles.json`, dans le dossier de configuration, et sont copiés dans `t4-figures/kit/templates.json` de chaque projet ouvert. Un style supprimé reste dans les projets où une figure l'utilise, mais sans ses notes, car un dossier reçu d'une autre personne pourrait sinon donner des instructions à l'agent. Les notes d'un style sont envoyées au fournisseur avec chaque demande sur une figure de ce style. L'agent lit les styles avec `list_styles`, en applique un avec `use_style` et en écrit un avec `save_style`, après accord de l'utilisateur. Chaque dessin enregistre une marque du style employé, ce qui permet à l'interface de signaler que le style a changé depuis.

Pour les polices, `look.font` contient celle de toute la figure et `look.fonts` celles du titre, des noms des axes, des nombres des axes, de la légende et des annotations quand elles diffèrent. Le choix porte sur les familles que `fc-list` donne avec les chiffres et les lettres latines, sans les polices de symboles. Les retouches d'une figure passent après son style, d'abord celles de toute la figure, puis celles de chaque sorte de texte, puis celles de chaque texte. Le bac à sable voit les dossiers de polices personnels en lecture seule, et un index `fonts.json` indique au kit les fichiers à charger. Une police absente est remplacée par Liberation Sans et signalée comme défaut. L'agent cherche les noms avec `list_fonts`.

Pour les styles tirés de pages web, une adresse écrite par l'utilisateur vaut accord pour lire cette page, ainsi que ses liens et ses images. L'agent lit le texte avec `read_web_page`, regarde les pages de PDF et les images en ligne avec `view_page`, puis enregistre avec `save_style`, qui note jusqu'à dix sources, adresses ou noms de fichiers (`sources`), et la date (`read_on`). Elles sont retirées, comme les notes, des styles d'un dossier reçu d'une autre personne.

Un message peut contenir jusqu'à dix fichiers, 40 Mo en tout, parmi les images (PNG, JPEG, WebP, GIF, TIFF, BMP), les PDF, les fichiers Word et PowerPoint et les textes en UTF-8. Ils sont choisis, déposés ou collés, dans la zone de message ou dans le formulaire d'un nouveau style, puis conservés dans `t4-figures/conversations/<conversation>/` et supprimés avec la conversation. Donner un fichier vaut accord pour que l'agent le lise, même dans un projet protégé. Les fichiers de données sont refusés, car une figure les lit dans un dossier du projet. `view_page` montre une image ou une page, entière ou en partie (`area`), avec ce qui y est mesuré, c'est-à-dire les couleurs principales et la surface qu'elles couvrent, et pour un PDF la taille, les polices en points, l'épaisseur et la couleur des traits. L'agent reprend ces valeurs dans le style et précise ce qu'il a jugé à l'œil.

Voici les styles de publication.

| Cible | Une colonne | Pleine largeur | Source |
|---|---|---|---|
| SIGMETRICS (`acmsmall`) | sans objet | 5,48 po | appel 2027, classe mesurée |
| ACM deux colonnes (`sigconf`) | 3,34 po | 7,01 po | classe mesurée |
| OSDI | 3,33 po | 7,00 po | appel 2027 |
| Nature | 89 mm | 183 mm | guide de la revue |
| ASPLOS, SOSP | à relever | à relever | appel de l'année visée |

Nature demande aussi une hauteur de 170 mm au plus et un texte de 5 à 7 pt. Chacun de ces styles enregistre l'adresse de sa source et la date de lecture, parce que les consignes changent d'une année à l'autre.

### 4.4 Contrôle avant export

L'application mesure le fichier produit et signale :

- une largeur ou une hauteur hors style ;
- un texte trop petit ou trop grand à la taille finale ;
- deux textes qui se chevauchent, ou un texte couvert par un point ;
- une police non embarquée ;
- des couleurs que les daltoniens confondent, ou qui se confondent en niveaux de gris.

Les figures qui ont servi de modèles montrent l'utilité de ce contrôle :

- `courbe-nature-effets.pdf` mesure 196,5 mm de large, au-delà des 183 mm de Nature ;
- `courbe-nature-correlations.pdf` mesure 198,4 mm de haut, au-delà des 170 mm ;
- la bibliothèque `figpapier.py` d'origine règle le texte à 7,5 pt par défaut, même pour le gabarit Nature, limité à 7 pt ;
- l'étiquette « LSTM » de `courbe-nature-composition` est en partie couverte par un point, et « GPU 1 » touche la barre grise de `papier-chronogramme`.

Le dépassement en largeur vient probablement de `savefig.bbox = "tight"`, qui recalcule la taille à l'export. Le gabarit devra fixer la taille finale.

### 4.5 Documents LaTeX

Un document est un rapport, une présentation (Beamer) ou un article. C'est un dossier de `t4-figures/documents` qui contient les sources, les versions précédentes et le PDF.

- L'agent le rédige à partir des figures, de leurs explications et des nombres calculés. Sans agent, l'application assemble les figures et leurs explications. Un rapport peut devenir une présentation, et inversement.
- L'éditeur montre le PDF à côté de la source, compile quand on arrête d'écrire et ramène chaque erreur à sa ligne. On passe d'un endroit du PDF à sa source et de la source au PDF.
- Une figure du projet est dessinée à la largeur mesurée dans le document (texte, colonne ou page), puis redessinée quand elle change. Un nombre s'écrit `\figvalue{figure}{clé}` et suit le script.
- L'utilisateur ajoute des images et des PDF en les déposant, en les collant ou en les choisissant ; chacun va à la place du curseur, et une bande montre ceux du document. Ghostscript convertit les fichiers EPS quand la machine l'a.
- Un style de document est un dossier de fichiers LaTeX. Onze sont fournis : deux rapports, quatre présentations, ACM en deux colonnes, SIGMETRICS, IEEE, Elsevier et Springer LNCS. L'utilisateur ajoute les siens à partir de ses fichiers, d'un document ou d'une conversation ; ils restent dans son dossier de configuration.
- Un document commencé ailleurs s'ouvre à partir d'un zip ou de ses fichiers. L'export donne le PDF ou une archive des sources qui se compile sans l'application.
- Les compilateurs de la machine (pdfLaTeX, LuaLaTeX, XeLaTeX, Tectonic) sont détectés, et l'utilisateur en choisit un dans les réglages ou pour un document. S'il n'y en a aucun, l'application propose de télécharger Tectonic. Une police absente de la machine est remplacée par la plus proche de celles qui sont installées, et le document le signale.
- Les réglages disent aussi qui compile, soit l'application quand l'utilisateur arrête d'écrire, soit l'agent sur demande. Les deux utilisent les compilateurs de la machine.
- LaTeX s'exécute sans `shell-escape`, dans un bac à sable qui ne voit pas les données. Seul Tectonic a accès au réseau, pour télécharger des paquets LaTeX.
- Les outils de l'agent sont `list_documents`, `create_document`, `read_source`, `write_source`, `edit_source`, `add_picture`, `compile_document`, `view_document` et `save_document_style`. Dans un projet protégé, voir une page demande l'accord de l'utilisateur, comme la lecture d'un texte qu'il a écrit ou apporté.

### 4.6 Recherche de fonction

Ce module reprend la méthode des notebooks `perf_power_*`. L'utilisateur choisit x et y, par exemple la puissance et la performance, avec un groupe facultatif (serveur, cluster).

- Catalogue de départ : linéaire, puissance, logarithme, Michaelis-Menten, exponentielle saturante, logistique, Hill, double Hill, polynômes de degré 2, 3 et 5. On peut y ajouter sa propre formule.
- Ajustement par moindres carrés avec plusieurs points de départ et des bornes.
- Comparaison par R² ajusté, nRMSE, AIC, BIC et validation croisée *leave-one-out*.
- Résultats : tableau classé, courbe ajustée avec intervalle de confiance, résidus, équation et tableau en LaTeX.

Ces calculs sont du code fixe et testé. L'agent choisit quoi lancer et commente les résultats, mais il ne réécrit pas les formules à chaque demande.

La régression symbolique, qui cherche une formule sans catalogue, pourra s'ajouter ensuite.

### 4.7 Agents

- L'utilisateur ajoute autant de fournisseurs qu'il veut dans les réglages, les teste et en désigne un par défaut. Il choisit pour chaque message le fournisseur, le modèle et l'effort. Un fournisseur pris en cours de conversation reçoit le texte des échanges précédents.
- Quatre sortes de fournisseurs existent : la commande Claude Code, la commande Codex, toute commande qui parle l'Agent Client Protocol, et tout serveur au format `/chat/completions` d'OpenAI, distant ou local.
- La liste des modèles et des niveaux d'effort est demandée au fournisseur lui-même. On peut aussi saisir un identifiant.
- Cette liste est gardée douze heures. Si le programme de l'agent change (chemin, taille ou date), l'application la redemande aussitôt.
- Les réglages comparent la version d'un agent à celle que propose son éditeur, demandée à l'ouverture de la page. La mise à jour lance la commande de l'agent lui-même (`claude update`, `codex update`), seulement si l'utilisateur clique et si aucun agent n'est en train de répondre. Un agent dont la documentation ne donne pas de telle commande n'a pas de bouton.
- La réponse est dans la langue demandée par l'utilisateur, sinon dans celle des réglages, sinon dans celle du message.
- L'utilisateur peut écrire des consignes pour tous ses projets et d'autres pour un seul.
- Des préréglages remplissent les champs pour les fournisseurs courants. Une commande ou une adresse personnelle s'ajoute de la même façon.
- L'utilisateur se connecte à un fournisseur dans son navigateur, et l'application suit toute seule. La commande du fournisseur s'en charge et garde le résultat ; l'application ne voit ni mot de passe ni jeton. OpenRouter donne une clé à la place. Une connexion faite dans l'application a son propre dossier ; celle de la machine peut servir mais n'est jamais modifiée, et supprimer un fournisseur efface la connexion faite pour lui. Tout peut encore être saisi à la main.
- Mistral Vibe se connecte par le protocole. Kimi Code laisse ce travail à sa commande `kimi login`, que l'application lance dans le bac à sable ; elle montre le code à confirmer et propose les comptes de kimi.ai et de kimi.com. Le programme de Kimi Code se trouve dans le dossier où il garde sa connexion. Le bac à sable montre ce programme en lecture seule, si bien qu'un autre compte ne le cache pas et que l'agent ne peut pas le modifier.
- Une session est fermée à la fin de chaque réponse quand l'agent le permet, car Kimi Code refuse d'en reprendre une qui est encore tenue.
- Les clés sont écrites dans un fichier séparé, lisible par le seul compte de l'utilisateur, et l'interface ne les reçoit jamais.
- Codex et les agents ACP s'exécutent dans un bac à sable qui masque le dossier personnel, sauf les dossiers que leurs réglages indiquent.
- L'agent n'accède à aucun fichier directement. Il passe par des outils fournis par l'application (protocole MCP), qui sont les mêmes pour tous les agents.
- Les scripts s'exécutent dans un bac à sable, sans réseau et sans accès au dossier personnel. Ils lisent le projet et n'écrivent que dans le dossier de sortie de la figure.
- Chaque projet est « protégé » au départ. L'agent reçoit alors les noms de fichiers et de champs, les types, des statistiques, le rapport de contrôle et les nombres que les scripts enregistrent avec `t4.result`, arrondis à quatre chiffres. Il ne reçoit ni valeur textuelle, ni message d'erreur, ni image. L'utilisateur peut lui montrer une figure au cas par cas.
- En mode « ouvert », l'agent lit aussi des extraits, les messages d'erreur et les images.
- L'agent lit les PDF et les textes page par page, ou voit une page comme une image. Dans un projet protégé, l'accord de l'utilisateur est d'abord demandé.
- Hors du projet, l'utilisateur décide, jamais l'agent. Un chemin ou une adresse écrits par l'utilisateur valent accord. Sinon, l'outil pose une question dans la conversation et attend. Les accords restent en mémoire, pour une conversation. Les emplacements des mots de passe et des clés sont toujours refusés.
- Une recherche sur le web est faite par le fournisseur dans une session à part, sans les outils du projet, qui ne reçoit que la requête. L'application lit elle-même les pages, sur des adresses publiques seulement. Une adresse que l'agent compose est soumise à l'utilisateur, car elle pourrait emporter des données.

Ces choix protègent le contenu des fichiers. Ils ne protègent ni un document que l'utilisateur laisse lire à l'agent, ni une information placée dans un nom de fichier ou de champ, ni ce que l'utilisateur écrit dans la conversation.

### 4.8 Dictée

Le micro de la zone de message transforme la parole en texte, que l'utilisateur corrige avant l'envoi. Un modèle Whisper s'en charge sur la machine ; il est téléchargé une fois, à la demande, et sa somme de contrôle est vérifiée. On peut utiliser un fournisseur d'API à la place, et l'enregistrement lui est alors envoyé.

## 5. Choix techniques

| Partie | Choix | Raison |
|---|---|---|
| Forme | application web locale, et fenêtre Electron avec Python inclus | une seule interface pour le navigateur et le bureau |
| Serveur | Python, FastAPI | même langage que les scripts de figures et les notebooks |
| Interface | React, TypeScript | retouche d'un SVG et éditeur de code bien outillés |
| Dictée | whisper.cpp | tourne sur le processeur, sans service extérieur |
| Données | DuckDB et pandas | lecture directe de CSV compressés et de Parquet |
| Calcul | un processus isolé par exécution | chaque figure se recalcule à l'identique ; un noyau persistant sera ajouté si de gros fichiers le rendent nécessaire |
| LaTeX | pdfLaTeX, LuaLaTeX, XeLaTeX ou Tectonic, selon ce que la machine contient | hors des paquets, car TeX Live pèse environ 1 Go ; Tectonic se télécharge depuis l'application |
| Stockage | fichiers ordinaires, conversation comprise | projet lisible et versionnable avec Git |

Un fork de T3 Code est écarté. Son code sert surtout à gérer des dépôts, des branches et des agents de programmation, et il change tous les jours. On en garde l'idée de brancher plusieurs agents.

Un formulaire de réglages est écarté aussi, parce qu'il limite les figures aux cas prévus. Ici, l'agent écrit un script que l'utilisateur peut reprendre.

Le serveur n'écoute que sur la machine et demande un jeton, car un autre programme ou une page web pourrait sinon lui envoyer des scripts à exécuter.

## 6. Étapes

**Étape 1, de la donnée à la figure (faite).** Ouvrir un dossier, voir les données, demander une figure à Claude Code, l'afficher, lire et modifier son code, l'exporter à la largeur du gabarit. Une partie de l'étape 2 est déjà là : gabarits, contrôle de la taille, du corps du texte et des chevauchements, retour à la version précédente.

**Étape 2, la retouche (en cours).** Les réglages à la souris sont faits. Il reste la galerie visible, le contrôle des couleurs et des polices embarquées, et les gabarits ASPLOS et SOSP. Elle est réussie si les défauts listés en 4.4 sont tous détectés.

**Langues, fournisseurs et bureau (faits).** L'interface est en anglais ou en français. Les fournisseurs se règlent dans l'application. Les paquets AppImage et deb contiennent Python et ses bibliothèques ; les agents s'installent à part. L'application signale une nouvelle version, et l'utilisateur choisit de l'installer ou de l'ignorer. Claude Code et Codex ont produit de vraies figures. Les autres agents ACP et les API ne sont essayés qu'avec des simulations. Antigravity a produit une figure avec un serveur Gemini simulé. La connexion de Claude Code, Codex, Antigravity, Auggie et OpenRouter a été essayée jusqu'à la page du fournisseur, sans compte.

**Projets et conversations (faits).** Liste des projets, projets à plusieurs dossiers, conversations simultanées, choix du modèle et de l'effort, dictée, thèmes.

**Étape 3, LaTeX (terminée).** Les rapports, les présentations et les articles sont faits, avec l'éditeur et les styles de document. Un article `acmart` de deux pages avec trois figures du projet se compile depuis l'application, ce qui était le critère de réussite. Claude Code a rédigé un rapport et une présentation sur les données fictives. Les schémas TikZ sont des figures du projet, avec une bibliothèque, des modèles, la modification sur l'image et des défauts mesurés dans le PDF.

**Étape 4, la recherche de fonction.** Elle est réussie si le module retrouve les mêmes scores que le notebook `perf_power_approximation_generic`.

La mise en ligne vient après l'étape 4.

## 7. Avant une diffusion

- Préciser partout où l'application est présentée qu'elle est indépendante de T3 Code, car les noms sont proches.
- N'ajouter à la galerie aucune capture d'article, car les droits appartiennent aux éditeurs ou aux auteurs.
- Relire les conditions des fournisseurs sur l'usage d'un abonnement personnel par une application tierce. Anthropic ne leur permet pas de proposer la connexion claude.ai ; le cas d'une application qui lance pour son utilisateur la commande Claude Code telle quelle n'est pas traité, donc poser la question avant une diffusion plus large.

## 8. Sources

Pages consultées le 1er janvier 2027.

- SIGMETRICS 2027 : https://sigmetrics.org/sigmetrics2027/pages/cfp.html
- OSDI '27 : https://www.usenix.org/conference/osdi27/call-for-papers
- Nature : https://research-figure-guide.nature.com/figures/preparing-figures-our-specifications
- ACP : https://agentclientprotocol.com/get-started/agents.md
