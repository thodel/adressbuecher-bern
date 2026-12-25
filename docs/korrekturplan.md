# Korrekturplan nach den Stichproben (Stand 21.12.2026)

Grundlage: alle Stichproben in `data/review/weekly_*.csv` (2 480 Einträge, 348 mit Fehlern) und die frische Stichprobe
1899 (`weekly_1899_nachbesserung.csv`). Für jeden Fehler mit «gelesen X, Druck Y» ist geprüft, ob er in den heutigen Daten
noch steht: 139 stehen noch, 49 sind durch Regeln seit der Stichprobe behoben, 16 sind unklar, 153 sind nicht in dieser
Form notiert (vor allem 1860–1877: «Feld», «Lesung»).

Regel für alle Schritte wie bisher: Eine Korrektur kommt nur in die Daten, wenn sie am Seitenbild geprüft ist; jede
Änderung steht in `qa_flags`; jede Regel bekommt einen Test, und eine Gegenprobe zeigt, dass der Test ohne die Regel fehlschlägt.

## Was noch steht, nach Art

| Art | Beispiele aus den Stichproben | Wie viele Zeilen betroffen sind |
|---|---|---|
| Firmenzusatz im falschen Feld | «Ls. & Cie» als Vorname, «i. F. Röthlisberger & Comp.» als Zivilstand, «eidgen.» als Beruf (gedruckt «Münzstätte, eidgen.») | 933 Zeilen mit «&» im Vornamen (noch nicht am Bild gezählt) |
| Seltene Verlesung eines häufigen Namens | Grümig/Grünig, Stammlinger/Stamminger, Tbomann/Thomann, Kretzcmeyer/Kretczmeyer | Suche «höchstens 3-mal gelesen, ein Buchstabe neben einer mindestens 30-mal häufigeren Form»: 1 542 Namensformen in 2 368 Zeilen; nach Augenschein etwa die Hälfte echte Verlesungen, der Rest andere Namen (Dubuis/Dubois, Ronchi/Roschi) |
| Seltene Verlesung einer häufigen Strasse | Falkenhönew./Falkenhöhew., Schiffslabe/Schifflaube, Bühlststrasse, Lorrainestrass e | gleiche Suche: 1 342 Strassenformen in 1 829 Zeilen, viele davon nur Punkt oder Leerzeichen (keine Fehler) |
| Wiederholte Verlesung (mehr als 3-mal) | Neuenchwander (6), Opplinger/Opplicher/Oppiger (87), Walhard (55), Aberhalden (44), Wasserwerksgasse (721, Druck teils «Wasserwerkgasse») | etwa 25 Formen aus den Stichproben; die Suche oben findet sie nicht |
| Angeglichene Schreibweise | Architect/Architekt, Posamentier/Posamenter, Drogist/Droguist, Magazinier/Magaziner, Aushilfe/Aushülfe, Feinwäscherin/Feinwascherin | Tausende: das Modell schreibt das Wort so, wie es das Wort kennt; welche Form gedruckt ist, wechselt von Band zu Band |
| Langes s in den Fraktur-Bänden | «Probſt», «Joſ.», «Inſeli» | 2 027 Zeilen 1861–1879, sonst steht dort überall «s» |
| Rubrik | «Wein- u. Liqueurhandlungen.» (Kolumnentitel ohne s, Überschrift mit), «Mineralwasserhandlungen» statt «-fabrikanten» | 6 Einzelfälle |

Nicht als Fehler behandelt: «Privatiére» mit Akut statt Gravis (Druckvariante), «Metzergasse» (Druckfehler, das Buch
schreibt sonst Metzgergasse), «Langnauerweg» (die Stichprobe irrt, die Strasse heisst Langmauerweg).

## Stand

- Schritt 1 umgesetzt (21.12.2026, `convert.fix_misplaced`, 1 250 Zeilen): Zusatz zum Namen («Alkoholverwaltung, eidg.», 2 am
  Bild geprüft), Titel doppelt im Beruf, Firma im Zivilstand. «& Cie» im Vornamen bleibt: die Stichproben haben das 6-mal als
  richtig und 2-mal als Fehler gezählt; die Daten folgen der Regel «im Vornamen steht, was zwischen Familienname und Beruf
  gedruckt ist», und VS braucht den Vornamen, um Firma und Person zu verbinden (README). Zwei Teilhaber mit je eigenem
  Vornamen («de Quervain, F., & Schneider, E.», 52 Zeilen) bleiben ebenso.
- Schritt 4 umgesetzt (`convert.fix_long_s`, 2 672 Zeilen).
- Schritt 3, erstes Paket (21.12.2026): 300 Stellen (150 Namen, 150 Strassen) von 3 012 am Bild. Verlesen: Namen 43 von
  150 (29 %, davon 18 eine dritte Form), Strassen 86 von 150 (57 %); 128 Einträge berichtigt (`data/review/seltene_formen.csv`,
  `convert.rare_forms`). Nach der Drittel-Regel lohnen weitere Pakete nur für Strassen (rund 1 000 offene Stellen,
  hochgerechnet etwa 570 Fehler); für Namen nicht (rund 1 700 Stellen, etwa 490 Fehler bei 71 % richtigen).
- Rubriken über den Spaltenwechsel (22.12.2026): Die 738 Berufseinträge ohne Rubrik (1862–1879) stehen in 60 Lücken
  oben in der rechten Spalte; alle 60 am Bild geprüft (`data/review/rubrik_spalte.csv`), jede setzt die Rubrik der linken
  Spalte fort. `carry_heading` setzt sie nun («rubrik_spalte»), ausser die Lücke fängt das Alphabet neu an. Dazu
  1865-berufe-172-040 «Barometerfabrikant.» statt des Verweises darunter. «Kammacher» steht in allen 22 Bänden 1860–1895 gedruckt «Kammmacher» (Rubrik je Band am Bild, `data/review/kammmacher.csv`;
  Beruf und «Witwe des …» an vier Stellen), seit 25.12.2026 berichtigt: 143 Zeilen (`WORD_AT_IMAGE`, `HEADING_AT_IMAGE`).
- Schritt 6, Messung (22.12.2026, `data/review/messung_<Band>.csv`): je 80 neue Einträge (Seed 20261222, ohne die
  Einträge früherer Stichproben), gleiche Regeln. 1867: 66/80 (vorher 66/80), 1899: 66/80 (vorher 70/80), 1910: 66/80
  (vorher 68/80). Kein messbarer Unterschied: bei 80 Einträgen liegt die Streuung bei rund ±4, und die Schritte 1–5 betrafen
  je Band nur wenige Prozent der Zeilen. Die verbleibenden Fehler (42 in 240 Einträgen) sind vor allem: Firmenzusatz oder
  Klammerzusatz fehlt in den Feldern (9), Familienname verlesen (10, oft einmal im Kopfeintrag und dann vererbt),
  Rubrik (6), Beruf verlesen oder im falschen Feld (8). Neu gefunden: in den Fraktur-Bänden 1862–1879 haben 738
  Berufseinträge keine Rubrik (1867-berufe-227-039 bis -063 «Milch- u. Butterhändler.», Rubrik über den Spaltenwechsel).
- Schritt 5 umgesetzt (21.12.2026, `ENTRY_AT_IMAGE`, 132 Zeilen): fünf Rubriken standen über einem Teil der vorigen
  Rubrik, am Bild abgegrenzt: 1893 «Comestibleshandlungen» → Colonialwarenhandlungen (31), 1901 «Buchdruckerei-Utensilien»
  → Buchdruckereien (28), 1906 «Büchsenmacher» → Buch-, Verlags- u. Kunsthandlungen (25), 1910 «Kaffee-Extrakt-Fabrik» →
  Inkassobureaus (2) und Kaffee- und Küchliwirtschaften (37), 1910 «Mineralwasserhandlungen» → Mineralwasserfabrikanten (9).
  1899 «Liqueurhandlungen»/«Liqueurshandlungen» bleibt (Kolumnentitel und Überschrift verschieden, Auslegungsfall).
- Schritt 3, Strassen vollständig (21.12.2026, Entscheid Tobias «nur Strassen»): die übrigen 1 009 Strassenstellen in fünf
  Paketen am Bild: 427 häufige Form, 100 dritte Form, 449 so gedruckt, 33 unklar; 521 berichtigt (3 dritte Formen
  verworfen). Namen bleiben beim ersten Paket.
  Nebenbefund: in 1861-berufe-171 sind die Einträge 085–093 um einen verschoben (Lesung vermengt), eigens zu prüfen.
- Schritt 2 umgesetzt (21.12.2026, `convert.WORD_AT_IMAGE`, 2 746 Zeilen): 41 Formen aus der Kandidatensuche, je bis 10
  Stellen am Bild (318 Stellen, 316 wie vermutet, 2 nahe daran), Liste in `_work/bern_1899/wort/pruef_*.csv` (lokal).

## Schritte

1. **Firmenzusätze in die richtigen Felder** (Regel in `convert.py`). «& Cie», «& Comp.», «& Sohn» und ein zweiter
   Teilhaber gehören zum Familiennamen der Firma, der Eintrag wird `firma`, wie bei `fix_firm_tail`. Erst die 933 Zeilen
   nach Mustern ordnen, je Muster 5 am Bild prüfen, dann die Regel. Dazu die Einzelfälle «eidgen.» (Teil des
   Institutionsnamens) und «Professor» doppelt in Titel und Beruf.

2. **Wiederholte Verlesungen** (rund 25 Formen aus den Stichproben). Je Form alle Stellen auflisten, bei mehr als
   10 Stellen 10 zufällige am Bild prüfen. Was durchgehend falsch ist, kommt in `WORD_AT_IMAGE`; was nur teilweise falsch ist
   (Wasserwerksgasse), je Eintrag in `ENTRY_AT_IMAGE`.

3. **Seltene Verlesungen bei Namen und Strassen** (die grosse Menge). Kandidaten wie oben suchen, ohne reine Punkt- und
   Leerzeichenvarianten, und in Paketen zu 300 Stellen von Subagenten am Bild prüfen lassen (Ausschnitt mit
   `_work/bern_1899/crop.py`, Urteil «Druck = gelesen», «Druck = häufige Form» oder «etwas anderes»). Bestätigte
   Namen kommen je Eintrag in `ENTRY_AT_IMAGE`, nicht als Wortliste, weil dieselbe Form anderswo ein echter Name sein kann.
   Bestätigte Strassen kommen in `STREET_AT_IMAGE` je Band. Umfang: rund 3 200 Stellen, also etwa 11 Pakete; zuerst ein
   Paket, um zu sehen, wie viele Kandidaten echte Fehler sind. Lohnt es sich nicht (unter einem Drittel), bleibt es bei
   diesem einen Paket.

4. **Langes s** in den Fraktur-Bänden in allen Feldern und im Text zu «s» (die Lesungen in `data/gemini/` bleiben).
   Das ist eine Angleichung, keine Verlesung; die anderen 98 % der Fraktur-Zeilen haben schon «s». ß bleibt, es ist gedruckt.

5. **Rubriken**: die 6 Einzelfälle am Bild prüfen und in `ENTRY_AT_IMAGE` oder in die Rubrikregeln.

6. **Messen**: nach den Schritten 1–3 je eine frische Stichprobe von 80 in drei Bänden (ein Fraktur-Band, 1899, 1910),
   gleiche Regeln wie bisher, und mit den alten Werten vergleichen. Danach VS neu pinnen.

## Entschieden (21.12.2026, Tobias)

- **Angeglichene Schreibweise:** nicht korrigieren; im README als bekannte Abweichung genannt, in Stichproben ab jetzt in
  `getrennt` vermerkt, nicht als Fehler (scripts/weekly/TASK.md).
- **Langes s:** angleichen (Schritt 4, umgesetzt: `convert.fix_long_s`).

## Offen

- **Umfang von Schritt 3:** nur das erste Paket und dann entscheiden, oder gleich alle Pakete.
