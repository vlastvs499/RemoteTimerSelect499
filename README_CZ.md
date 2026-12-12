# RemoteTimerSelect499

**RemoteTimerSelect499** je lehký, samostatný plugin pro Enigma2 (OpenATV 8.0) určený pro **živé streamování ze vzdálených přijímačů** a **centrální správu časovačů** mezi jedním lokálním přijímačem a až čtyřmi vzdálenými přijímači v místní síti (LAN).

---

## Hlavní funkce

### Živé streamování ze vzdálených přijímačů
* **Spuštění jedním tlačítkem:** Stiskněte **červené tlačítko** přímo z běžné obrazovky živého vysílání pro otevření výběru vzdálených boxů (`Výběr vzdálených boxů pro stream:`), nebo stiskněte **`PLAY`** ve standardním výběru přijímačů po stisku REC, jako byste chtěli nahrávat.
* **Seznam stanic a EPG vzdáleného boxu:** Po výběru vzdáleného přijímače se načte jeho aktuálně používaný přehled stanic včetně živého EPG.
*  Během sledování streamu otevře libovolná **šipka** znovu seznam stanic pro rychlé přepínání. Pokud probíhá na vybraném boxu záznam, seznam se neobjeví.
* **Přehrávání probíhajících záznamů a ochrana tuneru:** Pokud cílový box právě nahrává, plugin automaticky streamuje nahrávaný kanál a hlídá nadcházející časovače, aby vás včas upozornil, než bude tuner potřeba pro plánovaný záznam. Blížící se plánované nahrávání je žlutě odpočítáváno i po stisku REC ve výběru boxů v minutách. Indikace se objeví poprvé 100 minut před záznamem.
* **Plynulé přehrávání s vyrovnávací pamětí:** HTTP streamy jsou vedeny přes GStreamer (`4097`) s vestavěným **1MB kruhovým bufferem**, který vyrovná krátké výpadky sítě, aniž by zpomaloval přepínání kanálů.

### Nahrávání a správa časovačů mezi více boxy
* **Plánování z EPG i živého vysílání (`REC`):** Zadání záznamů nebo pouhého přepnutí (`justplay` přes **zelené tlačítko**) na lokální či libovolný nakonfigurovaný vzdálený box – včetně nastavitelného časového posunu před/po pořadu a podpory nekonečného nahrávání.
* **Kontrola kolizí v celém rozsahu:** Automaticky kontroluje celé časové okno záznamu na kolize tunerů a upozorní, pokud bude okamžité nebo nekonečné nahrávání zkráceno následujícím časovačem.
* **Jednotný přehled „Všechny časovače“:** Správa běžících, čekajících, chybných i dokončených časovačů ze všech přijímačů na jedné obrazovce – okamžité zastavení záznamů, úprava času ukončení, mazání položek, řazení dokončených časovačů na konec i automatické čištění starých záznamů.
* **Přesun časovačů mezi boxy (`STOP`):** Převedení naplánovaného nebo probíhajícího záznamu z jednoho přijímače na jiný jediným stiskem `STOP`, včetně kontroly kolizí a okamžité synchronizace mezipaměti po LAN.
* **Pokud chcete měnit zdroj záznamu** plánovaného, nebo i již probíhajícího nahrávání, vyberte ve "Všechny časovače" záznam, který chcete přenést na jiný box. Stiskněte STOP na ovladači a vyjede seznam boxů - ten, který je označen jako (aktuální), ten právě nahrává. Vyberte jiný box a stiskněte OK. Okamžitě se změní zdroj plánovaného nahrávání, nebo při probíhajícím záznamu začne nahrávání z druhého boxu a po ověření, že záznam opravdu probíhá, bude zastaven záznam prvního boxu. Ve "Všechny časovače" se první část záznamu prvního boxu objeví mezi záznamy s označním HOTOVO. Druhá část se tam objeví po ukončení záznamu druhým boxem. Čas konce bude stejný, jako byl zadán v prvním boxu, druhý jej převezme - a lze jej kdykoli, i za běhu, posunout modrým tlačítkem. 

### Integrace do EPG, úložiště a údržba
* **Barevné značky v EPG:** Zobrazuje krátké, uživatelsky nastavitelné značky přijímačů (např. `[L]`, `[V]`, `[M]`) přímo před názvem pořadu v EPG pro okamžitý přehled.
* **Výběr složky pro záznam bez probouzení disků:** Výběr cílové podsložky pro nahrávání (v řádku nebo přes interaktivní strom složek) se synchronizací na pozadí po LAN, aniž by se probouzely uspané pevné disky.
* **Vestavěná online aktualizace a lokalizace:** Kontrola a instalace nových verzí pluginu přímo z obrazovky nastavení (**modré tlačítko**) s kompletní lokalizací v **češtině (`CZ`)**, **němčině (`DE`)** a **angličtině (`EN`)**.

---

## Rychlý přehled tlačítek dálkového ovladače

| Tlačítko | Obrazovka / Kontext | Akce |
| :--- | :--- | :--- |
| **Červené** | Živá TV (`InfoBar`) | Otevřít výběr vzdálených přijímačů pro živý stream |
| **REC** | Živá TV / EPG | Otevřít výběr přijímačů pro naplánování záznamu |
| **PLAY** | Výběr přijímače | Spustit živý stream z označeného vzdáleného boxu |
| **Zelené** | Výběr přijímače | Naplánovat časovač pouze pro přepnutí (`justplay`) |
| **Šipky** | Přehrávač vzdáleného streamu | Znovu otevřít seznam stanic vzdáleného boxu s EPG |
| **STOP** | Přehled „Všechny časovače“ | Přesunout vybraný časovač na jiný přijímač |
| **Modré** | Nastavení / Výběr boxu | Zkontrolovat a nainstalovat aktualizace pluginu online |

---

## Instalace a nastavení

### Možnost 1: Rychlá instalace přes SSH nebo Telnet (RCC / DCC)
Připojte se k přijímači přes SSH nebo Telnet (např. přes PuTTY, RCC nebo DCC) jako `root` a spusťte příkazy pro zvolený jazyk. Zkopírujte všechny tyto příkazy pro jazyk, který chcete, a po nainstalování stiskněte za posledním **Enter**. Proběhne restart Enigmy.

**Česká verze (CZ)**
```sh
mkdir -p /usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499
wget -O /usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499/__init__.py https://raw.githubusercontent.com/vlastvs499/RemoteTimerSelect499/main/CZ/__init__.py
wget -O /usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499/plugin.py https://raw.githubusercontent.com/vlastvs499/RemoteTimerSelect499/main/CZ/plugin.py
killall -9 enigma2
```

**Anglická verze (EN)**
```sh
mkdir -p /usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499
wget -O /usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499/__init__.py https://raw.githubusercontent.com/vlastvs499/RemoteTimerSelect499/main/EN/__init__.py
wget -O /usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499/plugin.py https://raw.githubusercontent.com/vlastvs499/RemoteTimerSelect499/main/EN/plugin.py
killall -9 enigma2
```

**Německá verze (DE)**
```sh
mkdir -p /usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499
wget -O /usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499/__init__.py https://raw.githubusercontent.com/vlastvs499/RemoteTimerSelect499/main/DE/__init__.py
wget -O /usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499/plugin.py https://raw.githubusercontent.com/vlastvs499/RemoteTimerSelect499/main/DE/plugin.py
killall -9 enigma2
```

### Možnost 2: Ruční instalace
1. Vytvořte na přijímači složku `/usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499/`.
2. Zkopírujte soubory `__init__.py` a `plugin.py` ze složky `CZ/`, `EN/` nebo `DE/` do této složky (zachovejte kódování UTF-8 a konce řádků LF).
3. Restartujte GUI Enigmy2 (`killall -9 enigma2` nebo přes **Menu → Pohotovostní režim / Restart → Restartovat GUI**).

### Prvotní konfigurace
Otevřete **Pluginy → Vzdálené časovače - nastavení**, nastavte značku lokálního přijímače (výchozí `L`) a zadejte název, značku, IP adresu a port OpenWebif (výchozí `80`) pro až čtyři vzdálené přijímače.
