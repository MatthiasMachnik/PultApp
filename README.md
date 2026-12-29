# PultApp 2

Uhr und Fernbedienung für das Mischpult Behringer X32, für Windows und Android.

**Achtung:** Ohne `--simulation` senden alle Knöpfe und Fader sofort an das echte
Pult, und die App fragt es ab dem Start regelmäßig ab.

## Was die App von sich aus sendet

Beim ersten Öffnen fragt die App nach der IP-Adresse des Mischpults. Sie wird nur auf
dem Gerät gespeichert. Ohne Adresse sendet die App nichts.

Danach fragt sie ab dem Start jede Sekunde diese 13 Werte ab. Die Abfragen enthalten
keinen Wert und ändern am Pult nichts. Beim Beenden hören sie auf.

| Abfrage | Inhalt |
| --- | --- |
| `/ch/01/mix/on` bis `/ch/06/mix/on` | Mute der sechs Mikros |
| `/dca/1/on`, `/dca/2/on`, `/dca/8/on` | Mute der Gruppen Prediger, Vocals und Stream |
| `/dca/1/fader`, `/dca/2/fader` | Fader der Gruppen Prediger und Vocals |
| `/-show/prepos/current` | Markierte Zeile in der Liste am Pult |
| `/-prefs/show_control` | Ob dort Cues, Scenes oder Snippets stehen |

Ist ein Monitor-Tab offen, kommen für diesen einen Monitor weitere Abfragen dazu, bei 16
gewählten Kanälen bis zu 35 pro Sekunde. Dazu wird beim Öffnen einmal je Kanal `type` gelesen.

| Abfrage | Inhalt |
| --- | --- |
| `/bus/11/mix/on`, `/bus/11/mix/fader` | Mute und Summe des Monitors |
| `/dca/7/on` | nur bei „Monitor Pult“: Mute seiner DCA-Gruppe |
| `/ch/01/mix/11/level`, `/ch/01/mix/11/on` | Pegel und Schalter je gewähltem Kanal |
| `/ch/01/mix/11/type` | Abgriff je gewähltem Kanal |

## Mikros

| Anzeige | Bedeutung |
| --- | --- |
| Grün | an |
| Rot | stumm |
| Orange | Kanal ist an, aber seine Gruppe ist stumm |
| Grau | noch unbekannt, der erste Klick schaltet stumm |
| Fragezeichen | vom Pult nicht bestätigt, zum Beispiel ohne Verbindung |

Die Fader stellen die DCA-Regler der Gruppen. Sie sind gesperrt, solange das Pult
nicht antwortet, und reagieren nicht auf das Mausrad. Ein Doppelklick
stellt sie auf 0 dB.

„Pult-Mikro“ unter den Tabs schaltet denselben Kanal 1 wie „Pult“ im Tab „Mikros“. Ist
die Gruppe „Prediger“ stumm, schaltet er ihre anderen Kanäle stumm und danach Kanal 1 und
die Gruppe an. Das geschieht erst, wenn das Pult die Mutes bestätigt hat.

## Cue

Der grüne Rahmen zeigt den Cue, der am Pult **markiert** ist. Nur das kann man beim
X32 abfragen, nicht den zuletzt geladenen Cue. Wählt jemand am Pult eine andere
Zeile aus, ohne sie aufzurufen, wandert der Rahmen trotzdem.

## Monitore

Je ein Tab für die Busse 11, 12 und 13. Zu sehen sind nur die gewählten Kanäle und ein leerer Platz
für den nächsten, insgesamt bis zu 16. Die Auswahl ist nur eine Einstellung der Ansicht. Sie wird auf dem Gerät gespeichert und ändert nichts am Pult. Die
Vorgaben stehen in `pultapp/show.py`.

Der Fader stellt den Pegel des Kanals in diesem Bus, der Knopf darunter schaltet ihn dort an
oder aus. Kanäle, die am Pult als Subgruppe (`GRP`) zugeordnet sind, haben keinen eigenen Pegel.
Ihr Fader ist gesperrt und zeigt „fest“.

## Konfiguration

Unter **Einstellungen > Konfiguration** stehen die IP-Adresse, bis zu sechs Mikros je Gruppe und
Bus und Name jedes Monitor-Tabs. Alles wird nur auf dem Gerät gespeichert. Die Vorgaben stehen in
`pultapp/show.py`. Andere Mikros ändern die Liste der Abfragen entsprechend.

„Pult-Mikro“ bleibt Kanal 1 und schaltet Kanal 2 und 3 auch dann stumm, wenn sie ausgeblendet sind.

## Einrichten

Benötigt Python 3.11 oder neuer. In diesem Ordner in PowerShell:

```powershell
py -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev,build]"
```

## Starten

```powershell
.venv\Scripts\python -m pultapp --simulation   # sendet nichts, auch keine Abfragen
.venv\Scripts\python -m pultapp                # steuert das echte Pult
```

In der Simulation steht „SIMULATION“ im Fenstertitel und unten im Fenster. Umschalten kann
man auch in der App unter **Einstellungen**. Sie merkt sich die Wahl für den nächsten Start.
Mit `--simulation` beginnt sie immer in der Simulation.

## Testen

```powershell
.venv\Scripts\python -m pytest
```

Die Tests nutzen ein simuliertes Pult auf dem eigenen Rechner. Senden an andere
Geräte ist dabei gesperrt.

## Installieren

Unter „Releases“ liegen immer die neuesten Dateien:

- Windows: `PultApp-Setup.exe`, ohne Administratorrechte
- Android ab Version 13: `PultApp.apk`

## Ein Update bereitstellen

1. In `pultapp/__init__.py` die Versionsnummer (`__version__`) und das Datum erhöhen. Das
   ist die einzige Stelle, sie gilt für Windows und Android.
2. Die Änderungen nach GitHub hochladen (Zweig `main`).
3. Auf GitHub: **Actions > PultApp > Run workflow**, eintragen, was neu ist, und starten.

GitHub testet und baut beide Programme und veröffentlicht sie mit einer `update.json`.
Schlägt ein Test fehl, wird nichts veröffentlicht. Die Apps suchen beim Start danach und
zeigen einen Knopf, wenn es etwas Neues gibt. Installiert wird erst nach einer Rückfrage.

Android nimmt Updates nur an, wenn sie mit demselben Schlüssel signiert sind. Er liegt in
den GitHub-Secrets `PULTAPP_KEYSTORE` (Base64) und `PULTAPP_KEYSTORE_PASSWORD` und gehört
nie in den Code. Geht er verloren, muss man die App auf jedem Gerät neu installieren.

## Selbst bauen

```powershell
.venv\Scripts\pyinstaller PultApp.spec
iscc /DAppVersion=2.11.0 installer\PultApp.iss
```

Das Setup braucht [Inno Setup 6](https://jrsoftware.org/isinfo.php). Die Android-App baut
man im Ordner `android` mit `gradlew assembleRelease`.

## Aufbau

| Datei | Inhalt |
| --- | --- |
| `pultapp/mixer.py` | Einzige Stelle, die an das Pult sendet |
| `pultapp/show.py` | Kanäle, Gruppen, Monitore und Cues am Pult |
| `pultapp/controls.py` | Knöpfe und Fader |
| `pultapp/monitors.py` | Tabs der Bühnenmonitore |
| `pultapp/config.py`, `pultapp/choosers.py` | Seite „Konfiguration“ und Auswahllisten |
| `pultapp/desk.py` | Fragt den Zustand am Pult ab und hält ihn für die Anzeige bereit |
| `pultapp/help/` | Hilfetexte für Windows und Android |
| `pultapp/clock.py` | Analoge Uhr mit kleiner Uhrzeit in der Ecke |
| `pultapp/main_window.py` | Fenster, Tabs und Menü |
| `pultapp/settings.py` | Gespeicherte Einstellungen, gemeinsam mit Version 1 |
| `pultapp/update.py`, `pultapp/update_ui.py` | Suche und Installation von Updates |
| `installer/PultApp.iss` | Setup für Windows |
| `android/` | Android-App, eigener Code mit derselben Belegung wie `show.py` |
| `.github/workflows/build.yml` | Testen, Bauen und Veröffentlichen auf GitHub |
| `tests/simulated_x32.py` | Simuliertes Pult für die Tests |
