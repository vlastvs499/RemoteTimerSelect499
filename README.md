# RemoteTimerSelect499

> **Language / Jazyk / Sprache:** **English** | [Čeština (README_CZ.md)](README_CZ.md) | [Deutsch (README_DE.md)](README_DE.md)

Replacement for the **RemoteTimer** plugin for **OpenATV / Enigma2 (Python 3)**.
Schedule, view, and manage timers across your local receiver and up to **4 remote Enigma2 receivers** directly from the EPG or live TV — fully configurable using the remote control. 

## Features

* **EPG & Optional Live TV Recording:** Press **REC** in the EPG (or optionally during live TV) to choose the local or any remote receiver, set custom start/end margins, enable **Infinite recording**, or cancel an existing timer.

* **Live Status in Receiver Selection:** Currently recording receivers are highlighted in **red** (`REC until: 19:00` or `REC until: ∞`). Receivers with an upcoming timer within 100 minutes are highlighted in **yellow** (`Plan. REC in: 45 min`).

* **EPG Timer Badges:** Scheduled programs are automatically marked in the EPG with custom receiver tags (e.g., `[L]`, `[M]`, `[V]`).

* **Unified All Timers Screen:** View all local and remote timers in one chronologically sorted overview (`Date & Time` → `Status` → `Badge` → `Channel | Event`) with color-coded statuses, `∞` symbol, and a blinking `[Recording]` indicator for active infinite recordings.

* **Quick End-Time Adjustment:** Press **BLUE** in *All Timers* to adjust the end time of any active or waiting timer (`±1 min` / `±5 min`) with built-in collision protection (1-minute safety buffer before the next waiting timer on the same box).

* **Stop & Delete Recordings:** Press **RED** on an active recording to choose **STOP REC** or **STOP REC & DELETE RECORDING** (stops recording and deletes both timer and file from disk).

* **Dynamic Path & Sleeping HDD Support:** Automatically queries the active recording directory on each remote box and handles spun-down hard drives in the background without timeouts or UI freezes (fully compatible with OpenATV 8.0).

* **Remote Control Setup & Auto-Cleanup:** Configure up to 4 remote boxes directly on the receiver (saved in `/etc/enigma2/settings`) with automatic and one-click bulk cleanup of finished/failed timers.
* **Streaming from a Remote Receiver:** Watch live TV or an ongoing recording directly from a remote box (via the red button straight from the normal TV screen or the `PLAY` button in the receiver selector), load the remote box's active channel list including EPG, switch channels quickly using the arrow keys, and enjoy smooth playback with a ring buffer.
* **Receiver Selection from EPG and Live TV (`REC`):** Schedule a recording or a zap-only timer (`justplay`) on a local or remote box with customizable pre/post padding and support for infinite recordings.
* **Unified "All Timers" Overview:** A consolidated list of active, pending, and completed timers across all boxes on a single screen, with instant stop, end-time adjustment, deletion, and automatic cleanup of old recordings.
* **Move Timers Between Receivers (`STOP`):** Transfer a scheduled or active recording to another receiver, including full-range collision detection.
* **Automatic EPG Marking:** Color-coded highlighting of scheduled programs directly in the EPG using each receiver's short tag (e.g., `[L]`, `[V]`, `[M]`).
* **Recording Folder Picker:** Convenient selection of the target recording directory on disk (including a folder tree view) with LAN synchronization that avoids waking up sleeping hard drives.
* **Online Plugin Update:** Check for and install new plugin versions directly from the receiver interface.

## Installation

### Option 1: Quick Install via SSH or Telnet (RCC / DCC)

Connect to your receiver via **SSH** or **Telnet** (e.g. using **PuTTY**, **RCC**, or **DCC**) as `root` and run the commands for your preferred language:

#### English version (`EN`)

```bash
mkdir -p /usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499
wget -O /usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499/__init__.py https://raw.githubusercontent.com/vlastvs499/RemoteTimerSelect499/main/EN/__init__.py
wget -O /usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499/plugin.py https://raw.githubusercontent.com/vlastvs499/RemoteTimerSelect499/main/EN/plugin.py
killall -9 enigma2
```

#### Czech version / Česká verze (`CZ`)

```bash
mkdir -p /usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499
wget -O /usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499/__init__.py https://raw.githubusercontent.com/vlastvs499/RemoteTimerSelect499/main/CZ/__init__.py
wget -O /usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499/plugin.py https://raw.githubusercontent.com/vlastvs499/RemoteTimerSelect499/main/CZ/plugin.py
killall -9 enigma2
```

#### German version / Deutsche Version (`DE`)

```bash
mkdir -p /usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499
wget -O /usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499/__init__.py https://raw.githubusercontent.com/vlastvs499/RemoteTimerSelect499/main/DE/__init__.py
wget -O /usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499/plugin.py https://raw.githubusercontent.com/vlastvs499/RemoteTimerSelect499/main/DE/plugin.py
killall -9 enigma2
```

### Option 2: Manual Installation

1. Create the directory `/usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect499/` on your receiver.

2. Copy `__init__.py` and `plugin.py` from the `EN/`, `CZ/`, or `DE/` folder into that directory (keep **UTF-8** encoding and **LF** line endings).

3. Restart Enigma2 GUI (`killall -9 enigma2` or via **Menu → Standby / Restart → Restart GUI**).

> **Tip:** If you have multiple receivers, install the plugin on all of them so you can manage timers across all boxes from whichever receiver you are currently using.

## Configuration (Remote Control)

1. Open settings via any of these menus:

   * **Menu → All Timers**, then press **YELLOW** or **MENU**

   * **Menu → Timers → Remote Timer Settings**

   * **Plugins → Remote Timer - Settings**

2. Configure your options:

   * **This receiver tag** (max. 2 characters, default: `L`)

   * **Auto-delete finished/failed** in days (`0` = off)

   * **Box selector on REC button (live TV)** (`No` = native OpenATV menu, `Yes` = open receiver selector on live TV)

   * **Up to 4 remote boxes:** press **OK** on text fields for the virtual keyboard, use number keys (`0–9`) for IP addresses (`0.0.0.0` = disabled), default OpenWebif port is `80`.

3. Press **GREEN** to save. Remote timers sync immediately without restarting GUI.

## Usage

* **EPG:** Highlight any program and press **REC** to schedule or cancel a timer on any configured box.

* **Live TV (optional):** If enabled in the partner box settings, pressing **REC** opens this plugin's receivers selector with the list of remote boxes. If the **"Box selector on REC button (live TV)"** option is disabled, the box selector does not open and the receiver behaves in the classic OpenATV way. You can configure this item in the plugin settings, where you enter the IP addresses of the receivers. It's at the top.

* **All Timers (`Menu → All Timers`):**

  * **OK:** Delete the selected timer (or bulk-delete all finished/failed timers via the top banner).

  * **RED:** Stop an active recording (**STOP REC** or **STOP REC & DELETE RECORDING**).

  * **BLUE:** Change the end time of an active or waiting timer (`LEFT/RIGHT` = ±1 min, `UP/DOWN` = ±5 min).

  * **YELLOW / MENU:** Open box setup.
 
  > **Tip:** I recommend setting Box selector on REC button (Live TV) to Yes (go to Plugins → Remote Timers - Settings → Box selector on REC button (Live TV)). This will make all recording controls unified, including local recordings.

## Changelog


### 2026-12-01

- **Accurate recording start time:** Fixed instant recordings of already-running programs to store the actual recording start time instead of the past EPG start time (fixes *Started:* in *Box Selector* and start times in *All Timers*), with an expanded EIT matching window for EPG marks.

- **Truncated infinite recording indicator:** In *Box Selector*, truncated infinite recordings now alternate **`(incomplete!)`** ↔ **`(∞)`** with stationary parentheses.

- **Fixed bracket spacing:** Removed extra inner spaces around **`[Recording]`** ↔ **`[∞]`** in *All Timers* and **`(incomplete!)`** ↔ **`(∞)`** in *Box Selector* by rendering text natively in the normal phase and measuring the active skin font width via `eLabel.calculateSize()` for the **`∞`** phase.

- **Settings layout & colors:** Reordered the top rows in **Menu/Timers/Remote Timer Settings** (*Disable plugin*, *Box selector on REC button*, *Auto-delete finished/failed*, *Local receiver tag*), highlighted *Local receiver tag* in green, and colored *Box 4* entries in orange.

- **Uninstall plugin option:** Added a red **`Uninstall plugin`** entry below *Box 4* in *Remote Timer Settings* with an `OK` Yes/No confirmation dialog that removes the plugin (`opkg` package and plugin directory) and automatically restarts Enigma2 GUI.



### 2026-11-30

- **Disable plugin toggle:** Added a *Disable plugin* (`Yes`/`No`) option as the first item in **Menu/Timers/Remote Timer Settings**. Turning it on immediately disables EPG marks, REC hooks, and background polling without deleting scheduled timers, while keeping settings accessible to re-enable it anytime.

- **Update plugin in Settings (BLUE button):** Added the **BLUE** button (*Update plugin*) directly to the native *Remote Timer Settings* screen.

- **Duplicate timer detection & grouping:** In *All Timers*, timers for the same show and channel scheduled on two or more receivers (even with different start/end margins) are automatically grouped together, marked with a **`D`** badge after the receiver tag (e.g. `[L] D`), and alternate green **`[Waiting]`** ↔ **`[Double]`** every 0.8 s.

- **Infinite recording indicator:** Active infinite recordings in *All Timers* now alternate red **`[Recording]`** ↔ **`[∞]`** instead of blinking blank.

- **Live status bar in Box Selector:** Extended the receiver selector window below the button legend with a live status row for the highlighted receiver (and cancel row): **`REC: Channel - Program`** (red), **`Waiting: Channel - Program`** (yellow), or **`Play: Channel - Program`** (white, fetched asynchronously via EPG/OpenWebif; displays `Standby` or `Offline` when inactive).

- **Recording start time alternation:** For active recordings in the *Box Selector* status bar, **`REC: Channel - Program`** alternates every 2 seconds with **`Started: DD.MM HH:MM`** matching the start time in *All Timers*.


### 2026-11-27
- Defined REC button behavior when enabled in Remote Timer Settings.
- Defined REC button behavior when the REC button box selector is enabled in Remote Timer Settings (unified margins & recording path selection).
- Added the option to select the recording destination between the system default folder and the currently active folder.
- Fixed **Stop REC** (RED button) when stopping a local recording with the REC button option enabled in Remote Timer Settings.
- Fixed Stop REC when stopping a local recording with the REC button option enabled in Remote Timer Settings.

### 2026-11-26

* **Optional Live TV REC button:** Added a configurable setting (*Box selector on REC button (live TV)*) to open the receiver selector directly from live TV (with full OpenATV 8.0 support).

* **Change REC end time (BLUE button):** Added end-time editing for active and waiting timers in *All Timers* with 1-minute collision protection before the next waiting timer on the same box.

* **Infinite recording & blinking indicator:** Added an *Infinite recording* option (24 h), aligned **`∞`** symbol display, and a 1 Hz blinking `[Recording]` indicator in *All Timers*.

* **Upcoming planned REC alert:** If you want to insert a preceding timer on a receiver, it will warn you if the upcoming timer starts recording in less than 100 minutes (Plan. REC in: X min).

* **Sleeping HDD spin-up handling:** Background timer creation with extended timeouts and a *Connecting (spinning up disk)...* notification to prevent freezes/timeouts on spun-down drives.

