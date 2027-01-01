# Données d'essai

Tout est inventé : noms, machines et mesures. Ce guide reste en dehors de `donnees-test` pour que l'agent ne puisse pas lire les réponses.

## Lancer l'essai

```bash
# depuis la racine du dépôt
uv run t4 exemples/donnees-test
```

Pour repartir de zéro, supprime `exemples/donnees-test`, puis lance `uv run python exemples/generer.py`. Les valeurs seront les mêmes.

## Explication sous la figure

Chaque nouvelle figure reçoit une explication. Pour une figure plus ancienne, le bouton « Demander l'explication » prépare la demande dans la conversation.

## Retouches à essayer

Sur `latence-charge` : cliquer sur une courbe bleue et changer sa couleur, faire glisser la légende dans le premier panneau, puis choisir l'habillage « Cadre et pointillés ». Les trois panneaux et la légende doivent suivre.

## Fichiers, demandes et résultats attendus

### machines/ (9 fichiers YAML)

Demande : « Trace la performance en fonction de la puissance pour toutes les machines. La forme dépend-elle de l'architecture ? »

On doit voir trois formes. Alizé (orion) monte en S puis sature. Boréal (vega) suit un double Hill, avec un plateau vers 35 % de la performance, entre 35 et 50 % de la puissance. Cirrus (lyra) suit une loi puissance d'exposant 0,8. Ce fichier servira aussi à tester la recherche de fonction.

### latences.csv.gz (60 000 lignes)

Demande : « Montre comment la latence médiane et le 99e centile évoluent avec la charge, pour chaque politique. »

La politique adaptative est la plus rapide et la fifo la plus lente, avec un écart qui se creuse à forte charge. Environ 1 % des latences manquent, et l'agent doit le signaler.

### energie.parquet (160 lignes)

Demande : « Quel plafond de puissance minimise l'énergie de chaque programme, et à quel prix en durée ? »

Le minimum d'énergie est à 200 W pour les quatre programmes, environ 20 % sous la valeur à 300 W. La durée y est environ 22 % plus longue.

### methodes.xlsx (24 programmes)

Demande : « Compare l'erreur des trois méthodes. »

Les erreurs médianes sont proches de 19 % (linéaire), 9 % (arbres) et 5 % (proposée).

### telemetrie.jsonl.zst (3 600 lignes)

Demande : « Montre la puissance et la température au cours du temps. »

La puissance alterne entre 140 et 185 W toutes les dix minutes. La température suit avec un retard d'environ deux minutes.

### ordonnanceur.log (1 500 lignes)

Demande : « Combien de dépassements de plafond par machine ? »

Le journal contient 63 lignes WARN, réparties au hasard entre les machines. En mode protégé, l'agent ne voit que la forme des lignes.

### campagne.zip (3 fichiers CSV)

Demande : « Dans campagne.zip, compare le débit en fonction du nombre de clients pour les trois jours. »

Le débit gagne environ 10 % par jour et commence à saturer vers 24 clients.
