# RemoteTimerSelect499

**RemoteTimerSelect499** ist ein schlankes, eigenständiges Enigma2-Plugin (OpenATV 8.0) für **Live-Streaming von entfernten Receivern** und eine **zentrale Timer-Verwaltung** zwischen einer lokalen Box und bis zu vier entfernten Receivern im lokalen Netzwerk (LAN).

---

## Hauptfunktionen

### Live-Streaming von entfernten Receivern
* **Direktstart per roter Taste:** Drücken Sie die **rote Taste** direkt im normalen TV-Bild, um die Auswahl entfernter Boxen (`Auswahl entfernter Boxen für Stream:`) zu öffnen, oder drücken Sie **`PLAY`** in der regulären Receiver-Auswahl.
* **Senderliste & EPG des entfernten Receivers:** Nach Auswahl einer entfernten Box wird deren aktuell genutzte Senderliste inklusive Live-EPG geladen. Während des Streams öffnet jede **Pfeiltaste** erneut die Senderliste zum Umschalten.
* **Wiedergabe laufender Aufnahmen & Tuner-Schutz:** Läuft auf der Zielbox gerade eine Aufnahme, wird automatisch der aufgenommene Sender gestreamt; bevorstehende Timer werden überwacht und rechtzeitig gemeldet.
* **Gepufferte Wiedergabe:** HTTP-Streams werden über GStreamer (`4097`) mit einem integrierten **1-MB-Ringpuffer** wiedergegeben, um kurze Netzwerkschwankungen auszugleichen, ohne das Umschalten zu verzögern.

### Multi-Box-Aufnahmen & Timer-Verwaltung
* **Aufnahmen aus EPG oder Live-TV (`REC`):** Planen Sie Aufnahmen oder reine Umschalt-Timer (`justplay` über die **grüne Taste**) auf der lokalen oder einer entfernten Box – inklusive anpassbarem Vor-/Nachlauf und unbegrenzten Aufnahmen.
* **Vollständige Konfliktprüfung:** Prüft das gesamte Zeitfenster auf Tuner-Kollisionen und warnt, wenn eine Sofort- oder Endlosaufnahme durch einen nachfolgenden Timer verkürzt wird.
* **Einheitliche Übersicht „Alle Timer“:** Verwalten Sie laufende, wartende, fehlgeschlagene und abgeschlossene Timer aller Boxen auf einem Bildschirm – Aufnahmen stoppen, Endzeiten anpassen, Einträge löschen, beendete Timer nach unten sortieren oder alte Einträge automatisch bereinigen.
* **Timer zwischen Boxen verschieben (`STOP`):** Übertragen Sie geplante oder laufende Aufnahmen mit einem Druck auf `STOP` auf einen anderen Receiver – inklusive Konfliktprüfung und sofortiger LAN-Cache-Synchronisierung.

### EPG-Integration, Speicher & Wartung
* **Farbige EPG-Markierungen:** Zeigt kurze, frei definierbare Receiver-Kürzel (z. B. `[L]`, `[V]`, `[M]`) direkt vor dem Sendungstitel im EPG an.
* **Festplattenschonende Ordnerauswahl:** Wählen Sie Zielordner für Aufnahmen (direkt oder über eine interaktive Ordnerstruktur) mit Hintergrund-Synchronisierung über LAN, ohne schlafende Festplatten aufzuwecken.
* **Integriertes Online-Update & Mehrsprachigkeit:** Prüfen und installieren Sie neue Plugin-Versionen direkt aus dem Einstellungsmenü (**blaue Taste**) – vollständig lokalisiert in **Deutsch (`DE`)**, **Englisch (`EN`)** und **Tschechisch (`CZ`)**.

---

## Kurzübersicht der Fernbedienungstasten

| Taste | Bildschirm / Kontext | Funktion |
| :--- | :--- | :--- |
| **Rot** | Live-TV (`InfoBar`) | Auswahl entfernter Receiver für Live-Streaming öffnen |
| **REC** | Live-TV / EPG | Receiver-Auswahl zum Planen einer Aufnahme öffnen |
| **PLAY** | Receiver-Auswahl | Live-Stream der markierten entfernten Box starten |
| **Grün** | Receiver-Auswahl | Umschalt-Timer (`justplay`) auf der gewählten Box anlegen |
| **Pfeiltasten** | Remote-Stream-Player | Senderliste mit EPG der entfernten Box erneut öffnen |
| **STOP** | Übersicht „Alle Timer“ | Ausgewählten Timer auf einen anderen Receiver verschieben |
| **Blau** | Einstellungen / Auswahl | Online nach Plugin-Updates suchen und installieren |

---

## Installation & Einrichtung

### Option 1: Schnelle Installation per SSH oder Telnet (RCC / DCC)
Verbinden Sie sich per SSH oder Telnet (z. B. über PuTTY, RCC oder DCC) als `root` mit dem Receiver und führen Sie die Befehle für die gewünschte Sprache aus. Kopieren Sie alle vier Befehle der gewählten Sprache und drücken Sie nach der letzten Zeile **Enter** – anschließend wird Enigma2 automatisch neu gestartet.

**Tschechische Version (CZ)**
```sh
mkdir -p /usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499
wget -O /usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499/__init__.py https://raw.githubusercontent.com/vlastvs499/RemoteTimerSelect499/main/CZ/__init__.py
wget -O /usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499/plugin.py https://raw.githubusercontent.com/vlastvs499/RemoteTimerSelect499/main/CZ/plugin.py
killall -9 enigma2
```

**Englische Version (EN)**
```sh
mkdir -p /usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499
wget -O /usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499/__init__.py https://raw.githubusercontent.com/vlastvs499/RemoteTimerSelect499/main/EN/__init__.py
wget -O /usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499/plugin.py https://raw.githubusercontent.com/vlastvs499/RemoteTimerSelect499/main/EN/plugin.py
killall -9 enigma2
```

**Deutsche Version (DE)**
```sh
mkdir -p /usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499
wget -O /usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499/__init__.py https://raw.githubusercontent.com/vlastvs499/RemoteTimerSelect499/main/DE/__init__.py
wget -O /usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499/plugin.py https://raw.githubusercontent.com/vlastvs499/RemoteTimerSelect499/main/DE/plugin.py
killall -9 enigma2
```

### Option 2: Manuelle Installation
1. Erstellen Sie auf dem Receiver den Ordner `/usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499/`.
2. Kopieren Sie die Dateien `__init__.py` und `plugin.py` aus dem Ordner `CZ/`, `EN/` oder `DE/` in dieses Verzeichnis (UTF-8-Kodierung und LF-Zeilenenden beibehalten).
3. Starten Sie die Enigma2-Oberfläche neu (`killall -9 enigma2` oder über **Menü → Standby / Neustart → GUI neu starten**).

### Ersteinrichtung
Öffnen Sie **Erweiterungen → Remote Timers - Einstellungen**, legen Sie das Kürzel für den lokalen Receiver fest (Standard `L`) und tragen Sie Name, Kürzel, IP-Adresse sowie OpenWebif-Port (Standard `80`) für bis zu vier entfernte Receiver ein.
