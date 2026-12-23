# Kartenscanner v2 – drucken und zusammenbauen

[English](PRINTING.md)

Die Idee, Karten über eine Rampe in einen Schacht zu schieben, stammt vom ScryScanner auf MakerWorld. Diese Halterung ist komplett neu konstruiert und enthält keine Dateien davon.

Alle Teile drucken **ohne Stützmaterial**. Neu erzeugen nach Maßänderungen: `.venv\Scripts\python hardware\scanner_v2.py`

| Teil | Datei | Lage auf dem Bett | Geschätzt |
|---|---|---|---|
| Unterteil | `unterteil.stl` | so wie es ist, Boden unten | ca. 150 g |
| Säule (2×) | `saeule.stl` | **liegend**, eine Achteckfläche unten | ca. 12 g je Säule |
| Handyplatte | `platte.stl` | Plattenboden unten, Rand und Block zeigen nach oben | ca. 45 g |
| Einsatz für Karten ohne Hülle | `einsatz_ohne_huelle.stl` | so wie er ist | ca. 20 g |

`kartenscanner_v2.3mf` enthält Unterteil, beide Säulen und die Platte fertig verteilt für ein 256er-Bett (knapp, 252 mm breit). Den Einsatz druckst du extra, er passt nicht mehr mit drauf.

Laut Bambu Studio (P2S, 0,2 mm, 3 Wände, 15 % Gitter, ohne Stützen) brauchen Unterteil, Platte und beide Säulen zusammen 223 g und 6,5 Stunden. Die Werte je Teil sind daraus geschätzt. Zum Vergleich: Die alte Handyplatte brauchte mit Stützmaterial 170 g.

## Slicer-Einstellungen

- Schichthöhe 0,2 mm, Stützen **aus**
- Unterteil und Platte: 3 Wände, 10–15 % Füllung (Gyroid oder Grid)
- Säulen: 4 Wände, 25 % Füllung. Liegend gedruckt laufen die Schichten der Länge nach, deshalb brechen sie nicht mehr quer durch.
- Die Platte ist 178 mm lang und passt damit auch auf 180er-Betten (A1 mini), dann allein gedruckt.

## Zusammenbau

1. **Magnete (10 × 2 mm)**, 8 Stück: je einer unten in die beiden Schächte des Unterteils, in beide Enden jeder Säule, oben in die beiden Löcher der Platte und hinten in die beiden Säulenfächer. Mit einem Tropfen Sekundenkleber fixieren.
   **Polung vorher prüfen:** Säulenende und Gegenstück müssen sich anziehen. Am einfachsten setzt du zuerst die Magnete in Unterteil und Platte, legst den Säulenmagneten auf den eingeklebten Magneten (er dreht sich von selbst richtig herum), markierst die Oberseite mit Edding und klebst ihn so ein.
2. Säulen in das Unterteil stecken, Platte oben aufsetzen. Die Säulen haben jetzt 0,25 mm Spiel pro Seite (vorher 0,07 mm) und gehen leicht rein und raus. Die Magnete halten alles zusammen.
3. iPhone mit dem Bildschirm nach oben einlegen, die Kamera zeigt zu den Säulen.
4. In der Handyseite einmal auf **Einstellungen › Rahmen finden** tippen, mit einer Karte im Schacht.

## Säulen verstauen

Links und rechts unten im Unterteil ist je ein Fach für eine Säule. Säule vorne einschieben, bis der Magnet hinten sie festhält. Zum Herausnehmen das Säulenende in der Mulde vorne mit dem Finger nach vorne ziehen. Stößt die Säule hinten ab statt zu halten, steck sie andersherum ein. Den Magneten im Fach klebst du am besten so ein, dass er das untere Säulenende anzieht. Die Platte legst du zum Transport einfach oben auf den Schacht.

Die Seitenleisten machen das Unterteil 109 statt 78 mm breit. Dadurch steht der 17 cm hohe Turm auch stabiler.

## Welche Farbe?

- **Unterteil:** matt und in einer Farbe, die sich von deinen Kartenrändern und Hüllen abhebt. Am sichersten ist mattes **Grau**. Schwarz ist schlecht, wenn du schwarze Hüllen oder Magic-Karten mit schwarzem Rand scannst, weil „Rahmen finden“ dann den Kartenrand nicht mehr vom Boden unterscheiden kann. Kein Silk- oder Glanz-PLA, das spiegelt das Licht in die Kamera.
- **Säulen und Platte:** egal, Schwarz ist gut. Die Säulen am besten aus normalem PLA, nicht aus Silk (Silk ist spröder).

## Karten mit und ohne Hülle

- Der Schacht ist innen 71 × 97 mm groß. Darin haben Karten in normalen und in doppelten Hüllen Platz.
- Für Karten **ohne Hülle** legst du den Einsatz in den Schacht. Dann liegen sie immer an derselben Stelle. Danach einmal „Rahmen finden“ tippen.
- Die Rampenkante liegt 50 mm über dem Boden. So hoch darf der Stapel werden, das sind etwa 70 gehüllte Karten. Danach den Stapel über die Griffmulden herausnehmen.

## Was ich geändert habe und warum

1. **Bruch der Säulen:** Vorher waren die Säulen rund, stehend gedruckt und saßen mit 0,07 mm Spiel stramm im Loch. Beim Abziehen brachen sie zwischen zwei Schichten. Jetzt sind sie achteckig, liegend gedruckt (Schichten längs) und haben 0,25 mm Spiel. Halt geben die Magnete statt Klemmen. Das Achteck verdreht sich außerdem nicht und hat oben keine Fläche, die Stützen braucht.
2. **Kein Stützmaterial:** Es gibt nur noch senkrechte Wände, 45°-Schrägen und kurze Decken (8-mm-Löcher, Achteck-Decken). Unter der Rampe bleibt das Modell voll, das füllt der Slicer mit dünner Füllung. Die Platte liegt flach auf dem Bett, Rand und Säulenblock wachsen nach oben.
3. **Weniger Material:** Die Platte ist ein 3-mm-Boden mit einem 6-mm-Rand ums Handy. Der Rand führt das Handy und macht die Platte steif wie ein U-Profil. Unter der Handymitte ist ein Fenster ausgespart. Vorne steht das Handy 20 mm frei über, so wird die Platte kürzer.
4. **Gehüllte Karten:** Der Schacht ist größer, für Karten ohne Hülle gibt es den Einsatz.
5. **Gleiche Kamerahöhe:** Die Linse liegt wie beim Original 171 mm über dem Schachtboden und genau über der Schachtmitte. Zoom und Schärfe bleiben also so, wie sie jetzt funktionieren.

## Weitere Ideen (noch nicht eingebaut)

- **Seitliches Licht mit LED-Filament** (die biegsamen COB-Leuchtfäden): in Nuten an den Schachtwänden, flach von der Seite auf die Karte. Dann spiegelt die Hülle nicht mehr in die Kamera und das Handylicht kann aus bleiben. Nur weißes Licht ist sinnvoll, farbiges Licht verfälscht die Kartenfarben und verschlechtert die Erkennung. Für die Nuten brauche ich Länge, Breite und Spannung des Fadens.
- **Ausgabefach:** Eine zweite Rampe hinten, über die gescannte Karten in ein Fach dahinter rutschen. Dann scannt man ohne Stapelgrenze, das ist aber mehr Druck.

## Annahmen, die ich nicht prüfen konnte

- Handy-Maße, Linsenlage und 0,6 mm Spiel stammen von der ersten Platte. Die passte perfekt.
- Hüllen bis 68 × 94 mm. Wenn deine größer sind, `BIN_W`/`BIN_L` im Skript erhöhen.
- 0,25 mm Spiel ist ein guter Wert für die meisten Drucker. Ist es bei dir zu locker oder zu stramm, `FIT` im Skript ändern.
