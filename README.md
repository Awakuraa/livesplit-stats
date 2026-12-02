# Stats LiveSplit

**English** · [Français](#français)

All your LiveSplit runs at a glance: PB, sum of best, average, median, worst runs, consistency, time lost per segment and where your runs die. The dashboard updates itself after every finished run or reset, shows whether a PB is still possible during a run, compares you with your friends, and a wiki compares you to the speedrun.com world records. Available in English and French. Free and open source ([MIT license](LICENSE)).

![Dashboard preview](docs/preview.png)

## The easy way: StatsLiveSplit.exe

1. Download **StatsLiveSplit.exe** from the [Releases](../../releases/latest). No need to install Python.
2. In LiveSplit: right-click → **Control → Start TCP Server**.
3. Double-click **StatsLiveSplit.exe**. The first time, pick your `.lss` file: it will remember it.
4. The page opens and updates after every finished run or reset. Keep the black window open while you play.

To use another file, drop a different `.lss` on the exe. If Windows shows “Windows protected your PC” (the program isn't signed): **More info → Run anyway**.

The language follows Windows (French or English). Switch it with the **EN / FR** buttons on the page, or start the program with `--lang en` or `--lang fr` (remembered).

When a newer version is published, the black window and the page tell you, with a download link.

## During a run

While a run is in progress, a strip at the top of the page shows the time, the current split, how far ahead or behind your PB you were at the last split, the best possible time (your time so far plus your golds for the rest) and whether a PB is still possible.

## Sessions

**Your sessions** groups attempts that are less than 2 h apart: for each one, the date, length, attempts, finished runs, best and average time, and a ★ when you set a PB.

## Comparing with friends

The **Compare** tab puts you side by side with your friends, for the same game and category: PB, sum of best, average, median, consistency, finished runs and attempts (the best of each column in gold), every segment (golds, averages or resets, with who owns the most best golds), and everyone's PB over time on one chart.

To add a friend, either:
- drop their `.lss` file with **Add a friend**, or
- have them click **Export my card** and send you the text (or the `.json` file); you add it with **Paste a card** or **Add a friend**. A card holds their times and stats, not their whole `.lss`.

Click a name to rename it. Friends are remembered in your browser, and nothing is sent anywhere.

## Clearing your stats

**Clear stats**, at the bottom of the timer panel, makes every stat start from zero: runs, PB, golds, averages and resets. It asks twice: once to continue, then you type `RESET`. Your `.lss` file is never modified: the dashboard just ignores the attempts made before that moment, and **Restore the full history** brings them back.

## Wiki

The **Wiki** tab shows the speedrun.com world records for the game of your loaded file: every full-game category and every level, with the runner, the date and the video. It puts your gold next to each level WR (when your segment names match the levels), shows where the gap is the biggest, and gives tips based on your own stats.

- **Celeste**: chapter records (Clear, with dash; Farewell without Farewell Skip) are saved in the page, so they show even offline; **Refresh** fetches the latest ones.
- **Any other game**: the records are looked up live on speedrun.com. This needs the exe, GitHub or a local copy of the page: some sandboxed previews can't reach speedrun.com.

The game is recognised from the name in your `.lss` and shown in a menu: if it picked the wrong one (a mod, a category extension…), choose the right game and it's remembered. For the subcategory (for example No Major Glitches or All Glitches), the wiki uses the speedrun.com variables LiveSplit saves in your `.lss` when you set them in **Edit Splits → Additional Info**; otherwise it uses the one speedrun.com shows by default, and says so.

![Wiki preview](docs/wiki.png)

## With Python

### Requirements

- [Python 3.8+](https://www.python.org/downloads/) (on Windows, tick “Add Python to PATH” during setup). No other dependency.
- LiveSplit and your `.lss` splits file.

### Live stats

1. In LiveSplit: right-click → **Control → Start TCP Server**.
   On older versions, first add the “LiveSplit Server” component to your layout, then **Control → Start Server**.
2. Start the program:
   - on Windows, double-click **`start.bat`** or drop your `.lss` on it;
   - or from a terminal (without a file, it reuses the last one or opens a window to pick it):
     ```bash
     python livesplit_live.py "path/to/MyGame - Any%.lss"
     ```
3. The page opens on <http://localhost:8642>. Keep the program running while you play.

After each finished or reset run, the page recalculates and shows a message (“Run finished in 17:59.32 · new PB”, “Reset in Castle”). A badge at the top shows the run in progress.

Runs seen live are kept in `<your file>.live.json`, next to the `.lss`. When you save your splits in LiveSplit, the ones already in the `.lss` are removed from that file so they aren't counted twice. The timing method (Real Time or Game Time) is detected automatically.

| Option | What it does | Default |
|---|---|---|
| `--choose` | pick another `.lss` than the last one used | |
| `--lang` | language (`en` or `fr`), remembered | Windows language |
| `--port` | dashboard port | `8642` |
| `--livesplit` | LiveSplit server address | `localhost:16834` |
| `--method` | timing method if detection fails (`real` or `game`) | `real` |
| `--no-open` | don't open the browser | |
| `--no-update-check` | don't check for a new version | |

### Without running anything

Open `livesplit-stats.html` in your browser and drop your `.lss` on it. The file is read in the browser, nothing is uploaded. You can drop several (one per game or category) and switch between them.

### Command line report

```bash
python livesplit_stats.py "path/to/your file.lss" --method game --top 15
```

Prints a summary and writes `report.html` (the dashboard with your file already loaded) plus `runs.csv` and `segments.csv` (for Excel or Google Sheets) to `<your file>_stats/`. Add `--lang en` or `--lang fr` to force the language.

## Good to know

- LiveSplit only writes the history to the `.lss` when you save your splits (right-click → **Save Splits**). Live mode sees every run.
- Attempts removed with “Clean history” in LiveSplit are no longer in the file.
- If two splits happen less than 0.2 s apart, live mode only sees the second one: the first segment then counts as skipped.
- A live run is recognised in the `.lss` by its times (within 0.02 s) and a start up to 15 minutes apart, so a clock difference between your PC and LiveSplit doesn't create duplicates.

## Tests

```bash
python -m unittest discover -s tests -v
```

```bash
node tests/page_test.js
```

The first runs the Python tests (stats, live recording against a fake LiveSplit server, duplicate removal). The second opens the dashboard in Chromium with [Playwright](https://playwright.dev) and checks the numbers it shows. Both use `tests/fixtures/sample.lss`, a small file whose results are worked out by hand, and both run on GitHub for every push (`.github/workflows/tests.yml`).

## Releasing

The exe is rebuilt by GitHub Actions (`.github/workflows/exe.yml`) whenever the program changes on `main`. To publish a new version, change the number in `VERSION` (for example `1.2.0`) and push: the `v1.2.0` release is created with the new exe.

## Files

| File | Role |
|---|---|
| `livesplit_live.py` | follows LiveSplit live and serves the dashboard (also the exe's source) |
| `livesplit-stats.html` | the dashboard (also works on its own, by drag and drop) |
| `index.html` | redirects to the dashboard (for GitHub Pages) |
| `start.bat` | Windows launcher (with Python installed) |
| `livesplit_stats.py` | one-off report: summary, dashboard and CSV export |
| `assets/icon.ico` | exe icon |
| `.github/workflows/exe.yml` | tests, builds and publishes StatsLiveSplit.exe |
| `.github/workflows/tests.yml` | runs the tests on every push |
| `tests/` | Python tests, browser test and the sample `.lss` |
| `VERSION` | number of the current release (also used for update checks) |
| `LICENSE` | MIT license |

---

## Français

Toutes tes runs LiveSplit en un coup d'œil : PB, sum of best, moyenne, médiane, pires runs, régularité, temps perdu par segment et endroits où tes runs meurent. Le tableau de bord se met à jour tout seul à chaque fin de run ou reset, te dit pendant une run si un PB est encore possible, te compare à tes potes, et un wiki te compare aux records du monde de speedrun.com. Disponible en français et en anglais. Libre et gratuit ([licence MIT](LICENSE)).

### Le plus simple : StatsLiveSplit.exe

1. Télécharge **StatsLiveSplit.exe** dans les [Releases](../../releases/latest). Pas besoin d'installer Python.
2. Dans LiveSplit : clic droit → **Control → Start TCP Server**.
3. Double-clique sur **StatsLiveSplit.exe**. La première fois, choisis ton fichier `.lss` : il s'en souviendra.
4. La page s'ouvre et se met à jour à chaque fin de run ou reset. Laisse la fenêtre noire ouverte pendant que tu joues.

Pour changer de fichier, glisse un autre `.lss` sur l'exe. Si Windows affiche « Windows a protégé votre ordinateur » (le programme n'est pas signé) : **Informations complémentaires → Exécuter quand même**.

La langue suit celle de Windows (français ou anglais). Change-la avec les boutons **EN / FR** de la page, ou lance le programme avec `--lang fr` ou `--lang en` (c'est retenu).

Quand une nouvelle version sort, la fenêtre noire et la page te le disent, avec un lien pour la télécharger.

### Pendant une run

Pendant une run, un bandeau en haut de la page montre le temps, le split en cours, ton avance ou ton retard sur le PB au dernier split, le meilleur temps possible (ton temps actuel plus tes golds pour la suite) et si un PB est encore possible.

### Sessions

**Tes sessions** regroupe les tentatives à moins de 2 h d'écart : pour chacune, la date, la durée, les tentatives, les runs finies, la meilleure, la moyenne, et une ★ quand tu as battu ton PB.

### Se comparer à ses potes

L'onglet **Comparer** te met côte à côte avec tes potes, pour le même jeu et la même catégorie : PB, sum of best, moyenne, médiane, régularité, runs finies et tentatives (le meilleur de chaque colonne en doré), chaque segment (golds, moyennes ou resets, avec qui détient le plus de meilleurs golds), et les PB de chacun au fil du temps sur un même graphique.

Pour ajouter un pote :
- glisse son fichier `.lss` avec **Ajouter un pote**, ou
- il clique sur **Exporter ma carte** et t'envoie le texte (ou le fichier `.json`) ; tu l'ajoutes avec **Coller une carte** ou **Ajouter un pote**. Une carte contient ses temps et ses stats, pas tout son `.lss`.

Clique sur un nom pour le changer. Les potes sont retenus dans ton navigateur, et rien n'est envoyé nulle part.

### Vider les stats

**Vider les stats**, en bas du panneau du chrono, fait repartir toutes les stats de zéro : runs, PB, golds, moyennes et resets. Il demande deux fois : une fois pour continuer, puis il faut taper `RESET`. Ton fichier `.lss` n'est jamais modifié : le tableau de bord ignore simplement les tentatives faites avant ce moment, et **Restaurer tout l'historique** les fait revenir.

### Wiki

L'onglet **Wiki** montre les records du monde speedrun.com du jeu de ton fichier : chaque catégorie complète et chaque niveau, avec le runner, la date et la vidéo. Il met ton gold à côté de chaque WR de niveau (quand le nom de tes segments correspond), montre où l'écart est le plus grand et donne des conseils tirés de tes propres stats.

- **Celeste** : les records des chapitres (Clear, avec dash ; Farewell sans Farewell Skip) sont enregistrés dans la page et s'affichent même hors ligne ; **Actualiser** va chercher les plus récents.
- **Tous les autres jeux** : les records sont cherchés en direct sur speedrun.com. Il faut l'exe, GitHub ou une copie locale de la page : certains aperçus isolés n'ont pas accès à speedrun.com.

Le jeu est reconnu d'après le nom écrit dans ton `.lss` et affiché dans un menu : s'il s'est trompé (un mod, des category extensions…), choisis le bon jeu, le choix est retenu. Pour la sous-catégorie (par exemple No Major Glitches ou All Glitches), le wiki utilise les variables speedrun.com que LiveSplit enregistre dans ton `.lss` quand tu les règles dans **Edit Splits → Additional Info** ; sinon il prend celle que speedrun.com affiche par défaut, et le dit.

### Avec Python

Il faut [Python 3.8+](https://www.python.org/downloads/) (sous Windows, coche « Add Python to PATH » à l'installation), sans autre dépendance.

1. Dans LiveSplit : clic droit → **Control → Start TCP Server** (sur une ancienne version, ajoute d'abord le composant « LiveSplit Server » à ton layout, puis **Control → Start Server**).
2. Double-clique sur **`start.bat`** ou glisse ton `.lss` dessus, ou lance :
   ```bash
   python livesplit_live.py "chemin/vers/MyGame - Any%.lss"
   ```
   Sans fichier, il reprend le dernier utilisé ou ouvre une fenêtre pour le choisir.
3. La page s'ouvre sur <http://localhost:8642>. Laisse le programme tourner pendant que tu joues.

Les runs vues en direct sont gardées dans `<ton fichier>.live.json`, à côté du `.lss`. Quand tu sauvegardes tes splits dans LiveSplit, celles qui y sont déjà sont retirées de ce fichier pour ne pas être comptées deux fois. La méthode de temps (Real Time ou Game Time) est détectée automatiquement. Les options sont dans le tableau de la partie anglaise (`--choisir` marche aussi).

**Sans rien lancer :** ouvre `livesplit-stats.html` dans ton navigateur et glisse ton `.lss` dessus. Le fichier est lu dans le navigateur, rien n'est envoyé.

**En ligne de commande :** `python livesplit_stats.py "ton fichier.lss"` affiche un résumé et écrit `report.html` (le tableau de bord avec ton fichier déjà chargé) plus `runs.csv` et `segments.csv` dans `<ton fichier>_stats/`.

### Bon à savoir

- LiveSplit n'écrit l'historique dans le `.lss` que quand tu sauvegardes tes splits (clic droit → **Save Splits**). Le mode direct, lui, voit toutes les runs.
- Les tentatives effacées par « Clean history » dans LiveSplit ne sont plus dans le fichier.
- Si deux splits arrivent à moins de 0,2 s d'écart, le mode direct ne voit que le second : le premier segment est alors compté comme sauté.
- Une run vue en direct est reconnue dans le `.lss` grâce à ses temps (à 0,02 s près) et à un départ à moins de 15 minutes : un décalage d'horloge entre ton PC et LiveSplit ne crée donc pas de doublon.

### Tests

`python -m unittest discover -s tests -v` lance les tests Python, et `node tests/page_test.js` ouvre le tableau de bord dans Chromium pour vérifier les chiffres affichés. Les deux tournent sur GitHub à chaque push.

### Publier une version

L'exe est reconstruit par GitHub Actions à chaque changement du programme sur `main`. Pour publier une nouvelle version, change le numéro dans `VERSION` (par exemple `1.2.0`) et pousse : la release `v1.2.0` est créée avec le nouvel exe.
