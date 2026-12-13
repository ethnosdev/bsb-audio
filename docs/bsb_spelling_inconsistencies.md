# BSB Proper Noun Spelling Inconsistencies Report

Cross-referenced against `/Users/suragch/Dev/ethnosdev/bsb/database_builder/bsb_tables/bsb_tables.tsv` (`WLC / Nestle Base`, `Str Heb`, `VerseId`, and `footnotes`).

These items exclude:
- **True Hebrew/Aramaic text variances** (e.g., `Sabtah`/`Sabta`, `Peruda`/`Perida`, `Bazluth`/`Bazlith`, `Harbona`/`Harbonah`, `Jerusha`/`Jerushah`, `Tabeel`/`Tabeal`, `Nahalal`/`Nahalol`).
- **Textual/manuscript variants documented in BSB footnotes** (e.g., `Obal`/`Ebal` in 1 Chr 1:22, `Deuel`/`Reuel` in Num 2:14, `Ahimelech`/`Abimelech` in 1 Chr 18:16, `Elishua`/`Elishama` in 1 Chr 3:6, `Ahaziah`/`Azariah` in 2 Chr 22:6).
- **Intentional disambiguations for unrelated people/places** (e.g., `Saul`/`Shaul`, `Samuel`/`Shemuel`, `Cain`/`Kain`, `Jared`/`Jered`, `Balaam`/`Bileam`, `Jephthah`/`Iphtah`, `Ezekiel`/`Jehezkel`, `Simeon`/`Shimeon`, `Hezekiah`/`Hizkiah`, `Babylon`/`Babel`).

---

## 1. Same Person / Same Place / Same Book Inconsistencies (Highest Priority)

| Strong's | Original Hebrew | Spellings in BSB | Exact Verses & Notes |
|---|---|---|---|
| `H501` | `אֶלְעָשָׂה` | **`Elasah`** vs **`Eleasah`** | **Parallel genealogies of the exact same descendant of Saul:** `1 Chr 8:37` uses **`Eleasah`** (`אֶלְעָשָׂ֥ה`), while `1 Chr 9:43` (and `1 Chr 2:39–40`, `Ezra 10:22`) uses **`Elasah`** (`אֶלְעָשָׂ֥ה`). |
| `H3111` | `יוֹיָדָע` | **`Joiada`** vs **`Jehoiada`** | **Same book / same person (son of Eliashib):** `Neh 3:6; 12:10, 11, 22` spell `יוֹיָדָע` as **`Joiada`**, while `Neh 13:28` spells the exact same Hebrew `יוֹיָדָ֤ע` as **`Jehoiada`**. |
| `H8013` | `שְׁלֹמוֹת` | **`Shelomoth`** vs **`Shelomith`** | **Same book (`1 Chronicles`):** `1 Chr 23:9; 24:22` use **`Shelomoth`** (with a footnote noting *Shelomith* as a variant), whereas `1 Chr 26:25–26` switches to **`Shelomith`** even though the Hebrew in `26:25–26` is still `וּשְׁלֹמוֹת` / `שְׁלֹמ֣וֹת` (*Shelomoth*). |
| `H8092` | `שִׁמְעָא` | **`Shimea`** vs **`Shimei`** | **Same person (David’s brother):** `1 Chr 2:13` (and `3:5; 6:30, 39`) spells `שִׁמְעָא` as **`Shimea`**, whereas `1 Chr 20:7` spells the identical `שִׁמְעָ֖א` as **`Shimei`**. |
| `H7152` | `הַקְּרִיּוֹת` | **`Kerioth`** vs **`Kirioth`** | **Same chapter (`Jeremiah 48`):** `Jer 48:24` (`קְרִיּ֖וֹת`) and `Amos 2:2` (`הַקְּרִיּ֑וֹת`) use **`Kerioth`**, while `Jer 48:41` (`הַקְּרִיּ֔וֹת`) switches to **`Kirioth`**. |
| `H6762` | `צֵלַע` / `צֵלָע` | **`Zelah`** vs **`Zela`** | **Same Benjamite town:** `Josh 18:28` (`וְצֵלַ֡ע`) uses **`Zelah`**, while `2 Sam 21:14` (`בְּצֵלָ֗ע`) drops the trailing `h` to **`Zela`**. |
| `H2712` | `חוּקֹק` / `חוּקֹקָה` | **`Hukkok`** vs **`Hukok`** | **Same Levitical town:** `Josh 19:34` (`חוּקֹ֑קָה`, with directional `-ah`) uses double-`kk` **`Hukkok`**, while `1 Chr 6:75` (`חוּקֹק֙`) uses single-`k` **`Hukok`**. |

---

## 2. Identical Original Hebrew Transliterated Two Ways Across Books

| Strong's | Original Hebrew | Spellings in BSB | Exact Verses & Notes |
|---|---|---|---|
| `H3449` | `יִשִּׁיָּה` | **`Isshiah`** vs **`Isshijah`** | `1 Chr 7:3; 12:6; 23:20; 24:21, 25` use **`Isshiah`**, while `Ezra 10:31` spells the exact same Hebrew `יִשִּׁיָּ֛ה` as **`Isshijah`**. |
| `H3156` | `יִזְרַחְיָה` | **`Izrahiah`** vs **`Jezrahiah`** | `1 Chr 7:3` spells `יִֽזְרַֽחְיָ֑ה` as **`Izrahiah`**, while `Neh 12:42` spells `וְיִֽזְרַחְיָ֖ה` as **`Jezrahiah`**. |
| `H4708` | `מִצְפֵּה` / `מִצְפֶּה` | **`Mizpeh`** vs **`Mizpah`** | `Josh 11:8; 15:38; 18:26` and `1 Sam 22:3` (`מִצְפֵּ֣ה`) use **`Mizpeh`**, while `Jdg 11:29` uses **`Mizpah`** for the identical Hebrew `מִצְפֵּ֣ה`. *(Note: Mizpah in Benjamin/Gilead is usually `מִצְפָּה` `H4709`, making `Jdg 11:29` the lone `H4708` spelled `Mizpah`.)* |
| `H5798` | `עֻזָּא` | **`Uzzah`** vs **`Uzza`** | `2 Sam 6:3, 6, 7, 8` uses **`Uzzah`**, while `2 Ki 21:18, 26`, `1 Chr 8:7`, and `Ezra 2:49` use **`Uzza`** for the exact same `עֻזָּא`. |
| `H2900` | `טוֹבִיָּה` | **`Tobiah`** vs **`Tobijah`** | `Ezra 2:60` and throughout `Nehemiah` (`טוֹבִיָּ֖ה`) use **`Tobiah`**, while `Zech 6:10, 14` (`טוֹבִיָּ֖ה`) and `2 Chr 17:8` (`וְטֽוֹבִיָּ֛הוּ`) use **`Tobijah`**. |
| `H3082` | `יְהוֹנָדָב` | **`Jonadab`** vs **`Jehonadab`** | `2 Sam 13:5` and `Jer 35:8, 14, 16` spell `יְהוֹנָדָב` as **`Jonadab`**, while `2 Ki 10:15, 23` spells the identical `יְהוֹנָדָב` as **`Jehonadab`** (for the same Rechabite ancestor referenced in `Jer 35`). |
| `H3083` | `יְהוֹנָתָן` | **`Jonathan`** vs **`Jehonathan`** | `Judg 18:30`, `1–2 Samuel`, etc. spell `יְהוֹנָתָן` as **`Jonathan`**, while `2 Chr 17:8` spells the identical `וִֽיהוֹנָתָן֩` as **`Jehonathan`**. |
| `H3096` | `יַהְצָה` / `יַהַץ` | **`Jahaz`** vs **`Jahzah`** | `Num 21:23`, `Josh 13:18`, `Josh 21:36`, and `Judg 11:20` all have `יַהְצָה` (`-ah` ending) and render **`Jahaz`**, while `1 Chr 6:78` and `Jer 48:21` have the same `יַהְצָה` and render **`Jahzah`** *(documented in BSB footnotes as a variant)*. |
| `H3273` | `יְעִיאֵל` / `יְעוּאֵל` | **`Jeiel`** vs **`Jeuel`** | `1 Chr 9:35` and `1 Chr 11:44` have Ketiv/WLC `יְעוּאֵל` and render **`Jeiel`**, whereas `2 Chr 29:13` has `וִיעוּאֵל` and renders **`Jeuel`**. |
| `H7316` | `רוּמָה` | **`Dumah`** vs **`Rumah`** | `Josh 15:52` has `וְרוּמָ֖ה` (*Rumah*) in WLC, rendered **`Dumah`** (following LXX/some MSS, without a footnote in `bsb_tables.tsv`), whereas `2 Ki 23:36` (`רוּמָֽה`) renders **`Rumah`**. |

---

## 3. Minor / Intentional Variants Also Worth Noting

- **`H682` (`Azel` vs `Azal`):** `1 Chr 8:37–38` (`אָצֵל`, descendant of Saul) → **`Azel`**, while `Zec 14:5` (`אָצַל`, pausal vowel for a place near Jerusalem) → **`Azal`**.
- **`H4586` (`Meunites` vs `Meunim`):** `1 Chr 4:41; 2 Chr 26:7` → **`Meunites`**, while `Ezra 2:50; Neh 7:52` (referring to a clan/family group among the temple servants) → **`Meunim`**.
- **`H8007` (`Salmon` vs `Salma`):** `1 Chr 2:11` (`שַׂלְמָא`) → **`Salmon`** (footnoted as following LXX / Ruth 4:20–21; Hebrew *Salma*), while `1 Chr 2:51, 54` (`שַׂלְמָא`, father of Bethlehem) → **`Salma`**.
- **`H4318` / `H4320` / `H4321` (`Micah` / `Mica` / `Micaiah`):** `Mica` in `Neh 11:17` (`מִ֠יכָה`) is footnoted as a variant in `Neh 12:35`; `Jer 26:18` renders `מִיכָיָה` (`H4320`) as **`Micah`** (to match the prophet Micah).
