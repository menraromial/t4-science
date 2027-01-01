# T4 Science : cahier des charges

Version 0.2, 1er janvier 2027. « T4 Science » est un nom de travail, repris du dossier du projet.

## 1. But

Une application locale où un chercheur ouvre un dossier de données, demande une analyse ou une figure en français ou en anglais, retouche la figure à la souris, puis l'exporte au format exact de la conférence visée. Le code qui produit chaque figure reste lisible et relançable sans l'application.

Le premier utilisateur est Romial, sur sa machine Linux. Une mise en ligne pour ses collègues viendra plus tard s'ils sont intéressés.

La qualité des figures passe avant le nombre de fonctions. C'est le point sur lequel les outils existants, Open-Science compris, n'ont pas convaincu.

## 2. Hors périmètre

- Entraînement ou fine-tuning de réseaux de neurones, calcul sur GPU, cluster.
- Comptes utilisateurs, hébergement, édition à plusieurs.
- Recherche bibliographique et rédaction d'article par l'IA.

## 3. Interface

L'écran a trois zones :

- à gauche, les fichiers du projet, les jeux de données et la liste des figures ;
- au centre, la figure, le tableau de données ou le PDF ouvert ;
- à droite, la conversation avec l'agent.

Le code de la figure s'ouvre en un clic sous la figure. Il n'y a pas de cellules de notebook.

## 4. Fonctions

### 4.1 Données

- Formats lus : CSV, TSV, Parquet, JSON, JSONL, YAML, Excel, logs et texte, seuls ou compressés (gzip, zstd, zip, tar). Le YAML est nécessaire, car les `ServerProfile` de la thèse sont dans ce format.
- Un log sans structure passe par une règle d'extraction proposée par l'agent, affichée sur un échantillon, puis validée par l'utilisateur.
- À l'ouverture, l'application montre les colonnes, les types, les valeurs manquantes et la plage de chaque variable.
- Les gros fichiers sont lus par morceaux. L'affichage ne charge jamais tout le fichier en mémoire.
- Les données d'origine ne sont jamais modifiées. Toute transformation écrit un nouveau fichier.

### 4.2 Figures

Une figure est un dossier qui contient le script, la liste des données lues et les exports (PDF, SVG, PNG). Deux moteurs sont prévus :

- matplotlib pour les résultats chiffrés, avec `figpapier.py` comme bibliothèque de base ;
- LaTeX (TikZ et PGFPlots) pour les schémas, avec `papier.sty`, `diagramme.sty` et `ecran.sty`.

Les 8 scripts de courbes et les 16 exemples TikZ de `these/docs/diagramme` forment la galerie de départ. On choisit un modèle dans la galerie, on y branche ses données, et l'agent adapte le script.

Retouche à la souris, pour les figures matplotlib : un clic sur une courbe, un axe, un texte ou la légende ouvre ses réglages. Les textes et la légende se déplacent en les faisant glisser. Les éléments d'une même couleur d'origine forment une série et changent ensemble, ou un par un si on le demande. Les réglages sont écrits dans `style.json` et appliqués après le script, si bien qu'un nouveau calcul ne les efface pas. Le script est exécuté une fois et la figure reste en mémoire dans le bac à sable ; un changement se redessine en 0,3 à 0,4 s sans relire les données.

Pour une figure TikZ, un clic dans le PDF ouvre la ligne correspondante du source. La précision de ce lien à l'intérieur d'un schéma reste à mesurer.

Sous chaque figure, une explication décrit les axes, les données, les transformations et ce que la figure montre, avec les formules en LaTeX. L'agent l'écrit. Les nombres qu'elle cite sont calculés et enregistrés par le script, puis insérés par l'application. Elle est attachée à une version du script et signalée comme dépassée quand le code change.

### 4.3 Gabarits de publication

| Cible | Une colonne | Pleine largeur | Source |
|---|---|---|---|
| SIGMETRICS (`acmsmall`) | sans objet | 5,48 po | appel 2027, classe mesurée |
| ACM deux colonnes (`sigconf`) | 3,34 po | 7,01 po | classe mesurée |
| OSDI | 3,33 po | 7,00 po | appel 2027 |
| Nature | 89 mm | 183 mm | guide de la revue |
| ASPLOS, SOSP | à relever | à relever | appel de l'année visée |

Nature demande aussi une hauteur de 170 mm au plus et un texte de 5 à 7 pt. Chaque gabarit enregistre l'adresse de sa source et la date de lecture, parce que les consignes changent d'une année à l'autre.

### 4.4 Contrôle avant export

L'application mesure le fichier produit et signale :

- une largeur ou une hauteur hors gabarit ;
- un texte trop petit ou trop grand à la taille finale ;
- deux textes qui se chevauchent, ou un texte couvert par un point ;
- une police non embarquée ;
- des couleurs que les daltoniens confondent, ou qui se confondent en niveaux de gris.

Les exemples actuels montrent l'utilité de ce contrôle :

- `courbe-nature-effets.pdf` mesure 196,5 mm de large, au-delà des 183 mm de Nature ;
- `courbe-nature-correlations.pdf` mesure 198,4 mm de haut, au-delà des 170 mm ;
- `figpapier.py` règle le texte à 7,5 pt par défaut, même pour le gabarit Nature, limité à 7 pt ;
- l'étiquette « LSTM » de `courbe-nature-composition` est en partie couverte par un point, et « GPU 1 » touche la barre grise de `papier-chronogramme`.

Le dépassement en largeur vient probablement de `savefig.bbox = "tight"`, qui recalcule la taille à l'export. Le gabarit devra fixer la taille finale.

### 4.5 Documents LaTeX

- Éditeur avec PDF à côté, compilation automatique et erreurs ramenées à la bonne ligne.
- Modèles de départ : `acmart`, `IEEEtran`, et les styles personnels de l'utilisateur.
- Insertion d'une figure du projet à la bonne largeur. Le PDF se met à jour quand la figure change.

### 4.6 Recherche de fonction

Ce module reprend la méthode des notebooks `perf_power_*`. L'utilisateur choisit x et y, par exemple la puissance et la performance, avec un groupe facultatif (serveur, cluster).

- Catalogue de départ : linéaire, puissance, logarithme, Michaelis-Menten, exponentielle saturante, logistique, Hill, double Hill, polynômes de degré 2, 3 et 5. On peut y ajouter sa propre formule.
- Ajustement par moindres carrés avec plusieurs points de départ et des bornes.
- Comparaison par R² ajusté, nRMSE, AIC, BIC et validation croisée *leave-one-out*.
- Résultats : tableau classé, courbe ajustée avec intervalle de confiance, résidus, équation et tableau en LaTeX.

Ces calculs sont du code fixe et testé. L'agent choisit quoi lancer et commente les résultats, mais il ne réécrit pas les formules à chaque demande.

La régression symbolique, qui cherche une formule sans catalogue, pourra s'ajouter ensuite.

### 4.7 Agents

- L'application pilote les agents déjà installés sur la machine, avec leur connexion existante. Claude Code vient en premier, Codex et Gemini ensuite.
- L'agent n'accède à aucun fichier directement. Il passe par des outils fournis par l'application (protocole MCP), qui sont les mêmes pour tous les agents.
- Les scripts s'exécutent dans un bac à sable, sans réseau et sans accès au dossier personnel. Ils lisent le projet et n'écrivent que dans le dossier de sortie de la figure.
- Chaque projet est « protégé » au départ. L'agent reçoit alors les noms de fichiers et de champs, les types, des statistiques, le rapport de contrôle et les nombres que les scripts enregistrent avec `t4.resultat`, arrondis à quatre chiffres. Il ne reçoit ni valeur textuelle, ni message d'erreur, ni image. L'utilisateur peut lui montrer une figure au cas par cas.
- En mode « ouvert », l'agent lit aussi des extraits, les messages d'erreur et les images.

Ces choix protègent le contenu des fichiers. Ils ne protègent pas une information placée dans un nom de fichier ou de champ, ni ce que l'utilisateur écrit dans la conversation.

## 5. Choix techniques

| Partie | Choix | Raison |
|---|---|---|
| Forme | application web locale | rien à installer côté bureau, diffusion facile plus tard |
| Serveur | Python, FastAPI | même langage que `figpapier.py` et les notebooks |
| Interface | React, TypeScript | retouche d'un SVG et éditeur de code bien outillés |
| Données | DuckDB et pandas | lecture directe de CSV compressés et de Parquet |
| Calcul | un processus isolé par exécution | chaque figure se recalcule à l'identique ; un noyau persistant sera ajouté si de gros fichiers le rendent nécessaire |
| LaTeX | `latexmk` et LuaLaTeX | déjà installés et utilisés par le `Makefile` actuel |
| Stockage | fichiers ordinaires, SQLite pour l'historique | projet lisible et versionnable avec Git |

Un fork de T3 Code est écarté. Son code sert surtout à gérer des dépôts, des branches et des agents de programmation, et il change tous les jours. On en garde l'idée de brancher plusieurs agents.

`figgen` et `figurelab` ne servent pas de base. Tout s'y réglait à la main, sans assistance par IA, et un formulaire limite les figures aux cas prévus. Ici, l'agent écrit un script que l'utilisateur peut reprendre.

## 6. Étapes

**Étape 1, de la donnée à la figure (faite).** Ouvrir un dossier, voir les données, demander une figure à Claude Code, l'afficher, lire et modifier son code, l'exporter à la largeur du gabarit. Essai réussi sur une copie des 14 profils YAML performance/puissance. Une partie de l'étape 2 est déjà là : gabarits, contrôle de la taille, du corps du texte et des chevauchements, retour à la version précédente.

**Étape 2, la retouche (en cours).** Les réglages à la souris sont faits. Il reste la galerie visible, le contrôle des couleurs et des polices embarquées, gabarits ASPLOS et SOSP. Elle est réussie si les défauts listés en 4.4 sont tous détectés.

**Étape 3, LaTeX.** Schémas TikZ, documents, insertion des figures. Elle est réussie si un article `acmart` de deux pages avec trois figures du projet se compile depuis l'application.

**Étape 4, la recherche de fonction.** Elle est réussie si le module retrouve les mêmes scores que le notebook `perf_power_approximation_generic`.

Codex, Gemini et la mise en ligne viennent après l'étape 4.

## 7. Avant une diffusion

- Choisir un nom éloigné de la marque T3 Code.
- Retirer de la galerie les captures d'articles (`papers/`, `papers_illustrations/`), dont les droits appartiennent aux éditeurs ou aux auteurs.
- Relire les conditions des fournisseurs sur l'usage d'un abonnement personnel par une application tierce.

## 8. Sources

Pages consultées le 1er janvier 2027.

- SIGMETRICS 2027 : https://sigmetrics.org/sigmetrics2027/pages/cfp.html
- OSDI '27 : https://www.usenix.org/conference/osdi27/call-for-papers
- Nature : https://research-figure-guide.nature.com/figures/preparing-figures-our-specifications
- ACP : https://agentclientprotocol.com/get-started/agents.md
