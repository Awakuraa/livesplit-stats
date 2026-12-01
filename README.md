# Stats LiveSplit

Toutes tes runs LiveSplit en un coup d'œil : PB, sum of best, moyenne, médiane, pires runs, régularité, temps perdu par segment et endroits où tes runs meurent. Le tableau de bord se met à jour tout seul à chaque fin de run ou reset.

![Aperçu du tableau de bord](docs/apercu.png)

## Le plus simple : StatsLiveSplit.exe

1. Télécharge **StatsLiveSplit.exe** dans les [Releases](../../releases/latest). Pas besoin d'installer Python.
2. Dans LiveSplit : clic droit → **Control → Start TCP Server**.
3. Double-clique sur **StatsLiveSplit.exe**. La première fois, choisis ton fichier `.lss` : il s'en souviendra.
4. La page s'ouvre et se met à jour à chaque fin de run ou reset. Laisse la fenêtre noire ouverte pendant que tu joues.

Pour changer de fichier, glisse un autre `.lss` sur l'exe. Si Windows affiche « Windows a protégé votre ordinateur » (le programme n'est pas signé) : **Informations complémentaires → Exécuter quand même**.

L'exe est reconstruit par GitHub Actions (`.github/workflows/exe.yml`) à chaque changement du programme sur `main`. Pour publier une nouvelle version, change le numéro dans le fichier `VERSION` (par exemple `1.1.0`) et pousse : la release `v1.1.0` est créée avec le nouvel exe.

## Avec Python

### Ce qu'il faut

- [Python 3.8+](https://www.python.org/downloads/) (sous Windows, coche « Add Python to PATH » à l'installation). Aucune autre dépendance.
- LiveSplit, avec ton fichier de splits `.lss`.

### Stats en direct

1. Dans LiveSplit : clic droit → **Control → Start TCP Server**.
   Sur une ancienne version, ajoute d'abord le composant « LiveSplit Server » à ton layout, puis **Control → Start Server**.
2. Lance le programme :
   - sous Windows, double-clique sur **`lancer.bat`** ou glisse ton `.lss` dessus ;
   - ou en ligne de commande (sans fichier, il reprend le dernier utilisé ou ouvre une fenêtre pour le choisir) :
     ```bash
     python livesplit_live.py "chemin/vers/Celeste - Any%.lss"
     ```
3. La page s'ouvre sur <http://localhost:8642>. Laisse le programme tourner pendant que tu joues.

À chaque run finie ou resetée, la page se recalcule et affiche un message (« Run finie en 1:03:44.97 · nouveau PB », « Reset pendant Old Site »). Une pastille en haut montre la run en cours.

Les runs vues en direct sont gardées dans `<ton fichier>.live.json`, à côté du `.lss`. Quand tu sauvegardes tes splits dans LiveSplit, celles qui y sont déjà sont retirées de ce fichier pour ne pas être comptées deux fois. La méthode de temps (Real Time ou Game Time) est détectée automatiquement.

Options :

| Option | Rôle | Défaut |
|---|---|---|
| `--choisir` | choisir un autre `.lss` que le dernier utilisé | |
| `--port` | port du tableau de bord | `8642` |
| `--livesplit` | adresse du serveur LiveSplit | `localhost:16834` |
| `--method` | méthode de temps si la détection échoue (`real` ou `game`) | `real` |
| `--no-open` | ne pas ouvrir le navigateur | |

### Sans rien lancer

Ouvre `livesplit-stats.html` dans ton navigateur et glisse ton `.lss` dessus. Le fichier est lu dans le navigateur, rien n'est envoyé. Tu peux en glisser plusieurs (un par jeu ou catégorie) et passer de l'un à l'autre.

### En ligne de commande

```bash
python livesplit_stats.py "chemin/vers/ton fichier.lss" --method game --top 15
```

Affiche le résumé dans le terminal et écrit un rapport HTML plus `runs.csv` et `segments.csv` (pour Excel ou Google Sheets) dans `<ton fichier>_stats/`.

## Bon à savoir

- LiveSplit n'écrit l'historique dans le `.lss` que quand tu sauvegardes tes splits (clic droit → **Save Splits**). Le mode direct, lui, voit toutes les runs.
- Les tentatives effacées par « Clean history » dans LiveSplit ne sont plus dans le fichier.
- Si deux splits arrivent à moins de 0,2 s d'écart, le mode direct ne voit que le second : le premier segment est alors compté comme sauté.

## Fichiers

| Fichier | Rôle |
|---|---|
| `livesplit_live.py` | suit LiveSplit en direct et sert le tableau de bord (c'est aussi le code de l'exe) |
| `livesplit-stats.html` | le tableau de bord (marche aussi seul, par glisser-déposer) |
| `lancer.bat` | lanceur Windows (avec Python installé) |
| `livesplit_stats.py` | version ligne de commande, avec export CSV |
| `assets/icon.ico` | icône de l'exe |
| `.github/workflows/exe.yml` | construit et publie StatsLiveSplit.exe |
| `VERSION` | numéro de la prochaine release |
