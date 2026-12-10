**Language:** **English** | [Čeština](README_CZ.md) | [Deutsch](README_DE.md)

---

# RemoteTimerSelect499

**RemoteTimerSelect499** is a lightweight, self-contained Enigma2 (OpenATV 8.0) plugin for **live streaming from remote receivers** and **centralized timer management** across one local receiver and up to four remote receivers over a local network (LAN).

---

## Key Features

### Live Streaming from Remote Receivers
* **One-Button Stream Launcher:** Press the **Red button** directly from the normal live TV screen to open the remote box selector (`Select remote boxes for stream:`), or press **`PLAY`** after REC inside in the receiver selector.
* Option to change the recording (REC) box even during an active recording: Switch new box to REC channel → Start REC on new box → Stop REC on old box → Update in All Timers → Save the first part of the recording. All with a single button in All Timers.
* **Remote Channel List & EPG Browsing:** Selecting a remote box loads its currently active channel bouquet along with live EPG data. While watching a stream, press any **arrow key** to reopen the channel list and zap between remote channels.
* **Ongoing Recording Playback & Guard:** If the target box is currently recording, the plugin automatically streams the recorded channel and monitors upcoming timers to warn you before a scheduled recording needs the tuner.
* **Buffered Playback:** HTTP streams are routed through GStreamer (`4097`) with a built-in **1 MB ring buffer** to smooth out short network hiccups without slowing down channel switching.

### Multi-Box Recording & Timer Management
* **Schedule from EPG or Live TV (`REC`):** Add recordings or zap-only timers (`justplay` via the **Green button**) on the local box or any configured remote box, with customizable pre/post padding and infinite recording support.
* **Full-Range Collision Detection:** Automatically checks the entire recording window for tuner conflicts and warns when an instant or infinite recording will be cut short by a subsequent timer.
* **Unified "All Timers" Overview:** Manage active, pending, failed, and completed timers across all receivers in one screen—stop recordings, adjust end times, delete entries, move finished timers to the bottom, or auto-clean old entries.
* **Transfer Timers Between Boxes (`STOP`):** Move any scheduled or running recording from one receiver to another with a single press of `STOP`, including conflict verification and instant LAN cache synchronization.

### EPG Integration, Storage & Maintenance
* **Color-Coded EPG Badges:** Displays short, customizable receiver tags (such as `[L]`, `[V]`, `[M]`) directly before program titles in the EPG so scheduled timers are visible at a glance.
* **Sleep-Friendly Recording Folder Picker:** Choose target recording subdirectories (inline or via an interactive folder tree) synced over LAN in the background without waking up sleeping hard drives.
* **Built-In Online Updater & Localization:** Check for and install new plugin releases directly from the setup screen (**Blue button**), with full **Czech (`CZ`)**, **German (`DE`)**, and **English (`EN`)** support.

---

## Quick Remote Control Reference

| Button | Screen / Context | Action |
| :--- | :--- | :--- |
| **Red** | Live TV (`InfoBar`) | Open remote receiver selector for live streaming |
| **REC** | Live TV / EPG | Open receiver selector to schedule a recording |
| **PLAY** | Receiver Selector | Start live stream from the highlighted remote box |
| **Green** | Receiver Selector | Schedule a zap-only (`justplay`) timer on the selected box |
| **Arrows** | Remote Stream Player | Reopen the remote box's channel list with EPG |
| **STOP** | All Timers Overview | Transfer the selected timer to another receiver |
| **Blue** | Plugin Setup / Selector | Check for and install plugin updates online |

---

## Installation & Setup

### Option 1: Quick Installation via SSH or Telnet (RCC / DCC)
Connect to your receiver via SSH or Telnet (e.g., using PuTTY, RCC, or DCC) as `root` and run the commands for your preferred language. Copy all four commands for the chosen language and press **Enter** after the last line—Enigma2 will automatically restart afterwards.

**Czech version (CZ)**
```sh
mkdir -p /usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499
wget -O /usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499/__init__.py https://raw.githubusercontent.com/vlastvs499/RemoteTimerSelect499/main/CZ/__init__.py
wget -O /usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499/plugin.py https://raw.githubusercontent.com/vlastvs499/RemoteTimerSelect499/main/CZ/plugin.py
killall -9 enigma2
```

**English version (EN)**
```sh
mkdir -p /usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499
wget -O /usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499/__init__.py https://raw.githubusercontent.com/vlastvs499/RemoteTimerSelect499/main/EN/__init__.py
wget -O /usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499/plugin.py https://raw.githubusercontent.com/vlastvs499/RemoteTimerSelect499/main/EN/plugin.py
killall -9 enigma2
```

**German version (DE)**
```sh
mkdir -p /usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499
wget -O /usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499/__init__.py https://raw.githubusercontent.com/vlastvs499/RemoteTimerSelect499/main/DE/__init__.py
wget -O /usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499/plugin.py https://raw.githubusercontent.com/vlastvs499/RemoteTimerSelect499/main/DE/plugin.py
killall -9 enigma2
```

### Option 2: Manual Installation
1. Create the directory `/usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499/` on your receiver.
2. Copy the files `__init__.py` and `plugin.py` from the `CZ/`, `EN/`, or `DE/` folder into this directory (keep UTF-8 encoding and LF line endings).
3. Restart the Enigma2 GUI (`killall -9 enigma2` or via **Menu → Standby / Restart → Restart GUI**).

### Initial Configuration
Open **Plugins → Remote Timers - Setup**, set your local receiver tag (default `L`), and configure the name, tag, IP address, and OpenWebif port (default `80`) for up to four remote receivers.
