# Données d'essai

[English](GUIDE.md)

Les noms, les machines et les mesures sont inventés. Ce guide reste en dehors de `test-data` pour que l'agent ne puisse pas lire les réponses.

## Lancer l'essai

```bash
# depuis la racine du dépôt
uv run t4 examples/test-data
```

Avec l'application de bureau, clique sur **Nouveau projet** et choisis le dossier `examples/test-data`.

Pour repartir de zéro, supprime `examples/test-data`, puis lance `uv run python examples/generate.py`. Les valeurs seront les mêmes.

Les champs des fichiers sont en anglais. Les demandes peuvent être écrites en français.

## Retouches à essayer

Sur la figure des latences décrite plus bas, clique sur une courbe et change sa couleur, fais glisser la légende, puis ouvre **Retoucher** au-dessus de la figure et choisis un autre habillage. Tous les panneaux et la légende doivent suivre.

## Fichiers, demandes et résultats attendus

### machines/ (9 fichiers YAML)

Demande : « Trace la performance en fonction de la puissance pour toutes les machines. La forme dépend-elle de l'architecture ? »

On doit voir trois formes. Zephyr (orion) monte en S puis sature. Boreal (vega) suit un double Hill, avec un plateau vers 35 % de la performance, entre 35 et 50 % de la puissance. Cirrus (lyra) suit une loi puissance d'exposant 0,8. Ces fichiers serviront aussi à tester la recherche de fonction.

### latencies.csv.gz (60 000 lignes)

Demande : « Montre comment la latence médiane et le 99e centile évoluent avec la charge, pour chaque politique. »

La politique adaptative est la plus rapide et la fifo la plus lente. Leurs médianes sont d'environ 8 et 14 ms sous 20 % de charge, puis 41 et 127 ms au-delà de 85 %. Environ 1 % des latences manquent, et l'agent doit le signaler.

### energy.parquet (160 lignes)

Demande : « Quel plafond de puissance minimise l'énergie de chaque programme, et à quel prix en durée ? »

Le minimum est à 200 W pour les quatre programmes, 18 à 21 % sous l'énergie à 300 W. La durée y est 20 à 25 % plus longue.

### methods.xlsx (24 programmes)

Demande : « Compare l'erreur des trois méthodes. »

Les erreurs médianes sont de 19,4 % (linéaire), 8,6 % (arbres) et 5,4 % (proposée).

### telemetry.jsonl.zst (3 600 lignes)

Demande : « Montre la puissance et la température au cours du temps. »

La puissance alterne entre 140 et 185 W toutes les dix minutes. La température suit avec un retard d'environ deux minutes.

### scheduler.log (1 500 lignes)

Demande : « Combien de dépassements de plafond par machine ? »

Le journal contient 63 lignes WARN, réparties au hasard entre les machines. En mode protégé, l'agent ne voit que la forme des lignes.

### campaign.zip (3 fichiers CSV)

Demande : « Dans campaign.zip, compare le débit en fonction du nombre de clients pour les trois jours. »

Le débit gagne environ 10 % par jour. Sa croissance ralentit avec le nombre de clients, puisqu'il gagne moins de 30 % entre 32 et 64 clients.
