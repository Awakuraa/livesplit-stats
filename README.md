# Stats LiveSplit

**English** · [Français](#français)

All your LiveSplit runs at a glance: PB, sum of best, average, median, worst runs, consistency, time lost per segment, where your runs die, and a chart of every level with its golds. The dashboard updates itself after every finished run or reset, shows whether a PB is still possible during a run, compares you with your friends, and a wiki compares you to the speedrun.com world records. Available in English and French. Free and open source ([MIT license](LICENSE)).

![Dashboard preview](docs/preview.png)

## The easy way: StatsLiveSplit.exe

1. Download **StatsLiveSplit.exe** from the [Releases](../../releases/latest). No need to install Python.
2. In LiveSplit: right-click → **Control → Start TCP Server**.
3. Double-click **StatsLiveSplit.exe**. The first time, pick your `.lss` file: it will remember it.
4. The page opens and updates after every finished run or reset. Keep the black window open while you play.

To use another file, drop a different `.lss` on the exe. If Windows shows “Windows protected your PC” (the program isn't signed): **More info → Run anyway**.

The language follows Windows (French or English). Switch it with the **EN / FR** buttons on the page, or start the program with `--lang en` or `--lang fr` (remembered).

When a newer version is published, the black window and the page tell you, with a download link.

## Themes

The menu next to the language picks the look: **auto** (follows your system), **light**, **dark**, or **Celeste**: a night on the mountain with stars, falling snow and pixel titles, the game's logo and aurora in the header, Madeline at the foot of the timer, strawberries on your PBs and level golds, crystal hearts on golds and world records, and a campfire banner on the Celeste wiki. Your choice is remembered; the falling snow stops if your system asks for reduced motion.

The Celeste logo and art belong to the game's creators and are not covered by this project's license; see [assets/celeste](assets/celeste/README.md). This is an unofficial fan tool.

![Celeste theme](docs/theme-celeste.png)

## During a run

While a run is in progress, a strip at the top of the page shows the time, the current split, how far ahead or behind your PB you were at the last split, the best possible time (your time so far plus your golds for the rest) and whether a PB is still possible.

## Sessions

**Your sessions** groups attempts that are less than 2 h apart: for each one, the date, length, attempts, finished runs, best and average time, and a ★ when you set a PB.

## Levels

The **Levels** tab gives each level (each segment of your splits) its own chart, like the one for your runs: every try at that level is a dot, your gold at the time steps down in gold each time you beat it, and your rolling average is in blue. Each chart says whether your last tries are faster or slower than your average, how many golds you set and when, and shows your gold, PB split, average, tries and resets there. A table at the top lists every level and jumps to its chart, and the headline names the level where you're improving most. Click a dot from a finished run to open that run. With subsplits, levels are grouped under their section. Period and average window apply here too.

![Levels preview](docs/levels.png)

## Comparing with friends

The **Compare** tab puts you side by side with your friends, for the same game and category: PB, sum of best, average, median, consistency, finished runs and attempts (the best of each column in gold), every segment (golds, averages or resets, with who owns the most best golds), and everyone's PB over time on one chart.

To add a friend, either:
- drop their `.lss` file with **Add a friend**, or
- have them click **Export my card**, type their name and send you the text (it starts with `SLS1.` and is short enough for a chat message), or the `.json` file; you add it with **Paste a card** or **Add a friend** (a Discord `message.txt` works too). A card holds their stats and how their PB improved, not their whole `.lss`.

Click a name to rename it. Friends are remembered in your browser, and nothing is sent anywhere. Cards are checked when they're added: anything that isn't a number or a short text is dropped.

## Hiding a run

A misclick or an extra split can leave a fake run (and a fake gold) in your stats. In the run details, **Hide this run** takes it out: golds and PB it held go back to your best remaining times. It stays hidden after LiveSplit saves your splits, and **Show them again** brings hidden runs back. Your `.lss` file is never modified.

## Clearing your stats

**Clear stats**, at the bottom of the timer panel, makes every stat start from zero: runs, PB, golds, averages and resets. It asks twice: once to continue, then you type `RESET`. Your `.lss` file is never modified: the dashboard just ignores the attempts made before that moment, and **Restore the full history** brings them back.

## Wiki

The **Wiki** tab shows the speedrun.com world records for the game of your loaded file: every full-game category and every level, with the runner, the date and the video. It puts your gold next to each level WR (when your segment names match the levels), shows where the gap is the biggest, and gives tips based on your own stats.

- **Celeste**: chapter records (Clear, with dash; Farewell without Farewell Skip) are saved in the page, so they show even offline; **Refresh** fetches the latest ones.
- **Any other game**: the records are looked up live on speedrun.com. This needs the exe, GitHub or a local copy of the page: some sandboxed previews can't reach speedrun.com.

With subsplits (`-Name` segments closed by a `{Chapter}Name` segment), a level is compared to your best run through the whole section, not to one subsplit. The big record at the top follows your `.lss` category (Any%, All Red Berries…).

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

The program checks that LiveSplit is running the splits of your file: if you open another game or category in LiveSplit, those runs aren't counted and the page says why. If the `.live.json` can't be written, runs stay in memory and the page warns you. When LiveSplit stops answering (often because a window is open in it), the badge says so instead of "not connected".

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
- A run finished but timed only in the other method (for example before you set up load removal) counts as finished, not as a reset.
- Files you drop on the page are kept in the browser's IndexedDB, so big `.lss` files are still there next time.
- The local dashboard only answers requests addressed to `localhost`, so other websites can't read your splits through it.

## Tests

```bash
python -m unittest discover -s tests -v
```

```bash
node tests/page_test.js
```

```bash
node tests/live_e2e_test.js
```

The first runs the Python tests (stats, live recording against a fake LiveSplit server, game time detection, runs picked up late, other splits, storage errors, duplicate removal, the local web server). The second opens the dashboard in Chromium with [Playwright](https://playwright.dev) and checks the numbers it shows, the level charts, the cards, hiding runs, subsplits, storage and time zones. The third runs the real live program against a fake LiveSplit and watches the page update. They use `tests/fixtures/sample.lss`, a small file whose results are worked out by hand, and run on GitHub for every push (`.github/workflows/tests.yml`), the Python tests also on Python 3.8.

## Releasing

The exe is rebuilt by GitHub Actions (`.github/workflows/exe.yml`) whenever the program changes on `main`. To publish a new version, change the number in `VERSION` (for example `1.2.0`) and push: the `v1.2.0` release is created with the new exe and its SHA-256 checksum (in the release notes and in `StatsLiveSplit.exe.sha256`). To check a download on Windows: `Get-FileHash StatsLiveSplit.exe`.

## Files

| File | Role |
|---|---|
| `livesplit_live.py` | follows LiveSplit live and serves the dashboard (also the exe's source) |
| `livesplit-stats.html` | the dashboard (also works on its own, by drag and drop) |
| `index.html` | redirects to the dashboard (for GitHub Pages) |
| `start.bat` | Windows launcher (with Python installed) |
| `livesplit_stats.py` | one-off report: summary, dashboard and CSV export |
| `assets/icon.ico` | exe icon |
| `assets/celeste/` | art of the Celeste theme (not under the MIT license) |
| `tools/embed_celeste.py` | embeds that art into the page |
| `.github/workflows/exe.yml` | tests, builds and publishes StatsLiveSplit.exe |
| `.github/workflows/tests.yml` | runs the tests on every push |
| `tests/` | Python tests, browser test, end-to-end live test and the sample `.lss` |
| `VERSION` | number of the current release (also used for update checks) |
| `LICENSE` | MIT license |

---

## Français

Toutes tes runs LiveSplit en un coup d'œil : PB, sum of best, moyenne, médiane, pires runs, régularité, temps perdu par segment, endroits où tes runs meurent, et un graphique par niveau avec ses golds. Le tableau de bord se met à jour tout seul à chaque fin de run ou reset, te dit pendant une run si un PB est encore possible, te compare à tes potes, et un wiki te compare aux records du monde de speedrun.com. Disponible en français et en anglais. Libre et gratuit ([licence MIT](LICENSE)).

### Le plus simple : StatsLiveSplit.exe

1. Télécharge **StatsLiveSplit.exe** dans les [Releases](../../releases/latest). Pas besoin d'installer Python.
2. Dans LiveSplit : clic droit → **Control → Start TCP Server**.
3. Double-clique sur **StatsLiveSplit.exe**. La première fois, choisis ton fichier `.lss` : il s'en souviendra.
4. La page s'ouvre et se met à jour à chaque fin de run ou reset. Laisse la fenêtre noire ouverte pendant que tu joues.

Pour changer de fichier, glisse un autre `.lss` sur l'exe. Si Windows affiche « Windows a protégé votre ordinateur » (le programme n'est pas signé) : **Informations complémentaires → Exécuter quand même**.

La langue suit celle de Windows (français ou anglais). Change-la avec les boutons **EN / FR** de la page, ou lance le programme avec `--lang fr` ou `--lang en` (c'est retenu).

Quand une nouvelle version sort, la fenêtre noire et la page te le disent, avec un lien pour la télécharger.

### Thèmes

Le menu à côté de la langue choisit l'apparence : **auto** (suit ton système), **clair**, **sombre**, ou **Celeste** : une nuit sur la montagne avec des étoiles, de la neige qui tombe et des titres en pixels, le logo et l'aurore du jeu dans l'en-tête, Madeline au pied du chrono, des fraises sur tes PB et les golds de tes niveaux, des cœurs de cristal sur les golds et les records, et une bannière au feu de camp dans le wiki Celeste. Ton choix est retenu ; la neige s'arrête si ton système demande moins d'animations.

Le logo et les images de Celeste appartiennent aux créateurs du jeu et ne sont pas couverts par la licence du projet ; voir [assets/celeste](assets/celeste/README.md). C'est un outil de fan, non officiel.

### Pendant une run

Pendant une run, un bandeau en haut de la page montre le temps, le split en cours, ton avance ou ton retard sur le PB au dernier split, le meilleur temps possible (ton temps actuel plus tes golds pour la suite) et si un PB est encore possible.

### Sessions

**Tes sessions** regroupe les tentatives à moins de 2 h d'écart : pour chacune, la date, la durée, les tentatives, les runs finies, la meilleure, la moyenne, et une ★ quand tu as battu ton PB.

### Niveaux

L'onglet **Niveaux** donne à chaque niveau (chaque segment de tes splits) son propre graphique, comme celui de tes runs : chaque passage sur ce niveau est un point, ton gold du moment descend en doré à chaque fois que tu le bats, et ta moyenne glissante est en bleu. Chaque graphique dit si tes derniers passages sont plus rapides ou plus lents que ta moyenne, combien de golds tu as battus et quand, et montre ton gold, ton temps dans le PB, ta moyenne, tes passages et tes resets à cet endroit. Un tableau en haut liste tous les niveaux et mène à leur graphique, et le titre nomme le niveau où tu progresses le plus. Clique sur un point d'une run finie pour ouvrir cette run. Avec des subsplits, les niveaux sont regroupés par section. La période et la moyenne choisies s'appliquent ici aussi.

### Se comparer à ses potes

L'onglet **Comparer** te met côte à côte avec tes potes, pour le même jeu et la même catégorie : PB, sum of best, moyenne, médiane, régularité, runs finies et tentatives (le meilleur de chaque colonne en doré), chaque segment (golds, moyennes ou resets, avec qui détient le plus de meilleurs golds), et les PB de chacun au fil du temps sur un même graphique.

Pour ajouter un pote :
- glisse son fichier `.lss` avec **Ajouter un pote**, ou
- il clique sur **Exporter ma carte**, tape son nom et t'envoie le texte (il commence par `SLS1.` et tient dans un message), ou le fichier `.json` ; tu l'ajoutes avec **Coller une carte** ou **Ajouter un pote** (un `message.txt` de Discord marche aussi). Une carte contient ses stats et la progression de son PB, pas tout son `.lss`.

Clique sur un nom pour le changer. Les potes sont retenus dans ton navigateur, et rien n'est envoyé nulle part. Les cartes sont vérifiées à l'ajout : tout ce qui n'est pas un nombre ou un court texte est écarté.

### Masquer une run

Une fausse manip ou un split en trop peut laisser une fausse run (et un faux gold) dans tes stats. Dans le détail de la run, **Masquer cette run** la retire : les golds et le PB qu'elle détenait reviennent à tes meilleurs temps restants. Elle reste masquée après une sauvegarde dans LiveSplit, et **Tout réafficher** fait revenir les runs masquées. Ton fichier `.lss` n'est jamais modifié.

### Vider les stats

**Vider les stats**, en bas du panneau du chrono, fait repartir toutes les stats de zéro : runs, PB, golds, moyennes et resets. Il demande deux fois : une fois pour continuer, puis il faut taper `RESET`. Ton fichier `.lss` n'est jamais modifié : le tableau de bord ignore simplement les tentatives faites avant ce moment, et **Restaurer tout l'historique** les fait revenir.

### Wiki

L'onglet **Wiki** montre les records du monde speedrun.com du jeu de ton fichier : chaque catégorie complète et chaque niveau, avec le runner, la date et la vidéo. Il met ton gold à côté de chaque WR de niveau (quand le nom de tes segments correspond), montre où l'écart est le plus grand et donne des conseils tirés de tes propres stats.

- **Celeste** : les records des chapitres (Clear, avec dash ; Farewell sans Farewell Skip) sont enregistrés dans la page et s'affichent même hors ligne ; **Actualiser** va chercher les plus récents.
- **Tous les autres jeux** : les records sont cherchés en direct sur speedrun.com. Il faut l'exe, GitHub ou une copie locale de la page : certains aperçus isolés n'ont pas accès à speedrun.com.

Avec des subsplits (des segments `-Nom` fermés par un segment `{Chapitre}Nom`), un niveau est comparé à ta meilleure run sur toute la section, pas à un seul subsplit. Le grand record en haut suit la catégorie de ton `.lss` (Any%, All Red Berries…).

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

Le programme vérifie que LiveSplit court bien les splits de ton fichier : si tu ouvres un autre jeu ou une autre catégorie dans LiveSplit, ces runs ne sont pas comptées et la page dit pourquoi. Si le `.live.json` ne peut pas être écrit, les runs restent en mémoire et la page te prévient. Quand LiveSplit ne répond plus (souvent parce qu'une fenêtre y est ouverte), la pastille le dit au lieu d'afficher « non connecté ».

**Sans rien lancer :** ouvre `livesplit-stats.html` dans ton navigateur et glisse ton `.lss` dessus. Le fichier est lu dans le navigateur, rien n'est envoyé.

**En ligne de commande :** `python livesplit_stats.py "ton fichier.lss"` affiche un résumé et écrit `report.html` (le tableau de bord avec ton fichier déjà chargé) plus `runs.csv` et `segments.csv` dans `<ton fichier>_stats/`.

### Bon à savoir

- LiveSplit n'écrit l'historique dans le `.lss` que quand tu sauvegardes tes splits (clic droit → **Save Splits**). Le mode direct, lui, voit toutes les runs.
- Les tentatives effacées par « Clean history » dans LiveSplit ne sont plus dans le fichier.
- Si deux splits arrivent à moins de 0,2 s d'écart, le mode direct ne voit que le second : le premier segment est alors compté comme sauté.
- Une run vue en direct est reconnue dans le `.lss` grâce à ses temps (à 0,02 s près) et à un départ à moins de 15 minutes : un décalage d'horloge entre ton PC et LiveSplit ne crée donc pas de doublon.
- Une run finie mais chronométrée seulement dans l'autre méthode (par exemple avant que tu règles le load removal) compte comme finie, pas comme un reset.
- Les fichiers glissés sur la page sont gardés dans l'IndexedDB du navigateur : même les gros `.lss` sont encore là la fois suivante.
- Le tableau de bord local ne répond qu'aux requêtes adressées à `localhost` : d'autres sites ne peuvent pas lire tes splits à travers lui.

### Tests

`python -m unittest discover -s tests -v` lance les tests Python, `node tests/page_test.js` ouvre le tableau de bord dans Chromium pour vérifier ce qu'il affiche, et `node tests/live_e2e_test.js` fait tourner le vrai programme direct face à un faux LiveSplit en regardant la page se mettre à jour. Tout tourne sur GitHub à chaque push, les tests Python aussi sous Python 3.8.

### Publier une version

L'exe est reconstruit par GitHub Actions à chaque changement du programme sur `main`. Pour publier une nouvelle version, change le numéro dans `VERSION` (par exemple `1.2.0`) et pousse : la release `v1.2.0` est créée avec le nouvel exe et sa somme SHA-256 (dans les notes de la release et dans `StatsLiveSplit.exe.sha256`). Pour vérifier un téléchargement sous Windows : `Get-FileHash StatsLiveSplit.exe`.
