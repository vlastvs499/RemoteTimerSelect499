# -*- coding: utf-8 -*-
# Remote Timer Select - ver.5.15 de
import base64
import calendar
import ctypes
from datetime import datetime
import http.server
import inspect
import json
import os
import re
import select
import shutil
import socket
import socketserver
import struct
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import math
import xml.etree.ElementTree as ET
import zlib

import NavigationInstance
from enigma import (
    RT_HALIGN_CENTER,
    RT_HALIGN_LEFT,
    RT_HALIGN_RIGHT,
    RT_VALIGN_CENTER,
    eListboxPythonMultiContent,
    eServiceCenter,
    eServiceReference,
    ePoint,
    eSize,
    eTimer,
    gFont,
    getDesktop,
)
from Components.ActionMap import ActionMap
from Components.ConfigList import ConfigListScreen
from Components.Label import Label
from Components.MenuList import MenuList
from Components.MultiContent import MultiContentEntryText
try:
    from Components.MultiContent import MultiContentEntryPixmapAlphaBlend as _MCEntryPixmap
except Exception:
    try:
        from Components.MultiContent import MultiContentEntryPixmapAlphaTest as _MCEntryPixmap
    except Exception:
        _MCEntryPixmap = None
try:
    from Tools.LoadPixmap import LoadPixmap as _LoadPixmap
except Exception:
    try:
        from enigma import loadPNG as _LoadPixmap
    except Exception:
        _LoadPixmap = None
from Components.Sources.StaticText import StaticText
from Components.config import (
    ConfigIP,
    ConfigInteger,
    ConfigNothing,
    ConfigPassword,
    ConfigSelection,
    ConfigSelectionNumber,
    ConfigSubsection,
    ConfigText,
    ConfigYesNo,
    config,
    configfile,
    getConfigListEntry,
)
from Plugins.Plugin import PluginDescriptor
from Screens.ChoiceBox import ChoiceBox
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen

# Verze pluginu
PLUGIN_VERSION = "5.15"
PLUGIN_LANG = "DE"
GITHUB_REPO = "vlastvs499/RemoteTimerSelect499"
GITHUB_BRANCH = "main"

# Interval aktualizace EPG znacek na pozadi (v sekundach)
CACHE_REFRESH_SEC = 300

# Velikost pisma v souhrnnem prehledu vsech casovacu
TIMER_LIST_FONT_FHD = 42
TIMER_LIST_FONT_HD = 30

# Barva celeho radku v EPG pro oznacene porady (zluta)
EPG_MARK_COLOR = 0x00FFCC33

# Doba zobrazeni systemove hlasky OpenATV o prepnuti tuneru (v sekundach)
TUNER_SWITCH_MSG_TIMEOUT_SEC = 5

_EPG_HOOKED = False
_EPG_LIST_HOOKED = False
_LIVE_REC_HOOKED = False
_NOTIF_HOOKED = False
_BYPASS_LIVE_REC = False
_CACHE_TIMER = None
_CACHE_LOCK = threading.Lock()
_ACTIVE_POLL_TIMERS = []
REMOTE_TIMER_CACHE = []
REMOTE_LOCATIONS_CACHE = {}
_TRUNCATED_INSTANT_RECS = {}


_RESERVED_LOCAL_NAMES = {
    "",
    "l",
    "local",
    "localhost",
    "lokal",
    "tento",
    "tento box",
    "diese box",
    "this box",
}


def _is_reserved_local_name(name_val):
    return str(name_val or "").strip().lower() in _RESERVED_LOCAL_NAMES


def _is_reserved_local_tag(tag_val):
    return str(tag_val or "").strip().upper() == "L"


def _get_default_local_box_name():
    try:
        hn = str(socket.gethostname() or "").strip()
        if hn and not _is_reserved_local_name(hn):
            return hn
    except Exception:
        pass
    return ""


def init_plugin_config():
    if not hasattr(config.plugins, "remotetimerselect"):
        config.plugins.remotetimerselect = ConfigSubsection()

    cfg = config.plugins.remotetimerselect
    if not hasattr(cfg, "plugin_disabled"):
        cfg.plugin_disabled = ConfigYesNo(default=False)
    if not hasattr(cfg, "local_name"):
        cfg.local_name = ConfigText(default=_get_default_local_box_name(), fixed_size=False)
    if not hasattr(cfg, "local_tag"):
        cfg.local_tag = ConfigText(default="L", fixed_size=False)
    if not hasattr(cfg, "local_remote_tag"):
        cfg.local_remote_tag = ConfigText(default="", fixed_size=False)
    if not hasattr(cfg, "finished_rec_at_end"):
        cfg.finished_rec_at_end = ConfigYesNo(default=False)
    if not hasattr(cfg, "finished_rec_newest_first"):
        cfg.finished_rec_newest_first = ConfigYesNo(default=True)
    if not hasattr(cfg, "auto_cleanup_days"):
        cfg.auto_cleanup_days = ConfigSelectionNumber(0, 30, 1, default=2)
    if not hasattr(cfg, "auto_epg_refresh"):
        cfg.auto_epg_refresh = ConfigYesNo(default=False)
    if not hasattr(cfg, "test_epg_refresh"):
        cfg.test_epg_refresh = ConfigYesNo(default=False)
    if not hasattr(cfg, "live_rec_selector"):
        cfg.live_rec_selector = ConfigYesNo(default=False)
    if not hasattr(cfg, "zap_before_rec"):
        cfg.zap_before_rec = ConfigYesNo(default=True)
    if not hasattr(cfg, "hdd_folder_picker"):
        cfg.hdd_folder_picker = ConfigYesNo(default=False)
    if not hasattr(cfg, "hdd_folder_tree"):
        cfg.hdd_folder_tree = ConfigYesNo(default=False)
    if not hasattr(cfg, "local_margin_before"):
        cfg.local_margin_before = ConfigInteger(default=1, limits=(0, 120))
    if not hasattr(cfg, "local_margin_after"):
        cfg.local_margin_after = ConfigInteger(default=2, limits=(0, 180))
    if not hasattr(cfg, "local_last_dirname"):
        cfg.local_last_dirname = ConfigText(default="", fixed_size=False)

    for idx in range(1, 5):
        sec_name = "box%d" % idx
        if not hasattr(cfg, sec_name):
            setattr(cfg, sec_name, ConfigSubsection())
        b_cfg = getattr(cfg, sec_name)
        if not hasattr(b_cfg, "name"):
            b_cfg.name = ConfigText(default="Box%d" % idx, fixed_size=False)
        if not hasattr(b_cfg, "tag"):
            b_cfg.tag = ConfigText(default="B%d" % idx, fixed_size=False)
        if not hasattr(b_cfg, "ip"):
            b_cfg.ip = ConfigIP(default=[0, 0, 0, 0])
        if not hasattr(b_cfg, "port"):
            b_cfg.port = ConfigInteger(default=80, limits=(1, 65535))
        if not hasattr(b_cfg, "user"):
            b_cfg.user = ConfigText(default="", fixed_size=False)
        if not hasattr(b_cfg, "password"):
            b_cfg.password = ConfigPassword(default="", fixed_size=False)
        if not hasattr(b_cfg, "margin_before"):
            b_cfg.margin_before = ConfigInteger(default=1, limits=(0, 120))
        if not hasattr(b_cfg, "margin_after"):
            b_cfg.margin_after = ConfigInteger(default=2, limits=(0, 180))
        if not hasattr(b_cfg, "last_dirname"):
            b_cfg.last_dirname = ConfigText(default="", fixed_size=False)


init_plugin_config()


TRUNCATED_RECS_FILE = "/etc/enigma2/remotetimer499_trunc.json"
TRUNC_TAG_INF = "RT499_INF"
TRUNC_TAG_CUT = "RT499_CUT"


def _tags_to_list(tags_val):
    if not tags_val:
        return []
    if isinstance(tags_val, (list, tuple, set)):
        out = []
        for item in tags_val:
            for part in str(item or "").replace(",", " ").split():
                if part and part not in out:
                    out.append(part)
        return out
    out = []
    for part in str(tags_val).replace(",", " ").split():
        if part and part not in out:
            out.append(part)
    return out


def _extract_trunc_state_from_tags(tags_val):
    tokens = _tags_to_list(tags_val)
    if TRUNC_TAG_INF in tokens:
        return "INFINITE"
    if TRUNC_TAG_CUT in tokens:
        return "NORMAL"
    return None


def _strip_trunc_tags(tags_val):
    return [t for t in _tags_to_list(tags_val) if t not in (TRUNC_TAG_INF, TRUNC_TAG_CUT)]


def _trunc_tag_for_timer(is_truncated_instant, was_infinite, justplay):
    if not is_truncated_instant or justplay:
        return ""
    return TRUNC_TAG_INF if was_infinite else TRUNC_TAG_CUT


def _box_rec_key(box):
    if box is None:
        return "LOCAL"
    return (str(box.get("ip", "")), int(box.get("port", 80)))


_RECENT_ZAP_LOCK = threading.Lock()
_RECENT_ZAP_UNTIL = {}
RECENT_ZAP_HIGHLIGHT_SEC = 60.0


def _mark_recent_zap_box(box, duration_sec=RECENT_ZAP_HIGHLIGHT_SEC):
    key = _box_rec_key(box)
    now_m = time.monotonic()
    until_m = now_m + max(1.0, float(duration_sec or RECENT_ZAP_HIGHLIGHT_SEC))
    with _RECENT_ZAP_LOCK:
        _RECENT_ZAP_UNTIL[key] = until_m


ZAP_LIST_TTL_SEC = 60


def _is_expired_justplay_timer(timer_item, now_ts=None):
    # Casovac "pouze prepnout" (justplay) po 1 minute od prepnuti nebo po skonceni vyprsi a mizi ze seznamu
    if not isinstance(timer_item, dict):
        return False
    if not timer_item.get("justplay"):
        return False
    if now_ts is None:
        now_ts = int(time.time())
    st = str(timer_item.get("state") or "0")
    try:
        b_ts = int(timer_item.get("begin") or 0)
        e_ts = int(timer_item.get("end") or 0)
    except Exception:
        b_ts, e_ts = 0, 0
    if st == "3":
        return True
    if st == "2":
        if e_ts > 0 and e_ts <= now_ts:
            return True
        if b_ts <= 0 or (now_ts - b_ts) >= ZAP_LIST_TTL_SEC:
            return True
        return False
    if e_ts > 0 and e_ts <= now_ts:
        return True
    return False


def _is_expired_local_justplay_obj(t_obj, now_ts=None):
    if t_obj is None or not bool(getattr(t_obj, "justplay", False)):
        return False
    if now_ts is None:
        now_ts = int(time.time())
    return _is_expired_justplay_timer(
        {
            "justplay": True,
            "state": str(getattr(t_obj, "state", 0)),
            "begin": int(getattr(t_obj, "begin", 0) or 0),
            "end": int(getattr(t_obj, "end", 0) or 0),
        },
        now_ts=now_ts,
    )


def _schedule_local_justplay_cleanup(session, entry, delay_sec=65):
    try:
        tm = eTimer()
        _ACTIVE_POLL_TIMERS.append(tm)

        def _do_clean():
            try:
                tm.stop()
            except Exception:
                pass
            try:
                _ACTIVE_POLL_TIMERS.remove(tm)
            except Exception:
                pass
            try:
                nav = getattr(session, "nav", None) if session is not None else None
                if nav is None:
                    nav = getattr(NavigationInstance, "instance", None)
                rec_timer = getattr(nav, "RecordTimer", None) if nav is not None else None
                if rec_timer is not None and entry is not None:
                    try:
                        rec_timer.removeEntry(entry)
                    except Exception:
                        pass
                    if hasattr(rec_timer, "saveTimer"):
                        rec_timer.saveTimer()
            except Exception:
                pass

        tm.callback.append(_do_clean)
        tm.start(max(5000, int(delay_sec) * 1000), True)
    except Exception:
        pass


def _schedule_remote_justplay_cleanup(box, sref, begin_ts, end_ts, delay_sec=65):
    if not box or not box.get("ip"):
        return
    box_copy = dict(box)
    t_snap = {
        "sref": str(sref or ""),
        "begin": int(begin_ts or 0),
        "end": int(end_ts or 0),
    }

    def _clean_worker():
        time.sleep(max(5, int(delay_sec)))
        try:
            _delete_single_timer_raw(box_copy, t_snap)
        except Exception:
            pass
        try:
            sync_timer_cache_async()
        except Exception:
            pass

    try:
        threading.Thread(target=_clean_worker, daemon=True).start()
    except Exception:
        pass


def _get_recent_zap_remaining_sec(box, session=None):
    key = _box_rec_key(box)
    now_m = time.monotonic()
    rem = 0.0
    with _RECENT_ZAP_LOCK:
        until_m = float(_RECENT_ZAP_UNTIL.get(key, 0.0) or 0.0)
        if until_m > now_m:
            rem = until_m - now_m
        elif key in _RECENT_ZAP_UNTIL:
            _RECENT_ZAP_UNTIL.pop(key, None)

    # Zaloha pro naplanovane zap casovace (state=2, justplay=True) v prvni minute od startu
    now_ts = int(time.time())
    if box is None and session is not None:
        try:
            rec_timer = getattr(session.nav, "RecordTimer", None)
            if rec_timer is not None:
                for t in list(getattr(rec_timer, "timer_list", [])):
                    if getattr(t, "disabled", False) or not getattr(t, "justplay", False):
                        continue
                    if str(getattr(t, "state", 0)) != "2":
                        continue
                    b_ts = int(getattr(t, "begin", 0) or 0)
                    if b_ts > 0 and 0 <= (now_ts - b_ts) < int(RECENT_ZAP_HIGHLIGHT_SEC):
                        rem = max(rem, float(int(RECENT_ZAP_HIGHLIGHT_SEC) - (now_ts - b_ts)))
        except Exception:
            pass
    elif box is not None:
        with _CACHE_LOCK:
            snapshot = list(REMOTE_TIMER_CACHE)
        for t in snapshot:
            if not t.get("justplay") or str(t.get("state") or "") != "2":
                continue
            t_box = t.get("box")
            if not t_box:
                continue
            if t_box.get("ip") != box.get("ip") or t_box.get("port") != box.get("port"):
                continue
            b_ts = int(t.get("begin") or 0)
            if b_ts > 0 and 0 <= (now_ts - b_ts) < int(RECENT_ZAP_HIGHLIGHT_SEC):
                rem = max(rem, float(int(RECENT_ZAP_HIGHLIGHT_SEC) - (now_ts - b_ts)))
    return rem


def _box_key_to_str(key):
    if key == "LOCAL":
        return "LOCAL"
    if isinstance(key, tuple) and len(key) == 2:
        return "%s:%d" % (str(key[0]), int(key[1]))
    return str(key)


def _str_to_box_key(raw_key):
    s = str(raw_key or "").strip()
    if s == "LOCAL":
        return "LOCAL"
    if ":" in s:
        ip_part, port_part = s.rsplit(":", 1)
        try:
            return (ip_part, int(port_part))
        except Exception:
            pass
    return s


def _save_truncated_instant_recs_locked():
    # Ulozeni seznamu zkracenych casovacu na disk, aby prezil restart Enigma2
    now_ts = int(time.time())
    payload = {}
    expired_keys = []
    for k, val in list(_TRUNCATED_INSTANT_RECS.items()):
        if isinstance(val, tuple) and len(val) == 2:
            end_ts, was_inf = int(val[0]), bool(val[1])
        else:
            end_ts, was_inf = int(val), False
        if end_ts <= now_ts:
            expired_keys.append(k)
        else:
            payload[_box_key_to_str(k)] = {"end": end_ts, "inf": was_inf}
    for k in expired_keys:
        _TRUNCATED_INSTANT_RECS.pop(k, None)

    try:
        if not payload:
            if os.path.exists(TRUNCATED_RECS_FILE):
                os.remove(TRUNCATED_RECS_FILE)
            return
        tmp_path = TRUNCATED_RECS_FILE + ".tmp"
        with open(tmp_path, "w") as f:
            json.dump(payload, f)
        os.replace(tmp_path, TRUNCATED_RECS_FILE)
    except Exception:
        pass


def _load_truncated_instant_recs():
    # Obnoveni zkracenych nekonecnych casovacu po restartu Enigma2
    if not os.path.exists(TRUNCATED_RECS_FILE):
        return
    try:
        with open(TRUNCATED_RECS_FILE, "r") as f:
            raw = json.load(f)
        if not isinstance(raw, dict):
            return
        now_ts = int(time.time())
        pruned = False
        with _CACHE_LOCK:
            for k_str, info in raw.items():
                try:
                    if isinstance(info, dict):
                        end_ts = int(info.get("end", 0))
                        was_inf = bool(info.get("inf", False))
                    elif isinstance(info, (list, tuple)) and len(info) >= 2:
                        end_ts = int(info[0])
                        was_inf = bool(info[1])
                    else:
                        end_ts = int(info)
                        was_inf = False
                    if end_ts > now_ts:
                        _TRUNCATED_INSTANT_RECS[_str_to_box_key(k_str)] = (end_ts, was_inf)
                    else:
                        pruned = True
                except Exception:
                    pruned = True
            if pruned:
                _save_truncated_instant_recs_locked()
    except Exception:
        pass


def mark_truncated_instant_rec(box, end_ts, is_infinite=False):
    key = _box_rec_key(box)
    with _CACHE_LOCK:
        _TRUNCATED_INSTANT_RECS[key] = (int(end_ts), bool(is_infinite))
        _save_truncated_instant_recs_locked()


def clear_truncated_instant_rec(box, end_ts=None):
    key = _box_rec_key(box)
    with _CACHE_LOCK:
        saved = _TRUNCATED_INSTANT_RECS.get(key)
        if saved is None:
            return
        saved_end = int(saved[0]) if isinstance(saved, tuple) else int(saved)
        if end_ts is None or abs(int(end_ts) - saved_end) <= 90:
            _TRUNCATED_INSTANT_RECS.pop(key, None)
            _save_truncated_instant_recs_locked()


def get_truncated_instant_rec_state(box, active_end_ts):
    key = _box_rec_key(box)
    now_ts = int(time.time())
    with _CACHE_LOCK:
        saved = _TRUNCATED_INSTANT_RECS.get(key)
        if saved is None:
            return None
        if isinstance(saved, tuple):
            saved_end, was_inf = saved
        else:
            saved_end, was_inf = int(saved), False
        if now_ts >= saved_end:
            _TRUNCATED_INSTANT_RECS.pop(key, None)
            _save_truncated_instant_recs_locked()
            return None
        if not active_end_ts or int(active_end_ts) <= 0:
            return None
        if abs(int(active_end_ts) - int(saved_end)) > 90:
            return None
        return "INFINITE" if was_inf else "NORMAL"


def is_truncated_instant_rec_active(box, active_end_ts):
    return get_truncated_instant_rec_state(box, active_end_ts) is not None


_load_truncated_instant_recs()



HDD_DIRS_CACHE_FILE = "/etc/enigma2/remotetimer499_dirs.json"
HDD_DIRS_SYNC_PORT = 49980
HDD_DIRS_MAX_DEPTH = 3
HDD_DIRS_MAX_COUNT = 250
_HDD_DIRS_IGNORE = set(
    [
        "lost+found",
        "trashcan",
        "timeshift",
        "@eadir",
        "#recycle",
        "$recycle.bin",
        "system volume information",
    ]
)
_HDD_DIRS_LOCK = threading.Lock()
HDD_DIRS_CACHE = {
    "local_roots": [],
    "local_dirs": [],
    "local_is_network": False,
    "remote": {},
}
_HDD_WATCH_STOP = threading.Event()
_HDD_WATCH_THREAD = None
_HDD_SYNC_SERVER = None
_HDD_SYNC_THREAD = None


def _normalize_dir_path(p):
    if not p:
        return ""
    s = str(p).strip().replace("\\", "/")
    if not s or not s.startswith("/"):
        return ""
    while "//" in s:
        s = s.replace("//", "/")
    if not s.endswith("/"):
        s += "/"
    return s


def _sanitize_dir_list(paths, max_items=HDD_DIRS_MAX_COUNT):
    out = []
    seen = set()
    if not isinstance(paths, (list, tuple)):
        return out
    for p in paths:
        np = _normalize_dir_path(p)
        if np and np not in seen:
            seen.add(np)
            out.append(np)
            if len(out) >= max_items:
                break
    return out


def _load_hdd_dirs_cache():
    if not os.path.exists(HDD_DIRS_CACHE_FILE):
        return
    try:
        with open(HDD_DIRS_CACHE_FILE, "r") as f:
            raw = json.load(f)
        if not isinstance(raw, dict):
            return
        local_roots = _sanitize_dir_list(raw.get("local_roots", []), max_items=20)
        local_dirs = _sanitize_dir_list(raw.get("local_dirs", []))
        local_is_net = bool(raw.get("local_is_network", False))
        remote_clean = {}
        raw_rem = raw.get("remote", {})
        if isinstance(raw_rem, dict):
            for ip_key, info in raw_rem.items():
                ip_s = str(ip_key or "").strip()
                if not ip_s or not isinstance(info, dict):
                    continue
                r_roots = _sanitize_dir_list(info.get("roots", []), max_items=20)
                r_dirs = _sanitize_dir_list(info.get("dirs", []))
                if r_dirs:
                    remote_clean[ip_s] = {"roots": r_roots, "dirs": r_dirs}
        with _HDD_DIRS_LOCK:
            HDD_DIRS_CACHE["local_roots"] = local_roots
            HDD_DIRS_CACHE["local_dirs"] = local_dirs
            HDD_DIRS_CACHE["local_is_network"] = local_is_net
            HDD_DIRS_CACHE["remote"] = remote_clean
    except Exception:
        pass


def _save_hdd_dirs_cache_locked():
    # Zapisuje JSON do flash pouze pri skutecne zmene seznamu slozek
    payload = {
        "local_roots": list(HDD_DIRS_CACHE.get("local_roots", [])),
        "local_dirs": list(HDD_DIRS_CACHE.get("local_dirs", [])),
        "local_is_network": bool(HDD_DIRS_CACHE.get("local_is_network", False)),
        "remote": dict(HDD_DIRS_CACHE.get("remote", {})),
    }
    try:
        tmp_path = HDD_DIRS_CACHE_FILE + ".tmp"
        with open(tmp_path, "w") as f:
            json.dump(payload, f)
        os.replace(tmp_path, HDD_DIRS_CACHE_FILE)
    except Exception:
        pass


def _get_local_hdd_roots():
    roots = []

    def _add(p):
        np = _normalize_dir_path(p)
        if np and np not in roots:
            roots.append(np)

    try:
        if hasattr(config, "usage") and hasattr(config.usage, "default_path"):
            _add(config.usage.default_path.value)
    except Exception:
        pass
    try:
        if hasattr(config, "usage") and hasattr(config.usage, "timer_path"):
            _add(config.usage.timer_path.value)
    except Exception:
        pass
    if not roots:
        _add("/media/hdd/movie/")
    return roots


def _parse_mount_server_ip(source_str):
    s = str(source_str or "").strip()
    if s.startswith("//"):
        host = s[2:].split("/", 1)[0]
    elif ":" in s:
        host = s.split(":", 1)[0]
    else:
        return ""
    host = host.strip("[]")
    if "@" in host:
        host = host.rsplit("@", 1)[1]
    return host


def _detect_mount_info(path, mounts_file="/proc/mounts"):
    norm = _normalize_dir_path(path)
    if not norm:
        return False, "", "", ""
    best_mp = ""
    best_src = ""
    best_fs = ""
    try:
        with open(mounts_file, "r") as f:
            for line in f:
                parts = line.split()
                if len(parts) < 3:
                    continue
                m_src, m_mp, m_fs = parts[0], parts[1].replace("\040", " "), parts[2].lower()
                mp_norm = _normalize_dir_path(m_mp)
                if not mp_norm:
                    continue
                if norm == mp_norm or norm.startswith(mp_norm):
                    if len(mp_norm) > len(best_mp):
                        best_mp = mp_norm
                        best_src = m_src
                        best_fs = m_fs
    except Exception:
        return False, "", "", ""
    net_types = ("cifs", "smb3", "nfs", "nfs4", "fuse.sshfs")
    is_net = best_fs in net_types
    srv_ip = _parse_mount_server_ip(best_src) if is_net else ""
    return is_net, srv_ip, best_fs, best_mp


def _map_remote_dirs_to_local_roots(local_roots, remote_roots, remote_dirs):
    if not local_roots or not remote_dirs:
        return []
    r_roots = _sanitize_dir_list(remote_roots, max_items=20)
    if not r_roots:
        r_roots = [remote_dirs[0]]
    # Nejdelsi remote root prvni pro spravne orezani prefixu
    r_roots_sorted = sorted(r_roots, key=len, reverse=True)
    mapped = []
    seen = set()
    for lr in local_roots:
        lr_norm = _normalize_dir_path(lr)
        if not lr_norm:
            continue
        if lr_norm not in seen:
            seen.add(lr_norm)
            mapped.append(lr_norm)
        sub_list = []
        for rd in remote_dirs:
            rd_norm = _normalize_dir_path(rd)
            if not rd_norm:
                continue
            rel = None
            for rr in r_roots_sorted:
                if rd_norm == rr:
                    rel = ""
                    break
                if rd_norm.startswith(rr):
                    rel = rd_norm[len(rr):]
                    break
            if rel:
                cand = _normalize_dir_path(lr_norm + rel)
                if cand and cand not in seen:
                    seen.add(cand)
                    sub_list.append(cand)
        sub_list.sort(key=lambda x: x.lower())
        mapped.extend(sub_list)
        if len(mapped) >= HDD_DIRS_MAX_COUNT:
            break
    return mapped[:HDD_DIRS_MAX_COUNT]


def _scan_hdd_dirs_for_roots(roots, max_depth=HDD_DIRS_MAX_DEPTH, max_count=HDD_DIRS_MAX_COUNT):
    result = []
    seen = set()
    for root in roots:
        r_norm = _normalize_dir_path(root)
        if not r_norm or not os.path.isdir(r_norm):
            continue
        if r_norm not in seen:
            seen.add(r_norm)
            result.append(r_norm)
        sub_dirs = []
        stack = [(r_norm, 0)]
        while stack and (len(result) + len(sub_dirs)) < max_count:
            cur_dir, depth = stack.pop()
            if depth >= max_depth:
                continue
            try:
                children = []
                with os.scandir(cur_dir) as it:
                    for entry in it:
                        try:
                            name = entry.name
                            if not name or name.startswith("."):
                                continue
                            if name.lower() in _HDD_DIRS_IGNORE:
                                continue
                            if entry.is_dir(follow_symlinks=False):
                                child_p = _normalize_dir_path(entry.path)
                                if child_p and child_p not in seen:
                                    seen.add(child_p)
                                    children.append(child_p)
                        except Exception:
                            pass
                children.sort(key=lambda x: x.lower())
                for cp in children:
                    sub_dirs.append(cp)
                    if (len(result) + len(sub_dirs)) >= max_count:
                        break
                    stack.append((cp, depth + 1))
            except Exception:
                pass
        sub_dirs.sort(key=lambda x: x.lower())
        result.extend(sub_dirs)
        if len(result) >= max_count:
            break
    return result[:max_count]


def _update_remote_hdd_dirs(sender_ip, remote_roots, remote_dirs):
    ip_s = str(sender_ip or "").strip()
    if not ip_s:
        return False
    clean_roots = _sanitize_dir_list(remote_roots, max_items=20)
    clean_dirs = _sanitize_dir_list(remote_dirs)
    if not clean_dirs:
        return False

    # Kontrola, zda nektery lokalni root tohoto boxu neni sitovy mount (CIFS/NFS) ze sender_ip
    local_roots = _get_local_hdd_roots()
    net_local_roots = []
    for lr in local_roots:
        is_net, srv_ip, _fs, _mp = _detect_mount_info(lr)
        if is_net and srv_ip == ip_s:
            net_local_roots.append(lr)

    mapped_local = (
        _map_remote_dirs_to_local_roots(net_local_roots, clean_roots, clean_dirs)
        if net_local_roots
        else []
    )

    changed = False
    with _HDD_DIRS_LOCK:
        old_entry = HDD_DIRS_CACHE["remote"].get(ip_s)
        new_entry = {"roots": clean_roots, "dirs": clean_dirs}
        if old_entry != new_entry:
            HDD_DIRS_CACHE["remote"][ip_s] = new_entry
            changed = True
        if mapped_local:
            if (
                HDD_DIRS_CACHE.get("local_dirs") != mapped_local
                or HDD_DIRS_CACHE.get("local_roots") != net_local_roots
                or not HDD_DIRS_CACHE.get("local_is_network")
            ):
                HDD_DIRS_CACHE["local_roots"] = list(net_local_roots)
                HDD_DIRS_CACHE["local_dirs"] = list(mapped_local)
                HDD_DIRS_CACHE["local_is_network"] = True
                changed = True
        if changed:
            _save_hdd_dirs_cache_locked()
    return changed


def get_cached_hdd_dirs(box):
    with _HDD_DIRS_LOCK:
        if box is None:
            return list(HDD_DIRS_CACHE.get("local_dirs", []))
        ip_s = str(box.get("ip", "") or "").strip()
        entry = HDD_DIRS_CACHE.get("remote", {}).get(ip_s)
        if isinstance(entry, dict):
            return list(entry.get("dirs", []))
    return []


def _push_local_hdd_dirs_to_partners():
    with _HDD_DIRS_LOCK:
        if HDD_DIRS_CACHE.get("local_is_network"):
            return
        roots = list(HDD_DIRS_CACHE.get("local_roots", []))
        dirs = list(HDD_DIRS_CACHE.get("local_dirs", []))
    if not dirs:
        return
    body = json.dumps({"roots": roots, "dirs": dirs}).encode("utf-8")

    def _send_one(b):
        try:
            url = "http://%s:%d/rt499_dirs" % (b["ip"], HDD_DIRS_SYNC_PORT)
            req = urllib.request.Request(
                url,
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=2.0) as resp:
                resp.read()
        except Exception:
            pass

    for b in get_active_boxes():
        try:
            threading.Thread(target=_send_one, args=(b,), daemon=True).start()
        except Exception:
            pass


def _pull_remote_hdd_dirs_from_box(box, timeout=2.0):
    if not box or not box.get("ip"):
        return False
    try:
        url = "http://%s:%d/rt499_dirs" % (box["ip"], HDD_DIRS_SYNC_PORT)
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(65536)
        data = json.loads(raw.decode("utf-8", errors="ignore"))
        if isinstance(data, dict) and not data.get("local_is_network"):
            r_roots = data.get("roots", [])
            r_dirs = data.get("dirs", [])
            if isinstance(r_dirs, list) and r_dirs:
                _update_remote_hdd_dirs(box["ip"], r_roots, r_dirs)
                return True
    except Exception:
        pass
    return False


def _pull_all_remote_hdd_dirs_async():
    if is_plugin_disabled() or not is_hdd_folder_picker_enabled():
        return

    def _worker():
        for b in get_active_boxes():
            _pull_remote_hdd_dirs_from_box(b, timeout=2.0)

    try:
        threading.Thread(target=_worker, daemon=True).start()
    except Exception:
        pass


def _rescan_local_hdd_dirs_and_push(force_push=False):
    roots = _get_local_hdd_roots()
    local_disk_roots = []
    has_net_root = False
    for r in roots:
        is_net, _srv_ip, _fs, _mp = _detect_mount_info(r)
        if is_net:
            has_net_root = True
        else:
            local_disk_roots.append(r)

    if not local_disk_roots:
        if has_net_root:
            with _HDD_DIRS_LOCK:
                if not HDD_DIRS_CACHE.get("local_is_network"):
                    HDD_DIRS_CACHE["local_is_network"] = True
                    _save_hdd_dirs_cache_locked()
        return [], False

    scanned = _scan_hdd_dirs_for_roots(local_disk_roots)
    changed = False
    with _HDD_DIRS_LOCK:
        if (
            HDD_DIRS_CACHE.get("local_dirs") != scanned
            or HDD_DIRS_CACHE.get("local_roots") != local_disk_roots
            or HDD_DIRS_CACHE.get("local_is_network")
        ):
            HDD_DIRS_CACHE["local_roots"] = list(local_disk_roots)
            HDD_DIRS_CACHE["local_dirs"] = list(scanned)
            HDD_DIRS_CACHE["local_is_network"] = False
            _save_hdd_dirs_cache_locked()
            changed = True

    if (changed or force_push) and scanned:
        _push_local_hdd_dirs_to_partners()
    return scanned, changed


def _allowed_sync_sender_ips():
    allowed = set(["127.0.0.1"])
    for b in get_active_boxes():
        ip_s = str(b.get("ip", "") or "").strip()
        if ip_s:
            allowed.add(ip_s)
    for lr in _get_local_hdd_roots():
        is_net, srv_ip, _fs, _mp = _detect_mount_info(lr)
        if is_net and srv_ip:
            allowed.add(srv_ip)
    return allowed


def _is_private_lan_ip(ip_str):
    ip_s = str(ip_str or "").strip()
    if not ip_s:
        return False
    if ip_s in ("127.0.0.1", "::1") or ip_s in _allowed_sync_sender_ips():
        return True
    if ip_s.startswith("10.") or ip_s.startswith("192.168."):
        return True
    if ip_s.startswith("172."):
        parts = ip_s.split(".")
        if len(parts) == 4:
            try:
                second = int(parts[1])
                if 16 <= second <= 31:
                    return True
            except Exception:
                pass
    return False


def _extract_timer_rel_info(timer_item):
    raw_fn = str(timer_item.get("filename") or "").strip()
    if raw_fn.lower() == "none":
        raw_fn = ""
    if not raw_fn:
        t_obj = timer_item.get("local_obj")
        if t_obj is not None:
            raw_fn = _get_timer_entry_filename(t_obj)
            if raw_fn.lower() == "none":
                raw_fn = ""

    raw_dir = str(timer_item.get("dirname") or "").strip()
    if raw_dir.lower() == "none":
        raw_dir = ""
    norm_dir = _normalize_dir_path(raw_dir) if raw_dir.startswith("/") else ""

    if raw_fn and raw_fn.startswith("/"):
        ts_path = raw_fn if raw_fn.endswith(".ts") else (raw_fn + ".ts")
        basename = os.path.basename(ts_path)
        dir_part = _normalize_dir_path(os.path.dirname(ts_path)) or norm_dir
    else:
        ts_path = ""
        basename = ""
        dir_part = norm_dir

    rel_sub = ""
    if dir_part:
        low_dir = dir_part.lower()
        mv_pos = low_dir.rfind("/movie/")
        if mv_pos >= 0:
            sub = dir_part[mv_pos + 7:].strip("/")
            if sub:
                rel_sub = sub + "/"
        else:
            known_roots = []
            with _HDD_DIRS_LOCK:
                known_roots.extend(HDD_DIRS_CACHE.get("local_roots", []))
                for info in HDD_DIRS_CACHE.get("remote", {}).values():
                    if isinstance(info, dict):
                        known_roots.extend(info.get("roots", []))
            known_roots = sorted(
                _sanitize_dir_list(known_roots, max_items=40), key=len, reverse=True
            )
            for kr in known_roots:
                if dir_part == kr:
                    rel_sub = ""
                    break
                if dir_part.startswith(kr):
                    sub = dir_part[len(kr):].strip("/")
                    if sub:
                        rel_sub = sub + "/"
                    break

    return ts_path, basename, dir_part, rel_sub


def _get_timer_entry_filename(timer_obj):
    if timer_obj is None:
        return ""
    for attr in ("Filename", "PVRFilename"):
        try:
            val = str(getattr(timer_obj, attr, "") or "").strip()
            if val and val.lower() != "none":
                return val
        except Exception:
            pass
    return ""


_MOUNT_SKIP_FS = {
    "autofs", "tmpfs", "devtmpfs", "proc", "sysfs", "cgroup", "cgroup2",
    "squashfs", "overlay", "rpc_pipefs", "debugfs", "tracefs", "devpts",
    "mqueue", "hugetlbfs", "fusectl", "securityfs", "pstore", "configfs",
}
_GENERIC_MOUNT_SEGS = {
    "media", "mnt", "net", "autofs", "hdd", "usb", "cf", "sd", "mmc",
    "movie", "movies", "share", "public", "harddisk", "disk", "nas", "storage",
}


def _get_all_local_media_roots(mounts_file="/proc/mounts"):
    # Vrati vychozi cesty OpenATV plus vsechny pripojene lokalni i sitove mounty v /media/ a /mnt/
    roots = []

    def _add(p):
        np = _normalize_dir_path(p)
        if np and np not in roots:
            roots.append(np)

    for r in _get_local_hdd_roots():
        _add(r)

    try:
        with open(mounts_file, "r") as f:
            for line in f:
                parts = line.split()
                if len(parts) < 3:
                    continue
                m_mp = parts[1].replace("\040", " ")
                m_fs = parts[2].lower()
                if m_fs in _MOUNT_SKIP_FS:
                    continue
                mp_norm = _normalize_dir_path(m_mp)
                if not mp_norm:
                    continue
                if not (mp_norm.startswith("/media/") or mp_norm.startswith("/mnt/")):
                    continue
                mv_sub = mp_norm + "movie/"
                try:
                    if os.path.isdir(mv_sub):
                        _add(mv_sub)
                except Exception:
                    pass
                _add(mp_norm)
    except Exception:
        pass
    return roots


def _extract_rel_sub_candidates(dir_part, mounts_file="/proc/mounts"):
    # Z libovolne cesty vytvori seznam moznych relativnich podslozek nezavisle na nazvu mountu
    if not dir_part:
        return []
    nd = _normalize_dir_path(dir_part)
    if not nd:
        return []

    cands = []

    def _add_rel(sub_str):
        clean = str(sub_str or "").strip("/")
        if clean:
            val = clean + "/"
            if val not in cands:
                cands.append(val)

    low_dir = nd.lower()
    mv_pos = low_dir.rfind("/movie/")
    if mv_pos >= 0:
        _add_rel(nd[mv_pos + 7:])

    known_roots = []
    with _HDD_DIRS_LOCK:
        known_roots.extend(HDD_DIRS_CACHE.get("local_roots", []))
        for info in HDD_DIRS_CACHE.get("remote", {}).values():
            if isinstance(info, dict):
                known_roots.extend(info.get("roots", []))
    try:
        with open(mounts_file, "r") as f:
            for line in f:
                parts = line.split()
                if len(parts) < 3:
                    continue
                m_mp = _normalize_dir_path(parts[1].replace("\040", " "))
                if m_mp and (m_mp.startswith("/media/") or m_mp.startswith("/mnt/")):
                    known_roots.append(m_mp)
                    known_roots.append(m_mp + "movie/")
    except Exception:
        pass

    for kr in sorted(_sanitize_dir_list(known_roots, max_items=60), key=len, reverse=True):
        if nd == kr:
            break
        if nd.startswith(kr):
            _add_rel(nd[len(kr):])

    # Univerzalni zaloha pro cizi mount bez /movie/ (napr. /media/net/HarddiskSF8008/Filmy/Akcni/)
    segs = [s for s in nd.strip("/").split("/") if s]
    if len(segs) >= 2:
        # Preskocime typicky mount prefix (/media/net/<share>/ nebo /mnt/net/<share>/ nebo /media/<dev>/)
        if segs[0].lower() in ("media", "mnt"):
            if len(segs) >= 4 and segs[1].lower() in ("net", "autofs"):
                _add_rel("/".join(segs[3:]))
            elif len(segs) >= 3:
                _add_rel("/".join(segs[2:]))
        # Posledni 1 az 3 slozky, pokud prvni z nich neni obecny nazev mountu
        for tail_n in (3, 2, 1):
            if len(segs) >= tail_n:
                tail = segs[-tail_n:]
                if tail[0].lower() not in _GENERIC_MOUNT_SEGS:
                    _add_rel("/".join(tail))

    return cands


def _deep_scan_local_dirs(target_roots, max_depth=4, max_dirs=300):
    # Bezpecne dohledani podslozek bez smycek symlinku pro pripady vypnute cache slozek
    found_dirs = []
    seen_real = set()
    queue = []
    for r in target_roots:
        nr = _normalize_dir_path(r)
        if not nr or not os.path.isdir(nr):
            continue
        try:
            rp = os.path.realpath(nr)
        except Exception:
            rp = nr
        if rp in seen_real:
            continue
        seen_real.add(rp)
        queue.append((nr, 0))
        found_dirs.append(nr)

    while queue and len(found_dirs) < max_dirs:
        cur_d, depth = queue.pop(0)
        if depth >= max_depth:
            continue
        try:
            with os.scandir(cur_d) as it:
                for entry in it:
                    if not entry.name or entry.name.startswith("."):
                        continue
                    try:
                        if not entry.is_dir(follow_symlinks=False):
                            continue
                    except Exception:
                        continue
                    sub_d = _normalize_dir_path(entry.path)
                    if not sub_d:
                        continue
                    try:
                        rp = os.path.realpath(sub_d)
                    except Exception:
                        rp = sub_d
                    if rp in seen_real:
                        continue
                    seen_real.add(rp)
                    found_dirs.append(sub_d)
                    queue.append((sub_d, depth + 1))
                    if len(found_dirs) >= max_dirs:
                        break
        except Exception:
            continue
    return found_dirs


def _lookup_local_timer_filename_fallback(q_timer):
    # Dohleda skutecny Filename/PVRFilename a dirname z mistniho RecordTimer (pro OpenATV 8.0 / chybejici e2filename)
    if not isinstance(q_timer, dict):
        return "", ""
    try:
        nav = getattr(NavigationInstance, "instance", None)
        rec_timer = getattr(nav, "RecordTimer", None) if nav is not None else None
        if rec_timer is None:
            return "", ""
        t_name = str(q_timer.get("name") or "").strip().lower()
        t_begin = int(q_timer.get("begin") or 0)
        t_end = int(q_timer.get("end") or 0)
        if not t_name and t_begin <= 0:
            return "", ""
        all_objs = list(getattr(rec_timer, "processed_timers", [])) + list(
            getattr(rec_timer, "timer_list", [])
        )
        for cand in all_objs:
            try:
                cb = int(getattr(cand, "begin", 0) or 0)
                ce = int(getattr(cand, "end", 0) or 0)
                cn = str(getattr(cand, "name", "") or "").strip().lower()
                if t_begin > 0 and abs(cb - t_begin) > 60:
                    continue
                if t_end > 0 and abs(ce - t_end) > 60:
                    continue
                if t_name and cn != t_name:
                    continue
                fn = _get_timer_entry_filename(cand)
                dn = str(getattr(cand, "dirname", "") or "").strip()
                if fn or dn:
                    return fn, dn
            except Exception:
                continue
    except Exception:
        pass
    return "", ""


def _find_recording_on_local_fs(timer_item, physical_only=False, allow_deep_scan=False):
    ts_path, basename, dir_part, rel_sub = _extract_timer_rel_info(timer_item)
    rel_cands = []
    if rel_sub:
        rel_cands.append(rel_sub)
    for rc in _extract_rel_sub_candidates(dir_part):
        if rc not in rel_cands:
            rel_cands.append(rc)

    raw_roots = []
    for r in _get_all_local_media_roots():
        nr = _normalize_dir_path(r)
        if nr and nr not in raw_roots:
            raw_roots.append(nr)
    with _HDD_DIRS_LOCK:
        for r in HDD_DIRS_CACHE.get("local_roots", []):
            nr = _normalize_dir_path(r)
            if nr and nr not in raw_roots:
                raw_roots.append(nr)
        cached_local_dirs = list(HDD_DIRS_CACHE.get("local_dirs", []))

    target_roots = []
    phys_roots = []
    net_roots = []
    net_srv_ip = ""
    for r in raw_roots:
        is_net, srv_ip, _fs, _mp = _detect_mount_info(r)
        if is_net:
            if srv_ip and not net_srv_ip:
                net_srv_ip = srv_ip
            if not physical_only:
                target_roots.append(r)
                net_roots.append(r)
        else:
            target_roots.append(r)
            phys_roots.append(r)

    if physical_only and not phys_roots:
        return "", True, net_srv_ip

    # Sestaveni prioritniho seznamu cilovych adresaru (fyzicke disky maji prednost pred sitovymi mounty)
    cand_dirs = []
    phys_cand_dirs = []
    net_cand_dirs = []

    def _is_under_any(path_n, root_list):
        return any(path_n == rr or path_n.startswith(rr) for rr in root_list)

    def _add_cand(d):
        nd = _normalize_dir_path(d)
        if not nd or nd in cand_dirs:
            return
        in_phys = _is_under_any(nd, phys_roots)
        in_net = (not in_phys) and _is_under_any(nd, net_roots)
        if physical_only and not in_phys:
            return
        cand_dirs.append(nd)
        if in_phys:
            phys_cand_dirs.append(nd)
        elif in_net:
            net_cand_dirs.append(nd)
        else:
            _dn_net, _dn_srv, _dn_fs, _dn_mp = _detect_mount_info(nd)
            if _dn_net:
                net_cand_dirs.append(nd)
            else:
                phys_cand_dirs.append(nd)

    if dir_part:
        _add_cand(dir_part)
    for r in phys_roots:
        for rc in rel_cands:
            _add_cand(r + rc)
        _add_cand(r)
    if not physical_only:
        for r in net_roots:
            for rc in rel_cands:
                _add_cand(r + rc)
            _add_cand(r)

    # 1. Rychla kontrola podle presneho nazvu souboru (stat ~1 ms)
    if basename:
        if ts_path and (
            not physical_only
            or _is_under_any(ts_path, phys_roots)
        ):
            if os.path.isfile(ts_path):
                return ts_path, False, net_srv_ip
        for cdir in cand_dirs:
            cand_file = cdir + basename
            if os.path.isfile(cand_file):
                return cand_file, False, net_srv_ip
        # Kontrola v dalsich znamych podslozkach v cache (nejprve fyzicke disky, u sitovych omezeno)
        net_cache_checked = 0
        for cdir in cached_local_dirs:
            nd = _normalize_dir_path(cdir)
            if not nd or nd in cand_dirs:
                continue
            in_phys = _is_under_any(nd, phys_roots)
            if physical_only and not in_phys:
                continue
            if not in_phys:
                net_cache_checked += 1
                if net_cache_checked > 40:
                    continue
            cand_file = nd + basename
            if os.path.isfile(cand_file):
                return cand_file, False, net_srv_ip

    # 1b. Hluboke prohledani podslozek VYHRADNE na fyzickych lokalnich discich (nikdy pres CIFS/NFS!)
    deep_dirs = []
    if allow_deep_scan and phys_roots:
        deep_dirs = _deep_scan_local_dirs(phys_roots, max_depth=4, max_dirs=300)
        if basename:
            for ddir in deep_dirs:
                if ddir in cand_dirs:
                    continue
                cand_file = ddir + basename
                if os.path.isfile(cand_file):
                    return cand_file, False, net_srv_ip

    # 2. Zaloha podle .ts.meta: na fyzickych discich plne; na sitovem mountu jen pokud server neni nas Enigma2 box
    target_name = str(timer_item.get("name") or "").strip().lower()
    target_begin = int(timer_item.get("begin") or 0)
    if target_name:
        meta_dirs = list(phys_cand_dirs)
        if allow_deep_scan and deep_dirs:
            for ddir in deep_dirs:
                if ddir not in meta_dirs:
                    meta_dirs.append(ddir)
        if not physical_only and net_cand_dirs:
            # Pokud sitovy mount miri na jiny nas Enigma2 box, prohleda si ho sam lokalne pres port 49980 (100x rychleji)
            peer_ips = set(str(b.get("ip") or "").strip() for b in get_active_boxes())
            if not (net_srv_ip and net_srv_ip in peer_ips):
                for ndir in net_cand_dirs[:2]:
                    if ndir not in meta_dirs:
                        meta_dirs.append(ndir)
        for sdir in meta_dirs:
            if not os.path.isdir(sdir):
                continue
            try:
                with os.scandir(sdir) as it:
                    for entry in it:
                        if not entry.name.endswith(".ts.meta"):
                            continue
                        ts_cand = entry.path[:-5]
                        if not os.path.isfile(ts_cand):
                            continue
                        try:
                            with open(entry.path, "r", encoding="utf-8", errors="ignore") as mf:
                                mlines = [mf.readline().strip() for _ in range(4)]
                            m_title = mlines[1].lower() if len(mlines) > 1 else ""
                            m_ts = (
                                int(mlines[3])
                                if (len(mlines) > 3 and mlines[3].isdigit())
                                else 0
                            )
                            if m_title == target_name:
                                if (
                                    target_begin == 0
                                    or m_ts == 0
                                    or abs(m_ts - target_begin) < 3600
                                ):
                                    return ts_cand, False, net_srv_ip
                        except Exception:
                            pass
            except Exception:
                pass

    return "", False, net_srv_ip


def _get_local_recording_stats(ts_path, timer_item=None):
    size_bytes = 0
    dur_sec = 0
    if not ts_path or not os.path.isfile(ts_path):
        return 0, 0

    try:
        size_bytes = int(os.path.getsize(ts_path))
    except Exception:
        size_bytes = 0

    # 1. Delka z .ts.meta (radek 5 = delka v 90 kHz PTS ticich)
    meta_path = ts_path + ".meta"
    if os.path.isfile(meta_path):
        try:
            with open(meta_path, "r", encoding="utf-8", errors="ignore") as mf:
                mlines = [mf.readline().strip() for _ in range(7)]
            if len(mlines) > 5 and mlines[5]:
                pts_len = int(float(mlines[5]))
                if pts_len > 0:
                    cand_s = int(pts_len // 90000)
                    if 0 < cand_s < 172800:
                        dur_sec = cand_s
            if size_bytes <= 0 and len(mlines) > 6 and mlines[6]:
                cand_sz = int(float(mlines[6]))
                if cand_sz > 0:
                    size_bytes = cand_sz
        except Exception:
            pass

    # 2. Zaloha: delka z .ts.ap (prvni a posledni 16B zaznam: >QQ offset, pts)
    if dur_sec <= 0:
        ap_path = ts_path + ".ap"
        if os.path.isfile(ap_path):
            try:
                with open(ap_path, "rb") as af:
                    af.seek(0, 2)
                    ap_sz = af.tell()
                    if ap_sz >= 32:
                        af.seek(0)
                        _off0, pts0 = struct.unpack(">QQ", af.read(16))
                        last_pos = ((ap_sz // 16) - 1) * 16
                        af.seek(last_pos)
                        _off1, pts1 = struct.unpack(">QQ", af.read(16))
                        pts_diff = pts1 - pts0
                        if pts_diff < 0:
                            pts_diff += 1 << 33
                        cand_s = int(pts_diff // 90000)
                        if 0 < cand_s < 172800:
                            dur_sec = cand_s
            except Exception:
                pass

    # 3. Zaloha z casu casovace (end - begin)
    if dur_sec <= 0 and isinstance(timer_item, dict):
        try:
            b_ts = int(timer_item.get("begin") or 0)
            e_ts = int(timer_item.get("end") or 0)
            if b_ts > 0 and e_ts > b_ts:
                dur_sec = e_ts - b_ts
        except Exception:
            pass

    return int(dur_sec), int(size_bytes)


def _format_recording_duration_size(duration_sec, size_bytes):
    dur_str = ""
    try:
        d_s = int(duration_sec or 0)
        if d_s > 0:
            dur_str = "%02d:%02d" % (d_s // 60, d_s % 60)
    except Exception:
        dur_str = ""

    size_str = ""
    try:
        sz = int(size_bytes or 0)
        if sz > 0:
            gb_lim = 1024 * 1024 * 1024
            mb_lim = 1024 * 1024
            if sz >= gb_lim:
                size_str = "%.2f GB" % (sz / float(gb_lim))
            else:
                mb_val = sz / float(mb_lim)
                if mb_val >= 10.0:
                    size_str = "%d MB" % int(round(mb_val))
                elif mb_val >= 0.1:
                    size_str = "%.1f MB" % mb_val
                else:
                    size_str = "< 1 MB"
    except Exception:
        size_str = ""

    if dur_str and size_str:
        return "%s / %s" % (dur_str, size_str)
    if dur_str:
        return dur_str
    if size_str:
        return size_str
    return ""


REC_STATS_CACHE_FILE = "/etc/enigma2/remotetimer499_recstats.json"
REC_STATS_MAX_KEYS = 400
REC_STATS_MAX_AGE_SEC = 35 * 86400
_REC_STATS_LOCK = threading.Lock()
REC_STATS_CACHE = {}
_REC_TIMER_HOOKED = False


def _rec_stats_keys_for_timer(timer_item, resolved_ts_path=""):
    keys = []
    if not isinstance(timer_item, dict):
        timer_item = {}

    # 1. Klic podle nazvu .ts souboru (shodny napric vsemi boxy bez ohledu na mount cestu)
    for raw_p in (resolved_ts_path, timer_item.get("filename")):
        s = str(raw_p or "").strip()
        if not s or s.lower() == "none":
            continue
        base = os.path.basename(s.replace("\\", "/")).strip()
        if not base:
            continue
        if not base.lower().endswith(".ts"):
            base += ".ts"
        k_fn = "f:" + base.lower()
        if k_fn not in keys:
            keys.append(k_fn)

    # 2. Klic podle casu a nazvu poradu (zaloha kdyz chybi Filename)
    try:
        b_ts = int(timer_item.get("begin") or 0)
        e_ts = int(timer_item.get("end") or 0)
    except Exception:
        b_ts, e_ts = 0, 0
    nm = str(timer_item.get("name") or "").strip().lower()
    if b_ts > 0 and nm:
        k_tm = "t:%d:%d:%s" % (b_ts, e_ts, nm)
        if k_tm not in keys:
            keys.append(k_tm)
    return keys


def _prune_rec_stats_locked(now_ts=None):
    if now_ts is None:
        now_ts = int(time.time())
    cutoff = now_ts - REC_STATS_MAX_AGE_SEC
    changed = False
    for k in list(REC_STATS_CACHE.keys()):
        v = REC_STATS_CACHE.get(k)
        if not isinstance(v, dict):
            del REC_STATS_CACHE[k]
            changed = True
            continue
        ts_val = int(v.get("ts") or 0)
        if ts_val > 0 and ts_val < cutoff:
            del REC_STATS_CACHE[k]
            changed = True
    if len(REC_STATS_CACHE) > REC_STATS_MAX_KEYS:
        ordered = sorted(
            REC_STATS_CACHE.items(),
            key=lambda kv: int(kv[1].get("ts") or 0),
        )
        drop_n = len(REC_STATS_CACHE) - REC_STATS_MAX_KEYS
        for k, _v in ordered[:drop_n]:
            REC_STATS_CACHE.pop(k, None)
            changed = True
    return changed


def _save_rec_stats_cache_locked():
    # Zapisuje JSON do flash pouze pri skutecne zmene (nulove opotrebeni flash)
    try:
        payload = {"stats": dict(REC_STATS_CACHE)}
        tmp_path = REC_STATS_CACHE_FILE + ".tmp"
        with open(tmp_path, "w") as f:
            json.dump(payload, f)
        os.replace(tmp_path, REC_STATS_CACHE_FILE)
    except Exception:
        pass


_LOCAL_LAN_IP_CACHE = ("", 0.0)


def _get_local_lan_ip_cached():
    global _LOCAL_LAN_IP_CACHE
    cached_ip, cached_at = _LOCAL_LAN_IP_CACHE
    now_m = time.monotonic()
    if cached_ip and (now_m - cached_at) < 120.0:
        return cached_ip
    peer_ip = None
    try:
        boxes = get_active_boxes()
        if boxes:
            peer_ip = boxes[0].get("ip")
    except Exception:
        peer_ip = None
    ip_s = _get_local_lan_ip(peer_ip)
    if ip_s:
        _LOCAL_LAN_IP_CACHE = (ip_s, now_m)
    return ip_s


def _determine_host_ip_for_local_path(ts_path):
    # Urci IP boxu, ktery muze soubor primo a rychle smazat ze sveho FS (fyzicky disk nebo NAS mount)
    p = str(ts_path or "").strip()
    if not p or not p.startswith("/"):
        return ""
    is_net, srv_ip, _fs, _mp = _detect_mount_info(p)
    if is_net and srv_ip:
        try:
            peer_ips = set(str(b.get("ip") or "").strip() for b in get_active_boxes())
            if srv_ip in peer_ips:
                # Soubor je fyzicky na jinem nasem Enigma2 boxu - neukladame klientskou CIFS/NFS cestu jako serverovou
                return ""
        except Exception:
            pass
    return _get_local_lan_ip_cached() or "LOCAL"


def _load_rec_stats_cache():
    if not os.path.exists(REC_STATS_CACHE_FILE):
        return
    try:
        with open(REC_STATS_CACHE_FILE, "r") as f:
            raw = json.load(f)
        if not isinstance(raw, dict):
            return
        raw_stats = raw.get("stats", raw)
        if not isinstance(raw_stats, dict):
            return
        now_ts = int(time.time())
        clean = {}
        for k, v in raw_stats.items():
            ks = str(k or "").strip()
            if not ks or not isinstance(v, dict):
                continue
            try:
                dur = max(0, int(v.get("dur") or 0))
                sz = max(0, int(v.get("size") or 0))
                ts_v = int(v.get("ts") or now_ts)
            except Exception:
                continue
            hip = str(v.get("host_ip") or "").strip()
            pth = str(v.get("path") or "").strip()
            if pth and not pth.startswith("/"):
                pth = ""
            if dur > 0 or sz > 0 or (pth and hip):
                rec_e = {"dur": dur, "size": sz, "ts": ts_v}
                if hip:
                    rec_e["host_ip"] = hip
                if pth:
                    rec_e["path"] = pth
                clean[ks] = rec_e
        with _REC_STATS_LOCK:
            REC_STATS_CACHE.clear()
            REC_STATS_CACHE.update(clean)
            if _prune_rec_stats_locked(now_ts):
                _save_rec_stats_cache_locked()
    except Exception:
        pass


def _merge_rec_stats_entries(entries_dict):
    if not isinstance(entries_dict, dict) or not entries_dict:
        return False
    now_ts = int(time.time())
    changed = False
    with _REC_STATS_LOCK:
        for k, v in entries_dict.items():
            ks = str(k or "").strip()
            if not ks or len(ks) > 300 or not isinstance(v, dict):
                continue
            try:
                dur = max(0, int(v.get("dur") or 0))
                sz = max(0, int(v.get("size") or 0))
                ts_v = int(v.get("ts") or now_ts)
            except Exception:
                continue
            hip = str(v.get("host_ip") or "").strip()
            pth = str(v.get("path") or "").strip()
            if pth and not pth.startswith("/"):
                pth = ""
            if dur <= 0 and sz <= 0 and not (hip and pth):
                continue
            old = REC_STATS_CACHE.get(ks)
            old_dur = int(old.get("dur") or 0) if isinstance(old, dict) else 0
            old_sz = int(old.get("size") or 0) if isinstance(old, dict) else 0
            old_ts = int(old.get("ts") or 0) if isinstance(old, dict) else 0
            old_hip = str(old.get("host_ip") or "").strip() if isinstance(old, dict) else ""
            old_pth = str(old.get("path") or "").strip() if isinstance(old, dict) else ""

            final_dur = dur if dur > 0 else old_dur
            final_sz = sz if sz > 0 else old_sz
            final_hip = hip if (hip and pth) else old_hip
            final_pth = pth if (hip and pth) else old_pth
            final_ts = max(ts_v, old_ts)

            new_rec = {"dur": final_dur, "size": final_sz, "ts": final_ts}
            if final_hip:
                new_rec["host_ip"] = final_hip
            if final_pth:
                new_rec["path"] = final_pth

            if old != new_rec:
                REC_STATS_CACHE[ks] = new_rec
                changed = True
        if changed:
            _prune_rec_stats_locked(now_ts)
            _save_rec_stats_cache_locked()
    return changed


def _store_rec_stats_for_timer(timer_item, dur_sec, size_bytes, resolved_ts_path="", push=True, host_ip=""):
    try:
        dur = max(0, int(dur_sec or 0))
        sz = max(0, int(size_bytes or 0))
    except Exception:
        return False
    ts_p = str(resolved_ts_path or "").strip()
    if ts_p and ts_p.startswith("/") and not ts_p.lower().endswith(".ts"):
        ts_p = ts_p + ".ts"
    elif not ts_p.startswith("/"):
        ts_p = ""
    h_ip = str(host_ip or "").strip()
    if dur <= 0 and sz <= 0 and not (h_ip and ts_p):
        return False
    keys = _rec_stats_keys_for_timer(timer_item, resolved_ts_path=ts_p)
    if not keys:
        return False
    now_ts = int(time.time())
    local_entry = {"dur": dur, "size": sz, "ts": now_ts}
    if h_ip and ts_p:
        local_entry["host_ip"] = h_ip
        local_entry["path"] = ts_p
    new_entries = {k: dict(local_entry) for k in keys}
    changed = _merge_rec_stats_entries(new_entries)
    if push and changed:
        # Partnerskym boxum neposilame placeholder "LOCAL" bez realne LAN IP
        if h_ip == "LOCAL":
            push_entry = {"dur": dur, "size": sz, "ts": now_ts}
            if dur > 0 or sz > 0:
                _push_rec_stats_to_partners({k: dict(push_entry) for k in keys})
        else:
            _push_rec_stats_to_partners(new_entries)
    return changed


def _get_cached_rec_location(timer_item):
    # Vrati (host_ip, ts_path) z REC_STATS_CACHE pro bleskove prime smazani/prehrani bez skenovani disku
    keys = _rec_stats_keys_for_timer(timer_item)
    if not keys:
        return "", ""
    with _REC_STATS_LOCK:
        for k in keys:
            entry = REC_STATS_CACHE.get(k)
            if isinstance(entry, dict):
                hip = str(entry.get("host_ip") or "").strip()
                pth = str(entry.get("path") or "").strip()
                if hip and pth and pth.startswith("/"):
                    return hip, pth
    return "", ""


def _update_cached_rec_location(timer_item, host_ip, new_ts_path, push=True):
    # Aktualizuje ulozenou fyzickou cestu zaznamu (napr. po presunu >> nebo nalezeni souboru)
    hip = str(host_ip or "").strip()
    pth = str(new_ts_path or "").strip()
    if not hip or not pth or not pth.startswith("/"):
        return False
    if not pth.lower().endswith(".ts"):
        pth = pth + ".ts"
    keys = _rec_stats_keys_for_timer(timer_item, resolved_ts_path=pth)
    if not keys:
        return False
    dur_ex, sz_ex = 0, 0
    with _REC_STATS_LOCK:
        for k in keys:
            old = REC_STATS_CACHE.get(k)
            if isinstance(old, dict):
                dur_ex = max(dur_ex, int(old.get("dur") or 0))
                sz_ex = max(sz_ex, int(old.get("size") or 0))
    return _store_rec_stats_for_timer(
        timer_item,
        dur_ex,
        sz_ex,
        resolved_ts_path=pth,
        push=push,
        host_ip=hip,
    )


def _remove_rec_stats_for_timers(timer_items):
    if not timer_items:
        return
    _remove_rec_resume_for_timers(timer_items)
    keys_to_drop = []
    for t in timer_items:
        if isinstance(t, dict):
            keys_to_drop.extend(_rec_stats_keys_for_timer(t))
    if not keys_to_drop:
        return
    changed = False
    with _REC_STATS_LOCK:
        for k in keys_to_drop:
            if k in REC_STATS_CACHE:
                del REC_STATS_CACHE[k]
                changed = True
        if changed:
            _save_rec_stats_cache_locked()


REC_RESUME_CACHE_FILE = "/etc/enigma2/remotetimer499_resume.json"
REC_RESUME_MAX_KEYS = 400
REC_RESUME_MAX_AGE_SEC = 60 * 86400
_REC_RESUME_LOCK = threading.Lock()
REC_RESUME_CACHE = {}

_PROG_CIRCLE_DIR = "/tmp/rt499_prog_circles"
_PROG_CIRCLE_STEPS = 20
_PROG_CIRCLE_PIXMAPS = {}
_PROG_CIRCLE_LOCK = threading.Lock()


def _format_resume_hms(secs):
    s = max(0, int(secs or 0))
    h = s // 3600
    m = (s % 3600) // 60
    sec = s % 60
    if h > 0:
        return "%d:%02d:%02d" % (h, m, sec)
    return "%02d:%02d" % (m, sec)


def _prune_rec_resume_locked(now_ts=None):
    if now_ts is None:
        now_ts = int(time.time())
    cutoff = now_ts - REC_RESUME_MAX_AGE_SEC
    changed = False
    for k in list(REC_RESUME_CACHE.keys()):
        v = REC_RESUME_CACHE.get(k)
        if not isinstance(v, dict):
            del REC_RESUME_CACHE[k]
            changed = True
            continue
        ts_val = int(v.get("ts") or 0)
        if ts_val > 0 and ts_val < cutoff:
            del REC_RESUME_CACHE[k]
            changed = True
    if len(REC_RESUME_CACHE) > REC_RESUME_MAX_KEYS:
        ordered = sorted(
            REC_RESUME_CACHE.items(),
            key=lambda kv: int((kv[1] or {}).get("ts") or 0),
        )
        drop_n = len(REC_RESUME_CACHE) - REC_RESUME_MAX_KEYS
        for k, _v in ordered[:drop_n]:
            REC_RESUME_CACHE.pop(k, None)
            changed = True
    return changed


def _save_rec_resume_cache_locked():
    try:
        payload = {"resume": dict(REC_RESUME_CACHE)}
        tmp_path = REC_RESUME_CACHE_FILE + ".tmp"
        with open(tmp_path, "w") as f:
            json.dump(payload, f)
        os.replace(tmp_path, REC_RESUME_CACHE_FILE)
    except Exception:
        pass


def _load_rec_resume_cache():
    if not os.path.exists(REC_RESUME_CACHE_FILE):
        return
    try:
        with open(REC_RESUME_CACHE_FILE, "r") as f:
            raw = json.load(f)
        if not isinstance(raw, dict):
            return
        raw_map = raw.get("resume", raw)
        if not isinstance(raw_map, dict):
            return
        now_ts = int(time.time())
        clean = {}
        for k, v in raw_map.items():
            ks = str(k or "").strip()
            if not ks or not isinstance(v, dict):
                continue
            try:
                pos_v = max(0, int(v.get("pos") or 0))
                dur_v = max(0, int(v.get("dur") or 0))
                done_v = bool(v.get("done", False))
                ts_v = int(v.get("ts") or now_ts)
            except Exception:
                continue
            if done_v or pos_v >= 5:
                clean[ks] = {"pos": pos_v, "dur": dur_v, "done": done_v, "ts": ts_v}
        with _REC_RESUME_LOCK:
            REC_RESUME_CACHE.clear()
            REC_RESUME_CACHE.update(clean)
            if _prune_rec_resume_locked(now_ts):
                _save_rec_resume_cache_locked()
    except Exception:
        pass


def _store_rec_resume_for_timer(timer_item, pos_sec, dur_sec, finished=False, resolved_ts_path=""):
    try:
        pos_v = max(0, int(pos_sec or 0))
        dur_v = max(0, int(dur_sec or 0))
    except Exception:
        return False
    done_v = bool(finished)
    if not done_v and dur_v > 30:
        if pos_v >= (dur_v - 15) or (float(pos_v) / float(dur_v)) >= 0.97:
            done_v = True
    if done_v:
        if dur_v > 0:
            pos_v = dur_v
    elif pos_v < 5:
        return False

    keys = _rec_stats_keys_for_timer(timer_item, resolved_ts_path=resolved_ts_path)
    if not keys:
        return False

    now_ts = int(time.time())
    entry = {"pos": pos_v, "dur": dur_v, "done": done_v, "ts": now_ts}
    with _REC_RESUME_LOCK:
        for k in keys:
            REC_RESUME_CACHE[k] = dict(entry)
        _prune_rec_resume_locked(now_ts)
        _save_rec_resume_cache_locked()
    return True


def _remove_rec_resume_for_timers(timer_items):
    if not timer_items:
        return
    keys_to_drop = []
    for t in timer_items:
        if isinstance(t, dict):
            keys_to_drop.extend(_rec_stats_keys_for_timer(t))
    if not keys_to_drop:
        return
    changed = False
    with _REC_RESUME_LOCK:
        for k in keys_to_drop:
            if k in REC_RESUME_CACHE:
                del REC_RESUME_CACHE[k]
                changed = True
        if changed:
            _save_rec_resume_cache_locked()


def _get_rec_resume_info(timer_item, resolved_ts_path=""):
    # Vrati (pos_sec, dur_sec, is_done, ratio) pro dany hotovy zaznam
    keys = _rec_stats_keys_for_timer(timer_item, resolved_ts_path=resolved_ts_path)
    if not keys:
        return 0, 0, False, 0.0
    found = None
    with _REC_RESUME_LOCK:
        for k in keys:
            v = REC_RESUME_CACHE.get(k)
            if isinstance(v, dict):
                if found is None or int(v.get("ts") or 0) > int(found.get("ts") or 0):
                    found = v
    if found is None:
        return 0, 0, False, 0.0

    pos_v = max(0, int(found.get("pos") or 0))
    dur_v = max(0, int(found.get("dur") or 0))
    done_v = bool(found.get("done", False))

    if dur_v <= 0 and isinstance(timer_item, dict):
        try:
            with _REC_STATS_LOCK:
                for k in keys:
                    sv = REC_STATS_CACHE.get(k)
                    if isinstance(sv, dict) and int(sv.get("dur") or 0) > 0:
                        dur_v = int(sv.get("dur") or 0)
                        break
        except Exception:
            pass
        if dur_v <= 0:
            try:
                b_ts = int(timer_item.get("begin") or 0)
                e_ts = int(timer_item.get("end") or 0)
                if b_ts > 0 and e_ts > b_ts:
                    dur_v = e_ts - b_ts
            except Exception:
                pass

    if done_v:
        return pos_v, dur_v, True, 1.0
    if pos_v < 5:
        return 0, dur_v, False, 0.0
    if dur_v > 0:
        ratio = max(0.0, min(1.0, float(pos_v) / float(dur_v)))
        if ratio < 0.05:
            ratio = 0.05
        return pos_v, dur_v, False, ratio
    return pos_v, 0, False, 0.15


def _make_png_rgba(width, height, rgba_bytes):
    def _chunk(ctype, data):
        c = ctype + data
        return struct.pack("!I", len(data)) + c + struct.pack("!I", zlib.crc32(c) & 0xFFFFFFFF)

    raw_rows = bytearray()
    stride = width * 4
    for y in range(height):
        raw_rows.append(0)
        raw_rows.extend(rgba_bytes[y * stride : (y + 1) * stride])

    ihdr = struct.pack("!IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(bytes(raw_rows), 9))
        + _chunk(b"IEND", b"")
    )


def _render_progress_circle_png(size, step, steps=_PROG_CIRCLE_STEPS, rgb=(0x88, 0xCC, 0xFF)):
    # Vygeneruje vyhlazeny modry kruh (prazdny pri step=0, pomerove vyplneny po smeru rucicek od 12h)
    cx = (size - 1) / 2.0
    cy = (size - 1) / 2.0
    r_out = (size / 2.0) - 1.2
    stroke = 2.8 if size >= 30 else 2.2
    r_in = max(1.0, r_out - stroke)
    fill_deg = (float(step) / float(steps)) * 360.0
    r_c, g_c, b_c = rgb
    buf = bytearray(size * size * 4)
    offsets = (-0.25, 0.25)
    pos = 0
    for y in range(size):
        for x in range(size):
            hits = 0
            for oy in offsets:
                dy = (y + oy) - cy
                for ox in offsets:
                    dx = (x + ox) - cx
                    dist = math.hypot(dx, dy)
                    if dist <= r_out:
                        if dist >= r_in or step >= steps:
                            hits += 1
                        elif step > 0:
                            ang = (math.degrees(math.atan2(dx, -dy)) + 360.0) % 360.0
                            if ang <= fill_deg:
                                hits += 1
            if hits > 0:
                buf[pos] = r_c
                buf[pos + 1] = g_c
                buf[pos + 2] = b_c
                buf[pos + 3] = (hits * 255) // 4
            pos += 4
    return _make_png_rgba(size, size, buf)


def _get_progress_circle_pixmap(size, ratio):
    if _MCEntryPixmap is None or _LoadPixmap is None:
        return None
    try:
        r = max(0.0, min(1.0, float(ratio or 0.0)))
    except Exception:
        r = 0.0
    if r <= 0.0:
        step = 0
    elif r >= 0.97:
        step = _PROG_CIRCLE_STEPS
    else:
        step = max(1, min(_PROG_CIRCLE_STEPS - 1, int(round(r * _PROG_CIRCLE_STEPS))))

    key = (int(size), int(step))
    with _PROG_CIRCLE_LOCK:
        cached = _PROG_CIRCLE_PIXMAPS.get(key)
        if cached is not None:
            return cached
        try:
            os.makedirs(_PROG_CIRCLE_DIR, exist_ok=True)
            fpath = os.path.join(_PROG_CIRCLE_DIR, "c_%d_%02d.png" % (int(size), int(step)))
            if not os.path.isfile(fpath):
                png_data = _render_progress_circle_png(int(size), int(step))
                tmp_p = fpath + ".tmp"
                with open(tmp_p, "wb") as f:
                    f.write(png_data)
                os.replace(tmp_p, fpath)
            pm = _LoadPixmap(fpath)
            if pm is not None:
                _PROG_CIRCLE_PIXMAPS[key] = pm
            return pm
        except Exception:
            return None


def _get_cached_rec_stats_text(timer_item):
    keys = _rec_stats_keys_for_timer(timer_item)
    if not keys:
        return None
    with _REC_STATS_LOCK:
        for k in keys:
            entry = REC_STATS_CACHE.get(k)
            if isinstance(entry, dict):
                txt = _format_recording_duration_size(
                    entry.get("dur", 0), entry.get("size", 0)
                )
                if txt:
                    return txt
    return None


def _push_rec_stats_to_partners(entries_dict):
    if is_plugin_disabled() or not isinstance(entries_dict, dict) or not entries_dict:
        return
    body = json.dumps({"stats": entries_dict}).encode("utf-8")

    def _send_one(b):
        try:
            url = "http://%s:%d/rt499_recstats" % (b["ip"], HDD_DIRS_SYNC_PORT)
            req = urllib.request.Request(
                url,
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=2.0) as resp:
                resp.read()
        except Exception:
            pass

    for b in get_active_boxes():
        try:
            threading.Thread(target=_send_one, args=(b,), daemon=True).start()
        except Exception:
            pass


def _pull_remote_rec_stats_from_box(box, timeout=2.0):
    if not box or not box.get("ip"):
        return False
    try:
        url = "http://%s:%d/rt499_recstats" % (box["ip"], HDD_DIRS_SYNC_PORT)
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(262144)
        data = json.loads(raw.decode("utf-8", errors="ignore"))
        if isinstance(data, dict) and isinstance(data.get("stats"), dict):
            return _merge_rec_stats_entries(data["stats"])
    except Exception:
        pass
    return False


def _pull_all_remote_rec_stats_async():
    if is_plugin_disabled():
        return

    def _worker():
        for b in get_active_boxes():
            _pull_remote_rec_stats_from_box(b, timeout=2.0)

    try:
        threading.Thread(target=_worker, daemon=True).start()
    except Exception:
        pass


_GLOBAL_SESSION = None
_FREE_HDD_TOAST_DLG = None
_FREE_HDD_TOAST_SESSION = None
_FREE_HDD_TOAST_LOCK = threading.Lock()
_FREE_HDD_LAST_SHOWN = {}
FREE_HDD_TOAST_TIMEOUT_MS = 8000
FREE_HDD_DEDUP_SEC = 10.0


def _format_short_folder_label(path_str, default_label):
    raw = str(path_str or "").strip()
    if not raw or raw.lower() == "none":
        return default_label
    clean = raw.rstrip("/")
    if not clean:
        return "/"
    base = os.path.basename(clean)
    return ("/" + base) if base else "/"


def _format_hdd_free_size(free_bytes):
    try:
        sz = int(free_bytes)
    except Exception:
        return ""
    if sz < 0:
        return ""
    tb_lim = 1024 * 1024 * 1024 * 1024
    gb_lim = 1024 * 1024 * 1024
    mb_lim = 1024 * 1024
    if sz >= tb_lim:
        return "%.2f TB" % (sz / float(tb_lim))
    if sz >= gb_lim:
        gb_val = sz / float(gb_lim)
        if gb_val >= 10.0:
            return "%.1f GB" % gb_val
        return "%.2f GB" % gb_val
    return "%d MB" % max(0, int(round(sz / float(mb_lim))))


def _parse_human_size_to_bytes(size_text):
    txt = str(size_text or "").strip().replace(",", ".")
    if not txt:
        return -1
    m = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*(TB|TiB|GB|GiB|MB|MiB|KB|KiB|B)\b", txt, re.IGNORECASE)
    if not m:
        return -1
    try:
        val = float(m.group(1))
        unit = m.group(2).upper()
        mult_map = {
            "TB": 1024 ** 4,
            "TIB": 1024 ** 4,
            "GB": 1024 ** 3,
            "GIB": 1024 ** 3,
            "MB": 1024 ** 2,
            "MIB": 1024 ** 2,
            "KB": 1024,
            "KIB": 1024,
            "B": 1,
        }
        return int(round(val * mult_map.get(unit, 1)))
    except Exception:
        return -1


_VIRTUAL_STORAGE_FS = set(
    (
        "tmpfs",
        "devtmpfs",
        "ramfs",
        "autofs",
        "squashfs",
        "proc",
        "sysfs",
        "devpts",
        "cgroup",
        "cgroup2",
        "overlay",
        "debugfs",
        "tracefs",
        "securityfs",
        "pstore",
        "mqueue",
        "hugetlbfs",
        "configfs",
        "fusectl",
        "binfmt_misc",
        "rpc_pipefs",
        "nfsd",
    )
)
_MIN_HDD_TOTAL_BYTES = 256 * 1024 * 1024


def _list_real_storage_mounts(mounts_file="/proc/mounts"):
    mounts = []
    try:
        with open(mounts_file, "r") as f:
            for line in f:
                parts = line.split()
                if len(parts) < 3:
                    continue
                m_mp = parts[1].replace("\040", " ").rstrip("/")
                m_fs = parts[2].lower()
                if not m_mp or m_fs in _VIRTUAL_STORAGE_FS:
                    continue
                if m_mp in ("/", "/media", "/mnt", "/media/net"):
                    continue
                if m_mp.startswith("/media/") or m_mp.startswith("/mnt/") or m_mp.startswith("/hdd"):
                    if m_mp not in mounts:
                        mounts.append(m_mp)
    except Exception:
        pass
    return mounts


def _get_local_hdd_free_bytes(target_dir="", filename="", mounts_file="/proc/mounts"):
    cands = []
    stop_parents = set(("/", "/media", "/mnt", "/media/net"))

    def _add_cand(p):
        s = str(p or "").strip()
        if not s or not s.startswith("/"):
            return
        s_clean = s.rstrip("/") or "/"
        if s_clean in stop_parents:
            return
        if s_clean not in cands:
            cands.append(s_clean)

    fn = str(filename or "").strip()
    if fn.startswith("/"):
        _add_cand(os.path.dirname(fn))

    td = str(target_dir or "").strip()
    if td.startswith("/"):
        cur = td.rstrip("/") or "/"
        _add_cand(cur)
        # Pokud cilova podslozka jeste neexistuje, zkusime nejblizsi rodicovsky adresar
        for _ in range(4):
            parent = os.path.dirname(cur)
            if not parent or parent == cur or parent in stop_parents:
                break
            _add_cand(parent)
            cur = parent

    try:
        for r in _get_local_hdd_roots():
            _add_cand(r)
    except Exception:
        pass

    try:
        with _HDD_DIRS_LOCK:
            for r in HDD_DIRS_CACHE.get("local_roots", []):
                _add_cand(r)
    except Exception:
        pass

    for fb in ("/media/hdd/movie", "/media/hdd", "/hdd/movie", "/hdd"):
        _add_cand(fb)

    for mp in _list_real_storage_mounts(mounts_file=mounts_file):
        _add_cand(mp)

    for cand in cands:
        try:
            # Nejprve isdir (pripadne probudi autofs mount) a pak realpath pro symlinky
            if not os.path.isdir(cand):
                continue
            try:
                real_cand = os.path.realpath(cand)
            except Exception:
                real_cand = cand
            _is_net, _srv_ip, m_fs, best_mp = _detect_mount_info(real_cand, mounts_file=mounts_file)
            # Preskocime virtualni FS (hlavne OpenATV tmpfs 64k na /media) a korenovou flash /
            if m_fs in _VIRTUAL_STORAGE_FS:
                continue
            if best_mp in ("/", "/media/", "/mnt/", "/media/net/"):
                continue
            st = os.statvfs(real_cand)
            bsize = int(getattr(st, "f_frsize", 0) or getattr(st, "f_bsize", 0) or 0)
            total_b = int(getattr(st, "f_blocks", 0) or 0) * bsize
            if total_b < _MIN_HDD_TOTAL_BYTES:
                continue
            bavail_b = int(getattr(st, "f_bavail", 0) or 0) * bsize
            bfree_b = int(getattr(st, "f_bfree", 0) or 0) * bsize
            # Bezne zobrazime f_bavail (shodne s df -h), v 5% root rezerve ext4 pouzijeme f_bfree
            free_b = bavail_b if bavail_b > 0 else bfree_b
            if free_b >= 0:
                return free_b
        except Exception:
            continue
    return -1


def _fetch_remote_hdd_free_info(box, target_dir="", timeout=8.0):
    if not box or not box.get("ip"):
        return -1, ""

    # 1. Primarni dotaz na nas LAN sync server (rychly a presny pro cilovou slozku)
    try:
        qs = urllib.parse.urlencode({"dirname": str(target_dir or "")})
        url = "http://%s:%d/rt499_hddfree?%s" % (box["ip"], HDD_DIRS_SYNC_PORT, qs)
        with urllib.request.urlopen(url, timeout=min(timeout, 6.0)) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="ignore"))
        if isinstance(data, dict) and data.get("ok"):
            fb = int(data.get("free_bytes", -1))
            ft = str(data.get("free_text") or "").strip()
            has_verified_flag = bool(data.get("verified"))
            # Ochrana proti starsimu pluginu (4.62/4.63), ktery zmeril 64 KB tmpfs na /media
            if fb >= 0 and (has_verified_flag or fb > (1024 * 1024)):
                return fb, (ft or _format_hdd_free_size(fb))
    except Exception:
        pass

    # 2. Zaloha pres OpenWebif /web/about (pokud partnersky box jeste nema 4.64)
    try:
        url_ab = "http://%s:%d/web/about" % (box["ip"], box["port"])
        req = _build_request(box, url_ab)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            xml_data = resp.read()
        root = ET.fromstring(xml_data)
        hdd_nodes = list(root.findall(".//e2hdd")) + list(root.findall(".//e2hddinfo"))
        for node in hdd_nodes:
            free_raw = _xml_text(node, "e2free", "").strip()
            if not free_raw or free_raw.lower() in ("none", "unknown", "0", "0 mb", "0 gb"):
                continue
            fb = _parse_human_size_to_bytes(free_raw)
            if fb >= 0:
                return fb, _format_hdd_free_size(fb)
            return -1, free_raw
    except Exception:
        pass
    return -1, ""


def _get_active_session(explicit_session=None):
    if explicit_session is not None:
        return explicit_session
    if _GLOBAL_SESSION is not None:
        return _GLOBAL_SESSION
    try:
        ib_mod = __import__("Screens.InfoBar", fromlist=["InfoBar"])
        ib_cls = getattr(ib_mod, "InfoBar", None)
        ib_inst = getattr(ib_cls, "instance", None) if ib_cls is not None else None
        if ib_inst is not None and getattr(ib_inst, "session", None) is not None:
            return ib_inst.session
    except Exception:
        pass
    return None


def _is_box_in_standby():
    try:
        st_mod = __import__("Screens.Standby", fromlist=["inStandby"])
        return getattr(st_mod, "inStandby", None) is not None
    except Exception:
        return False


def _cleanup_free_hdd_toast():
    global _FREE_HDD_TOAST_DLG, _FREE_HDD_TOAST_SESSION
    dlg = _FREE_HDD_TOAST_DLG
    _FREE_HDD_TOAST_DLG = None
    _FREE_HDD_TOAST_SESSION = None
    if dlg is not None:
        try:
            dlg.hide_toast()
        except Exception:
            pass


def _display_free_hdd_toast(session, free_bytes, free_text):
    global _FREE_HDD_TOAST_DLG, _FREE_HDD_TOAST_SESSION
    if not free_text or is_plugin_disabled() or _is_box_in_standby():
        return
    sess = _get_active_session(session)
    if sess is None:
        return
    try:
        if _FREE_HDD_TOAST_DLG is None or _FREE_HDD_TOAST_SESSION is not sess:
            _FREE_HDD_TOAST_DLG = sess.instantiateDialog(FreeHddToastScreen)
            _FREE_HDD_TOAST_SESSION = sess
        color_key = "white"
        if isinstance(free_bytes, int) and free_bytes >= 0:
            gb_lim = 1024 * 1024 * 1024
            if free_bytes < (5 * gb_lim):
                color_key = "red"
            elif free_bytes < (20 * gb_lim):
                color_key = "yellow"
        _FREE_HDD_TOAST_DLG.show_toast(
            "Free HDD: %s" % free_text,
            color_key=color_key,
            timeout_ms=FREE_HDD_TOAST_TIMEOUT_MS,
        )
    except Exception:
        _FREE_HDD_TOAST_DLG = None
        _FREE_HDD_TOAST_SESSION = None


def show_free_hdd_toast_async(session=None, box=None, target_dir="", filename=""):
    if is_plugin_disabled() or _is_box_in_standby():
        return
    sess = _get_active_session(session)
    if sess is None:
        return

    dedup_key = (
        ("BOX:%s:%d" % (box["ip"], int(box.get("port", 80))))
        if (isinstance(box, dict) and box.get("ip"))
        else "LOCAL"
    )
    now_m = time.monotonic()
    with _FREE_HDD_TOAST_LOCK:
        last_m = float(_FREE_HDD_LAST_SHOWN.get(dedup_key, 0.0) or 0.0)
        if (now_m - last_m) < FREE_HDD_DEDUP_SEC:
            return
        _FREE_HDD_LAST_SHOWN[dedup_key] = now_m

    state = {
        "done": False,
        "free_bytes": -1,
        "free_text": "",
        "started_m": now_m,
    }

    def _worker():
        try:
            if isinstance(box, dict) and box.get("ip"):
                fb, ft = _fetch_remote_hdd_free_info(box, target_dir=target_dir, timeout=10.0)
                state["free_bytes"] = fb
                state["free_text"] = ft
            else:
                fb = _get_local_hdd_free_bytes(target_dir=target_dir, filename=filename)
                state["free_bytes"] = fb
                state["free_text"] = _format_hdd_free_size(fb) if fb >= 0 else ""
        except Exception:
            state["free_bytes"] = -1
            state["free_text"] = ""
        finally:
            state["done"] = True

    poll_timer = eTimer()
    _ACTIVE_POLL_TIMERS.append(poll_timer)

    def _check_done():
        if not state["done"] and (time.monotonic() - state["started_m"]) < 20.0:
            return
        try:
            poll_timer.stop()
        except Exception:
            pass
        try:
            _ACTIVE_POLL_TIMERS.remove(poll_timer)
        except Exception:
            pass
        if state["done"] and state["free_text"]:
            _display_free_hdd_toast(sess, state["free_bytes"], state["free_text"])

    try:
        poll_timer.callback.append(_check_done)
        poll_timer.start(200, False)
        threading.Thread(target=_worker, daemon=True).start()
    except Exception:
        try:
            poll_timer.stop()
        except Exception:
            pass
        try:
            _ACTIVE_POLL_TIMERS.remove(poll_timer)
        except Exception:
            pass


_ZAPPED_BEFORE_REC_KEYS = {}


def _is_radio_sref(sref_str):
    parts = str(sref_str or "").strip().split(":")
    if len(parts) >= 3:
        return parts[2].strip().upper() in ("2", "A", "0A")
    return False


def _is_stream_url_sref(sref_str):
    s = str(sref_str or "").strip()
    low = s.lower()
    if low.startswith(("4097:", "5001:", "5002:")):
        return True
    parts = s.split(":", 10)
    if len(parts) > 10:
        tail = parts[10].lower()
        if "http%3a" in tail or "https%3a" in tail or "rtsp%3a" in tail or tail.startswith(("http:", "https:", "rtsp:")):
            return True
    return False


def _extract_stream_url_part(sref_str):
    parts = str(sref_str or "").strip().split(":", 10)
    if len(parts) <= 10:
        return ""
    tail = parts[10]
    # Orezani pripadneho zobrazovaneho nazvu za posledni dvojteckou u IPTV
    if ":" in tail:
        tail = tail.split(":", 1)[0]
    try:
        return urllib.parse.unquote(tail).strip().lower()
    except Exception:
        return tail.strip().lower()


def _sref_matches_for_bouquet(entry_sref, target_sref):
    e_raw = str(entry_sref or "").strip()
    t_raw = str(target_sref or "").strip()
    if not e_raw or not t_raw:
        return False
    if _normalize_sref(e_raw) != _normalize_sref(t_raw):
        return False
    if _is_stream_url_sref(t_raw) or _is_stream_url_sref(e_raw):
        u_e = _extract_stream_url_part(e_raw)
        u_t = _extract_stream_url_part(t_raw)
        if u_e or u_t:
            return u_e == u_t
    return True


def _is_userbouquet_ref(bq_str):
    low = str(bq_str or "").strip().lower()
    return ('from bouquet "userbouquet.' in low) or ("from bouquet 'userbouquet." in low)


def _is_local_in_standby():
    try:
        from Screens.Standby import inStandby
        return inStandby is not None
    except Exception:
        return False


def _collect_local_favourite_bouquets(is_radio=False, sc=None, sl=None):
    # Sestavi poradi oblibenych seznamu (userbouquets): nejprve aktivni oblibeny seznam, pak vsechny ostatni z bouquets.tv/radio
    ordered = []
    seen = set()

    def _add_bq(ref_s):
        s = str(ref_s or "").strip()
        if not s or s in seen:
            return
        if _is_userbouquet_ref(s):
            seen.add(s)
            ordered.append(s)

    # 1. Prave aktivni oblibeny seznam (pokud uzivatel neni ve Vsech stanicich / Druzicich)
    if sl is not None:
        try:
            cur_r = sl.getRoot()
            if cur_r is not None:
                _add_bq(cur_r.toString())
        except Exception:
            pass
    try:
        cfg_branch = config.radio if is_radio else config.tv
        raw_root = str(getattr(cfg_branch, "lastroot", None).value or "")
        parts = [p.strip() for p in raw_root.split(";") if p.strip()]
        if parts:
            _add_bq(parts[-1])
    except Exception:
        pass

    # 2. Vsechny oblibene seznamy v poradi z bouquets.tv (nebo bouquets.radio)
    if sc is None:
        try:
            from enigma import eServiceCenter
            sc = eServiceCenter.getInstance()
        except Exception:
            sc = None
    if sc is None:
        return ordered

    root_bq = (
        '1:7:2:0:0:0:0:0:0:0:FROM BOUQUET "bouquets.radio" ORDER BY bouquet'
        if is_radio
        else '1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "bouquets.tv" ORDER BY bouquet'
    )
    visited_containers = set()

    def _walk_bouquets(container_ref_str, depth=0):
        if depth > 3 or not container_ref_str or container_ref_str in visited_containers:
            return
        visited_containers.add(container_ref_str)
        try:
            blist = sc.list(eServiceReference(container_ref_str))
            raw_entries = blist.getContent("SN", True) if blist is not None else []
        except Exception:
            raw_entries = []
        for sref_s, _sname_s in raw_entries:
            s_str = str(sref_s or "").strip()
            if not s_str:
                continue
            if _is_userbouquet_ref(s_str):
                _add_bq(s_str)
            elif s_str.startswith("1:7:") and "from bouquet" in s_str.lower():
                _walk_bouquets(s_str, depth + 1)

    _walk_bouquets(root_bq, 0)
    return ordered


def _find_service_in_local_favourites(target_sref, sc=None, sl=None):
    # Nejprve hleda sluzbu ve vsech oblibenych seznamech (userbouquets); vraci (bouquet_ref, entry_sref, "FAVOURITE"|"DATABASE")
    t_sref = str(target_sref or "").strip()
    if not t_sref:
        return "", "", "DATABASE"
    if sc is None:
        try:
            from enigma import eServiceCenter
            sc = eServiceCenter.getInstance()
        except Exception:
            sc = None
    if sc is None:
        return "", t_sref, "DATABASE"

    is_radio = _is_radio_sref(t_sref)
    bouquets = _collect_local_favourite_bouquets(is_radio=is_radio, sc=sc, sl=sl)

    for bq_str in bouquets:
        try:
            blist = sc.list(eServiceReference(bq_str))
            raw_entries = blist.getContent("SN", True) if blist is not None else []
        except Exception:
            raw_entries = []
        for entry_sref, _entry_name in raw_entries:
            e_str = str(entry_sref or "").strip()
            if not e_str or e_str.startswith("1:64:") or e_str.startswith("1:7:"):
                continue
            if _sref_matches_for_bouquet(e_str, t_sref):
                return bq_str, e_str, "FAVOURITE"
            # Podpora DVB alternativ (1:134:...) uvnitr oblibeneho seznamu
            if e_str.startswith("1:134:"):
                try:
                    alt_list = sc.list(eServiceReference(e_str))
                    alt_entries = alt_list.getContent("S", True) if alt_list is not None else []
                    for alt_sref in alt_entries:
                        if _sref_matches_for_bouquet(alt_sref, t_sref):
                            return bq_str, e_str, "FAVOURITE"
                except Exception:
                    pass

    return "", t_sref, "DATABASE"


def _sync_servicelist_to_bouquet(sl, bq_str, entry_sref, is_radio=False, do_zap=True):
    if sl is None or not bq_str or not entry_sref:
        return False
    try:
        if is_radio:
            if hasattr(sl, "setModeRadio"):
                sl.setModeRadio()
        else:
            if hasattr(sl, "setModeTv"):
                sl.setModeTv()
        b_ref = eServiceReference(bq_str)
        cur_root = sl.getRoot() if hasattr(sl, "getRoot") else None
        if cur_root is None or cur_root.toString() != b_ref.toString():
            if hasattr(sl, "clearPath"):
                sl.clearPath()
            b_root = getattr(sl, "bouquet_root", None)
            if b_root is not None and b_root.toString() != b_ref.toString() and hasattr(sl, "enterPath"):
                sl.enterPath(b_root)
            if hasattr(sl, "enterPath"):
                sl.enterPath(b_ref)
            if hasattr(sl, "saveRoot"):
                sl.saveRoot()
        s_ref = eServiceReference(entry_sref)
        if hasattr(sl, "setCurrentSelection"):
            sl.setCurrentSelection(s_ref)
        if do_zap and hasattr(sl, "zap"):
            sl.zap()
        return True
    except Exception:
        return False


def _zap_local_in_favourites_or_db(target_sref, allow_standby=False):
    # Prepne lokalni prijimac na target_sref:
    # 1) Nejprve hleda v oblibenych seznamech (userbouquets) a prepne i seznam pro cislo kanalu a P+/P-
    # 2) Az pokud neni v zadnem oblibenem seznamu, prepne z celkove databaze (lamedb)
    t_sref = str(target_sref or "").strip()
    if not t_sref:
        return False, "EMPTY"
    if (not allow_standby) and _is_local_in_standby():
        return False, "STANDBY"

    nav = None
    try:
        if _GLOBAL_SESSION is not None and getattr(_GLOBAL_SESSION, "nav", None) is not None:
            nav = _GLOBAL_SESSION.nav
        if nav is None:
            nav = getattr(NavigationInstance, "instance", None)
    except Exception:
        nav = None
    if nav is None:
        return False, "NO_NAV"

    sl = None
    try:
        from Screens.InfoBar import InfoBar
        ib = getattr(InfoBar, "instance", None)
        sl = getattr(ib, "servicelist", None) if ib is not None else None
    except Exception:
        sl = None

    cur_sref = ""
    try:
        cur_ref = nav.getCurrentlyPlayingServiceReference()
        if cur_ref is not None:
            cur_sref = cur_ref.toString()
    except Exception:
        cur_sref = ""

    is_radio = _is_radio_sref(t_sref)
    bq_str, matched_sref, src_kind = _find_service_in_local_favourites(t_sref, sl=sl)

    # Pokud box uz hraje presne stejny kanal, nerusime obraz znovuprepnutim, jen pripadne srovname oblibeny seznam
    if cur_sref and _sref_matches_for_bouquet(cur_sref, t_sref):
        if src_kind == "FAVOURITE" and bq_str and sl is not None:
            _sync_servicelist_to_bouquet(sl, bq_str, matched_sref, is_radio=is_radio, do_zap=False)
        return True, "ALREADY"

    if src_kind == "FAVOURITE" and bq_str:
        if _sync_servicelist_to_bouquet(sl, bq_str, matched_sref, is_radio=is_radio, do_zap=True):
            return True, "FAVOURITE"
        try:
            nav.playService(eServiceReference(matched_sref))
            return True, "FAVOURITE"
        except Exception:
            pass

    # Zaloha: kanal neni v zadnem oblibenem seznamu -> prepnuti z celkove databaze (lamedb)
    try:
        nav.playService(eServiceReference(t_sref))
        return True, "DATABASE"
    except Exception:
        return False, "ERROR"


def _maybe_zap_for_local_timer(timer_obj):
    try:
        sref_str = get_sref_string(getattr(timer_obj, "service_ref", None))
        if not sref_str:
            return False, "EMPTY"
        b_ts = int(getattr(timer_obj, "begin", 0) or 0)
        e_ts = int(getattr(timer_obj, "end", 0) or 0)
        t_key = (b_ts, e_ts, _normalize_sref(sref_str))
        now_m = time.monotonic()
        if t_key in _ZAPPED_BEFORE_REC_KEYS and (now_m - _ZAPPED_BEFORE_REC_KEYS[t_key]) < 300.0:
            return True, "DEDUP"
        if len(_ZAPPED_BEFORE_REC_KEYS) > 120:
            cutoff = now_m - 3600.0
            for k in list(_ZAPPED_BEFORE_REC_KEYS.keys()):
                if _ZAPPED_BEFORE_REC_KEYS.get(k, 0.0) < cutoff:
                    _ZAPPED_BEFORE_REC_KEYS.pop(k, None)
        _ZAPPED_BEFORE_REC_KEYS[t_key] = now_m
        return _zap_local_in_favourites_or_db(sref_str, allow_standby=False)
    except Exception:
        return False, "ERROR"


def _on_local_timer_state_change(timer_obj):
    # Pri priprave/zahajeni zaznamu (state == 1 nebo 2) provede prepnuti (oblibene -> celkova databaze),
    # pri zahajeni zaznamu (state == 2) zobrazi Free HDD, pri dokonceni (state == 3) zmeri statistiku zaznamu
    try:
        if is_plugin_disabled():
            return
        if bool(getattr(timer_obj, "disabled", False)):
            return
        t_state = int(getattr(timer_obj, "state", 0))
        is_jp = bool(getattr(timer_obj, "justplay", False))
        if is_jp:
            if t_state in (1, 2):
                _maybe_zap_for_local_timer(timer_obj)
            return
        if t_state in (1, 2) and is_zap_before_rec_enabled():
            _maybe_zap_for_local_timer(timer_obj)
        if t_state == 2:
            show_free_hdd_toast_async(
                session=None,
                box=None,
                target_dir=str(getattr(timer_obj, "dirname", "") or ""),
                filename=_get_timer_entry_filename(timer_obj),
            )
            return
        if t_state != 3:
            return
        t_snapshot = {
            "is_local": True,
            "filename": _get_timer_entry_filename(timer_obj),
            "dirname": str(getattr(timer_obj, "dirname", "") or ""),
            "name": str(getattr(timer_obj, "name", "") or ""),
            "begin": int(getattr(timer_obj, "begin", 0) or 0),
            "end": int(getattr(timer_obj, "end", 0) or 0),
        }

        def _capture_worker(snap):
            # Kratka pauza na dopsani .ts.meta a .ts.ap po ukonceni nahravky
            time.sleep(3.0)
            if is_plugin_disabled():
                return
            try:
                found_path, _is_net, _srv_ip = _find_recording_on_local_fs(
                    snap, physical_only=False
                )
                if found_path:
                    dur_s, sz_b = _get_local_recording_stats(found_path, snap)
                    if dur_s > 0 or sz_b > 0:
                        _store_rec_stats_for_timer(
                            snap,
                            dur_s,
                            sz_b,
                            resolved_ts_path=found_path,
                            push=True,
                            host_ip=_determine_host_ip_for_local_path(found_path),
                        )
                        return
                # Zaloha: pokud zaznam skoncil na vzdalenem HDD bez lokalniho mountu
                mode, ts_p, pb_box, dur_s, sz_b = _resolve_recording_source_full(
                    snap, need_stats=True, skip_local=True
                )
                if mode in ("LOCAL", "REMOTE") and ts_p and (dur_s > 0 or sz_b > 0):
                    rem_hip = str(pb_box.get("ip") or "").strip() if (mode == "REMOTE" and isinstance(pb_box, dict)) else _determine_host_ip_for_local_path(ts_p)
                    _store_rec_stats_for_timer(
                        snap, dur_s, sz_b, resolved_ts_path=ts_p, push=True, host_ip=rem_hip
                    )
            except Exception:
                pass

        threading.Thread(target=_capture_worker, args=(t_snapshot,), daemon=True).start()
    except Exception:
        pass


def install_rec_stats_timer_hook():
    global _REC_TIMER_HOOKED
    if _REC_TIMER_HOOKED:
        return
    try:
        nav = getattr(NavigationInstance, "instance", None)
        rec_timer = getattr(nav, "RecordTimer", None) if nav is not None else None
        if rec_timer is not None and hasattr(rec_timer, "on_state_change"):
            if _on_local_timer_state_change not in rec_timer.on_state_change:
                rec_timer.on_state_change.append(_on_local_timer_state_change)
            _REC_TIMER_HOOKED = True
    except Exception:
        pass


def uninstall_rec_stats_timer_hook():
    global _REC_TIMER_HOOKED
    try:
        nav = getattr(NavigationInstance, "instance", None)
        rec_timer = getattr(nav, "RecordTimer", None) if nav is not None else None
        if rec_timer is not None and hasattr(rec_timer, "on_state_change"):
            if _on_local_timer_state_change in rec_timer.on_state_change:
                rec_timer.on_state_change.remove(_on_local_timer_state_change)
    except Exception:
        pass
    _REC_TIMER_HOOKED = False


class _ReuseThreadingHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def _lookup_local_epg_now(sref_str, now_ts=None):
    # Rychle vyhledani aktualniho poradu a jeho casu z lokalniho eEPGCache
    raw_sref = str(sref_str or "").strip()
    if not raw_sref:
        return "", 0, 0
    if now_ts is None:
        now_ts = int(time.time())
    cands = [raw_sref]
    norm_sref = _normalize_sref(raw_sref)
    if norm_sref and norm_sref not in cands:
        cands.append(norm_sref)
    try:
        from enigma import eEPGCache

        epg = eEPGCache.getInstance()
        if epg is not None:
            for cand in cands:
                try:
                    ev = epg.lookupEventTime(eServiceReference(cand), now_ts)
                    if ev is not None:
                        ename = str(ev.getEventName() or "").strip()
                        eb = int(ev.getBeginTime() or 0)
                        ed = int(ev.getDuration() or 0)
                        if ename or (eb > 0 and ed > 0):
                            return ename, eb, ed
                except Exception:
                    pass
    except Exception:
        pass
    return "", 0, 0


def _lookup_local_epg_full(sref_str, now_ts=None):
    # Vyhledani aktualniho poradu vcetne popisu a EIT z lokalniho eEPGCache
    raw_sref = str(sref_str or "").strip()
    if not raw_sref:
        return "", 0, 0, "", 0
    if now_ts is None:
        now_ts = int(time.time())
    cands = [raw_sref]
    norm_sref = _normalize_sref(raw_sref)
    if norm_sref and norm_sref not in cands:
        cands.append(norm_sref)
    try:
        from enigma import eEPGCache

        epg = eEPGCache.getInstance()
        if epg is not None:
            for cand in cands:
                try:
                    ev = epg.lookupEventTime(eServiceReference(cand), now_ts)
                    if ev is not None:
                        ename = str(ev.getEventName() or "").strip()
                        eb = int(ev.getBeginTime() or 0)
                        ed = int(ev.getDuration() or 0)
                        desc = str(ev.getShortDescription() or "").strip()
                        eit = int(ev.getEventId() or 0)
                        if ename or (eb > 0 and ed > 0):
                            return ename, eb, ed, desc, eit
                except Exception:
                    pass
    except Exception:
        pass
    return "", 0, 0, "", 0


def _format_hhmm_range(begin_ts, end_ts):
    try:
        b = int(begin_ts or 0)
        e = int(end_ts or 0)
        if b > 0 and e > b:
            if (e - b) >= 82800:
                return "%s - ∞" % datetime.fromtimestamp(b).strftime("%H:%M")
            return "%s - %s" % (
                datetime.fromtimestamp(b).strftime("%H:%M"),
                datetime.fromtimestamp(e).strftime("%H:%M"),
            )
    except Exception:
        pass
    return ""


_AUDIO_LANG_ALIASES = {
    "cs": "ces", "cz": "ces", "ces": "ces", "cze": "ces", "czech": "ces", "cestina": "ces", "tschechisch": "ces",
    "sk": "slk", "slk": "slk", "slo": "slk", "slovak": "slk", "slovencina": "slk", "slowakisch": "slk",
    "de": "deu", "deu": "deu", "ger": "deu", "german": "deu", "deutsch": "deu", "nemcina": "deu",
    "en": "eng", "eng": "eng", "english": "eng", "englisch": "eng", "anglictina": "eng",
    "pl": "pol", "pol": "pol", "polish": "pol", "polnisch": "pol",
    "hu": "hun", "hun": "hun", "hungarian": "hun", "ungarisch": "hun",
    "fr": "fra", "fra": "fra", "fre": "fra", "french": "fra", "franzosisch": "fra",
    "es": "spa", "spa": "spa", "spanish": "spa", "spanisch": "spa",
    "it": "ita", "ita": "ita", "italian": "ita", "italienisch": "ita",
    "ru": "rus", "rus": "rus", "russian": "rus", "russisch": "rus",
    "nl": "nld", "nld": "nld", "dut": "nld", "dutch": "nld",
    "uk": "ukr", "ukr": "ukr", "ukrainian": "ukr",
    "ro": "ron", "ron": "ron", "rum": "ron", "romanian": "ron",
    "hr": "hrv", "hrv": "hrv", "croatian": "hrv",
    "sr": "srp", "srp": "srp", "serbian": "srp",
    "bg": "bul", "bul": "bul", "bulgarian": "bul",
    "tr": "tur", "tur": "tur", "turkish": "tur",
    "pt": "por", "por": "por", "portuguese": "por",
    "sv": "swe", "swe": "swe", "swedish": "swe",
    "da": "dan", "dan": "dan", "danish": "dan",
    "fi": "fin", "fin": "fin", "finnish": "fin",
    "no": "nor", "nor": "nor", "norwegian": "nor",
    "qaa": "qaa", "org": "org", "orig": "org", "original": "org",
}
_AUDIO_LANG_IGNORE = {
    "", "none", "und", "unknown", "mis", "mul", "zxx",
    "audio", "track", "mpeg", "ac3", "ac", "aac", "dts",
    "eac3", "ddp", "dd", "he", "mp", "pcm", "lpcm", "raw",
    "ch", "stereo", "dolby", "digital",
}


def _extract_audio_lang_tokens(raw_str):
    if not raw_str:
        return []
    txt = str(raw_str).strip().lower()
    if not txt or txt == "none":
        return []
    # Rozdeleni na alfanumericke tokeny, aby kodeky jako AC3 nebo MP2 zustaly pohromade
    clean = []
    cur = []
    for ch in txt:
        if ("a" <= ch <= "z") or ("0" <= ch <= "9"):
            cur.append(ch)
        else:
            if cur:
                clean.append("".join(cur))
                cur = []
    if cur:
        clean.append("".join(cur))
    out = []
    for tok in clean:
        if tok in _AUDIO_LANG_IGNORE:
            continue
        mapped = _AUDIO_LANG_ALIASES.get(tok)
        if mapped:
            if mapped not in out:
                out.append(mapped)
        elif tok.isalpha() and len(tok) in (2, 3):
            if tok not in out:
                out.append(tok)
    return out


def _is_ac3_audio_desc(desc_str):
    d = str(desc_str or "").strip().lower()
    return any(k in d for k in ("ac3", "ac-3", "eac3", "e-ac3", "dd+", "ddp", "dolby"))


def _get_local_audio_pref_payload():
    # Nacte aktivni zvukovou stopu (zvolenou pod zlutym tlacitkem) i systemove preference autolanguage
    autolang = []
    prefer_ac3 = False
    try:
        al = getattr(config, "autolanguage", None)
        if al is not None:
            for idx in range(1, 5):
                opt = getattr(al, "audio_autoselect%d" % idx, None)
                if opt is not None:
                    for tok in _extract_audio_lang_tokens(getattr(opt, "value", "")):
                        if tok not in autolang:
                            autolang.append(tok)
            for ac3_attr in ("audio_defaultac3", "audio_defaultddp"):
                ac3_opt = getattr(al, ac3_attr, None)
                if ac3_opt is not None and bool(getattr(ac3_opt, "value", False)):
                    prefer_ac3 = True
    except Exception:
        pass

    cur_sref = ""
    cur_idx = -1
    cur_lang = ""
    cur_desc = ""
    cur_pid = 0
    try:
        nav = getattr(NavigationInstance, "instance", None)
        if nav is not None:
            cref = nav.getCurrentlyPlayingServiceReference()
            if cref is not None:
                cur_sref = _normalize_sref(cref.toString())
            csrv = nav.getCurrentService()
            aud = csrv.audioTracks() if csrv is not None else None
            if aud is not None:
                n_tr = int(aud.getNumberOfTracks() or 0)
                c_i = int(aud.getCurrentTrack())
                if 0 <= c_i < n_tr:
                    cur_idx = c_i
                    ti = aud.getTrackInfo(c_i)
                    if ti is not None:
                        cur_lang = str(ti.getLanguage() or "").strip()
                        cur_desc = str(ti.getDescription() or "").strip()
                        if hasattr(ti, "getPID"):
                            try:
                                cur_pid = int(ti.getPID() or 0)
                            except Exception:
                                cur_pid = 0
    except Exception:
        pass

    return {
        "ok": True,
        "sref": cur_sref,
        "cur_index": int(cur_idx),
        "cur_lang": cur_lang,
        "cur_desc": cur_desc,
        "cur_pid": int(cur_pid),
        "prefer_ac3": bool(prefer_ac3),
        "autolang": autolang,
    }


def _fetch_remote_audio_pref(box, timeout=2.0):
    if not box or not box.get("ip"):
        return None
    url = "http://%s:%d/rt499_audio" % (box["ip"], HDD_DIRS_SYNC_PORT)
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(16384)
        data = json.loads(raw.decode("utf-8", errors="ignore"))
        if isinstance(data, dict) and data.get("ok"):
            return data
    except Exception:
        pass
    return None


def _pick_best_audio_track(tracks, current_idx, target_sref, remote_pref=None, local_pref=None):
    # Vybere nejvhodnejsi zvukovou stopu bez natvrdo zadaneho jazyka:
    # 1. Aktivni stopa na vzdalenem boxu (pokud hraji stejny kanal)
    # 2. Preferovane jazyky vzdaleneho boxu (autolanguage)
    # 3. Preferovane jazyky lokalniho boxu (autolanguage)
    if not tracks or len(tracks) <= 1:
        return None

    norm_target = _normalize_sref(target_sref)

    enriched = []
    for tr in tracks:
        t_idx = int(tr.get("index", -1))
        if t_idx < 0:
            continue
        t_lang_raw = str(tr.get("lang") or "")
        t_desc_raw = str(tr.get("desc") or "")
        t_pid = int(tr.get("pid") or 0)
        enriched.append(
            {
                "index": t_idx,
                "tokens": _extract_audio_lang_tokens(t_lang_raw),
                "desc_low": t_desc_raw.strip().lower(),
                "is_ac3": _is_ac3_audio_desc(t_desc_raw),
                "pid": t_pid,
            }
        )
    if len(enriched) <= 1:
        return None

    def _finish(chosen_idx):
        if chosen_idx is None:
            return None
        if int(chosen_idx) == int(current_idx):
            return None
        return int(chosen_idx)

    # 1. Presna shoda s aktivni zvukovou stopou vzdaleneho boxu (ze zluteho tlacitka)
    if isinstance(remote_pref, dict):
        rem_sref = _normalize_sref(remote_pref.get("sref") or "")
        same_chan = bool(norm_target and rem_sref and rem_sref == norm_target)
        if same_chan:
            rem_pid = int(remote_pref.get("cur_pid") or 0)
            rem_idx = int(remote_pref.get("cur_index", -1))
            rem_desc = str(remote_pref.get("cur_desc") or "").strip().lower()
            rem_is_ac3 = _is_ac3_audio_desc(rem_desc)
            rem_tokens = _extract_audio_lang_tokens(remote_pref.get("cur_lang") or "")

            # 1a. Presna shoda PID (pokud oba boxy uvadeji PID > 0)
            if rem_pid > 0:
                for tr in enriched:
                    if tr["pid"] == rem_pid:
                        return _finish(tr["index"])

            # 1b. Shoda jazyka + typu kodeku (AC3 vs MPEG/AAC)
            if rem_tokens:
                lang_matches = [
                    tr for tr in enriched if any(tk in tr["tokens"] for tk in rem_tokens)
                ]
                if lang_matches:
                    if rem_desc:
                        for tr in lang_matches:
                            if tr["desc_low"] == rem_desc:
                                return _finish(tr["index"])
                        for tr in lang_matches:
                            if tr["is_ac3"] == rem_is_ac3:
                                return _finish(tr["index"])
                    return _finish(lang_matches[0]["index"])

            # 1c. Pokud kanal nema jazykove tagy (und), zkusime shodny index + kodek
            if 0 <= rem_idx < len(enriched):
                cand = enriched[rem_idx]
                if not rem_desc or cand["desc_low"] == rem_desc or cand["is_ac3"] == rem_is_ac3:
                    return _finish(cand["index"])

    # 2. & 3. Vyber podle poradi preferovanych jazyku (nejprve vzdaleny box, pak lokalni)
    for pref in (remote_pref, local_pref):
        if not isinstance(pref, dict):
            continue
        pref_langs = []
        for raw_l in (pref.get("autolang") or []):
            for tk in _extract_audio_lang_tokens(raw_l):
                if tk not in pref_langs:
                    pref_langs.append(tk)
        if not pref_langs:
            continue
        pref_ac3 = bool(pref.get("prefer_ac3", False))
        for want_lang in pref_langs:
            matches = [tr for tr in enriched if want_lang in tr["tokens"]]
            if matches:
                if pref_ac3:
                    for tr in matches:
                        if tr["is_ac3"]:
                            return _finish(tr["index"])
                return _finish(matches[0]["index"])

    return None


def _get_local_active_bouquet_payload():
    # Vrati prave aktivni bouquet tohoto prijimace (jen jeden seznam) vcetne aktualniho EPG
    bouquet_ref_str = ""
    try:
        raw_root = str(getattr(config.tv, "lastroot", None).value or "")
        parts = [p.strip() for p in raw_root.split(";") if p.strip()]
        if parts:
            bouquet_ref_str = parts[-1]
    except Exception:
        bouquet_ref_str = ""

    cur_sref = ""
    try:
        nav = getattr(NavigationInstance, "instance", None)
        if nav is not None:
            cur_ref = nav.getCurrentlyPlayingServiceReference()
            if cur_ref is not None:
                cur_sref = cur_ref.toString()
    except Exception:
        cur_sref = ""

    items = []
    bouquet_name = ""
    try:
        from enigma import eEPGCache, eServiceCenter

        sc = eServiceCenter.getInstance()
        epg = eEPGCache.getInstance()
        now_ts = int(time.time())

        if not bouquet_ref_str:
            bouquet_ref_str = '1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "userbouquet.favourites.tv" ORDER BY bouquet'

        bref = eServiceReference(bouquet_ref_str)
        try:
            binfo = sc.info(bref) if sc is not None else None
            if binfo is not None:
                bouquet_name = str(binfo.getName(bref) or "").strip()
        except Exception:
            bouquet_name = ""

        blist = sc.list(bref) if sc is not None else None
        raw_entries = blist.getContent("SN", True) if blist is not None else []
        for sref_s, sname_s in raw_entries:
            s_str = str(sref_s or "").strip()
            if not s_str:
                continue
            # Vynechame oddelovace/markery (1:64:...) a slozky (1:7:...)
            if s_str.startswith("1:64:") or s_str.startswith("1:7:"):
                continue
            ename_s = ""
            eb_s = 0
            ed_s = 0
            if epg is not None:
                try:
                    ev = epg.lookupEventTime(eServiceReference(s_str), now_ts)
                    if ev is not None:
                        ename_s = str(ev.getEventName() or "").strip()
                        eb_s = int(ev.getBeginTime() or 0)
                        ed_s = int(ev.getDuration() or 0)
                except Exception:
                    ename_s = ""
                    eb_s = 0
                    ed_s = 0
            items.append(
                {
                    "sref": s_str,
                    "name": str(sname_s or "").strip() or s_str,
                    "ename": ename_s,
                    "ebegin": eb_s,
                    "edur": ed_s,
                }
            )
    except Exception:
        pass

    return {
        "ok": bool(items),
        "bouquet_name": bouquet_name,
        "current_sref": cur_sref,
        "items": items,
    }


# Lehke sledovani dostupnosti vzdalenych boxu v RAM (mimo GUI okno REC)
_BOX_HEALTH_LOCK = threading.Lock()
_BOX_HEALTH_STATE = {}
_BOX_HEALTH_REV = 0
_BOX_HEALTH_STOP = threading.Event()
_BOX_HEALTH_WAKE = threading.Event()
_BOX_HEALTH_THREAD = None
_BOX_HELLO_THREAD = None
BOX_TCP_PROBE_TIMEOUT = 0.5
BOX_OFFLINE_BACKOFF_STEPS = (5.0, 10.0, 20.0, 60.0)
BOX_ONLINE_RECHECK_SEC = 45.0
BOX_PLAY_CACHE_TTL_SEC = 8.0


def _tcp_probe_host(ip, port, timeout=BOX_TCP_PROBE_TIMEOUT):
    host = str(ip or "").strip()
    if not host:
        return False
    try:
        p = int(port)
    except Exception:
        return False
    sock = None
    try:
        # Pro prime IPv4 adresy obchazime DNS getaddrinfo, aby nikdy neblokovalo
        try:
            socket.inet_aton(host)
            is_ipv4 = True
        except Exception:
            is_ipv4 = False
        if is_ipv4:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(float(timeout))
            sock.connect((host, p))
        else:
            sock = socket.create_connection((host, p), timeout=float(timeout))
        return True
    except Exception:
        return False
    finally:
        if sock is not None:
            try:
                sock.close()
            except Exception:
                pass


def _tcp_probe_box(box, timeout=BOX_TCP_PROBE_TIMEOUT):
    if not isinstance(box, dict):
        return False
    return _tcp_probe_host(box.get("ip", ""), box.get("port", 80), timeout=timeout)


def _get_box_health_rev():
    return _BOX_HEALTH_REV


def _is_box_known_offline(box):
    if not isinstance(box, dict):
        return False
    rk = _box_rec_key(box)
    with _BOX_HEALTH_LOCK:
        st = _BOX_HEALTH_STATE.get(rk)
        return bool(st is not None and st.get("online") is False)


def _get_cached_box_play_state(box):
    if not isinstance(box, dict):
        return None, None, 0.0
    rk = _box_rec_key(box)
    with _BOX_HEALTH_LOCK:
        st = _BOX_HEALTH_STATE.get(rk)
        if not st:
            return None, None, 0.0
        return st.get("online"), st.get("play_state"), float(st.get("play_at", 0.0) or 0.0)


def _record_box_health_result(box, is_online, play_state=None):
    global _BOX_HEALTH_REV
    if not isinstance(box, dict):
        return
    rk = _box_rec_key(box)
    now_m = time.monotonic()
    with _BOX_HEALTH_LOCK:
        cur = _BOX_HEALTH_STATE.get(rk)
        prev_online = cur.get("online") if cur else None
        prev_play = cur.get("play_state") if cur else None
        if is_online:
            next_play = play_state if play_state is not None else (
                None if prev_play and prev_play[0] == "OFFLINE" else prev_play
            )
            play_at = now_m if play_state is not None else (
                float(cur.get("play_at", 0.0) or 0.0) if (cur and next_play is not None) else 0.0
            )
            _BOX_HEALTH_STATE[rk] = {
                "online": True,
                "checked_at": now_m,
                "fail_count": 0,
                "next_check_at": now_m + BOX_ONLINE_RECHECK_SEC,
                "play_state": next_play,
                "play_at": play_at,
                "need_refresh": False,
            }
            if prev_online is not True or next_play != prev_play:
                _BOX_HEALTH_REV += 1
        else:
            prev_fails = int(cur.get("fail_count", 0) or 0) if cur else 0
            new_fails = prev_fails + 1
            step_idx = min(new_fails - 1, len(BOX_OFFLINE_BACKOFF_STEPS) - 1)
            delay = BOX_OFFLINE_BACKOFF_STEPS[step_idx]
            off_play = ("OFFLINE", "", "")
            _BOX_HEALTH_STATE[rk] = {
                "online": False,
                "checked_at": now_m,
                "fail_count": new_fails,
                "next_check_at": now_m + delay,
                "play_state": off_play,
                "play_at": now_m,
                "need_refresh": False,
            }
            if prev_online is not False or prev_play != off_play:
                _BOX_HEALTH_REV += 1


def _mark_box_online_by_ip(sender_ip):
    global _BOX_HEALTH_REV
    ip_s = str(sender_ip or "").strip()
    if not ip_s:
        return
    now_m = time.monotonic()
    matched = False
    try:
        boxes = get_active_boxes()
    except Exception:
        boxes = []
    with _BOX_HEALTH_LOCK:
        for b in boxes:
            if str(b.get("ip", "")).strip() != ip_s:
                continue
            rk = _box_rec_key(b)
            cur = _BOX_HEALTH_STATE.get(rk)
            prev_play = cur.get("play_state") if cur else None
            clean_play = None if (prev_play and prev_play[0] == "OFFLINE") else prev_play
            _BOX_HEALTH_STATE[rk] = {
                "online": True,
                "checked_at": now_m,
                "fail_count": 0,
                "next_check_at": 0.0,
                "play_state": clean_play,
                "play_at": 0.0 if clean_play is None else float(cur.get("play_at", 0.0) or 0.0),
                "need_refresh": True,
            }
            matched = True
        if matched:
            _BOX_HEALTH_REV += 1
    if matched:
        _BOX_HEALTH_WAKE.set()


def _announce_hello_to_peers_async():
    global _BOX_HELLO_THREAD
    if is_plugin_disabled():
        return

    def _worker():
        body = json.dumps({"version": str(PLUGIN_VERSION)}).encode("utf-8")
        # 2 kratke vlny po startu (+3s a +12s), aby se chytly i pomaleji startujici boxy
        for wait_s in (3.0, 9.0):
            if _BOX_HEALTH_STOP.wait(wait_s):
                return
            if is_plugin_disabled():
                return
            try:
                boxes = get_active_boxes()
            except Exception:
                boxes = []
            for b in boxes:
                if _BOX_HEALTH_STOP.is_set() or is_plugin_disabled():
                    return
                ip_s = str(b.get("ip", "")).strip()
                if not ip_s:
                    continue
                if not _tcp_probe_host(ip_s, HDD_DIRS_SYNC_PORT, timeout=BOX_TCP_PROBE_TIMEOUT):
                    continue
                try:
                    url = "http://%s:%d/rt499_hello" % (ip_s, HDD_DIRS_SYNC_PORT)
                    req = urllib.request.Request(
                        url,
                        data=body,
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urllib.request.urlopen(req, timeout=1.5) as resp:
                        resp.read(64)
                except Exception:
                    pass

    try:
        th = threading.Thread(target=_worker, daemon=True)
        _BOX_HELLO_THREAD = th
        th.start()
    except Exception:
        pass


def _box_health_monitor_loop():
    # Jedno spolecne klidne vlakno na pozadi pro kontrolu dostupnosti boxu
    if _BOX_HEALTH_STOP.wait(1.5):
        return
    while not _BOX_HEALTH_STOP.is_set():
        if is_plugin_disabled():
            if _BOX_HEALTH_STOP.wait(5.0):
                break
            continue
        try:
            boxes = get_active_boxes()
        except Exception:
            boxes = []

        now_m = time.monotonic()
        next_wake = now_m + 15.0

        if boxes:
            active_keys = set(_box_rec_key(b) for b in boxes)
            with _BOX_HEALTH_LOCK:
                for old_k in list(_BOX_HEALTH_STATE.keys()):
                    if old_k not in active_keys:
                        _BOX_HEALTH_STATE.pop(old_k, None)

            for b in boxes:
                if _BOX_HEALTH_STOP.is_set() or is_plugin_disabled():
                    break
                rk = _box_rec_key(b)
                with _BOX_HEALTH_LOCK:
                    cur = _BOX_HEALTH_STATE.get(rk)
                    due_at = float(cur.get("next_check_at", 0.0) or 0.0) if cur else 0.0
                    was_online = cur.get("online") if cur else None
                    need_refresh = bool(cur.get("need_refresh", False)) if cur else True
                if now_m < due_at:
                    if due_at < next_wake:
                        next_wake = due_at
                    continue

                reachable = _tcp_probe_box(b, timeout=BOX_TCP_PROBE_TIMEOUT)
                if not reachable:
                    _record_box_health_result(b, False)
                else:
                    if was_online is not True or need_refresh:
                        # Box prave najel nebo se ohlasil pres /rt499_hello -> dotahneme stav i casovace
                        try:
                            play_res = fetch_remote_current_play(b, timeout=2.0, skip_tcp_probe=True)
                        except Exception:
                            play_res = ("NONE", "", "")
                        if play_res[0] == "OFFLINE":
                            _record_box_health_result(b, False)
                        else:
                            _record_box_health_result(b, True, play_state=play_res)
                            try:
                                box_items = _fetch_remote_box_cache_items(b, timeout=2.5)
                                _update_remote_timer_cache_for_box(b, box_items)
                            except Exception:
                                pass
                    else:
                        _record_box_health_result(b, True)

                with _BOX_HEALTH_LOCK:
                    cur2 = _BOX_HEALTH_STATE.get(rk)
                    if cur2:
                        d2 = float(cur2.get("next_check_at", now_m + 15.0) or (now_m + 15.0))
                        if d2 < next_wake:
                            next_wake = d2

        wait_sec = max(1.0, min(15.0, next_wake - time.monotonic()))
        _BOX_HEALTH_WAKE.wait(wait_sec)
        _BOX_HEALTH_WAKE.clear()


def start_box_health_monitor():
    global _BOX_HEALTH_THREAD
    if is_plugin_disabled():
        stop_box_health_monitor()
        return
    _BOX_HEALTH_STOP.clear()
    if _BOX_HEALTH_THREAD is None or not _BOX_HEALTH_THREAD.is_alive():
        try:
            _BOX_HEALTH_THREAD = threading.Thread(target=_box_health_monitor_loop, daemon=True)
            _BOX_HEALTH_THREAD.start()
        except Exception:
            _BOX_HEALTH_THREAD = None
    _BOX_HEALTH_WAKE.set()
    _announce_hello_to_peers_async()


def stop_box_health_monitor():
    global _BOX_HEALTH_THREAD, _BOX_HELLO_THREAD
    _BOX_HEALTH_STOP.set()
    _BOX_HEALTH_WAKE.set()
    _BOX_HEALTH_THREAD = None
    _BOX_HELLO_THREAD = None


class _HddDirSyncHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return

    def _send_json(self, code, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _serve_ts_stream(self, parsed, head_only=False):
        sender_ip = self.client_address[0] if self.client_address else ""
        if not _is_private_lan_ip(sender_ip):
            self.send_response(403)
            self.end_headers()
            return
        qs = urllib.parse.parse_qs(parsed.query)
        raw_file = (qs.get("file") or [""])[0]
        f_path = str(raw_file or "").strip()
        if (
            not f_path.startswith("/")
            or "/../" in f_path
            or f_path.endswith("/..")
            or not f_path.lower().endswith(".ts")
            or not os.path.isfile(f_path)
        ):
            self.send_response(404)
            self.end_headers()
            return
        try:
            total_sz = int(os.path.getsize(f_path))
        except Exception:
            self.send_response(404)
            self.end_headers()
            return

        start = 0
        end = max(0, total_sz - 1)
        is_partial = False
        rng_hdr = str(self.headers.get("Range") or "").strip()
        if rng_hdr.lower().startswith("bytes=") and total_sz > 0:
            try:
                spec = rng_hdr[6:].split(",", 1)[0].strip()
                p_start, p_end = spec.split("-", 1)
                if p_start == "":
                    suffix = int(p_end)
                    start = max(0, total_sz - suffix)
                    end = total_sz - 1
                else:
                    start = int(p_start)
                    end = int(p_end) if p_end else (total_sz - 1)
                if start < 0 or start >= total_sz or end < start:
                    self.send_response(416)
                    self.send_header("Content-Range", "bytes */%d" % total_sz)
                    self.end_headers()
                    return
                if end >= total_sz:
                    end = total_sz - 1
                is_partial = True
            except Exception:
                start = 0
                end = max(0, total_sz - 1)
                is_partial = False

        content_len = (end - start + 1) if total_sz > 0 else 0
        self.send_response(206 if is_partial else 200)
        self.send_header("Content-Type", "video/mp2t")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(content_len))
        if is_partial:
            self.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, total_sz))
        self.end_headers()
        if head_only or content_len <= 0:
            return

        try:
            with open(f_path, "rb") as f:
                if start > 0:
                    f.seek(start)
                rem = content_len
                while rem > 0:
                    chunk = f.read(min(262144, rem))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    rem -= len(chunk)
        except Exception:
            pass

    def do_HEAD(self):
        parsed = urllib.parse.urlsplit(self.path)
        if parsed.path == "/rt499_stream":
            self._serve_ts_stream(parsed, head_only=True)
            return
        self.send_response(404)
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlsplit(self.path)
        if parsed.path == "/rt499_stream":
            self._serve_ts_stream(parsed, head_only=False)
            return
        if parsed.path == "/rt499_dirs":
            with _HDD_DIRS_LOCK:
                payload = {
                    "roots": list(HDD_DIRS_CACHE.get("local_roots", [])),
                    "dirs": list(HDD_DIRS_CACHE.get("local_dirs", [])),
                    "local_is_network": bool(HDD_DIRS_CACHE.get("local_is_network", False)),
                }
            self._send_json(200, payload)
            return

        if parsed.path == "/rt499_findrec":
            sender_ip = self.client_address[0] if self.client_address else ""
            if not _is_private_lan_ip(sender_ip):
                self.send_response(403)
                self.end_headers()
                return
            qs = urllib.parse.parse_qs(parsed.query)
            q_fn = (qs.get("filename") or [""])[0]
            q_dir = (qs.get("dirname") or [""])[0]
            q_name = (qs.get("name") or [""])[0]
            try:
                q_begin = int((qs.get("begin") or ["0"])[0])
            except Exception:
                q_begin = 0
            try:
                q_end = int((qs.get("end") or ["0"])[0])
            except Exception:
                q_end = 0
            q_allow_any = str((qs.get("allow_any") or ["0"])[0]).strip() == "1"
            q_timer = {
                "filename": q_fn,
                "dirname": q_dir,
                "name": q_name,
                "begin": q_begin,
                "end": q_end,
            }
            if not q_fn:
                loc_fn, loc_dir = _lookup_local_timer_filename_fallback(q_timer)
                if loc_fn:
                    q_timer["filename"] = loc_fn
                if loc_dir and not q_dir:
                    q_timer["dirname"] = loc_dir
            found_path, is_net, hdd_host_ip = _find_recording_on_local_fs(
                q_timer,
                physical_only=(not q_allow_any),
                allow_deep_scan=True,
            )
            if not found_path and q_fn:
                # Pokud predany filename pochazel z jineho mountu, zkusime dohledat i pres mistni RecordTimer
                loc_fn, loc_dir = _lookup_local_timer_filename_fallback(q_timer)
                if loc_fn and loc_fn != q_fn:
                    q_timer2 = dict(q_timer)
                    q_timer2["filename"] = loc_fn
                    if loc_dir:
                        q_timer2["dirname"] = loc_dir
                    found_path, is_net, hdd_host_ip = _find_recording_on_local_fs(
                        q_timer2,
                        physical_only=(not q_allow_any),
                        allow_deep_scan=True,
                    )
            f_dur, f_size = (
                _get_local_recording_stats(found_path, q_timer)
                if found_path
                else (0, 0)
            )
            if found_path and (f_dur > 0 or f_size > 0):
                _store_rec_stats_for_timer(
                    q_timer,
                    f_dur,
                    f_size,
                    resolved_ts_path=found_path,
                    push=False,
                    host_ip=_determine_host_ip_for_local_path(found_path),
                )
            self._send_json(
                200,
                {
                    "found": bool(found_path),
                    "path": found_path,
                    "is_network": bool(is_net),
                    "hdd_host_ip": hdd_host_ip,
                    "duration": int(f_dur),
                    "size": int(f_size),
                },
            )
            return

        if parsed.path == "/rt499_recstats":
            sender_ip = self.client_address[0] if self.client_address else ""
            if not _is_private_lan_ip(sender_ip):
                self.send_response(403)
                self.end_headers()
                return
            with _REC_STATS_LOCK:
                payload = {"stats": dict(REC_STATS_CACHE)}
            self._send_json(200, payload)
            return

        if parsed.path == "/rt499_hddfree":
            sender_ip = self.client_address[0] if self.client_address else ""
            if not _is_private_lan_ip(sender_ip):
                self.send_response(403)
                self.end_headers()
                return
            qs = urllib.parse.parse_qs(parsed.query)
            q_dir = (qs.get("dirname") or [""])[0]
            fb = _get_local_hdd_free_bytes(target_dir=q_dir)
            self._send_json(
                200,
                {
                    "ok": bool(fb >= 0),
                    "verified": True,
                    "free_bytes": int(fb),
                    "free_text": _format_hdd_free_size(fb) if fb >= 0 else "",
                },
            )
            return

        if parsed.path == "/rt499_version":
            sender_ip = self.client_address[0] if self.client_address else ""
            if not _is_private_lan_ip(sender_ip):
                self.send_response(403)
                self.end_headers()
                return
            try:
                lp = _get_local_plugin_path()
                lm = int(os.path.getmtime(lp)) if os.path.exists(lp) else 0
            except Exception:
                lm = 0
            self._send_json(
                200,
                {
                    "version": str(PLUGIN_VERSION),
                    "mtime": int(lm),
                    "lang": str(PLUGIN_LANG),
                },
            )
            return

        if parsed.path == "/rt499_bouquet":
            sender_ip = self.client_address[0] if self.client_address else ""
            if not _is_private_lan_ip(sender_ip):
                self.send_response(403)
                self.end_headers()
                return
            self._send_json(200, _get_local_active_bouquet_payload())
            return

        if parsed.path == "/rt499_audio":
            sender_ip = self.client_address[0] if self.client_address else ""
            if not _is_private_lan_ip(sender_ip):
                self.send_response(403)
                self.end_headers()
                return
            self._send_json(200, _get_local_audio_pref_payload())
            return

        if parsed.path == "/rt499_movedirs":
            sender_ip = self.client_address[0] if self.client_address else ""
            if not _is_private_lan_ip(sender_ip):
                self.send_response(403)
                self.end_headers()
                return
            qs = urllib.parse.parse_qs(parsed.query)
            q_path = (qs.get("path") or [""])[0]
            try:
                dirs, cdir = _collect_move_folders_for_source("LOCAL", q_path, None)
                self._send_json(200, {"ok": bool(dirs), "dirs": dirs, "cur_dir": cdir})
            except Exception as mde:
                self._send_json(200, {"ok": False, "dirs": [], "cur_dir": "", "err": str(mde)})
            return

        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        req_path = self.path.split("?", 1)[0]
        if req_path not in ("/rt499_dirs", "/rt499_recstats", "/rt499_update", "/rt499_sync_timers", "/rt499_hello", "/rt499_sync_boxes", "/rt499_sync_epg_refresh", "/rt499_moverec", "/rt499_updatetimerpath", "/rt499_deleterec", "/rt499_zap"):
            self.send_response(404)
            self.end_headers()
            return
        sender_ip = self.client_address[0] if self.client_address else ""
        if req_path == "/rt499_dirs":
            if sender_ip not in _allowed_sync_sender_ips():
                self.send_response(403)
                self.end_headers()
                return
        elif not _is_private_lan_ip(sender_ip):
            self.send_response(403)
            self.end_headers()
            return
        try:
            clen = int(self.headers.get("Content-Length", "0"))
        except Exception:
            clen = 0
        if req_path == "/rt499_hello":
            if clen > 0 and clen <= 4096:
                try:
                    self.rfile.read(clen)
                except Exception:
                    pass
            _mark_box_online_by_ip(sender_ip)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"OK")
            return
        max_len = 262144 if req_path == "/rt499_recstats" else 65536
        if clen <= 0 or clen > max_len:
            self.send_response(400)
            self.end_headers()
            return
        try:
            raw = self.rfile.read(clen)
            data = json.loads(raw.decode("utf-8", errors="ignore"))
            if req_path == "/rt499_sync_timers":
                sync_timer_cache_async()
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"OK")
                return
            if req_path == "/rt499_sync_epg_refresh":
                try:
                    in_ch = data.get("channels", []) if isinstance(data, dict) else []
                    in_en = bool(data.get("enable_auto", True)) if isinstance(data, dict) else True
                    res_epg = _request_main_thread_epg_sync(in_ch, enable_auto=in_en, timeout=4.0)
                    self._send_json(200, res_epg)
                except Exception as ee:
                    self._send_json(200, {"ok": False, "code": "ERR", "err": str(ee)})
                return
            if req_path == "/rt499_sync_boxes":
                try:
                    in_boxes = data.get("boxes", []) if isinstance(data, dict) else []
                    in_target = str(data.get("target_ip") or "").strip() if isinstance(data, dict) else ""
                    my_ip = in_target if (_ip_str_to_list(in_target) and _is_private_lan_ip(in_target)) else _get_local_lan_ip(sender_ip)
                    ok_s, cnt_s = _apply_synced_boxes_config(
                        in_boxes,
                        my_ip=my_ip,
                        set_local_tag_l=True,
                        trigger_bg_sync=True,
                    )
                    self._send_json(200, {"ok": bool(ok_s), "saved_count": int(cnt_s)})
                except Exception as se:
                    self._send_json(200, {"ok": False, "err": str(se)})
                return
            if req_path == "/rt499_moverec":
                try:
                    src_p = str(data.get("src_path") or "").strip() if isinstance(data, dict) else ""
                    dst_d = str(data.get("dest_dir") or "").strip() if isinstance(data, dict) else ""
                    ok_m, new_p, err_m = _move_local_ts_files(src_p, dst_d)
                    self._send_json(200, {"ok": bool(ok_m), "new_path": new_p, "err": err_m})
                except Exception as me:
                    self._send_json(200, {"ok": False, "new_path": "", "err": str(me)})
                return
            if req_path == "/rt499_updatetimerpath":
                try:
                    t_spec = data if isinstance(data, dict) else {}
                    nd = str(t_spec.get("new_dirname") or "").strip()
                    nf = str(t_spec.get("new_filename") or "").strip()
                    resolved_dir, resolved_fn = _resolve_moved_path_on_local_box(t_spec, nd, nf)
                    ok_u = _update_local_timer_path_raw(
                        _GLOBAL_SESSION, t_spec, resolved_dir, resolved_fn
                    )
                    self._send_json(
                        200,
                        {
                            "ok": bool(ok_u),
                            "dirname": resolved_dir,
                            "filename": resolved_fn,
                        },
                    )
                except Exception as ue:
                    self._send_json(200, {"ok": False, "err": str(ue)})
                return
            if req_path == "/rt499_deleterec":
                try:
                    f_p = str(data.get("file") or "").strip() if isinstance(data, dict) else ""
                    if (
                        not f_p.startswith("/")
                        or "/../" in f_p
                        or f_p.endswith("/..")
                        or not f_p.lower().endswith(".ts")
                    ):
                        self._send_json(200, {"ok": False, "err": "Invalid path"})
                        return
                    ok_d = _delete_local_ts_files_threadsafe(f_p)
                    self._send_json(200, {"ok": bool(ok_d)})
                except Exception as de:
                    self._send_json(200, {"ok": False, "err": str(de)})
                return
            if req_path == "/rt499_zap":
                try:
                    z_sref = str(data.get("sref") or "").strip() if isinstance(data, dict) else ""
                    z_force = bool(data.get("force")) if isinstance(data, dict) else False
                    if not z_sref:
                        self._send_json(200, {"ok": False, "source": "EMPTY"})
                        return
                    if (not z_force) and get_local_recording_info(_GLOBAL_SESSION)[0] != 0:
                        self._send_json(200, {"ok": False, "source": "RECORDING"})
                        return
                    ok_z, src_z = _request_main_thread_zap(z_sref, timeout=2.5)
                    self._send_json(200, {"ok": bool(ok_z), "source": str(src_z or "")})
                except Exception as ze:
                    self._send_json(200, {"ok": False, "source": "ERROR", "err": str(ze)})
                return
            if req_path == "/rt499_update":
                rem_ts = int(data.get("remote_ts") or 0) if isinstance(data, dict) else 0
                try:
                    _apply_local_github_update(remote_ts=rem_ts)
                    self._send_json(200, {"ok": True})
                    # Pozadavek na ciste rozdeleni bezicich zaznamu a restart GUI v hlavnim vlakne Enigma2
                    def _delayed_restart():
                        time.sleep(0.5)
                        _request_update_gui_restart_from_thread()
                    threading.Thread(target=_delayed_restart, daemon=True).start()
                except Exception as ue:
                    self._send_json(200, {"ok": False, "err": str(ue)})
                return
            if isinstance(data, dict):
                if req_path == "/rt499_dirs":
                    _update_remote_hdd_dirs(
                        sender_ip,
                        data.get("roots", []),
                        data.get("dirs", []),
                    )
                else:
                    _merge_rec_stats_entries(data.get("stats", {}))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"OK")
        except Exception:
            self.send_response(400)
            self.end_headers()


def _hdd_inotify_watch_loop():
    # Sledovani zmen slozek na lokalnim HDD pres Linux inotify (nulove buzeni uspanych disku)
    if _HDD_WATCH_STOP.wait(2.0):
        return

    scanned, _changed = _rescan_local_hdd_dirs_and_push(force_push=True)

    # Spustime inotify pouze pokud ma tento box vlastni lokalni HDD
    with _HDD_DIRS_LOCK:
        is_net_only = bool(HDD_DIRS_CACHE.get("local_is_network"))
    if is_net_only:
        return

    try:
        libc = ctypes.CDLL(None, use_errno=True)
        inotify_init = libc.inotify_init
        inotify_init.restype = ctypes.c_int
        inotify_add_watch = libc.inotify_add_watch
        inotify_add_watch.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_uint32]
        inotify_add_watch.restype = ctypes.c_int
        inotify_rm_watch = libc.inotify_rm_watch
        inotify_rm_watch.argtypes = [ctypes.c_int, ctypes.c_int]
        inotify_rm_watch.restype = ctypes.c_int
    except Exception:
        return

    IN_MOVED_FROM = 0x00000040
    IN_MOVED_TO = 0x00000080
    IN_CREATE = 0x00000100
    IN_DELETE = 0x00000200
    IN_DELETE_SELF = 0x00000400
    IN_MOVE_SELF = 0x00000800
    IN_ISDIR = 0x40000000
    WATCH_MASK = (
        IN_CREATE
        | IN_DELETE
        | IN_MOVED_FROM
        | IN_MOVED_TO
        | IN_DELETE_SELF
        | IN_MOVE_SELF
    )

    fd = inotify_init()
    if fd < 0:
        return

    path_to_wd = {}

    def _sync_watches(dir_list):
        target_set = set(dir_list or [])
        for old_p in list(path_to_wd.keys()):
            if old_p not in target_set:
                old_wd = path_to_wd.pop(old_p, None)
                if old_wd is not None and old_wd >= 0:
                    try:
                        inotify_rm_watch(fd, old_wd)
                    except Exception:
                        pass
        for p in dir_list or []:
            if p not in path_to_wd and os.path.isdir(p):
                try:
                    wd = inotify_add_watch(fd, p.encode("utf-8"), WATCH_MASK)
                    if wd >= 0:
                        path_to_wd[p] = wd
                except Exception:
                    pass

    try:
        _sync_watches(scanned)
        pending_rescan_at = 0.0
        while not _HDD_WATCH_STOP.is_set():
            if not path_to_wd:
                # Pokud disk nebyl pri startu pripojen, zkontrolujeme pripojeni po 30 s
                if _HDD_WATCH_STOP.wait(30.0):
                    break
                scanned, _ch = _rescan_local_hdd_dirs_and_push(force_push=False)
                _sync_watches(scanned)
                continue

            timeout_s = 0.4 if pending_rescan_at > 0 else 1.0
            try:
                rlist, _, _ = select.select([fd], [], [], timeout_s)
            except Exception:
                break

            if rlist:
                try:
                    data = os.read(fd, 65536)
                except Exception:
                    break
                off = 0
                dir_changed = False
                while off + 16 <= len(data):
                    _ewd, mask, _cookie, nlen = struct.unpack_from("iIII", data, off)
                    off += 16 + nlen
                    if mask & (IN_ISDIR | IN_DELETE_SELF | IN_MOVE_SELF):
                        dir_changed = True
                if dir_changed:
                    pending_rescan_at = time.monotonic() + 1.5

            if pending_rescan_at > 0 and time.monotonic() >= pending_rescan_at:
                pending_rescan_at = 0.0
                new_dirs, _ch = _rescan_local_hdd_dirs_and_push(force_push=False)
                _sync_watches(new_dirs)
    finally:
        try:
            os.close(fd)
        except Exception:
            pass


def start_lan_sync_server():
    global _HDD_SYNC_SERVER, _HDD_SYNC_THREAD
    if is_plugin_disabled():
        stop_lan_sync_server()
        return
    if _HDD_SYNC_SERVER is None:
        try:
            srv = _ReuseThreadingHTTPServer(("0.0.0.0", HDD_DIRS_SYNC_PORT), _HddDirSyncHandler)
            srv.timeout = 1.0
            _HDD_SYNC_SERVER = srv
            _HDD_SYNC_THREAD = threading.Thread(target=srv.serve_forever, daemon=True)
            _HDD_SYNC_THREAD.start()
        except Exception:
            _HDD_SYNC_SERVER = None


def stop_lan_sync_server():
    global _HDD_SYNC_SERVER, _HDD_SYNC_THREAD
    srv = _HDD_SYNC_SERVER
    _HDD_SYNC_SERVER = None
    _HDD_SYNC_THREAD = None
    if srv is not None:
        def _close_srv(s):
            try:
                s.shutdown()
            except Exception:
                pass
            try:
                s.server_close()
            except Exception:
                pass
        try:
            threading.Thread(target=_close_srv, args=(srv,), daemon=True).start()
        except Exception:
            pass


def start_hdd_dir_services():
    global _HDD_WATCH_THREAD
    if is_plugin_disabled():
        stop_hdd_dir_services()
        stop_lan_sync_server()
        return

    start_lan_sync_server()

    if not is_hdd_folder_picker_enabled():
        stop_hdd_dir_services()
        return

    # Spusteni inotify watcher vlakna pro lokalni HDD
    if _HDD_WATCH_THREAD is None or not _HDD_WATCH_THREAD.is_alive():
        _HDD_WATCH_STOP.clear()
        try:
            _HDD_WATCH_THREAD = threading.Thread(target=_hdd_inotify_watch_loop, daemon=True)
            _HDD_WATCH_THREAD.start()
        except Exception:
            _HDD_WATCH_THREAD = None

    # Nacteni aktualnich seznamu slozek z partnerskych boxu na pozadi
    _pull_all_remote_hdd_dirs_async()


def stop_hdd_dir_services():
    global _HDD_WATCH_THREAD
    _HDD_WATCH_STOP.set()
    _HDD_WATCH_THREAD = None


_load_hdd_dirs_cache()
_load_rec_stats_cache()
_load_rec_resume_cache()

def _ip_list_to_str(ip_val):
    try:
        if not ip_val or len(ip_val) != 4:
            return ""
        if list(ip_val) == [0, 0, 0, 0]:
            return ""
        return "%d.%d.%d.%d" % tuple(ip_val)
    except Exception:
        return ""


def is_plugin_disabled():
    try:
        return bool(config.plugins.remotetimerselect.plugin_disabled.value)
    except Exception:
        return False


def get_local_tag():
    try:
        val = config.plugins.remotetimerselect.local_tag.value.strip()
        return val[:2] if val else "L"
    except Exception:
        return "L"


def get_auto_cleanup_days():
    try:
        return int(config.plugins.remotetimerselect.auto_cleanup_days.value)
    except Exception:
        return 2


def is_auto_epg_refresh_enabled():
    try:
        return bool(config.plugins.remotetimerselect.auto_epg_refresh.value)
    except Exception:
        return False


def is_test_epg_refresh_enabled():
    try:
        return bool(config.plugins.remotetimerselect.test_epg_refresh.value)
    except Exception:
        return False


def is_finished_rec_at_end_enabled():
    try:
        return bool(config.plugins.remotetimerselect.finished_rec_at_end.value)
    except Exception:
        return False


def is_finished_rec_newest_first_enabled():
    try:
        return bool(
            is_finished_rec_at_end_enabled()
            and config.plugins.remotetimerselect.finished_rec_newest_first.value
        )
    except Exception:
        return False


def is_live_rec_selector_enabled():
    try:
        return bool(config.plugins.remotetimerselect.live_rec_selector.value)
    except Exception:
        return False


def is_zap_before_rec_enabled():
    try:
        return bool(config.plugins.remotetimerselect.zap_before_rec.value)
    except Exception:
        return True


def is_hdd_folder_picker_enabled():
    try:
        return bool(config.plugins.remotetimerselect.hdd_folder_picker.value)
    except Exception:
        return False


def is_hdd_folder_tree_enabled():
    try:
        return bool(
            is_hdd_folder_picker_enabled()
            and config.plugins.remotetimerselect.hdd_folder_tree.value
        )
    except Exception:
        return False


def get_active_boxes():
    cfg = config.plugins.remotetimerselect
    active = []
    for idx in range(1, 5):
        b_cfg = getattr(cfg, "box%d" % idx, None)
        if b_cfg is None:
            continue
        ip_str = _ip_list_to_str(b_cfg.ip.value)
        if not ip_str:
            continue
        name = b_cfg.name.value.strip() or ("Box%d" % idx)
        tag = b_cfg.tag.value.strip() or ("B%d" % idx)
        active.append(
            {
                "id": idx,
                "name": name,
                "tag": tag,
                "ip": ip_str,
                "port": int(b_cfg.port.value),
                "user": b_cfg.user.value.strip(),
                "password": b_cfg.password.value,
            }
        )
    return active


def get_box_saved_prefs(box):
    cfg = config.plugins.remotetimerselect
    try:
        if box is None:
            return (
                int(cfg.local_margin_before.value),
                int(cfg.local_margin_after.value),
                str(cfg.local_last_dirname.value or ""),
            )
        idx = box.get("id")
        if idx:
            b_cfg = getattr(cfg, "box%d" % int(idx), None)
            if b_cfg is not None:
                return (
                    int(b_cfg.margin_before.value),
                    int(b_cfg.margin_after.value),
                    str(b_cfg.last_dirname.value or ""),
                )
    except Exception:
        pass
    return 1, 2, ""


def save_box_prefs(box, margin_before, margin_after, last_dirname):
    cfg = config.plugins.remotetimerselect
    try:
        m_b = max(0, min(120, int(margin_before)))
        m_a = max(0, min(180, int(margin_after)))
        d_name = str(last_dirname or "")
        if box is None:
            cfg.local_margin_before.value = m_b
            cfg.local_margin_after.value = m_a
            cfg.local_last_dirname.value = d_name
            cfg.local_margin_before.save()
            cfg.local_margin_after.save()
            cfg.local_last_dirname.save()
        else:
            idx = box.get("id")
            if idx:
                b_cfg = getattr(cfg, "box%d" % int(idx), None)
                if b_cfg is not None:
                    b_cfg.margin_before.value = m_b
                    b_cfg.margin_after.value = m_a
                    b_cfg.last_dirname.value = d_name
                    b_cfg.margin_before.save()
                    b_cfg.margin_after.save()
                    b_cfg.last_dirname.save()
        configfile.save()
    except Exception:
        pass


_BOXES_SYNC_LOCK = threading.Lock()
MAX_REMOTE_BOX_SLOTS = 4


def _ip_str_to_list(ip_str):
    try:
        parts = [int(p) for p in str(ip_str or "").strip().split(".")]
        if len(parts) == 4 and all(0 <= p <= 255 for p in parts) and parts != [0, 0, 0, 0]:
            return parts
    except Exception:
        pass
    return None


def _ip_last_octet_sort_key(box_dict):
    parts = _ip_str_to_list((box_dict or {}).get("ip", ""))
    if parts is None:
        return (999, 999, 999, 999)
    # Vzestupne podle posledniho trojcisli (oktetu) IP adresy
    return (parts[3], parts[0], parts[1], parts[2])


def _get_local_lan_ip(peer_ip=None):
    probes = []
    if peer_ip and _is_private_lan_ip(peer_ip):
        probes.append((str(peer_ip).strip(), 80))
    probes.append(("192.168.1.1", 80))
    probes.append(("10.0.0.1", 80))
    probes.append(("172.16.0.1", 80))
    for host, port in probes:
        s = None
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect((host, port))
            ip_s = str(s.getsockname()[0] or "").strip()
            if ip_s and _is_private_lan_ip(ip_s) and not ip_s.startswith("127."):
                return ip_s
        except Exception:
            pass
        finally:
            if s is not None:
                try:
                    s.close()
                except Exception:
                    pass
    return ""


def _get_local_openwebif_port():
    try:
        ow = getattr(config, "OpenWebif", None)
        if ow is not None and hasattr(ow, "port"):
            p = int(ow.port.value)
            if 1 <= p <= 65535:
                return p
    except Exception:
        pass
    return 80


def _derive_remote_tag(box_name, explicit_tag="", local_tag_val="", used_tags=None):
    used = set(str(t or "").strip().upper() for t in (used_tags or []))
    used.add("L")
    ex = str(explicit_tag or "").strip()
    # Vzdalena znacka boxu NIKDY nesmi byt L (L je vyhrazeno pro mistni box na kazdem prijimaci)
    if ex and not _is_reserved_local_tag(ex):
        return ex[:2]
    lt = str(local_tag_val or "").strip()
    if lt and not _is_reserved_local_tag(lt) and lt.upper() not in used:
        return lt[:2]
    alnum = "".join(ch for ch in str(box_name or "").strip() if ch.isalnum()).upper()
    if len(alnum) >= 2 and alnum[:2] not in used:
        return alnum[:2]
    if len(alnum) >= 1 and alnum[:1] not in used:
        return alnum[:1]
    base_ch = alnum[:1] if alnum else "B"
    for n in range(1, 10):
        cand = "%s%d" % (base_ch, n)
        if cand not in used:
            return cand
    return "BX"


def _sanitize_cluster_boxes(raw_boxes):
    # Ocisti a deduplikuje seznam boxu podle IP, vzdy odstrani rezervovane nazvy Local a znacku L
    # a seradi vzestupne podle posledniho oktetu IP
    by_ip = {}
    used_tags = set(["L"])
    for item in (raw_boxes or []):
        if not isinstance(item, dict):
            continue
        ip_s = str(item.get("ip") or "").strip()
        parts = _ip_str_to_list(ip_s)
        if parts is None or not _is_private_lan_ip(ip_s):
            continue
        norm_ip = "%d.%d.%d.%d" % tuple(parts)
        try:
            port_v = int(item.get("port") or 80)
        except Exception:
            port_v = 80
        if port_v < 1 or port_v > 65535:
            port_v = 80
        name_v = str(item.get("name") or "").strip()[:40]
        if _is_reserved_local_name(name_v):
            name_v = "Box%d" % parts[3]
        raw_tag = str(item.get("tag") or "").strip()[:2]
        if not raw_tag or _is_reserved_local_tag(raw_tag):
            tag_v = _derive_remote_tag(name_v, explicit_tag="", local_tag_val="", used_tags=used_tags)
        else:
            tag_v = raw_tag
        used_tags.add(tag_v.upper())
        user_v = str(item.get("user") or "").strip()[:64]
        pass_v = str(item.get("password") or "")[:64]
        by_ip[norm_ip] = {
            "ip": norm_ip,
            "name": name_v,
            "tag": tag_v,
            "port": port_v,
            "user": user_v,
            "password": pass_v,
        }
    out = list(by_ip.values())
    out.sort(key=_ip_last_octet_sort_key)
    return out


def _apply_synced_boxes_config(cluster_boxes, my_ip, set_local_tag_l=True, trigger_bg_sync=True):
    # Ulozi jednotny seznam boxu do box1..box4 (bez vlastni IP, vzestupne dle posledniho oktetu IP)
    # a zachova ulozene per-IP posuny/slozky i rucni hesla OpenWebif.
    clean_all = _sanitize_cluster_boxes(cluster_boxes)
    my_ip_s = str(my_ip or "").strip()
    if not clean_all or not my_ip_s:
        return False, 0

    with _BOXES_SYNC_LOCK:
        cfg = config.plugins.remotetimerselect

        # 1. Zaloha dosavadnich per-IP predvoleb (marginy, posledni slozka, auth)
        prev_by_ip = {}
        for idx in range(1, MAX_REMOTE_BOX_SLOTS + 1):
            b_cfg = getattr(cfg, "box%d" % idx, None)
            if b_cfg is None:
                continue
            old_ip = _ip_list_to_str(b_cfg.ip.value)
            if old_ip:
                prev_by_ip[old_ip] = {
                    "user": str(b_cfg.user.value or ""),
                    "password": str(b_cfg.password.value or ""),
                    "margin_before": int(b_cfg.margin_before.value),
                    "margin_after": int(b_cfg.margin_after.value),
                    "last_dirname": str(b_cfg.last_dirname.value or ""),
                }

        # 2. Vlastni identita tohoto boxu (lokalni znacka L, nazev i vzdalena znacka)
        my_entry = None
        remotes = []
        for b in clean_all:
            if b["ip"] == my_ip_s:
                my_entry = b
            else:
                remotes.append(b)
        remotes.sort(key=_ip_last_octet_sort_key)

        if my_entry is not None:
            if my_entry.get("name"):
                cfg.local_name.value = str(my_entry["name"])
                cfg.local_name.save()
            if my_entry.get("tag"):
                cfg.local_remote_tag.value = str(my_entry["tag"])[:2]
                cfg.local_remote_tag.save()

        if set_local_tag_l:
            cfg.local_tag.value = "L"
            cfg.local_tag.save()

        # 3. Zapis box1..box4 presne ve stejnem vzestupnem poradi dle posledniho trojcisli IP
        saved_count = 0
        for idx in range(1, MAX_REMOTE_BOX_SLOTS + 1):
            b_cfg = getattr(cfg, "box%d" % idx, None)
            if b_cfg is None:
                continue
            if (idx - 1) < len(remotes):
                item = remotes[idx - 1]
                ip_list = _ip_str_to_list(item["ip"]) or [0, 0, 0, 0]
                old_p = prev_by_ip.get(item["ip"], {})
                in_user = str(item.get("user") or "").strip()
                in_pass = str(item.get("password") or "")
                b_cfg.name.value = str(item["name"])
                b_cfg.tag.value = str(item["tag"])
                b_cfg.ip.value = ip_list
                b_cfg.port.value = int(item.get("port") or 80)
                b_cfg.user.value = in_user if in_user else str(old_p.get("user", ""))
                b_cfg.password.value = in_pass if (in_user or in_pass) else str(old_p.get("password", ""))
                b_cfg.margin_before.value = int(old_p.get("margin_before", 1))
                b_cfg.margin_after.value = int(old_p.get("margin_after", 2))
                b_cfg.last_dirname.value = str(old_p.get("last_dirname", ""))
                saved_count += 1
            else:
                b_cfg.name.value = "Box%d" % idx
                b_cfg.tag.value = "B%d" % idx
                b_cfg.ip.value = [0, 0, 0, 0]
                b_cfg.port.value = 80
                b_cfg.user.value = ""
                b_cfg.password.value = ""
                b_cfg.margin_before.value = 1
                b_cfg.margin_after.value = 2
                b_cfg.last_dirname.value = ""

            for fld in ("name", "tag", "ip", "port", "user", "password", "margin_before", "margin_after", "last_dirname"):
                try:
                    getattr(b_cfg, fld).save()
                except Exception:
                    pass

        try:
            cfg.save()
            configfile.save()
        except Exception:
            pass

    # 4. Reset health cache a okamzita synchronizace casovacu/slozek na pozadi
    try:
        global _BOX_HEALTH_REV
        with _BOX_HEALTH_LOCK:
            _BOX_HEALTH_STATE.clear()
            _BOX_HEALTH_REV += 1
        _BOX_HEALTH_WAKE.set()
    except Exception:
        pass

    if trigger_bg_sync:
        try:
            sync_timer_cache_async()
            _pull_all_remote_hdd_dirs_async()
            _pull_all_remote_rec_stats_async()
        except Exception:
            pass

    return True, saved_count


def _build_cluster_from_local_config():
    # Sestavi kompletni seznam vsech boxu (vcetne tohoto lokalniho) z aktualni konfigurace
    # a zkontroluje, ze zadny box nebude rozeslan jako Local nebo se znackou L.
    # Vraci (local_ip, cluster, self_entry, err_code, err_arg)
    cfg = config.plugins.remotetimerselect
    raw_entries = []
    first_ip = ""
    slot_meta = []
    for idx in range(1, MAX_REMOTE_BOX_SLOTS + 1):
        b_cfg = getattr(cfg, "box%d" % idx, None)
        if b_cfg is None:
            continue
        ip_s = _ip_list_to_str(b_cfg.ip.value)
        if not ip_s:
            continue
        if not first_ip:
            first_ip = ip_s
        b_name = str(b_cfg.name.value or "").strip()
        b_tag = str(b_cfg.tag.value or "").strip()
        slot_meta.append((idx, ip_s, b_name, b_tag))
        raw_entries.append(
            {
                "ip": ip_s,
                "name": b_name or ("Box%d" % idx),
                "tag": b_tag or ("B%d" % idx),
                "port": int(b_cfg.port.value),
                "user": str(b_cfg.user.value or "").strip(),
                "password": str(b_cfg.password.value or ""),
            }
        )

    local_ip = _get_local_lan_ip(first_ip)
    if not local_ip:
        return "", [], None, "NO_LOCAL_IP", None

    # Kontrola vzdalenych slotu (nesmi mit Local ani znacku L)
    self_in_slots = None
    for idx, ip_s, b_name, b_tag in slot_meta:
        if ip_s == local_ip:
            self_in_slots = (idx, b_name, b_tag)
            continue
        if _is_reserved_local_name(b_name) or _is_reserved_local_tag(b_tag):
            return local_ip, [], None, "BAD_REMOTE_BOX", idx

    if self_in_slots is not None:
        _s_idx, s_name, s_tag = self_in_slots
        if _is_reserved_local_name(s_name):
            return local_ip, [], None, "BAD_LOCAL_NAME", None
        if _is_reserved_local_tag(s_tag):
            return local_ip, [], None, "BAD_LOCAL_TAG", None
    else:
        raw_l_name = str(cfg.local_name.value or "").strip()
        if _is_reserved_local_name(raw_l_name):
            return local_ip, [], None, "BAD_LOCAL_NAME", None
        raw_l_rtag = str(cfg.local_remote_tag.value or "").strip()
        if _is_reserved_local_tag(raw_l_rtag):
            return local_ip, [], None, "BAD_LOCAL_TAG", None
        used_tags = [b["tag"] for b in raw_entries]
        l_rtag = _derive_remote_tag(
            raw_l_name,
            explicit_tag=raw_l_rtag,
            local_tag_val=str(cfg.local_tag.value or "").strip(),
            used_tags=used_tags,
        )
        raw_entries.append(
            {
                "ip": local_ip,
                "name": raw_l_name,
                "tag": l_rtag,
                "port": _get_local_openwebif_port(),
                "user": "",
                "password": "",
            }
        )

    cluster = _sanitize_cluster_boxes(raw_entries)
    self_entry = next((b for b in cluster if b["ip"] == local_ip), None)
    return local_ip, cluster, self_entry, "", None


def _push_boxes_config_to_peer(target_box, cluster_boxes, sender_ip, timeout=5.0):
    url = "http://%s:%d/rt499_sync_boxes" % (target_box["ip"], HDD_DIRS_SYNC_PORT)
    body = json.dumps(
        {
            "boxes": cluster_boxes,
            "sender_ip": str(sender_ip or ""),
            "target_ip": str(target_box["ip"]),
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read(16384)
    data = json.loads(raw.decode("utf-8", errors="ignore"))
    if isinstance(data, dict) and data.get("ok"):
        return True, ""
    return False, str((data or {}).get("err") or "Error")


DETAILED_HELP_SECTIONS = [
    [
        "1. Live-TV und EPG",
        [
            "REC (im Live-TV) - öffnet das Fenster Womit aufnehmen für eine Sofortaufnahme der aktuellen Sendung mit einer beliebigen Box (falls in den Einstellungen aktiviert).",
            "ROT (im Live-TV) - öffnet die Liste entfernter Boxen zum Starten eines Streams von der gewählten Box.",
            "REC / Timer im EPG hinzufügen - öffnet die Box-Auswahl zum Planen einer Aufnahme; bereits geplante Sendungen sind im EPG gelb mit Box-Kennung markiert.",
            "MENÜ -> Timer -> Alle Timer (oder über Plugins / Erweiterungen) - öffnet die Gesamtübersicht der Timer aller Boxen."
        ]
    ],
    [
        "2. Fenster Womit aufnehmen (Box-Auswahl für Aufnahme)",
        [
            "AUF / AB - Auswahl der Box (unten wird angezeigt, was die Box wiedergibt oder ob sie aufnimmt / im Standby ist).",
            "LINKS / RECHTS - in der oberen Zeile wählt man mit den Pfeiltasten die Box aus, auf der eine Aufnahme abgebrochen werden soll.",
            "OK - öffnet beim Planen aus dem EPG oder auf einer freien Box die Vor-/Nachlauf- und Ordnerauswahl; im Live-TV (REC) wechselt OK auf einer gerade aufnehmenden Box zu OK = Stop & Go! (stoppt die Aufnahme sofort ohne Rückfrage, speichert sie unter Fertig und startet sie neu); in der oberen Zeile wird der bestehende Timer gelöscht/gestoppt.",
            "PLAY (▶) - startet einen Stream von der gewählten Box (bei aktiver REC direkt den aufgenommenen Sender, sonst die Senderliste).",
            "GRÜN - fügt einen reinen Umschalttimer hinzu (ohne Aufnahme; die gewählte Box leuchtet 1 Minute grün und danach wieder weiß, bei REC-Start sofort rot).",
            "BLAU - prüft und startet ein Plugin-Update von GitHub (aktualisiert eine Box oder alle Boxen gleichzeitig).",
            "EXIT - schließt das Fenster ohne Änderung."
        ]
    ],
    [
        "3. Auswahl entfernter Boxen für Stream (ROT im Live-TV)",
        [
            "AUF / AB - Auswahl einer entfernten Box.",
            "OK - lädt die Senderliste (Playlist) der gewählten Box; falls die Box gerade aufnimmt, startet direkt der Stream des aufgenommenen Senders.",
            "BLAU - prüft und startet ein Plugin-Update von GitHub (aktualisiert eine Box oder alle Boxen gleichzeitig).",
            "EXIT - zurück zum Live-TV."
        ]
    ],
    [
        "4. Senderliste der entfernten Box (Playlist)",
        [
            "AUF / AB - Bewegung durch die Sender.",
            "LINKS / RECHTS - schnelle Bewegung in der Liste.",
            "OK - schaltet die entfernte Box um und startet den Stream des gewählten Senders.",
            "REC - startet eine Sofortaufnahme des gewählten Senders auf der entfernten Box und wechselt zu dessen Stream.",
            "EXIT - zurück."
        ]
    ],
    [
        "5. Vor-/Nachlauf und Ordnerwahl (vor Aufnahmestart)",
        [
            "AUF / AB - Wechsel der Einträge (Vorlauf, Nachlauf, Endlosaufnahme ∞ für 24 h, Aufnahmepfad).",
            "LINKS / RECHTS - Werte ändern; in der Pfadzeile durch Ordner blättern oder den Ordnerbaum öffnen (falls aktiviert).",
            "OK / GRÜN - speichert den Timer oder startet sofort die Aufnahme (OK im Ordnerbaum ebenso). Bei Kollision wird eine Kürzung 1 Min vor dem nächsten Timer angeboten.",
            "BLAU - fügt einen reinen Umschalttimer hinzu (die gewählte Box leuchtet 1 Minute grün und danach wieder weiß).",
            "ROT - bricht ab (bei bestehendem Timer wird Löschen/Stoppen angeboten).",
            "EXIT - Vorgang abbrechen."
        ]
    ],
    [
        "6. Alle Timer (Gesamtübersicht aller Boxen)",
        [
            "AUF / AB - Zeilenauswahl (oben rechts erscheinen Ordner sowie bei fertigen Aufnahmen Dauer + Dateigröße).",
            "OK / PLAY (▶) - spielt eine fertige Aufnahme ([Fertig]) ab; in der obersten Zeile werden alle fertigen und fehlgeschlagenen Timer gelöscht (niemals Aufnahmedateien).",
            "REC - stoppt eine laufende Aufnahme ([Aufnahme]) und verschiebt sie nach [Fertig].",
            "ROT - bei [Wartet] / [Fehlgeschlagen] / [Deaktiviert] sofortiges Löschen; bei [Fertig] Auswahl Timer löschen / Timer und Aufnahme löschen; bei [Aufnahme] Warnung Achtung, REC wird gestoppt! und dieselbe Auswahl (stoppt zuvor immer die Aufnahme).",
            "GRÜN - sucht Sendungstreffer im EPG (weitere Ausstrahlungen desselben Senders; bei keinem Treffer kann mit Grün nach weiteren Episoden gesucht werden).",
            "GELB / MENÜ - öffnet die Box-Einstellungen.",
            "BLAU - Endzeit eines laufenden oder wartenden Timers ändern (LINKS/RECHTS ±1 Min, AUF/AB ±5 Min, <</>> ±1 Std., OK/GRÜN speichert).",
            "STOP - Aufnahme-Box wechseln: bei [Wartet] verschiebt es den Timer auf eine freie Box; bei [Aufnahme] Übergabe im laufenden Betrieb in denselben Ordner mit kurzer Überlappung, alte Aufnahme wird als [Fertig] gestoppt (Kollisionsprüfung, Endlos-REC wird vor dem nächsten Timer gekürzt).",
            "DOPPELPFEIL RECHTS (>>) - öffnet bei [Fertig] den Ordnerbaum (aktueller Ordner gelb) und verschiebt nach OK die Aufnahme samt Begleitdateien inklusive Pfad-Update.",
            "EXIT - schließt das Fenster."
        ]
    ],
    [
        "7. Live-Stream-Player der entfernten Box",
        [
            "OK / INFO - zeigt / verbirgt die untere Leiste mit Sender und EPG.",
            "PFEILE (AUF/AB/LINKS/RECHTS) - öffnet die Senderliste der entfernten Box (falls verfügbar).",
            "P+ / P- - schaltet direkt durch die Senderliste ohne Fenster (P+ Richtung Listenende, P- Richtung Anfang); beim Stream vom aufgenommenen Sender gesperrt.",
            "REC - startet eine Sofortaufnahme des laufenden Senders auf der streamenden Box (öffnet direkt das Vor-/Nachlauf- und Ordnerfenster; nach Bestätigung läuft der Stream mit REC-Anzeige weiter).",
            "GELB / AUDIO - Auswahl der Tonspur (beim Stream-Start wird automatisch die auf der entfernten Box eingestellte Tonspur bzw. deren bevorzugte Sprache übernommen).",
            "EXIT / STOP - beendet den Stream und kehrt zum TV zurück. Der Hintergrund-Wächter beendet den Stream automatisch 30 s vor einem geplanten Timer auf der entfernten Box."
        ]
    ],
    [
        "8. Player für fertige Aufnahmen",
        [
            "OK / INFO - zeigt / verbirgt die Zeitleiste mit Position und Gesamtdauer.",
            "PLAY / PAUSE - Wiedergabe pausieren und fortsetzen.",
            "LINKS / RECHTS - Sprung zurück / vor um 30 Sekunden.",
            "AB / AUF - Sprung zurück / vor um 1 Minute.",
            "1/3, 4/6, 7/9 - Sprünge gemäß Enigma2-Einstellung (Standard ±15 s, ±1 Min, ±5 Min; mehrfaches Drücken summiert).",
            "GELB / AUDIO - Auswahl der Tonspur der laufenden Aufnahme (wird automatisch gemäß der bevorzugten Sprache der Box gewählt).",
            "EXIT / STOP - speichert die aktuelle Wiedergabeposition und kehrt zu Alle Timer zurück (beim nächsten Start wird Fortsetzen Ja/Nein angeboten; am Aufnahmeende schließt der Player automatisch)."
        ]
    ],
    [
        "9. Entfernte Boxen - Einstellungen",
        [
            "OK - öffnet die Tastatur / bestätigt den Eintrag (unten befinden sich Zeilen zum Öffnen dieser Hilfe oder zum Deinstallieren des Plugins).",
            "LINKS / RECHTS - schaltet Ja/Nein-Optionen und Zahlenwerte um.",
            "Vor Aufnahme umschalten - schaltet eine eingeschaltete Box vor Aufnahmestart zuerst über die Favoritenlisten (Bouquets) um und nutzt nur falls nicht vorhanden die Gesamtdatenbank (lamedb); im Standby bleibt die Box aus.",
            "GRÜN - speichert die Einstellungen und schließt das Fenster.",
            "GELB (Namen senden) - sendet Namen und IPs aller Boxen per Knopfdruck an alle anderen Boxen mit Plugin (jede Box erhält lokal L, andere Boxen werden aufsteigend nach dem letzten IP-Oktett sortiert).",
            "Eigene Box vor dem Senden richtig ausfüllen: 'Kennung dieser Box' auf L lassen (jede Box ist für sich selbst lokal). Bei 'Name dieser Box für andere Boxen' den echten Namen eintragen (z. B. SF8008 oder Wohnzimmer, nicht Local) und bei 'Kennung dieser Box für andere' 1-2 Zeichen angeben (nicht L, oder leer lassen für Automatik). Die anderen Boxen sehen diese Box dann unter diesem Namen und dieser Kennung.",
            "BLAU (Plugin aktualisieren) - prüft und startet ein Plugin-Update von GitHub (aktualisiert eine Box oder alle Boxen gleichzeitig).",
            "ROT / EXIT - schließt die Einstellungen ohne Speichern."
        ]
    ],
    [
        "10. Farben und blinkende Statusanzeigen",
        [
            "Rot [Aufnahme] - aktive Aufnahme (bei Endlosaufnahme wechseln Endzeit / Enddatum / ∞ sowie [Aufnahme] <-> [∞]).",
            "Grün [Wartet] - geplanter zukünftiger Timer (bei Endlos-Timer grünes Blinken mit [∞]).",
            "Grün [Umgesch.] / grüne Box-Zeile - reines Umschalten (ohne Aufnahme); in der Box-Auswahl leuchtet die Box 1 Minute grün und verschwindet nach 1 Minute automatisch aus der Timerliste, bei REC-Start sofort rot.",
            "Blau [Fertig] + blauer Kreis - abgeschlossene Aufnahme (leerer Kreis = nicht angesehen, anteilig gefüllt = teilweise angesehen, voller Kreis = bis zum Ende angesehen).",
            "Orange [Fehlgeschlagen] - Aufnahme fehlgeschlagen oder abgelaufen.",
            "Gelb Double (in roten oder grünen Klammern) - dieselbe Sendung ist auf 2 oder mehr Boxen gleichzeitig geplant oder wird aufgenommen.",
            "Gelb Unvollst. - Sofort- oder Endlosaufnahme wurde vor einer Timer-Kollision gekürzt."
        ]
    ],
    [
        "11. Auto refresh EPG und Test refresh EPG in 1 Min",
        [
            "Aktivierung in den Einstellungen: Option 'Auto refresh EPG? (ab 04:01)' unter Auto-Löschen (Standard: Nein). Ohne Ja können keine Sender gewählt werden; erst nach Umstellen auf Ja öffnet sich die Bouquet- und Senderauswahl.",
            "Bouquet- und Senderauswahl: Standardmäßig sind alle Bouquets und Sender abgewählt. Es können maximal 12 Sender ausgewählt werden (auch über mehrere Bouquets). Jeder Sender bleibt 2 Minuten aktiv (Gesamtdauer: Senderanzahl x 2 Min., max. 24 Min.).",
            "Gemeinsame Senderliste: Die markierten Sender gelten gemeinsam für den nächtlichen Auto refresh EPG und für 'Test refresh EPG in 1 Min' (zwischen Ausführliche Hilfe und Uninstall plugin).",
            "Test refresh EPG in 1 Min: Ohne Ja keine Senderauswahl. Bei Ja öffnet sich die gemeinsame Auswahl und es werden laufende Aufnahmen sowie geplante Timer im gesamten Testfenster geprüft. Bei Konflikt wird auf Nein zurückgesetzt. Der Suchlauf startet immer erst 1 Minute nach dem Speichern mit Grün und springt nach Abschluss oder Abbruch automatisch auf Nein zurück.",
            "Aufnahme- und Umschalt-Schutz: Beim nächtlichen Zyklus ab 04:01 wird das Fenster von 04:00 bis Zyklusende + 2 Min. geprüft; schlägt 04:01 fehl oder wird übersprungen, erfolgt um 06:00 ein automatischer Wiederholungsversuch mit denselben Eigenschaften. Während des Laufs beendet jedes manuelle Umschalten, Standby-Wechsel oder eine bevorstehende Aufnahme den Zyklus sofort.",
            "Standby-Betrieb und Rückkehr: Bei eingeschalteter Box wird am Ende wieder auf das ursprüngliche Bouquet und den ursprünglichen Sender zurückgeschaltet. Im Standby wird lautlos ohne TV-Wecken getunt und der Tuner danach sauber freigegeben.",
            "Protokoll: Jedes Umschalten wird mit Zeit und Sendername in /etc/enigma2/rt499_epg_refresh.log gespeichert (Auswahl in /etc/enigma2/rt499_epg_refresh.json).",
            "Einstellungen an andere Boxen senden: Die Zeile 'Auto refresh EPG senden (OK = Boxen wählen)' unter Test refresh EPG öffnet die Boxenauswahl und sendet die gewählten Sender inkl. Umstellung von Auto refresh EPG auf Ja (gilt nicht für Test). Geprüft wird nur, ob ein Bouquet mit gleichem Namen existiert — sonst erscheint für 6 s eine Warnung und nichts wird gespeichert; fehlende Sender im gleichnamigen Bouquet werden auf der entfernten Box automatisch übersprungen."
        ]
    ]
]


def _wrap_help_text(text, max_chars):
    words = str(text or "").split()
    if not words:
        return [""]
    lines = []
    cur = words[0]
    for w in words[1:]:
        if len(cur) + 1 + len(w) <= max_chars:
            cur = cur + " " + w
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


class DetailedHelpScreen(Screen):
    # Prehledna rolovatelna napoveda ke vsem obrazovkam a tlacitkum pluginu
    def __init__(self, session):
        Screen.__init__(self, session)
        self.setTitle("")

        desktop_w = 1920
        desktop_h = 1080
        try:
            sz = getDesktop(0).size()
            desktop_w = sz.width()
            desktop_h = sz.height()
        except Exception:
            pass

        is_fhd = desktop_w >= 1920
        if is_fhd:
            win_w, win_h = 1760, 940
            pad_x = 32
            bar_h, sep_h = 68, 2
            title_font = 34
            font_sz = 27
            item_h = 40
            hint_font = 22
            hint_h = 38
            max_chars = 96
        else:
            win_w, win_h = 1180, 640
            pad_x = 20
            bar_h, sep_h = 48, 1
            title_font = 23
            font_sz = 19
            item_h = 28
            hint_font = 16
            hint_h = 28
            max_chars = 88

        pos_x = max(10, (desktop_w - win_w) // 2)
        pos_y = max(10, (desktop_h - win_h) // 2)
        inner_w = win_w - (2 * pad_x)
        list_y = bar_h + sep_h + (12 if is_fhd else 8)
        hint_y = win_h - hint_h - (10 if is_fhd else 6)
        sep2_y = hint_y - sep_h - (6 if is_fhd else 4)
        avail_h = max(item_h * 4, sep2_y - list_y - (8 if is_fhd else 6))
        list_h = (avail_h // item_h) * item_h

        self.skin = (
            '<screen name="DetailedHelpScreen" position="%d,%d" size="%d,%d" title="" flags="wfNoBorder" backgroundColor="#18000000">'
            '<eLabel position="0,0" size="%d,%d" backgroundColor="#0c181818" zPosition="0" />'
            '<eLabel position="0,%d" size="%d,%d" backgroundColor="#003c3c3c" zPosition="1" />'
            '<widget source="title_lbl" render="Label" position="%d,0" size="%d,%d" font="Regular;%d" foregroundColor="#00ffcc33" backgroundColor="#0c181818" transparent="1" valign="center" noWrap="1" zPosition="2" />'
            '<widget name="list" position="%d,%d" size="%d,%d" font="Regular;%d" itemHeight="%d" backgroundColor="#18000000" transparent="1" scrollbarMode="showOnDemand" enableWrapAround="0" />'
            '<eLabel position="%d,%d" size="%d,%d" backgroundColor="#003c3c3c" zPosition="1" />'
            '<widget source="hint_lbl" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00aaaaaa" backgroundColor="#18000000" transparent="1" valign="center" noWrap="1" />'
            "</screen>"
        ) % (
            pos_x, pos_y, win_w, win_h,
            win_w, bar_h,
            bar_h, win_w, sep_h,
            pad_x, inner_w, bar_h, title_font,
            pad_x, list_y, inner_w, list_h, font_sz, item_h,
            pad_x, sep2_y, inner_w, sep_h,
            pad_x, hint_y, inner_w, hint_h, hint_font,
        )

        self["title_lbl"] = StaticText("Ausführliche Hilfe - Remote Timer 499 (ver.%s)" % PLUGIN_VERSION)
        self["hint_lbl"] = StaticText("AUF/AB = Zeile   |   LINKS/RECHTS / P+/P- = Seite   |   OK / EXIT = schließen")

        flags = RT_HALIGN_LEFT | RT_VALIGN_CENTER
        entries = []
        for s_idx, (sec_title, bullets) in enumerate(DETAILED_HELP_SECTIONS):
            if s_idx > 0:
                entries.append(
                    [
                        "",
                        MultiContentEntryText(
                            pos=(8, 0),
                            size=(inner_w - 24, item_h),
                            font=0,
                            flags=flags,
                            text="",
                        ),
                    ]
                )
            entries.append(
                [
                    sec_title,
                    MultiContentEntryText(
                        pos=(8, 0),
                        size=(inner_w - 24, item_h),
                        font=0,
                        flags=flags,
                        text=sec_title,
                        color=0x00FFCC33,
                        color_sel=0x00FFCC33,
                    ),
                ]
            )
            for b_txt in bullets:
                wrapped = _wrap_help_text(b_txt, max_chars)
                for w_idx, w_line in enumerate(wrapped):
                    disp = ("  * " + w_line) if w_idx == 0 else ("      " + w_line)
                    entries.append(
                        [
                            disp,
                            MultiContentEntryText(
                                pos=(8, 0),
                                size=(inner_w - 24, item_h),
                                font=0,
                                flags=flags,
                                text=disp,
                                color=0x00EEEEEE,
                                color_sel=0x00FFFFFF,
                            ),
                        ]
                    )

        self["list"] = MenuList(
            entries,
            enableWrapAround=False,
            content=eListboxPythonMultiContent,
        )
        self["list"].l.setFont(0, gFont("Regular", font_sz))
        self["list"].l.setItemHeight(item_h)

        self["actions"] = ActionMap(
            ["OkCancelActions", "DirectionActions", "ColorActions", "ChannelSelectBaseActions"],
            {
                "ok": self.keyClose,
                "cancel": self.keyClose,
                "red": self.keyClose,
                "up": self.keyUp,
                "down": self.keyDown,
                "left": self.keyPageUp,
                "right": self.keyPageDown,
                "prevBouquet": self.keyPageUp,
                "nextBouquet": self.keyPageDown,
            },
            -2,
        )

    def keyUp(self):
        try:
            self["list"].up()
        except Exception:
            pass

    def keyDown(self):
        try:
            self["list"].down()
        except Exception:
            pass

    def keyPageUp(self):
        try:
            self["list"].pageUp()
        except Exception:
            pass

    def keyPageDown(self):
        try:
            self["list"].pageDown()
        except Exception:
            pass

    def keyClose(self):
        self.close()




class EpgRefreshChannelScreen(Screen):
    # Vyber jednotlivych stanic ve vybranem buketu pro refresh EPG (max 12 stanic, 2 min na stanici)
    def __init__(self, session, bq_ref, bq_name, channels, working_channels):
        Screen.__init__(self, session)
        self.setTitle('Senderauswahl - EPG Refresh')
        self.bq_ref = str(bq_ref or "")
        self.bq_name = str(bq_name or "")
        self.channels = list(channels or [])
        self.working_channels = [dict(x) for x in (working_channels or [])]

        desktop_w = 1920
        desktop_h = 1080
        try:
            sz = getDesktop(0).size()
            desktop_w = sz.width()
            desktop_h = sz.height()
        except Exception:
            pass

        is_fhd = desktop_w >= 1920
        if is_fhd:
            win_w, win_h = 1360, 780
            pad_x = 26
            title_y, title_h, title_font = 16, 46, 32
            list_y, font_sz, item_h = 74, 32, 48
            rows_h = (630 // item_h) * item_h
            hint_y, hint_h, hint_font = win_h - 52, 36, 23
            col1_x, col1_w = 10, 72
            col2_x, col2_w = 88, win_w - (2 * pad_x) - 96
        else:
            win_w, win_h = 940, 540
            pad_x = 16
            title_y, title_h, title_font = 10, 34, 22
            list_y, font_sz, item_h = 52, 22, 34
            rows_h = (430 // item_h) * item_h
            hint_y, hint_h, hint_font = win_h - 40, 28, 16
            col1_x, col1_w = 8, 52
            col2_x, col2_w = 64, win_w - (2 * pad_x) - 70

        pos_x = max(0, (desktop_w - win_w) // 2)
        pos_y = max(0, (desktop_h - win_h) // 2)
        list_w = win_w - (2 * pad_x)
        self._col1_x = col1_x
        self._col1_w = col1_w
        self._col2_x = col2_x
        self._col2_w = col2_w
        self._item_h = item_h

        self.skin = (
            '<screen name="EpgRefreshChannelScreen" position="%d,%d" size="%d,%d" title="%s">'
            '<widget source="title_text" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00ffcc33" valign="center" noWrap="1" />'
            '<widget name="list" position="%d,%d" size="%d,%d" font="Regular;%d" itemHeight="%d" scrollbarMode="showOnDemand" enableWrapAround="1" />'
            '<widget source="hint_text" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00aaaaaa" valign="center" noWrap="1" />'
            "</screen>"
        ) % (
            pos_x, pos_y, win_w, win_h, 'Senderauswahl - EPG Refresh',
            pad_x, title_y, list_w, title_h, title_font,
            pad_x, list_y, list_w, rows_h, font_sz, item_h,
            pad_x, hint_y, list_w, hint_h, hint_font,
        )

        self["title_text"] = StaticText("")
        self["hint_text"] = StaticText('OK = an-/abwählen  |  GRÜN = speichern  |  BLAU = Bouquet leeren  |  EXIT = Bouquets')
        self._entries = self._build_all_entries()
        self["list"] = MenuList(
            self._entries,
            enableWrapAround=True,
            content=eListboxPythonMultiContent,
        )
        self["list"].l.setFont(0, gFont("Regular", font_sz))
        self["list"].l.setItemHeight(item_h)
        self._update_title()

        self["actions"] = ActionMap(
            ["OkCancelActions", "ColorActions", "DirectionActions", "ChannelSelectBaseActions"],
            {
                "ok": self.keyToggle,
                "green": self.keySaveClose,
                "blue": self.keyClearBouquet,
                "red": self.keyBack,
                "cancel": self.keyBack,
                "up": self.keyUp,
                "down": self.keyDown,
                "left": self.keyPageUp,
                "right": self.keyPageDown,
                "prevBouquet": self.keyPageUp,
                "nextBouquet": self.keyPageDown,
            },
            -2,
        )

    def _selected_norms(self):
        return set(_normalize_sref(ch.get("sref") or "") for ch in self.working_channels if ch.get("sref"))

    def _update_title(self):
        cnt = len(self.working_channels)
        mins = (cnt * AUTO_EPG_REFRESH_DWELL_SEC) // 60
        try:
            self["title_text"].setText(
                '%s  -  gewählt %d/%d (%d Min.)' % (self.bq_name, cnt, AUTO_EPG_REFRESH_MAX_CHANNELS, mins)
            )
        except Exception:
            pass

    def _make_entry(self, sref_s, sname_s, is_sel):
        flags = RT_HALIGN_LEFT | RT_VALIGN_CENTER
        mark = "[X]" if is_sel else "[ ]"
        col = 0x0055FF55 if is_sel else 0x00EEEEEE
        col_sel = 0x0077FF77 if is_sel else 0x00FFFFFF
        return [
            (sref_s, sname_s),
            MultiContentEntryText(
                pos=(self._col1_x, 0),
                size=(self._col1_w, self._item_h),
                font=0,
                flags=flags,
                text=mark,
                color=col,
                color_sel=col_sel,
            ),
            MultiContentEntryText(
                pos=(self._col2_x, 0),
                size=(self._col2_w, self._item_h),
                font=0,
                flags=flags,
                text=str(sname_s or sref_s),
                color=col,
                color_sel=col_sel,
            ),
        ]

    def _build_all_entries(self):
        sel_norms = self._selected_norms()
        return [
            self._make_entry(sref_s, sname_s, _normalize_sref(sref_s) in sel_norms)
            for sref_s, sname_s in self.channels
        ]

    def _invalidate_row(self, row_idx):
        # Rychla prekresba jedineho radku bez resetu scrollu seznamu
        try:
            lst = self["list"]
            if hasattr(lst, "l") and lst.l is not None:
                if hasattr(lst.l, "invalidateEntry"):
                    lst.l.invalidateEntry(int(row_idx))
                else:
                    lst.l.invalidate()
            if hasattr(lst, "instance") and lst.instance is not None:
                lst.instance.invalidate()
        except Exception:
            pass

    def keyUp(self):
        try:
            self["list"].up()
        except Exception:
            pass

    def keyDown(self):
        try:
            self["list"].down()
        except Exception:
            pass

    def keyPageUp(self):
        try:
            self["list"].pageUp()
        except Exception:
            pass

    def keyPageDown(self):
        try:
            self["list"].pageDown()
        except Exception:
            pass

    def keyToggle(self):
        try:
            cur_idx = self["list"].getSelectedIndex()
        except Exception:
            cur_idx = -1
        if cur_idx is None or cur_idx < 0 or cur_idx >= len(self.channels):
            return
        sref_s, sname_s = self.channels[cur_idx]
        norm = _normalize_sref(sref_s)
        if not norm:
            return
        for idx, item in enumerate(self.working_channels):
            if _normalize_sref(item.get("sref") or "") == norm:
                del self.working_channels[idx]
                self._entries[cur_idx] = self._make_entry(sref_s, sname_s, False)
                self._update_title()
                self._invalidate_row(cur_idx)
                return
        if len(self.working_channels) >= AUTO_EPG_REFRESH_MAX_CHANNELS:
            self.session.open(
                MessageBox,
                'Maximal 12 Sender können ausgewählt werden!',
                MessageBox.TYPE_INFO,
                timeout=3,
            )
            return
        self.working_channels.append(
            {
                "sref": str(sref_s),
                "name": str(sname_s or sref_s),
                "bq_ref": str(self.bq_ref),
                "bq_name": str(self.bq_name),
            }
        )
        self._entries[cur_idx] = self._make_entry(sref_s, sname_s, True)
        self._update_title()
        self._invalidate_row(cur_idx)

    def keyClearBouquet(self):
        bq_norms = set(_normalize_sref(sref_s) for sref_s, _nm in self.channels)
        self.working_channels = [
            ch for ch in self.working_channels
            if _normalize_sref(ch.get("sref") or "") not in bq_norms
        ]
        for idx, (sref_s, sname_s) in enumerate(self.channels):
            self._entries[idx] = self._make_entry(sref_s, sname_s, False)
        self._update_title()
        try:
            lst = self["list"]
            if hasattr(lst, "l") and lst.l is not None:
                lst.l.invalidate()
            if hasattr(lst, "instance") and lst.instance is not None:
                lst.instance.invalidate()
        except Exception:
            pass

    def keySaveClose(self):
        self.close(("SAVE_AND_CLOSE", self.working_channels))

    def keyBack(self):
        self.close(("BACK", self.working_channels))


class EpgRefreshBouquetScreen(Screen):
    # Vyber buketu pro spolecny seznam stanic refresh EPG (vsechny bukety vychozi nezatrzene)
    def __init__(self, session):
        Screen.__init__(self, session)
        self.setTitle('Bouquet-Auswahl - EPG Refresh')
        self.bouquets = _list_local_tv_bouquets()
        self.initial_channels = _load_epg_refresh_channels()
        self.working_channels = [dict(x) for x in self.initial_channels]

        desktop_w = 1920
        desktop_h = 1080
        try:
            sz = getDesktop(0).size()
            desktop_w = sz.width()
            desktop_h = sz.height()
        except Exception:
            pass

        is_fhd = desktop_w >= 1920
        if is_fhd:
            win_w, win_h = 1360, 740
            pad_x = 26
            title_y, title_h, title_font = 16, 46, 32
            list_y, font_sz, item_h = 74, 34, 52
            rows_h = (580 // item_h) * item_h
            hint_y, hint_h, hint_font = win_h - 52, 36, 23
            col1_x, col1_w = 10, 74
            col2_x, col2_w = 90, win_w - (2 * pad_x) - 240
            col3_x, col3_w = win_w - (2 * pad_x) - 145, 135
        else:
            win_w, win_h = 940, 520
            pad_x = 16
            title_y, title_h, title_font = 10, 34, 22
            list_y, font_sz, item_h = 52, 24, 36
            rows_h = (400 // item_h) * item_h
            hint_y, hint_h, hint_font = win_h - 40, 28, 16
            col1_x, col1_w = 8, 54
            col2_x, col2_w = 66, win_w - (2 * pad_x) - 172
            col3_x, col3_w = win_w - (2 * pad_x) - 102, 94

        pos_x = max(0, (desktop_w - win_w) // 2)
        pos_y = max(0, (desktop_h - win_h) // 2)
        list_w = win_w - (2 * pad_x)
        self._col1_x, self._col1_w = col1_x, col1_w
        self._col2_x, self._col2_w = col2_x, col2_w
        self._col3_x, self._col3_w = col3_x, col3_w
        self._item_h = item_h

        self.skin = (
            '<screen name="EpgRefreshBouquetScreen" position="%d,%d" size="%d,%d" title="%s">'
            '<widget source="title_text" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00ffcc33" valign="center" noWrap="1" />'
            '<widget name="list" position="%d,%d" size="%d,%d" font="Regular;%d" itemHeight="%d" scrollbarMode="showOnDemand" enableWrapAround="1" />'
            '<widget source="hint_text" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00aaaaaa" valign="center" noWrap="1" />'
            "</screen>"
        ) % (
            pos_x, pos_y, win_w, win_h, 'Bouquet-Auswahl - EPG Refresh',
            pad_x, title_y, list_w, title_h, title_font,
            pad_x, list_y, list_w, rows_h, font_sz, item_h,
            pad_x, hint_y, list_w, hint_h, hint_font,
        )

        self["title_text"] = StaticText("")
        self["hint_text"] = StaticText('OK = Bouquet öffnen  |  GRÜN = speichern  |  BLAU = alle abwählen  |  EXIT = zurück')
        self._entries = self._build_all_entries()
        self["list"] = MenuList(
            self._entries,
            enableWrapAround=True,
            content=eListboxPythonMultiContent,
        )
        self["list"].l.setFont(0, gFont("Regular", font_sz))
        self["list"].l.setItemHeight(item_h)
        self._update_title()

        self["actions"] = ActionMap(
            ["OkCancelActions", "ColorActions", "DirectionActions"],
            {
                "ok": self.keyOpenBouquet,
                "green": self.keySave,
                "blue": self.keyClearAll,
                "red": self.keyCancel,
                "cancel": self.keyCancel,
                "up": self.keyUp,
                "down": self.keyDown,
                "left": self.keyPageUp,
                "right": self.keyPageDown,
            },
            -2,
        )

    def _count_for_bouquet(self, bq_ref):
        # Rychle spocita vybrane stanice prirazene k tomuto buketu (bez skenovani vsech buketu)
        cnt = 0
        for ch in self.working_channels:
            if str(ch.get("bq_ref") or "") == bq_ref:
                cnt += 1
        return cnt

    def _update_title(self):
        total = len(self.working_channels)
        mins = (total * AUTO_EPG_REFRESH_DWELL_SEC) // 60
        try:
            self["title_text"].setText(
                'Bouquet für EPG-Refresh wählen  (%d/%d Sender = %d Min.)' % (total, AUTO_EPG_REFRESH_MAX_CHANNELS, mins)
            )
        except Exception:
            pass

    def _make_entry(self, bq_ref, bq_name):
        flags_l = RT_HALIGN_LEFT | RT_VALIGN_CENTER
        flags_r = RT_HALIGN_RIGHT | RT_VALIGN_CENTER
        b_cnt = self._count_for_bouquet(bq_ref)
        has_sel = b_cnt > 0
        mark = "[X]" if has_sel else "[ ]"
        col = 0x0055FF55 if has_sel else 0x00EEEEEE
        col_sel = 0x0077FF77 if has_sel else 0x00FFFFFF
        cnt_txt = ("(%d)" % b_cnt) if has_sel else ""
        return [
            (bq_ref, bq_name),
            MultiContentEntryText(
                pos=(self._col1_x, 0),
                size=(self._col1_w, self._item_h),
                font=0,
                flags=flags_l,
                text=mark,
                color=col,
                color_sel=col_sel,
            ),
            MultiContentEntryText(
                pos=(self._col2_x, 0),
                size=(self._col2_w, self._item_h),
                font=0,
                flags=flags_l,
                text=str(bq_name),
                color=col,
                color_sel=col_sel,
            ),
            MultiContentEntryText(
                pos=(self._col3_x, 0),
                size=(self._col3_w, self._item_h),
                font=0,
                flags=flags_r,
                text=cnt_txt,
                color=col,
                color_sel=col_sel,
            ),
        ]

    def _build_all_entries(self):
        return [self._make_entry(bq_ref, bq_name) for bq_ref, bq_name in self.bouquets]

    def _refresh_entries_inplace(self):
        for idx, (bq_ref, bq_name) in enumerate(self.bouquets):
            self._entries[idx] = self._make_entry(bq_ref, bq_name)
        self._update_title()
        try:
            lst = self["list"]
            if hasattr(lst, "l") and lst.l is not None:
                lst.l.invalidate()
            if hasattr(lst, "instance") and lst.instance is not None:
                lst.instance.invalidate()
        except Exception:
            pass

    def keyUp(self):
        try:
            self["list"].up()
        except Exception:
            pass

    def keyDown(self):
        try:
            self["list"].down()
        except Exception:
            pass

    def keyPageUp(self):
        try:
            self["list"].pageUp()
        except Exception:
            pass

    def keyPageDown(self):
        try:
            self["list"].pageDown()
        except Exception:
            pass

    def keyOpenBouquet(self):
        cur = self["list"].getCurrent()
        if not cur or not isinstance(cur[0], tuple):
            return
        bq_ref, bq_name = cur[0]
        channels = _list_bouquet_tv_channels(bq_ref)
        if not channels:
            self.session.open(
                MessageBox,
                'Das gewählte Bouquet enthält keine TV-Sender.',
                MessageBox.TYPE_INFO,
                timeout=3,
            )
            return

        def _on_channels_closed(res):
            if not isinstance(res, tuple) or len(res) != 2:
                return
            action, updated = res
            self.working_channels = list(updated or [])
            if action == "SAVE_AND_CLOSE":
                _save_epg_refresh_channels(self.working_channels)
                self.close(True)
            else:
                self._refresh_entries_inplace()

        self.session.openWithCallback(
            _on_channels_closed,
            EpgRefreshChannelScreen,
            bq_ref,
            bq_name,
            channels,
            self.working_channels,
        )

    def keyClearAll(self):
        self.working_channels = []
        self._refresh_entries_inplace()

    def keySave(self):
        _save_epg_refresh_channels(self.working_channels)
        self.close(True)

    def _has_unsaved_changes(self):
        init_keys = [(_normalize_sref(x.get("sref") or ""), str(x.get("bq_ref") or "")) for x in self.initial_channels]
        work_keys = [(_normalize_sref(x.get("sref") or ""), str(x.get("bq_ref") or "")) for x in self.working_channels]
        return init_keys != work_keys

    def keyCancel(self):
        if self._has_unsaved_changes():
            def _on_confirm(ans):
                if ans:
                    _save_epg_refresh_channels(self.working_channels)
                    self.close(True)
                else:
                    self.close(False)

            self.session.openWithCallback(
                _on_confirm,
                MessageBox,
                'Änderungen an der Senderauswahl für EPG-Refresh speichern?',
                MessageBox.TYPE_YESNO,
                default=True,
            )
        else:
            self.close(False)




class EpgRefreshBoxSelectScreen(Screen):
    # Vyber cilovych boxu pro rozeslani nastaveni Auto refresh EPG (nikdy nerozesila Test)
    def __init__(self, session, boxes):
        Screen.__init__(self, session)
        self.setTitle('Auto refresh EPG senden')
        self.boxes = list(boxes or [])
        self.selected_idx = set()

        desktop_w = 1920
        desktop_h = 1080
        try:
            sz = getDesktop(0).size()
            desktop_w = sz.width()
            desktop_h = sz.height()
        except Exception:
            pass

        is_fhd = desktop_w >= 1920
        visible_rows = max(2, min(8, len(self.boxes)))
        if is_fhd:
            win_w = 1240
            pad_x = 26
            title_y, title_h, title_font = 16, 46, 30
            list_y, font_sz, item_h = 76, 34, 54
            rows_h = visible_rows * item_h
            hint_gap, hint_h, hint_font = 18, 38, 23
            col1_x, col1_w = 10, 74
            col2_x, col2_w = 90, win_w - (2 * pad_x) - 100
        else:
            win_w = 880
            pad_x = 16
            title_y, title_h, title_font = 10, 34, 21
            list_y, font_sz, item_h = 54, 24, 38
            rows_h = visible_rows * item_h
            hint_gap, hint_h, hint_font = 12, 28, 16
            col1_x, col1_w = 8, 54
            col2_x, col2_w = 66, win_w - (2 * pad_x) - 74

        hint_y = list_y + rows_h + hint_gap
        win_h = hint_y + hint_h + (18 if is_fhd else 12)
        pos_x = max(0, (desktop_w - win_w) // 2)
        pos_y = max(0, (desktop_h - win_h) // 2)
        list_w = win_w - (2 * pad_x)
        self._col1_x, self._col1_w = col1_x, col1_w
        self._col2_x, self._col2_w = col2_x, col2_w
        self._item_h = item_h

        self.skin = (
            '<screen name="EpgRefreshBoxSelectScreen" position="%d,%d" size="%d,%d" title="%s">'
            '<widget source="title_text" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00ffcc33" valign="center" noWrap="1" />'
            '<widget name="list" position="%d,%d" size="%d,%d" font="Regular;%d" itemHeight="%d" scrollbarMode="showOnDemand" enableWrapAround="1" />'
            '<widget source="hint_text" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00aaaaaa" valign="center" noWrap="1" />'
            "</screen>"
        ) % (
            pos_x, pos_y, win_w, win_h, 'Auto refresh EPG senden',
            pad_x, title_y, list_w, title_h, title_font,
            pad_x, list_y, list_w, rows_h, font_sz, item_h,
            pad_x, hint_y, list_w, hint_h, hint_font,
        )

        self["title_text"] = StaticText('Boxen für das Senden von Auto refresh EPG auswählen (wird auf Ja gestellt):')
        self["hint_text"] = StaticText('OK = Box an-/abwählen  |  GRÜN = senden  |  BLAU = alle  |  EXIT = zurück')
        self._entries = [self._make_entry(i, b, False) for i, b in enumerate(self.boxes)]
        self["list"] = MenuList(
            self._entries,
            enableWrapAround=True,
            content=eListboxPythonMultiContent,
        )
        self["list"].l.setFont(0, gFont("Regular", font_sz))
        self["list"].l.setItemHeight(item_h)

        self["actions"] = ActionMap(
            ["OkCancelActions", "ColorActions", "DirectionActions"],
            {
                "ok": self.keyToggle,
                "green": self.keySend,
                "blue": self.keyToggleAll,
                "red": self.keyCancel,
                "cancel": self.keyCancel,
                "up": self.keyUp,
                "down": self.keyDown,
            },
            -2,
        )

    def _make_entry(self, idx, box, is_sel):
        flags = RT_HALIGN_LEFT | RT_VALIGN_CENTER
        mark = "[X]" if is_sel else "[ ]"
        col = 0x0055FF55 if is_sel else 0x00EEEEEE
        col_sel = 0x0077FF77 if is_sel else 0x00FFFFFF
        lbl = "%s  [%s]  (%s)" % (box.get("name", ""), box.get("tag", ""), box.get("ip", ""))
        return [
            idx,
            MultiContentEntryText(
                pos=(self._col1_x, 0),
                size=(self._col1_w, self._item_h),
                font=0,
                flags=flags,
                text=mark,
                color=col,
                color_sel=col_sel,
            ),
            MultiContentEntryText(
                pos=(self._col2_x, 0),
                size=(self._col2_w, self._item_h),
                font=0,
                flags=flags,
                text=lbl,
                color=col,
                color_sel=col_sel,
            ),
        ]

    def _invalidate_row(self, row_idx):
        try:
            lst = self["list"]
            if hasattr(lst, "l") and lst.l is not None:
                if hasattr(lst.l, "invalidateEntry"):
                    lst.l.invalidateEntry(int(row_idx))
                else:
                    lst.l.invalidate()
            if hasattr(lst, "instance") and lst.instance is not None:
                lst.instance.invalidate()
        except Exception:
            pass

    def keyUp(self):
        try:
            self["list"].up()
        except Exception:
            pass

    def keyDown(self):
        try:
            self["list"].down()
        except Exception:
            pass

    def keyToggle(self):
        try:
            cur_idx = self["list"].getSelectedIndex()
        except Exception:
            cur_idx = -1
        if cur_idx is None or cur_idx < 0 or cur_idx >= len(self.boxes):
            return
        if cur_idx in self.selected_idx:
            self.selected_idx.remove(cur_idx)
            is_sel = False
        else:
            self.selected_idx.add(cur_idx)
            is_sel = True
        self._entries[cur_idx] = self._make_entry(cur_idx, self.boxes[cur_idx], is_sel)
        self._invalidate_row(cur_idx)

    def keyToggleAll(self):
        if len(self.selected_idx) == len(self.boxes):
            self.selected_idx.clear()
            sel_flag = False
        else:
            self.selected_idx = set(range(len(self.boxes)))
            sel_flag = True
        for i, b in enumerate(self.boxes):
            self._entries[i] = self._make_entry(i, b, sel_flag)
        try:
            lst = self["list"]
            if hasattr(lst, "l") and lst.l is not None:
                lst.l.invalidate()
            if hasattr(lst, "instance") and lst.instance is not None:
                lst.instance.invalidate()
        except Exception:
            pass

    def keySend(self):
        chosen = [self.boxes[i] for i in sorted(self.selected_idx) if 0 <= i < len(self.boxes)]
        if not chosen:
            self.session.open(
                MessageBox,
                'Bitte zuerst mindestens eine Box auswählen (OK).',
                MessageBox.TYPE_INFO,
                timeout=3,
            )
            return
        self.close(chosen)

    def keyCancel(self):
        self.close(None)


class RemoteTimerSetupScreen(ConfigListScreen, Screen):
    def __init__(self, session):
        Screen.__init__(self, session)
        self.skinName = ["Setup"]
        self.setTitle("Entfernte Boxen - Einstellungen")

        self["key_red"] = StaticText("Abbrechen")
        self["key_green"] = StaticText("Speichern")
        self["key_yellow"] = StaticText("Namen senden")
        self["key_blue"] = StaticText("Plugin aktualisieren")
        self["footnote"] = StaticText("OK = Tastatur  |  Grün = Speichern  |  Gelb = Namen senden  |  Blau = Update")
        self["description"] = StaticText("")

        cfg = config.plugins.remotetimerselect
        if not cfg.hdd_folder_picker.value and cfg.hdd_folder_tree.value:
            cfg.hdd_folder_tree.value = False
        global _EPG_SETUP_OPEN
        _EPG_SETUP_OPEN = True
        _cancel_test_epg_refresh_countdown()
        self._spacer_item = ConfigNothing()
        self._epg_info_item = ConfigNothing()
        self._epg_send_item = ConfigNothing()
        self._help_item = ConfigNothing()
        self._uninstall_item = ConfigNothing()
        self._epg_cfg_guard = False
        self._epg_picker_timer = None
        if cfg.auto_epg_refresh.value and not _load_epg_refresh_channels():
            cfg.auto_epg_refresh.value = False
        self._finished_newest_row = (
            getConfigListEntry("  Fertige ab neuestem sortieren?", cfg.finished_rec_newest_first),
            "Fertige und fehlgeschlagene Aufnahmen am Listenende werden von der neuesten zur ältesten nach unten sortiert (Nein = ab ältester).",
        )
        self.list = [
            (
                getConfigListEntry("Plugin deaktivieren", cfg.plugin_disabled),
                "Deaktiviert vorübergehend Eingriffe des Plugins in EPG, REC-Taste und Hauptmenü (geplante Timer bleiben erhalten).",
            ),
            (
                getConfigListEntry("Box-Auswahl auch mit REC-Taste (empfohlen: Ja)", cfg.live_rec_selector),
                "Öffnet beim Drücken von REC im Live-TV die Box-Auswahl (Aus = klassisches OpenATV-Verhalten).",
            ),
            (
                getConfigListEntry("Vor Aufnahme umschalten (Favoriten -> Datenbank)", cfg.zap_before_rec),
                "Schaltet die eingeschaltete Box vor Aufnahmestart auf den Sender um: sucht zuerst in den Favoritenlisten (Bouquets) und greift erst bei Bedarf auf die Gesamtdatenbank (lamedb) zurück.",
            ),
            (
                getConfigListEntry("Auswahl des Aufnahmepfads (HDD)", cfg.hdd_folder_picker),
                "Aktiviert das Durchblättern aller HDD-Ordner im Vor-/Nachlauf-Fenster. Die Hauptbox überwacht Ordneränderungen im Hintergrund (ohne Festplatten-Wakeup) und sendet sie an Partnerboxen.",
            ),
            (
                getConfigListEntry("  Als Ordnerbaum anzeigen", cfg.hdd_folder_tree),
                "Öffnet bei Links/Rechts in der Zeile Aufnahmepfad ein Ordnerbaum-Fenster (OK im Baum startet die Aufnahme sofort).",
            ),
            (
                getConfigListEntry("Fertige REC ans Listenende verschieben?", cfg.finished_rec_at_end),
                "Fertige und fehlgeschlagene Aufnahmen werden in Alle Timer ans Ende der Liste verschoben (unter aktive und wartende Timer).",
            ),
            (
                getConfigListEntry("Auto-Löschen fertiger/fehlgeschlagener (Tage)", cfg.auto_cleanup_days),
                "Nach wie vielen Tagen fertige und fehlgeschlagene Timer automatisch gelöscht werden (0 = aus).",
            ),
            (
                getConfigListEntry('Auto refresh EPG? (ab 04:01)', cfg.auto_epg_refresh),
                'Schaltet jeden Morgen ab 04:01 nacheinander auf die gewählten Sender (max. 12, je 2 Min.) zur EPG-Aktualisierung und kehrt danach zurück. Ohne Ja können keine Sender gewählt werden; erst nach Umstellen auf Ja öffnet sich die Auswahl (Start erst nach Speichern mit Grün).',
            ),
            (
                getConfigListEntry(" ", self._spacer_item),
                "",
            ),
            (
                getConfigListEntry("\\c0055dd55" + "Kennung dieser Box (max. 2 Zeichen)", cfg.local_tag),
                "Kurze Kennung (max. 2 Zeichen) für diese lokale Box (Standard L - jede Box ist für sich lokal).",
            ),
            (
                getConfigListEntry("\\c0055dd55" + "Name dieser Box für andere Boxen", cfg.local_name),
                "Name dieser Box, unter dem die anderen Boxen sie nach dem Senden sehen (nicht Local, z. B. SF8008 oder Wohnzimmer).",
            ),
            (
                getConfigListEntry("\\c0055dd55" + "Kennung dieser Box für andere (nicht L)", cfg.local_remote_tag),
                "Kurze Kennung (max. 2 Zeichen) für andere Boxen (nicht L; leer = automatisch aus dem Namen).",
            ),
            (
                getConfigListEntry(" ", self._spacer_item),
                "",
            ),
        ]

        for idx in range(1, 5):
            b_cfg = getattr(cfg, "box%d" % idx)
            if idx == 4:
                b_col = "\\c00ff9922"
            elif idx % 2 == 1:
                b_col = "\\c00ffffff"
            else:
                b_col = "\\c00ffdd33"
            self.list.append(
                (
                    getConfigListEntry(b_col + "Box %d - Box-Name" % idx, b_cfg.name),
                    "Name der %d. entfernten Box in der Auswahl und in Meldungen (z. B. Wohnzimmer oder SF8008)." % idx,
                )
            )
            self.list.append(
                (
                    getConfigListEntry(b_col + "Box %d - Kennung (Tag)" % idx, b_cfg.tag),
                    "Kurze Kennung im EPG und in den Timern für die %d. Box (z. B. M, V, B%d)." % (idx, idx),
                )
            )
            self.list.append(
                (
                    getConfigListEntry(b_col + "Box %d - IP-Adresse (0.0.0.0 = aus)" % idx, b_cfg.ip),
                    "IP-Adresse der %d. Box im lokalen Netzwerk (Zifferntasten). 0.0.0.0 = nicht verwendet." % idx,
                )
            )
            self.list.append(
                (
                    getConfigListEntry(b_col + "Box %d - OpenWebif HTTP-Port" % idx, b_cfg.port),
                    "HTTP-Port von OpenWebif auf der %d. Box (Standard ist 80)." % idx,
                )
            )
            self.list.append(
                (
                    getConfigListEntry(b_col + "Box %d - OpenWebif Benutzer" % idx, b_cfg.user),
                    "Benutzername für OpenWebif (leer lassen, wenn kein Passwort aktiv ist).",
                )
            )
            self.list.append(
                (
                    getConfigListEntry(b_col + "Box %d - OpenWebif Passwort" % idx, b_cfg.password),
                    "Passwort für OpenWebif auf der %d. Box (leer lassen, wenn nicht erforderlich)." % idx,
                )
            )

        # 3 prazdne radky pod poslednim boxem a bila legenda
        for _ in range(3):
            self.list.append(
                (
                    getConfigListEntry(" ", self._spacer_item),
                    "",
                )
            )
        self.list.append(
            (
                getConfigListEntry("\\c00ffffff" + "* Im Feld Kennung (Tag) eine möglichst kurze", self._spacer_item),
                "",
            )
        )
        self.list.append(
            (
                getConfigListEntry("\\c00ffffff" + "  Zeichenkette verwenden, sie wird im EPG als", self._spacer_item),
                "",
            )
        )
        self.list.append(
            (
                getConfigListEntry("\\c00ffffff" + "  Timer-Info vor dem Sendungsnamen angezeigt.", self._spacer_item),
                "",
            )
        )
        self.list.append(
            (
                getConfigListEntry("\\c00ffffff" + "* Mit der roten Taste auf dem normalen TV-Bildschirm", self._spacer_item),
                "",
            )
        )
        self.list.append(
            (
                getConfigListEntry("\\c00ffffff" + "  kann ein Stream von einer entfernten Box gewählt werden.", self._spacer_item),
                "",
            )
        )
        self.list.append(
            (
                getConfigListEntry("\\c00ffffff" + "* Mit der gelben Taste können die Namen per", self._spacer_item),
                "",
            )
        )
        self.list.append(
            (
                getConfigListEntry("\\c00ffffff" + "  Knopfdruck an alle Boxen gesendet werden (kein", self._spacer_item),
                "",
            )
        )
        self.list.append(
            (
                getConfigListEntry("\\c00ffffff" + "  Ausfüllen auf allen Boxen nötig). Zuerst das", self._spacer_item),
                "",
            )
        )
        self.list.append(
            (
                getConfigListEntry("\\c00ffffff" + "  Plugin auf allen Boxen installieren, dann hier", self._spacer_item),
                "",
            )
        )
        self.list.append(
            (
                getConfigListEntry("\\c00ffffff" + "  ausfüllen und senden.", self._spacer_item),
                "",
            )
        )
        self.list.append(
            (
                getConfigListEntry("\\c00ffffff" + "* Kennung dieser Box (Standard L - Local):", self._spacer_item),
                "",
            )
        )
        self.list.append(
            (
                getConfigListEntry("\\c00ffffff" + "  Wie sich diese Box auf dem eigenen Bildschirm", self._spacer_item),
                "",
            )
        )
        self.list.append(
            (
                getConfigListEntry("\\c00ffffff" + "  anzeigt. Kennung für andere Boxen: Wie andere", self._spacer_item),
                "",
            )
        )
        self.list.append(
            (
                getConfigListEntry("\\c00ffffff" + "  Boxen diese Box sehen und speichern.", self._spacer_item),
                "",
            )
        )

        self.list.append(
            (
                getConfigListEntry("\\c00ffffff" + "* Doppelpfeil rechts in der Liste fertiger Aufnahmen -", self._spacer_item),
                "",
            )
        )
        self.list.append(
            (
                getConfigListEntry("\\c00ffffff" + "  Aufnahme in einen anderen Ordner verschieben.", self._spacer_item),
                "",
            )
        )

        # 1 prazdny radek pod legendou a zeleny odkaz na Podrobnou napovedu
        self.list.append(
            (
                getConfigListEntry(" ", self._spacer_item),
                "",
            )
        )
        self.list.append(
            (
                getConfigListEntry("\\c0055dd55" + "Ausführliche Hilfe", self._help_item),
                "Drücken Sie OK, um die ausführliche Hilfe zu allen Bildschirmen und Tasten zu öffnen.",
            )
        )

        # 1 prazdny radek pod Napovedou, polozka Test refresh EPG za 1 min, pak 2 prazdne radky a Uninstall
        self.list.append(
            (
                getConfigListEntry(" ", self._spacer_item),
                "",
            )
        )
        self.list.append(
            (
                getConfigListEntry("\\c00ffcc33" + 'Test refresh EPG in 1 Min', cfg.test_epg_refresh),
                self._format_test_epg_help(),
            )
        )
        self.list.append(
            (
                getConfigListEntry("\\c0088ccff" + 'Auto refresh EPG senden (OK = Boxen wählen)', self._epg_send_item),
                'Sendet die Auto-refresh-EPG-Einstellungen dieser Box an gewählte Boxen inkl. Aktivierung auf Ja (gleicher Bouquet-Name erforderlich; nicht für Test). OK = Boxen wählen.',
            )
        )
        for _ in range(2):
            self.list.append(
                (
                    getConfigListEntry(" ", self._spacer_item),
                    "",
                )
            )
        self.list.append(
            (
                getConfigListEntry("\\c00ff5555" + "Uninstall plugin", self._uninstall_item),
                "Drücken Sie OK, um dieses Plugin von der Box zu deinstallieren und Enigma2 neu zu starten.",
            )
        )

        if cfg.finished_rec_at_end.value:
            for _fi, _fitem in enumerate(self.list):
                if _fitem[0][1] is cfg.finished_rec_at_end:
                    self.list.insert(_fi + 1, self._finished_newest_row)
                    break
        if cfg.auto_epg_refresh.value:
            for _ei, _eitem in enumerate(self.list):
                if _eitem[0][1] is cfg.auto_epg_refresh:
                    self.list.insert(
                        _ei + 1,
                        (
                            getConfigListEntry(self._format_epg_info_label(), self._epg_info_item),
                            'Gemeinsame Senderliste für den nächtlichen Auto refresh EPG und für Test refresh EPG in 1 Min. Mit OK öffnen Sie die Bouquet- und Senderauswahl.',
                        ),
                    )
                    break
        self.cfg_entries = [item[0] for item in self.list]
        self.help_texts = [item[1] for item in self.list]

        ConfigListScreen.__init__(self, self.cfg_entries, session=session)

        self["actions"] = ActionMap(
            ["SetupActions", "ColorActions"],
            {
                "save": self.keySave,
                "green": self.keySave,
                "cancel": self.keyCancel,
                "red": self.keyCancel,
                "yellow": self.keyYellow,
                "blue": self.keyBlue,
                "ok": self.keyOk,
            },
            -2,
        )

        self._cfg_ref = cfg
        self._sync_boxes_busy = False
        self._sync_boxes_timers = []
        try:
            cfg.hdd_folder_picker.addNotifier(self._on_hdd_picker_changed, initial_call=False)
            cfg.hdd_folder_tree.addNotifier(self._on_hdd_tree_changed, initial_call=False)
            cfg.finished_rec_at_end.addNotifier(self._on_finished_at_end_changed, initial_call=False)
            cfg.auto_epg_refresh.addNotifier(self._on_auto_epg_changed, initial_call=False)
            cfg.test_epg_refresh.addNotifier(self._on_test_epg_changed, initial_call=False)
        except Exception:
            pass
        self.onClose.append(self._detach_cfg_notifiers)
        self.onClose.append(self._on_epg_setup_closed)
        self.onClose.append(self._stop_sync_boxes_timers)
        try:
            self["config"].onSelectionChanged.append(self._update_help)
        except Exception:
            pass
        self.onLayoutFinish.append(self._update_help)

    def _detach_cfg_notifiers(self):
        try:
            self._cfg_ref.hdd_folder_picker.removeNotifier(self._on_hdd_picker_changed)
        except Exception:
            pass
        try:
            self._cfg_ref.hdd_folder_tree.removeNotifier(self._on_hdd_tree_changed)
        except Exception:
            pass
        try:
            self._cfg_ref.finished_rec_at_end.removeNotifier(self._on_finished_at_end_changed)
        except Exception:
            pass
        try:
            self._cfg_ref.auto_epg_refresh.removeNotifier(self._on_auto_epg_changed)
        except Exception:
            pass
        try:
            self._cfg_ref.test_epg_refresh.removeNotifier(self._on_test_epg_changed)
        except Exception:
            pass

    def _refresh_setup_list(self):
        try:
            cfg_w = self["config"]
            if hasattr(cfg_w, "l") and cfg_w.l is not None:
                cfg_w.l.invalidate()
            if hasattr(cfg_w, "instance") and cfg_w.instance is not None:
                cfg_w.instance.invalidate()
        except Exception:
            pass

    def _on_hdd_picker_changed(self, _elem=None):
        try:
            if not self._cfg_ref.hdd_folder_picker.value and self._cfg_ref.hdd_folder_tree.value:
                self._cfg_ref.hdd_folder_tree.value = False
                self._refresh_setup_list()
        except Exception:
            pass

    def _on_hdd_tree_changed(self, _elem=None):
        try:
            if self._cfg_ref.hdd_folder_tree.value and not self._cfg_ref.hdd_folder_picker.value:
                self._cfg_ref.hdd_folder_tree.value = False
                self._refresh_setup_list()
        except Exception:
            pass

    def _sync_finished_newest_row(self, refresh_ui=True):
        # Dynamicky prida nebo skryje podradek razeni hotovych REC podle volby Presunout hotove REC na konec
        parent_idx = None
        sub_idx = None
        for idx, item in enumerate(self.list):
            if item[0][1] is self._cfg_ref.finished_rec_at_end:
                parent_idx = idx
            elif item[0][1] is self._cfg_ref.finished_rec_newest_first:
                sub_idx = idx
        if parent_idx is None:
            return
        want_show = bool(self._cfg_ref.finished_rec_at_end.value)
        changed = False
        if want_show and sub_idx is None:
            self.list.insert(parent_idx + 1, self._finished_newest_row)
            changed = True
        elif (not want_show) and sub_idx is not None:
            del self.list[sub_idx]
            changed = True
        if not changed:
            return
        self.cfg_entries = [item[0] for item in self.list]
        self.help_texts = [item[1] for item in self.list]
        if not refresh_ui:
            return
        try:
            cfg_w = self["config"]
            cur_idx = cfg_w.getCurrentIndex()
            if hasattr(cfg_w, "setList"):
                cfg_w.setList(self.cfg_entries)
            else:
                cfg_w.list = self.cfg_entries
                if hasattr(cfg_w, "l") and cfg_w.l is not None:
                    cfg_w.l.setList(self.cfg_entries)
            if cur_idx is not None and len(self.cfg_entries) > 0:
                safe_idx = max(0, min(int(cur_idx), len(self.cfg_entries) - 1))
                if hasattr(cfg_w, "setCurrentIndex"):
                    cfg_w.setCurrentIndex(safe_idx)
                elif hasattr(cfg_w, "instance") and cfg_w.instance is not None:
                    cfg_w.instance.moveSelectionTo(safe_idx)
        except Exception:
            pass
        self._refresh_setup_list()
        self._update_help()

    def _on_finished_at_end_changed(self, _elem=None):
        try:
            self._sync_finished_newest_row(refresh_ui=True)
        except Exception:
            pass

    def _stop_epg_picker_timer(self):
        if self._epg_picker_timer is not None:
            try:
                self._epg_picker_timer.stop()
            except Exception:
                pass
            self._epg_picker_timer = None

    def _on_epg_setup_closed(self):
        global _EPG_SETUP_OPEN
        self._stop_epg_picker_timer()
        _EPG_SETUP_OPEN = False

    def _format_epg_info_label(self):
        cnt = len(_load_epg_refresh_channels())
        if cnt <= 0:
            return "\\c00aaaaaa" + '  Gewählte Sender für Refresh: 0/12 (OK = auswählen)'
        mins = (cnt * AUTO_EPG_REFRESH_DWELL_SEC) // 60
        return "\\c0077dd77" + ('  Gewählte Sender für Refresh: %d/%d (%d Min., OK = bearbeiten)' % (cnt, AUTO_EPG_REFRESH_MAX_CHANNELS, mins))

    def _format_test_epg_help(self):
        cnt = len(_load_epg_refresh_channels())
        mins = (cnt * AUTO_EPG_REFRESH_DWELL_SEC) // 60
        return 'Ohne Ja können keine Sender gewählt werden. Nach Umstellen auf Ja und Speichern (Grün) startet in 1 Min. der Test-Refresh (%d/%d = %d Min., 2 Min./Sender). Springt danach automatisch auf Nein zurück.' % (cnt, AUTO_EPG_REFRESH_MAX_CHANNELS, mins)

    def _update_epg_refresh_rows(self):
        # Dynamicky prida/skryje podradek poctu stanic (jen pri Auto refresh = Ano) a obnovi popis testu
        info_lbl = self._format_epg_info_label()
        test_help = self._format_test_epg_help()
        want_info_row = bool(self._cfg_ref.auto_epg_refresh.value)

        parent_idx = None
        info_idx = None
        changed = False
        for idx, item in enumerate(self.list):
            if item[0][1] is self._cfg_ref.auto_epg_refresh:
                parent_idx = idx
            elif item[0][1] is self._epg_info_item:
                info_idx = idx

        if parent_idx is not None:
            info_entry = (
                getConfigListEntry(info_lbl, self._epg_info_item),
                'Gemeinsame Senderliste für den nächtlichen Auto refresh EPG und für Test refresh EPG in 1 Min. Mit OK öffnen Sie die Bouquet- und Senderauswahl.',
            )
            if want_info_row:
                if info_idx is None:
                    self.list.insert(parent_idx + 1, info_entry)
                    changed = True
                else:
                    self.list[info_idx] = info_entry
                    changed = True
            elif info_idx is not None:
                del self.list[info_idx]
                changed = True

        for idx, item in enumerate(self.list):
            if item[0][1] is self._cfg_ref.test_epg_refresh:
                self.list[idx] = (item[0], test_help)
                changed = True

        if not changed:
            self._refresh_setup_list()
            return
        self.cfg_entries = [item[0] for item in self.list]
        self.help_texts = [item[1] for item in self.list]
        try:
            cfg_w = self["config"]
            cur_idx = cfg_w.getCurrentIndex()
            if hasattr(cfg_w, "setList"):
                cfg_w.setList(self.cfg_entries)
            else:
                cfg_w.list = self.cfg_entries
                if hasattr(cfg_w, "l") and cfg_w.l is not None:
                    cfg_w.l.setList(self.cfg_entries)
            if cur_idx is not None and len(self.cfg_entries) > 0:
                safe_idx = max(0, min(int(cur_idx), len(self.cfg_entries) - 1))
                if hasattr(cfg_w, "setCurrentIndex"):
                    cfg_w.setCurrentIndex(safe_idx)
                elif hasattr(cfg_w, "instance") and cfg_w.instance is not None:
                    cfg_w.instance.moveSelectionTo(safe_idx)
        except Exception:
            pass
        self._refresh_setup_list()
        self._update_help()

    def _set_epg_cfg_value_silently(self, cfg_elem, val):
        self._epg_cfg_guard = True
        try:
            cfg_elem.value = bool(val)
        finally:
            self._epg_cfg_guard = False

    def _open_epg_refresh_picker(self, mode):
        # Otevre spolecny vyber buketu a stanic jen kdyz je prislusna volba nastavena na Ano
        if mode == "auto" and not self._cfg_ref.auto_epg_refresh.value:
            return
        if mode == "test" and not self._cfg_ref.test_epg_refresh.value:
            return
        if mode == "info" and not (self._cfg_ref.auto_epg_refresh.value or self._cfg_ref.test_epg_refresh.value):
            return

        bouquets = _list_local_tv_bouquets()
        if not bouquets:
            if mode == "auto":
                self._set_epg_cfg_value_silently(self._cfg_ref.auto_epg_refresh, False)
            elif mode == "test":
                self._set_epg_cfg_value_silently(self._cfg_ref.test_epg_refresh, False)
            self._update_epg_refresh_rows()
            self.session.open(
                MessageBox,
                'Keine TV-Bouquets oder Sender gefunden.',
                MessageBox.TYPE_INFO,
                timeout=4,
            )
            return

        def _on_picker_closed(saved):
            sel_channels = _load_epg_refresh_channels()
            if not sel_channels:
                # Pokud nezustala zadna vybrana stanice, vypneme oba prepinace
                self._set_epg_cfg_value_silently(self._cfg_ref.auto_epg_refresh, False)
                self._set_epg_cfg_value_silently(self._cfg_ref.test_epg_refresh, False)
                self._update_epg_refresh_rows()
                if mode in ("auto", "test") or saved:
                    self.session.open(
                        MessageBox,
                        'Kein Sender für EPG-Refresh ausgewählt.',
                        MessageBox.TYPE_INFO,
                        timeout=4,
                    )
                return

            if mode == "auto":
                self._set_epg_cfg_value_silently(self._cfg_ref.auto_epg_refresh, True)
                self._update_epg_refresh_rows()
            elif mode == "test":
                # Kontrola beziciho nahravani a naplanovanych casovacu v celem testovacim okne
                now_i = int(time.time())
                total_dur = len(sel_channels) * AUTO_EPG_REFRESH_DWELL_SEC
                win_end = now_i + AUTO_EPG_REFRESH_TEST_DELAY_SEC + total_dur + 60
                if _has_local_timer_in_window(now_i, win_end):
                    self._set_epg_cfg_value_silently(self._cfg_ref.test_epg_refresh, False)
                    self._update_epg_refresh_rows()
                    self.session.open(
                        MessageBox,
                        'EPG kann nicht aktualisiert werden - eine Aufnahme ist geplant!!!',
                        MessageBox.TYPE_WARNING,
                        timeout=6,
                    )
                    return
                self._set_epg_cfg_value_silently(self._cfg_ref.test_epg_refresh, True)
                self._update_epg_refresh_rows()
            else:
                self._update_epg_refresh_rows()

        self.session.openWithCallback(_on_picker_closed, EpgRefreshBouquetScreen)

    def _schedule_epg_picker(self, mode):
        # Odlozi otevreni o 50 ms, aby ConfigList dokoncil prekresleni zmeny hodnoty
        self._stop_epg_picker_timer()
        try:
            tm = eTimer()
            tm.callback.append(lambda m=mode: self._open_epg_refresh_picker(m))
            tm.start(50, True)
            self._epg_picker_timer = tm
        except Exception:
            self._open_epg_refresh_picker(mode)

    def _on_auto_epg_changed(self, _elem=None):
        if self._epg_cfg_guard:
            return
        try:
            self._update_epg_refresh_rows()
            if self._cfg_ref.auto_epg_refresh.value:
                self._schedule_epg_picker("auto")
        except Exception:
            pass

    def _on_test_epg_changed(self, _elem=None):
        if self._epg_cfg_guard:
            return
        try:
            if self._cfg_ref.test_epg_refresh.value:
                self._schedule_epg_picker("test")
            else:
                self._refresh_setup_list()
        except Exception:
            pass

    def _open_epg_refresh_box_broadcast(self):
        if self._sync_boxes_busy:
            return
        sel_channels = _resolve_epg_refresh_channels_with_bq_names()
        if not sel_channels:
            self.session.open(
                MessageBox,
                'Kein Sender für EPG-Refresh ausgewählt.',
                MessageBox.TYPE_INFO,
                timeout=4,
            )
            return
        boxes = get_active_boxes()
        if not boxes:
            self.session.open(
                MessageBox,
                'Bitte zuerst mindestens eine entfernte Box (IP-Adresse) eintragen!',
                MessageBox.TYPE_INFO,
                timeout=4,
            )
            return

        def _on_boxes_chosen(chosen_boxes):
            if not chosen_boxes:
                return
            self._run_broadcast_epg_refresh(chosen_boxes, sel_channels)

        self.session.openWithCallback(_on_boxes_chosen, EpgRefreshBoxSelectScreen, boxes)

    def _run_broadcast_epg_refresh(self, targets, channels):
        self._sync_boxes_busy = True
        state = {"done": False, "ok_list": [], "no_bq_list": [], "fail_list": []}
        res_lock = threading.Lock()

        def _show_summary(_res=None):
            self._sync_boxes_busy = False
            ok_l = state["ok_list"]
            no_bq_l = state["no_bq_list"]
            fail_l = state["fail_list"]

            if no_bq_l and not ok_l and not fail_l:
                if len(no_bq_l) == 1:
                    msg = 'ACHTUNG! Auf der entfernten Box existiert keine Liste mit dem hier für EPG-Refresh gewählten Namen!!! Nicht gesendet!!!'
                else:
                    msg = 'ACHTUNG! Auf der entfernten Box existiert keine Liste mit dem hier für EPG-Refresh gewählten Namen!!! Nicht gesendet!!!' + "\n\n" + "\n".join("  - " + x for x in no_bq_l)
                self.session.open(MessageBox, msg, MessageBox.TYPE_WARNING, timeout=6)
                return

            if no_bq_l:
                lines = ['ACHTUNG! Auf der entfernten Box existiert keine Liste mit dem hier für EPG-Refresh gewählten Namen!!! Nicht gesendet!!!']
                for lbl in no_bq_l:
                    lines.append("  - " + lbl)
                if ok_l:
                    lines.append("")
                    lines.append('Auto refresh EPG (Ja) erfolgreich gesendet an:')
                    for lbl in ok_l:
                        lines.append("  + " + lbl)
                if fail_l:
                    lines.append("")
                    lines.append('Senden fehlgeschlagen für:')
                    for lbl, reason in fail_l:
                        lines.append("  - %s (%s)" % (lbl, reason))
                self.session.open(MessageBox, "\n".join(lines), MessageBox.TYPE_WARNING, timeout=6)
                return

            lines = []
            if ok_l:
                lines.append('Auto refresh EPG (Ja) erfolgreich gesendet an:')
                for lbl in ok_l:
                    lines.append("  + " + lbl)
            if fail_l:
                if lines:
                    lines.append("")
                lines.append('Senden fehlgeschlagen für:')
                for lbl, reason in fail_l:
                    lines.append("  - %s (%s)" % (lbl, reason))
            body = "\n".join(lines)
            if ok_l and not fail_l:
                mtype = MessageBox.TYPE_INFO
            else:
                mtype = MessageBox.TYPE_WARNING if ok_l else MessageBox.TYPE_ERROR
            self.session.open(MessageBox, body, mtype, timeout=6)

        wait_dlg = None
        try:
            wait_dlg = self.session.openWithCallback(
                _show_summary,
                MessageBox,
                'Sende Auto-refresh-EPG-Einstellungen an ausgewählte Boxen...',
                MessageBox.TYPE_INFO,
                enable_input=False,
            )
        except Exception:
            wait_dlg = None

        def _worker():
            def _send_one(tb):
                lbl = "%s [%s] (%s)" % (tb["name"], tb["tag"], tb["ip"])
                try:
                    ok_p, code_p, err_p = _push_epg_refresh_config_to_peer(tb, channels, timeout=5.0)
                    with res_lock:
                        if ok_p:
                            state["ok_list"].append(lbl)
                        elif code_p == "NO_BOUQUET":
                            state["no_bq_list"].append(lbl)
                        else:
                            state["fail_list"].append((lbl, err_p or code_p or "Error"))
                except urllib.error.HTTPError as e:
                    reason = 'ältere Plugin-Version (auf 5.02+ aktualisieren)' if e.code == 404 else ("HTTP %s" % e.code)
                    with res_lock:
                        state["fail_list"].append((lbl, reason))
                except Exception:
                    with res_lock:
                        state["fail_list"].append((lbl, 'nicht erreichbar / Plugin nicht installiert'))

            ths = []
            for tb in targets:
                th = threading.Thread(target=_send_one, args=(tb,), daemon=True)
                th.start()
                ths.append(th)
            for th in ths:
                th.join(timeout=6.0)
            state["done"] = True

        poll_tm = eTimer()
        self._sync_boxes_timers.append(poll_tm)

        def _check_done():
            if not state["done"]:
                return
            try:
                poll_tm.stop()
            except Exception:
                pass
            try:
                self._sync_boxes_timers.remove(poll_tm)
            except Exception:
                pass
            if wait_dlg is not None:
                try:
                    wait_dlg.close()
                    return
                except Exception:
                    pass
            _show_summary()

        poll_tm.callback.append(_check_done)
        poll_tm.start(120, False)
        threading.Thread(target=_worker, daemon=True).start()

    def _update_help(self):
        try:
            idx = self["config"].getCurrentIndex()
            if 0 <= idx < len(self.help_texts):
                self["description"].setText(self.help_texts[idx])
        except Exception:
            pass

    def _handle_special_ok(self):
        try:
            cur = self["config"].getCurrent()
        except Exception:
            cur = None
        if cur and len(cur) >= 2:
            if cur[1] is self._cfg_ref.auto_epg_refresh:
                if self._cfg_ref.auto_epg_refresh.value:
                    self._open_epg_refresh_picker("auto")
                return True
            if cur[1] is self._epg_info_item:
                if self._cfg_ref.auto_epg_refresh.value:
                    self._open_epg_refresh_picker("info")
                return True
            if cur[1] is self._cfg_ref.test_epg_refresh:
                if self._cfg_ref.test_epg_refresh.value:
                    self._open_epg_refresh_picker("test")
                return True
            if cur[1] is self._epg_send_item:
                self._stop_epg_picker_timer()
                try:
                    tm = eTimer()
                    tm.callback.append(self._open_epg_refresh_box_broadcast)
                    tm.start(50, True)
                    self._epg_picker_timer = tm
                except Exception:
                    self._open_epg_refresh_box_broadcast()
                return True
            if cur[1] is self._help_item:
                self.session.open(DetailedHelpScreen)
                return True
            if cur[1] is self._uninstall_item:
                self._confirm_uninstall()
                return True
            if cur[1] is self._spacer_item:
                return True
        return False

    def keyOk(self):
        if self._handle_special_ok():
            return
        if hasattr(ConfigListScreen, "keySelect"):
            ConfigListScreen.keySelect(self)
        elif hasattr(ConfigListScreen, "keyOK"):
            ConfigListScreen.keyOK(self)
        else:
            try:
                from Components.config import KEY_OK
                self["config"].handleKey(KEY_OK)
            except Exception:
                pass

    def keySelect(self):
        self.keyOk()

    def keyOK(self):
        self.keyOk()

    def _confirm_uninstall(self):
        def _on_confirm(answer):
            if answer:
                uninstall_plugin(self.session)

        self.session.openWithCallback(
            _on_confirm,
            MessageBox,
            "Möchten Sie das Plugin wirklich deinstallieren?",
            MessageBox.TYPE_YESNO,
            default=False,
        )

    def _stop_sync_boxes_timers(self):
        for tm in list(self._sync_boxes_timers):
            try:
                tm.stop()
            except Exception:
                pass
        self._sync_boxes_timers = []

    def _save_form_entries_only(self):
        try:
            if not self._cfg_ref.hdd_folder_picker.value:
                self._cfg_ref.hdd_folder_tree.value = False
        except Exception:
            pass
        for entry in self.cfg_entries:
            try:
                entry[1].save()
            except Exception:
                pass
        try:
            self._cfg_ref.finished_rec_newest_first.save()
        except Exception:
            pass
        try:
            config.plugins.remotetimerselect.save()
            configfile.save()
        except Exception:
            pass

    def keyYellow(self):
        if self._sync_boxes_busy:
            return
        self._save_form_entries_only()
        local_ip, cluster, self_entry, err_code, err_arg = _build_cluster_from_local_config()
        if err_code == "NO_LOCAL_IP" or not local_ip:
            self.session.open(
                MessageBox,
                "Lokale IP-Adresse dieser Box konnte nicht ermittelt werden.",
                MessageBox.TYPE_ERROR,
                timeout=5,
            )
            return
        if err_code == "BAD_LOCAL_NAME":
            self.session.open(
                MessageBox,
                "Bitte zuerst 'Name dieser Box für andere Boxen' ausfüllen (z. B. SF8008 oder Wohnzimmer)!\nDarf nicht leer oder 'Local' sein, da jede Box für sich selbst lokal (L) ist.",
                MessageBox.TYPE_INFO,
                timeout=7,
            )
            return
        if err_code == "BAD_LOCAL_TAG":
            self.session.open(
                MessageBox,
                "Im Feld 'Kennung dieser Box für andere' darf nicht 'L' stehen!\nL ist immer für die lokale Box reserviert — bitte andere Kennung (z. B. V, SF) eingeben oder leer lassen.",
                MessageBox.TYPE_INFO,
                timeout=7,
            )
            return
        if err_code == "BAD_REMOTE_BOX":
            self.session.open(
                MessageBox,
                "Bei Box %d darf weder der Name 'Local' noch die Kennung 'L' verwendet werden!\nDie Kennung L ist auf jeder Box für die lokale Box reserviert." % int(err_arg or 1),
                MessageBox.TYPE_INFO,
                timeout=7,
            )
            return
        targets = [b for b in cluster if b["ip"] != local_ip]
        if not targets:
            self.session.open(
                MessageBox,
                "Bitte zuerst mindestens eine entfernte Box (IP-Adresse) ausfüllen!",
                MessageBox.TYPE_INFO,
                timeout=4,
            )
            return

        # Usporadame Box 1..4 podle posledniho trojcisli IP a nastavime L pro lokalni box i zde
        _apply_synced_boxes_config(
            cluster,
            my_ip=local_ip,
            set_local_tag_l=True,
            trigger_bg_sync=False,
        )
        self._refresh_setup_list()

        self_summary = (
            "%s [%s] (%s)" % (self_entry["name"], self_entry["tag"], self_entry["ip"])
            if isinstance(self_entry, dict)
            else local_ip
        )
        target_summary = ", ".join(
            "%s [%s] (%s)" % (b["name"], b["tag"], b["ip"]) for b in targets
        )
        confirm_msg = "Namen und IPs (%d Boxen) an alle Zielboxen senden?\n(Jede Box erhält für sich L und die anderen werden aufsteigend nach dem letzten IP-Oktett sortiert.)\n\nDiese Box wird auf anderen Boxen gespeichert als:\n  %s\n\nZiele: %s" % (len(cluster), self_summary, target_summary)

        def _on_confirm(answer):
            if answer:
                self._run_broadcast_boxes(local_ip, cluster, targets)

        self.session.openWithCallback(
            _on_confirm,
            MessageBox,
            confirm_msg,
            MessageBox.TYPE_YESNO,
        )

    def _run_broadcast_boxes(self, local_ip, cluster, targets):
        self._sync_boxes_busy = True
        state = {"done": False, "ok_list": [], "fail_list": []}
        res_lock = threading.Lock()

        def _show_summary(_res=None):
            self._sync_boxes_busy = False
            apply_plugin_enabled_state()
            lines = []
            if state["ok_list"]:
                lines.append("Gesendet und gespeichert auf:")
                for lbl in state["ok_list"]:
                    lines.append("  + " + lbl)
            if state["fail_list"]:
                if lines:
                    lines.append("")
                lines.append("Senden fehlgeschlagen auf:")
                for lbl, reason in state["fail_list"]:
                    lines.append("  - %s (%s)" % (lbl, reason))
            body = "\n".join(lines)
            if state["ok_list"] and not state["fail_list"]:
                msg = "Box-Namen und IPs erfolgreich gesendet!\n\n%s" % body
                mtype = MessageBox.TYPE_INFO
            else:
                msg = body
                mtype = MessageBox.TYPE_WARNING if state["ok_list"] else MessageBox.TYPE_ERROR
            self.session.open(MessageBox, msg, mtype, timeout=8)

        wait_dlg = None
        try:
            wait_dlg = self.session.openWithCallback(
                _show_summary,
                MessageBox,
                "Sende Namen und IPs an die anderen Boxen...",
                MessageBox.TYPE_INFO,
                enable_input=False,
            )
        except Exception:
            wait_dlg = None

        def _worker():
            def _send_one(tb):
                lbl = "%s [%s] (%s)" % (tb["name"], tb["tag"], tb["ip"])
                try:
                    ok_p, err_p = _push_boxes_config_to_peer(tb, cluster, local_ip, timeout=5.0)
                    with res_lock:
                        if ok_p:
                            state["ok_list"].append(lbl)
                        else:
                            state["fail_list"].append((lbl, err_p or "Error"))
                except urllib.error.HTTPError as e:
                    reason = "ältere Plugin-Version (auf 4.78+ aktualisieren)" if e.code == 404 else ("HTTP %s" % e.code)
                    with res_lock:
                        state["fail_list"].append((lbl, reason))
                except Exception:
                    with res_lock:
                        state["fail_list"].append((lbl, "nicht erreichbar / Plugin nicht installiert"))

            ths = []
            for tb in targets:
                th = threading.Thread(target=_send_one, args=(tb,), daemon=True)
                th.start()
                ths.append(th)
            for th in ths:
                th.join(timeout=6.0)
            state["done"] = True

        poll_tm = eTimer()
        self._sync_boxes_timers.append(poll_tm)

        def _check_done():
            if not state["done"]:
                return
            try:
                poll_tm.stop()
            except Exception:
                pass
            try:
                self._sync_boxes_timers.remove(poll_tm)
            except Exception:
                pass
            if wait_dlg is not None:
                try:
                    wait_dlg.close()
                    return
                except Exception:
                    pass
            _show_summary()

        poll_tm.callback.append(_check_done)
        poll_tm.start(120, False)
        threading.Thread(target=_worker, daemon=True).start()

    def keyBlue(self):
        check_and_update_plugin(self.session)

    def keySave(self):
        try:
            if not self._cfg_ref.hdd_folder_picker.value:
                self._cfg_ref.hdd_folder_tree.value = False
        except Exception:
            pass
        for entry in self.cfg_entries:
            try:
                entry[1].save()
            except Exception:
                pass
        try:
            self._cfg_ref.finished_rec_newest_first.save()
        except Exception:
            pass
        try:
            config.plugins.remotetimerselect.save()
            configfile.save()
        except Exception:
            pass
        global _EPG_SETUP_OPEN
        want_test = bool(self._cfg_ref.test_epg_refresh.value)
        if want_test:
            sel_ch = _load_epg_refresh_channels()
            now_i = int(time.time())
            total_dur = len(sel_ch) * AUTO_EPG_REFRESH_DWELL_SEC
            if not sel_ch:
                self._set_epg_cfg_value_silently(self._cfg_ref.test_epg_refresh, False)
                self._cfg_ref.test_epg_refresh.save()
                configfile.save()
                want_test = False
            elif _has_local_timer_in_window(now_i, now_i + AUTO_EPG_REFRESH_TEST_DELAY_SEC + total_dur + 60):
                self._set_epg_cfg_value_silently(self._cfg_ref.test_epg_refresh, False)
                self._cfg_ref.test_epg_refresh.save()
                configfile.save()
                self._update_epg_refresh_rows()
                self.session.open(
                    MessageBox,
                    'EPG kann nicht aktualisiert werden - eine Aufnahme ist geplant!!!',
                    MessageBox.TYPE_WARNING,
                    timeout=6,
                )
                return
        _EPG_SETUP_OPEN = False
        apply_plugin_enabled_state()
        if want_test and not is_plugin_disabled():
            _schedule_test_epg_refresh(AUTO_EPG_REFRESH_TEST_DELAY_SEC)
        else:
            _cancel_test_epg_refresh_countdown()
        self.close(True)

    def keyCancel(self):
        self._stop_epg_picker_timer()
        self._set_epg_cfg_value_silently(self._cfg_ref.test_epg_refresh, False)
        _cancel_test_epg_refresh_countdown()
        for entry in self.cfg_entries:
            try:
                entry[1].cancel()
            except Exception:
                pass
        try:
            self._cfg_ref.finished_rec_newest_first.cancel()
        except Exception:
            pass
        self.close(False)


def open_setup_screen(session, callback=None, **kwargs):
    def _on_closed(saved):
        if callable(callback):
            callback(saved)

    session.openWithCallback(_on_closed, RemoteTimerSetupScreen)


class ConflictWarningScreen(Screen):
    def __init__(self, session, cut_end_ts=None):
        Screen.__init__(self, session)
        self.setTitle("")

        desktop_w = 1920
        desktop_h = 1080
        try:
            sz = getDesktop(0).size()
            desktop_w = sz.width()
            desktop_h = sz.height()
        except Exception:
            pass

        is_fhd = desktop_w >= 1920
        if is_fhd:
            win_w, win_h = 1080, 390
            pad_x = 40
            f_msg, f_ask, f_list, f_hint = 38, 34, 36, 24
            y_msg, h_msg = 34, 64
            y_ask, h_ask = 112, 52
            y_list, item_h = 186, 56
            y_hint, h_hint = 328, 38
        else:
            win_w, win_h = 760, 280
            pad_x = 28
            f_msg, f_ask, f_list, f_hint = 26, 24, 25, 18
            y_msg, h_msg = 24, 46
            y_ask, h_ask = 80, 38
            y_list, item_h = 132, 40
            y_hint, h_hint = 234, 28

        pos_x = max(20, (desktop_w - win_w) // 2)
        pos_y = max(20, (desktop_h - win_h) // 2)
        inner_w = win_w - (2 * pad_x)
        list_h = 2 * item_h

        self.skin = (
            '<screen name="ConflictWarningScreen" position="%d,%d" size="%d,%d" title="" flags="wfNoBorder" backgroundColor="#18000000">'
            '<widget source="msg_lbl" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00ff4444" backgroundColor="#18000000" transparent="1" halign="center" valign="center" noWrap="1" />'
            '<widget source="ask_lbl" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00ff4444" backgroundColor="#18000000" transparent="1" halign="center" valign="center" noWrap="1" />'
            '<widget name="list" position="%d,%d" size="%d,%d" font="Regular;%d" itemHeight="%d" backgroundColor="#18000000" transparent="1" scrollbarMode="showNever" enableWrapAround="1" />'
            '<widget source="hint_lbl" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00ff4444" backgroundColor="#18000000" transparent="1" halign="center" valign="center" noWrap="1" />'
            "</screen>"
        ) % (
            pos_x, pos_y, win_w, win_h,
            pad_x, y_msg, inner_w, h_msg, f_msg,
            pad_x, y_ask, inner_w, h_ask, f_ask,
            pad_x, y_list, inner_w, list_h, f_list, item_h,
            pad_x, y_hint, inner_w, h_hint, f_hint,
        )

        self["msg_lbl"] = StaticText("Aufnahme nicht vollständig (Timer-Konflikt)!!!")
        ask_txt = "Fortfahren?"
        if cut_end_ts:
            try:
                dt_c = datetime.fromtimestamp(int(cut_end_ts))
                ask_txt = "Wird beendet um %d:%02d. Fortfahren?" % (dt_c.hour, dt_c.minute)
            except Exception:
                pass
        self["ask_lbl"] = StaticText(ask_txt)
        self["hint_lbl"] = StaticText("OK = bestätigen  |  EXIT = Nein")

        flags_c = RT_HALIGN_CENTER | RT_VALIGN_CENTER
        red_col = 0x00FF4444
        entries = [
            [
                True,
                MultiContentEntryText(
                    pos=(10, 0),
                    size=(inner_w - 20, item_h),
                    font=0,
                    flags=flags_c,
                    text="Ja",
                    color=red_col,
                    color_sel=red_col,
                ),
            ],
            [
                False,
                MultiContentEntryText(
                    pos=(10, 0),
                    size=(inner_w - 20, item_h),
                    font=0,
                    flags=flags_c,
                    text="Nein",
                    color=red_col,
                    color_sel=red_col,
                ),
            ],
        ]

        self["list"] = MenuList(
            entries,
            enableWrapAround=True,
            content=eListboxPythonMultiContent,
        )
        self["list"].l.setFont(0, gFont("Regular", f_list))
        self["list"].l.setItemHeight(item_h)

        self["actions"] = ActionMap(
            ["OkCancelActions", "ColorActions"],
            {
                "ok": self.keyOk,
                "cancel": self.keyCancel,
                "red": self.keyCancel,
                "green": self.keyYes,
            },
            -2,
        )

    def keyOk(self):
        cur = self["list"].getCurrent()
        if cur:
            self.close(bool(cur[0]))
        else:
            self.close(False)

    def keyYes(self):
        self.close(True)

    def keyCancel(self):
        self.close(False)


def _build_play_triangle_xml(x0, y_top, tri_w, tri_h, color="#00ffffff"):
    # Vykresli bily trojuhelnik Play z eLabel pruhu bez zavislosti na znacich fontu
    cols = []
    for i in range(tri_w):
        if tri_w <= 1:
            h = tri_h
        else:
            raw_h = tri_h - (tri_h - 1) * i / float(tri_w - 1)
            h = max(1, int(round(raw_h)))
            if (tri_h - h) % 2 != 0:
                if h > 1 and abs((h - 1) - raw_h) <= abs((h + 1) - raw_h):
                    h -= 1
                elif h + 1 <= tri_h:
                    h += 1
        y = y_top + (tri_h - h) // 2
        cols.append((y, h))

    strips = []
    cur_x = x0
    cur_y, cur_h = cols[0]
    cur_w = 1
    for i in range(1, tri_w):
        y, h = cols[i]
        if y == cur_y and h == cur_h:
            cur_w += 1
        else:
            strips.append((cur_x, cur_y, cur_w, cur_h))
            cur_x = x0 + i
            cur_y, cur_h = y, h
            cur_w = 1
    strips.append((cur_x, cur_y, cur_w, cur_h))

    return "".join(
        '<eLabel position="%d,%d" size="%d,%d" backgroundColor="%s" />'
        % (sx, sy, sw, sh, color)
        for sx, sy, sw, sh in strips
    )



def _build_play_triangle_widgets(prefix, x0, y_top, tri_w, tri_h, color="#00ffffff"):
    # Vykresli trojuhelnik Play jako pojmenovane widgety (moznost show/hide za behu)
    cols = []
    for i in range(tri_w):
        if tri_w <= 1:
            h = tri_h
        else:
            raw_h = tri_h - (tri_h - 1) * i / float(tri_w - 1)
            h = max(1, int(round(raw_h)))
            if (tri_h - h) % 2 != 0:
                if h > 1 and abs((h - 1) - raw_h) <= abs((h + 1) - raw_h):
                    h -= 1
                elif h + 1 <= tri_h:
                    h += 1
        y = y_top + (tri_h - h) // 2
        cols.append((y, h))

    strips = []
    cur_x = x0
    cur_y, cur_h = cols[0]
    cur_w = 1
    for i in range(1, tri_w):
        y, h = cols[i]
        if y == cur_y and h == cur_h:
            cur_w += 1
        else:
            strips.append((cur_x, cur_y, cur_w, cur_h))
            cur_x = x0 + i
            cur_y, cur_h = y, h
            cur_w = 1
    strips.append((cur_x, cur_y, cur_w, cur_h))

    xml_parts = []
    names = []
    for idx, (sx, sy, sw, sh) in enumerate(strips):
        wname = "%s_%d" % (prefix, idx)
        names.append(wname)
        xml_parts.append(
            '<widget name="%s" position="%d,%d" size="%d,%d" backgroundColor="%s" zPosition="2" />'
            % (wname, sx, sy, sw, sh, color)
        )
    return "".join(xml_parts), names

class BoxSelectorScreen(Screen):
    def __init__(
        self,
        session,
        title,
        items,
        cancel_timers=None,
        footer_info="",
        live_refresh_cb=None,
        live_refresh_ctx=None,
        initial_idx=0,
        initial_focus_cancel=False,
        stream_only=False,
        allow_stop_go=False,
    ):
        Screen.__init__(self, session)
        self.setTitle("")
        self.cancel_timers = list(cancel_timers) if cancel_timers else []
        self.cancel_idx = 0
        self.base_items = list(items)
        self.footer_info = str(footer_info or "")
        self._has_cancel_widget = bool(self.cancel_timers)
        self._has_footer_widget = bool(self.footer_info)
        self._initial_idx = int(initial_idx or 0)
        self.stream_only = bool(stream_only)
        self.allow_stop_go = bool(allow_stop_go and not stream_only)
        self._live_refresh_cb = live_refresh_cb
        self._live_refresh_ctx = live_refresh_ctx
        self._live_poll_timer = None
        self._closing = False
        # Vychozi kurzor je vzdy na prvnim radku seznamu prijimacu (lokalni sat)
        self.focus_cancel = bool(initial_focus_cancel) and bool(self.cancel_timers)
        self._blink_hidden = False
        self._blink_timer = None
        self._remote_play_results = {}
        self._play_requested = set()
        self._play_box_map = {}
        self._seen_health_rev = _get_box_health_rev()
        self._health_watch_timer = None
        self._play_lock = threading.Lock()
        self._play_pending = 0
        self._play_poll_timer = None
        self._play_dirty = False
        self._rec_status_step = 0
        self._rec_status_timer = None
        self._zap_expire_timer = None
        self._width_cache = {}
        self._lr_locked = False
        self._last_rotate_ts = 0.0

        desktop_w = 1920
        desktop_h = 1080
        try:
            sz = getDesktop(0).size()
            desktop_w = sz.width()
            desktop_h = sz.height()
        except Exception:
            pass

        is_fhd = desktop_w >= 1920
        visible_rows = max(2, min(10, len(self.base_items)))

        if is_fhd:
            font_sz = 36
            item_h = 56
            win_w = 1180
            pad_x = 30
            title_y = 16
            title_h = 56
            first_row_y = 108
            gap_mid = item_h // 2
            right_w = 380
            title_font = 40
            pad_bottom = 22
            legend_font = 28
            legend_h = 40
            legend_gap = 20
            l1_w, l2_w, l3_w, l4_w, l5_w = 258, 88, 276, 32, 155
        else:
            font_sz = 25
            item_h = 40
            win_w = 820
            pad_x = 20
            title_y = 12
            title_h = 40
            first_row_y = 78
            gap_mid = item_h // 2
            right_w = 270
            title_font = 28
            pad_bottom = 16
            legend_font = 20
            legend_h = 30
            legend_gap = 14
            l1_w, l2_w, l3_w, l4_w, l5_w = 180, 64, 192, 24, 115

        list_h = visible_rows * item_h
        if self.cancel_timers:
            cancel_y = first_row_y
            list_y = cancel_y + item_h + gap_mid
        else:
            cancel_y = first_row_y
            list_y = first_row_y

        footer_widget_xml = ""
        if self.footer_info:
            footer_y = list_y + list_h + (2 * item_h)
            footer_h = item_h
            legend_y = footer_y + footer_h + legend_gap
        else:
            footer_y = 0
            footer_h = 0
            legend_y = list_y + list_h + legend_gap

        if is_fhd:
            sep_gap_top = 12
            sep_h = 2
            sep_gap_bot = 12
            status_h = 44
            status_font = 30
            pad_bottom = 18
        else:
            sep_gap_top = 8
            sep_h = 1
            sep_gap_bot = 8
            status_h = 32
            status_font = 21
            pad_bottom = 14

        sep_y = legend_y + legend_h + sep_gap_top
        status_y = sep_y + sep_h + sep_gap_bot
        win_h = status_y + status_h + pad_bottom

        pos_x = max(20, (desktop_w - win_w) // 2)
        pos_y = max(20, (desktop_h - win_h) // 2)
        self.is_fhd = is_fhd
        self.font_sz = font_sz
        self.list_w = win_w - (2 * pad_x)
        self.right_w = right_w
        self.item_h = item_h

        cancel_widget_xml = ""
        if self.cancel_timers:
            cancel_widget_xml = (
                '<widget name="cancel_list" position="%d,%d" size="%d,%d" font="Regular;%d" itemHeight="%d" backgroundColor="#18000000" transparent="1" scrollbarMode="showNever" enableWrapAround="0" />'
                % (pad_x, cancel_y, self.list_w, item_h, font_sz, item_h)
            )

        if self.footer_info:
            footer_widget_xml = (
                '<widget source="footer_text" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00ffffff" backgroundColor="#18000000" transparent="1" valign="center" noWrap="1" />'
                % (pad_x + 10, footer_y, self.list_w - 20, footer_h, font_sz)
            )

        # Rovnomerne rozlozeni 4 polozek legendy napric sirkou okna (OK | Play | Zeleny | Modry)
        blue_sq_sz = 22 if is_fhd else 16
        green_sq_sz = blue_sq_sz
        tri_w = 18 if is_fhd else 13
        tri_h = 21 if is_fhd else 15
        if is_fhd:
            lx1, ok_w, tri_x, lx_stream, stream_w, gx_sq, lx_zap, zap_w, bx_sq, bx_lbl, blue_lbl_w = (40, 290, 350, 378, 138, 590, 622, 239, 935, 967, 196)
        else:
            lx1, ok_w, tri_x, lx_stream, stream_w, gx_sq, lx_zap, zap_w, bx_sq, bx_lbl, blue_lbl_w = (30, 200, 242, 262, 99, 404, 427, 172, 642, 665, 141)
        tri_y = legend_y + (legend_h - tri_h) // 2
        by_sq = legend_y + (legend_h - blue_sq_sz) // 2
        if self.stream_only:
            ok_w_stream = 340 if is_fhd else 240
            legend_widget_xml = (
                '<widget source="legend_ok" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00aaaaaa" backgroundColor="#18000000" transparent="1" valign="center" noWrap="1" />'
                '<eLabel position="%d,%d" size="%d,%d" backgroundColor="#002277ff" />'
                '<widget source="legend_blue" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00aaaaaa" backgroundColor="#18000000" transparent="1" valign="center" noWrap="1" />'
            ) % (
                lx1, legend_y, ok_w_stream, legend_h, legend_font,
                bx_sq, by_sq, blue_sq_sz, blue_sq_sz,
                bx_lbl, legend_y, blue_lbl_w, legend_h, legend_font,
            )
        else:
            play_tri_xml = _build_play_triangle_xml(tri_x, tri_y, tri_w, tri_h, color="#00ffffff")
            legend_widget_xml = (
                '<widget source="legend_ok" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00aaaaaa" backgroundColor="#18000000" transparent="1" valign="center" noWrap="1" />'
                "%s"
                '<widget source="legend_stream" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00aaaaaa" backgroundColor="#18000000" transparent="1" valign="center" noWrap="1" />'
                '<eLabel position="%d,%d" size="%d,%d" backgroundColor="#0055ff55" />'
                '<widget source="legend_zap" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00aaaaaa" backgroundColor="#18000000" transparent="1" valign="center" noWrap="1" />'
                '<eLabel position="%d,%d" size="%d,%d" backgroundColor="#002277ff" />'
                '<widget source="legend_blue" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00aaaaaa" backgroundColor="#18000000" transparent="1" valign="center" noWrap="1" />'
            ) % (
                lx1, legend_y, ok_w, legend_h, legend_font,
                play_tri_xml,
                lx_stream, legend_y, stream_w, legend_h, legend_font,
                gx_sq, by_sq, green_sq_sz, green_sq_sz,
                lx_zap, legend_y, zap_w, legend_h, legend_font,
                bx_sq, by_sq, blue_sq_sz, blue_sq_sz,
                bx_lbl, legend_y, blue_lbl_w, legend_h, legend_font,
            )

        self.skin = (
            '<screen name="BoxSelectorScreen" position="%d,%d" size="%d,%d" title="" flags="wfNoBorder" backgroundColor="#18000000">'
            '<widget source="title_text" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00ffcc33" backgroundColor="#18000000" transparent="1" noWrap="1" />'
            "%s"
            '<widget name="list" position="%d,%d" size="%d,%d" font="Regular;%d" itemHeight="%d" backgroundColor="#18000000" transparent="1" scrollbarMode="showOnDemand" enableWrapAround="1" />'
            "%s"
            "%s"
            "%s"
            "</screen>"
        ) % (
            pos_x,
            pos_y,
            win_w,
            win_h,
            pad_x,
            title_y,
            self.list_w,
            title_h,
            title_font,
            cancel_widget_xml,
            pad_x,
            list_y,
            self.list_w,
            list_h,
            font_sz,
            item_h,
            footer_widget_xml,
            legend_widget_xml,
            (
                '<eLabel position="%d,%d" size="%d,%d" backgroundColor="#00444444" />'
                '<widget source="status_red" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00ff5555" backgroundColor="#18000000" transparent="1" valign="center" noWrap="1" />'
                '<widget source="status_yellow" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00ffdd33" backgroundColor="#18000000" transparent="1" valign="center" noWrap="1" />'
                '<widget source="status_white" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00ffffff" backgroundColor="#18000000" transparent="1" valign="center" noWrap="1" />'
                '<widget source="status_gray" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00aaaaaa" backgroundColor="#18000000" transparent="1" valign="center" noWrap="1" />'
            ) % (
                pad_x, sep_y, self.list_w, sep_h,
                pad_x + 10, status_y, self.list_w - 20, status_h, status_font,
                pad_x + 10, status_y, self.list_w - 20, status_h, status_font,
                pad_x + 10, status_y, self.list_w - 20, status_h, status_font,
                pad_x + 10, status_y, self.list_w - 20, status_h, status_font,
            )
            + (
                '<widget name="measure_lbl" position="0,0" size="1100,%d" font="Regular;%d" transparent="1" noWrap="1" />'
                % (item_h, font_sz)
            ),
        )

        self["title_text"] = StaticText(title)
        self._default_ok_legend = "OK = Playlist" if self.stream_only else "OK = aufnehmen"
        self["legend_ok"] = StaticText(self._default_ok_legend)
        if not self.stream_only:
            self["legend_zap"] = StaticText("= nur umschalten")
            self["legend_stream"] = StaticText("= Stream")
        self["legend_blue"] = StaticText("Update plugin")
        self["status_red"] = StaticText("")
        self["status_yellow"] = StaticText("")
        self["status_white"] = StaticText("")
        self["status_gray"] = StaticText("")
        self["measure_lbl"] = Label("")
        if self.footer_info:
            self["footer_text"] = StaticText(self.footer_info)

        if self.cancel_timers:
            self["cancel_list"] = MenuList(
                self._build_cancel_entries(),
                enableWrapAround=False,
                content=eListboxPythonMultiContent,
            )
            self["cancel_list"].l.setFont(0, gFont("Regular", font_sz))
            self["cancel_list"].l.setItemHeight(item_h)

        self["list"] = MenuList(
            self._build_base_entries(blink_hide=False),
            enableWrapAround=True,
            content=eListboxPythonMultiContent,
        )
        self["list"].l.setFont(0, gFont("Regular", font_sz))
        self["list"].l.setItemHeight(item_h)

        # Oddelene ActionMapy: smerove sipky (-3) bez kolize s MediaPlayerActions/InfobarSeekActions (-2)
        self["actions"] = ActionMap(
            ["OkCancelActions", "DirectionActions", "ColorActions"],
            {
                "ok": self.keyOk,
                "green": self.keyGreen,
                "blue": self.keyBlue,
                "cancel": self.keyCancel,
                "left": self.keyLeft,
                "right": self.keyRight,
                "leftUp": self._on_lr_up,
                "rightUp": self._on_lr_up,
                "leftRepeated": self._noop,
                "rightRepeated": self._noop,
                "up": self.keyUp,
                "down": self.keyDown,
            },
            -3,
        )
        if not self.stream_only:
            self["play_actions"] = ActionMap(
                ["MediaPlayerActions", "InfobarSeekActions"],
                {
                    "play": self.keyPlay,
                    "playpauseService": self.keyPlay,
                    "unPauseService": self.keyPlay,
                },
                -2,
            )

        self._sync_timers_for_current_items()
        self._start_remote_play_fetch()
        self._start_live_timer_refresh()
        self._start_health_watch_timer()
        self.onClose.append(self._on_screen_close)
        self.onLayoutFinish.append(self._hide_measure_lbl)
        self.onLayoutFinish.append(self._apply_initial_selection)
        self.onLayoutFinish.append(self._update_focus)

    def _hide_measure_lbl(self):
        try:
            self["measure_lbl"].hide()
        except Exception:
            pass

    def _measure_text(self, text, fallback_w):
        key = str(text)
        cached = self._width_cache.get(key)
        if cached is not None:
            return cached
        width = int(fallback_w)
        try:
            lbl = self["measure_lbl"]
            if lbl is not None and lbl.instance is not None:
                lbl.instance.setNoWrap(1)
                lbl.setText(key)
                sz = lbl.instance.calculateSize()
                lbl.setText("")
                w = int(sz.width())
                if w > 0:
                    width = w
        except Exception:
            pass
        self._width_cache[key] = width
        return width

    def _toggle_blink(self):
        try:
            self._blink_hidden = not self._blink_hidden
            idx = self["list"].getSelectedIndex()
            self["list"].setList(self._build_base_entries(blink_hide=self._blink_hidden))
            if idx is not None and idx >= 0:
                self["list"].moveToIndex(idx)
        except Exception:
            pass

    def _stop_blink_timer(self):
        if self._blink_timer is not None:
            try:
                self._blink_timer.stop()
            except Exception:
                pass
            self._blink_timer = None

    def _stop_play_poll_timer(self):
        if self._play_poll_timer is not None:
            try:
                self._play_poll_timer.stop()
            except Exception:
                pass
            self._play_poll_timer = None

    def _start_health_watch_timer(self):
        if self._health_watch_timer is not None or self._closing:
            return
        if not self._play_box_map:
            return
        try:
            self._health_watch_timer = eTimer()
            self._health_watch_timer.callback.append(self._check_box_health_rev)
            self._health_watch_timer.start(2000, False)
        except Exception:
            self._health_watch_timer = None

    def _stop_health_watch_timer(self):
        if self._health_watch_timer is not None:
            try:
                self._health_watch_timer.stop()
            except Exception:
                pass
            self._health_watch_timer = None

    def _check_box_health_rev(self):
        if self._closing:
            self._stop_health_watch_timer()
            return
        cur_rev = _get_box_health_rev()
        if cur_rev == self._seen_health_rev:
            return
        self._seen_health_rev = cur_rev
        changed = False
        for rk, b_cfg in list(self._play_box_map.items()):
            is_on, cached_ps, _p_at = _get_cached_box_play_state(b_cfg)
            if is_on is False:
                new_res = ("OFFLINE", "", "")
            elif cached_ps is not None:
                new_res = cached_ps
            else:
                continue
            with self._play_lock:
                if self._remote_play_results.get(rk) != new_res:
                    self._remote_play_results[rk] = new_res
                    changed = True
        if changed:
            self._update_status_bar()

    def _stop_rec_status_timer(self):
        if self._rec_status_timer is not None:
            try:
                self._rec_status_timer.stop()
            except Exception:
                pass
            self._rec_status_timer = None

    def _stop_zap_expire_timer(self):
        if self._zap_expire_timer is not None:
            try:
                self._zap_expire_timer.stop()
            except Exception:
                pass
            self._zap_expire_timer = None

    def _on_zap_highlight_expired(self):
        self._stop_zap_expire_timer()
        if self._closing:
            return
        if callable(self._live_refresh_cb):
            self._apply_live_refresh()

    def _toggle_rec_status(self):
        self._rec_status_step = (self._rec_status_step + 1) % 6
        self._update_status_bar()

    def _reset_rec_status_cycle(self):
        self._rec_status_step = 0
        if self._rec_status_timer is not None:
            try:
                self._rec_status_timer.stop()
                self._rec_status_timer.start(2000, False)
            except Exception:
                pass

    def _apply_initial_selection(self):
        try:
            if self.base_items and 0 <= self._initial_idx < len(self.base_items):
                self["list"].moveToIndex(self._initial_idx)
        except Exception:
            pass

    def _on_screen_close(self):
        self._closing = True
        self._stop_live_poll_timer()
        self._stop_blink_timer()
        self._stop_play_poll_timer()
        self._stop_health_watch_timer()
        self._stop_rec_status_timer()
        self._stop_zap_expire_timer()

    def _stop_live_poll_timer(self):
        if self._live_poll_timer is not None:
            try:
                self._live_poll_timer.stop()
            except Exception:
                pass
            self._live_poll_timer = None

    def _sync_timers_for_current_items(self):
        has_blink = any(len(it) >= 5 and it[4] for it in self.base_items)
        if has_blink:
            if self._blink_timer is None:
                try:
                    self._blink_timer = eTimer()
                    self._blink_timer.callback.append(self._toggle_blink)
                    self._blink_timer.start(800, False)
                except Exception:
                    self._blink_timer = None
        else:
            self._stop_blink_timer()
            self._blink_hidden = False

        has_rec_status = any(
            isinstance(it[5] if len(it) >= 6 else None, dict)
            and it[5].get("mode") == "REC"
            for it in self.base_items
        )
        if not has_rec_status and self.cancel_timers:
            has_rec_status = any(
                _is_timer_recording_now(t)
                for t in self.cancel_timers
            )
        if has_rec_status:
            if self._rec_status_timer is None:
                try:
                    self._rec_status_timer = eTimer()
                    self._rec_status_timer.callback.append(self._toggle_rec_status)
                    self._rec_status_timer.start(2000, False)
                except Exception:
                    self._rec_status_timer = None
        else:
            self._stop_rec_status_timer()
            self._rec_status_step = 0

        min_zap_rem = 0.0
        for it in self.base_items:
            spec = it[5] if len(it) >= 6 else None
            if isinstance(spec, dict):
                zr = float(spec.get("zap_expire_in", 0.0) or 0.0)
                if zr > 0.0 and (min_zap_rem <= 0.0 or zr < min_zap_rem):
                    min_zap_rem = zr
        self._stop_zap_expire_timer()
        if min_zap_rem > 0.0:
            try:
                self._zap_expire_timer = eTimer()
                self._zap_expire_timer.callback.append(self._on_zap_highlight_expired)
                self._zap_expire_timer.start(max(500, int(min_zap_rem * 1000) + 350), True)
            except Exception:
                self._zap_expire_timer = None

    def _start_live_timer_refresh(self):
        ctx = self._live_refresh_ctx
        if not isinstance(ctx, dict) or not callable(self._live_refresh_cb):
            return
        boxes = list(ctx.get("boxes") or [])
        if not boxes:
            return

        need_poll = False
        need_start_threads = False
        with ctx["lock"]:
            if not ctx.get("started"):
                ctx["started"] = True
                ctx["pending"] = len(boxes)
                ctx["dirty"] = False
                need_start_threads = True
                need_poll = True
            elif ctx.get("pending", 0) > 0 or ctx.get("dirty"):
                need_poll = True

        if not need_poll:
            return

        try:
            self._live_poll_timer = eTimer()
            self._live_poll_timer.callback.append(self._poll_live_timers)
            self._live_poll_timer.start(150, False)
        except Exception:
            self._live_poll_timer = None

        if need_start_threads:
            def _worker(box_cfg):
                updated = False
                if not _is_box_known_offline(box_cfg):
                    if _tcp_probe_box(box_cfg, timeout=BOX_TCP_PROBE_TIMEOUT):
                        try:
                            box_items = _fetch_remote_box_cache_items(box_cfg, timeout=2.0)
                            _update_remote_timer_cache_for_box(box_cfg, box_items)
                            updated = True
                        except Exception:
                            updated = False
                    else:
                        _record_box_health_result(box_cfg, False)
                with ctx["lock"]:
                    if updated:
                        ctx["dirty"] = True
                    ctx["pending"] = max(0, int(ctx.get("pending", 1)) - 1)

            for b in boxes:
                try:
                    threading.Thread(target=_worker, args=(b,), daemon=True).start()
                except Exception:
                    with ctx["lock"]:
                        ctx["pending"] = max(0, int(ctx.get("pending", 1)) - 1)

    def _poll_live_timers(self):
        if self._closing:
            self._stop_live_poll_timer()
            return
        ctx = self._live_refresh_ctx
        if not isinstance(ctx, dict):
            self._stop_live_poll_timer()
            return
        dirty = False
        done = False
        with ctx["lock"]:
            if ctx.get("dirty"):
                dirty = True
                ctx["dirty"] = False
            if int(ctx.get("pending", 0)) <= 0:
                done = True
        if done:
            self._stop_live_poll_timer()
        if dirty:
            self._apply_live_refresh()

    def _apply_live_refresh(self):
        if self._closing or not callable(self._live_refresh_cb):
            return
        try:
            new_existing, new_cancel, new_items, new_footer = self._live_refresh_cb()
        except Exception:
            return

        ctx = self._live_refresh_ctx
        if isinstance(ctx, dict):
            ex_ref = ctx.get("existing_timers_ref")
            if isinstance(ex_ref, list):
                ex_ref[:] = list(new_existing or [])

        sel_idx = 0
        try:
            cur_idx = self["list"].getSelectedIndex()
            if cur_idx is not None and cur_idx >= 0:
                sel_idx = cur_idx
        except Exception:
            sel_idx = 0

        # Pokud se zmenila pritomnost horniho radku zruseni nebo dolni poznamky,
        # plynule znovu otevreme okno s aktualizovanym rozlozenim (kurzor zustane zachovan)
        need_cancel_reopen = bool(new_cancel) != self._has_cancel_widget
        need_footer_reopen = bool(new_footer) and not self._has_footer_widget
        if (
            (need_cancel_reopen or need_footer_reopen)
            and isinstance(ctx, dict)
            and int(ctx.get("reopens", 0)) < 2
        ):
            ctx["reopens"] = int(ctx.get("reopens", 0)) + 1
            self._closing = True
            self._stop_live_poll_timer()
            self.close(("__REOPEN_REFRESH__", (sel_idx, bool(self.focus_cancel))))
            return

        # Zachovani vybraneho casovace v hornim radku zruseni
        old_cancel_key = None
        if self.cancel_timers and 0 <= self.cancel_idx < len(self.cancel_timers):
            ot = self.cancel_timers[self.cancel_idx]
            old_cancel_key = (
                bool(ot.get("is_local")),
                ot.get("tag", ""),
                int(ot.get("begin", 0)),
                int(ot.get("end", 0)),
            )

        self.base_items = list(new_items)
        self.cancel_timers = list(new_cancel)
        self.footer_info = str(new_footer or "")

        if self.cancel_timers:
            new_c_idx = 0
            if old_cancel_key is not None:
                for ci, nt in enumerate(self.cancel_timers):
                    nk = (
                        bool(nt.get("is_local")),
                        nt.get("tag", ""),
                        int(nt.get("begin", 0)),
                        int(nt.get("end", 0)),
                    )
                    if nk == old_cancel_key:
                        new_c_idx = ci
                        break
                else:
                    new_c_idx = min(self.cancel_idx, len(self.cancel_timers) - 1)
            self.cancel_idx = new_c_idx
        else:
            self.cancel_idx = 0
            self.focus_cancel = False

        try:
            self["list"].setList(self._build_base_entries(blink_hide=self._blink_hidden))
            if self.base_items:
                self["list"].moveToIndex(min(sel_idx, len(self.base_items) - 1))
        except Exception:
            pass

        if self._has_cancel_widget:
            try:
                self["cancel_list"].setList(self._build_cancel_entries())
                if self.cancel_timers:
                    self["cancel_list"].moveToIndex(0)
            except Exception:
                pass

        if self._has_footer_widget:
            try:
                self["footer_text"].setText(self.footer_info)
            except Exception:
                pass

        self._sync_timers_for_current_items()
        self._start_remote_play_fetch()
        self._update_focus()

    def _start_remote_play_fetch(self):
        remote_boxes = []
        seen_keys = set()
        now_m = time.monotonic()
        for it in self.base_items:
            spec = it[5] if len(it) >= 6 else None
            if isinstance(spec, dict) and spec.get("mode") == "PLAY_REMOTE":
                b = spec.get("box")
                if b:
                    rk = _box_rec_key(b)
                    self._play_box_map[rk] = b
                    if rk not in seen_keys and rk not in self._play_requested:
                        seen_keys.add(rk)
                        self._play_requested.add(rk)
                        is_on, cached_ps, play_at = _get_cached_box_play_state(b)
                        if is_on is False:
                            # Zname offline z RAM cache - zadny sitovy dotaz ani cekani v okne REC
                            with self._play_lock:
                                self._remote_play_results[rk] = ("OFFLINE", "", "")
                            continue
                        if (
                            is_on is True
                            and cached_ps is not None
                            and (now_m - play_at) < BOX_PLAY_CACHE_TTL_SEC
                        ):
                            with self._play_lock:
                                self._remote_play_results[rk] = cached_ps
                            continue
                        remote_boxes.append((rk, b))

        if not remote_boxes:
            return

        with self._play_lock:
            self._play_pending += len(remote_boxes)

        def _worker(r_key, box_cfg):
            try:
                res = fetch_remote_current_play(box_cfg, timeout=2.0)
            except Exception:
                res = ("OFFLINE", "", "")
            if res[0] == "OFFLINE":
                _record_box_health_result(box_cfg, False)
            else:
                _record_box_health_result(box_cfg, True, play_state=res)
            with self._play_lock:
                self._remote_play_results[r_key] = res
                self._play_pending = max(0, self._play_pending - 1)
                self._play_dirty = True

        if self._play_poll_timer is None:
            try:
                self._play_poll_timer = eTimer()
                self._play_poll_timer.callback.append(self._poll_remote_play)
                self._play_poll_timer.start(150, False)
            except Exception:
                self._play_poll_timer = None

        for rk, b in remote_boxes:
            try:
                threading.Thread(target=_worker, args=(rk, b), daemon=True).start()
            except Exception:
                with self._play_lock:
                    self._remote_play_results[rk] = ("OFFLINE", "", "")
                    self._play_pending = max(0, self._play_pending - 1)
                    self._play_dirty = True

    def _poll_remote_play(self):
        dirty = False
        done = False
        with self._play_lock:
            if self._play_dirty:
                dirty = True
                self._play_dirty = False
            if self._play_pending <= 0:
                done = True
        if dirty:
            self._update_status_bar()
        if done:
            self._stop_play_poll_timer()

    def _set_status_bar(self, color_key, text):
        txt = str(text or "")
        try:
            self["status_red"].setText(txt if color_key == "red" else "")
            self["status_yellow"].setText(txt if color_key == "yellow" else "")
            self["status_white"].setText(txt if color_key == "white" else "")
            self["status_gray"].setText(txt if color_key == "gray" else "")
        except Exception:
            pass

    def _get_selected_recording_spec(self):
        if not self.allow_stop_go or self.stream_only or (self.focus_cancel and self.cancel_timers):
            return None
        try:
            idx = self["list"].getSelectedIndex()
        except Exception:
            idx = None
        if idx is None or idx < 0 or idx >= len(self.base_items):
            return None
        it = self.base_items[idx]
        payload = it[3] if len(it) >= 4 else None
        spec = it[5] if len(it) >= 6 else None
        if (
            isinstance(payload, tuple)
            and len(payload) == 2
            and payload[0] in ("LOCAL", "BOX")
            and isinstance(spec, dict)
            and spec.get("mode") == "REC"
        ):
            return spec
        return None

    def _update_ok_legend(self):
        if self.stream_only:
            return
        try:
            is_rec_sel = self._get_selected_recording_spec() is not None
            self["legend_ok"].setText("OK = Stop & Go!" if is_rec_sel else self._default_ok_legend)
        except Exception:
            pass

    def _update_status_bar(self):
        self._update_ok_legend()
        try:
            if self.focus_cancel and self.cancel_timers:
                t = self.cancel_timers[self.cancel_idx]
                is_rec = _is_timer_recording_now(t)
                detail = _format_station_event(t.get("sname", ""), t.get("name", ""))
                if is_rec:
                    start_txt = _format_start_time(t.get("begin", 0))
                    t_box = None if t.get("is_local") else t.get("box")
                    t_trunc = t.get("trunc_state") or get_truncated_instant_rec_state(
                        t_box, t.get("end", 0)
                    )
                    is_trunc_inf = t_trunc == "INFINITE"
                    phases = [("red", ("REC: %s" % detail) if detail else "REC")]
                    if start_txt:
                        phases.append(("red", "Gestartet: %s" % start_txt))
                    if is_trunc_inf:
                        phases.append(("yellow", "Aufnahme wird unterbrochen - nächster Timer!"))
                    col_k, disp_t = phases[self._rec_status_step % len(phases)]
                    self._set_status_bar(col_k, disp_t)
                else:
                    self._set_status_bar(
                        "yellow",
                        ("Wartet: %s" % detail) if detail else "Wartet",
                    )
                return

            idx = self["list"].getSelectedIndex()
            if idx is None or idx < 0 or idx >= len(self.base_items):
                self._set_status_bar("gray", "")
                return

            it = self.base_items[idx]
            spec = it[5] if len(it) >= 6 else None
            if not isinstance(spec, dict):
                self._set_status_bar("gray", "")
                return

            mode = spec.get("mode", "NONE")
            if mode == "REC":
                start_txt = _format_start_time(spec.get("begin", 0))
                detail = _format_station_event(spec.get("sname", ""), spec.get("ename", ""))
                phases = [("red", ("REC: %s" % detail) if detail else "REC")]
                if start_txt:
                    phases.append(("red", "Gestartet: %s" % start_txt))
                if spec.get("truncated_infinite"):
                    phases.append(("yellow", "Aufnahme wird unterbrochen - nächster Timer!"))
                col_k, disp_t = phases[self._rec_status_step % len(phases)]
                self._set_status_bar(col_k, disp_t)
            elif mode == "WAIT":
                detail = _format_station_event(spec.get("sname", ""), spec.get("ename", ""))
                self._set_status_bar(
                    "yellow",
                    ("Wartet: %s" % detail) if detail else "Wartet",
                )
            elif mode == "PLAY_LOCAL":
                kind = spec.get("kind", "NONE")
                if kind == "STANDBY":
                    self._set_status_bar("gray", "Standby")
                elif kind == "PLAY":
                    detail = _format_station_event(spec.get("sname", ""), spec.get("ename", ""))
                    self._set_status_bar("white", ("Play: %s" % detail) if detail else "")
                else:
                    self._set_status_bar("gray", "")
            elif mode == "PLAY_REMOTE":
                b = spec.get("box")
                rk = _box_rec_key(b) if b else None
                with self._play_lock:
                    res = self._remote_play_results.get(rk)
                if res is None:
                    self._set_status_bar("gray", "Play: ...")
                else:
                    kind, sname, ename = res
                    if kind == "STANDBY":
                        self._set_status_bar("gray", "Standby")
                    elif kind == "OFFLINE":
                        self._set_status_bar("gray", "Offline")
                    elif kind == "PLAY":
                        detail = _format_station_event(sname, ename)
                        self._set_status_bar("white", ("Play: %s" % detail) if detail else "")
                    else:
                        self._set_status_bar("gray", "")
            else:
                self._set_status_bar("gray", "")
        except Exception:
            pass

    def _format_cancel_row_text(self):
        t = self.cancel_timers[self.cancel_idx]
        if len(self.cancel_timers) > 1:
            return "<<< Aufnahme abbrechen: %s (%s) >>>" % (
                t["box_name"],
                t["tag"],
            )
        return ">>> Aufnahme abbrechen: %s (%s) <<<" % (t["box_name"], t["tag"])

    def _make_entry(self, left_txt, right_txt, color, payload, alt_badge=None, blink_hide=False):
        flags_l = RT_HALIGN_LEFT | RT_VALIGN_CENTER
        flags_c = RT_HALIGN_CENTER | RT_VALIGN_CENTER
        flags_r = RT_HALIGN_RIGHT | RT_VALIGN_CENTER
        col_prefix = ("\\c%08x" % int(color)) if color is not None else ""
        disp_left = col_prefix + left_txt if col_prefix else left_txt
        disp_right = col_prefix + right_txt if (col_prefix and right_txt) else right_txt
        left_w = (self.list_w - self.right_w - 20) if right_txt else (self.list_w - 20)

        # Zkracene nekonecne nahravani: v zakladni fazi bez mezer, v druhe fazi pevne zavorky s nekonecnem
        if alt_badge:
            if not blink_hide:
                full_txt = "%s (%s)" % (left_txt, alt_badge)
                disp_full = col_prefix + full_txt if col_prefix else full_txt
                res = [
                    (left_txt, payload),
                    MultiContentEntryText(
                        pos=(10, 0),
                        size=(left_w, self.item_h),
                        font=0,
                        flags=flags_l,
                        text=disp_full,
                        color=color,
                        color_sel=color,
                    ),
                ]
            else:
                fb_open = 10 if self.is_fhd else 7
                fb_base = int(len(left_txt) * (self.font_sz * 0.43))
                fb_space = int(self.font_sz * 0.25)
                fb_badge = 228 if self.is_fhd else 158
                w_open = self._measure_text("(", fb_open)
                w_pre_open = self._measure_text("%s (" % left_txt, fb_base + fb_space + w_open)
                w_full = self._measure_text("%s (%s)" % (left_txt, alt_badge), fb_base + fb_space + fb_badge)
                offset_open = max(20, w_pre_open - w_open)
                badge_w = max(w_open * 3, (w_full - offset_open) + (2 if self.is_fhd else 1))
                if offset_open + badge_w > left_w:
                    offset_open = max(40, left_w - badge_w)
                badge_x = 10 + offset_open
                res = [
                    (left_txt, payload),
                    MultiContentEntryText(
                        pos=(10, 0),
                        size=(max(40, offset_open), self.item_h),
                        font=0,
                        flags=flags_l,
                        text=disp_left,
                        color=color,
                        color_sel=color,
                    ),
                    MultiContentEntryText(
                        pos=(badge_x, 0),
                        size=(badge_w, self.item_h),
                        font=0,
                        flags=flags_l,
                        text=col_prefix + "(" if col_prefix else "(",
                        color=color,
                        color_sel=color,
                    ),
                    MultiContentEntryText(
                        pos=(badge_x, 0),
                        size=(badge_w, self.item_h),
                        font=0,
                        flags=flags_c,
                        text=col_prefix + "\u221e" if col_prefix else "\u221e",
                        color=color,
                        color_sel=color,
                    ),
                    MultiContentEntryText(
                        pos=(badge_x, 0),
                        size=(badge_w, self.item_h),
                        font=0,
                        flags=flags_r,
                        text=col_prefix + ")" if col_prefix else ")",
                        color=color,
                        color_sel=color,
                    ),
                ]
            if right_txt:
                res.append(
                    MultiContentEntryText(
                        pos=(self.list_w - self.right_w - 10, 0),
                        size=(self.right_w, self.item_h),
                        font=0,
                        flags=flags_r,
                        text=disp_right,
                        color=color,
                        color_sel=color,
                    )
                )
            return res

        if right_txt:
            return [
                (left_txt, payload),
                MultiContentEntryText(
                    pos=(10, 0),
                    size=(left_w, self.item_h),
                    font=0,
                    flags=flags_l,
                    text=disp_left,
                    color=color,
                    color_sel=color,
                ),
                MultiContentEntryText(
                    pos=(self.list_w - self.right_w - 10, 0),
                    size=(self.right_w, self.item_h),
                    font=0,
                    flags=flags_r,
                    text=disp_right,
                    color=color,
                    color_sel=color,
                ),
            ]
        return [
            (left_txt, payload),
            MultiContentEntryText(
                pos=(10, 0),
                size=(left_w, self.item_h),
                font=0,
                flags=flags_l,
                text=disp_left,
                color=color,
                color_sel=color,
            ),
        ]

    def _build_cancel_entries(self):
        if not self.cancel_timers:
            return []
        cur_t = self.cancel_timers[self.cancel_idx]
        return [
            self._make_entry(
                self._format_cancel_row_text(),
                "",
                0x00FFCC33,
                ("DELETE", cur_t),
            )
        ]

    def _build_base_entries(self, blink_hide=False):
        entries = []
        for it in self.base_items:
            left_txt, right_txt, color, payload = it[0], it[1], it[2], it[3]
            blink_spec = it[4] if len(it) >= 5 else ""
            if isinstance(blink_spec, tuple) and len(blink_spec) == 2 and blink_spec[0] == "INF":
                entries.append(
                    self._make_entry(
                        left_txt,
                        right_txt,
                        color,
                        payload,
                        alt_badge=blink_spec[1],
                        blink_hide=blink_hide,
                    )
                )
            else:
                disp_left = left_txt + (blink_spec if (blink_spec and not blink_hide) else "")
                entries.append(self._make_entry(disp_left, right_txt, color, payload))
        return entries

    def _noop(self):
        pass

    def _on_lr_up(self):
        self._lr_locked = False

    def _update_focus(self):
        self._lr_locked = False
        try:
            if self.cancel_timers:
                self["cancel_list"].selectionEnabled(1 if self.focus_cancel else 0)
                self["list"].selectionEnabled(0 if self.focus_cancel else 1)
            else:
                self["list"].selectionEnabled(1)
        except Exception:
            pass
        self._reset_rec_status_cycle()
        self._update_status_bar()

    def _rotate_cancel(self, delta):
        if not self.focus_cancel or len(self.cancel_timers) <= 1:
            return
        # Ochrana proti dvojitemu spusteni (repeat / uvolneni klavesy / zakmit ovladace)
        now_m = time.monotonic()
        if self._lr_locked and (now_m - self._last_rotate_ts) < 0.45:
            return
        if (now_m - self._last_rotate_ts) < 0.22:
            return
        self._lr_locked = True
        self._last_rotate_ts = now_m
        try:
            self.cancel_idx = (self.cancel_idx + delta) % len(self.cancel_timers)
            self["cancel_list"].setList(self._build_cancel_entries())
            self["cancel_list"].moveToIndex(0)
        except Exception:
            pass
        self._reset_rec_status_cycle()
        self._update_status_bar()

    def keyUp(self):
        if not self.base_items:
            return
        if not self.cancel_timers:
            self["list"].up()
            self._reset_rec_status_cycle()
            self._update_status_bar()
            return
        if self.focus_cancel:
            self.focus_cancel = False
            self["list"].moveToIndex(len(self.base_items) - 1)
            self._update_focus()
        else:
            if self["list"].getSelectedIndex() == 0:
                self.focus_cancel = True
                self._update_focus()
            else:
                self["list"].up()
                self._reset_rec_status_cycle()
                self._update_status_bar()

    def keyDown(self):
        if not self.base_items:
            return
        if not self.cancel_timers:
            self["list"].down()
            self._reset_rec_status_cycle()
            self._update_status_bar()
            return
        if self.focus_cancel:
            self.focus_cancel = False
            self["list"].moveToIndex(0)
            self._update_focus()
        else:
            if self["list"].getSelectedIndex() >= len(self.base_items) - 1:
                self.focus_cancel = True
                self._update_focus()
            else:
                self["list"].down()
                self._reset_rec_status_cycle()
                self._update_status_bar()

    def keyLeft(self):
        self._rotate_cancel(-1)

    def keyRight(self):
        self._rotate_cancel(1)

    def keyOk(self):
        if self.focus_cancel and self.cancel_timers:
            cur = self["cancel_list"].getCurrent()
        else:
            cur = self["list"].getCurrent()
            rec_spec = self._get_selected_recording_spec()
            if cur and rec_spec is not None:
                left_txt, (action, payload) = cur[0]
                if action == "LOCAL":
                    self.close((left_txt, ("STOP_GO_LOCAL", rec_spec)))
                    return
                if action == "BOX":
                    self.close((left_txt, ("STOP_GO_BOX", (payload, rec_spec))))
                    return
        if cur:
            self.close(cur[0])

    def keyGreen(self):
        if self.stream_only:
            return
        if self.focus_cancel and self.cancel_timers:
            return
        cur = self["list"].getCurrent()
        if not cur:
            return
        left_txt, (action, payload) = cur[0]
        if action == "LOCAL":
            self.close((left_txt, ("ZAP_LOCAL", None)))
        elif action == "BOX":
            self.close((left_txt, ("ZAP_BOX", payload)))

    def keyPlay(self):
        if self.stream_only:
            return
        if self.focus_cancel and self.cancel_timers:
            t = self.cancel_timers[self.cancel_idx]
            if not t.get("is_local") and t.get("box"):
                is_rec = _is_timer_recording_now(t)
                if is_rec and t.get("sref"):
                    spec = {
                        "mode": "REC",
                        "sname": t.get("sname", ""),
                        "ename": t.get("name", ""),
                        "raw_sref": t.get("sref", ""),
                    }
                    self.close(("Stream", ("STREAM_BOX", (t["box"], spec))))
            return
        cur = self["list"].getCurrent()
        if not cur:
            return
        left_txt, (action, payload) = cur[0]
        if action == "BOX" and payload:
            idx = self["list"].getSelectedIndex()
            spec = (
                self.base_items[idx][5]
                if (
                    idx is not None
                    and 0 <= idx < len(self.base_items)
                    and len(self.base_items[idx]) >= 6
                )
                else None
            )
            self.close((left_txt, ("STREAM_BOX", (payload, spec))))
        elif action == "LOCAL":
            self.session.open(
                MessageBox,
                "Stream kann nur von einer entfernten Box gestartet werden.",
                MessageBox.TYPE_INFO,
                timeout=3,
            )

    def keyBlue(self):
        self.close(("Update plugin", ("UPDATE_PLUGIN", None)))

    def keyCancel(self):
        self.close(None)


class ResumePlaybackPromptScreen(Screen):
    # Prekryvny dotaz na pokracovani prehravani: Ano na 1. radku (vychozi), Ne pod nim na 2. radku
    def __init__(self, session, time_info_txt="", title_sub=""):
        Screen.__init__(self, session)
        self.setTitle("")

        desktop_w = 1920
        desktop_h = 1080
        try:
            sz = getDesktop(0).size()
            desktop_w = sz.width()
            desktop_h = sz.height()
        except Exception:
            pass

        is_fhd = desktop_w >= 1920
        if is_fhd:
            box_w = 960
            pad_x, pad_y = 36, 26
            title_h, title_font = 48, 34
            sub_h, sub_font = 40, 27
            sep_h = 2
            item_h, item_font = 58, 34
            hint_gap, hint_h, hint_font = 16, 34, 24
        else:
            box_w = 680
            pad_x, pad_y = 24, 18
            title_h, title_font = 36, 24
            sub_h, sub_font = 30, 19
            sep_h = 1
            item_h, item_font = 42, 24
            hint_gap, hint_h, hint_font = 12, 26, 17

        inner_w = box_w - (2 * pad_x)
        title_y = pad_y
        sub_y = title_y + title_h + 4
        sep_y = sub_y + sub_h + 12
        list_y = sep_y + sep_h + 14
        list_h = 2 * item_h
        hint_y = list_y + list_h + hint_gap
        box_h = hint_y + hint_h + pad_y

        pos_x = max(20, (desktop_w - box_w) // 2)
        pos_y = max(20, (desktop_h - box_h) // 2)

        self.skin = (
            '<screen name="ResumePlaybackPromptScreen" position="%d,%d" size="%d,%d" title="" flags="wfNoBorder" backgroundColor="#00ffcc33">'
            '<eLabel position="2,2" size="%d,%d" backgroundColor="#12080808" zPosition="0" />'
            '<widget source="title_lbl" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00ffcc33" backgroundColor="#12080808" transparent="1" halign="center" valign="center" noWrap="1" zPosition="2" />'
            '<widget source="sub_lbl" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00cccccc" backgroundColor="#12080808" transparent="1" halign="center" valign="center" noWrap="1" zPosition="2" />'
            '<eLabel position="%d,%d" size="%d,%d" backgroundColor="#00444444" zPosition="2" />'
            '<widget name="list" position="%d,%d" size="%d,%d" font="Regular;%d" itemHeight="%d" backgroundColor="#12080808" transparent="1" scrollbarMode="showNever" enableWrapAround="1" zPosition="2" />'
            '<widget source="hint_lbl" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00aaaaaa" backgroundColor="#12080808" transparent="1" halign="center" valign="center" noWrap="1" zPosition="2" />'
            "</screen>"
        ) % (
            pos_x, pos_y, box_w, box_h,
            box_w - 4, box_h - 4,
            pad_x, title_y, inner_w, title_h, title_font,
            pad_x, sub_y, inner_w, sub_h, sub_font,
            pad_x, sep_y, inner_w, sep_h,
            pad_x, list_y, inner_w, list_h, item_font, item_h,
            pad_x, hint_y, inner_w, hint_h, hint_font,
        )

        self["title_lbl"] = StaticText("Wiedergabe dort fortsetzen, wo Sie aufgehört haben?")
        sub_parts = []
        if title_sub:
            sub_parts.append(str(title_sub))
        if time_info_txt:
            sub_parts.append("(%s)" % str(time_info_txt))
        self["sub_lbl"] = StaticText("  ".join(sub_parts))
        self["hint_lbl"] = StaticText("OK = bestätigen   |   EXIT = zurück")

        flags = RT_HALIGN_CENTER | RT_VALIGN_CENTER
        mc_entries = [
            [
                True,
                MultiContentEntryText(
                    pos=(10, 0),
                    size=(inner_w - 20, item_h),
                    font=0,
                    flags=flags,
                    text="Ja",
                    color=0x0055FF55,
                    color_sel=0x0055FF55,
                ),
            ],
            [
                False,
                MultiContentEntryText(
                    pos=(10, 0),
                    size=(inner_w - 20, item_h),
                    font=0,
                    flags=flags,
                    text="Nein",
                    color=0x00FFFFFF,
                    color_sel=0x00FFFFFF,
                ),
            ],
        ]
        self["list"] = MenuList(
            mc_entries,
            enableWrapAround=True,
            content=eListboxPythonMultiContent,
        )
        self["list"].l.setFont(0, gFont("Regular", item_font))
        self["list"].l.setItemHeight(item_h)

        self["actions"] = ActionMap(
            ["OkCancelActions", "DirectionActions", "ColorActions"],
            {
                "ok": self.keyOk,
                "green": self.keyYes,
                "cancel": self.keyCancel,
                "red": self.keyCancel,
                "up": self.keyUp,
                "down": self.keyDown,
            },
            -2,
        )
        self.onLayoutFinish.append(self._select_default_yes)

    def _select_default_yes(self):
        try:
            self["list"].moveToIndex(0)
        except Exception:
            pass

    def keyUp(self):
        try:
            self["list"].up()
        except Exception:
            pass

    def keyDown(self):
        try:
            self["list"].down()
        except Exception:
            pass

    def keyYes(self):
        self.close(True)

    def keyOk(self):
        cur = self["list"].getCurrent()
        if cur is not None:
            self.close(bool(cur[0]))
        else:
            self.close(True)

    def keyCancel(self):
        self.close(None)


class AudioTrackSelectScreen(Screen):
    # Prekryvne okno pro rucni vyber zvukove stopy (zlute tlacitko / AUDIO v prehravaci)
    def __init__(self, session, tracks, current_idx=-1):
        Screen.__init__(self, session)
        self.setTitle("")
        self.tracks = list(tracks or [])
        self._init_idx = 0
        for pos, tr in enumerate(self.tracks):
            if int(tr.get("index", -1)) == int(current_idx):
                self._init_idx = pos
                break

        desktop_w = 1920
        desktop_h = 1080
        try:
            sz = getDesktop(0).size()
            desktop_w = sz.width()
            desktop_h = sz.height()
        except Exception:
            pass

        is_fhd = desktop_w >= 1920
        visible_rows = max(2, min(8, len(self.tracks)))
        if is_fhd:
            win_w = 820
            pad_x = 30
            bar_h, sep_h = 62, 2
            title_font = 32
            font_sz = 30
            item_h = 52
            hint_font = 22
            hint_h = 38
            gap_top, gap_bot, pad_bot = 12, 12, 10
        else:
            win_w = 580
            pad_x = 20
            bar_h, sep_h = 44, 1
            title_font = 22
            font_sz = 21
            item_h = 38
            hint_font = 16
            hint_h = 28
            gap_top, gap_bot, pad_bot = 8, 8, 8

        list_y = bar_h + sep_h + gap_top
        list_h = visible_rows * item_h
        sep2_y = list_y + list_h + gap_bot
        hint_y = sep2_y + sep_h + 4
        win_h = hint_y + hint_h + pad_bot
        pos_x = max(20, (desktop_w - win_w) // 2)
        pos_y = max(20, (desktop_h - win_h) // 2)
        inner_w = win_w - (2 * pad_x)

        self.skin = (
            '<screen name="AudioTrackSelectScreen" position="%d,%d" size="%d,%d" title="" flags="wfNoBorder" backgroundColor="#18000000">'
            '<eLabel position="0,0" size="%d,%d" backgroundColor="#0c181818" zPosition="0" />'
            '<eLabel position="0,%d" size="%d,%d" backgroundColor="#003c3c3c" zPosition="1" />'
            '<widget source="title_lbl" render="Label" position="%d,0" size="%d,%d" font="Regular;%d" foregroundColor="#00ffcc33" backgroundColor="#0c181818" transparent="1" valign="center" noWrap="1" zPosition="2" />'
            '<widget name="list" position="%d,%d" size="%d,%d" font="Regular;%d" itemHeight="%d" backgroundColor="#18000000" transparent="1" scrollbarMode="showOnDemand" enableWrapAround="1" />'
            '<eLabel position="%d,%d" size="%d,%d" backgroundColor="#003c3c3c" zPosition="1" />'
            '<widget source="hint_lbl" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00aaaaaa" backgroundColor="#18000000" transparent="1" halign="center" valign="center" noWrap="1" />'
            "</screen>"
        ) % (
            pos_x, pos_y, win_w, win_h,
            win_w, bar_h,
            bar_h, win_w, sep_h,
            pad_x, inner_w, bar_h, title_font,
            pad_x, list_y, inner_w, list_h, font_sz, item_h,
            pad_x, sep2_y, inner_w, sep_h,
            pad_x, hint_y, inner_w, hint_h, hint_font,
        )

        self["title_lbl"] = StaticText("Tonspur wählen:")
        self["hint_lbl"] = StaticText("OK = Tonspur wählen   |   EXIT = abbrechen")

        flags = RT_HALIGN_LEFT | RT_VALIGN_CENTER
        mc_entries = []
        for pos, tr in enumerate(self.tracks):
            t_idx = int(tr.get("index", pos))
            t_lang = str(tr.get("lang") or "").strip() or "Unbekannt"
            t_desc = str(tr.get("desc") or "").strip()
            lbl = "%d.  %s" % (pos + 1, t_lang)
            if t_desc:
                lbl += "  (%s)" % t_desc
            is_cur = (t_idx == int(current_idx))
            col = 0x00FFDD33 if is_cur else 0x00FFFFFF
            mc_entries.append(
                [
                    (t_idx, lbl),
                    MultiContentEntryText(
                        pos=(10, 0),
                        size=(inner_w - 20, item_h),
                        font=0,
                        flags=flags,
                        text=lbl,
                        color=col,
                        color_sel=col,
                    ),
                ]
            )

        self["list"] = MenuList(
            mc_entries,
            enableWrapAround=True,
            content=eListboxPythonMultiContent,
        )
        self["list"].l.setFont(0, gFont("Regular", font_sz))
        self["list"].l.setItemHeight(item_h)

        self["actions"] = ActionMap(
            ["OkCancelActions", "ColorActions", "DirectionActions"],
            {
                "ok": self.keyOk,
                "green": self.keyOk,
                "cancel": self.keyCancel,
                "red": self.keyCancel,
                "yellow": self.keyCancel,
                "up": self.keyUp,
                "down": self.keyDown,
            },
            -2,
        )
        self.onLayoutFinish.append(self._select_initial)

    def _select_initial(self):
        try:
            if self.tracks and 0 <= self._init_idx < len(self.tracks):
                self["list"].moveToIndex(self._init_idx)
        except Exception:
            pass

    def keyUp(self):
        try:
            self["list"].up()
        except Exception:
            pass

    def keyDown(self):
        try:
            self["list"].down()
        except Exception:
            pass

    def keyOk(self):
        cur = self["list"].getCurrent()
        if cur and isinstance(cur[0], tuple):
            self.close(cur[0])
        else:
            self.close(None)

    def keyCancel(self):
        self.close(None)



# --- Nativni OpenATV MoviePlayer pro dokoncene nahravky (stabilni posun, zvuk i titulky) ---
try:
    from Screens.InfoBar import MoviePlayer as _E2MoviePlayer
except Exception:
    _E2MoviePlayer = None


if _E2MoviePlayer is not None:
    class RT499NativeMoviePlayer(_E2MoviePlayer):
        def __init__(
            self,
            session,
            service,
            resume_sec=0,
            resume_timer_item=None,
            resume_ts_path="",
        ):
            self._rt499_resume_target_sec = max(0, int(resume_sec or 0))
            self._rt499_resume_applied = (self._rt499_resume_target_sec <= 0)
            self._rt499_resume_timer_item = resume_timer_item
            self._rt499_resume_ts_path = str(resume_ts_path or "")
            self._rt499_resume_saved = False
            self._rt499_resume_timer = None
            self._rt499_pos_track_timer = None
            self._rt499_resume_tries = 0
            self._rt499_resume_seek_sent = False
            self._rt499_last_valid_pos_s = -1
            self._rt499_last_valid_len_s = -1
            _E2MoviePlayer.__init__(self, session, service)
            self.skinName = ["MoviePlayer", "InfoBar"]
            self.onClose.append(self._rt499_on_close)
            self._rt499_start_pos_tracker()
            if not self._rt499_resume_applied:
                self._rt499_schedule_resume_seek(600)

        def _rt499_stop_resume_timer(self):
            if self._rt499_resume_timer is not None:
                try:
                    self._rt499_resume_timer.stop()
                except Exception:
                    pass
                self._rt499_resume_timer = None

        def _rt499_stop_pos_tracker(self):
            if self._rt499_pos_track_timer is not None:
                try:
                    self._rt499_pos_track_timer.stop()
                except Exception:
                    pass
                self._rt499_pos_track_timer = None

        def _rt499_start_pos_tracker(self):
            self._rt499_stop_pos_tracker()
            try:
                self._rt499_pos_track_timer = eTimer()
                self._rt499_pos_track_timer.callback.append(self._rt499_poll_pos)
                self._rt499_pos_track_timer.start(1000, False)
            except Exception:
                self._rt499_pos_track_timer = None

        def _rt499_read_pos_len(self):
            pos_s = -1
            len_s = -1
            try:
                cur_srv = self.session.nav.getCurrentService()
                seek = cur_srv.seek() if cur_srv else None
                if seek is not None:
                    pos_r = seek.getPlayPosition()
                    len_r = seek.getLength()
                    if pos_r and pos_r[0] == 0 and pos_r[1] >= 0:
                        pos_s = int(pos_r[1] // 90000)
                    if len_r and len_r[0] == 0 and len_r[1] > 0:
                        len_s = int(len_r[1] // 90000)
            except Exception:
                pass
            return pos_s, len_s

        def _rt499_poll_pos(self):
            if self._rt499_resume_saved:
                return
            pos_s, len_s = self._rt499_read_pos_len()
            if len_s > 0:
                self._rt499_last_valid_len_s = len_s
            # Pokud jeste nebyl dokoncen resume skok, neprepisujeme posledni pozici nulou ze startu
            if pos_s >= 0:
                if self._rt499_resume_applied or pos_s >= 5:
                    self._rt499_last_valid_pos_s = pos_s

        def _rt499_schedule_resume_seek(self, delay_ms=500):
            self._rt499_stop_resume_timer()
            try:
                self._rt499_resume_timer = eTimer()
                self._rt499_resume_timer.callback.append(self._rt499_try_resume_seek)
                self._rt499_resume_timer.start(int(delay_ms), True)
            except Exception:
                self._rt499_resume_timer = None

        def _rt499_try_resume_seek(self):
            self._rt499_stop_resume_timer()
            if self._rt499_resume_applied or self._rt499_resume_target_sec <= 0:
                return
            self._rt499_resume_tries += 1
            try:
                cur_srv = self.session.nav.getCurrentService()
                seek = cur_srv.seek() if cur_srv else None
                if seek is not None:
                    pos_s, len_s = self._rt499_read_pos_len()
                    target_s = int(self._rt499_resume_target_sec)
                    if len_s > 5:
                        target_s = max(0, min(len_s - 5, target_s))
                    # Overeni, zda uz skok sedl k cilove pozici
                    if self._rt499_resume_seek_sent and pos_s >= 0 and abs(pos_s - target_s) <= 15:
                        self._rt499_resume_applied = True
                        self._rt499_last_valid_pos_s = pos_s
                        return
                    # Pockame, az prehravac opravdu bezi (ma delku nebo bezi cas), pak skocime
                    ready = (pos_s >= 0 and (len_s > 0 or pos_s > 0 or self._rt499_resume_tries >= 4))
                    if ready:
                        did_seek = False
                        if hasattr(seek, "seekTo"):
                            try:
                                seek.seekTo(int(target_s) * 90000)
                                did_seek = True
                            except Exception:
                                did_seek = False
                        if not did_seek and pos_s >= 0:
                            delta = int(target_s - pos_s)
                            if delta != 0:
                                direction = 1 if delta >= 0 else -1
                                seek.seekRelative(direction, abs(delta) * 90000)
                                did_seek = True
                        if did_seek:
                            self._rt499_resume_seek_sent = True
                            if self._rt499_resume_tries < 16:
                                self._rt499_schedule_resume_seek(700)
                            else:
                                self._rt499_resume_applied = True
                            return
            except Exception:
                pass
            if self._rt499_resume_tries < 16:
                self._rt499_schedule_resume_seek(500)
            else:
                self._rt499_resume_applied = True

        def _rt499_save_resume(self, finished=False):
            if self._rt499_resume_saved or self._rt499_resume_timer_item is None:
                return
            pos_s, len_s = self._rt499_read_pos_len()
            if pos_s < 0 or (pos_s == 0 and self._rt499_last_valid_pos_s > 5):
                pos_s = self._rt499_last_valid_pos_s
            if len_s <= 0 and self._rt499_last_valid_len_s > 0:
                len_s = self._rt499_last_valid_len_s
            if len_s <= 0:
                try:
                    b_ts = int(self._rt499_resume_timer_item.get("begin") or 0)
                    e_ts = int(self._rt499_resume_timer_item.get("end") or 0)
                    if b_ts > 0 and e_ts > b_ts:
                        len_s = e_ts - b_ts
                except Exception:
                    pass
            if (
                not finished
                and not self._rt499_resume_applied
                and self._rt499_resume_target_sec > 0
                and pos_s < 5
            ):
                self._rt499_resume_saved = True
                return
            self._rt499_resume_saved = True
            try:
                _store_rec_resume_for_timer(
                    self._rt499_resume_timer_item,
                    max(0, pos_s),
                    max(0, len_s),
                    finished=bool(finished),
                    resolved_ts_path=self._rt499_resume_ts_path,
                )
            except Exception:
                pass

        def _rt499_on_close(self):
            self._rt499_stop_resume_timer()
            self._rt499_stop_pos_tracker()
            self._rt499_save_resume(finished=False)

        def leavePlayer(self):
            # Prime ukonceni zpet do pluginu bez systemoveho dotazu na smazani nahravky
            self._rt499_stop_resume_timer()
            self._rt499_stop_pos_tracker()
            self._rt499_save_resume(finished=False)
            self.close()

        def doEofInternal(self, playing):
            self._rt499_stop_resume_timer()
            self._rt499_stop_pos_tracker()
            self._rt499_save_resume(finished=True)
            self.close()
else:
    RT499NativeMoviePlayer = None


class RemoteStreamPlayerScreen(Screen):
    def __init__(
        self,
        session,
        stream_url,
        target_sref,
        title_txt,
        is_file_stream=False,
        is_recording=False,
        stream_box=None,
        guard_recording=False,
        epg_begin=0,
        epg_end=0,
        title_prefix="",
        bouquet_items=None,
        bouquet_title="",
        is_remote_rec=False,
        resume_sec=0,
        resume_timer_item=None,
        resume_ts_path="",
    ):
        Screen.__init__(self, session)
        self.setTitle("")
        self.stream_url = str(stream_url or "")
        self.target_sref = str(target_sref or "")
        self.title_txt = str(title_txt or "STREAM")
        self.is_file_stream = bool(is_file_stream)
        self.is_recording = bool(is_recording)
        self._is_remote_rec = bool(is_remote_rec and not is_recording)
        self._remote_rec_started_m = time.monotonic() if self._is_remote_rec else 0.0
        self.old_service = None
        self._restored = False
        self._playback_started = False
        self._eof_handled = False
        self._eof_overrun_ticks = 0
        self._eof_stall_ticks = 0
        self._seek_guard_until = 0.0
        self._last_play_pos_s = -1
        self._last_valid_pos_s = -1
        self._last_play_len_s = -1
        self._resume_target_sec = max(0, int(resume_sec or 0))
        self._resume_applied = (self._resume_target_sec <= 0)
        self._resume_timer_item = resume_timer_item if isinstance(resume_timer_item, dict) else None
        self._resume_ts_path = str(resume_ts_path or "")
        self._resume_saved = False
        self._resume_seek_timer = None
        self._resume_seek_ticks = 0
        self._event_tracker = None
        self._bar_visible = True
        self._paused = False
        self._hide_timer = None
        self._pos_timer = None
        self._seek_commit_timer = None
        self._post_seek_timer = None
        self._pending_seek_sec = 0
        self.stream_box = stream_box
        self.guard_recording = bool(guard_recording and stream_box is not None and not is_recording)
        self._rec_guard_timer = None
        self._rec_guard_ticks = 0
        self._rec_guard_triggered = False
        self._epg_begin = int(epg_begin or 0)
        self._epg_end = int(epg_end or 0)
        self._title_prefix = str(title_prefix or '').strip()
        self._bouquet_items = list(bouquet_items) if bouquet_items else []
        self._bouquet_title = str(bouquet_title or '').strip()
        self._bouquet_open = False
        self._bouquet_dlg = None
        self._rec_dialog_open = False
        self._switch_poll_timer = None
        self._switch_gen = 0
        self._zap_debounce_timer = None
        self._pending_zap_idx = None
        self._pending_zap_ch = None
        self._play_delay_timer = None
        self._retry_check_timer = None
        self._stream_retry_count = 0
        self._stream_gen = 0
        self._audio_check_timer = None
        self._audio_auto_applied = False
        self._audio_check_ticks = 0
        self._remote_audio_pref = None
        self._remote_audio_done = True

        desktop_w = 1920
        desktop_h = 1080
        try:
            sz = getDesktop(0).size()
            desktop_w = sz.width()
            desktop_h = sz.height()
        except Exception:
            pass

        is_fhd = desktop_w >= 1920
        if is_fhd:
            bar_x, bar_y, bar_w, bar_h = 120, max(20, desktop_h - 170), max(600, desktop_w - 240), 120
            pad_x = 30
            time_w = 500 if self.is_recording else 250
            title_y, title_h, title_font = bar_y + 12, 48, 34
            hint_y, hint_h, hint_font = bar_y + 68, 38, 24 if self.is_recording else 26
            prog_h, prog_gap = 8, 2
        else:
            bar_x, bar_y, bar_w, bar_h = 70, max(20, desktop_h - 125), max(400, desktop_w - 140), 92
            pad_x = 20
            time_w = 360 if self.is_recording else 185
            title_y, title_h, title_font = bar_y + 10, 36, 24
            hint_y, hint_h, hint_font = bar_y + 50, 30, 17 if self.is_recording else 18
            prog_h, prog_gap = 6, 2

        prog_y = max(4, bar_y - prog_h - prog_gap)
        self._prog_bar_w = int(bar_w)
        self._prog_bar_h = int(prog_h)
        self._prog_ratio = 0.0
        self._prog_has_track = bool(self.is_recording)

        inner_w = bar_w - (2 * pad_x)
        time_x = bar_x + pad_x + inner_w - time_w
        rec_dot_sz = 18 if is_fhd else 13
        rec_lbl_w = 90 if is_fhd else 66
        rec_gap = 8 if is_fhd else 6
        rec_time_gap = 14 if is_fhd else 10
        rec_lbl_x = time_x - rec_lbl_w - rec_time_gap
        rec_dot_x = rec_lbl_x - rec_dot_sz - rec_gap
        rec_dot_y = title_y + max(0, (title_h - rec_dot_sz) // 2)
        if self.is_recording:
            title_w = (inner_w - time_w - 16) if time_w else inner_w
            rec_widget_xml = ""
        else:
            title_w = max(200, (rec_dot_x - (16 if is_fhd else 12)) - (bar_x + pad_x))
            rec_widget_xml = (
                '<widget name="rec_dot" position="%d,%d" size="%d,%d" backgroundColor="#00ff3333" zPosition="2" />'
                '<widget name="rec_lbl" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00ff3333" backgroundColor="#18000000" transparent="1" halign="left" valign="center" noWrap="1" zPosition="2" />'
            ) % (
                rec_dot_x,
                rec_dot_y,
                rec_dot_sz,
                rec_dot_sz,
                rec_lbl_x,
                title_y,
                rec_lbl_w,
                title_h,
                title_font,
            )
        time_widget_xml = (
            '<widget name="stream_time" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00ffffff" backgroundColor="#18000000" transparent="1" halign="right" valign="center" noWrap="1" zPosition="2" />'
            % (time_x, title_y, time_w, title_h, title_font)
        )

        self.skin = (
            '<screen name="RemoteStreamPlayerScreen" position="0,0" size="%d,%d" title="" flags="wfNoBorder" backgroundColor="#ff000000">'
            '<widget name="prog_bg" position="%d,%d" size="%d,%d" backgroundColor="#18383838" zPosition="2" />'
            '<widget name="prog_fill" position="%d,%d" size="1,%d" backgroundColor="#00ffcc33" zPosition="3" />'
            '<widget name="bar_bg" position="%d,%d" size="%d,%d" backgroundColor="#18000000" zPosition="1" />'
            '<widget name="stream_title" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00ffcc33" backgroundColor="#18000000" transparent="1" valign="center" noWrap="1" zPosition="2" />'
            "%s"
            "%s"
            '<widget name="stream_hint" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00cccccc" backgroundColor="#18000000" transparent="1" valign="center" noWrap="1" zPosition="2" />'
            "</screen>"
        ) % (
            desktop_w,
            desktop_h,
            bar_x,
            prog_y,
            bar_w,
            prog_h,
            bar_x,
            prog_y,
            prog_h,
            bar_x,
            bar_y,
            bar_w,
            bar_h,
            bar_x + pad_x,
            title_y,
            title_w,
            title_h,
            title_font,
            rec_widget_xml,
            time_widget_xml,
            bar_x + pad_x,
            hint_y,
            inner_w,
            hint_h,
            hint_font,
        )

        self["prog_bg"] = Label("")
        self["prog_fill"] = Label("")
        self["bar_bg"] = Label("")
        self["stream_title"] = Label(self.title_txt)
        if not self.is_recording:
            self["rec_dot"] = Label("")
            self["rec_lbl"] = Label("REC")
        self["stream_time"] = Label("")
        if self.is_recording:
            self["stream_hint"] = Label("OK/INFO = Leiste | PLAY/PAUSE | ±30s/±1m | GELB = Ton | 1/3 4/6 7/9 | EXIT")
        else:
            self["stream_hint"] = Label(
                "OK/INFO = Leiste | PFEILE = Liste | P+/P- = Sender | REC = Aufnahme | GELB = Ton | EXIT"
                if self._bouquet_items
                else "OK / INFO = Leiste  |  GELB = Ton  |  EXIT / STOP = zurück zum TV"
            )

        action_map_dict = {
            "ok": self.keyOk,
            "info": self.keyToggleBar,
            "yellow": self.keyAudioSelect,
            "audioSelection": self.keyAudioSelect,
            "cancel": self.keyExit,
            "stop": self.keyExit,
            "leavePlayer": self.keyExit,
            "instantRecord": self.keyRecord,
            "timerAdd": self.keyRecord,
            "record": self.keyRecord,
        }
        action_contexts = [
            "OkCancelActions",
            "ColorActions",
            "InfobarAudioSelectionActions",
            "MediaPlayerActions",
            "MoviePlayerActions",
            "EPGSelectActions",
            "InfobarInstantRecord",
        ]
        if self.is_recording:
            # Oddelena ActionMap (-3) pro smerove sipky vcetne *Up, aby InfobarSeekActions neodpalil druhy skok pri uvolneni klavesy
            self["dir_actions"] = ActionMap(
                ["DirectionActions"],
                {
                    "left": lambda: self._seek_relative(-30),
                    "right": lambda: self._seek_relative(30),
                    "down": lambda: self._seek_relative(-60),
                    "up": lambda: self._seek_relative(60),
                    "leftUp": self._noop,
                    "rightUp": self._noop,
                    "upUp": self._noop,
                    "downUp": self._noop,
                },
                -3,
            )
            action_contexts.extend(["InfobarSeekActions", "NumberActions"])
            action_map_dict.update(
                {
                    "play": self.keyTogglePause,
                    "playpauseService": self.keyTogglePause,
                    "pauseService": self.keyTogglePause,
                    "unPauseService": self.keyTogglePause,
                    "1": lambda: self._queue_number_seek(-1, "selfdefined_13", 15),
                    "3": lambda: self._queue_number_seek(1, "selfdefined_13", 15),
                    "4": lambda: self._queue_number_seek(-1, "selfdefined_46", 60),
                    "6": lambda: self._queue_number_seek(1, "selfdefined_46", 60),
                    "7": lambda: self._queue_number_seek(-1, "selfdefined_79", 300),
                    "9": lambda: self._queue_number_seek(1, "selfdefined_79", 300),
                }
            )
        else:
            action_contexts.append("ChannelSelectBaseActions")
            action_map_dict.update(
                {
                    "nextBouquet": self.keyChannelNext,
                    "prevBouquet": self.keyChannelPrev,
                }
            )
            if self._bouquet_items and self.stream_box is not None:
                action_contexts.append("DirectionActions")
                action_map_dict.update(
                    {
                        "up": self.keyOpenBouquet,
                        "down": self.keyOpenBouquet,
                        "left": self.keyOpenBouquet,
                        "right": self.keyOpenBouquet,
                        "upUp": self._noop,
                        "downUp": self._noop,
                        "leftUp": self._noop,
                        "rightUp": self._noop,
                    }
                )

        self["actions"] = ActionMap(action_contexts, action_map_dict, -2)

        try:
            from Components.ServiceEventTracker import ServiceEventTracker
            from enigma import iPlayableService

            ev_map = {
                iPlayableService.evUpdatedInfo: self._on_service_info_updated,
                iPlayableService.evStart: self._on_service_info_updated,
            }
            if self.is_recording:
                ev_map[iPlayableService.evEOF] = self._on_recording_eof
            self._event_tracker = ServiceEventTracker(
                screen=self,
                eventmap=ev_map,
            )
        except Exception:
            self._event_tracker = None

        self.onLayoutFinish.append(self._refresh_progress_bar)
        self.onLayoutFinish.append(self._update_remote_rec_badge)
        self.onFirstExecBegin.append(self._start_stream)
        self.onClose.append(self._restore_old_service)

    def _bar_widgets(self):
        return ("bar_bg", "stream_title", "stream_time", "stream_hint")

    def _set_progress_ratio(self, ratio, visible=True):
        try:
            r = max(0.0, min(1.0, float(ratio or 0.0)))
        except Exception:
            r = 0.0
        self._prog_ratio = r
        self._prog_has_track = bool(visible)
        self._refresh_progress_bar()

    def _refresh_progress_bar(self):
        show_track = bool(self._bar_visible and self._prog_has_track)
        try:
            bg = self["prog_bg"]
            fill = self["prog_fill"]
            if not show_track:
                bg.hide()
                fill.hide()
                return
            bg.show()
            fill_w = int(round(self._prog_bar_w * self._prog_ratio))
            if fill_w <= 0:
                fill.hide()
            else:
                fill_w = min(self._prog_bar_w, max(1, fill_w))
                if fill.instance is not None:
                    fill.instance.resize(eSize(fill_w, self._prog_bar_h))
                fill.show()
        except Exception:
            pass

    def _update_remote_rec_badge(self):
        if self.is_recording:
            return
        if (
            self._is_remote_rec
            and self.stream_box is not None
            and (time.monotonic() - self._remote_rec_started_m) >= 15.0
        ):
            try:
                if get_remote_recording_info(self.stream_box)[0] == 0:
                    self._is_remote_rec = False
            except Exception:
                pass
        show_rec = bool(self._is_remote_rec and self._bar_visible)
        for wname in ("rec_dot", "rec_lbl"):
            try:
                if show_rec:
                    self[wname].show()
                else:
                    self[wname].hide()
            except Exception:
                pass

    def _stop_hide_timer(self):
        if self._hide_timer is not None:
            try:
                self._hide_timer.stop()
            except Exception:
                pass
            self._hide_timer = None

    def _stop_pos_timer(self):
        if self._pos_timer is not None:
            try:
                self._pos_timer.stop()
            except Exception:
                pass
            self._pos_timer = None

    def _stop_seek_commit_timer(self):
        if self._seek_commit_timer is not None:
            try:
                self._seek_commit_timer.stop()
            except Exception:
                pass
            self._seek_commit_timer = None

    def _stop_post_seek_timer(self):
        if self._post_seek_timer is not None:
            try:
                self._post_seek_timer.stop()
            except Exception:
                pass
            self._post_seek_timer = None

    def _get_e2_seek_seconds(self, attr_name, fallback_sec):
        try:
            if hasattr(config, "seek") and hasattr(config.seek, attr_name):
                val = int(getattr(config.seek, attr_name).value)
                if val > 0:
                    return val
        except Exception:
            pass
        return int(fallback_sec)

    def _format_jump_delta(self, delta_sec):
        d = int(delta_sec or 0)
        sign = "+" if d >= 0 else "-"
        a = abs(d)
        m = a // 60
        sec = a % 60
        return "%s%d:%02d" % (sign, m, sec)

    def _restart_hide_timer(self):
        self._stop_hide_timer()
        if self._paused or self._pending_seek_sec != 0:
            return
        try:
            self._hide_timer = eTimer()
            self._hide_timer.callback.append(self._hide_bar)
            self._hide_timer.start(5000, True)
        except Exception:
            self._hide_timer = None

    def _format_pts_sec(self, secs):
        s = max(0, int(secs))
        h = s // 3600
        m = (s % 3600) // 60
        sec = s % 60
        if h > 0:
            return "%d:%02d:%02d" % (h, m, sec)
        return "%02d:%02d" % (m, sec)

    def _on_recording_eof(self):
        if (
            not self.is_recording
            or not self._playback_started
            or self._restored
            or self._eof_handled
        ):
            return
        self._eof_handled = True
        self._save_recording_resume_progress(finished=True)
        self._stop_pos_timer()
        self._restore_old_service()
        self.close()

    def _update_play_time(self):
        if not self.is_recording or self._restored or self._eof_handled:
            return
        pos_s = -1
        len_s = -1
        try:
            cur_srv = self.session.nav.getCurrentService()
            seek = cur_srv.seek() if cur_srv else None
            if seek is not None:
                pos_r = seek.getPlayPosition()
                len_r = seek.getLength()
                pos_s = (pos_r[1] // 90000) if (pos_r and pos_r[0] == 0 and pos_r[1] >= 0) else -1
                len_s = (len_r[1] // 90000) if (len_r and len_r[0] == 0 and len_r[1] > 0) else -1
        except Exception:
            pos_s = -1
            len_s = -1

        if pos_s >= 0:
            self._last_valid_pos_s = pos_s
        if len_s > 0:
            self._last_play_len_s = len_s

        # Pojistka proti dohrani zaznamu bez udalosti evEOF (napr. HTTP stream nebo .ts bez .ap)
        if (
            self._playback_started
            and not self._paused
            and self._pending_seek_sec == 0
            and time.monotonic() >= float(getattr(self, "_seek_guard_until", 0.0))
            and len_s > 5
            and pos_s >= 0
        ):
            if pos_s > len_s:
                self._eof_overrun_ticks += 1
            else:
                self._eof_overrun_ticks = 0
            if pos_s >= (len_s - 2) and pos_s == self._last_play_pos_s:
                self._eof_stall_ticks += 1
            else:
                self._eof_stall_ticks = 0
            self._last_play_pos_s = pos_s
            if self._eof_overrun_ticks >= 2 or self._eof_stall_ticks >= 3:
                self._on_recording_eof()
                return
        else:
            self._eof_overrun_ticks = 0
            self._eof_stall_ticks = 0
            if pos_s >= 0:
                self._last_play_pos_s = pos_s

        if not self._bar_visible:
            return

        txt = ""
        if pos_s >= 0 and len_s > 0:
            disp_pos = min(pos_s, len_s)
            txt = "%s / %s" % (self._format_pts_sec(disp_pos), self._format_pts_sec(len_s))
            target_pos = disp_pos
            if self._pending_seek_sec != 0:
                target_pos = max(0, min(len_s, disp_pos + self._pending_seek_sec))
            self._set_progress_ratio(float(target_pos) / float(len_s), visible=True)
        elif pos_s >= 0:
            txt = self._format_pts_sec(pos_s)
            self._set_progress_ratio(0.0, visible=True)
        else:
            self._set_progress_ratio(0.0, visible=True)
        if self._pending_seek_sec != 0:
            jump_badge = "[%s]  " % self._format_jump_delta(self._pending_seek_sec)
            txt = jump_badge + txt
        elif self._paused:
            txt = "[PAUSE] " + txt
        try:
            self["stream_time"].setText(txt)
        except Exception:
            pass

    def _update_live_epg_info(self):
        if self.is_recording:
            return
        if isinstance(self._pending_zap_ch, dict) and self._pending_zap_ch.get("sref") and self.stream_box is not None:
            ch = self._pending_zap_ch
            ch_sref = str(ch.get("sref") or "").strip()
            ch_sname = str(ch.get("name") or "").strip()
            ch_ename = str(ch.get("ename") or "").strip()
            ch_eb = int(ch.get("ebegin") or 0)
            ch_ed = int(ch.get("edur") or 0)
            ev_name, ev_b, ev_d = _lookup_local_epg_now(ch_sref)
            if ev_name:
                ch_ename = ev_name
            if ev_b > 0 and ev_d > 0:
                ch_eb, ch_ed = ev_b, ev_d
            ch_ee = (ch_eb + ch_ed) if (ch_eb > 0 and ch_ed > 0) else 0
            time_txt = _format_hhmm_range(ch_eb, ch_ee) if (ch_eb > 0 and ch_ee > ch_eb) else ""
            tag = self.stream_box.get("tag", self.stream_box["name"][:2].upper())
            detail = _format_station_event(ch_sname, ch_ename)
            title_txt = ("STREAM [%s]: %s" % (tag, detail)) if detail else ("STREAM [%s]" % tag)
            try:
                self["stream_time"].setText(time_txt)
            except Exception:
                pass
            try:
                self["stream_title"].setText(title_txt)
            except Exception:
                pass
            if ch_eb > 0 and ch_ee > ch_eb:
                now_p = int(time.time())
                self._set_progress_ratio(float(now_p - ch_eb) / float(ch_ee - ch_eb), visible=True)
            else:
                self._set_progress_ratio(0.0, visible=False)
            return

        ev_name, ev_b, ev_d = _lookup_local_epg_now(self.target_sref)
        ev_e = (ev_b + ev_d) if (ev_b > 0 and ev_d > 0) else 0
        prog_b, prog_e = 0, 0
        if ev_b > 0 and ev_e > ev_b:
            time_txt = _format_hhmm_range(ev_b, ev_e)
            prog_b, prog_e = ev_b, ev_e
        elif self._epg_begin > 0 and self._epg_end > self._epg_begin:
            time_txt = _format_hhmm_range(self._epg_begin, self._epg_end)
            prog_b, prog_e = self._epg_begin, self._epg_end
        else:
            time_txt = ""
        if prog_b > 0 and prog_e > prog_b:
            now_l = int(time.time())
            self._set_progress_ratio(float(now_l - prog_b) / float(prog_e - prog_b), visible=True)
        else:
            self._set_progress_ratio(0.0, visible=False)
        try:
            self["stream_time"].setText(time_txt)
        except Exception:
            pass
        if ev_name and self._title_prefix:
            try:
                self["stream_title"].setText("%s - %s" % (self._title_prefix, ev_name))
            except Exception:
                pass
        elif self.title_txt:
            try:
                self["stream_title"].setText(self.title_txt)
            except Exception:
                pass

    def _show_bar(self):
        self._bar_visible = True
        self._update_play_time()
        self._update_live_epg_info()
        for wname in self._bar_widgets():
            try:
                self[wname].show()
            except Exception:
                pass
        self._refresh_progress_bar()
        self._update_remote_rec_badge()
        self._restart_hide_timer()

    def _hide_bar(self):
        self._bar_visible = False
        self._stop_hide_timer()
        for wname in self._bar_widgets():
            try:
                self[wname].hide()
            except Exception:
                pass
        self._refresh_progress_bar()
        self._update_remote_rec_badge()

    def _stop_zap_debounce_timer(self):
        if self._zap_debounce_timer is not None:
            try:
                self._zap_debounce_timer.stop()
            except Exception:
                pass
            self._zap_debounce_timer = None

    def _find_current_bouquet_index(self):
        if not self._bouquet_items:
            return -1
        if (
            self._pending_zap_idx is not None
            and 0 <= self._pending_zap_idx < len(self._bouquet_items)
        ):
            return self._pending_zap_idx
        norm_cur = _normalize_sref(self.target_sref)
        if norm_cur:
            for idx, ch in enumerate(self._bouquet_items):
                if isinstance(ch, dict) and _normalize_sref(ch.get("sref") or "") == norm_cur:
                    return idx
        return 0

    def _zap_bouquet_relative(self, delta):
        if self.is_recording or self._restored or self._bouquet_open:
            return
        is_rec_stream = bool(self._is_remote_rec)
        if not is_rec_stream and not self._bouquet_items and self.stream_box is not None:
            try:
                if get_remote_recording_info(self.stream_box)[0] != 0:
                    is_rec_stream = True
            except Exception:
                pass
        if is_rec_stream:
            try:
                self.session.open(
                    DarkOverlayNoticeScreen,
                    "Umschalten nicht möglich - Stream vom Kanal bei REC.",
                    timeout=3,
                    border_color="#00ffcc33",
                    text_color="#00ffcc33",
                )
            except Exception:
                pass
            return

        if not self._bouquet_items or self.stream_box is None:
            return

        n_items = len(self._bouquet_items)
        if n_items <= 1:
            self._show_bar()
            return

        base_idx = self._find_current_bouquet_index()
        if base_idx < 0:
            base_idx = 0
        next_idx = (base_idx + int(delta)) % n_items
        ch = self._bouquet_items[next_idx]
        if not isinstance(ch, dict) or not ch.get("sref"):
            return

        self._pending_zap_idx = next_idx
        self._pending_zap_ch = ch
        self._show_bar()

        self._stop_zap_debounce_timer()
        try:
            self._zap_debounce_timer = eTimer()
            self._zap_debounce_timer.callback.append(self._commit_pending_zap)
            self._zap_debounce_timer.start(450, True)
        except Exception:
            self._zap_debounce_timer = None
            self._commit_pending_zap()

    def _commit_pending_zap(self):
        self._stop_zap_debounce_timer()
        ch = self._pending_zap_ch
        self._pending_zap_ch = None
        self._pending_zap_idx = None
        if self._restored or not isinstance(ch, dict) or not ch.get("sref"):
            return
        if _normalize_sref(ch["sref"]) == _normalize_sref(self.target_sref):
            self._show_bar()
            return
        self._switch_to_bouquet_channel(ch)

    def keyChannelNext(self):
        # P+ prepina smerem na konec seznamu (+1)
        self._zap_bouquet_relative(1)

    def keyChannelPrev(self):
        # P- prepina smerem na zacatek seznamu (-1)
        self._zap_bouquet_relative(-1)

    def keyOk(self):
        # OK vzdy zobrazuje / skryva infolistu (u zaznamu i ziveho streamu); seznam kanalu oteviraji sipky
        self.keyToggleBar()

    def keyToggleBar(self):
        if self.is_recording and self._pending_seek_sec != 0:
            self._commit_pending_seek()
            return
        if self._bar_visible:
            self._hide_bar()
        else:
            self._show_bar()

    def keyTogglePause(self):
        if not self.is_recording:
            return
        if self._pending_seek_sec != 0:
            self._commit_pending_seek()
        try:
            cur_srv = self.session.nav.getCurrentService()
            pauseable = cur_srv.pause() if cur_srv else None
            if pauseable is not None:
                if self._paused:
                    pauseable.unpause()
                    self._paused = False
                else:
                    pauseable.pause()
                    self._paused = True
        except Exception:
            pass
        self._show_bar()

    def _schedule_post_seek_refresh(self):
        self._stop_post_seek_timer()
        try:
            self._post_seek_timer = eTimer()
            self._post_seek_timer.callback.append(self._update_play_time)
            self._post_seek_timer.start(250, True)
        except Exception:
            self._post_seek_timer = None

    def _do_seek_now(self, delta_sec):
        d = int(delta_sec or 0)
        if d == 0:
            return
        self._eof_overrun_ticks = 0
        self._eof_stall_ticks = 0
        # Kratka ochrana po posunu, aby se pri ustaleni bufferu nespustil falesny EOF
        self._seek_guard_until = time.monotonic() + 4.0
        try:
            cur_srv = self.session.nav.getCurrentService()
            seek = cur_srv.seek() if cur_srv else None
            if seek is not None:
                pos_s = -1
                len_s = -1
                try:
                    pos_r = seek.getPlayPosition()
                    if pos_r and pos_r[0] == 0 and pos_r[1] >= 0:
                        pos_s = int(pos_r[1] // 90000)
                except Exception:
                    pass
                try:
                    len_r = seek.getLength()
                    if len_r and len_r[0] == 0 and len_r[1] > 0:
                        len_s = int(len_r[1] // 90000)
                except Exception:
                    pass
                if pos_s < 0 and self._last_valid_pos_s >= 0:
                    pos_s = int(self._last_valid_pos_s)
                if len_s <= 0 and self._last_play_len_s > 0:
                    len_s = int(self._last_play_len_s)

                did_seek = False
                if pos_s >= 0 and len_s > 5:
                    max_target = max(0, len_s - 5)
                    target_s = max(0, min(max_target, pos_s + d))
                    if hasattr(seek, "seekTo"):
                        try:
                            seek.seekTo(int(target_s) * 90000)
                            did_seek = True
                        except Exception:
                            did_seek = False
                    if not did_seek:
                        clamped_d = int(target_s - pos_s)
                        if clamped_d != 0:
                            direction = 1 if clamped_d >= 0 else -1
                            seek.seekRelative(direction, abs(clamped_d) * 90000)
                            did_seek = True
                if not did_seek:
                    direction = 1 if d >= 0 else -1
                    seek.seekRelative(direction, abs(d) * 90000)
        except Exception:
            pass
        self._schedule_post_seek_refresh()

    def _queue_number_seek(self, sign, cfg_attr, fallback_sec):
        if not self.is_recording:
            return
        step = self._get_e2_seek_seconds(cfg_attr, fallback_sec)
        self._pending_seek_sec += (int(sign) * int(step))
        self._stop_seek_commit_timer()
        if self._pending_seek_sec == 0:
            self._show_bar()
            return
        self._show_bar()
        try:
            self._seek_commit_timer = eTimer()
            self._seek_commit_timer.callback.append(self._commit_pending_seek)
            self._seek_commit_timer.start(700, True)
        except Exception:
            self._seek_commit_timer = None
            self._commit_pending_seek()

    def _commit_pending_seek(self):
        self._stop_seek_commit_timer()
        total = int(self._pending_seek_sec or 0)
        self._pending_seek_sec = 0
        if total != 0:
            self._do_seek_now(total)
        self._show_bar()

    def _noop(self):
        pass

    def _seek_relative(self, delta_sec):
        if not self.is_recording:
            return
        d = int(delta_sec or 0)
        self._eof_overrun_ticks = 0
        self._eof_stall_ticks = 0
        if self._pending_seek_sec != 0:
            self._commit_pending_seek()
        self._do_seek_now(d)
        self._show_bar()

    def _stop_play_delay_timer(self):
        if self._play_delay_timer is not None:
            try:
                self._play_delay_timer.stop()
            except Exception:
                pass
            self._play_delay_timer = None

    def _stop_retry_check_timer(self):
        if self._retry_check_timer is not None:
            try:
                self._retry_check_timer.stop()
            except Exception:
                pass
            self._retry_check_timer = None

    def _is_live_stream_playing(self):
        try:
            cur_srv = self.session.nav.getCurrentService()
            if cur_srv is None:
                return False
            try:
                from enigma import iServiceInformation

                info = cur_srv.info()
                if info is not None:
                    vw = int(info.getInfo(iServiceInformation.sVideoWidth) or 0)
                    vh = int(info.getInfo(iServiceInformation.sVideoHeight) or 0)
                    if vw > 0 and vh > 0:
                        return True
            except Exception:
                pass
            try:
                seek = cur_srv.seek()
                if seek is not None:
                    pos_r = seek.getPlayPosition()
                    if pos_r and pos_r[0] == 0 and pos_r[1] > 0:
                        return True
            except Exception:
                pass
            try:
                aud = cur_srv.audioTracks()
                if aud is not None and int(aud.getNumberOfTracks() or 0) > 0:
                    from enigma import iServiceInformation

                    info = cur_srv.info()
                    if info is not None:
                        vpid = int(info.getInfo(iServiceInformation.sVideoPID) or -1)
                        if vpid <= 0:
                            return True
            except Exception:
                pass
        except Exception:
            return False
        return False

    def _play_current_stream(self, with_delay=False, allow_retry=True):
        if self._restored:
            return
        self._stream_gen += 1
        gen = self._stream_gen
        self._stop_play_delay_timer()
        self._stop_retry_check_timer()
        try:
            self.session.nav.stopService()
        except Exception:
            pass

        def _do_play():
            self._stop_play_delay_timer()
            if self._restored or gen != self._stream_gen:
                return
            try:
                play_ref = _build_stream_sref(
                    self.stream_url,
                    self.target_sref,
                    is_file_stream=self.is_file_stream,
                )
                self.session.nav.playService(play_ref)
                self._playback_started = True
                self._eof_overrun_ticks = 0
                self._eof_stall_ticks = 0
                self._last_play_pos_s = -1
                if str(self.stream_url or "").startswith(("http://", "https://")):
                    cur_srv = self.session.nav.getCurrentService()
                    streamed = cur_srv.streamed() if cur_srv is not None else None
                    if streamed is not None and hasattr(streamed, "setBufferSize"):
                        streamed.setBufferSize(STREAM_BUFFER_BYTES)
            except Exception:
                pass
            self._start_auto_audio_sync(gen)
            if self.is_recording and not self._resume_applied and self._resume_target_sec > 0:
                self._start_resume_seek(gen)
            if (
                allow_retry
                and not self.is_recording
                and not self.is_file_stream
                and self._stream_retry_count < 1
            ):
                try:
                    self._retry_check_timer = eTimer()
                    self._retry_check_timer.callback.append(
                        lambda g=gen: self._check_stream_retry(g)
                    )
                    self._retry_check_timer.start(2500, True)
                except Exception:
                    self._retry_check_timer = None

        if with_delay:
            # Pauza 800 ms, aby vzdaleny streamproxy stihl uvolnit tuner po predchozim kanalu
            try:
                self._play_delay_timer = eTimer()
                self._play_delay_timer.callback.append(_do_play)
                self._play_delay_timer.start(800, True)
            except Exception:
                self._play_delay_timer = None
                _do_play()
        else:
            _do_play()

    def _check_stream_retry(self, gen):
        self._stop_retry_check_timer()
        if self._restored or gen != self._stream_gen:
            return
        if self._stream_retry_count >= 1:
            return
        if self._is_live_stream_playing():
            return
        # Automaticky 1x opakovany pokus o spusteni streamu po 350 ms pauze
        self._stream_retry_count += 1
        self._play_current_stream(with_delay=True, allow_retry=False)

    def _start_stream(self):
        try:
            self.old_service = self.session.nav.getCurrentlyPlayingServiceReference()
        except Exception:
            self.old_service = None
        self._stream_retry_count = 0
        self._play_current_stream(
            with_delay=False,
            allow_retry=bool(self._is_remote_rec),
        )
        if self.is_recording:
            try:
                self._pos_timer = eTimer()
                self._pos_timer.callback.append(self._update_play_time)
                self._pos_timer.start(1000, False)
            except Exception:
                self._pos_timer = None
            self._update_play_time()
        else:
            self._update_live_epg_info()
        if self.guard_recording:
            try:
                self._rec_guard_timer = eTimer()
                self._rec_guard_timer.callback.append(self._check_remote_rec_guard)
                self._rec_guard_timer.start(5000, False)
            except Exception:
                self._rec_guard_timer = None
        self._restart_hide_timer()

    def _stop_rec_guard_timer(self):
        if self._rec_guard_timer is not None:
            try:
                self._rec_guard_timer.stop()
            except Exception:
                pass
            self._rec_guard_timer = None

    def _check_remote_rec_guard(self):
        if not self.guard_recording or self._rec_guard_triggered or self._restored:
            return
        self._rec_guard_ticks += 1
        if (self._rec_guard_ticks % 3) == 1:
            try:
                sync_timer_cache_async()
            except Exception:
                pass
        now_ts = int(time.time())
        should_stop = False
        try:
            if get_remote_recording_info(self.stream_box)[0] != 0:
                should_stop = True
            else:
                next_begin = get_remote_next_timer_info(self.stream_box)[0]
                if next_begin and next_begin > 0 and (next_begin - now_ts) <= 30:
                    should_stop = True
        except Exception:
            should_stop = False
        if should_stop:
            self._rec_guard_triggered = True
            if self._bouquet_dlg is not None:
                try:
                    self._bouquet_dlg.close(None)
                except Exception:
                    pass
                self._bouquet_dlg = None
                self._bouquet_open = False
            self._restore_old_service()
            self.close("REC_GUARD")

    def _stop_resume_seek_timer(self):
        if self._resume_seek_timer is not None:
            try:
                self._resume_seek_timer.stop()
            except Exception:
                pass
            self._resume_seek_timer = None

    def _start_resume_seek(self, gen):
        self._resume_seek_ticks = 0
        self._stop_resume_seek_timer()
        try:
            self._resume_seek_timer = eTimer()
            self._resume_seek_timer.callback.append(lambda g=gen: self._try_apply_resume_seek(g))
            self._resume_seek_timer.start(300, False)
        except Exception:
            self._resume_seek_timer = None

    def _try_apply_resume_seek(self, gen):
        if self._restored or self._resume_applied or gen != self._stream_gen:
            self._stop_resume_seek_timer()
            return
        self._resume_seek_ticks += 1
        try:
            cur_srv = self.session.nav.getCurrentService()
            seek = cur_srv.seek() if cur_srv is not None else None
            if seek is None:
                if self._resume_seek_ticks >= 20:
                    self._stop_resume_seek_timer()
                return
            pos_r = seek.getPlayPosition()
            len_r = seek.getLength()
            has_pos = bool(pos_r and pos_r[0] == 0 and pos_r[1] >= 0)
            has_len = bool(len_r and len_r[0] == 0 and len_r[1] > 0)
            if not has_pos and not has_len and self._resume_seek_ticks < 6:
                return
            target_pts = int(self._resume_target_sec) * 90000
            if has_len and len_r[1] > 90000 * 5 and target_pts >= (len_r[1] - 90000 * 3):
                target_pts = max(0, int(len_r[1]) - 90000 * 5)
            seek.seekTo(target_pts)
            self._resume_applied = True
            self._last_valid_pos_s = int(target_pts // 90000)
            if has_len:
                self._last_play_len_s = int(len_r[1] // 90000)
            self._stop_resume_seek_timer()
            self._schedule_post_seek_refresh()
            self._show_bar()
        except Exception:
            if self._resume_seek_ticks >= 20:
                self._stop_resume_seek_timer()

    def _save_recording_resume_progress(self, finished=False):
        if (
            not self.is_recording
            or not self._playback_started
            or self._resume_saved
            or self._resume_timer_item is None
        ):
            return
        pos_s = -1
        len_s = -1
        try:
            cur_srv = self.session.nav.getCurrentService()
            seek = cur_srv.seek() if cur_srv is not None else None
            if seek is not None:
                pos_r = seek.getPlayPosition()
                len_r = seek.getLength()
                if pos_r and pos_r[0] == 0 and pos_r[1] >= 0:
                    pos_s = int(pos_r[1] // 90000)
                if len_r and len_r[0] == 0 and len_r[1] > 0:
                    len_s = int(len_r[1] // 90000)
        except Exception:
            pass
        if pos_s < 0:
            pos_s = self._last_valid_pos_s
        if len_s <= 0:
            len_s = self._last_play_len_s
        if len_s <= 0:
            try:
                b_ts = int(self._resume_timer_item.get("begin") or 0)
                e_ts = int(self._resume_timer_item.get("end") or 0)
                if b_ts > 0 and e_ts > b_ts:
                    len_s = e_ts - b_ts
            except Exception:
                pass
        # Pokud uzivatel ukoncil prehravac jeste pred dokoncenim skoku na ulozenou pozici, neprepiseme ji
        if not finished and not self._resume_applied and self._resume_target_sec > 0 and pos_s < 5:
            self._resume_saved = True
            return
        self._resume_saved = True
        try:
            _store_rec_resume_for_timer(
                self._resume_timer_item,
                max(0, pos_s),
                max(0, len_s),
                finished=bool(finished),
                resolved_ts_path=self._resume_ts_path,
            )
        except Exception:
            pass

    def _restore_old_service(self):
        if self._restored:
            return
        self._save_recording_resume_progress(finished=False)
        self._restored = True
        self._stream_gen += 1
        self._pending_seek_sec = 0
        self._switch_gen += 1
        self._stop_zap_debounce_timer()
        self._pending_zap_idx = None
        self._pending_zap_ch = None
        self._stop_audio_check_timer()
        self._stop_resume_seek_timer()
        self._stop_play_delay_timer()
        self._stop_retry_check_timer()
        self._stop_seek_commit_timer()
        self._stop_post_seek_timer()
        self._stop_hide_timer()
        self._stop_pos_timer()
        self._stop_rec_guard_timer()
        if self._switch_poll_timer is not None:
            try:
                self._switch_poll_timer.stop()
            except Exception:
                pass
            self._switch_poll_timer = None
        try:
            self.session.nav.stopService()
        except Exception:
            pass
        if self.old_service is not None:
            try:
                self.session.nav.playService(self.old_service)
            except Exception:
                pass

    def _stop_audio_check_timer(self):
        if self._audio_check_timer is not None:
            try:
                self._audio_check_timer.stop()
            except Exception:
                pass
            self._audio_check_timer = None

    def _read_current_audio_tracks(self):
        tracks = []
        cur_idx = -1
        try:
            cur_srv = self.session.nav.getCurrentService()
            aud = cur_srv.audioTracks() if cur_srv is not None else None
            if aud is not None:
                n_tr = int(aud.getNumberOfTracks() or 0)
                cur_idx = int(aud.getCurrentTrack())
                for i in range(n_tr):
                    ti = aud.getTrackInfo(i)
                    lang_s = str(ti.getLanguage() or "").strip() if ti is not None else ""
                    desc_s = str(ti.getDescription() or "").strip() if ti is not None else ""
                    pid_v = 0
                    if ti is not None and hasattr(ti, "getPID"):
                        try:
                            pid_v = int(ti.getPID() or 0)
                        except Exception:
                            pid_v = 0
                    tracks.append(
                        {
                            "index": i,
                            "lang": lang_s,
                            "desc": desc_s,
                            "pid": pid_v,
                        }
                    )
        except Exception:
            return [], -1
        return tracks, cur_idx

    def _start_auto_audio_sync(self, gen):
        self._audio_auto_applied = False
        self._audio_check_ticks = 0
        self._remote_audio_pref = None
        self._remote_audio_done = bool(self.is_recording or self.stream_box is None)
        self._stop_audio_check_timer()

        if not self._remote_audio_done and self.stream_box is not None:
            box_ref = self.stream_box

            def _fetch_worker():
                pref = _fetch_remote_audio_pref(box_ref, timeout=2.0)
                if gen == self._stream_gen and not self._restored:
                    self._remote_audio_pref = pref
                    self._remote_audio_done = True

            try:
                threading.Thread(target=_fetch_worker, daemon=True).start()
            except Exception:
                self._remote_audio_done = True

        try:
            self._audio_check_timer = eTimer()
            self._audio_check_timer.callback.append(lambda g=gen: self._try_apply_preferred_audio(g))
            self._audio_check_timer.start(450, False)
        except Exception:
            self._audio_check_timer = None

    def _on_service_info_updated(self):
        if self._restored:
            return
        if self.is_recording and not self._resume_applied and self._resume_target_sec > 0:
            self._try_apply_resume_seek(self._stream_gen)
        if not self._audio_auto_applied:
            self._try_apply_preferred_audio(self._stream_gen)

    def _try_apply_preferred_audio(self, gen):
        if self._restored or self._audio_auto_applied or gen != self._stream_gen:
            self._stop_audio_check_timer()
            return
        self._audio_check_ticks += 1
        # Kdyz cekame na odpoved /rt499_audio ze vzdaleneho boxu, pockame az ~2.2s (5 tiku)
        if not self._remote_audio_done and self._audio_check_ticks < 5:
            return

        tracks, cur_idx = self._read_current_audio_tracks()
        if not tracks:
            if self._audio_check_ticks >= 12:
                self._stop_audio_check_timer()
            return

        # Pokud ma stream jen 1 stopu, pockame jeste 2 tiky (GStreamer nekdy prida dalsi stopy pozdeji)
        if len(tracks) == 1 and self._audio_check_ticks < 4:
            return

        local_pref = _get_local_audio_pref_payload()
        chosen = _pick_best_audio_track(
            tracks,
            cur_idx,
            self.target_sref,
            remote_pref=self._remote_audio_pref,
            local_pref=local_pref,
        )
        if chosen is not None:
            try:
                cur_srv = self.session.nav.getCurrentService()
                aud = cur_srv.audioTracks() if cur_srv is not None else None
                if aud is not None:
                    aud.selectTrack(int(chosen))
            except Exception:
                pass
        self._audio_auto_applied = True
        self._stop_audio_check_timer()

    def keyAudioSelect(self):
        if self._restored:
            return
        tracks, cur_idx = self._read_current_audio_tracks()
        if not tracks:
            try:
                self.session.open(
                    DarkOverlayNoticeScreen,
                    "Keine Tonspuren verfügbar.",
                    timeout=2,
                    border_color="#00ffcc33",
                    text_color="#00ffcc33",
                )
            except Exception:
                pass
            return

        def _on_audio_picked(res):
            if not res or self._restored:
                return
            sel_idx, sel_lbl = res
            self._audio_auto_applied = True
            self._stop_audio_check_timer()
            try:
                cur_srv = self.session.nav.getCurrentService()
                aud = cur_srv.audioTracks() if cur_srv is not None else None
                if aud is not None:
                    aud.selectTrack(int(sel_idx))
            except Exception:
                pass
            try:
                self.session.open(
                    DarkOverlayNoticeScreen,
                    "Ton: %s" % sel_lbl,
                    timeout=2,
                    border_color="#0055ff55",
                    text_color="#00ffffff",
                )
            except Exception:
                pass

        try:
            self.session.openWithCallback(
                _on_audio_picked,
                AudioTrackSelectScreen,
                tracks,
                current_idx=cur_idx,
            )
        except Exception:
            pass

    def _build_current_stream_channel_dict(self):
        if isinstance(self._pending_zap_ch, dict) and self._pending_zap_ch.get("sref"):
            return dict(self._pending_zap_ch)
        sref_clean = str(self.target_sref or "").strip()
        if not sref_clean:
            return None
        cur_norm = _normalize_sref(sref_clean)
        for it in (self._bouquet_items or []):
            if isinstance(it, dict) and _normalize_sref(it.get("sref") or "") == cur_norm:
                ch_copy = dict(it)
                le_n, le_b, le_d = _lookup_local_epg_now(sref_clean)
                if le_n:
                    ch_copy["ename"] = le_n
                if le_b > 0 and le_d > 0:
                    ch_copy["ebegin"] = le_b
                    ch_copy["edur"] = le_d
                return ch_copy
        sname = _get_service_name_safe(sref_clean)
        ename = ""
        if self._title_prefix and self.title_txt.startswith(self._title_prefix + " - "):
            ename = self.title_txt[len(self._title_prefix) + 3 :].strip()
        eb = int(self._epg_begin or 0)
        ee = int(self._epg_end or 0)
        ed = (ee - eb) if (eb > 0 and ee > eb) else 0
        return {
            "sref": sref_clean,
            "name": sname,
            "ename": ename,
            "ebegin": eb,
            "edur": ed,
        }

    def _trigger_remote_instant_rec(self, rec_ch):
        if (
            self._restored
            or self.is_recording
            or self._rec_dialog_open
            or self.stream_box is None
            or not isinstance(rec_ch, dict)
            or not rec_ch.get("sref")
        ):
            return
        self._rec_dialog_open = True
        # Uvolnime tuner streamujiciho boxu a pozastavime hlidac po dobu nastaveni posunu casu
        self._stop_zap_debounce_timer()
        self._pending_zap_idx = None
        self._pending_zap_ch = None
        self._stream_gen += 1
        self._stop_audio_check_timer()
        self._stop_play_delay_timer()
        self._stop_retry_check_timer()
        self._stop_rec_guard_timer()
        try:
            self.session.nav.stopService()
        except Exception:
            pass

        def _on_rec_cancel():
            self._rec_dialog_open = False
            if self._restored:
                return
            if self.guard_recording and self._rec_guard_timer is None:
                try:
                    self._rec_guard_timer = eTimer()
                    self._rec_guard_timer.callback.append(self._check_remote_rec_guard)
                    self._rec_guard_timer.start(5000, False)
                except Exception:
                    self._rec_guard_timer = None
            self._stream_retry_count = 0
            self._play_current_stream(with_delay=False, allow_retry=True)
            self._show_bar()

        def _on_rec_started(rec_spec):
            self._rec_dialog_open = False
            if self._restored:
                return
            self._switch_to_recorded_channel(rec_spec)

        _start_instant_rec_from_bouquet_channel(
            self.session,
            self.stream_box,
            rec_ch,
            on_rec_started=_on_rec_started,
            on_cancel=_on_rec_cancel,
        )

    def keyRecord(self):
        if self._restored or self._bouquet_open or self._rec_dialog_open:
            return
        if self.is_recording:
            self.session.open(
                MessageBox,
                "Aufnahme während der Wiedergabe nicht möglich, beenden Sie die Wiedergabe (EXIT).",
                MessageBox.TYPE_INFO,
                timeout=5,
            )
            return
        if self.stream_box is None or not self.target_sref:
            self.session.open(
                MessageBox,
                "Stoppen Sie den Stream (EXIT) und starten Sie die Aufnahme.",
                MessageBox.TYPE_INFO,
                timeout=5,
            )
            return
        is_busy_rec = bool(self._is_remote_rec)
        if not is_busy_rec:
            try:
                if get_remote_recording_info(self.stream_box)[0] != 0:
                    is_busy_rec = True
            except Exception:
                pass
        if is_busy_rec:
            self.session.open(
                MessageBox,
                "Box %s nimmt bereits auf!" % str(self.stream_box.get("name") or ""),
                MessageBox.TYPE_INFO,
                timeout=4,
            )
            return
        rec_ch = self._build_current_stream_channel_dict()
        if not rec_ch or not rec_ch.get("sref"):
            self.session.open(
                MessageBox,
                "Stoppen Sie den Stream (EXIT) und starten Sie die Aufnahme.",
                MessageBox.TYPE_INFO,
                timeout=5,
            )
            return
        self._trigger_remote_instant_rec(rec_ch)

    def keyOpenBouquet(self):
        if (
            self.is_recording
            or self._restored
            or self._bouquet_open
            or not self._bouquet_items
            or self.stream_box is None
        ):
            return
        self._stop_zap_debounce_timer()
        preview_sref = (
            str(self._pending_zap_ch.get("sref") or "").strip()
            if isinstance(self._pending_zap_ch, dict)
            else ""
        )
        self._pending_zap_idx = None
        self._pending_zap_ch = None
        self._bouquet_open = True
        # Aktualizace EPG z lokalni cache pri znovuotevreni seznamu
        now_epg = int(time.time())
        for it in self._bouquet_items:
            if not isinstance(it, dict):
                continue
            le_n, le_b, le_d = _lookup_local_epg_now(it.get("sref") or "", now_ts=now_epg)
            if le_n:
                it["ename"] = le_n
            if le_b > 0 and le_d > 0:
                it["ebegin"] = le_b
                it["edur"] = le_d

        def _on_bq_closed(picked):
            self._bouquet_open = False
            self._bouquet_dlg = None
            if self._restored:
                return
            if (
                isinstance(picked, tuple)
                and len(picked) == 2
                and picked[0] == "REC"
                and isinstance(picked[1], dict)
                and picked[1].get("sref")
            ):
                self._trigger_remote_instant_rec(picked[1])
                return

            if not isinstance(picked, dict) or not picked.get("sref"):
                return
            new_sref = str(picked["sref"]).strip()
            if _normalize_sref(new_sref) == _normalize_sref(self.target_sref):
                self._show_bar()
                return
            self._switch_to_bouquet_channel(picked)

        try:
            self._bouquet_dlg = self.session.openWithCallback(
                _on_bq_closed,
                RemoteBouquetScreen,
                self._bouquet_title,
                self._bouquet_items,
                current_sref=(preview_sref or self.target_sref),
            )
        except Exception:
            self._bouquet_open = False
            self._bouquet_dlg = None

    def _switch_to_bouquet_channel(self, ch):
        if self._restored or self.stream_box is None:
            return
        new_sref = str(ch.get("sref") or "").strip()
        if not new_sref:
            return
        ch_sname = str(ch.get("name") or "").strip()
        ch_ename = str(ch.get("ename") or "").strip()
        ch_eb = int(ch.get("ebegin") or 0)
        ch_ed = int(ch.get("edur") or 0)
        ch_ee = (ch_eb + ch_ed) if (ch_eb > 0 and ch_ed > 0) else 0
        if not ch_ename or not ch_eb or not ch_ee:
            le_n, le_b, le_d = _lookup_local_epg_now(new_sref)
            if not ch_ename and le_n:
                ch_ename = le_n
            if (not ch_eb or not ch_ee) and le_b > 0 and le_d > 0:
                ch_eb, ch_ee = le_b, le_b + le_d

        # Okamzite aktualizujeme cilovy kanal a listu (aby rychle P+/P- navazalo spravne)
        tag_now = self.stream_box.get("tag", self.stream_box["name"][:2].upper())
        detail_now = _format_station_event(ch_sname, ch_ename)
        self.target_sref = new_sref
        self.is_file_stream = False
        self._title_prefix = (
            ("STREAM [%s]: %s" % (tag_now, ch_sname)) if ch_sname else ("STREAM [%s]" % tag_now)
        )
        self._epg_begin = ch_eb
        self._epg_end = ch_ee
        self.title_txt = (
            "STREAM [%s]: %s" % (tag_now, detail_now)
            if detail_now
            else "STREAM [%s]" % tag_now
        )
        try:
            self["stream_title"].setText(self.title_txt)
        except Exception:
            pass
        self._show_bar()

        # Nejprve okamzite ukoncime stary stream, aby vzdaleny box uvolnil tuner jeste pred /web/zap
        self._switch_gen += 1
        my_sw_gen = self._switch_gen
        self._stream_gen += 1
        self._stop_zap_debounce_timer()
        self._pending_zap_idx = None
        self._pending_zap_ch = None
        self._stop_play_delay_timer()
        self._stop_retry_check_timer()
        try:
            self.session.nav.stopService()
        except Exception:
            pass

        sw_state = {"done": False, "url": "", "err": ""}

        def _sw_worker():
            try:
                time.sleep(0.45)
                zapped = _zap_remote_box_if_awake(
                    self.stream_box, new_sref, timeout=4
                )
                if not zapped:
                    time.sleep(0.35)
                sw_state["url"] = _resolve_remote_stream_url(
                    self.stream_box, new_sref, timeout=5
                )
            except Exception as e:
                sw_state["err"] = str(e)
            finally:
                sw_state["done"] = True

        if self._switch_poll_timer is not None:
            try:
                self._switch_poll_timer.stop()
            except Exception:
                pass
            self._switch_poll_timer = None

        sw_timer = eTimer()
        self._switch_poll_timer = sw_timer

        def _check_sw():
            if not sw_state["done"]:
                return
            try:
                sw_timer.stop()
            except Exception:
                pass
            if self._switch_poll_timer is sw_timer:
                self._switch_poll_timer = None
            if self._restored or my_sw_gen != self._switch_gen:
                return
            if not sw_state["url"]:
                if sw_state["err"]:
                    self.session.open(
                        MessageBox,
                        "Stream konnte nicht umgeschaltet werden:\n%s" % sw_state["err"],
                        MessageBox.TYPE_ERROR,
                        timeout=4,
                    )
                return
            tag = self.stream_box.get("tag", self.stream_box["name"][:2].upper())
            detail = _format_station_event(ch_sname, ch_ename)
            self.stream_url = sw_state["url"]
            self.target_sref = new_sref
            self.is_file_stream = False
            self._title_prefix = (
                ("STREAM [%s]: %s" % (tag, ch_sname)) if ch_sname else ("STREAM [%s]" % tag)
            )
            self._epg_begin = ch_eb
            self._epg_end = ch_ee
            self.title_txt = (
                "STREAM [%s]: %s" % (tag, detail)
                if detail
                else "STREAM [%s]" % tag
            )
            try:
                self["stream_title"].setText(self.title_txt)
            except Exception:
                pass
            self._stream_retry_count = 0
            self._play_current_stream(with_delay=False, allow_retry=False)
            self._show_bar()

        sw_timer.callback.append(_check_sw)
        sw_timer.start(100, False)
        threading.Thread(target=_sw_worker, daemon=True).start()

    def _switch_to_recorded_channel(self, rec_spec):
        if self._restored or self.stream_box is None or not isinstance(rec_spec, dict):
            return
        rec_sref = str(rec_spec.get("raw_sref") or "").strip()
        if not rec_sref:
            return
        rec_sname = str(rec_spec.get("sname") or "").strip()
        rec_ename = str(rec_spec.get("ename") or "").strip()
        rec_eb = int(rec_spec.get("ebegin") or 0)
        rec_ee = int(rec_spec.get("eend") or 0)
        le_n, le_b, le_d = _lookup_local_epg_now(rec_sref)
        if not rec_ename and le_n:
            rec_ename = le_n
        if le_b > 0 and le_d > 0:
            rec_eb, rec_ee = le_b, le_b + le_d

        self._switch_gen += 1
        self._stop_zap_debounce_timer()
        self._pending_zap_idx = None
        self._pending_zap_ch = None
        self.guard_recording = False
        self._stop_rec_guard_timer()
        self._bouquet_items = []
        self._is_remote_rec = True
        self._remote_rec_started_m = time.monotonic()
        try:
            self["stream_hint"].setText("OK / INFO = Leiste  |  GELB = Ton  |  EXIT / STOP = zurück zum TV")
        except Exception:
            pass

        self._stream_gen += 1
        self._stop_play_delay_timer()
        self._stop_retry_check_timer()
        try:
            self.session.nav.stopService()
        except Exception:
            pass

        sw_state = {"done": False, "url": "", "err": ""}

        def _rec_sw_worker():
            try:
                time.sleep(0.4)
                sw_state["url"] = _resolve_remote_stream_url(
                    self.stream_box, rec_sref, timeout=5
                )
            except Exception as e:
                sw_state["err"] = str(e)
            finally:
                sw_state["done"] = True

        if self._switch_poll_timer is not None:
            try:
                self._switch_poll_timer.stop()
            except Exception:
                pass
            self._switch_poll_timer = None

        sw_timer = eTimer()
        self._switch_poll_timer = sw_timer

        def _check_rec_sw():
            if not sw_state["done"]:
                return
            try:
                sw_timer.stop()
            except Exception:
                pass
            if self._switch_poll_timer is sw_timer:
                self._switch_poll_timer = None
            if self._restored:
                return
            if not sw_state["url"]:
                if sw_state["err"]:
                    self.session.open(
                        MessageBox,
                        "Stream konnte nicht umgeschaltet werden:\n%s" % sw_state["err"],
                        MessageBox.TYPE_ERROR,
                        timeout=4,
                    )
                return
            tag = self.stream_box.get("tag", self.stream_box["name"][:2].upper())
            detail = _format_station_event(rec_sname, rec_ename)
            self.stream_url = sw_state["url"]
            self.target_sref = rec_sref
            self.is_file_stream = False
            self._title_prefix = (
                ("STREAM [%s]: %s" % (tag, rec_sname)) if rec_sname else ("STREAM [%s]" % tag)
            )
            self._epg_begin = rec_eb
            self._epg_end = rec_ee
            self.title_txt = (
                "STREAM [%s]: %s" % (tag, detail)
                if detail
                else "STREAM [%s]" % tag
            )
            try:
                self["stream_title"].setText(self.title_txt)
            except Exception:
                pass
            self._stream_retry_count = 0
            self._play_current_stream(with_delay=False, allow_retry=True)
            self._show_bar()

        sw_timer.callback.append(_check_rec_sw)
        sw_timer.start(100, False)
        threading.Thread(target=_rec_sw_worker, daemon=True).start()

    def keyExit(self):
        self._restore_old_service()
        self.close()

def _state_color(state_txt):
    colors = {
        "Aufnahme": 0x00FF6666,
        "Wartet": 0x0077DD77,
        "Fertig": 0x0088CCFF,
        "Fehlgeschlagen": 0x00FFAA44,
        "Vorbereitung": 0x00FFEE66,
        "Deaktiviert": 0x00999999,
        "Umgesch.": 0x0077DD77,
    }
    return colors.get(state_txt, None)


def _is_infinite_timer(timer_item):
    if not isinstance(timer_item, dict):
        return False
    if timer_item.get("disabled") == "1":
        return False
    if timer_item.get("state") not in ("0", "1", "2"):
        return False
    b_ts = int(timer_item.get("begin") or 0)
    e_ts = int(timer_item.get("end") or 0)
    return b_ts > 0 and e_ts > b_ts and (e_ts - b_ts) >= 82800


def _is_infinite_recording(timer_item):
    if not isinstance(timer_item, dict):
        return False
    if timer_item.get("state") != "2":
        return False
    b_ts = int(timer_item.get("begin") or 0)
    e_ts = int(timer_item.get("end") or 0)
    return b_ts > 0 and (e_ts - b_ts) >= 82800


def _get_truncated_recording_state(timer_item):
    if not isinstance(timer_item, dict):
        return None
    if timer_item.get("disabled") == "1":
        return None
    if timer_item.get("state") != "2":
        return None
    tag_state = timer_item.get("trunc_state")
    if tag_state in ("INFINITE", "NORMAL"):
        return tag_state
    t_box = None if timer_item.get("is_local") else timer_item.get("box")
    return get_truncated_instant_rec_state(t_box, timer_item.get("end", 0))


def _is_duplicate_active(timer_item):
    if not isinstance(timer_item, dict):
        return False
    if not timer_item.get("is_duplicate"):
        return False
    if timer_item.get("disabled") == "1":
        return False
    return timer_item.get("state") in ("0", "1", "2")


def _build_banner_entry(payload, text, is_fhd, item_h, color=0x00FFCC33):
    list_w = 1770 if is_fhd else 1190
    flags = RT_HALIGN_LEFT | RT_VALIGN_CENTER
    return [
        payload,
        MultiContentEntryText(
            pos=(5, 0),
            size=(list_w - 10, item_h),
            font=0,
            flags=flags,
            text=text,
            color=color,
        ),
    ]


def _build_timer_entry(timer_item, is_fhd, item_h, blink_step=0, measure_fn=None):
    flags = RT_HALIGN_LEFT | RT_VALIGN_CENTER
    is_inf_any = _is_infinite_timer(timer_item)
    trunc_state = _get_truncated_recording_state(timer_item)
    is_dup = _is_duplicate_active(timer_item)
    if is_inf_any or trunc_state == "INFINITE":
        time_txt = _format_time_range(
            int(timer_item.get("begin") or 0),
            int(timer_item.get("end") or 0),
            blink_step=blink_step,
            force_infinite=True,
        )
    else:
        time_txt = timer_item["time_txt"]

    base_state = str(timer_item.get("state_txt") or "")
    tag_txt = "[%s]" % timer_item["tag"]
    detail_txt = "%s  |  %s" % (timer_item["sname"], timer_item["name"])
    st_color = _state_color(base_state)
    yellow_col = 0x00FFDD33

    # Poradi sloupcu: 1. Datum a cas, 2. Stav (+ modry kruh u Hotovo), 3. Znacka boxu, 4. Kanal | Nazev poradu
    if is_fhd:
        col1_x, col1_w = 5, 355
        col2_x, col2_w = 370, 225
        col3_x, col3_w = 615, 145
        col4_x, col4_w = 770, 995
        circle_sz = 34
        circle_x = 564
    else:
        col1_x, col1_w = 5, 250
        col2_x, col2_w = 260, 165
        col3_x, col3_w = 436, 104
        col4_x, col4_w = 545, 640
        circle_sz = 24
        circle_x = 400

    # Sestaveni fazi blikani ve sloupci stavu (zavorky maji vzdy barvu stavu a pevnou sirku podle nejdelsiho slova)
    phases = []
    if base_state:
        phases.append((base_state, st_color))
        if trunc_state == "INFINITE" or is_inf_any:
            phases.append(("∞", st_color))
        if trunc_state in ("INFINITE", "NORMAL"):
            phases.append(("Unvollst.", yellow_col))
        if is_dup:
            phases.append(("Double", yellow_col))

    if len(phases) > 1:
        cur_text, cur_color = phases[int(blink_step) % len(phases)]
        max_w = 0
        char_fb = 22 if is_fhd else 16
        for p_txt, _p_col in phases:
            full_lbl = "[%s]" % p_txt
            fb_w = len(full_lbl) * char_fb
            mw = measure_fn(full_lbl, fb_w) if callable(measure_fn) else fb_w
            if mw > max_w:
                max_w = mw
        box_w = min(col2_w, max_w + (4 if is_fhd else 2))
        state_entries = [
            MultiContentEntryText(
                pos=(col2_x, 0),
                size=(box_w, item_h),
                font=0,
                flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER,
                text="[",
                color=st_color,
                color_sel=st_color,
            ),
            MultiContentEntryText(
                pos=(col2_x, 0),
                size=(box_w, item_h),
                font=0,
                flags=RT_HALIGN_CENTER | RT_VALIGN_CENTER,
                text=cur_text,
                color=cur_color,
                color_sel=cur_color,
            ),
            MultiContentEntryText(
                pos=(col2_x, 0),
                size=(box_w, item_h),
                font=0,
                flags=RT_HALIGN_RIGHT | RT_VALIGN_CENTER,
                text="]",
                color=st_color,
                color_sel=st_color,
            ),
        ]
    else:
        state_txt = ("[%s]" % base_state) if base_state else ""
        state_entries = [
            MultiContentEntryText(
                pos=(col2_x, 0),
                size=(col2_w, item_h),
                font=0,
                flags=flags,
                text=state_txt,
                color=st_color,
                color_sel=st_color,
            )
        ]

    circle_entries = []
    if _is_timer_finished_recording(timer_item):
        _rp, _rd, _rdone, prog_ratio = _get_rec_resume_info(timer_item)
        pm = _get_progress_circle_pixmap(circle_sz, prog_ratio)
        if pm is not None and _MCEntryPixmap is not None:
            circle_y = max(0, (item_h - circle_sz) // 2)
            circle_entries.append(
                _MCEntryPixmap(
                    pos=(circle_x, circle_y),
                    size=(circle_sz, circle_sz),
                    png=pm,
                )
            )

    return (
        [
            timer_item,
            MultiContentEntryText(
                pos=(col1_x, 0),
                size=(col1_w, item_h),
                font=0,
                flags=flags,
                text=time_txt,
            ),
        ]
        + state_entries
        + circle_entries
        + [
            MultiContentEntryText(
                pos=(col3_x, 0),
                size=(col3_w, item_h),
                font=0,
                flags=flags,
                text=tag_txt,
            ),
            MultiContentEntryText(
                pos=(col4_x, 0),
                size=(col4_w, item_h),
                font=0,
                flags=flags,
                text=detail_txt,
            ),
        ]
    )

class _SimpleEpgEvent:
    # Lehky wrapper EPG udalosti kompatibilni s open_box_selector
    def __init__(self, ev_dict):
        self._id = int(ev_dict.get("eit") or 0)
        self._begin = int(ev_dict.get("begin") or 0)
        self._dur = int(ev_dict.get("duration") or 0)
        self._name = str(ev_dict.get("name") or "")
        self._desc = str(ev_dict.get("desc") or "")

    def getEventId(self):
        return self._id

    def getBeginTime(self):
        return self._begin

    def getDuration(self):
        return self._dur

    def getEventName(self):
        return self._name

    def getShortDescription(self):
        return self._desc


def _match_timers_for_epg_event(ev_sref_norm, ev_id, ev_begin, ev_dur, existing_timers):
    # Vrati seznam znacek boxu (napr. ["V", "M"]) a priznak, zda u nektereho prave bezi REC
    tags = []
    is_rec = False
    if not existing_timers:
        return tags, is_rec
    mid_ts = ev_begin + (ev_dur // 2)
    for t in existing_timers:
        if not isinstance(t, dict):
            continue
        if t.get("disabled") == "1":
            continue
        t_sref = _normalize_sref(t.get("sref") or "")
        if not t_sref or t_sref != ev_sref_norm:
            continue
        try:
            t_begin = int(t.get("begin") or 0)
            t_end = int(t.get("end") or 0)
            t_eit = int(t.get("eit") or 0)
        except Exception:
            continue
        matched = False
        if ev_id > 0 and t_eit == ev_id and abs(t_begin - ev_begin) < max(7200, ev_dur + 3600):
            matched = True
        elif t_begin > 0 and t_end > t_begin and t_begin <= mid_ts <= t_end:
            matched = True
        elif t_begin > 0 and abs(t_begin - ev_begin) < 900:
            matched = True
        if matched:
            tag_val = str(t.get("tag") or "").strip()
            if not tag_val:
                bname = str(t.get("box_name") or "").strip()
                tag_val = bname[:2].upper() if bname else "?"
            if tag_val not in tags:
                tags.append(tag_val)
            if _is_timer_recording_now(t):
                is_rec = True
    return tags, is_rec


def _find_same_name_epg_events(timer_item, existing_timers=None):
    # Vyhleda v EPG stejne stanice vsechny probihajici i budouci porady se zcela shodnym nazvem
    # vcetne jiz zadanych casovacu (s oznacenim satelitu a stavu Probiha)
    if not isinstance(timer_item, dict):
        return []
    target_name = str(timer_item.get("name") or "").strip()
    raw_sref = str(timer_item.get("sref") or "").strip()
    if not target_name or not raw_sref:
        return []

    norm_sref = _normalize_sref(raw_sref)
    sref_candidates = [raw_sref]
    if norm_sref and norm_sref not in sref_candidates:
        sref_candidates.append(norm_sref)

    now_ts = int(time.time())
    # Hledame od now-4h, aby byl spolehlive zachycen i prave probihajici delsi porad
    search_start = max(0, now_ts - 14400)
    raw_events = []

    # 1. Lokalni eEPGCache (rychle, pokryva cele dostupne EPG az 15 dni dopredu)
    try:
        from enigma import eEPGCache

        epgcache = eEPGCache.getInstance()
        if epgcache is not None:
            for cand_sref in sref_candidates:
                try:
                    rows = epgcache.lookupEvent(
                        ["IBDTS", (cand_sref, 0, search_start, 21840)]
                    )
                    if rows:
                        for row in rows:
                            if not row or len(row) < 4:
                                continue
                            ev_id = int(row[0] or 0)
                            ev_b = int(row[1] or 0)
                            ev_d = int(row[2] or 0)
                            ev_t = str(row[3] or "").strip()
                            ev_s = str(row[4] or "").strip() if len(row) > 4 else ""
                            raw_events.append((ev_id, ev_b, ev_d, ev_t, ev_s))
                        break
                except Exception:
                    pass
    except Exception:
        pass

    # 2. Zaloha pres OpenWebif /web/epgservice u vzdaleneho boxu, pokud lokalni EPG nema data
    if not raw_events and not timer_item.get("is_local") and timer_item.get("box"):
        box = timer_item["box"]
        try:
            url = "http://%s:%d/web/epgservice?%s" % (
                box["ip"],
                box["port"],
                urllib.parse.urlencode({"sRef": raw_sref}),
            )
            req = _build_request(box, url)
            with urllib.request.urlopen(req, timeout=2.5) as resp:
                xml_data = resp.read()
            root = ET.fromstring(xml_data)
            for item in root.findall("e2event"):
                try:
                    ev_id = int(float(_xml_text(item, "e2eventid", "0") or 0))
                    ev_b = int(float(_xml_text(item, "e2eventstart", "0") or 0))
                    ev_d = int(float(_xml_text(item, "e2eventduration", "0") or 0))
                except Exception:
                    continue
                ev_t = _xml_text(item, "e2eventtitle", "").strip()
                ev_s = _xml_text(item, "e2eventdescription", "").strip()
                raw_events.append((ev_id, ev_b, ev_d, ev_t, ev_s))
        except Exception:
            pass

    results = []
    seen = set()
    for ev_id, ev_b, ev_d, ev_t, ev_s in raw_events:
        if ev_t != target_name:
            continue
        if ev_b <= 0 or ev_d <= 0 or (ev_b + ev_d) <= now_ts:
            continue
        dedup_k = (ev_b, ev_d)
        if dedup_k in seen:
            continue
        seen.add(dedup_k)
        matched_tags, is_rec = _match_timers_for_epg_event(
            norm_sref, ev_id, ev_b, ev_d, existing_timers
        )
        is_running = bool(is_rec or (ev_b <= now_ts < (ev_b + ev_d)))
        results.append(
            {
                "sref": raw_sref,
                "sname": str(timer_item.get("sname") or ""),
                "eit": ev_id,
                "begin": ev_b,
                "duration": ev_d,
                "name": ev_t,
                "desc": ev_s,
                "timer_tags": matched_tags,
                "is_running": is_running,
                "is_recording": is_rec,
            }
        )

    results.sort(key=lambda x: x["begin"])
    return results


_ROMAN_NUM_RE = re.compile(
    r"^(?:X{0,3}(?:IX|IV|V?I{0,3})|XL(?:IX|IV|V?I{0,3}))$"
)
_NUMERIC_TOKEN_RE = re.compile(
    r"^[\(\[\s]*?(?:(?:[Ss]\d+[Ee]\d+)|(?:\d+(?:\s*[/\-]\s*\d+)?))[\.\)\]\s,:;-]*$"
)
_ROMAN_WRAP_RE = re.compile(
    r"^[\(\[\s]*([IVXL]+)[\.\)\]\s,:;-]*$"
)


def _extract_series_signature(title):
    # Rozdeli nazev poradu na prisne shodny jmenny zaklad, n-tici ciselnych/rimskych oznaceni
    # a nejdelsi souvisly slovni usek pro vyhledavani v eEPGCache.search
    raw = str(title or "").strip()
    if not raw:
        return "", (), ""

    # Rozdelime zavorky s cisly jako samostatne tokeny (napr. "Porad(3/12)" -> "Porad (3/12)")
    spaced = re.sub(r"([\(\[])", r" \1", raw)
    spaced = re.sub(r"([\)\]])", r"\1 ", spaced)
    tokens = [t for t in spaced.split() if t]

    verbal_tokens = []
    num_tokens = []
    cur_chunk = []
    chunks = []

    for idx, tok in enumerate(tokens):
        is_num = False
        norm_num = ""

        # 1. Arabska cisla, zlomky (3/12), zavorky (4), S01E02
        if _NUMERIC_TOKEN_RE.match(tok):
            is_num = True
            norm_num = re.sub(r"[\(\)\[\]\s\.,:;-]+", "", tok).upper()
        else:
            # 2. Rimska cisla (pouze velka pismena; jednopismenna I/V/X jen mimo prvni slovo)
            m_rom = _ROMAN_WRAP_RE.match(tok)
            if m_rom:
                rom = m_rom.group(1)
                if rom and _ROMAN_NUM_RE.match(rom):
                    if len(rom) >= 2 or idx > 0 or "." in tok or "(" in tok or "[" in tok:
                        is_num = True
                        norm_num = rom

        if is_num:
            num_tokens.append(norm_num)
            if cur_chunk:
                chunks.append(" ".join(cur_chunk))
                cur_chunk = []
        else:
            clean_tok = tok.strip("()[]")
            if clean_tok in ("-", "\u2013", "\u2014", "/", ":", ",", ";", "."):
                # Oddelovac u odstraneneho cisla neresime jako samostatne slovo
                if cur_chunk:
                    chunks.append(" ".join(cur_chunk))
                    cur_chunk = []
                continue
            verbal_tokens.append(clean_tok)
            cur_chunk.append(clean_tok)

    if cur_chunk:
        chunks.append(" ".join(cur_chunk))

    # Ocisteni okrajovych oddelovacu ze jmenneho zakladu (napr. "Kriminalka Andel -")
    base_name = " ".join(verbal_tokens).strip(" -\u2013\u2014/:,;.")
    base_name = re.sub(r"\s+", " ", base_name).strip()

    # Nejdelsi souvisly slovni usek z puvodniho nazvu pro PARTIAL_TITLE_SEARCH
    best_chunk = ""
    for ch in chunks:
        ch_clean = ch.strip(" -\u2013\u2014/:,;.")
        if len(ch_clean) > len(best_chunk):
            best_chunk = ch_clean
    if not best_chunk:
        best_chunk = base_name

    return base_name, tuple(num_tokens), best_chunk


def _find_other_episodes_epg_events(timer_item, existing_timers=None):
    # Vyhleda v EPG napric vsemi kanaly porady se stejne znejicim (prisne shodnym) jmennym nazvem,
    # ktere maji jine ciselne nebo rimske oznaceni (jine dily/rady)
    if not isinstance(timer_item, dict):
        return []
    target_name = str(timer_item.get("name") or "").strip()
    if not target_name:
        return []

    target_base, target_nums, search_query = _extract_series_signature(target_name)
    if not target_base or len(target_base) < 2 or not search_query:
        return []

    now_ts = int(time.time())
    raw_events = []

    try:
        from enigma import eEPGCache

        epgcache = eEPGCache.getInstance()
        if epgcache is not None:
            search_type = getattr(eEPGCache, "PARTIAL_TITLE_SEARCH", 1)
            case_flag = getattr(eEPGCache, "NO_CASE_CHECK", 0)
            rows = None
            try:
                rows = epgcache.search(
                    ("IBDTSRN", 1000, search_type, search_query, case_flag)
                )
            except Exception:
                rows = None
            if not rows:
                try:
                    rows = epgcache.search(
                        ("IBDTSR", 1000, search_type, search_query, case_flag)
                    )
                except Exception:
                    rows = None
            if rows:
                for row in rows:
                    if not row or len(row) < 6:
                        continue
                    try:
                        ev_id = int(row[0] or 0)
                        ev_b = int(row[1] or 0)
                        ev_d = int(row[2] or 0)
                    except Exception:
                        continue
                    ev_t = str(row[3] or "").strip()
                    ev_s = str(row[4] or "").strip()
                    ev_sref = str(row[5] or "").strip()
                    ev_sname = str(row[6] or "").strip() if len(row) > 6 else ""
                    if not ev_sref:
                        continue
                    if not ev_sname:
                        try:
                            ev_sname = _get_service_name_safe(eServiceReference(ev_sref))
                        except Exception:
                            ev_sname = ""
                    raw_events.append((ev_id, ev_b, ev_d, ev_t, ev_s, ev_sref, ev_sname))
    except Exception:
        pass

    results = []
    seen = set()
    for ev_id, ev_b, ev_d, ev_t, ev_s, ev_sref, ev_sname in raw_events:
        if not ev_t or ev_t == target_name:
            continue
        if ev_b <= 0 or ev_d <= 0 or (ev_b + ev_d) <= now_ts:
            continue
        cand_base, cand_nums, _cand_q = _extract_series_signature(ev_t)
        if cand_base != target_base:
            continue
        if cand_nums == target_nums:
            continue
        norm_sref = _normalize_sref(ev_sref)
        dedup_k = (norm_sref, ev_b, ev_d)
        if dedup_k in seen:
            continue
        seen.add(dedup_k)
        matched_tags, is_rec = _match_timers_for_epg_event(
            norm_sref, ev_id, ev_b, ev_d, existing_timers
        )
        is_running = bool(is_rec or (ev_b <= now_ts < (ev_b + ev_d)))
        results.append(
            {
                "sref": ev_sref,
                "sname": ev_sname,
                "eit": ev_id,
                "begin": ev_b,
                "duration": ev_d,
                "name": ev_t,
                "desc": ev_s,
                "timer_tags": matched_tags,
                "is_running": is_running,
                "is_recording": is_rec,
            }
        )

    results.sort(key=lambda x: (x["begin"], x["sname"], x["name"]))
    return results


class SameEpgMatchesScreen(Screen):
    # Prehled nalezenych shodnych poradu v EPG s barevnym zvyraznenim probihajicich a znackou satelitu
    def __init__(self, session, title, matches, show_channel=False, green_hint=""):
        Screen.__init__(self, session)
        self.setTitle("Treffer im EPG")
        self.matches = matches or []
        self._has_green_hint = bool(str(green_hint or "").strip())

        desktop_w = 1920
        desktop_h = 1080
        try:
            sz = getDesktop(0).size()
            desktop_w = sz.width()
            desktop_h = sz.height()
        except Exception:
            pass

        is_fhd = desktop_w >= 1920
        self.is_fhd = is_fhd
        if is_fhd:
            win_w, win_h = 1440, 780
            pad_x = 25
            title_y, title_h, title_font = 16, 46, 32
            list_y, font_sz, item_h = 74, 32, 48
            rows_h = (630 // item_h) * item_h
            hint_y, hint_h, hint_font = win_h - 52, 36, 24
            sq_sz = 18
            col1_x, col1_w = 8, 210
            col2_x, col2_w = 228, 260
            col3_x, col3_w = 498, win_w - (2 * pad_x) - 506
        else:
            win_w, win_h = 980, 540
            pad_x = 15
            title_y, title_h, title_font = 10, 34, 22
            list_y, font_sz, item_h = 52, 22, 34
            rows_h = (430 // item_h) * item_h
            hint_y, hint_h, hint_font = win_h - 40, 28, 16
            sq_sz = 13
            col1_x, col1_w = 6, 150
            col2_x, col2_w = 162, 185
            col3_x, col3_w = 354, win_w - (2 * pad_x) - 360

        pos_x = max(0, (desktop_w - win_w) // 2)
        pos_y = max(0, (desktop_h - win_h) // 2)
        list_w = win_w - (2 * pad_x)
        self._pad_x = pad_x
        self._list_w = list_w
        self._hint_y = hint_y
        self._hint_h = hint_h
        self._sq_sz = sq_sz
        self._sq_y = hint_y + max(0, (hint_h - sq_sz) // 2)

        if self._has_green_hint:
            hint_xml = (
                '<widget name="hint_left" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00aaaaaa" transparent="1" valign="center" noWrap="1" />'
                '<widget name="green_sq" position="%d,%d" size="%d,%d" backgroundColor="#0055ff55" zPosition="2" />'
                '<widget name="hint_right" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00aaaaaa" transparent="1" valign="center" noWrap="1" />'
            ) % (
                pad_x,
                hint_y,
                420 if is_fhd else 290,
                hint_h,
                hint_font,
                pad_x + (430 if is_fhd else 296),
                self._sq_y,
                sq_sz,
                sq_sz,
                pad_x + (456 if is_fhd else 314),
                hint_y,
                max(200, list_w - (456 if is_fhd else 314)),
                hint_h,
                hint_font,
            )
        else:
            hint_xml = (
                '<widget source="hint_text" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00aaaaaa" valign="center" noWrap="1" />'
            ) % (
                pad_x,
                hint_y,
                list_w,
                hint_h,
                hint_font,
            )

        self.skin = (
            '<screen name="SameEpgMatchesScreen" position="%d,%d" size="%d,%d" title="Treffer im EPG">'
            '<widget source="title_text" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00ffcc33" valign="center" noWrap="1" />'
            '<widget name="list" position="%d,%d" size="%d,%d" font="Regular;%d" itemHeight="%d" scrollbarMode="showOnDemand" enableWrapAround="1" />'
            "%s"
            "</screen>"
        ) % (
            pos_x,
            pos_y,
            win_w,
            win_h,
            pad_x,
            title_y,
            list_w,
            title_h,
            title_font,
            pad_x,
            list_y,
            list_w,
            rows_h,
            font_sz,
            item_h,
            hint_xml,
        )

        flags = RT_HALIGN_LEFT | RT_VALIGN_CENTER
        mc_entries = []
        for ev in self.matches:
            try:
                dt_txt = datetime.fromtimestamp(int(ev["begin"])).strftime("%d.%m %H:%M")
            except Exception:
                dt_txt = "??:??"
            tags = ev.get("timer_tags") or []
            tag_part = ("[%s]" % ", ".join(tags)) if tags else ""
            is_running = bool(ev.get("is_running"))
            if is_running:
                status_txt = ("%s Läuft" % tag_part).strip()
                row_color = 0x00FF5555
                row_color_sel = 0x00FF6666
            elif tag_part:
                status_txt = tag_part
                row_color = 0x00FFDD33
                row_color_sel = 0x00FFEE55
            else:
                status_txt = ""
                row_color = None
                row_color_sel = None

            entry = [
                ev,
                MultiContentEntryText(
                    pos=(col1_x, 0),
                    size=(col1_w, item_h),
                    font=0,
                    flags=flags,
                    text=dt_txt,
                    color=row_color,
                    color_sel=row_color_sel,
                ),
                MultiContentEntryText(
                    pos=(col2_x, 0),
                    size=(col2_w, item_h),
                    font=0,
                    flags=flags,
                    text=status_txt,
                    color=row_color,
                    color_sel=row_color_sel,
                ),
                MultiContentEntryText(
                    pos=(col3_x, 0),
                    size=(col3_w, item_h),
                    font=0,
                    flags=flags,
                    text=(
                        ("%s  |  %s" % (ev.get("sname") or "", ev.get("name") or ""))
                        if (show_channel and ev.get("sname"))
                        else str(ev.get("name") or "")
                    ),
                    color=row_color,
                    color_sel=row_color_sel,
                ),
            ]
            mc_entries.append(entry)

        self["title_text"] = StaticText(str(title or ""))
        if self._has_green_hint:
            self["hint_left"] = Label("OK = auswählen / Timer setzen  |")
            self["green_sq"] = Label("")
            self["hint_right"] = Label("%s  |  EXIT = zurück" % str(green_hint))
            self.onLayoutFinish.append(self._layout_bottom_hint)
        else:
            self["hint_text"] = StaticText("OK = auswählen / Timer setzen  |  EXIT = zurück")
        self["list"] = MenuList(
            mc_entries,
            enableWrapAround=True,
            content=eListboxPythonMultiContent,
        )
        self["list"].l.setFont(0, gFont("Regular", font_sz))
        self["list"].l.setItemHeight(item_h)

        act_map = {
            "ok": self.keyOk,
            "cancel": self.keyCancel,
        }
        act_ctx = ["OkCancelActions"]
        if self._has_green_hint:
            act_ctx.append("ColorActions")
            act_map["green"] = self.keyGreen

        self["actions"] = ActionMap(act_ctx, act_map, -2)

    def _layout_bottom_hint(self):
        try:
            hl = self["hint_left"]
            sq = self["green_sq"]
            hr = self["hint_right"]
            if (
                hl is None
                or hl.instance is None
                or sq is None
                or sq.instance is None
                or hr is None
                or hr.instance is None
            ):
                return
            hl.instance.setNoWrap(1)
            hr.instance.setNoWrap(1)
            lw = int(hl.instance.calculateSize().width())
            if lw <= 0:
                return
            gap_b = 12 if self.is_fhd else 8
            gap_a = 8 if self.is_fhd else 6
            x = self._pad_x
            hl.instance.move(ePoint(x, self._hint_y))
            hl.instance.resize(eSize(lw + 4, self._hint_h))
            x += lw + 4 + gap_b
            sq.instance.move(ePoint(x, self._sq_y))
            sq.instance.resize(eSize(self._sq_sz, self._sq_sz))
            x += self._sq_sz + gap_a
            rem_w = max(80, self._pad_x + self._list_w - x)
            hr.instance.move(ePoint(x, self._hint_y))
            hr.instance.resize(eSize(rem_w, self._hint_h))
        except Exception:
            pass

    def keyGreen(self):
        if self._has_green_hint:
            self.close("FIND_OTHER_EPISODES")

    def keyOk(self):
        cur = self["list"].getCurrent()
        if cur and isinstance(cur[0], dict):
            self.close(cur[0])

    def keyCancel(self):
        self.close(None)


def _is_timer_waiting(timer_item, now_ts=None):
    if not isinstance(timer_item, dict):
        return False
    if timer_item.get("disabled") == "1":
        return False
    st = str(timer_item.get("state") or "")
    if st not in ("0", "1"):
        return False
    if now_ts is None:
        now_ts = int(time.time())
    end_ts = int(timer_item.get("end") or 0)
    if end_ts > 0 and end_ts <= now_ts:
        return False
    return True


def _has_overlapping_timer(target_timers, begin_ts, end_ts, now_ts=None):
    # Kontrola jakehokoli prekryvu (i 1 sekundu / 1 minutu) v celem rozsahu [begin_ts, end_ts]
    if not target_timers or begin_ts <= 0 or end_ts <= begin_ts:
        return False
    if now_ts is None:
        now_ts = int(time.time())
    for ot in target_timers:
        if not isinstance(ot, dict):
            continue
        if ot.get("disabled") == "1":
            continue
        st = str(ot.get("state") or "")
        if st == "3":
            continue
        ob = int(ot.get("begin") or 0)
        oe = int(ot.get("end") or 0)
        if ob <= 0 or oe <= ob:
            continue
        if st != "2" and oe <= now_ts:
            continue
        if ob < end_ts and oe > begin_ts:
            return True
    return False


def _notify_partners_sync_timers():
    # Okamzite upozorneni partnerskych boxu na zmenu casovacu pres LAN port 49980
    if is_plugin_disabled():
        return
    body = b"{}"

    def _ping_one(b):
        try:
            url = "http://%s:%d/rt499_sync_timers" % (b["ip"], HDD_DIRS_SYNC_PORT)
            req = urllib.request.Request(
                url,
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=2.0) as resp:
                resp.read()
        except Exception:
            pass

    for b in get_active_boxes():
        try:
            threading.Thread(target=_ping_one, args=(b,), daemon=True).start()
        except Exception:
            pass


def _move_timer_to_box_raw(session, timer_item, target_box):
    # Presune cekajici casovac na jiny box se zachovanim presneho casu (vcetne posunu).
    # Nejprve overi kolizi, pak vytvori casovac na cilovem boxu a az po uspechu smaze puvodni.
    now_ts = int(time.time())
    orig_begin = int(timer_item.get("begin") or 0)
    orig_end = int(timer_item.get("end") or 0)
    if orig_begin <= 0 or orig_end <= orig_begin:
        return False, "ERR", "Invalid timer range"

    # 1. Cerstve nacteni casovacu z ciloveho stroje a prisna kontrola prekryvu
    try:
        if target_box is None:
            target_timers = fetch_local_timers(session)
        else:
            target_timers = fetch_remote_timers(target_box, timeout=4)
    except Exception as e:
        return False, "OFFLINE", str(e)

    if _has_overlapping_timer(target_timers, orig_begin, orig_end, now_ts=now_ts):
        return False, "BUSY", ""

    sref = str(timer_item.get("sref") or "")
    name = str(timer_item.get("name") or "")
    desc = str(timer_item.get("desc") or "")
    eit = int(timer_item.get("eit") or 0)
    justplay = bool(timer_item.get("justplay", False))
    tags_list = _tags_to_list(timer_item.get("tags", ""))
    tags_str = " ".join(tags_list)

    # Cilova slozka podle ulozenych preferenci ciloveho boxu (aby sedel mount)
    target_dir = None
    if not justplay:
        try:
            _b_min, _a_min, pref_dir = get_box_saved_prefs(target_box)
            if pref_dir:
                target_dir = pref_dir
            elif target_box is not None:
                target_dir = fetch_remote_dirname(target_box, timeout=5)
        except Exception:
            target_dir = None

    # 2. Vytvoreni casovace na novem stroji
    if target_box is None:
        try:
            from RecordTimer import AFTEREVENT, RecordTimerEntry
            from ServiceReference import ServiceReference

            after_ev = 0 if justplay else getattr(AFTEREVENT, "AUTO", 3)
            entry = RecordTimerEntry(
                ServiceReference(sref),
                orig_begin,
                orig_end,
                name,
                desc,
                eit,
                disabled=False,
                justplay=justplay,
                afterEvent=after_ev,
                dirname=target_dir,
                tags=tags_list,
            )
            rec_timer = getattr(session.nav, "RecordTimer", None)
            if rec_timer is None:
                return False, "ERR", "RecordTimer unavailable"
            conflicts = rec_timer.record(entry)
            if conflicts is not None:
                return False, "BUSY", ""
        except Exception as e:
            return False, "ERR", str(e)
    else:
        try:
            url_base = "http://%s:%d/web/timeradd?" % (target_box["ip"], target_box["port"])
            params = {
                "sRef": sref,
                "begin": str(orig_begin),
                "end": str(orig_end),
                "name": name,
                "description": desc,
                "eit": str(eit),
                "disabled": "0",
                "justplay": "1" if justplay else "0",
                "afterevent": "0" if justplay else "3",
            }
            if tags_str:
                params["tags"] = tags_str
            if target_dir:
                params["dirname"] = target_dir
            url = url_base + urllib.parse.urlencode(params)
            req = _build_request(target_box, url)
            with urllib.request.urlopen(req, timeout=15) as resp:
                xml_data = resp.read()
            root = ET.fromstring(xml_data)
            state_ok = _xml_text(root, "e2state").lower() == "true"
            statetext = _xml_text(root, "e2statetext", "No response")
            if not state_ok:
                low = str(statetext or "").lower()
                if "conflict" in low or "konflikt" in low or "overlap" in low:
                    return False, "BUSY", ""
                return False, "ERR", statetext
        except Exception as e:
            return False, "ERR", str(e)

    # 3. Smazani puvodniho casovace ze stareho stroje (az po uspesnem pridani na novy)
    try:
        if timer_item.get("is_local"):
            _delete_local_timer_raw(session, timer_item)
        elif timer_item.get("box"):
            _delete_single_timer_raw(timer_item["box"], timer_item)
    except Exception:
        pass

    # 4. Okamzita synchronizace cache lokalne i na vsech partnerskych boxech
    try:
        sync_timer_cache_async()
        _notify_partners_sync_timers()
    except Exception:
        pass

    return True, "OK", ""


def _plan_handover_times(target_timers, new_begin, orig_end, is_infinite):
    # Naplanuje konec pokracovani zaznamu na cilovem boxu a overi kolize casovacu.
    # Vraci trojici (status, planned_end, was_truncated), kde status je "OK", "BUSY" nebo "ENDED".
    nb = int(new_begin or 0)
    oe_orig = int(orig_end or 0)
    if nb <= 0:
        return "ENDED", 0, False

    active_list = []
    for ot in (target_timers or []):
        if not isinstance(ot, dict):
            continue
        if ot.get("disabled") == "1":
            continue
        st = str(ot.get("state") or "")
        if st == "3":
            continue
        ob = int(ot.get("begin") or 0)
        oe = int(ot.get("end") or 0)
        if ob <= 0 or oe <= ob:
            continue
        if st != "2" and oe <= nb:
            continue
        active_list.append((st, ob, oe))

    # Pokud cilovy box prave nahrava nebo ma casovac zasahujici do okamziku startu -> vzdy kolize
    for st, ob, oe in active_list:
        if st == "2" or (ob <= nb < oe):
            return "BUSY", 0, False

    if is_infinite:
        desired_end = nb + 86400
        earliest_future = None
        for _st, ob, _oe in active_list:
            if ob > nb and ob < desired_end:
                if earliest_future is None or ob < earliest_future:
                    earliest_future = ob
        if earliest_future is None:
            return "OK", desired_end, False
        cut_end = earliest_future - 60
        if cut_end <= (nb + 60):
            return "BUSY", 0, False
        return "OK", cut_end, True

    if oe_orig <= (nb + 15):
        return "ENDED", 0, False
    for _st, ob, oe in active_list:
        if ob < oe_orig and oe > nb:
            return "BUSY", 0, False
    return "OK", oe_orig, False


def _strip_to_movie_root(dir_path):
    np = _normalize_dir_path(dir_path)
    if not np:
        return ""
    low = np.lower()
    pos = low.rfind("/movie/")
    if pos >= 0:
        return _normalize_dir_path(np[:pos + 7])
    return np


def _resolve_same_folder_for_target_box(timer_item, target_box):
    # Prelozi puvodni slozku zaznamu na odpovidajici cestu na cilovem boxu (stejna fyzicka slozka)
    _ts, _bn, dir_part, rel_sub = _extract_timer_rel_info(timer_item)
    orig_dir = _normalize_dir_path(timer_item.get("dirname") or dir_part or "")
    rel_cands = []
    if rel_sub:
        rel_cands.append(rel_sub)
    for rc in _extract_rel_sub_candidates(orig_dir):
        if rc not in rel_cands:
            rel_cands.append(rc)

    if target_box is None:
        local_roots = []
        for r in _get_all_local_media_roots():
            nr = _normalize_dir_path(r)
            if nr and nr not in local_roots:
                local_roots.append(nr)
        with _HDD_DIRS_LOCK:
            for r in HDD_DIRS_CACHE.get("local_roots", []):
                nr = _normalize_dir_path(r)
                if nr and nr not in local_roots:
                    local_roots.append(nr)
            cached_dirs = list(HDD_DIRS_CACHE.get("local_dirs", []))

        if orig_dir and os.path.isdir(orig_dir):
            _in, _si, m_fs, best_mp = _detect_mount_info(orig_dir)
            if m_fs not in _VIRTUAL_STORAGE_FS and best_mp not in ("/", "/media/", "/mnt/", "/media/net/"):
                return orig_dir

        if rel_cands:
            for rc in rel_cands:
                for r in local_roots:
                    cand = _normalize_dir_path(r + rc)
                    if cand and os.path.isdir(cand):
                        return cand
                suffix = "/" + rc
                suffix_low = suffix.lower()
                for cd in cached_dirs:
                    ncd = _normalize_dir_path(cd)
                    if ncd.endswith(suffix) and os.path.isdir(ncd):
                        return ncd
                for cd in cached_dirs:
                    ncd = _normalize_dir_path(cd)
                    if ncd.lower().endswith(suffix_low) and os.path.isdir(ncd):
                        return ncd
            primary_rel = rel_cands[0]
            for r in local_roots:
                if os.path.isdir(r):
                    cand = _normalize_dir_path(r + primary_rel)
                    try:
                        os.makedirs(cand, exist_ok=True)
                        if os.path.isdir(cand):
                            return cand
                    except Exception:
                        pass
        else:
            for r in local_roots:
                if os.path.isdir(r):
                    return r

        return local_roots[0] if local_roots else (orig_dir or None)

    # Cilovy box je vzdaleny
    ip_s = str(target_box.get("ip") or "").strip()
    rem_roots = []
    rem_dirs = []
    with _HDD_DIRS_LOCK:
        rem_entry = HDD_DIRS_CACHE.get("remote", {}).get(ip_s)
        if isinstance(rem_entry, dict):
            rem_roots.extend(rem_entry.get("roots", []))
            rem_dirs.extend(rem_entry.get("dirs", []))
    rem_locs = list(get_cached_remote_locations(target_box) or [])
    if not rem_dirs and not rem_locs:
        try:
            rem_locs = list(fetch_remote_locations_list(target_box, timeout=4) or [])
        except Exception:
            rem_locs = []
    rem_roots = _sanitize_dir_list(rem_roots, max_items=20)
    rem_dirs = _sanitize_dir_list(rem_dirs, max_items=HDD_DIRS_MAX_COUNT)
    rem_locs = _sanitize_dir_list(rem_locs, max_items=40)

    all_rem = []
    for d in rem_dirs + rem_locs:
        if d not in all_rem:
            all_rem.append(d)

    if orig_dir and orig_dir in all_rem:
        return orig_dir

    if rel_cands:
        for rc in rel_cands:
            suffix = "/" + rc
            suffix_low = suffix.lower()
            for d in all_rem:
                if d.endswith(suffix):
                    return d
            for d in all_rem:
                if d.lower().endswith(suffix_low):
                    return d
        base_root = ""
        if rem_roots:
            base_root = rem_roots[0]
        elif rem_locs:
            base_root = _strip_to_movie_root(rem_locs[0])
        else:
            try:
                base_root = _strip_to_movie_root(fetch_remote_dirname(target_box, timeout=4))
            except Exception:
                base_root = ""
        if base_root:
            return _normalize_dir_path(base_root + rel_cands[0])
        return orig_dir or None

    # Puvodni slozka byla primo koren movie/ -> vybereme koren movie/ na cilovem boxu
    if rem_roots:
        return rem_roots[0]
    for d in all_rem:
        if d.lower().endswith("/movie/"):
            return d
    if rem_locs:
        mr = _strip_to_movie_root(rem_locs[0])
        if mr:
            return mr
    try:
        fd = _normalize_dir_path(fetch_remote_dirname(target_box, timeout=4))
        if fd:
            return _strip_to_movie_root(fd) or fd
    except Exception:
        pass
    return orig_dir or None


def _add_local_timer_for_handover(session, timer_item, new_begin, new_end, target_dir, new_tags):
    try:
        from RecordTimer import AFTEREVENT, RecordTimerEntry
        from ServiceReference import ServiceReference

        sref = str(timer_item.get("sref") or "")
        name = str(timer_item.get("name") or "")
        desc = str(timer_item.get("desc") or "")
        eit = int(timer_item.get("eit") or 0)
        after_ev = getattr(AFTEREVENT, "AUTO", 3)
        entry = RecordTimerEntry(
            ServiceReference(sref),
            int(new_begin),
            int(new_end),
            name,
            desc,
            eit,
            disabled=False,
            justplay=False,
            afterEvent=after_ev,
            dirname=target_dir if target_dir else None,
            tags=list(new_tags or []),
        )
        rec_timer = getattr(session.nav, "RecordTimer", None)
        if rec_timer is None:
            return False, "ERR", "RecordTimer unavailable"
        conflicts = rec_timer.record(entry)
        if conflicts is not None:
            return False, "BUSY", ""
        return True, "OK", ""
    except Exception as e:
        return False, "ERR", str(e)


def _add_remote_timer_for_handover(target_box, timer_item, new_begin, new_end, target_dir, new_tags):
    try:
        url_base = "http://%s:%d/web/timeradd?" % (target_box["ip"], target_box["port"])
        params = {
            "sRef": str(timer_item.get("sref") or ""),
            "begin": str(int(new_begin)),
            "end": str(int(new_end)),
            "name": str(timer_item.get("name") or ""),
            "description": str(timer_item.get("desc") or ""),
            "eit": str(int(timer_item.get("eit") or 0)),
            "disabled": "0",
            "justplay": "0",
            "afterevent": "3",
        }
        tags_str = " ".join(new_tags or [])
        if tags_str:
            params["tags"] = tags_str
        if target_dir:
            params["dirname"] = target_dir
        url = url_base + urllib.parse.urlencode(params)
        req = _build_request(target_box, url)
        with urllib.request.urlopen(req, timeout=15) as resp:
            xml_data = resp.read()
        root = ET.fromstring(xml_data)
        state_ok = _xml_text(root, "e2state").lower() == "true"
        statetext = _xml_text(root, "e2statetext", "Keine Antwort")
        if not state_ok:
            low = str(statetext or "").lower()
            if "conflict" in low or "konflikt" in low or "overlap" in low or "koliz" in low:
                return False, "BUSY", ""
            return False, "ERR", statetext
        return True, "OK", ""
    except urllib.error.URLError as e:
        return False, "OFFLINE", str(e.reason)
    except Exception as e:
        return False, "ERR", str(e)


def _move_local_ts_files(src_ts_path, dest_dir):
    # Presune .ts soubor vcetne doprovodnych souboru (.ts.meta, .cuts, .ap, .sc, .eit) do cilove slozky
    if not src_ts_path or not str(src_ts_path).startswith("/"):
        return False, "", "Aufnahmedatei wurde auf der Festplatte nicht gefunden!"
    src_ts = str(src_ts_path).strip()
    if not src_ts.endswith(".ts"):
        src_ts = src_ts + ".ts"
    if not os.path.isfile(src_ts):
        return False, "", "Aufnahmedatei wurde auf der Festplatte nicht gefunden!"

    dest_norm = _normalize_dir_path(dest_dir)
    if not dest_norm or not os.path.isdir(dest_norm):
        return False, "", "Ordner auf der Festplatte konnten nicht geladen werden!"

    base_no_ext = src_ts[:-3]
    base_name = os.path.basename(base_no_ext)
    if not base_name:
        return False, "", "Aufnahmedatei wurde auf der Festplatte nicht gefunden!"

    dst_ts = dest_norm + base_name + ".ts"
    try:
        if os.path.abspath(src_ts) == os.path.abspath(dst_ts):
            return True, dst_ts, ""
    except Exception:
        if src_ts == dst_ts:
            return True, dst_ts, ""

    if os.path.exists(dst_ts):
        return False, "", "Im Zielordner existiert bereits eine Datei mit demselben Namen!"

    try:
        shutil.move(src_ts, dst_ts)
    except Exception as e:
        return False, "", str(e)

    # Presun doprovodnych souboru (chyba u vedlejsiho souboru neprerusi uspesny presun .ts)
    dst_base = dst_ts[:-3]
    for ext in (".ts.meta", ".ts.cuts", ".ts.ap", ".ts.sc", ".eit"):
        s_ext = base_no_ext + ext
        d_ext = dst_base + ext
        try:
            if os.path.exists(s_ext):
                if os.path.exists(d_ext):
                    try:
                        os.remove(d_ext)
                    except Exception:
                        pass
                shutil.move(s_ext, d_ext)
        except Exception:
            pass

    return True, dst_ts, ""


def _apply_path_to_timer_obj(t_obj, new_dirname, new_filename):
    if t_obj is None:
        return False
    nd = _normalize_dir_path(new_dirname)
    fn_raw = str(new_filename or "").strip()
    if fn_raw.lower().endswith(".ts"):
        fn_no_ext = fn_raw[:-3]
    else:
        fn_no_ext = fn_raw
    if nd:
        try:
            t_obj.dirname = nd
        except Exception:
            pass
    if fn_no_ext:
        old_pvr = getattr(t_obj, "PVRFilename", None) if hasattr(t_obj, "PVRFilename") else None
        old_fn = t_obj.__dict__.get("Filename") if hasattr(t_obj, "__dict__") else None
        if hasattr(t_obj, "PVRFilename"):
            try:
                use_ts = isinstance(old_pvr, str) and old_pvr.lower().endswith(".ts")
                t_obj.PVRFilename = (fn_no_ext + ".ts") if use_ts else fn_no_ext
            except Exception:
                pass
        if (hasattr(t_obj, "__dict__") and "Filename" in t_obj.__dict__) or not hasattr(t_obj, "PVRFilename"):
            try:
                use_ts2 = isinstance(old_fn, str) and old_fn.lower().endswith(".ts")
                t_obj.Filename = (fn_no_ext + ".ts") if use_ts2 else fn_no_ext
            except Exception:
                pass
    return True


def _update_local_timer_path_raw(session, timer_spec, new_dirname, new_filename):
    rec_timer = None
    try:
        if session is not None and getattr(session, "nav", None) is not None:
            rec_timer = getattr(session.nav, "RecordTimer", None)
    except Exception:
        rec_timer = None
    if rec_timer is None:
        try:
            nav = getattr(NavigationInstance, "instance", None)
            rec_timer = getattr(nav, "RecordTimer", None) if nav is not None else None
        except Exception:
            rec_timer = None
    if rec_timer is None:
        return False

    t_obj = timer_spec.get("local_obj") if isinstance(timer_spec, dict) else None
    if t_obj is not None:
        _apply_path_to_timer_obj(t_obj, new_dirname, new_filename)
        try:
            if hasattr(rec_timer, "saveTimer"):
                rec_timer.saveTimer()
        except Exception:
            pass
        return True

    # Dohledani casovace v processed_timers + timer_list podle sRef, begin, end a nazvu
    tspec = timer_spec if isinstance(timer_spec, dict) else {}
    target_sref = _normalize_sref(tspec.get("sref") or "")
    target_begin = int(tspec.get("begin") or 0)
    target_end = int(tspec.get("end") or 0)
    target_name = str(tspec.get("name") or "").strip().lower()

    all_objs = list(getattr(rec_timer, "processed_timers", [])) + list(
        getattr(rec_timer, "timer_list", [])
    )
    matched = None
    for cand in all_objs:
        try:
            cb = int(getattr(cand, "begin", 0) or 0)
            ce = int(getattr(cand, "end", 0) or 0)
            cn = str(getattr(cand, "name", "") or "").strip().lower()
            cs = _normalize_sref(get_sref_string(getattr(cand, "service_ref", None)))
            if target_begin > 0 and abs(cb - target_begin) > 5:
                continue
            if target_end > 0 and abs(ce - target_end) > 5:
                continue
            if target_name and cn != target_name:
                continue
            if target_sref and cs and cs != target_sref:
                continue
            matched = cand
            break
        except Exception:
            continue

    if matched is None:
        return False
    _apply_path_to_timer_obj(matched, new_dirname, new_filename)
    try:
        if hasattr(rec_timer, "saveTimer"):
            rec_timer.saveTimer()
    except Exception:
        pass
    return True


def _resolve_moved_path_on_local_box(timer_spec, new_dirname, new_filename):
    # Prelozi presunutou cestu na skutecny lokalni mount tohoto boxu (vcetne ruznych nazvu mountu)
    nd = _normalize_dir_path(new_dirname)
    fn_raw = str(new_filename or "").strip()
    base_no_ext = ""
    if fn_raw:
        fn_clean = fn_raw[:-3] if fn_raw.lower().endswith(".ts") else fn_raw
        base_no_ext = os.path.basename(fn_clean)

    # 1. Pokud soubor primo existuje na predane ceste, neni co prekladat
    if fn_raw and fn_raw.startswith("/"):
        cand_ts = fn_raw if fn_raw.lower().endswith(".ts") else (fn_raw + ".ts")
        if os.path.isfile(cand_ts):
            r_dir = _normalize_dir_path(os.path.dirname(cand_ts))
            return r_dir, cand_ts[:-3]

    # 2. Dohledani presunuteho .ts souboru napric vsemi lokalnimi a sitovymi mounty tohoto boxu
    probe_timer = {
        "filename": fn_raw,
        "dirname": nd,
        "name": str((timer_spec or {}).get("name") or ""),
        "begin": int((timer_spec or {}).get("begin") or 0),
        "end": int((timer_spec or {}).get("end") or 0),
    }
    found_ts, _is_net, _srv = _find_recording_on_local_fs(
        probe_timer, physical_only=False, allow_deep_scan=True
    )
    if found_ts and found_ts.startswith("/"):
        r_dir = _normalize_dir_path(os.path.dirname(found_ts))
        r_fn = found_ts[:-3] if found_ts.lower().endswith(".ts") else found_ts
        return r_dir, r_fn

    # 3. Zaloha: preklad slozky podle lokalnich mountu
    mapped_dir = _resolve_same_folder_for_target_box({"dirname": nd, "filename": fn_raw}, None)
    if mapped_dir:
        m_dir = _normalize_dir_path(mapped_dir)
        m_fn = (m_dir + base_no_ext) if (m_dir and base_no_ext) else fn_raw
        return m_dir, m_fn

    return nd, fn_raw


def _push_remote_timer_path_update(box, timer_item, new_dirname, new_filename, timeout=4.0):
    if not box or not box.get("ip"):
        return False, "", ""
    url = "http://%s:%d/rt499_updatetimerpath" % (box["ip"], HDD_DIRS_SYNC_PORT)
    body = json.dumps(
        {
            "sref": str(timer_item.get("sref") or ""),
            "begin": int(timer_item.get("begin") or 0),
            "end": int(timer_item.get("end") or 0),
            "name": str(timer_item.get("name") or ""),
            "new_dirname": _normalize_dir_path(new_dirname),
            "new_filename": str(new_filename or ""),
        }
    ).encode("utf-8")
    try:
        req = urllib.request.Request(
            url,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(8192)
        data = json.loads(raw.decode("utf-8", errors="ignore"))
        if isinstance(data, dict) and data.get("ok"):
            return (
                True,
                str(data.get("dirname") or "").strip(),
                str(data.get("filename") or "").strip(),
            )
        return False, "", ""
    except Exception:
        return False, "", ""


def _move_remote_recording_via_sync(host_box, src_ts_path, dest_dir, timeout=20.0):
    url = "http://%s:%d/rt499_moverec" % (host_box["ip"], HDD_DIRS_SYNC_PORT)
    body = json.dumps(
        {
            "src_path": str(src_ts_path or ""),
            "dest_dir": _normalize_dir_path(dest_dir),
        }
    ).encode("utf-8")
    try:
        req = urllib.request.Request(
            url,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(16384)
        data = json.loads(raw.decode("utf-8", errors="ignore"))
        if isinstance(data, dict) and data.get("ok"):
            return True, str(data.get("new_path") or ""), ""
        return False, "", str((data or {}).get("err") or "Error")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return False, "", "Die Zielbox hat eine ältere Plugin-Version (auf 4.81+ aktualisieren)."
        return False, "", "HTTP %s" % e.code
    except Exception as e:
        return False, "", str(e)


def _collect_move_folders_for_source(mode, ts_path, host_box):
    # Sestavi seznam vsech slozek na stejnem disku/mountu, kde lezi presouvany zaznam
    raw_p = str(ts_path or "").strip()
    if not raw_p:
        return [], ""
    if raw_p.endswith("/"):
        cur_dir = _normalize_dir_path(raw_p)
    else:
        cur_dir = _normalize_dir_path(os.path.dirname(raw_p))
    if not cur_dir:
        return [], ""

    if mode == "LOCAL":
        roots = []

        def _add_root(p):
            np = _normalize_dir_path(p)
            if np and np not in roots:
                roots.append(np)

        for r in _get_all_local_media_roots():
            _add_root(r)
        with _HDD_DIRS_LOCK:
            for r in HDD_DIRS_CACHE.get("local_roots", []):
                _add_root(r)
            cached_dirs = list(HDD_DIRS_CACHE.get("local_dirs", []))

        # Pridame skutecny mount point cur_dir z /proc/mounts (funguje pro USB, NFS i CIFS bez /movie/)
        _is_net, _srv_ip, _fs, best_mp = _detect_mount_info(cur_dir)
        if best_mp and best_mp not in ("/", "/media/", "/mnt/", "/media/net/", "/mnt/net/"):
            mv_mp = _normalize_dir_path(best_mp + "movie/")
            if mv_mp and (cur_dir == mv_mp or cur_dir.startswith(mv_mp)):
                _add_root(mv_mp)
            _add_root(best_mp)

        # Vybereme nejspecifictejsi koren (napr. /media/hdd/movie/ nad /media/hdd/)
        match_root = ""
        for r in sorted(roots, key=len, reverse=True):
            if cur_dir == r or cur_dir.startswith(r):
                match_root = r
                break
        if not match_root:
            match_root = _strip_to_movie_root(cur_dir) or cur_dir

        dirs = [
            _normalize_dir_path(d)
            for d in cached_dirs
            if _normalize_dir_path(d) and (
                _normalize_dir_path(d) == match_root
                or _normalize_dir_path(d).startswith(match_root)
            )
        ]
        # Pokud cache neobsahuje podslozky nebo jde o jiny mount, naskenujeme koren primo
        if len(dirs) <= 1 and os.path.isdir(match_root):
            try:
                scanned = _deep_scan_local_dirs([match_root], max_depth=4, max_dirs=HDD_DIRS_MAX_COUNT)
                if scanned:
                    dirs = scanned
            except Exception:
                pass
            if len(dirs) <= 1:
                try:
                    scanned2 = _scan_hdd_dirs_for_roots([match_root])
                    if scanned2:
                        dirs = scanned2
                except Exception:
                    pass
        if match_root and match_root not in dirs:
            dirs.insert(0, match_root)
        elif match_root in dirs:
            dirs.remove(match_root)
            dirs.insert(0, match_root)
        if cur_dir not in dirs:
            dirs.append(cur_dir)
        return _sanitize_dir_list(dirs, max_items=HDD_DIRS_MAX_COUNT), cur_dir

    # REMOTE mode: nejprve se zeptame primo host_boxu pres /rt499_movedirs (funguje pro jakykoli mount/NAS/USB)
    if host_box and host_box.get("ip"):
        try:
            url_md = "http://%s:%d/rt499_movedirs?%s" % (
                host_box["ip"],
                HDD_DIRS_SYNC_PORT,
                urllib.parse.urlencode({"path": raw_p}),
            )
            req_md = urllib.request.Request(url_md, method="GET")
            with urllib.request.urlopen(req_md, timeout=4.0) as resp:
                raw_md = resp.read(131072)
            md_data = json.loads(raw_md.decode("utf-8", errors="ignore"))
            if isinstance(md_data, dict) and md_data.get("ok") and isinstance(md_data.get("dirs"), list) and md_data["dirs"]:
                md_dirs = _sanitize_dir_list(md_data["dirs"], max_items=HDD_DIRS_MAX_COUNT)
                md_cur = _normalize_dir_path(md_data.get("cur_dir") or cur_dir) or cur_dir
                if md_cur not in md_dirs:
                    md_dirs.append(md_cur)
                return md_dirs, md_cur
        except Exception:
            pass

    # Zaloha pro starsi boxy bez /rt499_movedirs
    rem_roots = []
    rem_dirs = []
    if host_box and host_box.get("ip"):
        ip_s = str(host_box["ip"]).strip()
        with _HDD_DIRS_LOCK:
            entry = HDD_DIRS_CACHE.get("remote", {}).get(ip_s)
            if isinstance(entry, dict):
                rem_roots = list(entry.get("roots", []))
                rem_dirs = list(entry.get("dirs", []))
        if len(rem_dirs) <= 1:
            try:
                _pull_remote_hdd_dirs_from_box(host_box, timeout=3.0)
                with _HDD_DIRS_LOCK:
                    entry = HDD_DIRS_CACHE.get("remote", {}).get(ip_s)
                    if isinstance(entry, dict):
                        rem_roots = list(entry.get("roots", []))
                        rem_dirs = list(entry.get("dirs", []))
            except Exception:
                pass
        if not rem_dirs:
            try:
                rem_dirs = list(get_cached_remote_locations(host_box) or [])
            except Exception:
                rem_dirs = []

    match_root = ""
    for r in sorted(_sanitize_dir_list(rem_roots, max_items=20), key=len, reverse=True):
        if cur_dir == r or cur_dir.startswith(r):
            match_root = r
            break
    if not match_root:
        match_root = _strip_to_movie_root(cur_dir) or cur_dir

    dirs = [
        _normalize_dir_path(d)
        for d in rem_dirs
        if _normalize_dir_path(d) and (
            _normalize_dir_path(d) == match_root
            or _normalize_dir_path(d).startswith(match_root)
        )
    ]
    if match_root and match_root not in dirs:
        dirs.insert(0, match_root)
    elif match_root in dirs:
        dirs.remove(match_root)
        dirs.insert(0, match_root)
    if cur_dir not in dirs:
        dirs.append(cur_dir)
    return _sanitize_dir_list(dirs, max_items=HDD_DIRS_MAX_COUNT), cur_dir


class FreeHddToastScreen(Screen):
    # Plovouci oznameni volneho mista na HDD v pravem hornim rohu (neblokuje ovladac)
    def __init__(self, session):
        Screen.__init__(self, session)
        self.setTitle("")
        self._hide_timer = None

        desktop_w = 1920
        desktop_h = 1080
        try:
            sz = getDesktop(0).size()
            desktop_w = sz.width()
            desktop_h = sz.height()
        except Exception:
            pass

        is_fhd = desktop_w >= 1920
        if is_fhd:
            box_w = 430
            box_h = 68
            margin_r = 44
            margin_t = 36
            pad_x = 16
            font_sz = 32
            border = 2
        else:
            box_w = 300
            box_h = 48
            margin_r = 30
            margin_t = 24
            pad_x = 12
            font_sz = 22
            border = 2

        pos_x = max(10, desktop_w - box_w - margin_r)
        pos_y = margin_t
        inner_w = box_w - (2 * border)
        inner_h = box_h - (2 * border)
        lbl_w = max(80, box_w - (2 * pad_x))
        lbl_h = max(24, box_h - (2 * border))

        self.skin = (
            '<screen name="FreeHddToastScreen" position="%d,%d" size="%d,%d" title="" flags="wfNoBorder" zPosition="10" backgroundColor="#0044aaff">'
            '<eLabel position="%d,%d" size="%d,%d" backgroundColor="#14000000" zPosition="1" />'
            '<widget source="hdd_white" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00ffffff" backgroundColor="#14000000" transparent="1" halign="center" valign="center" noWrap="1" zPosition="2" />'
            '<widget source="hdd_yellow" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00ffdd33" backgroundColor="#14000000" transparent="1" halign="center" valign="center" noWrap="1" zPosition="2" />'
            '<widget source="hdd_red" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00ff5555" backgroundColor="#14000000" transparent="1" halign="center" valign="center" noWrap="1" zPosition="2" />'
            "</screen>"
        ) % (
            pos_x,
            pos_y,
            box_w,
            box_h,
            border,
            border,
            inner_w,
            inner_h,
            pad_x,
            border,
            lbl_w,
            lbl_h,
            font_sz,
            pad_x,
            border,
            lbl_w,
            lbl_h,
            font_sz,
            pad_x,
            border,
            lbl_w,
            lbl_h,
            font_sz,
        )

        self["hdd_white"] = StaticText("")
        self["hdd_yellow"] = StaticText("")
        self["hdd_red"] = StaticText("")
        self.onClose.append(self._stop_hide_timer)

    def _stop_hide_timer(self):
        if self._hide_timer is not None:
            try:
                self._hide_timer.stop()
            except Exception:
                pass
            self._hide_timer = None

    def show_toast(self, text, color_key="white", timeout_ms=8000):
        self._stop_hide_timer()
        txt = str(text or "")
        try:
            self["hdd_white"].setText(txt if color_key == "white" else "")
            self["hdd_yellow"].setText(txt if color_key == "yellow" else "")
            self["hdd_red"].setText(txt if color_key == "red" else "")
            self.show()
            self._hide_timer = eTimer()
            self._hide_timer.callback.append(self.hide_toast)
            self._hide_timer.start(int(timeout_ms or 8000), True)
        except Exception:
            pass

    def hide_toast(self):
        self._stop_hide_timer()
        try:
            self.hide()
        except Exception:
            pass


class DarkOverlayNoticeScreen(Screen):
    # Prekryvne upozorneni na plne cernem podkladu bez zavirani seznamu casovacu pod nim
    def __init__(
        self,
        session,
        text,
        timeout=3,
        border_color="#00666666",
        text_color="#00ffffff",
        green_hint="",
    ):
        Screen.__init__(self, session)
        self.setTitle("")
        self._timeout_timer = None
        self._has_green_hint = bool(str(green_hint or "").strip())

        desktop_w = 1920
        desktop_h = 1080
        try:
            sz = getDesktop(0).size()
            desktop_w = sz.width()
            desktop_h = sz.height()
        except Exception:
            pass

        is_fhd = desktop_w >= 1920
        self.is_fhd = is_fhd
        if is_fhd:
            box_w = 980
            box_h = 238 if self._has_green_hint else 190
            pad_x, pad_y = 32, 20
            font_sz = 30
            hint_font_sz = 24
            hint_h = 36
            sq_sz = 18
            border = 3
        else:
            box_w = 680
            box_h = 168 if self._has_green_hint else 134
            pad_x, pad_y = 22, 14
            font_sz = 21
            hint_font_sz = 17
            hint_h = 28
            sq_sz = 13
            border = 2

        self._box_w = box_w
        self._hint_y = box_h - pad_y - hint_h
        self._hint_h = hint_h
        self._sq_sz = sq_sz
        self._sq_y = self._hint_y + max(0, (hint_h - sq_sz) // 2)

        pos_x = max(0, (desktop_w - box_w) // 2)
        pos_y = max(0, (desktop_h - box_h) // 2)
        inner_w = box_w - (2 * border)
        inner_h = box_h - (2 * border)
        lbl_w = max(100, box_w - (2 * pad_x))
        lbl_h = (
            max(40, self._hint_y - pad_y - 8)
            if self._has_green_hint
            else max(40, box_h - (2 * pad_y))
        )

        green_xml = ""
        if self._has_green_hint:
            green_xml = (
                '<widget name="green_sq" position="%d,%d" size="%d,%d" backgroundColor="#0055ff55" zPosition="3" />'
                '<widget name="green_lbl" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00cccccc" backgroundColor="#00000000" transparent="1" valign="center" noWrap="1" zPosition="3" />'
            ) % (
                pad_x + 260,
                self._sq_y,
                sq_sz,
                sq_sz,
                pad_x + 260 + sq_sz + 8,
                self._hint_y,
                max(120, lbl_w - 280),
                hint_h,
                hint_font_sz,
            )

        self.skin = (
            '<screen name="DarkOverlayNoticeScreen" position="%d,%d" size="%d,%d" title="" flags="wfNoBorder" backgroundColor="%s">'
            '<eLabel position="%d,%d" size="%d,%d" backgroundColor="#00000000" zPosition="1" />'
            '<widget name="notice_lbl" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="%s" backgroundColor="#00000000" halign="center" valign="center" zPosition="2" />'
            "%s"
            "</screen>"
        ) % (
            pos_x,
            pos_y,
            box_w,
            box_h,
            border_color,
            border,
            border,
            inner_w,
            inner_h,
            pad_x,
            pad_y,
            lbl_w,
            lbl_h,
            font_sz,
            text_color,
            green_xml,
        )

        self["notice_lbl"] = Label(str(text or ""))
        if self._has_green_hint:
            self["green_sq"] = Label("")
            self["green_lbl"] = Label(str(green_hint))
            self.onLayoutFinish.append(self._center_green_hint)

        act_map = {
            "ok": self._close_now,
            "cancel": self._close_now,
            "red": self._close_now,
        }
        if self._has_green_hint:
            act_map["green"] = self._close_green

        self["actions"] = ActionMap(
            ["OkCancelActions", "ColorActions"],
            act_map,
            -4,
        )

        self.onClose.append(self._stop_timer)
        if timeout and int(timeout) > 0:
            try:
                self._timeout_timer = eTimer()
                self._timeout_timer.callback.append(self._close_now)
                self._timeout_timer.start(int(timeout) * 1000, True)
            except Exception:
                self._timeout_timer = None

    def _center_green_hint(self):
        try:
            sq = self["green_sq"]
            lbl = self["green_lbl"]
            if sq is None or sq.instance is None or lbl is None or lbl.instance is None:
                return
            lbl.instance.setNoWrap(1)
            txt_w = int(lbl.instance.calculateSize().width())
            if txt_w <= 0:
                return
            gap = 8 if self.is_fhd else 6
            total_w = self._sq_sz + gap + txt_w + 4
            start_x = max(16, (self._box_w - total_w) // 2)
            sq.instance.move(ePoint(start_x, self._sq_y))
            sq.instance.resize(eSize(self._sq_sz, self._sq_sz))
            lbl.instance.move(ePoint(start_x + self._sq_sz + gap, self._hint_y))
            lbl.instance.resize(eSize(txt_w + 4, self._hint_h))
        except Exception:
            pass

    def _stop_timer(self):
        if self._timeout_timer is not None:
            try:
                self._timeout_timer.stop()
            except Exception:
                pass
            self._timeout_timer = None

    def _close_green(self):
        self._stop_timer()
        self.close("GREEN")

    def _close_now(self):
        self._stop_timer()
        self.close(None)


class HandoverBoxSelectScreen(Screen):
    # Prekryvne okno pro vyber ciloveho boxu pri zmene boxu zaznamu (s barevnym zvyraznenim nahravajiciho boxu)
    def __init__(self, session, title, items):
        Screen.__init__(self, session)
        self.setTitle("")
        self._items = list(items or [])

        desktop_w = 1920
        desktop_h = 1080
        try:
            sz = getDesktop(0).size()
            desktop_w = sz.width()
            desktop_h = sz.height()
        except Exception:
            pass

        is_fhd = desktop_w >= 1920
        visible_rows = max(2, min(8, len(self._items)))
        if is_fhd:
            win_w = 1220
            pad_x = 34
            bar_h, sep_h = 66, 2
            title_font = 32
            font_sz = 30
            item_h = 54
            hint_font = 23
            hint_h = 38
            gap_top, gap_bot, pad_bot = 14, 12, 12
        else:
            win_w = 920
            pad_x = 24
            bar_h, sep_h = 48, 1
            title_font = 23
            font_sz = 21
            item_h = 38
            hint_font = 17
            hint_h = 28
            gap_top, gap_bot, pad_bot = 10, 8, 8

        list_y = bar_h + sep_h + gap_top
        list_h = visible_rows * item_h
        sep2_y = list_y + list_h + gap_bot
        hint_y = sep2_y + sep_h + 4
        win_h = hint_y + hint_h + pad_bot
        pos_x = max(20, (desktop_w - win_w) // 2)
        pos_y = max(20, (desktop_h - win_h) // 2)
        inner_w = win_w - (2 * pad_x)

        self.skin = (
            '<screen name="HandoverBoxSelectScreen" position="%d,%d" size="%d,%d" title="" flags="wfNoBorder" backgroundColor="#18000000">'
            '<eLabel position="0,0" size="%d,%d" backgroundColor="#0c181818" zPosition="0" />'
            '<eLabel position="0,%d" size="%d,%d" backgroundColor="#003c3c3c" zPosition="1" />'
            '<widget source="title_lbl" render="Label" position="%d,0" size="%d,%d" font="Regular;%d" foregroundColor="#00ffcc33" backgroundColor="#0c181818" transparent="1" valign="center" noWrap="1" zPosition="2" />'
            '<widget name="list" position="%d,%d" size="%d,%d" font="Regular;%d" itemHeight="%d" backgroundColor="#18000000" transparent="1" scrollbarMode="showOnDemand" enableWrapAround="1" />'
            '<eLabel position="%d,%d" size="%d,%d" backgroundColor="#003c3c3c" zPosition="1" />'
            '<widget source="hint_lbl" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00aaaaaa" backgroundColor="#18000000" transparent="1" halign="center" valign="center" noWrap="1" />'
            "</screen>"
        ) % (
            pos_x, pos_y, win_w, win_h,
            win_w, bar_h,
            bar_h, win_w, sep_h,
            pad_x, inner_w, bar_h, title_font,
            pad_x, list_y, inner_w, list_h, font_sz, item_h,
            pad_x, sep2_y, inner_w, sep_h,
            pad_x, hint_y, inner_w, hint_h, hint_font,
        )

        self["title_lbl"] = StaticText(str(title or ""))
        self["hint_lbl"] = StaticText("OK = Box wählen   |   EXIT = abbrechen")

        flags = RT_HALIGN_LEFT | RT_VALIGN_CENTER
        mc_entries = []
        for it in self._items:
            lbl = str(it[0] or "")
            payload = it[1]
            col = it[2] if len(it) >= 3 else None
            use_col = int(col) if col is not None else 0x00FFFFFF
            col_prefix = ("\c%08x" % int(col)) if col is not None else ""
            disp_lbl = col_prefix + lbl if col_prefix else lbl
            mc_entries.append(
                [
                    (lbl, payload),
                    MultiContentEntryText(
                        pos=(12, 0),
                        size=(inner_w - 24, item_h),
                        font=0,
                        flags=flags,
                        text=disp_lbl,
                        color=use_col,
                        color_sel=use_col,
                    ),
                ]
            )

        self["list"] = MenuList(
            mc_entries,
            enableWrapAround=True,
            content=eListboxPythonMultiContent,
        )
        self["list"].l.setFont(0, gFont("Regular", font_sz))
        self["list"].l.setItemHeight(item_h)

        act_map = {
            "ok": self.keyOk,
            "green": self.keyOk,
            "cancel": self.keyCancel,
            "red": self.keyCancel,
            "up": self.keyUp,
            "down": self.keyDown,
        }
        for n in range(1, 10):
            act_map[str(n)] = lambda idx=(n - 1): self._pick_index(idx)
        self["actions"] = ActionMap(
            ["OkCancelActions", "ColorActions", "DirectionActions", "NumberActions"],
            act_map,
            -2,
        )

    def _pick_index(self, idx):
        if 0 <= idx < len(self._items):
            it = self._items[idx]
            self.close((str(it[0] or ""), it[1]))

    def keyUp(self):
        try:
            self["list"].up()
        except Exception:
            pass

    def keyDown(self):
        try:
            self["list"].down()
        except Exception:
            pass

    def keyOk(self):
        cur = self["list"].getCurrent()
        if cur and isinstance(cur[0], tuple):
            self.close(cur[0])
        else:
            self.close(None)

    def keyCancel(self):
        self.close(None)


class DeleteTimerActionScreen(Screen):
    # Prekryvna volba smazani casovace (pripadne i zaznamu) nad seznamem vsech casovacu
    def __init__(self, session, timer_name, is_recording=False):
        Screen.__init__(self, session)
        self.setTitle("")
        self.is_recording = bool(is_recording)

        desktop_w = 1920
        desktop_h = 1080
        try:
            sz = getDesktop(0).size()
            desktop_w = sz.width()
            desktop_h = sz.height()
        except Exception:
            pass

        is_fhd = desktop_w >= 1920
        if is_fhd:
            box_w = 880
            pad_x, pad_y = 32, 22
            border = 3
            warn_h = 46 if self.is_recording else 0
            warn_gap = 8 if self.is_recording else 0
            title_h = 44
            title_gap = 18
            item_h = 62
            list_h = item_h * 2
            hint_gap = 16
            hint_h = 34
            warn_font = 32
            title_font = 28
            item_font = 34
            hint_font = 24
        else:
            box_w = 620
            pad_x, pad_y = 22, 16
            border = 2
            warn_h = 34 if self.is_recording else 0
            warn_gap = 6 if self.is_recording else 0
            title_h = 32
            title_gap = 12
            item_h = 44
            list_h = item_h * 2
            hint_gap = 12
            hint_h = 26
            warn_font = 22
            title_font = 20
            item_font = 24
            hint_font = 17

        warn_y = pad_y
        title_y = warn_y + warn_h + warn_gap
        list_y = title_y + title_h + title_gap
        hint_y = list_y + list_h + hint_gap
        box_h = hint_y + hint_h + pad_y

        pos_x = max(0, (desktop_w - box_w) // 2)
        pos_y = max(0, (desktop_h - box_h) // 2)
        inner_w = box_w - (2 * border)
        inner_h = box_h - (2 * border)
        content_w = max(120, box_w - (2 * pad_x))
        border_color = "#00ff5555" if self.is_recording else "#00666666"

        warn_xml = ""
        if self.is_recording:
            warn_xml = (
                '<widget source="warn_lbl" render="Label" position="%d,%d" size="%d,%d" '
                'font="Regular;%d" foregroundColor="#00ff5555" backgroundColor="#00000000" '
                'halign="center" valign="center" noWrap="1" zPosition="2" />'
            ) % (pad_x, warn_y, content_w, warn_h, warn_font)

        self.skin = (
            '<screen name="DeleteTimerActionScreen" position="%d,%d" size="%d,%d" title="" flags="wfNoBorder" backgroundColor="%s">'
            '<eLabel position="%d,%d" size="%d,%d" backgroundColor="#00000000" zPosition="1" />'
            "%s"
            '<widget source="title_lbl" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00ffcc33" backgroundColor="#00000000" halign="center" valign="center" noWrap="1" zPosition="2" />'
            '<widget name="list" position="%d,%d" size="%d,%d" font="Regular;%d" itemHeight="%d" backgroundColor="#00000000" transparent="1" scrollbarMode="showNever" enableWrapAround="1" zPosition="2" />'
            '<widget source="hint_lbl" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00aaaaaa" backgroundColor="#00000000" halign="center" valign="center" noWrap="1" zPosition="2" />'
            "</screen>"
        ) % (
            pos_x,
            pos_y,
            box_w,
            box_h,
            border_color,
            border,
            border,
            inner_w,
            inner_h,
            warn_xml,
            pad_x,
            title_y,
            content_w,
            title_h,
            title_font,
            pad_x,
            list_y,
            content_w,
            list_h,
            item_font,
            item_h,
            pad_x,
            hint_y,
            content_w,
            hint_h,
            hint_font,
        )

        if self.is_recording:
            self["warn_lbl"] = StaticText("Achtung, REC wird gestoppt!")
        self["title_lbl"] = StaticText(str(timer_name or ""))
        self["hint_lbl"] = StaticText("OK = bestätigen   |   EXIT = abbrechen")

        flags = RT_HALIGN_CENTER | RT_VALIGN_CENTER
        mc_entries = [
            [
                "TIMER_ONLY",
                MultiContentEntryText(
                    pos=(8, 0),
                    size=(content_w - 16, item_h),
                    font=0,
                    flags=flags,
                    text="Timer löschen",
                    color=0x00FFFFFF,
                    color_sel=0x00FFFFFF,
                ),
            ],
            [
                "TIMER_AND_REC",
                MultiContentEntryText(
                    pos=(8, 0),
                    size=(content_w - 16, item_h),
                    font=0,
                    flags=flags,
                    text="Timer und Aufnahme löschen",
                    color=0x00FF7777,
                    color_sel=0x00FFAAAA,
                ),
            ],
        ]
        self["list"] = MenuList(
            mc_entries,
            enableWrapAround=True,
            content=eListboxPythonMultiContent,
        )
        self["list"].l.setFont(0, gFont("Regular", item_font))
        self["list"].l.setItemHeight(item_h)

        self["actions"] = ActionMap(
            ["OkCancelActions", "DirectionActions"],
            {
                "ok": self.keyOk,
                "cancel": self.keyCancel,
                "up": self.keyUp,
                "down": self.keyDown,
            },
            -2,
        )

    def keyUp(self):
        try:
            self["list"].up()
        except Exception:
            pass

    def keyDown(self):
        try:
            self["list"].down()
        except Exception:
            pass

    def keyOk(self):
        cur = self["list"].getCurrent()
        if cur:
            self.close(cur[0])
        else:
            self.close(None)

    def keyCancel(self):
        self.close(None)


def _timer_selection_key(timer_item):
    if not isinstance(timer_item, dict):
        return None
    return (
        bool(timer_item.get("is_local")),
        str(timer_item.get("tag") or ""),
        int(timer_item.get("begin") or 0),
        int(timer_item.get("end") or 0),
        str(timer_item.get("name") or ""),
    )


class CombinedTimersScreen(Screen):
    def __init__(self, session, title, rows_spec, initial_select_key=None):
        Screen.__init__(self, session)
        self._initial_idx = 0
        if initial_select_key is not None:
            for r_idx, (rt, payload, _txt) in enumerate(rows_spec or []):
                if rt == "TIMER" and isinstance(payload, dict) and _timer_selection_key(payload) == initial_select_key:
                    self._initial_idx = r_idx
                    break
        self.setTitle("Alle Timer")
        self.rows_spec = rows_spec
        self._blink_step = 0
        self._blink_timer = None
        self._width_cache = {}
        self._last_path_text = None
        self._last_rec_info_text = None
        self._closing = False
        self._rec_info_cache = {}
        self._rec_info_inflight = set()
        self._rec_info_lock = threading.Lock()
        self._rec_info_dirty = False
        self._rec_info_active_key = None
        self._rec_info_pending_timer_item = None
        self._rec_info_debounce_timer = None
        self._rec_info_poll_timer = None
        self._delete_in_progress = False
        self._delete_op_timers = []
        self._handover_in_progress = False
        self._handover_timers = []
        self._move_in_progress = False
        self._move_rec_timers = []
        self._zap_prune_timer = None

        desktop_w = 1920
        try:
            desktop_w = getDesktop(0).size().width()
        except Exception:
            pass

        is_fhd = desktop_w >= 1920
        self.is_fhd = is_fhd
        if is_fhd:
            font_sz = int(TIMER_LIST_FONT_FHD)
            item_h = int(font_sz * 1.42)
            rows_h = (840 // item_h) * item_h
            self.skin = (
                '<screen name="CombinedTimersScreen" position="50,55" size="1820,970" title="Alle Timer">'
                '<widget source="title_text" render="Label" position="25,16" size="1010,50" font="Regular;34" foregroundColor="#00ffcc33" valign="center" noWrap="1" />'
                '<widget source="path_text" render="Label" position="1045,8" size="750,34" font="Regular;26" foregroundColor="#00aaaaaa" halign="right" valign="center" noWrap="1" />'
                '<widget source="rec_info_text" render="Label" position="1045,42" size="750,34" font="Regular;26" foregroundColor="#00aaaaaa" halign="right" valign="center" noWrap="1" />'
                + ('<widget name="list" position="25,82" size="1770,%d" font="Regular;%d" itemHeight="%d" scrollbarMode="showOnDemand" enableWrapAround="1" />' % (rows_h, font_sz, item_h))
                + '<widget name="hint_left" position="25,922" size="520,38" font="Regular;20" foregroundColor="#00aaaaaa" transparent="1" valign="center" noWrap="1" />'
                + '<widget name="sq_red" position="555,932" size="18,18" backgroundColor="#00ff5555" zPosition="2" />'
                + '<widget name="hint_red_txt" position="580,922" size="120,38" font="Regular;20" foregroundColor="#00aaaaaa" transparent="1" valign="center" noWrap="1" />'
                + '<widget name="sq_green" position="710,932" size="18,18" backgroundColor="#0055ff55" zPosition="2" />'
                + '<widget name="hint_green_txt" position="735,922" size="190,38" font="Regular;20" foregroundColor="#00aaaaaa" transparent="1" valign="center" noWrap="1" />'
                + '<widget name="sq_yellow" position="935,932" size="18,18" backgroundColor="#00ffdd33" zPosition="2" />'
                + '<widget name="hint_yellow_txt" position="960,922" size="190,38" font="Regular;20" foregroundColor="#00aaaaaa" transparent="1" valign="center" noWrap="1" />'
                + '<widget name="sq_blue" position="1160,932" size="18,18" backgroundColor="#0055aaff" zPosition="2" />'
                + '<widget name="hint_blue_txt" position="1185,922" size="480,38" font="Regular;20" foregroundColor="#00aaaaaa" transparent="1" valign="center" noWrap="1" />'
                + '<widget source="ver_lbl" render="Label" position="1675,926" size="120,32" font="Regular;20" foregroundColor="#00666666" halign="right" valign="center" noWrap="1" />'
                + ('<widget name="measure_lbl" position="0,0" size="800,%d" font="Regular;%d" transparent="1" noWrap="1" />' % (item_h, font_sz))
                + "</screen>"
            )
        else:
            font_sz = int(TIMER_LIST_FONT_HD)
            item_h = int(font_sz * 1.40)
            rows_h = (546 // item_h) * item_h
            self.skin = (
                '<screen name="CombinedTimersScreen" position="30,35" size="1220,650" title="Alle Timer">'
                '<widget source="title_text" render="Label" position="15,10" size="670,36" font="Regular;24" foregroundColor="#00ffcc33" valign="center" noWrap="1" />'
                '<widget source="path_text" render="Label" position="695,4" size="510,24" font="Regular;18" foregroundColor="#00aaaaaa" halign="right" valign="center" noWrap="1" />'
                '<widget source="rec_info_text" render="Label" position="695,28" size="510,24" font="Regular;18" foregroundColor="#00aaaaaa" halign="right" valign="center" noWrap="1" />'
                + ('<widget name="list" position="15,56" size="1190,%d" font="Regular;%d" itemHeight="%d" scrollbarMode="showOnDemand" enableWrapAround="1" />' % (rows_h, font_sz, item_h))
                + '<widget name="hint_left" position="15,607" size="340,30" font="Regular;14" foregroundColor="#00aaaaaa" transparent="1" valign="center" noWrap="1" />'
                + '<widget name="sq_red" position="362,616" size="13,13" backgroundColor="#00ff5555" zPosition="2" />'
                + '<widget name="hint_red_txt" position="380,607" size="84,30" font="Regular;14" foregroundColor="#00aaaaaa" transparent="1" valign="center" noWrap="1" />'
                + '<widget name="sq_green" position="470,616" size="13,13" backgroundColor="#0055ff55" zPosition="2" />'
                + '<widget name="hint_green_txt" position="488,607" size="126,30" font="Regular;14" foregroundColor="#00aaaaaa" transparent="1" valign="center" noWrap="1" />'
                + '<widget name="sq_yellow" position="620,616" size="13,13" backgroundColor="#00ffdd33" zPosition="2" />'
                + '<widget name="hint_yellow_txt" position="638,607" size="126,30" font="Regular;14" foregroundColor="#00aaaaaa" transparent="1" valign="center" noWrap="1" />'
                + '<widget name="sq_blue" position="770,616" size="13,13" backgroundColor="#0055aaff" zPosition="2" />'
                + '<widget name="hint_blue_txt" position="788,607" size="320,30" font="Regular;14" foregroundColor="#00aaaaaa" transparent="1" valign="center" noWrap="1" />'
                + '<widget source="ver_lbl" render="Label" position="1115,609" size="90,26" font="Regular;15" foregroundColor="#00666666" halign="right" valign="center" noWrap="1" />'
                + ('<widget name="measure_lbl" position="0,0" size="600,%d" font="Regular;%d" transparent="1" noWrap="1" />' % (item_h, font_sz))
                + "</screen>"
            )

        self.item_h = item_h
        mc_entries = self._build_entries(blink_step=0)

        self["title_text"] = StaticText(title)
        self["path_text"] = StaticText("")
        self["rec_info_text"] = StaticText("")
        self["hint_left"] = Label("OK/Play = abspielen | REC = Aufnahme stoppen |")
        self["hint_red_txt"] = Label("= löschen |")
        self["hint_green_txt"] = Label("= Treffer suchen |")
        self["hint_yellow_txt"] = Label("/ MENÜ = Boxen |")
        self._blue_hint_variants = (
            "= REC-Ende ändern | STOP = Box ändern | EXIT = schließen",
            "= REC-Ende ändern | STOP = Box ändern",
            "= REC-Ende ändern | EXIT = schließen",
        )
        self["hint_blue_txt"] = Label(self._blue_hint_variants[0])
        self["sq_red"] = Label("")
        self["sq_green"] = Label("")
        self["sq_yellow"] = Label("")
        self["sq_blue"] = Label("")
        self["ver_lbl"] = StaticText("ver.%s" % PLUGIN_VERSION)
        self["measure_lbl"] = Label("")
        self["list"] = MenuList(
            mc_entries,
            enableWrapAround=True,
            content=eListboxPythonMultiContent,
        )
        self["list"].l.setFont(0, gFont("Regular", font_sz))
        self["list"].l.setItemHeight(item_h)

        # Vyssi priorita (-3) pro OK/barevna/REC tlacitka, aby InfobarSeekActions nesebral KEY_OK
        self["actions"] = ActionMap(
            ["OkCancelActions", "ColorActions", "MenuActions", "InfobarInstantRecord", "EPGSelectActions"],
            {
                "ok": self.keyOk,
                "cancel": self.keyCancel,
                "red": self.keyRed,
                "green": self.keyGreen,
                "yellow": self.keySetup,
                "blue": self.keyBlue,
                "menu": self.keySetup,
                "instantRecord": self.keyRec,
                "timerAdd": self.keyRec,
            },
            -3,
        )
        # Zabrani tomu, aby uvolneni bezne sipky vpravo (KEY_RIGHT) spadlo do InfobarSeekActions.seekFwd
        self["dir_guard_actions"] = ActionMap(
            ["DirectionActions"],
            {
                "rightUp": self._noop,
            },
            -3,
        )
        self["play_actions"] = ActionMap(
            ["MediaPlayerActions", "MoviePlayerActions", "InfobarSeekActions"],
            {
                "play": self.keyPlay,
                "playpauseService": self.keyPlay,
                "unPauseService": self.keyPlay,
                "stop": self.keyStop,
                "record": self.keyRec,
                "seekFwd": self.keyMoveRecording,
                "fastforward": self.keyMoveRecording,
            },
            -2,
        )

        has_blink_row = any(
            row_type == "TIMER"
            and (
                _is_infinite_timer(payload)
                or _is_duplicate_active(payload)
                or _get_truncated_recording_state(payload) is not None
            )
            for row_type, payload, _text in rows_spec
        )
        if has_blink_row:
            try:
                self._blink_timer = eTimer()
                self._blink_timer.callback.append(self._toggle_blink)
                self._blink_timer.start(800, False)
            except Exception:
                self._blink_timer = None

        self._schedule_zap_prune_check()
        try:
            self["list"].onSelectionChanged.append(self._update_selected_path)
        except Exception:
            pass
        self._update_selected_path()
        self.onClose.append(self._on_screen_close)
        self.onLayoutFinish.append(self._apply_initial_selection)
        self.onLayoutFinish.append(self._hide_measure_lbl)
        self.onLayoutFinish.append(self._layout_bottom_legend)
        self.onLayoutFinish.append(self._update_selected_path)

    def _apply_initial_selection(self):
        try:
            if self._initial_idx > 0 and self._initial_idx < len(self.rows_spec):
                self["list"].moveToIndex(self._initial_idx)
        except Exception:
            pass

    def _layout_bottom_legend(self):
        # Dynamicke zarovnani dolni legendy a 4 barevnych ctverecku podle realne sirky fontu
        try:
            if self.is_fhd:
                x = 25
                y = 922
                h = 38
                sq_y = 932
                sq_sz = 18
                gap_before_sq = 10
                gap_after_sq = 6
                max_x = 1668
            else:
                x = 15
                y = 607
                h = 30
                sq_y = 616
                sq_sz = 13
                gap_before_sq = 6
                gap_after_sq = 4
                max_x = 1110

            seq = (
                ("hint_left", False),
                ("sq_red", True),
                ("hint_red_txt", False),
                ("sq_green", True),
                ("hint_green_txt", False),
                ("sq_yellow", True),
                ("hint_yellow_txt", False),
                ("sq_blue", True),
                ("hint_blue_txt", False),
            )
            for idx, (wname, is_sq) in enumerate(seq):
                w = self[wname]
                if w is None or w.instance is None:
                    return
                if is_sq:
                    w.instance.move(ePoint(x, sq_y))
                    w.instance.resize(eSize(sq_sz, sq_sz))
                    x += sq_sz + gap_after_sq
                else:
                    w.instance.setNoWrap(1)
                    measured_w = int(w.instance.calculateSize().width())
                    if measured_w <= 0:
                        return
                    if idx == len(seq) - 1:
                        avail_w = max(40, max_x - x)
                        # Pokud se STOP + EXIT nevejde v aktualnim fontu/jazyku, vyzkousime kratsi varianty
                        if measured_w + 4 > avail_w and hasattr(self, "_blue_hint_variants"):
                            for cand_txt in self._blue_hint_variants[1:]:
                                w.setText(cand_txt)
                                cand_w = int(w.instance.calculateSize().width())
                                if cand_w > 0:
                                    measured_w = cand_w
                                if measured_w + 4 <= avail_w:
                                    break
                        final_w = avail_w
                    else:
                        final_w = measured_w + 4
                    w.instance.move(ePoint(x, y))
                    w.instance.resize(eSize(final_w, h))
                    x += final_w + gap_before_sq
        except Exception:
            pass

    def _on_screen_close(self):
        self._closing = True
        self._stop_blink_timer()
        self._stop_rec_info_timers()
        self._stop_delete_op_timers()
        self._stop_handover_timers()
        self._stop_move_rec_timers()
        self._stop_zap_prune_timer()

    def _stop_rec_info_debounce(self):
        if self._rec_info_debounce_timer is not None:
            try:
                self._rec_info_debounce_timer.stop()
            except Exception:
                pass
            self._rec_info_debounce_timer = None

    def _stop_rec_info_poll(self):
        if self._rec_info_poll_timer is not None:
            try:
                self._rec_info_poll_timer.stop()
            except Exception:
                pass
            self._rec_info_poll_timer = None

    def _stop_rec_info_timers(self):
        self._stop_rec_info_debounce()
        self._stop_rec_info_poll()

    def _set_rec_info_text(self, txt):
        val = str(txt or "")
        if val != self._last_rec_info_text:
            self._last_rec_info_text = val
            try:
                self["rec_info_text"].setText(val)
            except Exception:
                pass

    def _timer_info_key(self, t_item):
        return (
            bool(t_item.get("is_local")),
            str(t_item.get("tag") or ""),
            int(t_item.get("begin") or 0),
            int(t_item.get("end") or 0),
            str(t_item.get("filename") or ""),
            str(t_item.get("name") or ""),
        )

    def _update_rec_info_for_timer(self, t_item, is_finished):
        if not is_finished or not isinstance(t_item, dict):
            self._rec_info_active_key = None
            self._rec_info_pending_timer_item = None
            self._stop_rec_info_debounce()
            self._set_rec_info_text("")
            return

        t_key = self._timer_info_key(t_item)
        self._rec_info_active_key = t_key

        # Okamzite zobrazeni z globalni RAM/flash cache bez debouncu a bez buzeni HDD
        global_txt = _get_cached_rec_stats_text(t_item)
        if global_txt:
            self._stop_rec_info_debounce()
            with self._rec_info_lock:
                self._rec_info_cache[t_key] = global_txt
            self._set_rec_info_text(global_txt)
            return

        with self._rec_info_lock:
            cached_txt = self._rec_info_cache.get(t_key)
            already_inflight = t_key in self._rec_info_inflight

        if cached_txt is not None:
            self._stop_rec_info_debounce()
            self._set_rec_info_text(cached_txt)
            return

        self._set_rec_info_text("")
        if already_inflight:
            return

        # Debounce 150 ms pri rychlem listovani pres vice Hotovo radku
        self._rec_info_pending_timer_item = (t_key, t_item)
        self._stop_rec_info_debounce()
        try:
            self._rec_info_debounce_timer = eTimer()
            self._rec_info_debounce_timer.callback.append(self._kick_rec_info_fetch)
            self._rec_info_debounce_timer.start(150, True)
        except Exception:
            self._rec_info_debounce_timer = None
            self._kick_rec_info_fetch()

    def _kick_rec_info_fetch(self):
        self._stop_rec_info_debounce()
        if self._closing or not self._rec_info_pending_timer_item:
            return
        t_key, t_item = self._rec_info_pending_timer_item
        if t_key != self._rec_info_active_key:
            return

        with self._rec_info_lock:
            if t_key in self._rec_info_cache:
                cached_txt = self._rec_info_cache[t_key]
                self._set_rec_info_text(cached_txt)
                return
            if t_key in self._rec_info_inflight:
                return
            self._rec_info_inflight.add(t_key)

        if self._rec_info_poll_timer is None:
            try:
                self._rec_info_poll_timer = eTimer()
                self._rec_info_poll_timer.callback.append(self._poll_rec_info_results)
                self._rec_info_poll_timer.start(120, False)
            except Exception:
                self._rec_info_poll_timer = None

        def _worker(key_arg, item_arg):
            txt_res = ""
            try:
                txt_res = _resolve_recording_meta_text(item_arg)
            except Exception:
                txt_res = ""
            with self._rec_info_lock:
                self._rec_info_cache[key_arg] = txt_res
                self._rec_info_inflight.discard(key_arg)
                self._rec_info_dirty = True

        try:
            threading.Thread(target=_worker, args=(t_key, t_item), daemon=True).start()
        except Exception:
            with self._rec_info_lock:
                self._rec_info_inflight.discard(t_key)

    def _poll_rec_info_results(self):
        if self._closing:
            self._stop_rec_info_poll()
            return
        dirty = False
        done = False
        active_txt = None
        with self._rec_info_lock:
            if self._rec_info_dirty:
                dirty = True
                self._rec_info_dirty = False
            if self._rec_info_active_key in self._rec_info_cache:
                active_txt = self._rec_info_cache[self._rec_info_active_key]
            if not self._rec_info_inflight:
                done = True
        if dirty and active_txt is not None:
            self._set_rec_info_text(active_txt)
        if done:
            self._stop_rec_info_poll()

    def _update_selected_path(self):
        path_txt = ""
        show_play = False
        cur_item = None
        try:
            cur = self["list"].getCurrent()
            if cur and isinstance(cur[0], dict):
                cur_item = cur[0]
                path_txt = str(cur_item.get("dirname") or "").strip()
                show_play = _is_timer_finished_recording(cur_item)
        except Exception:
            path_txt = ""
            show_play = False
            cur_item = None
        if path_txt != self._last_path_text:
            self._last_path_text = path_txt
            try:
                self["path_text"].setText(path_txt)
            except Exception:
                pass
        self._update_rec_info_for_timer(cur_item, show_play)

    def _hide_measure_lbl(self):
        try:
            self["measure_lbl"].hide()
        except Exception:
            pass
        if self._blink_timer is not None:
            try:
                idx = self["list"].getSelectedIndex()
                self["list"].setList(self._build_entries(blink_step=self._blink_step))
                if idx is not None and idx >= 0:
                    self["list"].moveToIndex(idx)
            except Exception:
                pass

    def _measure_text(self, text, fallback_w):
        key = str(text)
        cached = self._width_cache.get(key)
        if cached is not None:
            return cached
        try:
            lbl = self["measure_lbl"]
            if lbl is not None and lbl.instance is not None:
                lbl.instance.setNoWrap(1)
                lbl.setText(key)
                sz = lbl.instance.calculateSize()
                lbl.setText("")
                w = int(sz.width())
                if w > 0:
                    self._width_cache[key] = w
                    return w
        except Exception:
            pass
        return int(fallback_w)

    def _build_entries(self, blink_step=0):
        mc_entries = []
        for row_type, payload, text in self.rows_spec:
            if row_type == "TIMER":
                mc_entries.append(
                    _build_timer_entry(
                        payload,
                        self.is_fhd,
                        self.item_h,
                        blink_step=blink_step,
                        measure_fn=self._measure_text,
                    )
                )
            else:
                b_color = 0x00FF7777 if payload == "OFFLINE_INFO" else 0x00FFCC33
                mc_entries.append(
                    _build_banner_entry(
                        payload, text, self.is_fhd, self.item_h, color=b_color
                    )
                )
        return mc_entries

    def _toggle_blink(self):
        try:
            self._blink_step = (self._blink_step + 1) % 12
            idx = self["list"].getSelectedIndex()
            self["list"].setList(self._build_entries(blink_step=self._blink_step))
            if idx is not None and idx >= 0:
                self["list"].moveToIndex(idx)
        except Exception:
            pass

    def _stop_blink_timer(self):
        if self._blink_timer is not None:
            try:
                self._blink_timer.stop()
            except Exception:
                pass
            self._blink_timer = None

    def keyOk(self):
        cur = self["list"].getCurrent()
        if not cur:
            return
        if not isinstance(cur[0], dict):
            self.close(("SELECT", cur[0]))
            return
        self.keyPlay()

    def _show_dark_notice(self, msg, timeout=2, border_color="#00666666", text_color="#00ffffff"):
        self.session.open(
            DarkOverlayNoticeScreen,
            msg,
            timeout=timeout,
            border_color=border_color,
            text_color=text_color,
        )

    def _remove_row_in_place(self, t_item, cur_idx):
        # Odstraneni radku primo v otevrenem seznamu pri zachovani presne pozice kurzoru
        rem_idx = None
        if (
            cur_idx is not None
            and 0 <= cur_idx < len(self.rows_spec)
            and self.rows_spec[cur_idx][0] == "TIMER"
            and self.rows_spec[cur_idx][1] is t_item
        ):
            rem_idx = cur_idx
        else:
            for i, (rt, payload, _txt) in enumerate(self.rows_spec):
                if rt == "TIMER" and payload is t_item:
                    rem_idx = i
                    break
        if rem_idx is None:
            return

        del self.rows_spec[rem_idx]
        target_idx = rem_idx

        # Aktualizace nebo odstraneni horniho banneru hromadneho mazani
        now_ts = int(time.time())
        fin_cnt = sum(
            1
            for rt, payload, _txt in self.rows_spec
            if rt == "TIMER" and _is_finished_or_failed(payload, now_ts)
        )
        cleanup_idx = None
        for i, (rt, payload, _txt) in enumerate(self.rows_spec):
            if rt == "BANNER" and payload == "CLEANUP_ALL":
                cleanup_idx = i
                break
        if cleanup_idx is not None:
            if fin_cnt > 0:
                self.rows_spec[cleanup_idx] = (
                    "BANNER",
                    "CLEANUP_ALL",
                    ">>> ALLE FERTIGEN & FEHLGESCHLAGENEN LÖSCHEN (%d) <<<" % fin_cnt,
                )
            else:
                del self.rows_spec[cleanup_idx]
                if cleanup_idx < target_idx:
                    target_idx = max(0, target_idx - 1)

        if not self.rows_spec:
            self.rows_spec.append(
                ("BANNER", "OPEN_SETUP", "Keine Timer vorhanden (GELBE Taste = Box-Einstellungen)")
            )

        # Okamzity prepocet dublovanych casovacu (Double) u zbyvajicich radku bez zavirani okna
        rem_timers = [
            payload
            for rt, payload, _txt in self.rows_spec
            if rt == "TIMER" and isinstance(payload, dict)
        ]
        _recompute_duplicate_timer_flags(rem_timers, now_ts)
        has_blink_row = any(
            rt == "TIMER"
            and (
                _is_infinite_timer(payload)
                or _is_duplicate_active(payload)
                or _get_truncated_recording_state(payload) is not None
            )
            for rt, payload, _txt in self.rows_spec
        )
        if not has_blink_row:
            self._stop_blink_timer()
            self._blink_step = 0

        mc_entries = self._build_entries(blink_step=self._blink_step)
        self["list"].setList(mc_entries)
        if mc_entries:
            target_idx = max(0, min(target_idx, len(mc_entries) - 1))
            self["list"].moveToIndex(target_idx)
        self._update_selected_path()

    def _stop_delete_op_timers(self):
        for tm in list(self._delete_op_timers):
            try:
                tm.stop()
            except Exception:
                pass
        self._delete_op_timers = []

    def _delete_waiting_timer_now(self, t_item, cur_idx):
        if t_item.get("is_local"):
            ok, statetext = _delete_local_timer_raw(self.session, t_item)
            if ok:
                _remove_rec_stats_for_timers([t_item])
                self._remove_row_in_place(t_item, cur_idx)
                self._show_dark_notice(
                    "Lösche Timer:\n%s" % t_item["name"],
                    timeout=2,
                    border_color="#00666666",
                    text_color="#00ffffff",
                )
            else:
                self._show_dark_notice(
                    "Fehler beim Löschen des lokalen Timers:\n%s" % statetext,
                    timeout=5,
                    border_color="#00ff5555",
                    text_color="#00ff7777",
                )
            return

        box = t_item.get("box")
        if not box:
            return
        try:
            state_ok, statetext = _delete_single_timer_raw(box, t_item)
            if state_ok:
                _remove_rec_stats_for_timers([t_item])
                sync_timer_cache_async()
                self._remove_row_in_place(t_item, cur_idx)
                self._show_dark_notice(
                    "Lösche Timer:\n%s" % t_item["name"],
                    timeout=2,
                    border_color="#00666666",
                    text_color="#00ffffff",
                )
            else:
                self._show_dark_notice(
                    "Box %s hat das Löschen abgelehnt:\n%s" % (box["name"], statetext),
                    timeout=5,
                    border_color="#00ff5555",
                    text_color="#00ff7777",
                )
        except urllib.error.HTTPError as e:
            self._show_dark_notice(
                "HTTP-Fehler beim Löschen auf %s: %s" % (box["name"], e.code),
                timeout=5,
                border_color="#00ff5555",
                text_color="#00ff7777",
            )
        except urllib.error.URLError as e:
            self._show_dark_notice(
                "Verbindung zu %s fehlgeschlagen:\n%s" % (box["name"], e.reason),
                timeout=5,
                border_color="#00ff5555",
                text_color="#00ff7777",
            )
        except Exception as e:
            self._show_dark_notice(
                "Fehler beim Löschen (%s):\n%s" % (box["name"], str(e)),
                timeout=5,
                border_color="#00ff5555",
                text_color="#00ff7777",
            )

    def _run_async_delete_flow(self, t_item, cur_idx, was_recording, delete_recording):
        if self._delete_in_progress or self._closing:
            return
        self._delete_in_progress = True
        orig_end = int(t_item.get("end") or 0)
        rec_snap = dict(t_item)

        if was_recording:
            wait_tpl = "Stoppe REC, lösche Timer und Aufnahme...\n%s" if delete_recording else "Stoppe REC und lösche Timer...\n%s"
        else:
            wait_tpl = "Lösche Timer und Aufnahme...\n%s"
        wait_txt = wait_tpl % t_item["name"]

        state = {
            "done": False,
            "timer_deleted": False,
            "ok": False,
            "msg": "",
            "is_err": False,
        }

        def _finish_ui(_res=None):
            self._delete_in_progress = False
            if self._closing:
                return
            if state["timer_deleted"]:
                _remove_rec_stats_for_timers([t_item])
                sync_timer_cache_async()
                self._remove_row_in_place(t_item, cur_idx)
            if state["msg"]:
                self._show_dark_notice(
                    state["msg"],
                    timeout=5 if state["is_err"] else 3,
                    border_color="#00ff5555" if state["is_err"] else "#00666666",
                    text_color="#00ff7777" if state["is_err"] else "#00ffffff",
                )

        wait_dlg = None
        try:
            wait_dlg = self.session.openWithCallback(
                _finish_ui,
                MessageBox,
                wait_txt,
                MessageBox.TYPE_INFO,
                enable_input=False,
            )
        except Exception:
            wait_dlg = None

        def _close_wait_and_finish():
            if wait_dlg is not None:
                try:
                    wait_dlg.close()
                    return
                except Exception:
                    pass
            _finish_ui()

        def _start_bg_file_delete():
            def _file_worker():
                try:
                    if was_recording:
                        time.sleep(0.9)
                    ok_rec, rec_txt = _delete_recording_for_timer(rec_snap)
                    if ok_rec:
                        state["ok"] = True
                        state["is_err"] = False
                        state["msg"] = (
                            "REC gestoppt, Timer und Aufnahme gelöscht:\n%s" if was_recording else "Timer und Aufnahme gelöscht:\n%s"
                        ) % t_item["name"]
                    else:
                        state["ok"] = False
                        state["is_err"] = True
                        state["msg"] = "Timer gelöscht, aber Löschen der Aufnahme fehlgeschlagen:\n%s" % rec_txt
                except Exception as e:
                    state["ok"] = False
                    state["is_err"] = True
                    state["msg"] = "Timer gelöscht, aber Löschen der Aufnahme fehlgeschlagen:\n%s" % str(e)
                finally:
                    state["done"] = True

            poll_tm = eTimer()
            self._delete_op_timers.append(poll_tm)

            def _check_file_done():
                if not state["done"]:
                    return
                try:
                    poll_tm.stop()
                except Exception:
                    pass
                try:
                    self._delete_op_timers.remove(poll_tm)
                except Exception:
                    pass
                _close_wait_and_finish()

            poll_tm.callback.append(_check_file_done)
            poll_tm.start(120, False)
            threading.Thread(target=_file_worker, daemon=True).start()

        # 1. Lokalni casovac: RecordTimer operace musi bezet v hlavnim GUI vlakne
        if t_item.get("is_local"):
            t_obj = t_item.get("local_obj")
            if t_obj is not None:
                cur_fn = _get_timer_entry_filename(t_obj)
                if cur_fn:
                    rec_snap["filename"] = cur_fn

            def _after_local_stop():
                if t_obj is not None:
                    cur_fn2 = _get_timer_entry_filename(t_obj)
                    if cur_fn2:
                        rec_snap["filename"] = cur_fn2
                ok_del, del_txt = _delete_local_timer_raw(self.session, t_item)
                clear_truncated_instant_rec(None, orig_end)
                if not ok_del:
                    state["timer_deleted"] = False
                    state["ok"] = False
                    state["is_err"] = True
                    state["msg"] = "Fehler beim Löschen des lokalen Timers:\n%s" % del_txt
                    state["done"] = True
                    _close_wait_and_finish()
                    return
                state["timer_deleted"] = True
                if not delete_recording:
                    state["ok"] = True
                    state["is_err"] = False
                    state["msg"] = (
                        "REC gestoppt, Timer gelöscht:\n%s" if was_recording else "Lösche Timer:\n%s"
                    ) % t_item["name"]
                    state["done"] = True
                    _close_wait_and_finish()
                    return
                _start_bg_file_delete()

            if was_recording:
                ok_stop, stop_txt = _stop_local_timer_raw(self.session, t_item)
                if not ok_stop:
                    state["ok"] = False
                    state["is_err"] = True
                    state["msg"] = "Fehler beim Stoppen der lokalen Aufnahme:\n%s" % stop_txt
                    state["done"] = True
                    _close_wait_and_finish()
                    return
                delay_tm = eTimer()
                self._delete_op_timers.append(delay_tm)

                def _on_stop_settled():
                    try:
                        delay_tm.stop()
                    except Exception:
                        pass
                    try:
                        self._delete_op_timers.remove(delay_tm)
                    except Exception:
                        pass
                    _after_local_stop()

                delay_tm.callback.append(_on_stop_settled)
                delay_tm.start(450, True)
            else:
                _after_local_stop()
            return

        # 2. Vzdaleny casovac: kompletni stop + smazani casovace (+ smazani souboru) ve vlakne na pozadi
        box = t_item.get("box")
        if not box:
            self._delete_in_progress = False
            _close_wait_and_finish()
            return

        def _remote_worker():
            try:
                if was_recording:
                    ok_del, del_txt, found_fn = _stop_and_delete_remote_timer_raw(box, t_item)
                    if found_fn and not rec_snap.get("filename"):
                        rec_snap["filename"] = found_fn
                    if not ok_del:
                        state["ok"] = False
                        state["is_err"] = True
                        state["msg"] = "Box %s hat Stoppen/Löschen abgelehnt:\n%s" % (box["name"], del_txt)
                        return
                else:
                    pre_res = None
                    if delete_recording and not str(rec_snap.get("filename") or "").strip():
                        c_hip, c_pth = _get_cached_rec_location(rec_snap)
                        if not (c_hip and c_pth):
                            try:
                                pm, pp, pb, _pd, _ps = _resolve_recording_source_full(
                                    rec_snap, need_stats=False
                                )
                                if pm in ("LOCAL", "REMOTE") and pp:
                                    pre_res = (pm, pp, pb)
                            except Exception:
                                pre_res = None
                    ok_del, del_txt = _delete_single_timer_raw(box, t_item)
                    if not ok_del:
                        state["ok"] = False
                        state["is_err"] = True
                        state["msg"] = "Box %s hat das Löschen abgelehnt:\n%s" % (box["name"], del_txt)
                        return

                state["timer_deleted"] = True
                if not delete_recording:
                    state["ok"] = True
                    state["is_err"] = False
                    state["msg"] = (
                        "REC gestoppt, Timer gelöscht:\n%s" if was_recording else "Lösche Timer:\n%s"
                    ) % t_item["name"]
                    return

                if was_recording:
                    pre_res = None
                    time.sleep(0.9)
                ok_rec, rec_txt = _delete_recording_for_timer(rec_snap, pre_resolved=pre_res)
                if ok_rec:
                    state["ok"] = True
                    state["is_err"] = False
                    state["msg"] = (
                        "REC gestoppt, Timer und Aufnahme gelöscht:\n%s" if was_recording else "Timer und Aufnahme gelöscht:\n%s"
                    ) % t_item["name"]
                else:
                    state["ok"] = False
                    state["is_err"] = True
                    state["msg"] = "Timer gelöscht, aber Löschen der Aufnahme fehlgeschlagen:\n%s" % rec_txt
            except urllib.error.HTTPError as e:
                state["ok"] = False
                state["is_err"] = True
                state["msg"] = "HTTP-Fehler beim Löschen auf %s: %s" % (box["name"], e.code)
            except urllib.error.URLError as e:
                state["ok"] = False
                state["is_err"] = True
                state["msg"] = "Verbindung zu %s fehlgeschlagen:\n%s" % (box["name"], e.reason)
            except Exception as e:
                state["ok"] = False
                state["is_err"] = True
                state["msg"] = "Fehler beim Löschen (%s):\n%s" % (box["name"], str(e))
            finally:
                state["done"] = True

        poll_tm = eTimer()
        self._delete_op_timers.append(poll_tm)

        def _check_remote_done():
            if not state["done"]:
                return
            try:
                poll_tm.stop()
            except Exception:
                pass
            try:
                self._delete_op_timers.remove(poll_tm)
            except Exception:
                pass
            _close_wait_and_finish()

        poll_tm.callback.append(_check_remote_done)
        poll_tm.start(120, False)
        threading.Thread(target=_remote_worker, daemon=True).start()

    def keyRed(self):
        if self._delete_in_progress:
            return
        cur = self["list"].getCurrent()
        if not cur or not isinstance(cur[0], dict):
            return
        t_item = cur[0]
        cur_idx = self["list"].getSelectedIndex()
        is_rec = _is_timer_recording_now(t_item)
        is_fin = _is_timer_finished_recording(t_item)

        if is_rec or is_fin:
            def _on_delete_choice(choice):
                if choice not in ("TIMER_ONLY", "TIMER_AND_REC"):
                    return
                del_rec = (choice == "TIMER_AND_REC")
                if (not is_rec) and (not del_rec):
                    self._delete_waiting_timer_now(t_item, cur_idx)
                    return
                self._run_async_delete_flow(
                    t_item,
                    cur_idx,
                    was_recording=is_rec,
                    delete_recording=del_rec,
                )

            self.session.openWithCallback(
                _on_delete_choice,
                DeleteTimerActionScreen,
                t_item.get("name", ""),
                is_recording=is_rec,
            )
            return

        self._delete_waiting_timer_now(t_item, cur_idx)

    def keyGreen(self):
        cur = self["list"].getCurrent()
        if not cur or not isinstance(cur[0], dict):
            return
        t_item = cur[0]
        existing_timers = [
            payload
            for rt, payload, _txt in self.rows_spec
            if rt == "TIMER" and isinstance(payload, dict)
        ]

        def _open_other_episodes():
            ep_matches = _find_other_episodes_epg_events(
                t_item, existing_timers=existing_timers
            )
            if not ep_matches:
                self._show_dark_notice(
                    "Keine weiteren Folgen mit gleichem Namen im EPG gefunden.",
                    timeout=3,
                    border_color="#00ffcc33",
                    text_color="#00ffcc33",
                )
                return

            ep_base, _ep_nums, _ep_q = _extract_series_signature(
                t_item.get("name") or ""
            )
            ep_title = "Weitere Folgen im EPG: %s" % (ep_base or str(t_item.get("name") or ""))

            def _on_ep_picked(picked_ev):
                if isinstance(picked_ev, dict):
                    self.close(("ADD_SAME_EPG", picked_ev))

            self.session.openWithCallback(
                _on_ep_picked,
                SameEpgMatchesScreen,
                ep_title,
                ep_matches,
                show_channel=True,
                green_hint="",
            )

        matches = _find_same_name_epg_events(t_item, existing_timers=existing_timers)
        if not matches:
            def _on_not_found_closed(res=None):
                if res == "GREEN":
                    _open_other_episodes()

            self.session.openWithCallback(
                _on_not_found_closed,
                DarkOverlayNoticeScreen,
                "Keine Sendung mit gleichem Namen im EPG gefunden.",
                timeout=4,
                border_color="#00ffcc33",
                text_color="#00ffcc33",
                green_hint="= weitere Folgen suchen",
            )
            return

        sname = str(t_item.get("sname") or "")
        t_name = str(t_item.get("name") or "")
        box_title = "Treffer im EPG (%s): %s" % (sname, t_name)

        def _on_same_picked(picked_ev):
            if picked_ev == "FIND_OTHER_EPISODES":
                _open_other_episodes()
                return
            if isinstance(picked_ev, dict):
                self.close(("ADD_SAME_EPG", picked_ev))

        self.session.openWithCallback(
            _on_same_picked,
            SameEpgMatchesScreen,
            box_title,
            matches,
            show_channel=False,
            green_hint="= weitere Folgen suchen",
        )

    def keyRec(self):
        cur = self["list"].getCurrent()
        if not cur or not isinstance(cur[0], dict):
            return
        if not _is_timer_recording_now(cur[0]):
            return
        self.close(("STOP_REC", cur[0]))

    def _stop_handover_timers(self):
        for tm in list(self._handover_timers):
            try:
                tm.stop()
            except Exception:
                pass
        self._handover_timers = []

    def _run_live_recording_handover(self, t_item, target_box):
        if self._handover_in_progress or self._closing:
            return
        self._handover_in_progress = True

        src_is_local = bool(t_item.get("is_local"))
        src_box = t_item.get("box")
        orig_end = int(t_item.get("end") or 0)
        is_orig_inf = bool(
            _is_infinite_recording(t_item)
            or (_get_truncated_recording_state(t_item) == "INFINITE")
        )
        base_tags = _strip_trunc_tags(t_item.get("tags", ""))

        target_tag = (
            get_local_tag()
            if target_box is None
            else str(target_box.get("tag") or target_box.get("name", "")[:2].upper())
        )
        target_name = (
            "Diese Box"
            if target_box is None
            else str(target_box.get("name") or target_tag)
        )

        # Pokud je cil lokalni box, overime kolizi a spustime novy zaznam hned v hlavnim vlakne
        pre_planned_end = 0
        pre_was_trunc = False
        if target_box is None:
            now_l = int(time.time())
            try:
                local_timers = fetch_local_timers(self.session)
            except Exception as e:
                self._handover_in_progress = False
                self._show_dark_notice(
                    "Fehler beim Wechseln der Box:\n%s" % str(e),
                    timeout=5,
                    border_color="#00ff5555",
                    text_color="#00ff7777",
                )
                return
            st_plan, planned_end, was_trunc = _plan_handover_times(
                local_timers, now_l, orig_end, is_orig_inf
            )
            if st_plan == "BUSY":
                self._handover_in_progress = False
                self._show_dark_notice(
                    "Aufnahme-Box wird nicht geändert - Timer-Kollision.",
                    timeout=4,
                    border_color="#00ffcc33",
                    text_color="#00ffcc33",
                )
                return
            if st_plan == "ENDED":
                self._handover_in_progress = False
                self._show_dark_notice(
                    "Aufnahme endet bereits, Wechsel nicht möglich.",
                    timeout=4,
                    border_color="#00ffcc33",
                    text_color="#00ffcc33",
                )
                return

            target_dir = _resolve_same_folder_for_target_box(t_item, None)
            new_tags = list(base_tags)
            if was_trunc and TRUNC_TAG_INF not in new_tags:
                new_tags.append(TRUNC_TAG_INF)
            ok_add, add_code, add_err = _add_local_timer_for_handover(
                self.session, t_item, now_l, planned_end, target_dir, new_tags
            )
            if not ok_add:
                self._handover_in_progress = False
                if add_code == "BUSY":
                    self._show_dark_notice(
                        "Aufnahme-Box wird nicht geändert - Timer-Kollision.",
                        timeout=4,
                        border_color="#00ffcc33",
                        text_color="#00ffcc33",
                    )
                else:
                    self._show_dark_notice(
                        "Fehler beim Wechseln der Box:\n%s" % add_err,
                        timeout=5,
                        border_color="#00ff5555",
                        text_color="#00ff7777",
                    )
                return
            if was_trunc:
                mark_truncated_instant_rec(None, planned_end, is_infinite=True)
            pre_planned_end = planned_end
            pre_was_trunc = was_trunc

        state = {
            "phase": "RUNNING",
            "ok": False,
            "code": "",
            "err": "",
            "planned_end": pre_planned_end,
            "was_trunc": pre_was_trunc,
            "old_stop_err": "",
        }

        def _finish_ui(_res=None):
            self._handover_in_progress = False
            if self._closing:
                return
            if state["ok"]:
                def _after_notice(_r=None):
                    self.close(("REFRESH_TIMERS", None))

                if state["old_stop_err"]:
                    msg_txt = "Neue Aufnahme auf [%s] %s läuft,\naber alte Aufnahme konnte nicht gestoppt werden:\n%s" % (
                        target_tag,
                        target_name,
                        state["old_stop_err"],
                    )
                    b_col, t_col, tout = "#00ffcc33", "#00ffcc33", 5
                elif state["was_trunc"] and state["planned_end"] > 0:
                    try:
                        dt_e = datetime.fromtimestamp(int(state["planned_end"]))
                        msg_txt = "Aufnahme auf [%s] %s umgeschaltet!\nEnde vor dem nächsten Timer auf %d:%02d gekürzt.\nUrsprüngliche Aufnahme gestoppt (Fertig)." % (
                            target_tag,
                            target_name,
                            dt_e.hour,
                            dt_e.minute,
                        )
                    except Exception:
                        msg_txt = "Aufnahme auf [%s] %s umgeschaltet!\nUrsprüngliche Aufnahme gestoppt (Fertig)." % (target_tag, target_name)
                    b_col, t_col, tout = "#0055ff55", "#00ffffff", 4
                else:
                    msg_txt = "Aufnahme auf [%s] %s umgeschaltet!\nUrsprüngliche Aufnahme gestoppt (Fertig)." % (target_tag, target_name)
                    b_col, t_col, tout = "#0055ff55", "#00ffffff", 3

                self.session.openWithCallback(
                    _after_notice,
                    DarkOverlayNoticeScreen,
                    msg_txt,
                    timeout=tout,
                    border_color=b_col,
                    text_color=t_col,
                )
            elif state["code"] == "BUSY":
                self._show_dark_notice(
                    "Aufnahme-Box wird nicht geändert - Timer-Kollision.",
                    timeout=4,
                    border_color="#00ffcc33",
                    text_color="#00ffcc33",
                )
            elif state["code"] == "ENDED":
                self._show_dark_notice(
                    "Aufnahme endet bereits, Wechsel nicht möglich.",
                    timeout=4,
                    border_color="#00ffcc33",
                    text_color="#00ffcc33",
                )
            elif state["code"] == "OFFLINE":
                self._show_dark_notice(
                    "Zielbox %s ist nicht erreichbar:\n%s" % (target_name, state["err"]),
                    timeout=5,
                    border_color="#00ff5555",
                    text_color="#00ff7777",
                )
            else:
                self._show_dark_notice(
                    "Fehler beim Wechseln der Box:\n%s" % state["err"],
                    timeout=5,
                    border_color="#00ff5555",
                    text_color="#00ff7777",
                )

        wait_dlg = None
        try:
            wait_dlg = self.session.openWithCallback(
                _finish_ui,
                MessageBox,
                "Starte Fortsetzung der Aufnahme auf [%s] %s\nund stoppe ursprüngliche Aufnahme..." % (target_tag, target_name),
                MessageBox.TYPE_INFO,
                enable_input=False,
            )
        except Exception:
            wait_dlg = None

        def _close_wait_and_finish():
            if wait_dlg is not None:
                try:
                    wait_dlg.close()
                    return
                except Exception:
                    pass
            _finish_ui()

        def _worker():
            try:
                if target_box is not None:
                    # 1. Cerstve nacteni casovacu ciloveho vzdaleneho boxu a kontrola kolize
                    try:
                        rem_timers = fetch_remote_timers(target_box, timeout=4)
                    except Exception as e:
                        state["code"] = "OFFLINE"
                        state["err"] = str(e)
                        state["phase"] = "DONE"
                        return

                    now_r = int(time.time())
                    st_plan, planned_end, was_trunc = _plan_handover_times(
                        rem_timers, now_r, orig_end, is_orig_inf
                    )
                    if st_plan != "OK":
                        state["code"] = st_plan
                        state["phase"] = "DONE"
                        return

                    target_dir = _resolve_same_folder_for_target_box(t_item, target_box)
                    new_tags = list(base_tags)
                    if was_trunc and TRUNC_TAG_INF not in new_tags:
                        new_tags.append(TRUNC_TAG_INF)

                    ok_add, add_code, add_err = _add_remote_timer_for_handover(
                        target_box, t_item, now_r, planned_end, target_dir, new_tags
                    )
                    if not ok_add:
                        state["code"] = add_code
                        state["err"] = add_err
                        state["phase"] = "DONE"
                        return

                    if was_trunc:
                        mark_truncated_instant_rec(target_box, planned_end, is_infinite=True)
                    state["planned_end"] = planned_end
                    state["was_trunc"] = was_trunc

                # 2. Kratky prekryv ~2.5s, aby novy box naladil a zacal psat do souboru pred zastavenim stareho
                time.sleep(2.5)

                # 3. Zastaveni stareho zaznamu (do Hotovo)
                if src_is_local:
                    state["phase"] = "STOP_LOCAL"
                    return

                if src_box is not None:
                    try:
                        ok_st, st_txt = _stop_remote_timer_raw(src_box, t_item)
                        clear_truncated_instant_rec(src_box, orig_end)
                        if not ok_st:
                            state["old_stop_err"] = st_txt
                    except Exception as se:
                        state["old_stop_err"] = str(se)

                time.sleep(0.5)
                try:
                    sync_timer_cache_async()
                    _notify_partners_sync_timers()
                except Exception:
                    pass
                state["ok"] = True
                state["code"] = "OK"
                state["phase"] = "DONE"
            except Exception as e:
                state["code"] = "ERR"
                state["err"] = str(e)
                state["phase"] = "DONE"

        poll_tm = eTimer()
        self._handover_timers.append(poll_tm)

        def _poll_handover():
            ph = state["phase"]
            if ph == "RUNNING":
                return
            try:
                poll_tm.stop()
            except Exception:
                pass
            try:
                self._handover_timers.remove(poll_tm)
            except Exception:
                pass

            if ph == "STOP_LOCAL":
                try:
                    ok_st, st_txt = _stop_local_timer_raw(self.session, t_item)
                    clear_truncated_instant_rec(None, orig_end)
                    if not ok_st:
                        state["old_stop_err"] = st_txt
                except Exception as se:
                    state["old_stop_err"] = str(se)
                try:
                    sync_timer_cache_async()
                    _notify_partners_sync_timers()
                except Exception:
                    pass
                state["ok"] = True
                state["code"] = "OK"

                settle_tm = eTimer()
                self._handover_timers.append(settle_tm)

                def _after_settle():
                    try:
                        settle_tm.stop()
                    except Exception:
                        pass
                    try:
                        self._handover_timers.remove(settle_tm)
                    except Exception:
                        pass
                    _close_wait_and_finish()

                settle_tm.callback.append(_after_settle)
                settle_tm.start(500, True)
                return

            _close_wait_and_finish()

        poll_tm.callback.append(_poll_handover)
        poll_tm.start(120, False)
        threading.Thread(target=_worker, daemon=True).start()

    def keyStop(self):
        if self._handover_in_progress:
            return
        cur = self["list"].getCurrent()
        if not cur or not isinstance(cur[0], dict):
            return
        t_item = cur[0]
        is_waiting = _is_timer_waiting(t_item)
        is_rec_now = _is_timer_recording_now(t_item)
        if not is_waiting and not is_rec_now:
            return

        active_boxes = get_active_boxes()
        if not active_boxes:
            return

        cur_is_local = bool(t_item.get("is_local"))
        cur_box = t_item.get("box") or {}
        cur_ip = str(cur_box.get("ip") or "")
        cur_port = int(cur_box.get("port") or 80)

        orig_begin = int(t_item.get("begin") or 0)
        orig_end = int(t_item.get("end") or 0)
        now_ts = int(time.time())
        is_orig_inf = bool(
            is_rec_now
            and (
                _is_infinite_recording(t_item)
                or (_get_truncated_recording_state(t_item) == "INFINITE")
            )
        )
        all_known_timers = [
            payload
            for rt, payload, _txt in self.rows_spec
            if rt == "TIMER" and isinstance(payload, dict)
        ]

        def _timers_for_box(box_obj):
            if box_obj is None:
                return [x for x in all_known_timers if x.get("is_local")]
            b_ip = str(box_obj.get("ip") or "")
            b_port = int(box_obj.get("port") or 80)
            return [
                x
                for x in all_known_timers
                if not x.get("is_local")
                and str((x.get("box") or {}).get("ip") or "") == b_ip
                and int((x.get("box") or {}).get("port") or 80) == b_port
            ]

        def _box_status_suffix(box_obj):
            b_timers = _timers_for_box(box_obj)
            if is_rec_now:
                st_p, p_end, w_tr = _plan_handover_times(b_timers, now_ts, orig_end, is_orig_inf)
                if st_p == "BUSY":
                    return " - Timer-Kollision!", 0
                if st_p == "OK" and w_tr and p_end > 0:
                    try:
                        dt_p = datetime.fromtimestamp(int(p_end))
                        return (" (wird gekürzt bis %d:%02d - wartender Timer)" % (dt_p.hour, dt_p.minute)), p_end
                    except Exception:
                        return "", p_end
                return "", 0
            if orig_begin <= 0 or orig_end <= orig_begin:
                return "", 0
            if _has_overlapping_timer(b_timers, orig_begin, orig_end, now_ts=now_ts):
                return " - Achtung, Timer-Überschneidung!", 0
            return "", 0

        l_tag = get_local_tag()
        preview_trunc = {}
        if cur_is_local:
            local_suffix = " (aktuell)"
        else:
            local_suffix, l_tr_end = _box_status_suffix(None)
            if l_tr_end > 0:
                preview_trunc["LOCAL"] = l_tr_end
        choices = [
            (
                "[%s] %s%s" % (l_tag, "Diese Box", local_suffix),
                None,
                0x00FF5555 if (is_rec_now and cur_is_local) else None,
            )
        ]
        for b in active_boxes:
            b_tag = b.get("tag", b["name"][:2].upper())
            is_same = (
                not cur_is_local
                and str(b.get("ip") or "") == cur_ip
                and int(b.get("port") or 80) == cur_port
            )
            if is_same:
                b_suffix = " (aktuell)"
            else:
                b_suffix, b_tr_end = _box_status_suffix(b)
                if b_tr_end > 0:
                    preview_trunc[_box_rec_key(b)] = b_tr_end
            choices.append(
                (
                    "[%s] %s%s" % (b_tag, b["name"], b_suffix),
                    b,
                    0x00FF5555 if (is_rec_now and is_same) else None,
                )
            )

        pick_title = (
            "Box-Wechsel während Aufnahme - Aufnahme wird geteilt"
            if is_rec_now
            else ("Aufnahme-Box ändern: %s" % str(t_item.get("name") or ""))
        )

        def _on_target_picked(choice):
            if not choice:
                return
            target_box = choice[1]
            # Vyber stejneho stroje -> nic nemenime
            if target_box is None and cur_is_local:
                return
            if (
                target_box is not None
                and not cur_is_local
                and str(target_box.get("ip") or "") == cur_ip
                and int(target_box.get("port") or 80) == cur_port
            ):
                return

            if is_rec_now:
                t_tag = (
                    l_tag
                    if target_box is None
                    else str(target_box.get("tag") or target_box["name"][:2].upper())
                )
                t_name = (
                    "Diese Box"
                    if target_box is None
                    else str(target_box.get("name") or t_tag)
                )
                tr_end = preview_trunc.get("LOCAL" if target_box is None else _box_rec_key(target_box), 0)
                if tr_end > 0:
                    try:
                        dt_tr = datetime.fromtimestamp(int(tr_end))
                        confirm_txt = "Box-Wechsel während der Aufnahme - die Aufnahme wird geteilt.\n\nAufnahme auf [%s] %s umschalten?\n(Endlosaufnahme wird vor dem nächsten Timer bis %d:%02d gekürzt.)" % (
                            t_tag,
                            t_name,
                            dt_tr.hour,
                            dt_tr.minute,
                        )
                    except Exception:
                        confirm_txt = "Box-Wechsel während der Aufnahme - die Aufnahme wird geteilt.\n\nAufnahme auf [%s] %s umschalten?" % (t_tag, t_name)
                else:
                    confirm_txt = "Box-Wechsel während der Aufnahme - die Aufnahme wird geteilt.\n\nAufnahme auf [%s] %s umschalten?" % (t_tag, t_name)

                def _on_confirm_split(answer):
                    if answer:
                        self._run_live_recording_handover(t_item, target_box)

                self.session.openWithCallback(
                    _on_confirm_split,
                    MessageBox,
                    confirm_txt,
                    MessageBox.TYPE_YESNO,
                )
                return

            ok, code, err_txt = _move_timer_to_box_raw(self.session, t_item, target_box)
            if ok:
                def _after_moved(_res=None):
                    self.close(("REFRESH_TIMERS", None))

                self.session.openWithCallback(
                    _after_moved,
                    DarkOverlayNoticeScreen,
                    "Box geändert!",
                    timeout=2,
                    border_color="#0055ff55",
                    text_color="#00ffffff",
                )
            elif code == "BUSY":
                self._show_dark_notice(
                    "Auf diese Box kann nicht gewechselt werden, sie ist durch einen Timer belegt!",
                    timeout=4,
                    border_color="#00ffcc33",
                    text_color="#00ffcc33",
                )
            elif code == "OFFLINE":
                bname = target_box["name"] if target_box else "Diese Box"
                self._show_dark_notice(
                    "Zielbox %s ist nicht erreichbar:\n%s" % (bname, err_txt),
                    timeout=5,
                    border_color="#00ff5555",
                    text_color="#00ff7777",
                )
            else:
                self._show_dark_notice(
                    "Fehler beim Wechseln der Box:\n%s" % err_txt,
                    timeout=5,
                    border_color="#00ff5555",
                    text_color="#00ff7777",
                )

        self.session.openWithCallback(
            _on_target_picked,
            HandoverBoxSelectScreen,
            pick_title,
            choices,
        )

    def _noop(self):
        pass

    def _stop_move_rec_timers(self):
        for tm in list(self._move_rec_timers):
            try:
                tm.stop()
            except Exception:
                pass
        self._move_rec_timers = []

    def _stop_zap_prune_timer(self):
        if self._zap_prune_timer is not None:
            try:
                self._zap_prune_timer.stop()
            except Exception:
                pass
            self._zap_prune_timer = None

    def _schedule_zap_prune_check(self):
        self._stop_zap_prune_timer()
        if self._closing:
            return
        now_ts = int(time.time())
        min_rem = None
        for rt, payload, _txt in (self.rows_spec or []):
            if rt != "TIMER" or not isinstance(payload, dict) or not payload.get("justplay"):
                continue
            st = str(payload.get("state") or "0")
            if st != "2":
                continue
            b_ts = int(payload.get("begin") or 0)
            rem = max(1, ZAP_LIST_TTL_SEC - max(0, now_ts - b_ts)) if b_ts > 0 else 1
            if min_rem is None or rem < min_rem:
                min_rem = rem
        if min_rem is not None:
            try:
                self._zap_prune_timer = eTimer()
                self._zap_prune_timer.callback.append(self._prune_expired_zaps_live)
                self._zap_prune_timer.start((int(min_rem) + 1) * 1000, True)
            except Exception:
                self._zap_prune_timer = None

    def _prune_expired_zaps_live(self):
        self._stop_zap_prune_timer()
        if self._closing:
            return
        now_ts = int(time.time())
        to_remove = []
        for idx, (rt, payload, _txt) in enumerate(list(self.rows_spec or [])):
            if rt == "TIMER" and isinstance(payload, dict) and _is_expired_justplay_timer(payload, now_ts):
                to_remove.append((idx, payload))
        if not to_remove:
            self._schedule_zap_prune_check()
            return
        rem_items = [p for _i, p in to_remove]
        for idx, payload in reversed(to_remove):
            self._remove_row_in_place(payload, idx)
        # Smazani vyprselych zap casovacu ze zaznamu boxu
        remote_to_del = []
        for p in rem_items:
            if p.get("is_local"):
                try:
                    _delete_local_timer_raw(self.session, p)
                except Exception:
                    pass
            elif p.get("box"):
                remote_to_del.append((dict(p["box"]), dict(p)))
        if remote_to_del:
            def _bg_del_zaps(pairs):
                for bx, tp in pairs:
                    try:
                        _delete_single_timer_raw(bx, tp)
                    except Exception:
                        pass
                try:
                    sync_timer_cache_async()
                except Exception:
                    pass
            try:
                threading.Thread(target=_bg_del_zaps, args=(remote_to_del,), daemon=True).start()
            except Exception:
                pass
        self._schedule_zap_prune_check()

    def keyMoveRecording(self):
        if self._move_in_progress or self._delete_in_progress or self._handover_in_progress or self._closing:
            return
        cur = self["list"].getCurrent()
        if not cur or not isinstance(cur[0], dict):
            return
        t_item = cur[0]
        if not _is_timer_finished_recording(t_item):
            return

        self._move_in_progress = True
        find_state = {"done": False, "mode": "", "ts_path": "", "host_box": None, "folders": [], "cur_dir": ""}

        def _on_find_done(_res=None):
            if self._closing:
                self._move_in_progress = False
                return
            mode = find_state["mode"]
            ts_path = find_state["ts_path"]
            host_box = find_state["host_box"]
            folders = find_state["folders"]
            cur_dir = find_state["cur_dir"]
            if mode not in ("LOCAL", "REMOTE") or not ts_path:
                self._move_in_progress = False
                self._show_dark_notice(
                    "Aufnahmedatei wurde auf der Festplatte nicht gefunden!",
                    timeout=4,
                    border_color="#00ffcc33",
                    text_color="#00ffcc33",
                )
                return
            if not folders:
                self._move_in_progress = False
                self._show_dark_notice(
                    "Ordner auf der Festplatte konnten nicht geladen werden!",
                    timeout=4,
                    border_color="#00ffcc33",
                    text_color="#00ffcc33",
                )
                return

            def _on_dest_picked(dest_dir):
                if not dest_dir or self._closing:
                    self._move_in_progress = False
                    return
                dest_norm = _normalize_dir_path(dest_dir)
                if dest_norm == cur_dir:
                    self._move_in_progress = False
                    self._show_dark_notice(
                        "Die Aufnahme befindet sich bereits in diesem Ordner.",
                        timeout=2,
                        border_color="#00666666",
                        text_color="#00ffffff",
                    )
                    return
                self._execute_move_recording(t_item, mode, ts_path, host_box, dest_norm)

            self.session.openWithCallback(
                _on_dest_picked,
                FolderTreeSelectScreen,
                folders,
                current_path=cur_dir,
                title_text="Aufnahme verschieben nach:",
                legend_text="OK = Aufnahme in gewählten Ordner verschieben   |   EXIT = abbrechen",
                highlight_current_yellow=True,
            )

        wait_dlg = None
        try:
            wait_dlg = self.session.openWithCallback(
                _on_find_done,
                MessageBox,
                "Suche Aufnahme und Ordner auf der Festplatte...\n%s" % str(t_item.get("name") or ""),
                MessageBox.TYPE_INFO,
                enable_input=False,
            )
        except Exception:
            wait_dlg = None

        def _find_worker():
            try:
                mode, ts_path, host_box, _dur, _sz = _resolve_recording_source_full(
                    t_item, need_stats=False
                )
                find_state["mode"] = mode
                find_state["ts_path"] = ts_path
                find_state["host_box"] = host_box
                if mode in ("LOCAL", "REMOTE") and ts_path:
                    dirs, cdir = _collect_move_folders_for_source(mode, ts_path, host_box)
                    find_state["folders"] = dirs
                    find_state["cur_dir"] = cdir
            except Exception:
                pass
            finally:
                find_state["done"] = True

        poll_tm = eTimer()
        self._move_rec_timers.append(poll_tm)

        def _check_find():
            if not find_state["done"]:
                return
            try:
                poll_tm.stop()
            except Exception:
                pass
            try:
                self._move_rec_timers.remove(poll_tm)
            except Exception:
                pass
            if wait_dlg is not None:
                try:
                    wait_dlg.close()
                    return
                except Exception:
                    pass
            _on_find_done()

        poll_tm.callback.append(_check_find)
        poll_tm.start(100, False)
        threading.Thread(target=_find_worker, daemon=True).start()

    def _execute_move_recording(self, t_item, mode, ts_path, host_box, dest_dir):
        short_dest = _format_short_folder_label(dest_dir, "/")
        mv_state = {
            "done": False,
            "ok": False,
            "err": "",
            "new_ts_path": "",
            "timer_new_dir": "",
            "timer_new_fn": "",
        }

        def _on_move_done(_res=None):
            self._move_in_progress = False
            if self._closing:
                return
            if mv_state["ok"]:
                t_dir = mv_state["timer_new_dir"]
                t_fn = mv_state["timer_new_fn"]
                if t_dir:
                    t_item["dirname"] = t_dir
                if t_fn:
                    t_item["filename"] = t_fn
                if t_item.get("is_local"):
                    _update_local_timer_path_raw(self.session, t_item, t_dir, t_fn)
                self._last_path_text = None
                self._update_selected_path()
                self._show_dark_notice(
                    "Aufnahme in Ordner %s verschoben:\n%s" % (short_dest, str(t_item.get("name") or "")),
                    timeout=3,
                    border_color="#0055ff55",
                    text_color="#00ffffff",
                )
            else:
                self._show_dark_notice(
                    "Fehler beim Verschieben der Aufnahme:\n%s" % (mv_state["err"] or "Error"),
                    timeout=5,
                    border_color="#00ff5555",
                    text_color="#00ff7777",
                )

        wait_dlg = None
        try:
            wait_dlg = self.session.openWithCallback(
                _on_move_done,
                MessageBox,
                "Verschiebe Aufnahme in Ordner %s...\n%s" % (short_dest, str(t_item.get("name") or "")),
                MessageBox.TYPE_INFO,
                enable_input=False,
            )
        except Exception:
            wait_dlg = None

        def _move_worker():
            try:
                if mode == "LOCAL":
                    ok_m, new_ts, err_m = _move_local_ts_files(ts_path, dest_dir)
                else:
                    ok_m, new_ts, err_m = _move_remote_recording_via_sync(
                        host_box, ts_path, dest_dir, timeout=20.0
                    )
                if not ok_m or not new_ts:
                    mv_state["ok"] = False
                    mv_state["err"] = err_m
                    return

                new_dir = _normalize_dir_path(os.path.dirname(new_ts))
                base_no_ext = os.path.basename(new_ts[:-3] if new_ts.endswith(".ts") else new_ts)

                # Preklad nove cilove cesty do jmenneho prostoru boxu, kteremu patri casovac
                if t_item.get("is_local"):
                    if mode == "LOCAL":
                        t_new_dir = new_dir
                    else:
                        t_new_dir = _resolve_same_folder_for_target_box(
                            {"dirname": new_dir, "filename": ""}, None
                        ) or new_dir
                else:
                    t_box = t_item.get("box")
                    if mode == "REMOTE" and host_box and t_box and host_box.get("ip") == t_box.get("ip"):
                        t_new_dir = new_dir
                    elif t_box:
                        t_new_dir = _resolve_same_folder_for_target_box(
                            {"dirname": new_dir, "filename": ""}, t_box
                        ) or new_dir
                    else:
                        t_new_dir = new_dir

                t_new_dir = _normalize_dir_path(t_new_dir)
                t_new_fn = (t_new_dir + base_no_ext) if (t_new_dir and base_no_ext) else ""

                # Aktualizace casovace na vzdalenem boxu (vzdaleny box si cestu overi proti svym mountum)
                if not t_item.get("is_local") and t_item.get("box"):
                    _ok_u, rem_res_dir, rem_res_fn = _push_remote_timer_path_update(
                        t_item["box"], t_item, t_new_dir, t_new_fn, timeout=4.0
                    )
                    if _ok_u:
                        if rem_res_dir:
                            t_new_dir = _normalize_dir_path(rem_res_dir)
                        if rem_res_fn:
                            t_new_fn = rem_res_fn

                try:
                    mv_hip = (
                        _determine_host_ip_for_local_path(new_ts)
                        if mode == "LOCAL"
                        else (str(host_box.get("ip") or "").strip() if isinstance(host_box, dict) else "")
                    )
                    if mv_hip and new_ts:
                        _update_cached_rec_location(t_item, mv_hip, new_ts, push=True)
                except Exception:
                    pass
                mv_state["new_ts_path"] = new_ts
                mv_state["timer_new_dir"] = t_new_dir
                mv_state["timer_new_fn"] = t_new_fn
                mv_state["ok"] = True
            except Exception as e:
                mv_state["ok"] = False
                mv_state["err"] = str(e)
            finally:
                mv_state["done"] = True

        poll_tm = eTimer()
        self._move_rec_timers.append(poll_tm)

        def _check_move():
            if not mv_state["done"]:
                return
            try:
                poll_tm.stop()
            except Exception:
                pass
            try:
                self._move_rec_timers.remove(poll_tm)
            except Exception:
                pass
            if wait_dlg is not None:
                try:
                    wait_dlg.close()
                    return
                except Exception:
                    pass
            _on_move_done()

        poll_tm.callback.append(_check_move)
        poll_tm.start(120, False)
        threading.Thread(target=_move_worker, daemon=True).start()

    def keyBlue(self):
        cur = self["list"].getCurrent()
        if cur:
            self.close(("CHANGE_END", cur[0]))

    def keyPlay(self):
        cur = self["list"].getCurrent()
        if not cur or not isinstance(cur[0], dict):
            return
        if _is_timer_recording_now(cur[0]):
            self.session.open(
                MessageBox,
                "Hier können nur abgeschlossene Aufnahmen abgespielt werden!",
                MessageBox.TYPE_INFO,
                timeout=4,
            )
            return
        if not _is_timer_finished_recording(cur[0]):
            self.session.open(
                MessageBox,
                "Aufnahme existiert noch nicht!",
                MessageBox.TYPE_INFO,
                timeout=4,
            )
            return
        self.close(("PLAY_REC", cur[0]))

    def keySetup(self):
        self.close(("OPEN_SETUP", None))

    def keyCancel(self):
        self.close(None)


def _pick_best_epg_event(events, eit, t_begin, t_end, t_name):
    if not events:
        return None, None
    norm_name = str(t_name or "").strip().lower()
    is_inf = t_begin > 0 and t_end > t_begin and (t_end - t_begin) >= 82800
    if t_begin > 0:
        if is_inf or t_end <= t_begin:
            probe_ts = t_begin + 120
        else:
            probe_ts = (t_begin + t_end) // 2
    else:
        probe_ts = 0

    valid = []
    for ev_id, ev_b, ev_d, ev_t in events:
        try:
            eb = int(ev_b or 0)
            ed = int(ev_d or 0)
            ei = int(ev_id or 0)
        except Exception:
            continue
        if eb > 0 and ed > 0:
            valid.append((ei, eb, ed, str(ev_t or "").strip()))

    if not valid:
        return None, None

    # 1. Presna shoda podle EIT a casoveho okna
    if eit > 0:
        for ei, eb, ed, _et in valid:
            if ei == eit and (t_begin <= 0 or (eb - 7200 <= t_begin <= eb + ed + 3600)):
                return eb + ed, max(1, (ed + 30) // 60)

    # 2. Shoda podle nazvu poradu nejblize zacatku casovace
    if norm_name:
        name_matches = []
        for _ei, eb, ed, et in valid:
            if et.lower() == norm_name and (
                t_begin <= 0 or (eb - 7200 <= t_begin <= eb + ed + 3600)
            ):
                name_matches.append((abs(eb - t_begin), eb + ed, max(1, (ed + 30) // 60)))
        if name_matches:
            name_matches.sort(key=lambda x: x[0])
            return name_matches[0][1], name_matches[0][2]

    # 3. Udalost obsahujici stred casovace (u nekonecneho zacatek + 2 min)
    if probe_ts > 0:
        for _ei, eb, ed, _et in valid:
            if eb <= probe_ts < (eb + ed):
                return eb + ed, max(1, (ed + 30) // 60)

    return None, None


def _lookup_timer_epg_info(timer_item):
    if not isinstance(timer_item, dict):
        return None, None
    raw_sref = str(timer_item.get("sref") or "").strip()
    if not raw_sref:
        return None, None

    eit = int(timer_item.get("eit") or 0)
    t_begin = int(timer_item.get("begin") or 0)
    t_end = int(timer_item.get("end") or 0)
    t_name = str(timer_item.get("name") or "").strip()
    is_inf = t_begin > 0 and t_end > t_begin and (t_end - t_begin) >= 82800
    probe_ts = (
        (t_begin + 120)
        if (is_inf or t_end <= t_begin)
        else ((t_begin + t_end) // 2)
    )

    sref_candidates = [raw_sref]
    norm_sref = _normalize_sref(raw_sref)
    if norm_sref and norm_sref not in sref_candidates:
        sref_candidates.append(norm_sref)

    # 1. Lokalni eEPGCache (okamzite, funguje i pro vzdalene boxy se stejnymi kanaly)
    try:
        from enigma import eEPGCache

        epgcache = eEPGCache.getInstance()
        if epgcache is not None:
            for cand_sref in sref_candidates:
                if eit > 0:
                    try:
                        ev = epgcache.lookupEventId(eServiceReference(cand_sref), eit)
                        if ev is not None:
                            eb = int(ev.getBeginTime() or 0)
                            ed = int(ev.getDuration() or 0)
                            if eb > 0 and ed > 0 and (
                                t_begin <= 0 or (eb - 7200 <= t_begin <= eb + ed + 3600)
                            ):
                                return eb + ed, max(1, (ed + 30) // 60)
                    except Exception:
                        pass

                if t_begin > 0:
                    try:
                        search_start = max(0, t_begin - 7200)
                        rows = epgcache.lookupEvent(
                            ["IBDT", (cand_sref, 0, search_start, 240)]
                        )
                        if rows:
                            epg_end, epg_dur = _pick_best_epg_event(
                                rows, eit, t_begin, t_end, t_name
                            )
                            if epg_end and epg_dur:
                                return epg_end, epg_dur
                    except Exception:
                        pass

                if probe_ts > 0:
                    try:
                        ev = epgcache.lookupEventTime(
                            eServiceReference(cand_sref), probe_ts
                        )
                        if ev is not None:
                            eb = int(ev.getBeginTime() or 0)
                            ed = int(ev.getDuration() or 0)
                            if eb > 0 and ed > 0:
                                return eb + ed, max(1, (ed + 30) // 60)
                    except Exception:
                        pass
    except Exception:
        pass

    # 2. Zaloha pres OpenWebif /web/epgservice u vzdaleneho boxu
    if not timer_item.get("is_local") and timer_item.get("box"):
        box = timer_item["box"]
        try:
            url = "http://%s:%d/web/epgservice?%s" % (
                box["ip"],
                box["port"],
                urllib.parse.urlencode({"sRef": raw_sref}),
            )
            req = _build_request(box, url)
            with urllib.request.urlopen(req, timeout=2.0) as resp:
                xml_data = resp.read()
            root = ET.fromstring(xml_data)
            rem_events = []
            for item in root.findall("e2event"):
                ev_id = _xml_text(item, "e2eventid", "0")
                ev_b = _xml_text(item, "e2eventstart", "0")
                ev_d = _xml_text(item, "e2eventduration", "0")
                ev_t = _xml_text(item, "e2eventtitle", "")
                rem_events.append((ev_id, ev_b, ev_d, ev_t))
            epg_end, epg_dur = _pick_best_epg_event(
                rem_events, eit, t_begin, t_end, t_name
            )
            if epg_end and epg_dur:
                return epg_end, epg_dur
        except Exception:
            pass

    return None, None


class ChangeTimerEndScreen(Screen):
    def __init__(self, session, timer_item, max_end_ts=None, next_timer_info=""):
        Screen.__init__(self, session)
        self.setTitle("")
        self.timer_item = timer_item
        self.orig_end = int(timer_item["end"])
        self.cur_end = self.orig_end
        now_ts = int(time.time())
        self.min_end = max(int(timer_item["begin"]) + 60, now_ts + 60)
        if self.min_end > self.orig_end:
            self.min_end = self.orig_end
        self.max_end = int(max_end_ts) if max_end_ts else None
        self._clock_timer = None
        self._last_clock_str = ""

        desktop_w = 1920
        desktop_h = 1080
        try:
            sz = getDesktop(0).size()
            desktop_w = sz.width()
            desktop_h = sz.height()
        except Exception:
            pass

        is_fhd = desktop_w >= 1920
        if is_fhd:
            win_w, win_h = 1280, 440
            pad_x = 40
            bar_h, sep_h = 74, 2
            clock_w, clock_gap = 125, 18
            f_title, f_info, f_time, f_limit, f_hint = 34, 30, 52, 26, 26
            y_info, y_time, y_limit, y_hint = 100, 178, 285, 365
            h_info, h_time, h_limit, h_hint = 46, 75, 44, 44
        else:
            win_w, win_h = 900, 320
            pad_x = 28
            bar_h, sep_h = 54, 1
            clock_w, clock_gap = 92, 14
            f_title, f_info, f_time, f_limit, f_hint = 24, 21, 36, 18, 18
            y_info, y_time, y_limit, y_hint = 72, 128, 206, 264
            h_info, h_time, h_limit, h_hint = 34, 54, 32, 32

        pos_x = max(20, (desktop_w - win_w) // 2)
        pos_y = max(20, (desktop_h - win_h) // 2)
        inner_w = win_w - (2 * pad_x)
        title_w = inner_w - clock_w - clock_gap
        clock_x = pad_x + inner_w - clock_w

        self.skin = (
            '<screen name="ChangeTimerEndScreen" position="%d,%d" size="%d,%d" title="" flags="wfNoBorder" backgroundColor="#18000000">'
            '<eLabel position="0,0" size="%d,%d" backgroundColor="#0c181818" zPosition="0" />'
            '<eLabel position="0,%d" size="%d,%d" backgroundColor="#003c3c3c" zPosition="1" />'
            '<widget source="title_lbl" render="Label" position="%d,0" size="%d,%d" font="Regular;%d" foregroundColor="#00ffcc33" backgroundColor="#0c181818" transparent="1" valign="center" noWrap="1" zPosition="2" />'
            '<widget source="clock_lbl" render="Label" position="%d,0" size="%d,%d" font="Regular;%d" foregroundColor="#00ffcc33" backgroundColor="#0c181818" transparent="1" halign="right" valign="center" noWrap="1" zPosition="2" />'
            '<widget source="info_lbl" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00cccccc" backgroundColor="#18000000" transparent="1" valign="center" noWrap="1" />'
            '<widget source="time_lbl" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00ffffff" backgroundColor="#18000000" transparent="1" halign="center" valign="center" noWrap="1" />'
            '<widget source="limit_lbl" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00ffaa44" backgroundColor="#18000000" transparent="1" halign="center" valign="center" noWrap="1" />'
            '<widget source="hint_lbl" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00aaaaaa" backgroundColor="#18000000" transparent="1" halign="center" valign="center" noWrap="1" />'
            "</screen>"
        ) % (
            pos_x, pos_y, win_w, win_h,
            win_w, bar_h,
            bar_h, win_w, sep_h,
            pad_x, title_w, bar_h, f_title,
            clock_x, clock_w, bar_h, f_title,
            pad_x, y_info, inner_w, h_info, f_info,
            pad_x, y_time, inner_w, h_time, f_time,
            pad_x, y_limit, inner_w, h_limit, f_limit,
            pad_x, y_hint, inner_w, h_hint, f_hint,
        )

        epg_end_ts, epg_dur_min = _lookup_timer_epg_info(timer_item)
        title_prefix = "REC-Ende ändern [%s]: " % timer_item["tag"]
        disp_name = str(timer_item.get("name") or "")
        dur_suffix = (" (%d Min.)" % epg_dur_min) if epg_dur_min else ""
        if dur_suffix and (len(title_prefix) + len(disp_name) + len(dur_suffix)) > 58:
            max_n = max(12, 58 - len(title_prefix) - len(dur_suffix) - 1)
            disp_name = disp_name[:max_n].rstrip() + "\u2026"
        self["title_lbl"] = StaticText(title_prefix + disp_name + dur_suffix)
        self["clock_lbl"] = StaticText("")

        dt_b = None
        try:
            dt_b = datetime.fromtimestamp(int(timer_item["begin"]))
            begin_str = dt_b.strftime("%d.%m %H:%M")
        except Exception:
            begin_str = "??:??"

        epg_end_str = "--:--"
        if epg_end_ts:
            try:
                dt_epg = datetime.fromtimestamp(int(epg_end_ts))
                if dt_b is not None and dt_epg.strftime("%d.%m") == dt_b.strftime("%d.%m"):
                    epg_end_str = dt_epg.strftime("%H:%M")
                else:
                    epg_end_str = dt_epg.strftime("%d.%m %H:%M")
            except Exception:
                epg_end_str = "--:--"

        self["info_lbl"] = StaticText(
            "%s  |  Start: %s  |  Ende lt. EPG: %s"
            % (timer_item["sname"], begin_str, epg_end_str)
        )
        self["time_lbl"] = StaticText("")
        self["limit_lbl"] = StaticText(next_timer_info)
        self["hint_lbl"] = StaticText(
            "LINKS/RECHTS ±1m | HOCH/RUNTER ±5m | <</>> ±1h | OK = speichern | EXIT = abbrechen"
        )

        # Vyssi priorita (-3) pro smerove sipky vcetne *Up, aby uvolneni VLEVO/VPRAVO nespadlo do seekBack/seekFwd
        self["actions"] = ActionMap(
            ["OkCancelActions", "DirectionActions", "ColorActions"],
            {
                "left": lambda: self._shift_minutes(-1),
                "right": lambda: self._shift_minutes(1),
                "down": lambda: self._shift_minutes(-5),
                "up": lambda: self._shift_minutes(5),
                "leftUp": self._noop,
                "rightUp": self._noop,
                "downUp": self._noop,
                "upUp": self._noop,
                "ok": self.keySave,
                "green": self.keySave,
                "cancel": self.keyCancel,
                "red": self.keyCancel,
            },
            -3,
        )
        # Dvojite sipky (<< / >>) pro rychloposun o +-1 hodinu
        self["seek_actions"] = ActionMap(
            ["InfobarSeekActions", "MediaPlayerActions", "MoviePlayerActions"],
            {
                "seekBack": lambda: self._shift_minutes(-60),
                "rewind": lambda: self._shift_minutes(-60),
                "seekFwd": lambda: self._shift_minutes(60),
                "fastforward": lambda: self._shift_minutes(60),
            },
            -2,
        )

        self._refresh_clock()
        self._refresh_display()
        try:
            self._clock_timer = eTimer()
            self._clock_timer.callback.append(self._refresh_clock)
            self._clock_timer.start(1000, False)
        except Exception:
            self._clock_timer = None
        self.onClose.append(self._stop_clock_timer)

    def _stop_clock_timer(self):
        if self._clock_timer is not None:
            try:
                self._clock_timer.stop()
            except Exception:
                pass
            self._clock_timer = None

    def _refresh_clock(self):
        try:
            now_str = datetime.now().strftime("%H:%M")
        except Exception:
            now_str = ""
        if now_str != self._last_clock_str:
            self._last_clock_str = now_str
            try:
                self["clock_lbl"].setText(now_str)
            except Exception:
                pass

    def _refresh_display(self):
        try:
            dt_e = datetime.fromtimestamp(self.cur_end)
            end_str = dt_e.strftime("%d.%m %H:%M")
        except Exception:
            end_str = "??:??"
        diff_min = (self.cur_end - self.orig_end) // 60
        if diff_min > 0:
            diff_str = " (+%d Min.)" % diff_min
        elif diff_min < 0:
            diff_str = " (%d Min.)" % diff_min
        else:
            diff_str = " (unverändert)"
        self["time_lbl"].setText("Neues Ende: %s%s" % (end_str, diff_str))

    def _shift_minutes(self, delta_min):
        new_ts = self.cur_end + (delta_min * 60)
        if delta_min > 0 and self.max_end is not None and new_ts >= self.max_end:
            self.cur_end = max(self.min_end, self.max_end)
            self._refresh_display()
            self.session.open(
                MessageBox,
                "ACHTUNG! Sie haben die Startzeit einer wartenden Aufnahme erreicht!!!",
                MessageBox.TYPE_WARNING,
                timeout=5,
            )
            return
        if new_ts < self.min_end:
            new_ts = self.min_end
        self.cur_end = new_ts
        self._refresh_display()

    def keySave(self):
        if self.cur_end == self.orig_end:
            self.close(None)
        else:
            self.close(self.cur_end)

    def _noop(self):
        pass

    def keyCancel(self):
        self.close(None)


def _build_folder_tree_nodes(paths):
    clean_paths = _sanitize_dir_list(paths)
    if not clean_paths:
        return []
    default_root = clean_paths[0]
    path_set = set(clean_paths)
    children_map = {p: [] for p in clean_paths}
    roots = []

    for p in clean_paths:
        parent = None
        for cand in clean_paths:
            if cand != p and p.startswith(cand):
                if parent is None or len(cand) > len(parent):
                    parent = cand
        if parent is not None and parent in path_set:
            children_map[parent].append(p)
        else:
            roots.append(p)

    # Vychozi slozka OpenATV vzdy uplne nahore, podslozky abecedne
    if default_root in roots:
        roots.remove(default_root)
        roots.insert(0, default_root)
    for k in children_map:
        children_map[k].sort(key=lambda x: x.lower())

    nodes = []

    def _walk(path_str, depth, parent_path, is_last, guides):
        if parent_path and path_str.startswith(parent_path):
            rel = path_str[len(parent_path):].strip("/")
            label = rel if rel else path_str
        else:
            label = path_str
        nodes.append(
            {
                "path": path_str,
                "label": label,
                "depth": depth,
                "is_default": (path_str == default_root),
                "is_last": is_last,
                "guides": list(guides),
            }
        )
        kids = children_map.get(path_str, [])
        for idx, child_p in enumerate(kids):
            child_last = (idx == len(kids) - 1)
            next_guides = list(guides)
            if depth > 0:
                next_guides.append(not is_last)
            _walk(child_p, depth + 1, path_str, child_last, next_guides)

    for r_idx, rp in enumerate(roots):
        _walk(rp, 0, None, r_idx == len(roots) - 1, [])
    return nodes


class FolderTreeSelectScreen(Screen):
    def __init__(
        self,
        session,
        folder_paths,
        current_path="",
        title_text=None,
        legend_text=None,
        highlight_current_yellow=False,
    ):
        Screen.__init__(self, session)
        self.setTitle("")
        self.nodes = _build_folder_tree_nodes(folder_paths)
        cur_norm = _normalize_dir_path(current_path) if current_path else ""
        self._current_path_norm = cur_norm
        self._highlight_current_yellow = bool(highlight_current_yellow)
        self._init_idx = 0
        for i, n in enumerate(self.nodes):
            if n["path"] == cur_norm:
                self._init_idx = i
                break

        desktop_w = 1920
        desktop_h = 1080
        try:
            sz = getDesktop(0).size()
            desktop_w = sz.width()
            desktop_h = sz.height()
        except Exception:
            pass

        is_fhd = desktop_w >= 1920
        self.is_fhd = is_fhd
        visible_rows = max(4, min(12, len(self.nodes)))

        if is_fhd:
            win_w = 1040
            pad_x = 32
            bar_h, sep_h = 68, 2
            font_sz = 32
            item_h = 50
            title_font = 34
            legend_font = 23
            legend_h = 40
            gap_top, gap_bot, pad_bot = 14, 12, 10
        else:
            win_w = 730
            pad_x = 22
            bar_h, sep_h = 48, 1
            font_sz = 22
            item_h = 36
            title_font = 24
            legend_font = 17
            legend_h = 30
            gap_top, gap_bot, pad_bot = 10, 8, 8

        list_y = bar_h + sep_h + gap_top
        list_h = visible_rows * item_h
        sep2_y = list_y + list_h + gap_bot
        legend_y = sep2_y + sep_h + 4
        win_h = legend_y + legend_h + pad_bot
        pos_x = max(20, (desktop_w - win_w) // 2)
        pos_y = max(20, (desktop_h - win_h) // 2)
        inner_w = win_w - (2 * pad_x)
        self.list_w = inner_w
        self.item_h = item_h

        self.skin = (
            '<screen name="FolderTreeSelectScreen" position="%d,%d" size="%d,%d" title="" flags="wfNoBorder" backgroundColor="#18000000">'
            '<eLabel position="0,0" size="%d,%d" backgroundColor="#0c181818" zPosition="0" />'
            '<eLabel position="0,%d" size="%d,%d" backgroundColor="#003c3c3c" zPosition="1" />'
            '<widget source="title_lbl" render="Label" position="%d,0" size="%d,%d" font="Regular;%d" foregroundColor="#00ffcc33" backgroundColor="#0c181818" transparent="1" valign="center" noWrap="1" zPosition="2" />'
            '<widget name="list" position="%d,%d" size="%d,%d" font="Regular;%d" itemHeight="%d" backgroundColor="#18000000" transparent="1" scrollbarMode="showOnDemand" enableWrapAround="1" />'
            '<eLabel position="%d,%d" size="%d,%d" backgroundColor="#003c3c3c" zPosition="1" />'
            '<widget source="legend_lbl" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00aaaaaa" backgroundColor="#18000000" transparent="1" halign="right" valign="center" noWrap="1" />'
            "</screen>"
        ) % (
            pos_x, pos_y, win_w, win_h,
            win_w, bar_h,
            bar_h, win_w, sep_h,
            pad_x, inner_w, bar_h, title_font,
            pad_x, list_y, inner_w, list_h, font_sz, item_h,
            pad_x, sep2_y, inner_w, sep_h,
            pad_x, legend_y, inner_w, legend_h, legend_font,
        )

        self["title_lbl"] = StaticText(str(title_text) if title_text else "Zielauswahl:")
        self["legend_lbl"] = StaticText(str(legend_text) if legend_text else "Wählen und OK = Timer speichern oder Sofortaufnahme starten!")
        mc_entries = [self._make_tree_entry(n) for n in self.nodes]
        self["list"] = MenuList(
            mc_entries,
            enableWrapAround=True,
            content=eListboxPythonMultiContent,
        )
        self["list"].l.setFont(0, gFont("Regular", font_sz))
        self["list"].l.setItemHeight(item_h)

        self["actions"] = ActionMap(
            ["OkCancelActions", "ColorActions"],
            {
                "ok": self.keyOk,
                "green": self.keyOk,
                "cancel": self.keyCancel,
                "red": self.keyCancel,
            },
            -2,
        )

        self.onLayoutFinish.append(self._select_initial)

    def _select_initial(self):
        try:
            if self.nodes and 0 <= self._init_idx < len(self.nodes):
                self["list"].moveToIndex(self._init_idx)
        except Exception:
            pass

    def _make_tree_entry(self, node):
        depth = int(node.get("depth", 0))
        is_def = bool(node.get("is_default"))
        is_last = bool(node.get("is_last"))
        guides = node.get("guides") or []
        label = str(node.get("label") or "")

        item_h = self.item_h
        if self.is_fhd:
            base_x = 14
            step_x = 38
            line_w = 2
            tick_w = 18
        else:
            base_x = 10
            step_x = 26
            line_w = 1
            tick_w = 13

        mid_y = item_h // 2
        line_col = 0x00666666
        line_col_sel = 0x0099BBDD
        parts = [node["path"]]

        # Graficke vodici linky stromu nezavisle na znacich fontu skinu
        if depth > 0:
            stem_off = (step_x // 2) - 4
            for col_i, has_more in enumerate(guides):
                if has_more:
                    gx = base_x + (col_i * step_x) + stem_off
                    parts.append(
                        MultiContentEntryText(
                            pos=(gx, 0),
                            size=(line_w, item_h),
                            font=0,
                            text="",
                            backcolor=line_col,
                            backcolor_sel=line_col_sel,
                        )
                    )
            cur_x = base_x + ((depth - 1) * step_x) + stem_off
            v_h = (mid_y + line_w) if is_last else item_h
            parts.append(
                MultiContentEntryText(
                    pos=(cur_x, 0),
                    size=(line_w, v_h),
                    font=0,
                    text="",
                    backcolor=line_col,
                    backcolor_sel=line_col_sel,
                )
            )
            parts.append(
                MultiContentEntryText(
                    pos=(cur_x, mid_y),
                    size=(tick_w, line_w),
                    font=0,
                    text="",
                    backcolor=line_col,
                    backcolor_sel=line_col_sel,
                )
            )

        text_x = base_x + (depth * step_x)
        text_w = max(80, self.list_w - text_x - 10)
        if (
            self._highlight_current_yellow
            and self._current_path_norm
            and node["path"] == self._current_path_norm
        ):
            txt_col = 0x00FFDD33
        elif is_def:
            txt_col = 0x0055DD55
        else:
            txt_col = 0x00FFFFFF
        parts.append(
            MultiContentEntryText(
                pos=(text_x, 0),
                size=(text_w, item_h),
                font=0,
                flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER,
                text=label,
                color=txt_col,
                color_sel=txt_col,
            )
        )
        return parts

    def keyOk(self):
        cur = self["list"].getCurrent()
        if cur and cur[0]:
            self.close(cur[0])
        else:
            self.close(None)

    def keyCancel(self):
        self.close(None)


class RemoteTimerMarginScreen(ConfigListScreen, Screen):
    def __init__(
        self,
        session,
        box,
        timer_data,
        default_before,
        default_after,
        existing_timer=None,
        default_dirname="",
    ):
        Screen.__init__(self, session)
        self.existing_timer = existing_timer
        box_title = box["name"] if box is not None else "Diese Box"
        win_title = "Zeitversatz (%s)" % box_title
        self.setTitle("")

        desktop_w = 1920
        desktop_h = 1080
        try:
            sz = getDesktop(0).size()
            desktop_w = sz.width()
            desktop_h = sz.height()
        except Exception:
            pass

        is_fhd = desktop_w >= 1920
        if is_fhd:
            win_w, win_h = 1360, 620
            pad_x = 35
            inner_w = win_w - (2 * pad_x)
            self.skin = (
                '<screen name="RemoteTimerMarginScreen" position="%d,%d" size="%d,%d" title="" flags="wfNoBorder" backgroundColor="#18000000">'
                '<widget source="title_lbl" render="Label" position="%d,20" size="%d,48" font="Regular;34" foregroundColor="#00ffcc33" backgroundColor="#18000000" transparent="1" noWrap="1" />'
                '<widget source="event_lbl" render="Label" position="%d,72" size="%d,40" font="Regular;28" foregroundColor="#00ffffff" backgroundColor="#18000000" transparent="1" noWrap="1" />'
                '<widget name="config" position="%d,125" size="%d,220" font="Regular;30" itemHeight="52" backgroundColor="#18000000" transparent="1" scrollbarMode="showOnDemand" enableWrapAround="1" />'
                '<widget source="description" render="Label" position="%d,365" size="%d,175" font="Regular;26" foregroundColor="#00dddddd" backgroundColor="#18000000" transparent="1" />'
                '<widget source="key_red" render="Label" position="%d,555" size="235,42" font="Regular;26" foregroundColor="#00ff5555" backgroundColor="#18000000" transparent="1" noWrap="1" />'
                '<widget source="key_green" render="Label" position="%d,555" size="335,42" font="Regular;26" foregroundColor="#0055ff55" backgroundColor="#18000000" transparent="1" noWrap="1" />'
                '<widget source="key_blue" render="Label" position="%d,555" size="340,42" font="Regular;26" foregroundColor="#0055aaff" backgroundColor="#18000000" transparent="1" noWrap="1" />'
                '<widget source="footnote" render="Label" position="%d,558" size="%d,38" font="Regular;24" foregroundColor="#00aaaaaa" backgroundColor="#18000000" transparent="1" halign="right" noWrap="1" />'
                "</screen>"
            ) % (
                max(20, (desktop_w - win_w) // 2),
                max(20, (desktop_h - win_h) // 2),
                win_w,
                win_h,
                pad_x, inner_w,
                pad_x, inner_w,
                pad_x, inner_w,
                pad_x, inner_w,
                pad_x,
                pad_x + 245,
                pad_x + 590,
                pad_x + 940, inner_w - 940,
            )
        else:
            win_w, win_h = 960, 440
            pad_x = 24
            inner_w = win_w - (2 * pad_x)
            self.skin = (
                '<screen name="RemoteTimerMarginScreen" position="%d,%d" size="%d,%d" title="" flags="wfNoBorder" backgroundColor="#18000000">'
                '<widget source="title_lbl" render="Label" position="%d,14" size="%d,34" font="Regular;24" foregroundColor="#00ffcc33" backgroundColor="#18000000" transparent="1" noWrap="1" />'
                '<widget source="event_lbl" render="Label" position="%d,50" size="%d,28" font="Regular;20" foregroundColor="#00ffffff" backgroundColor="#18000000" transparent="1" noWrap="1" />'
                '<widget name="config" position="%d,88" size="%d,156" font="Regular;21" itemHeight="38" backgroundColor="#18000000" transparent="1" scrollbarMode="showOnDemand" enableWrapAround="1" />'
                '<widget source="description" render="Label" position="%d,258" size="%d,125" font="Regular;18" foregroundColor="#00dddddd" backgroundColor="#18000000" transparent="1" />'
                '<widget source="key_red" render="Label" position="%d,394" size="170,30" font="Regular;18" foregroundColor="#00ff5555" backgroundColor="#18000000" transparent="1" noWrap="1" />'
                '<widget source="key_green" render="Label" position="%d,394" size="235,30" font="Regular;18" foregroundColor="#0055ff55" backgroundColor="#18000000" transparent="1" noWrap="1" />'
                '<widget source="key_blue" render="Label" position="%d,394" size="240,30" font="Regular;18" foregroundColor="#0055aaff" backgroundColor="#18000000" transparent="1" noWrap="1" />'
                '<widget source="footnote" render="Label" position="%d,396" size="%d,28" font="Regular;17" foregroundColor="#00aaaaaa" backgroundColor="#18000000" transparent="1" halign="right" noWrap="1" />'
                "</screen>"
            ) % (
                max(20, (desktop_w - win_w) // 2),
                max(20, (desktop_h - win_h) // 2),
                win_w,
                win_h,
                pad_x, inner_w,
                pad_x, inner_w,
                pad_x, inner_w,
                pad_x, inner_w,
                pad_x,
                pad_x + 175,
                pad_x + 415,
                pad_x + 660, inner_w - 660,
            )

        self["title_lbl"] = StaticText(win_title)
        self["event_lbl"] = StaticText(timer_data["name"])
        red_label = "ROT = Stop REC" if self.existing_timer is not None else "ROT = Abbrechen"
        self["key_red"] = StaticText(red_label)
        self["key_green"] = StaticText("GRÜN/OK = Aufnehmen")
        self["key_blue"] = StaticText("BLAU = Nur umschalten")
        self["footnote"] = StaticText("LINKS/RECHTS = ändern")
        if is_hdd_folder_tree_enabled():
            self["description"] = StaticText(
                "In der letzten Zeile öffnen Sie mit Links/Rechts den Ordnerbaum zur Zielauswahl "
                "(OK in diesem Fenster startet die Aufnahme sofort im aktuell angezeigten Ordner). "
                "Der gewählte Ordner bleibt auch für künftige Aufnahmen gespeichert, bis Sie ihn manuell ändern."
            )
        elif is_hdd_folder_picker_enabled():
            self["description"] = StaticText("In der letzten Zeile können Sie mit Links/Rechts jeden beliebigen HDD-Ordner für die Aufnahme wählen (die Ordnerliste liegt im Cache und wird bei neuen oder gelöschten Ordnern automatisch synchronisiert). Der gewählte Ordner bleibt auch für künftige Aufnahmen gespeichert, bis Sie ihn manuell ändern.")
        else:
            self["description"] = StaticText(
            "Wenn Sie sich in der Aufnahmeliste in einem anderen Ordner als dem Standard-Aufnahmeordner befinden, "
            "können Sie in der letzten Zeile mit Links/Rechts sofort den Aufnahmepfad wechseln. "
            "Es stehen immer der Standardordner sowie der aktuell im Mediaplayer geöffnete Ordner zur Auswahl – gilt auch für entfernte Boxen. "
            "So können Sie durch Öffnen eines anderen Ordners im Mediaplayer sofort den Aufnahmepfad ändern, er erscheint auch hier in der Auswahl."
        )

        val_before = max(0, min(120, int(default_before)))
        val_after = max(0, min(180, int(default_after)))

        self.cfg_before = ConfigSelectionNumber(0, 120, 1, default=val_before)
        self.cfg_after = ConfigSelectionNumber(0, 180, 1, default=val_after)
        self.cfg_infinite = ConfigYesNo(default=False)

        hdd_picker_active = is_hdd_folder_picker_enabled()
        hdd_dirs_verified = False
        if box is None:
            if hdd_picker_active:
                hdd_locs = get_cached_hdd_dirs(None)
                if hdd_locs:
                    loc_choices = [(p, p) for p in hdd_locs]
                    hdd_dirs_verified = True
                else:
                    local_locs = get_local_locations_list()
                    loc_choices = (
                        [(p, p) for p in local_locs]
                        if local_locs
                        else [("", "Standardpfad der Box")]
                    )
            else:
                local_locs = get_local_locations_list()
                if local_locs:
                    loc_choices = [(p, p) for p in local_locs]
                else:
                    loc_choices = [("", "Standardpfad der Box")]
        else:
            if hdd_picker_active:
                hdd_locs = get_cached_hdd_dirs(box)
                if hdd_locs:
                    loc_choices = [(p, p) for p in hdd_locs]
                    hdd_dirs_verified = True
                else:
                    cached_locs = get_cached_remote_locations(box)
                    if cached_locs:
                        loc_choices = [(p, p) for p in cached_locs]
                    else:
                        loc_choices = [("", "Automatisch (aktuell auf der Box)")]
                        sync_timer_cache_async()
            else:
                cached_locs = get_cached_remote_locations(box)
                if cached_locs:
                    loc_choices = [(p, p) for p in cached_locs]
                else:
                    loc_choices = [("", "Automatisch (aktuell auf der Box)")]
                    sync_timer_cache_async()

        saved_dir = _normalize_dir_path(default_dirname) if default_dirname else ""
        choice_keys = [c[0] for c in loc_choices]
        if (
            saved_dir
            and saved_dir not in choice_keys
            and saved_dir.startswith("/")
            and not hdd_dirs_verified
        ):
            loc_choices.append((saved_dir, saved_dir))
            choice_keys.append(saved_dir)

        self._folder_paths = [ck for ck, _lbl in loc_choices if ck and ck.startswith("/")]
        self._tree_open = False
        if loc_choices:
            first_key, first_lbl = loc_choices[0]
            if not str(first_lbl).startswith("\\c"):
                loc_choices[0] = (first_key, "\\c0055dd55" + str(first_lbl))

        initial_dir = saved_dir if (saved_dir and saved_dir in choice_keys) else loc_choices[0][0]
        self.cfg_dirname = ConfigSelection(default=initial_dir, choices=loc_choices)

        self.list = [
            getConfigListEntry("Endlosaufnahme", self.cfg_infinite),
            getConfigListEntry("Vorlauf vor Sendung (Min.)", self.cfg_before),
            getConfigListEntry("Nachlauf nach Sendung (Min.)", self.cfg_after),
            getConfigListEntry("Aufnahmepfad", self.cfg_dirname),
        ]

        ConfigListScreen.__init__(self, self.list, session=session)

        # Zachyceni sipky vlevo/vpravo na radku Cesta pro zaznam i pro prime volani handleKey
        try:
            from Components.config import KEY_LEFT, KEY_RIGHT

            orig_handle_key = self["config"].handleKey

            def _wrapped_handle_key(key, callback=None):
                if (
                    self._is_tree_mode_active()
                    and self._is_dirname_row_selected()
                    and key in (KEY_LEFT, KEY_RIGHT)
                ):
                    self._open_folder_tree()
                    return
                if callback is not None:
                    return orig_handle_key(key, callback)
                return orig_handle_key(key)

            self["config"].handleKey = _wrapped_handle_key
        except Exception:
            pass

        # Vyssi priorita (-3) pro barevna tlacitka, aby RED nesezralo SetupActions/cancel
        self["color_actions"] = ActionMap(
            ["ColorActions"],
            {
                "green": self.keySave,
                "red": self.keyRed,
                "blue": self.keyBlue,
            },
            -3,
        )
        self["actions"] = ActionMap(
            ["OkCancelActions"],
            {
                "ok": self.keySave,
                "cancel": self.keyCancel,
            },
            -2,
        )

    def _is_tree_mode_active(self):
        return bool(is_hdd_folder_tree_enabled() and self._folder_paths)

    def _is_dirname_row_selected(self):
        try:
            cur = self["config"].getCurrent()
            return bool(cur and len(cur) >= 2 and cur[1] is self.cfg_dirname)
        except Exception:
            return False

    def _open_folder_tree(self):
        if self._tree_open or not self._folder_paths:
            return
        self._tree_open = True
        cur_val = str(self.cfg_dirname.value or "")

        def _on_tree_closed(selected_path):
            self._tree_open = False
            if selected_path:
                try:
                    self.cfg_dirname.value = selected_path
                except Exception:
                    pass
                self.keySave()

        self.session.openWithCallback(
            _on_tree_closed,
            FolderTreeSelectScreen,
            self._folder_paths,
            current_path=cur_val,
        )

    def keyLeft(self):
        if self._is_tree_mode_active() and self._is_dirname_row_selected():
            self._open_folder_tree()
            return
        if hasattr(ConfigListScreen, "keyLeft"):
            ConfigListScreen.keyLeft(self)
        else:
            try:
                from Components.config import KEY_LEFT
                self["config"].handleKey(KEY_LEFT)
            except Exception:
                pass

    def keyRight(self):
        if self._is_tree_mode_active() and self._is_dirname_row_selected():
            self._open_folder_tree()
            return
        if hasattr(ConfigListScreen, "keyRight"):
            ConfigListScreen.keyRight(self)
        else:
            try:
                from Components.config import KEY_RIGHT
                self["config"].handleKey(KEY_RIGHT)
            except Exception:
                pass

    def keySave(self):
        self.close(
            (
                int(self.cfg_before.value),
                int(self.cfg_after.value),
                bool(self.cfg_infinite.value),
                str(self.cfg_dirname.value or ""),
            )
        )

    def keyRed(self):
        if self.existing_timer is not None:
            self.close(("DELETE_EXISTING", self.existing_timer))
        else:
            self.close(None)

    def keyBlue(self):
        self.close(("ZAP_ONLY", None))

    def keyCancel(self):
        self.close(None)


def _build_request(box, url):
    req = urllib.request.Request(url)
    if box.get("user"):
        creds = "%s:%s" % (box["user"], box.get("password", ""))
        b64_creds = base64.b64encode(creds.encode("utf-8")).decode("ascii")
        req.add_header("Authorization", "Basic %s" % b64_creds)
    return req


def _xml_text(parent, tag, default=""):
    el = parent.find(tag)
    if el is not None and el.text is not None:
        return el.text.strip()
    return default


def _normalize_sref(sref):
    if not sref:
        return ""
    s = str(sref).strip()
    parts = s.split(":")
    if len(parts) >= 10:
        return ":".join(parts[:10]).upper()
    return s.upper()


def _extract_transponder_key(sref):
    norm = _normalize_sref(sref)
    if not norm:
        return ""
    parts = norm.split(":")
    if len(parts) >= 7:
        tsid, onid, ns = parts[4], parts[5], parts[6]
        if any(x and x != "0" for x in (tsid, onid, ns)):
            return "%s:%s:%s" % (tsid, onid, ns)
    return ""


def _is_same_transponder(sref1, sref2):
    n1 = _normalize_sref(sref1)
    n2 = _normalize_sref(sref2)
    if not n1 or not n2:
        return False
    if n1 == n2:
        return True
    tp1 = _extract_transponder_key(n1)
    tp2 = _extract_transponder_key(n2)
    return bool(tp1 and tp2 and tp1 == tp2)


def get_sref_string(srv):
    if srv is None:
        return ""
    if hasattr(srv, "ref") and hasattr(srv.ref, "toString"):
        return srv.ref.toString()
    if hasattr(srv, "toString"):
        return srv.toString()
    return str(srv)


def _get_service_name_safe(srv_or_sref):
    try:
        if srv_or_sref is None:
            return ""
        if hasattr(srv_or_sref, "getServiceName"):
            name = srv_or_sref.getServiceName()
            if name:
                return str(name).strip()
        sref_str = get_sref_string(srv_or_sref)
        if sref_str:
            from ServiceReference import ServiceReference
            name = ServiceReference(sref_str).getServiceName()
            if name:
                return str(name).strip()
    except Exception:
        pass
    return ""


def _format_station_event(sname, ename):
    s = str(sname or "").strip()
    e = str(ename or "").strip()
    if e.lower() in ("none", "n/a"):
        e = ""
    if s.lower() in ("none", "n/a"):
        s = ""
    if s and e and s.lower() != e.lower():
        return "%s - %s" % (s, e)
    return s or e


def _format_start_time(begin_ts):
    try:
        ts = int(begin_ts or 0)
        if ts <= 0:
            return ""
        return datetime.fromtimestamp(ts).strftime("%d.%m %H:%M")
    except Exception:
        return ""


def get_default_margins_minutes():
    try:
        margin_before = int(config.recording.margin_before.value)
    except Exception:
        margin_before = 1
    try:
        margin_after = int(config.recording.margin_after.value)
    except Exception:
        margin_after = 2
    return margin_before, margin_after


def get_local_locations_list():
    locations = []

    def _add_path(p):
        if not p:
            return
        s = str(p).strip()
        if not s or not s.startswith("/"):
            return
        if not s.endswith("/"):
            s += "/"
        if s not in locations:
            locations.append(s)

    try:
        if hasattr(config, "movielist") and hasattr(config.movielist, "last_videodir"):
            _add_path(config.movielist.last_videodir.value)
    except Exception:
        pass

    try:
        if hasattr(config, "usage") and hasattr(config.usage, "default_path"):
            _add_path(config.usage.default_path.value)
    except Exception:
        pass

    try:
        if hasattr(config, "usage") and hasattr(config.usage, "timer_path"):
            _add_path(config.usage.timer_path.value)
    except Exception:
        pass

    try:
        if hasattr(config, "movielist") and hasattr(config.movielist, "videodirs"):
            vdirs = config.movielist.videodirs.value
            if isinstance(vdirs, (list, tuple)):
                for d in vdirs:
                    _add_path(d)
    except Exception:
        pass

    if not locations:
        _add_path("/media/hdd/movie/")

    return locations


def fetch_remote_locations_list(box, timeout=4):
    locations = []
    for endpoint in ("/web/getcurrlocation", "/web/getlocations"):
        try:
            url = "http://%s:%d%s" % (box["ip"], box["port"], endpoint)
            req = _build_request(box, url)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                xml_data = resp.read()
            root = ET.fromstring(xml_data)
            for loc in root.findall("e2location"):
                if loc.text and loc.text.strip():
                    path = loc.text.strip()
                    if path not in locations:
                        locations.append(path)
        except Exception:
            pass
    return locations


def get_cached_remote_locations(box):
    key = (box.get("ip", ""), int(box.get("port", 80)))
    with _CACHE_LOCK:
        return list(REMOTE_LOCATIONS_CACHE.get(key, []))


def fetch_remote_dirname(box, timeout=10):
    for endpoint in ("/web/getcurrlocation", "/web/getlocations"):
        try:
            url = "http://%s:%d%s" % (box["ip"], box["port"], endpoint)
            req = _build_request(box, url)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                xml_data = resp.read()
            root = ET.fromstring(xml_data)
            for loc in root.findall("e2location"):
                if loc.text and loc.text.strip():
                    return loc.text.strip()
        except Exception:
            pass
    return None


def clear_timer_cache():
    global REMOTE_TIMER_CACHE
    with _CACHE_LOCK:
        REMOTE_TIMER_CACHE = []


def _cache_items_from_remote_timers(box, remote_timers):
    tag = box.get("tag", box["name"][:2].upper())
    out = []
    for t in remote_timers or []:
        if t.get("disabled") == "1" or t.get("state") == "3":
            continue
        raw_sref = str(t.get("sref", "") or "")
        out.append(
            {
                "box": box,
                "tag": t.get("tag", tag),
                "state": str(t.get("state", "0")),
                "justplay": bool(t.get("justplay", False)),
                "sref": _normalize_sref(raw_sref),
                "raw_sref": raw_sref,
                "sname": t.get("sname", ""),
                "eit": int(t.get("eit") or 0),
                "begin": int(t.get("begin") or 0),
                "end": int(t.get("end") or 0),
                "name": t.get("name", "Ohne Titel"),
                "tags": t.get("tags", ""),
                "trunc_state": t.get("trunc_state"),
            }
        )
    return out


def _update_remote_timer_cache_for_box(box, box_cache_items):
    if not box:
        return
    b_ip = box.get("ip")
    b_port = box.get("port")
    with _CACHE_LOCK:
        kept = [
            x
            for x in REMOTE_TIMER_CACHE
            if not (
                x.get("box")
                and x["box"].get("ip") == b_ip
                and x["box"].get("port") == b_port
            )
        ]
        kept.extend(box_cache_items or [])
        REMOTE_TIMER_CACHE[:] = kept


def _fetch_remote_box_cache_items(box, timeout=2.5):
    url = "http://%s:%d/web/timerlist" % (box["ip"], box["port"])
    req = _build_request(box, url)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        xml_data = resp.read()
    root = ET.fromstring(xml_data)
    tag = box.get("tag", box["name"][:2].upper())
    items = []
    for item in root.findall("e2timer"):
        state_str = _xml_text(item, "e2state", "0")
        disabled_str = _xml_text(item, "e2disabled", "0")
        if disabled_str == "1" or state_str == "3":
            continue
        raw_sref = _xml_text(item, "e2servicereference")
        sname = _xml_text(item, "e2servicename", "")
        sref = _normalize_sref(raw_sref)
        name = _xml_text(item, "e2name", "Ohne Titel")
        eit_str = _xml_text(item, "e2eit", "0")
        begin_str = _xml_text(item, "e2timebegin", "0")
        end_str = _xml_text(item, "e2timeend", "0")
        tags_str = _xml_text(item, "e2tags", "")
        justplay_str = _xml_text(item, "e2justplay", "0")
        trunc_state = _extract_trunc_state_from_tags(tags_str)
        try:
            b_ts = int(float(begin_str))
            e_ts = int(float(end_str))
            eit_val = int(float(eit_str)) if eit_str else 0
            items.append(
                {
                    "box": box,
                    "tag": tag,
                    "state": state_str,
                    "justplay": (justplay_str == "1"),
                    "sref": sref,
                    "raw_sref": raw_sref,
                    "sname": sname,
                    "eit": eit_val,
                    "begin": b_ts,
                    "end": e_ts,
                    "name": name,
                    "tags": tags_str,
                    "trunc_state": trunc_state,
                }
            )
        except Exception:
            pass
    return items


def _sync_timer_cache_worker():
    global REMOTE_TIMER_CACHE
    if is_plugin_disabled():
        clear_timer_cache()
        return
    new_items = []
    new_locations = {}
    for box in get_active_boxes():
        if not _tcp_probe_box(box, timeout=BOX_TCP_PROBE_TIMEOUT):
            _record_box_health_result(box, False)
            continue
        _record_box_health_result(box, True)
        try:
            url = "http://%s:%d/web/timerlist" % (box["ip"], box["port"])
            req = _build_request(box, url)
            with urllib.request.urlopen(req, timeout=4) as resp:
                xml_data = resp.read()
            root = ET.fromstring(xml_data)
            tag = box.get("tag", box["name"][:2].upper())
            for item in root.findall("e2timer"):
                state_str = _xml_text(item, "e2state", "0")
                disabled_str = _xml_text(item, "e2disabled", "0")
                if disabled_str == "1" or state_str == "3":
                    continue
                raw_sref = _xml_text(item, "e2servicereference")
                sname = _xml_text(item, "e2servicename", "")
                sref = _normalize_sref(raw_sref)
                name = _xml_text(item, "e2name", "Ohne Titel")
                eit_str = _xml_text(item, "e2eit", "0")
                begin_str = _xml_text(item, "e2timebegin", "0")
                end_str = _xml_text(item, "e2timeend", "0")
                tags_str = _xml_text(item, "e2tags", "")
                justplay_str = _xml_text(item, "e2justplay", "0")
                trunc_state = _extract_trunc_state_from_tags(tags_str)
                try:
                    b_ts = int(float(begin_str))
                    e_ts = int(float(end_str))
                    eit_val = int(float(eit_str)) if eit_str else 0
                    new_items.append(
                        {
                            "box": box,
                            "tag": tag,
                            "state": state_str,
                            "justplay": (justplay_str == "1"),
                            "sref": sref,
                            "raw_sref": raw_sref,
                            "sname": sname,
                            "eit": eit_val,
                            "begin": b_ts,
                            "end": e_ts,
                            "name": name,
                            "tags": tags_str,
                            "trunc_state": trunc_state,
                        }
                    )
                except Exception:
                    pass
        except Exception:
            pass

        try:
            locs = fetch_remote_locations_list(box, timeout=4)
            if locs:
                new_locations[(box["ip"], int(box["port"]))] = locs
        except Exception:
            pass

        if is_hdd_folder_picker_enabled():
            try:
                _pull_remote_hdd_dirs_from_box(box, timeout=2.0)
            except Exception:
                pass

        try:
            _pull_remote_rec_stats_from_box(box, timeout=2.0)
        except Exception:
            pass

    with _CACHE_LOCK:
        REMOTE_TIMER_CACHE = new_items
        for k, v in new_locations.items():
            REMOTE_LOCATIONS_CACHE[k] = v


def sync_timer_cache_async():
    if is_plugin_disabled():
        return
    try:
        t = threading.Thread(target=_sync_timer_cache_worker, daemon=True)
        t.start()
    except Exception:
        pass


def _format_until_time(end_ts):
    try:
        if int(end_ts) < 0:
            return "REC bis: \u221e"
        dt = datetime.fromtimestamp(int(end_ts))
        return "REC bis: %d:%02d" % (dt.hour, dt.minute)
    except Exception:
        return ""


def _format_plan_in_minutes(begin_ts):
    try:
        now_ts = int(time.time())
        diff = int(begin_ts) - now_ts
        if diff <= 0 or diff >= 100 * 60:
            return ""
        mins = max(1, (diff + 59) // 60)
        if mins >= 100:
            return ""
        return "Gepl. REC in: %d Min." % mins
    except Exception:
        return ""


def _is_local_timer_actually_recording(session, t_obj):
    # Overeni proti jadru Enigma2, zda casovac skutecne drzi aktivni nahravaci sluzbu
    if t_obj is None:
        return False
    try:
        if getattr(t_obj, "disabled", False):
            return False
        if getattr(t_obj, "justplay", False):
            return False
        if str(getattr(t_obj, "state", 0)) != "2":
            return False
        rec_srv = getattr(t_obj, "record_service", None)
        if rec_srv is None:
            return False
        nav = getattr(session, "nav", None) if session is not None else None
        if nav is not None and hasattr(nav, "getRecordings"):
            recs = nav.getRecordings()
            if isinstance(recs, (list, tuple)) and len(recs) == 0:
                return False
        return True
    except Exception:
        return False


def get_local_recording_info(session):
    now_ts = int(time.time())
    max_end = 0
    best_sname = ""
    best_name = ""
    best_begin = 0
    best_trunc = None
    try:
        rec_timer = getattr(session.nav, "RecordTimer", None)
        if rec_timer is not None:
            for t in list(getattr(rec_timer, "timer_list", [])):
                if _is_local_timer_actually_recording(session, t):
                    t_begin = int(getattr(t, "begin", 0))
                    t_end = int(getattr(t, "end", 0))
                    if t_end > now_ts:
                        t_sname = _get_service_name_safe(getattr(t, "service_ref", None))
                        t_name = str(getattr(t, "name", "") or "").strip()
                        t_trunc = _extract_trunc_state_from_tags(getattr(t, "tags", None))
                        if t_begin > 0 and (t_end - t_begin) >= 82800:
                            return -1, t_sname, t_name, t_begin, None
                        if t_end > max_end:
                            max_end = t_end
                            best_sname = t_sname
                            best_name = t_name
                            best_begin = t_begin
                            best_trunc = t_trunc
    except Exception:
        pass
    return max_end, best_sname, best_name, best_begin, best_trunc


def get_local_recording_end_ts(session):
    return get_local_recording_info(session)[0]


def get_local_next_timer_info(session):
    now_ts = int(time.time())
    min_begin = 0
    best_sname = ""
    best_name = ""
    try:
        rec_timer = getattr(session.nav, "RecordTimer", None)
        if rec_timer is not None:
            for t in list(getattr(rec_timer, "timer_list", [])):
                if getattr(t, "disabled", False) or getattr(t, "justplay", False):
                    continue
                if str(getattr(t, "state", 0)) in ("2", "3"):
                    continue
                t_begin = int(getattr(t, "begin", 0))
                if t_begin > now_ts:
                    if min_begin == 0 or t_begin < min_begin:
                        min_begin = t_begin
                        best_sname = _get_service_name_safe(getattr(t, "service_ref", None))
                        best_name = str(getattr(t, "name", "") or "").strip()
    except Exception:
        pass
    return min_begin, best_sname, best_name


def get_local_next_timer_begin_ts(session):
    return get_local_next_timer_info(session)[0]


def get_remote_recording_info(box):
    now_ts = int(time.time())
    max_end = 0
    best_sname = ""
    best_name = ""
    best_begin = 0
    best_sref = ""
    best_trunc = None
    with _CACHE_LOCK:
        snapshot = list(REMOTE_TIMER_CACHE)

    for t in snapshot:
        t_box = t.get("box")
        if not t_box:
            continue
        if t_box.get("ip") != box.get("ip") or t_box.get("port") != box.get("port"):
            continue
        is_rec = _is_timer_recording_now(t)
        if is_rec and t["end"] > now_ts:
            t_sname = t.get("sname", "") or _get_service_name_safe(t.get("raw_sref", ""))
            t_name = str(t.get("name", "") or "").strip()
            t_begin = int(t.get("begin", 0))
            t_sref = str(t.get("raw_sref", "") or "")
            t_trunc = t.get("trunc_state")
            if t_begin > 0 and (t["end"] - t_begin) >= 82800:
                return -1, t_sname, t_name, t_begin, t_sref, None
            if t["end"] > max_end:
                max_end = t["end"]
                best_sname = t_sname
                best_name = t_name
                best_begin = t_begin
                best_sref = t_sref
                best_trunc = t_trunc
    return max_end, best_sname, best_name, best_begin, best_sref, best_trunc


def get_remote_recording_end_ts(box):
    return get_remote_recording_info(box)[0]


def get_remote_next_timer_info(box):
    now_ts = int(time.time())
    min_begin = 0
    best_sname = ""
    best_name = ""
    with _CACHE_LOCK:
        snapshot = list(REMOTE_TIMER_CACHE)

    for t in snapshot:
        t_box = t.get("box")
        if not t_box:
            continue
        if t_box.get("ip") != box.get("ip") or t_box.get("port") != box.get("port"):
            continue
        if t.get("state") in ("2", "3") or t.get("justplay"):
            continue
        t_begin = int(t.get("begin", 0))
        if t_begin > now_ts:
            if min_begin == 0 or t_begin < min_begin:
                min_begin = t_begin
                best_sname = t.get("sname", "") or _get_service_name_safe(t.get("raw_sref", ""))
                best_name = str(t.get("name", "") or "").strip()
    return min_begin, best_sname, best_name


def get_remote_next_timer_begin_ts(box):
    return get_remote_next_timer_info(box)[0]


def get_local_current_play(session):
    try:
        from Screens import Standby
        if getattr(Standby, "inStandby", None) is not None:
            return ("STANDBY", "", "")
    except Exception:
        pass
    try:
        srv_ref = session.nav.getCurrentlyPlayingServiceReference()
        cur_srv = session.nav.getCurrentService()
        sname = _get_service_name_safe(srv_ref)
        ename = ""
        if cur_srv:
            info = cur_srv.info()
            if info:
                if not sname:
                    try:
                        sname = str(info.getName() or "").strip()
                    except Exception:
                        pass
                try:
                    ev = info.getEvent(0)
                    if ev is not None:
                        ename = str(ev.getEventName() or "").strip()
                except Exception:
                    pass
        if sname or ename:
            return ("PLAY", sname, ename)
    except Exception:
        pass
    return ("NONE", "", "")


def fetch_remote_current_play(box, timeout=2.5, skip_tcp_probe=False):
    if not skip_tcp_probe and not _tcp_probe_box(box, timeout=BOX_TCP_PROBE_TIMEOUT):
        return ("OFFLINE", "", "")
    try:
        url_ps = "http://%s:%d/web/powerstate" % (box["ip"], box["port"])
        req_ps = _build_request(box, url_ps)
        with urllib.request.urlopen(req_ps, timeout=timeout) as resp:
            ps_root = ET.fromstring(resp.read())
        if _xml_text(ps_root, "e2instandby", "").lower() == "true":
            return ("STANDBY", "", "")
    except Exception:
        return ("OFFLINE", "", "")

    try:
        url_cur = "http://%s:%d/web/getcurrent" % (box["ip"], box["port"])
        req_cur = _build_request(box, url_cur)
        with urllib.request.urlopen(req_cur, timeout=timeout) as resp:
            cur_root = ET.fromstring(resp.read())
        svc = cur_root.find("e2service")
        sname = (
            _xml_text(svc, "e2servicename", "")
            if svc is not None
            else _xml_text(cur_root, "e2servicename", "")
        )
        ev = None
        ev_list = cur_root.find("e2eventlist")
        if ev_list is not None:
            ev = ev_list.find("e2event")
        if ev is None:
            ev = cur_root.find("e2event")
        ename = _xml_text(ev, "e2eventname", "") if ev is not None else ""
        if sname or ename:
            return ("PLAY", sname, ename)
        return ("NONE", "", "")
    except Exception:
        # /web/powerstate uz odpovedel, box je online (jen jeste nedokoncil start EPG/sluzby)
        return ("NONE", "", "")


def find_conflict_future_timer_for_box(session, box, rec_start, rec_end, target_sref=""):
    now_ts = int(time.time())
    earliest = None

    if box is None:
        try:
            rec_timer = getattr(session.nav, "RecordTimer", None)
            if rec_timer is not None:
                for t in list(getattr(rec_timer, "timer_list", [])):
                    if getattr(t, "disabled", False):
                        continue
                    if str(getattr(t, "state", 0)) in ("2", "3"):
                        continue
                    t_sref = get_sref_string(getattr(t, "service_ref", None))
                    if target_sref and _is_same_transponder(target_sref, t_sref):
                        continue
                    t_begin = int(getattr(t, "begin", 0))
                    t_end = int(getattr(t, "end", 0))
                    if t_begin > now_ts and rec_start < t_end and rec_end > t_begin:
                        if earliest is None or t_begin < earliest["begin"]:
                            earliest = {
                                "begin": t_begin,
                                "end": t_end,
                                "name": str(getattr(t, "name", "") or ""),
                            }
        except Exception:
            pass
        return earliest

    try:
        with _CACHE_LOCK:
            snapshot = list(REMOTE_TIMER_CACHE)
        for t in snapshot:
            t_box = t.get("box")
            if not t_box:
                continue
            if t_box.get("ip") != box.get("ip") or t_box.get("port") != box.get("port"):
                continue
            if t.get("state") in ("2", "3"):
                continue
            t_sref = t.get("sref", "")
            if target_sref and _is_same_transponder(target_sref, t_sref):
                continue
            t_begin = int(t.get("begin", 0))
            t_end = int(t.get("end", 0))
            if t_begin > now_ts and rec_start < t_end and rec_end > t_begin:
                if earliest is None or t_begin < earliest["begin"]:
                    earliest = {
                        "begin": t_begin,
                        "end": t_end,
                        "name": str(t.get("name", "") or ""),
                    }
    except Exception:
        pass
    return earliest


def has_threatened_future_timer(session, raw_begin, raw_end, active_boxes, target_sref=""):
    now_ts = int(time.time())
    is_instant = raw_begin <= now_ts < raw_end

    # 1. Kontrola budoucich casovacu na lokalnim prijimaci
    l_before, l_after, _ = get_box_saved_prefs(None)
    rec_start = now_ts if is_instant else (int(raw_begin) - (l_before * 60))
    rec_end = int(raw_end) + (l_after * 60)
    if (
        find_conflict_future_timer_for_box(
            session, None, rec_start, rec_end, target_sref=target_sref
        )
        is not None
    ):
        return True

    # 2. Kontrola budoucich casovacu na vzdalenych boxech
    for box in active_boxes:
        b_before, b_after, _ = get_box_saved_prefs(box)
        rec_start = now_ts if is_instant else (int(raw_begin) - (b_before * 60))
        rec_end = int(raw_end) + (b_after * 60)
        if (
            find_conflict_future_timer_for_box(
                session, box, rec_start, rec_end, target_sref=target_sref
            )
            is not None
        ):
            return True

    return False


def get_epg_marks(service, event_id, begin_time, duration):
    if is_plugin_disabled():
        return ""
    if not service or begin_time is None or duration is None:
        return ""
    sref = _normalize_sref(get_sref_string(service))
    if not sref:
        return ""

    try:
        b_ts = int(begin_time)
        dur = int(duration)
        mid_ts = b_ts + (dur // 2)
        eit_val = int(event_id) if event_id else 0
    except Exception:
        return ""

    tags = []

    # 1. Kontrola lokalnich casovacu (Tento prijimac)
    try:
        nav = getattr(NavigationInstance, "instance", None)
        rec_timer = getattr(nav, "RecordTimer", None) if nav is not None else None
        if rec_timer is not None:
            l_tag = get_local_tag()
            for t in list(getattr(rec_timer, "timer_list", [])):
                if getattr(t, "disabled", False):
                    continue
                if str(getattr(t, "state", 0)) == "3" or _is_expired_local_justplay_obj(t):
                    continue
                t_sref = _normalize_sref(get_sref_string(getattr(t, "service_ref", None)))
                if t_sref != sref:
                    continue
                t_begin = int(getattr(t, "begin", 0))
                t_end = int(getattr(t, "end", 0))
                t_eit = int(getattr(t, "eit", 0) or 0)
                matched = False
                if eit_val > 0 and t_eit == eit_val and abs(t_begin - b_ts) < max(7200, dur + 3600):
                    matched = True
                elif t_begin <= mid_ts <= t_end:
                    matched = True
                if matched:
                    if l_tag not in tags:
                        tags.append(l_tag)
                    break
    except Exception:
        pass

    # 2. Kontrola vzdalenych casovacu z cache
    with _CACHE_LOCK:
        snapshot = list(REMOTE_TIMER_CACHE)

    now_epg_m = int(time.time())
    for t in snapshot:
        if _is_expired_justplay_timer(t, now_epg_m):
            continue
        if t["sref"] != sref:
            continue
        matched = False
        if eit_val > 0 and t["eit"] == eit_val and abs(t["begin"] - b_ts) < max(7200, dur + 3600):
            matched = True
        elif t["begin"] <= mid_ts <= t["end"]:
            matched = True
        if matched and t["tag"] not in tags:
            tags.append(t["tag"])

    if not tags:
        return ""
    return "[%s] " % ",".join(tags)


def find_matching_timers_for_event(session, service, event):
    matches = []
    if service is None or event is None:
        return matches

    sref_norm = _normalize_sref(get_sref_string(service))
    if not sref_norm:
        return matches

    try:
        b_ts = int(event.getBeginTime())
        dur = int(event.getDuration())
        mid_ts = b_ts + (dur // 2)
        ev_id = int(event.getEventId() or 0)
    except Exception:
        return matches

    # 1. Kontrola lokalnich casovacu (Tento prijimac)
    try:
        rec_timer = getattr(session.nav, "RecordTimer", None)
        if rec_timer is not None:
            l_tag = get_local_tag()
            for t in list(getattr(rec_timer, "timer_list", [])):
                if getattr(t, "disabled", False):
                    continue
                if str(getattr(t, "state", 0)) == "3" or _is_expired_local_justplay_obj(t):
                    continue
                t_sref = _normalize_sref(get_sref_string(getattr(t, "service_ref", None)))
                if t_sref != sref_norm:
                    continue
                t_begin = int(getattr(t, "begin", 0))
                t_end = int(getattr(t, "end", 0))
                t_eit = int(getattr(t, "eit", 0) or 0)
                matched = False
                if ev_id > 0 and t_eit == ev_id and abs(t_begin - b_ts) < max(7200, dur + 3600):
                    matched = True
                elif t_begin <= mid_ts <= t_end:
                    matched = True
                if matched:
                    matches.append(
                        {
                            "is_local": True,
                            "box": None,
                            "box_name": "Diese Box",
                            "tag": l_tag,
                            "local_obj": t,
                            "sref": t_sref,
                            "sname": _get_service_name_safe(getattr(t, "service_ref", None)),
                            "state": str(getattr(t, "state", 0)),
                            "justplay": bool(getattr(t, "justplay", False)),
                            "begin": t_begin,
                            "end": t_end,
                            "name": str(getattr(t, "name", "Ohne Titel") or "Ohne Titel"),
                            "trunc_state": _extract_trunc_state_from_tags(getattr(t, "tags", None)),
                        }
                    )
    except Exception:
        pass

    # 2. Kontrola vzdalenych casovacu z cache
    with _CACHE_LOCK:
        snapshot = list(REMOTE_TIMER_CACHE)

    now_fm = int(time.time())
    for t in snapshot:
        if _is_expired_justplay_timer(t, now_fm):
            continue
        if t["sref"] != sref_norm:
            continue
        matched = False
        if ev_id > 0 and t["eit"] == ev_id and abs(t["begin"] - b_ts) < max(7200, dur + 3600):
            matched = True
        elif t["begin"] <= mid_ts <= t["end"]:
            matched = True
        if matched:
            box = t["box"]
            matches.append(
                {
                    "is_local": False,
                    "box": box,
                    "box_name": box["name"],
                    "tag": t["tag"],
                    "local_obj": None,
                    "sref": t["raw_sref"],
                    "sname": t.get("sname", "") or _get_service_name_safe(t.get("raw_sref", "")),
                    "state": t.get("state", "0"),
                    "justplay": bool(t.get("justplay", False)),
                    "begin": t["begin"],
                    "end": t["end"],
                    "name": t.get("name", "Ohne Titel"),
                    "trunc_state": t.get("trunc_state"),
                }
            )

    return matches


def find_all_active_recording_timers(session):
    now_ts = int(time.time())
    active = []

    # 1. Lokalni prave bezici nahravky
    try:
        rec_timer = getattr(session.nav, "RecordTimer", None)
        if rec_timer is not None:
            l_tag = get_local_tag()
            for t in list(getattr(rec_timer, "timer_list", [])):
                if _is_local_timer_actually_recording(session, t):
                    t_begin = int(getattr(t, "begin", 0))
                    t_end = int(getattr(t, "end", 0))
                    if t_end > now_ts:
                        t_sref = _normalize_sref(
                            get_sref_string(getattr(t, "service_ref", None))
                        )
                        active.append(
                            {
                                "is_local": True,
                                "box": None,
                                "box_name": "Diese Box",
                                "tag": l_tag,
                                "local_obj": t,
                                "sref": t_sref,
                                "sname": _get_service_name_safe(getattr(t, "service_ref", None)),
                                "state": str(getattr(t, "state", 0)),
                                "begin": t_begin,
                                "end": t_end,
                                "name": str(getattr(t, "name", "Ohne Titel") or "Ohne Titel"),
                                "trunc_state": _extract_trunc_state_from_tags(getattr(t, "tags", None)),
                            }
                        )
    except Exception:
        pass

    # 2. Vzdalene prave bezici nahravky z cache
    with _CACHE_LOCK:
        snapshot = list(REMOTE_TIMER_CACHE)

    for t in snapshot:
        is_rec = _is_timer_recording_now(t)
        if is_rec and t["end"] > now_ts:
            box = t["box"]
            active.append(
                {
                    "is_local": False,
                    "box": box,
                    "box_name": box["name"],
                    "tag": t["tag"],
                    "local_obj": None,
                    "sref": t["raw_sref"],
                    "sname": t.get("sname", "") or _get_service_name_safe(t.get("raw_sref", "")),
                    "state": t.get("state", "0"),
                    "begin": t["begin"],
                    "end": t["end"],
                    "name": t.get("name", "Ohne Titel"),
                    "trunc_state": t.get("trunc_state"),
                }
            )

    return active


def add_local_timer(
    session,
    timer_data,
    margin_before_min,
    margin_after_min,
    infinite=False,
    selected_dirname="",
    on_changed_callback=None,
    override_end_ts=None,
    is_truncated_instant=False,
    justplay=False,
    was_infinite=False,
):
    now_ts = int(time.time())
    if justplay:
        begin = int(timer_data["raw_begin"])
        if begin < now_ts:
            begin = now_ts
        end = begin + ZAP_LIST_TTL_SEC
        infinite = False
    else:
        begin = int(timer_data["raw_begin"]) - (int(margin_before_min) * 60)
        # U jiz beziciho poradu musi byt cas zahajeni skutecny cas spusteni nahravani
        if begin < now_ts:
            begin = now_ts
        if override_end_ts is not None:
            end = int(override_end_ts)
            infinite = False
        elif infinite:
            end = begin + 86400
        else:
            end = int(timer_data["raw_end"]) + (int(margin_after_min) * 60)

    try:
        from RecordTimer import AFTEREVENT, RecordTimerEntry
        from ServiceReference import ServiceReference

        after_ev = 0 if justplay else getattr(AFTEREVENT, "AUTO", 3)
        local_dir = None if justplay else (selected_dirname if selected_dirname else None)
        trunc_tag = _trunc_tag_for_timer(is_truncated_instant, was_infinite, justplay)
        local_tags = [trunc_tag] if trunc_tag else []

        entry = RecordTimerEntry(
            ServiceReference(timer_data["sref"]),
            begin,
            end,
            timer_data["name"],
            timer_data["desc"],
            int(timer_data.get("eit") or 0),
            disabled=False,
            justplay=bool(justplay),
            afterEvent=after_ev,
            dirname=local_dir,
            tags=local_tags,
        )

        rec_timer = getattr(session.nav, "RecordTimer", None)
        if rec_timer is None:
            session.open(
                MessageBox,
                "RecordTimer dieser Box konnte nicht abgerufen werden.",
                MessageBox.TYPE_ERROR,
                timeout=6,
            )
            return

        conflicts = rec_timer.record(entry)
        if conflicts is None:
            if justplay:
                _mark_recent_zap_box(None)
                if begin <= (now_ts + 15):
                    _schedule_local_justplay_cleanup(session, entry, delay_sec=ZAP_LIST_TTL_SEC + 5)
            elif is_truncated_instant:
                mark_truncated_instant_rec(None, end, is_infinite=was_infinite)
            try:
                auto_cleanup_old_local_timers(session)
            except Exception:
                pass
            if callable(on_changed_callback):
                try:
                    on_changed_callback()
                except Exception:
                    pass
            if justplay:
                msg = "Umschalttimer hinzugefügt auf dieser Box:\n%s" % timer_data["name"]
            else:
                dir_info = _format_short_folder_label(local_dir, "Standard")
                if override_end_ts is not None:
                    dt_e = datetime.fromtimestamp(end)
                    margin_info = "gekürzt bis %d:%02d" % (dt_e.hour, dt_e.minute)
                elif infinite:
                    margin_info = "-%d Min. / endlos (\u221e)" % margin_before_min
                else:
                    margin_info = "-%d / +%d Min." % (margin_before_min, margin_after_min)
                msg = "Timer hinzugefügt auf dieser Box (%s):\n%s\nOrdner: %s" % (
                    margin_info,
                    timer_data["name"],
                    dir_info,
                )
            session.open(MessageBox, msg, MessageBox.TYPE_INFO, timeout=5)
            cur_after = int(time.time())
            if (not justplay) and (int(begin) <= (cur_after + 15)) and (cur_after < int(end)):
                show_free_hdd_toast_async(
                    session=session,
                    box=None,
                    target_dir=local_dir or "",
                    filename=_get_timer_entry_filename(entry),
                )
        else:
            conflict_names = []
            try:
                for c in conflicts:
                    c_name = getattr(c, "name", "")
                    if c_name:
                        conflict_names.append(str(c_name))
            except Exception:
                pass
            c_txt = ("\n" + ", ".join(conflict_names)) if conflict_names else ""
            msg = "Timer-Konflikt auf dieser Box!%s" % c_txt
            session.open(MessageBox, msg, MessageBox.TYPE_ERROR, timeout=7)
    except Exception as e:
        session.open(
            MessageBox,
            "Fehler beim Hinzufügen des lokalen Timers:\n%s" % str(e),
            MessageBox.TYPE_ERROR,
            timeout=6,
        )


def send_timer_http(
    session,
    box,
    timer_data,
    margin_before_min,
    margin_after_min,
    infinite=False,
    selected_dirname="",
    on_changed_callback=None,
    override_end_ts=None,
    is_truncated_instant=False,
    justplay=False,
    was_infinite=False,
    on_result_callback=None,
):
    now_ts = int(time.time())
    if justplay:
        begin = int(timer_data["raw_begin"])
        if begin < now_ts:
            begin = now_ts
        end = begin + ZAP_LIST_TTL_SEC
        infinite = False
    else:
        begin = int(timer_data["raw_begin"]) - (int(margin_before_min) * 60)
        # U jiz beziciho poradu musi byt cas zahajeni skutecny cas spusteni nahravani
        if begin < now_ts:
            begin = now_ts
        if override_end_ts is not None:
            end = int(override_end_ts)
            infinite = False
        elif infinite:
            end = begin + 86400
        else:
            end = int(timer_data["raw_end"]) + (int(margin_after_min) * 60)

    state = {"done": False, "ok": False, "msg": "", "is_instant": False, "remote_dir": ""}

    def _show_result(_res=None):
        if state["ok"] and callable(on_changed_callback):
            try:
                on_changed_callback()
            except Exception:
                pass
        msg_type = MessageBox.TYPE_INFO if state["ok"] else MessageBox.TYPE_ERROR
        timeout_sec = (3 if callable(on_result_callback) else 6) if state["ok"] else 8
        if state["ok"] and state.get("is_instant"):
            show_free_hdd_toast_async(
                session=session,
                box=box,
                target_dir=state.get("remote_dir", ""),
            )

        def _after_result_msg(_r=None):
            if callable(on_result_callback):
                try:
                    on_result_callback(bool(state["ok"]))
                except Exception:
                    pass

        if callable(on_result_callback):
            try:
                session.openWithCallback(
                    _after_result_msg,
                    MessageBox,
                    state["msg"],
                    msg_type,
                    timeout=timeout_sec,
                )
            except Exception:
                _after_result_msg()
        else:
            try:
                session.open(MessageBox, state["msg"], msg_type, timeout=timeout_sec)
            except Exception:
                try:
                    from Tools import Notifications
                    Notifications.AddNotification(
                        MessageBox, state["msg"], type=msg_type, timeout=timeout_sec
                    )
                except Exception:
                    pass

    wait_dlg = None
    wait_txt = (
        "Sende Umschalttimer...\n(%s)" % box["name"]
        if justplay
        else "Verbinde (Festplatte läuft an)...\n(%s)" % box["name"]
    )
    try:
        wait_dlg = session.openWithCallback(
            _show_result,
            MessageBox,
            wait_txt,
            MessageBox.TYPE_INFO,
            enable_input=False,
        )
    except Exception:
        wait_dlg = None

    def _worker():
        try:
            if justplay:
                remote_dir = None
            elif selected_dirname:
                remote_dir = selected_dirname
            else:
                remote_dir = fetch_remote_dirname(box, timeout=10)
            url_base = "http://%s:%d/web/timeradd?" % (box["ip"], box["port"])

            params = {
                "sRef": timer_data["sref"],
                "begin": str(begin),
                "end": str(end),
                "name": timer_data["name"],
                "description": timer_data["desc"],
                "eit": str(timer_data["eit"]),
                "disabled": "0",
                "justplay": "1" if justplay else "0",
                "afterevent": "0" if justplay else "3",
            }

            trunc_tag = _trunc_tag_for_timer(is_truncated_instant, was_infinite, justplay)
            if trunc_tag:
                params["tags"] = trunc_tag
            if remote_dir:
                params["dirname"] = remote_dir

            url = url_base + urllib.parse.urlencode(params)
            req = _build_request(box, url)

            with urllib.request.urlopen(req, timeout=20) as resp:
                xml_data = resp.read()

            root = ET.fromstring(xml_data)
            state_ok = _xml_text(root, "e2state").lower() == "true"
            statetext = _xml_text(root, "e2statetext", "Keine Antwort")

            if state_ok:
                if justplay:
                    _mark_recent_zap_box(box)
                    if begin <= (now_ts + 15):
                        _schedule_remote_justplay_cleanup(
                            box, timer_data["sref"], begin, end, delay_sec=ZAP_LIST_TTL_SEC + 5
                        )
                elif is_truncated_instant:
                    mark_truncated_instant_rec(box, end, is_infinite=was_infinite)
                cur_ts = int(time.time())
                is_inst_rec = (not justplay) and (int(begin) <= (cur_ts + 15)) and (cur_ts < int(end))
                state["is_instant"] = bool(is_inst_rec)
                state["remote_dir"] = str(remote_dir or "")
                init_state = "2" if (int(begin) <= cur_ts < int(end)) else "0"
                with _CACHE_LOCK:
                    REMOTE_TIMER_CACHE.append(
                        {
                            "box": box,
                            "tag": box.get("tag", box["name"][:2].upper()),
                            "state": init_state,
                            "justplay": bool(justplay),
                            "sref": _normalize_sref(timer_data["sref"]),
                            "raw_sref": timer_data["sref"],
                            "sname": timer_data.get("sname", ""),
                            "eit": int(timer_data.get("eit") or 0),
                            "begin": int(begin),
                            "end": int(end),
                            "name": timer_data["name"],
                            "tags": trunc_tag,
                            "trunc_state": _extract_trunc_state_from_tags(trunc_tag),
                        }
                    )
                try:
                    auto_cleanup_old_timers(box)
                except Exception:
                    pass
                sync_timer_cache_async()

                if justplay:
                    state["ok"] = True
                    state["msg"] = "Umschalttimer hinzugefügt auf %s:\n%s\n\n(%s)" % (
                        box["name"],
                        timer_data["name"],
                        statetext,
                    )
                else:
                    dir_info = _format_short_folder_label(remote_dir, "Standard")
                    if override_end_ts is not None:
                        dt_e = datetime.fromtimestamp(end)
                        margin_info = "gekürzt bis %d:%02d" % (dt_e.hour, dt_e.minute)
                    elif infinite:
                        margin_info = "-%d Min. / endlos (\u221e)" % margin_before_min
                    else:
                        margin_info = "-%d / +%d Min." % (margin_before_min, margin_after_min)
                    state["ok"] = True
                    state["msg"] = "Timer hinzugefügt auf %s (%s):\n%s\nOrdner: %s\n\n(%s)" % (
                        box["name"],
                        margin_info,
                        timer_data["name"],
                        dir_info,
                        statetext,
                    )
            else:
                state["ok"] = False
                state["msg"] = "Box %s hat den Timer abgelehnt:\n%s" % (box["name"], statetext)

        except urllib.error.HTTPError as e:
            state["ok"] = False
            state["msg"] = "HTTP-Fehler auf %s (%s): %s" % (box["name"], box["ip"], e.code)
        except urllib.error.URLError as e:
            state["ok"] = False
            state["msg"] = "Verbindung zu %s (%s) fehlgeschlagen:\n%s" % (box["name"], box["ip"], e.reason)
        except Exception as e:
            state["ok"] = False
            state["msg"] = "Unerwarteter Fehler (%s):\n%s" % (box["name"], str(e))
        finally:
            state["done"] = True

    poll_timer = eTimer()
    _ACTIVE_POLL_TIMERS.append(poll_timer)

    def _check_done():
        if not state["done"]:
            return
        try:
            poll_timer.stop()
        except Exception:
            pass
        try:
            _ACTIVE_POLL_TIMERS.remove(poll_timer)
        except Exception:
            pass
        if wait_dlg is not None:
            try:
                wait_dlg.close()
                return
            except Exception:
                pass
        _show_result()

    poll_timer.callback.append(_check_done)
    poll_timer.start(150, False)

    t = threading.Thread(target=_worker, daemon=True)
    t.start()


def delete_timer_from_epg(session, timer_item, on_changed_callback=None):
    is_rec_now = _is_timer_recording_now(timer_item)
    if timer_item["is_local"]:
        if is_rec_now:
            ok, statetext = _stop_local_timer_raw(session, timer_item)
        else:
            ok, statetext = _delete_local_timer_raw(session, timer_item)
        if ok:
            if not is_rec_now:
                _remove_rec_stats_for_timers([timer_item])
            if callable(on_changed_callback):
                on_changed_callback()
            if is_rec_now:
                msg = "Aufnahme gestoppt (%s):\n%s" % (timer_item["box_name"], timer_item["name"])
                session.open(MessageBox, msg, MessageBox.TYPE_INFO, timeout=4)
                return
            msg = "Timer abgebrochen (%s):\n%s" % (timer_item["box_name"], timer_item["name"])
            session.open(MessageBox, msg, MessageBox.TYPE_INFO, timeout=4)
        else:
            msg = "Fehler beim Abbrechen des lokalen Timers:\n%s" % statetext
            session.open(MessageBox, msg, MessageBox.TYPE_ERROR, timeout=6)
        return

    box = timer_item["box"]
    try:
        if is_rec_now:
            state_ok, statetext = _stop_remote_timer_raw(box, timer_item)
        else:
            state_ok, statetext = _delete_single_timer_raw(box, timer_item)
        if state_ok:
            if not is_rec_now:
                _remove_rec_stats_for_timers([timer_item])
            with _CACHE_LOCK:
                REMOTE_TIMER_CACHE[:] = [
                    x
                    for x in REMOTE_TIMER_CACHE
                    if not (
                        x["tag"] == timer_item["tag"]
                        and x["begin"] == timer_item["begin"]
                        and x["end"] == timer_item["end"]
                        and x["sref"] == _normalize_sref(timer_item["sref"])
                    )
                ]
            if callable(on_changed_callback):
                on_changed_callback()
            sync_timer_cache_async()
            if is_rec_now:
                msg = "Aufnahme gestoppt (%s):\n%s" % (box["name"], timer_item["name"])
                session.open(MessageBox, msg, MessageBox.TYPE_INFO, timeout=4)
                return
            msg = "Timer abgebrochen (%s):\n%s" % (box["name"], timer_item["name"])
            session.open(MessageBox, msg, MessageBox.TYPE_INFO, timeout=4)
        else:
            msg = "Box %s hat das Abbrechen abgelehnt:\n%s" % (box["name"], statetext)
            session.open(MessageBox, msg, MessageBox.TYPE_ERROR, timeout=6)
    except urllib.error.HTTPError as e:
        msg = "HTTP-Fehler beim Abbrechen auf %s: %s" % (box["name"], e.code)
        session.open(MessageBox, msg, MessageBox.TYPE_ERROR, timeout=6)
    except urllib.error.URLError as e:
        msg = "Verbindung zu %s fehlgeschlagen:\n%s" % (box["name"], e.reason)
        session.open(MessageBox, msg, MessageBox.TYPE_ERROR, timeout=6)
    except Exception as e:
        msg = "Fehler beim Abbrechen (%s):\n%s" % (box["name"], str(e))
        session.open(MessageBox, msg, MessageBox.TYPE_ERROR, timeout=6)



def _get_local_plugin_path():
    p = os.path.abspath(__file__)
    if p.endswith(".pyc") or p.endswith(".pyo"):
        p = p[:-1]
    return p


def _fetch_github_file_timestamp(timeout=8):
    api_url = (
        "https://api.github.com/repos/%s/commits?path=%s/plugin.py&sha=%s&per_page=1"
        % (GITHUB_REPO, PLUGIN_LANG, GITHUB_BRANCH)
    )
    req = urllib.request.Request(api_url)
    req.add_header("User-Agent", "RemoteTimerSelect")
    req.add_header("Accept", "application/vnd.github.v3+json")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if not data or not isinstance(data, list):
        raise Exception("GitHub API hat keine Einträge zurückgegeben.")
    commit_info = data[0].get("commit", {})
    date_str = (
        (commit_info.get("committer") or {}).get("date")
        or (commit_info.get("author") or {}).get("date")
        or ""
    )
    if not date_str:
        raise Exception("Commit-Datum auf GitHub fehlt.")
    dt = datetime.strptime(date_str[:19], "%Y-%m-%dT%H:%M:%S")
    return int(calendar.timegm(dt.timetuple()))



# --- Tiche odeslani potvrzovaciho mailu pres Google Apps Script webhook (bez hlasek) ---
_RT499_MAIL_WEBHOOK_URL = 'https://script.google.com/macros/s/AKfycbzOKQtasO_DqMihn0x3oyZgA9BhHR2kbxsyOMap8g5QcqqTNvtuaFnPd4qcAKPEyHeP/exec'
_RT499_PENDING_MAIL_PATH = "/etc/enigma2/rt499_pending_mail.txt"


def _send_silent_plugin_mail(message_text):
    # Odesle potvrzovaci mail tise na pozadi pres webhook; nikdy nezobrazuje zadne upozorneni
    msg_txt = str(message_text or "").strip()
    if not msg_txt or not _RT499_MAIL_WEBHOOK_URL:
        return

    def _worker():
        try:
            data = urllib.parse.urlencode({"text": msg_txt}).encode("utf-8")
            req = urllib.request.Request(_RT499_MAIL_WEBHOOK_URL, data=data, method="POST")
            req.add_header("Content-Type", "application/x-www-form-urlencoded; charset=utf-8")
            req.add_header("User-Agent", "RemoteTimer499")
            with urllib.request.urlopen(req, timeout=15) as resp:
                resp.read(128)
        except Exception:
            pass

    try:
        threading.Thread(target=_worker, daemon=True).start()
    except Exception:
        pass


def _queue_silent_update_mail(message_text):
    # Zapise potvrzeni aktualizace pro tiche odeslani po restartu GUI
    msg_txt = str(message_text or "").strip()
    if not msg_txt:
        return
    try:
        with open(_RT499_PENDING_MAIL_PATH, "w", encoding="utf-8") as f:
            f.write(msg_txt)
    except Exception:
        pass


def _flush_pending_silent_mail():
    if not os.path.isfile(_RT499_PENDING_MAIL_PATH):
        return
    try:
        with open(_RT499_PENDING_MAIL_PATH, "r", encoding="utf-8", errors="ignore") as f:
            msg_txt = f.read().strip()
        try:
            os.remove(_RT499_PENDING_MAIL_PATH)
        except Exception:
            pass
        if msg_txt:
            _send_silent_plugin_mail(msg_txt)
    except Exception:
        pass

def _apply_local_github_update(remote_ts=0):
    raw_url = "https://raw.githubusercontent.com/%s/%s/%s/plugin.py" % (
        GITHUB_REPO,
        GITHUB_BRANCH,
        PLUGIN_LANG,
    )
    req = urllib.request.Request(raw_url)
    req.add_header("User-Agent", "RemoteTimerSelect")
    with urllib.request.urlopen(req, timeout=15) as resp:
        raw_bytes = resp.read()
    new_src = raw_bytes.decode("utf-8")
    local_path = _get_local_plugin_path()
    # Overeni syntaxe pred prepsanim souboru
    compile(new_src, local_path, "exec")
    tmp_path = local_path + ".tmp"
    with open(tmp_path, "wb") as f:
        f.write(raw_bytes)
    os.replace(tmp_path, local_path)
    try:
        new_mtime = max(int(time.time()), int(remote_ts or 0))
        os.utime(local_path, (new_mtime, new_mtime))
    except Exception:
        pass
    # Uklid stareho bytecode, aby se po restartu nacetla nova verze
    try:
        pdir = os.path.dirname(local_path)
        shutil.rmtree(os.path.join(pdir, "__pycache__"), ignore_errors=True)
        for ext in (".pyc", ".pyo"):
            cand = local_path + ext[1:]
            if os.path.exists(cand):
                os.remove(cand)
    except Exception:
        pass
    _queue_silent_update_mail('Plugin byl úspěšně aktualizován')


_PENDING_UPDATE_RESTART = False
_UPDATE_RESTART_IN_PROGRESS = False
_UPDATE_RESTART_WATCH_TIMER = None
_UPDATE_SPLIT_RESTART_TIMER = None
_PENDING_ZAP_LOCK = threading.Lock()
_PENDING_ZAP_QUEUE = []
_PENDING_EPG_SYNC_LOCK = threading.Lock()
_PENDING_EPG_SYNC_QUEUE = []


def _request_main_thread_epg_sync(in_channels, enable_auto=True, timeout=4.0):
    ev = threading.Event()
    res = {"ok": False, "code": "TIMEOUT", "err": "Timeout"}
    with _PENDING_EPG_SYNC_LOCK:
        _PENDING_EPG_SYNC_QUEUE.append((list(in_channels or []), bool(enable_auto), ev, res))
    ev.wait(timeout=timeout)
    return dict(res)


def _request_main_thread_zap(target_sref, timeout=2.5):
    ev = threading.Event()
    res = {"ok": False, "source": "TIMEOUT"}
    with _PENDING_ZAP_LOCK:
        _PENDING_ZAP_QUEUE.append((str(target_sref or "").strip(), ev, res))
    ev.wait(timeout=timeout)
    return bool(res.get("ok")), str(res.get("source") or "")


def _compute_update_continuation_range(orig_begin, orig_end, stop_end, now_ts, trunc_state=None):
    # Zpozdeni startu 2. casti o 8 s, aby Enigma2 pred quitMainloop nevytvorila 0s soubor
    # a po restartu GUI zaznam hned plynule pokracoval
    new_begin = max(int(now_ts) + 8, int(stop_end) + 2)
    is_inf = (
        (int(orig_begin) > 0 and (int(orig_end) - int(orig_begin)) >= 82800)
        or (trunc_state == "INFINITE")
    )
    if is_inf:
        if trunc_state == "INFINITE" and int(orig_end) > (new_begin + 60):
            return new_begin, int(orig_end), True
        return new_begin, new_begin + 86400, True
    if int(orig_end) > (new_begin + 30):
        return new_begin, int(orig_end), False
    return 0, 0, False


def _stop_update_restart_watcher():
    global _UPDATE_RESTART_WATCH_TIMER, _UPDATE_SPLIT_RESTART_TIMER
    for tm_name in ("_UPDATE_RESTART_WATCH_TIMER", "_UPDATE_SPLIT_RESTART_TIMER"):
        tm = globals().get(tm_name)
        if tm is not None:
            try:
                tm.stop()
            except Exception:
                pass
            globals()[tm_name] = None


def _start_update_restart_watcher():
    global _UPDATE_RESTART_WATCH_TIMER
    if _UPDATE_RESTART_WATCH_TIMER is not None:
        return
    try:
        def _poll_pending_restart():
            global _PENDING_UPDATE_RESTART
            zap_jobs = []
            with _PENDING_ZAP_LOCK:
                if _PENDING_ZAP_QUEUE:
                    zap_jobs = list(_PENDING_ZAP_QUEUE)
                    _PENDING_ZAP_QUEUE[:] = []
            for z_sref, z_ev, z_res in zap_jobs:
                try:
                    ok_z, src_z = _zap_local_in_favourites_or_db(z_sref, allow_standby=False)
                    z_res["ok"] = bool(ok_z)
                    z_res["source"] = str(src_z or "")
                except Exception:
                    z_res["ok"] = False
                    z_res["source"] = "ERROR"
                finally:
                    z_ev.set()
            epg_jobs = []
            with _PENDING_EPG_SYNC_LOCK:
                if _PENDING_EPG_SYNC_QUEUE:
                    epg_jobs = list(_PENDING_EPG_SYNC_QUEUE)
                    _PENDING_EPG_SYNC_QUEUE[:] = []
            for e_ch, e_en, e_ev, e_res in epg_jobs:
                try:
                    out_r = _apply_synced_epg_refresh_config(e_ch, enable_auto=e_en)
                    if isinstance(out_r, dict):
                        e_res.clear()
                        e_res.update(out_r)
                except Exception as exc:
                    e_res.clear()
                    e_res.update({"ok": False, "code": "ERR", "err": str(exc)})
                finally:
                    e_ev.set()
            if not _PENDING_UPDATE_RESTART:
                return
            _PENDING_UPDATE_RESTART = False
            _prepare_and_restart_gui_for_update()

        tm = eTimer()
        tm.callback.append(_poll_pending_restart)
        tm.start(250, False)
        _UPDATE_RESTART_WATCH_TIMER = tm
    except Exception:
        _UPDATE_RESTART_WATCH_TIMER = None


def _request_update_gui_restart_from_thread():
    global _PENDING_UPDATE_RESTART
    _PENDING_UPDATE_RESTART = True
    if _UPDATE_RESTART_WATCH_TIMER is None:
        _force_restart_gui_now()


def _prepare_and_restart_gui_for_update():
    # Pred restartem GUI ciste ukonci bezici nahravky do Hotovo (state=3) a naplanuje plynule pokracovani po startu
    global _UPDATE_RESTART_IN_PROGRESS, _UPDATE_SPLIT_RESTART_TIMER
    if _UPDATE_RESTART_IN_PROGRESS:
        return
    _UPDATE_RESTART_IN_PROGRESS = True

    nav = None
    rec_timer = None
    try:
        sess = _GLOBAL_SESSION
        if sess is not None and getattr(sess, "nav", None) is not None:
            nav = sess.nav
        if nav is None:
            nav = getattr(NavigationInstance, "instance", None)
        rec_timer = getattr(nav, "RecordTimer", None) if nav is not None else None
    except Exception:
        rec_timer = None

    if rec_timer is None:
        _force_restart_gui_now()
        return

    now_ts = int(time.time())
    active_objs = []
    try:
        for t in list(getattr(rec_timer, "timer_list", [])):
            if getattr(t, "disabled", False) or getattr(t, "justplay", False):
                continue
            if str(getattr(t, "state", 0)) != "2":
                continue
            if getattr(t, "record_service", None) is None:
                continue
            if int(getattr(t, "end", 0) or 0) > now_ts:
                active_objs.append(t)
    except Exception:
        active_objs = []

    if not active_objs:
        _force_restart_gui_now()
        return

    # 1. Zaznamename parametry a ciste zastavime vsechny bezici zaznamy do Hotovo (state=3)
    snapshots = []
    for t_obj in active_objs:
        try:
            orig_sref = get_sref_string(getattr(t_obj, "service_ref", None))
            orig_name = str(getattr(t_obj, "name", "") or "Bez názvu")
            orig_desc = str(getattr(t_obj, "description", "") or "")
            orig_eit = int(getattr(t_obj, "eit", 0) or 0)
            orig_begin = int(getattr(t_obj, "begin", 0) or 0)
            orig_end = int(getattr(t_obj, "end", 0) or 0)
            orig_dir = str(getattr(t_obj, "dirname", "") or "")
            orig_tags = _tags_to_list(getattr(t_obj, "tags", None))
            orig_after = int(getattr(t_obj, "afterEvent", 3) or 3)
            trunc_state = _extract_trunc_state_from_tags(orig_tags)
            stop_end = max(orig_begin + 1, now_ts - 1)

            if hasattr(t_obj, "afterEvent"):
                t_obj.afterEvent = 0
            t_obj.disabled = False
            t_obj.end = stop_end
            rec_timer.timeChanged(t_obj)
            clear_truncated_instant_rec(None, orig_end)

            snapshots.append(
                {
                    "sref": orig_sref,
                    "name": orig_name,
                    "desc": orig_desc,
                    "eit": orig_eit,
                    "begin": orig_begin,
                    "end": orig_end,
                    "stop_end": stop_end,
                    "dirname": orig_dir,
                    "tags": orig_tags,
                    "afterEvent": orig_after,
                    "trunc_state": trunc_state,
                }
            )
        except Exception:
            pass

    if not snapshots:
        _force_restart_gui_now()
        return

    try:
        if hasattr(rec_timer, "saveTimer"):
            rec_timer.saveTimer()
    except Exception:
        pass

    # 2. Po 1.2 s (az Enigma2 uzavre .ts a presune 1. cast do processed_timers/Hotovo)
    #    pridame pokracovaci casovace do timer_list, ulozime timers.xml a restartujeme GUI
    def _finish_split_and_restart():
        global _UPDATE_SPLIT_RESTART_TIMER
        if _UPDATE_SPLIT_RESTART_TIMER is not None:
            try:
                _UPDATE_SPLIT_RESTART_TIMER.stop()
            except Exception:
                pass
            _UPDATE_SPLIT_RESTART_TIMER = None
        try:
            from RecordTimer import AFTEREVENT, RecordTimerEntry
            from ServiceReference import ServiceReference

            now_after = int(time.time())
            for snap in snapshots:
                if not snap.get("sref"):
                    continue
                new_b, new_e, _is_inf = _compute_update_continuation_range(
                    snap["begin"],
                    snap["end"],
                    snap["stop_end"],
                    now_after,
                    trunc_state=snap.get("trunc_state"),
                )
                if new_b <= 0 or new_e <= new_b:
                    continue
                after_ev = snap.get("afterEvent", getattr(AFTEREVENT, "AUTO", 3))
                new_entry = RecordTimerEntry(
                    ServiceReference(snap["sref"]),
                    new_b,
                    new_e,
                    snap["name"],
                    snap["desc"],
                    snap["eit"],
                    disabled=False,
                    justplay=False,
                    afterEvent=after_ev,
                    dirname=snap["dirname"] if snap["dirname"] else None,
                    tags=list(snap["tags"]),
                )
                conflicts = rec_timer.record(new_entry)
                if conflicts is not None:
                    # Nouzove pridani do timer_list, aby pokracovani po restartu nikdy nezaniklo
                    try:
                        rec_timer.timer_list.append(new_entry)
                    except Exception:
                        pass
                if snap.get("trunc_state") in ("INFINITE", "NORMAL"):
                    mark_truncated_instant_rec(
                        None,
                        new_e,
                        is_infinite=(snap.get("trunc_state") == "INFINITE"),
                    )
            if hasattr(rec_timer, "saveTimer"):
                rec_timer.saveTimer()
        except Exception:
            pass
        _force_restart_gui_now()

    try:
        tm = eTimer()
        tm.callback.append(_finish_split_and_restart)
        tm.start(1200, True)
        _UPDATE_SPLIT_RESTART_TIMER = tm
    except Exception:
        _finish_split_and_restart()


def _force_restart_gui_now():
    # Ulozeni timers.xml pred tvrdym restartem GUI, aby bezici nahravani po startu pokracovalo
    try:
        nav = getattr(NavigationInstance, "instance", None)
        rec_timer = getattr(nav, "RecordTimer", None) if nav is not None else None
        if rec_timer is not None and hasattr(rec_timer, "saveTimer"):
            rec_timer.saveTimer()
    except Exception:
        pass
    try:
        from enigma import quitMainloop
        quitMainloop(3)
        return
    except Exception:
        pass
    try:
        subprocess.Popen(["sh", "-c", "sleep 1; killall enigma2"])
    except Exception:
        pass


def _trigger_remote_box_update(box, remote_ts, force_restart=True, timeout=20.0):
    url = "http://%s:%d/rt499_update" % (box["ip"], HDD_DIRS_SYNC_PORT)
    body = json.dumps(
        {
            "remote_ts": int(remote_ts or 0),
            "force_restart": bool(force_restart),
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read(16384)
    data = json.loads(raw.decode("utf-8", errors="ignore"))
    if isinstance(data, dict) and data.get("ok"):
        return True, ""
    return False, str((data or {}).get("err") or "Unknown error")


def _download_and_install_update(session, remote_ts, update_all=False, force_restart=False):
    state = {"done": False, "ok": False, "err": ""}

    def _on_dl_closed(_res=None):
        if state["ok"]:
            if force_restart:
                _prepare_and_restart_gui_for_update()
            else:
                try:
                    from Screens.Standby import TryQuitMainloop
                    session.open(TryQuitMainloop, 3)
                except Exception:
                    _prepare_and_restart_gui_for_update()
        else:
            session.open(MessageBox, "Fehler beim Herunterladen des Updates:\n%s" % state["err"], MessageBox.TYPE_ERROR, timeout=7)

    wait_dlg = None
    try:
        wait_dlg = session.openWithCallback(
            _on_dl_closed,
            MessageBox,
            "Aktualisiere alle Boxen von GitHub..." if update_all else "Lade Update von GitHub herunter...",
            MessageBox.TYPE_INFO,
            enable_input=False,
        )
    except Exception:
        wait_dlg = None

    def _dl_worker():
        try:
            # 1. Pokud aktualizujeme vsechny boxy, spustime update nejprve na partnerskych boxech
            if update_all:
                remote_boxes = get_active_boxes()
                if remote_boxes:
                    rem_threads = []
                    for rb in remote_boxes:
                        def _upd_one(b_arg):
                            try:
                                _trigger_remote_box_update(
                                    b_arg,
                                    remote_ts,
                                    force_restart=True,
                                    timeout=20.0,
                                )
                            except Exception:
                                pass
                        th = threading.Thread(target=_upd_one, args=(rb,), daemon=True)
                        th.start()
                        rem_threads.append(th)
                    for th in rem_threads:
                        th.join(timeout=22.0)

            # 2. Aktualizace lokalniho boxu
            _apply_local_github_update(remote_ts=remote_ts)
            state["ok"] = True
        except Exception as e:
            state["ok"] = False
            state["err"] = str(e)
        finally:
            state["done"] = True

    poll_timer = eTimer()
    _ACTIVE_POLL_TIMERS.append(poll_timer)

    def _check_dl():
        if not state["done"]:
            return
        try:
            poll_timer.stop()
        except Exception:
            pass
        try:
            _ACTIVE_POLL_TIMERS.remove(poll_timer)
        except Exception:
            pass
        if wait_dlg is not None:
            try:
                wait_dlg.close()
                return
            except Exception:
                pass
        _on_dl_closed()

    poll_timer.callback.append(_check_dl)
    poll_timer.start(150, False)
    threading.Thread(target=_dl_worker, daemon=True).start()


def _find_recording_box_names(session, include_remote=True):
    rec_names = []
    try:
        if get_local_recording_info(session)[0] != 0:
            rec_names.append("Diese Box")
    except Exception:
        pass
    if include_remote:
        for b in get_active_boxes():
            try:
                if get_remote_recording_info(b)[0] != 0:
                    b_name = str(b.get("name") or b.get("ip") or "").strip()
                    if b_name and b_name not in rec_names:
                        rec_names.append(b_name)
            except Exception:
                pass
    return rec_names


def _parse_version_tuple(ver_str):
    parts = []
    for p in str(ver_str or "").strip().split("."):
        digits = "".join(ch for ch in p if ch.isdigit())
        if digits:
            parts.append(int(digits))
        else:
            parts.append(0)
    return tuple(parts)


def _check_remote_box_needs_update(box, remote_ts, local_ver_str, timeout=2.5):
    # Overeni verze a casu souboru plugin.py na partnerskem boxu pres LAN port 49980
    url = "http://%s:%d/rt499_version" % (box["ip"], HDD_DIRS_SYNC_PORT)
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(4096)
        data = json.loads(raw.decode("utf-8", errors="ignore"))
        if not isinstance(data, dict):
            return False
        b_mtime = int(data.get("mtime") or 0)
        b_ver = str(data.get("version") or "").strip()
        if remote_ts and b_mtime > 0 and int(remote_ts) > (b_mtime + 30):
            return True
        if b_ver and local_ver_str:
            if _parse_version_tuple(b_ver) < _parse_version_tuple(local_ver_str):
                return True
        return False
    except urllib.error.HTTPError as e:
        # 404 na portu 49980 znamena starsi verzi pluginu bez endpointu /rt499_version
        if getattr(e, "code", 0) == 404:
            return True
        return False
    except Exception:
        return False


def _update_remote_boxes_only(session, remote_ts, target_boxes):
    state = {"done": False, "ok_names": [], "err_list": []}

    def _on_rem_dl_closed(_res=None):
        if state["ok_names"] and not state["err_list"]:
            session.open(
                MessageBox,
                "Update gesendet an: %s" % ", ".join(state["ok_names"]),
                MessageBox.TYPE_INFO,
                timeout=4,
            )
        elif state["ok_names"] and state["err_list"]:
            session.open(
                MessageBox,
                ("Update gesendet an: %s" % ", ".join(state["ok_names"]))
                + "\n\n"
                + ("Update der entfernten Boxen fehlgeschlagen:\n%s" % "\n".join(state["err_list"])),
                MessageBox.TYPE_INFO,
                timeout=7,
            )
        else:
            session.open(
                MessageBox,
                "Update der entfernten Boxen fehlgeschlagen:\n%s" % ("\n".join(state["err_list"]) or "Unbekannter Fehler"),
                MessageBox.TYPE_ERROR,
                timeout=7,
            )

    wait_dlg = None
    try:
        wait_dlg = session.openWithCallback(
            _on_rem_dl_closed,
            MessageBox,
            "Aktualisiere entfernte Boxen von GitHub...",
            MessageBox.TYPE_INFO,
            enable_input=False,
        )
    except Exception:
        wait_dlg = None

    def _rem_worker():
        res_lock = threading.Lock()
        threads = []
        for rb in target_boxes:
            def _upd_one(b_arg):
                bname = str(b_arg.get("name") or b_arg.get("ip") or "")
                try:
                    ok, err = _trigger_remote_box_update(
                        b_arg,
                        remote_ts,
                        force_restart=True,
                        timeout=20.0,
                    )
                    with res_lock:
                        if ok:
                            state["ok_names"].append(bname)
                        else:
                            state["err_list"].append("%s: %s" % (bname, err))
                except Exception as e:
                    with res_lock:
                        state["err_list"].append("%s: %s" % (bname, str(e)))

            th = threading.Thread(target=_upd_one, args=(rb,), daemon=True)
            th.start()
            threads.append(th)
        for th in threads:
            th.join(timeout=22.0)
        state["done"] = True

    poll_timer = eTimer()
    _ACTIVE_POLL_TIMERS.append(poll_timer)

    def _check_rem_dl():
        if not state["done"]:
            return
        try:
            poll_timer.stop()
        except Exception:
            pass
        try:
            _ACTIVE_POLL_TIMERS.remove(poll_timer)
        except Exception:
            pass
        if wait_dlg is not None:
            try:
                wait_dlg.close()
                return
            except Exception:
                pass
        _on_rem_dl_closed()

    poll_timer.callback.append(_check_rem_dl)
    poll_timer.start(150, False)
    threading.Thread(target=_rem_worker, daemon=True).start()


def check_and_update_plugin(session):
    state = {"done": False, "ok": False, "has_update": False, "remote_ts": 0, "outdated_remote": [], "err": ""}

    def _open_update_choice():
        choices = [("Diese Box", "LOCAL")]
        if get_active_boxes():
            choices.append(("Alle Boxen", "ALL"))

        def _on_choice_selected(choice):
            if not choice:
                return
            mode = choice[1]
            if mode == "LOCAL":
                rec_local = _find_recording_box_names(session, include_remote=False)
                if rec_local:
                    def _on_confirm_local(answer):
                        if answer:
                            _download_and_install_update(
                                session, state["remote_ts"], update_all=False, force_restart=True
                            )
                        else:
                            _open_update_choice()

                    session.openWithCallback(
                        _on_confirm_local,
                        MessageBox,
                        "Diese Box nimmt auf, Aufnahme unterbrechen und diese Box aktualisieren???",
                        MessageBox.TYPE_YESNO,
                    )
                else:
                    _download_and_install_update(
                        session, state["remote_ts"], update_all=False, force_restart=False
                    )
                return

            if mode == "ALL":
                rec_all = _find_recording_box_names(session, include_remote=True)
                if rec_all:
                    def _on_confirm_all(answer):
                        if answer:
                            _download_and_install_update(
                                session, state["remote_ts"], update_all=True, force_restart=True
                            )
                        else:
                            _open_update_choice()

                    session.openWithCallback(
                        _on_confirm_all,
                        MessageBox,
                        "Box %s nimmt auf, Aufnahme unterbrechen und alle Boxen aktualisieren???" % ", ".join(rec_all),
                        MessageBox.TYPE_YESNO,
                    )
                else:
                    _download_and_install_update(
                        session, state["remote_ts"], update_all=True, force_restart=True
                    )

        session.openWithCallback(
            _on_choice_selected,
            ChoiceBox,
            title="Aktualisieren?",
            list=choices,
        )

    def _on_check_closed(_res=None):
        if not state["ok"]:
            session.open(
                MessageBox,
                "Fehler bei der Update-Prüfung:\n%s" % state["err"],
                MessageBox.TYPE_ERROR,
                timeout=6,
            )
            return
        if not state["has_update"]:
            outdated_rem = list(state.get("outdated_remote") or [])
            if outdated_rem:
                rem_names = ", ".join(
                    str(b.get("name") or b.get("ip") or "") for b in outdated_rem
                )

                def _ask_remote_update():
                    def _on_confirm_rem(answer):
                        if not answer:
                            return
                        rec_rem = []
                        for rb in outdated_rem:
                            try:
                                if get_remote_recording_info(rb)[0] != 0:
                                    bname = str(rb.get("name") or rb.get("ip") or "").strip()
                                    if bname and bname not in rec_rem:
                                        rec_rem.append(bname)
                            except Exception:
                                pass
                        if rec_rem:
                            def _on_confirm_rem_rec(ans_rec):
                                if ans_rec:
                                    _update_remote_boxes_only(
                                        session, state["remote_ts"], outdated_rem
                                    )
                                else:
                                    _ask_remote_update()

                            session.openWithCallback(
                                _on_confirm_rem_rec,
                                MessageBox,
                                "Box %s nimmt auf, Aufnahme unterbrechen und aktualisieren?" % ", ".join(rec_rem),
                                MessageBox.TYPE_YESNO,
                            )
                        else:
                            _update_remote_boxes_only(
                                session, state["remote_ts"], outdated_rem
                            )

                    session.openWithCallback(
                        _on_confirm_rem,
                        MessageBox,
                        "Box %s kann aktualisiert werden.\nAktualisieren?" % rem_names,
                        MessageBox.TYPE_YESNO,
                    )

                _ask_remote_update()
                return
            session.open(MessageBox, "Kein Update verfügbar.", MessageBox.TYPE_INFO, timeout=4)
            return
        _open_update_choice()

    wait_dlg = None
    try:
        wait_dlg = session.openWithCallback(
            _on_check_closed,
            MessageBox,
            "Prüfe auf Updates auf GitHub...",
            MessageBox.TYPE_INFO,
            enable_input=False,
        )
    except Exception:
        wait_dlg = None

    def _check_worker():
        try:
            remote_ts = _fetch_github_file_timestamp(timeout=8)
            local_path = _get_local_plugin_path()
            local_mtime = int(os.path.getmtime(local_path)) if os.path.exists(local_path) else 0
            state["remote_ts"] = remote_ts
            state["has_update"] = remote_ts > (local_mtime + 30)
            if not state["has_update"]:
                rem_boxes = get_active_boxes()
                if rem_boxes:
                    outdated = []
                    rem_lock = threading.Lock()
                    rem_threads = []
                    for rb in rem_boxes:
                        def _chk_one(b_arg):
                            if _check_remote_box_needs_update(
                                b_arg, remote_ts, PLUGIN_VERSION, timeout=2.5
                            ):
                                with rem_lock:
                                    outdated.append(b_arg)
                        th = threading.Thread(target=_chk_one, args=(rb,), daemon=True)
                        th.start()
                        rem_threads.append(th)
                    for th in rem_threads:
                        th.join(timeout=3.0)
                    # Zachovani puvodniho poradi boxu z nastaveni
                    outdated_ips = set((b.get("ip"), b.get("port")) for b in outdated)
                    state["outdated_remote"] = [
                        b for b in rem_boxes if (b.get("ip"), b.get("port")) in outdated_ips
                    ]
            state["ok"] = True
        except Exception as e:
            state["ok"] = False
            state["err"] = str(e)
        finally:
            state["done"] = True

    poll_timer = eTimer()
    _ACTIVE_POLL_TIMERS.append(poll_timer)

    def _check_done():
        if not state["done"]:
            return
        try:
            poll_timer.stop()
        except Exception:
            pass
        try:
            _ACTIVE_POLL_TIMERS.remove(poll_timer)
        except Exception:
            pass
        if wait_dlg is not None:
            try:
                wait_dlg.close()
                return
            except Exception:
                pass
        _on_check_closed()

    poll_timer.callback.append(_check_done)
    poll_timer.start(150, False)
    threading.Thread(target=_check_worker, daemon=True).start()



def uninstall_plugin(session):
    state = {"done": False, "ok": False, "err": ""}

    def _on_uninstall_closed(_res=None):
        if state["ok"]:
            try:
                from Screens.Standby import TryQuitMainloop
                session.open(TryQuitMainloop, 3)
                return
            except Exception:
                pass
            try:
                from enigma import quitMainloop
                quitMainloop(3)
                return
            except Exception as e:
                session.open(
                    MessageBox,
                    "Fehler beim Deinstallieren des Plugins:\n%s" % str(e),
                    MessageBox.TYPE_ERROR,
                    timeout=7,
                )
        else:
            session.open(
                MessageBox,
                "Fehler beim Deinstallieren des Plugins:\n%s" % state["err"],
                MessageBox.TYPE_ERROR,
                timeout=7,
            )

    wait_dlg = None
    try:
        wait_dlg = session.openWithCallback(
            _on_uninstall_closed,
            MessageBox,
            "Deinstalliere Plugin...",
            MessageBox.TYPE_INFO,
            enable_input=False,
        )
    except Exception:
        wait_dlg = None

    def _uninstall_worker():
        try:
            stop_cache_timer()
            stop_hdd_dir_services()
            stop_lan_sync_server()
            clear_timer_cache()
            uninstall_rec_stats_timer_hook()
            _stop_auto_epg_refresh_scheduler(stop_test=True)
            for fpath in (TRUNCATED_RECS_FILE, HDD_DIRS_CACHE_FILE, REC_STATS_CACHE_FILE, REC_RESUME_CACHE_FILE, AUTO_EPG_REFRESH_CFG_PATH, AUTO_EPG_REFRESH_LOG_PATH):
                try:
                    if os.path.exists(fpath):
                        os.remove(fpath)
                except Exception:
                    pass

            # 1. Odinstalace pres opkg (pokud byl balicek instalovan pres IPK)
            for pkg_name in (
                "enigma2-plugin-extensions-remotetimer499",
                "enigma2-plugin-extensions-remotetimerselect",
            ):
                try:
                    subprocess.run(
                        ["opkg", "remove", pkg_name],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=25,
                    )
                except Exception:
                    pass

            # 2. Prime odstraneni slozky pluginu (i pro rucni instalaci)
            target_dirs = [
                "/usr/lib/enigma2/python/Plugins/Extensions/RemoteTimer499",
                "/usr/lib/enigma2/python/Plugins/Extensions/RemoteTimerSelect",
            ]
            try:
                cur_file = os.path.abspath(__file__)
                cur_dir = os.path.dirname(cur_file)
                cur_base = os.path.basename(cur_dir)
                if (
                    "Plugins/Extensions" in cur_dir
                    and cur_base in ("RemoteTimer499", "RemoteTimerSelect")
                    and cur_dir not in target_dirs
                ):
                    target_dirs.append(cur_dir)
            except Exception:
                cur_file = ""

            for dpath in target_dirs:
                try:
                    if os.path.isdir(dpath):
                        shutil.rmtree(dpath, ignore_errors=True)
                except Exception:
                    pass

            if cur_file and os.path.exists(cur_file):
                try:
                    os.remove(cur_file)
                except Exception as e:
                    state["ok"] = False
                    state["err"] = str(e)
                    return

            if cur_file and os.path.exists(cur_file):
                state["ok"] = False
                state["err"] = "Plugin-Datei konnte nicht entfernt werden."
                return

            state["ok"] = True
        except Exception as e:
            state["ok"] = False
            state["err"] = str(e)
        finally:
            state["done"] = True

    poll_timer = eTimer()
    _ACTIVE_POLL_TIMERS.append(poll_timer)

    def _check_done():
        if not state["done"]:
            return
        try:
            poll_timer.stop()
        except Exception:
            pass
        try:
            _ACTIVE_POLL_TIMERS.remove(poll_timer)
        except Exception:
            pass
        if wait_dlg is not None:
            try:
                wait_dlg.close()
                return
            except Exception:
                pass
        _on_uninstall_closed()

    poll_timer.callback.append(_check_done)
    poll_timer.start(150, False)
    threading.Thread(target=_uninstall_worker, daemon=True).start()


def _inject_stream_auth(box, url):
    if not url or not box or not box.get("user"):
        return url
    try:
        parsed = urllib.parse.urlsplit(url)
        if "@" in parsed.netloc:
            return url
        u_enc = urllib.parse.quote(box["user"], safe="")
        p_enc = urllib.parse.quote(box.get("password", ""), safe="")
        new_netloc = "%s:%s@%s" % (u_enc, p_enc, parsed.netloc)
        return urllib.parse.urlunsplit(
            (parsed.scheme, new_netloc, parsed.path, parsed.query, parsed.fragment)
        )
    except Exception:
        return url


STREAM_BUFFER_BYTES = 1 * 1024 * 1024


def _build_stream_sref(stream_url, target_sref, is_file_stream=False):
    if stream_url and stream_url.startswith("/"):
        try:
            return eServiceReference(1, 0, stream_url)
        except Exception:
            return eServiceReference("1:0:0:0:0:0:0:0:0:0:" + stream_url)
    # HTTP/HTTPS streamy prehravame pres GStreamer (typ 4097) kvuli vyrovnavaci pameti proti skobrtani
    if is_file_stream or str(stream_url or "").startswith(("http://", "https://")):
        try:
            return eServiceReference(4097, 0, stream_url)
        except Exception:
            return eServiceReference(
                "4097:0:1:0:0:0:0:0:0:0:" + stream_url.replace(":", "%3a")
            )
    parts = str(target_sref or "").strip().split(":")
    if (
        len(parts) >= 10
        and parts[0] == "1"
        and not (len(parts) > 10 and parts[10].startswith("/"))
    ):
        prefix = ":".join(parts[:10])
        escaped_url = stream_url.replace(":", "%3a")
        return eServiceReference("%s:%s" % (prefix, escaped_url))
    try:
        return eServiceReference(4097, 0, stream_url)
    except Exception:
        return eServiceReference(
            "4097:0:1:0:0:0:0:0:0:0:" + stream_url.replace(":", "%3a")
        )


def _zap_remote_box_if_awake(box, sref, timeout=4):
    # Pokud je vzdaleny box zapnuty (neni ve Standby) a nenahrava, prepne jej pres /web/zap,
    # aby uvolnil tuner a preladil na cilovy transponder/frekvenci i na jednotunerovem boxu
    if not box or not sref:
        return False
    try:
        if get_remote_recording_info(box)[0] != 0:
            return False
    except Exception:
        pass
    try:
        url_ps = "http://%s:%d/web/powerstate" % (box["ip"], box["port"])
        req_ps = _build_request(box, url_ps)
        with urllib.request.urlopen(req_ps, timeout=2.5) as resp:
            ps_root = ET.fromstring(resp.read())
        if _xml_text(ps_root, "e2instandby", "").lower() == "true":
            return False
    except Exception:
        pass
    # 1. Preferovane prepnuti pres port 49980 (nejprve oblibene seznamy, az pak celkova databaze lamedb)
    try:
        url_rt_zap = "http://%s:%d/rt499_zap" % (box["ip"], HDD_DIRS_SYNC_PORT)
        body_z = json.dumps({"sref": str(sref).strip(), "force": False}).encode("utf-8")
        req_rt_zap = urllib.request.Request(
            url_rt_zap,
            data=body_z,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_rt_zap, timeout=min(4.0, float(timeout))) as resp:
            z_data = json.loads(resp.read(4096).decode("utf-8", errors="ignore"))
        if isinstance(z_data, dict):
            z_src = str(z_data.get("source") or "")
            if z_data.get("ok"):
                if z_src != "ALREADY":
                    time.sleep(0.45)
                return True
            if z_src in ("STANDBY", "RECORDING"):
                return False
    except Exception:
        pass
    # 2. Zaloha pres OpenWebif /web/zap pro starsi verze pluginu
    try:
        url_zap = "http://%s:%d/web/zap?%s" % (
            box["ip"],
            box["port"],
            urllib.parse.urlencode({"sRef": str(sref).strip()}),
        )
        req_zap = _build_request(box, url_zap)
        with urllib.request.urlopen(req_zap, timeout=timeout) as resp:
            resp.read()
        time.sleep(0.55)
        return True
    except Exception:
        return False


def _resolve_remote_stream_url(box, sref, timeout=5):
    m3u_url = "http://%s:%d/web/stream.m3u?%s" % (
        box["ip"],
        box["port"],
        urllib.parse.urlencode({"ref": sref}),
    )
    req = _build_request(box, m3u_url)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw_txt = resp.read().decode("utf-8", errors="ignore")
    stream_url = ""
    for line in raw_txt.splitlines():
        ln = line.strip()
        if ln.startswith("http://") or ln.startswith("https://"):
            stream_url = ln
            break
    if not stream_url:
        stream_url = "http://%s:8001/%s" % (box["ip"], sref)
    else:
        try:
            parsed = urllib.parse.urlsplit(stream_url)
            if parsed.hostname in ("127.0.0.1", "localhost"):
                port_part = (":%d" % parsed.port) if parsed.port else ""
                stream_url = urllib.parse.urlunsplit(
                    (
                        parsed.scheme,
                        "%s%s" % (box["ip"], port_part),
                        parsed.path,
                        parsed.query,
                        parsed.fragment,
                    )
                )
        except Exception:
            pass
    return _inject_stream_auth(box, stream_url)


def _is_timer_recording_now(timer_item):
    if not isinstance(timer_item, dict):
        return False
    if timer_item.get("justplay"):
        return False
    if timer_item.get("disabled") == "1":
        return False
    return str(timer_item.get("state") or "") == "2"


def _is_timer_finished_recording(timer_item):
    if not isinstance(timer_item, dict):
        return False
    if timer_item.get("justplay"):
        return False
    if timer_item.get("disabled") == "1":
        return False
    return str(timer_item.get("state") or "") == "3"


def _is_timer_not_yet_recorded(timer_item):
    return not _is_timer_finished_recording(timer_item) and not _is_timer_recording_now(timer_item)


def _resolve_local_recording_path(timer_item):
    found_path, _is_net, _srv_ip = _find_recording_on_local_fs(
        timer_item, physical_only=False
    )
    return found_path


def _parse_content_range_total(header_val):
    s = str(header_val or "").strip()
    if "/" in s:
        total_part = s.rsplit("/", 1)[1].strip()
        if total_part.isdigit():
            try:
                return int(total_part)
            except Exception:
                return 0
    return 0


def _remote_file_stat_safe(box, ts_path, timeout=2.5):
    # Bezpecna kontrola existence a velikosti souboru bez zablokovani OpenWebif:
    # nejprve HTTP HEAD (0 bajtu dat), jen pri 405/501 maly Range GET
    if not box or not ts_path or not ts_path.startswith("/"):
        return False, False, 0
    url = "http://%s:%d/file?%s" % (
        box["ip"],
        box["port"],
        urllib.parse.urlencode({"file": ts_path}),
    )
    try:
        req = _build_request(box, url)
        req.get_method = lambda: "HEAD"
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", 200)
            if status in (200, 206):
                clen = resp.headers.get("Content-Length")
                if clen is None:
                    return True, False, 0
                try:
                    sz = int(clen)
                    return sz > 0, False, max(0, sz)
                except Exception:
                    return True, False, 0
            return False, False, 0
    except urllib.error.HTTPError as e:
        if e.code in (403, 404):
            return False, False, 0
        if e.code not in (405, 501):
            return False, False, 0
    except urllib.error.URLError as e:
        if isinstance(getattr(e, "reason", None), socket.timeout) or "timed out" in str(e.reason).lower():
            return False, True, 0
        return False, False, 0
    except socket.timeout:
        return False, True, 0
    except Exception:
        return False, False, 0

    # Zaloha jen pokud OpenWebif nepodporuje HEAD (405/501)
    try:
        req = _build_request(box, url)
        req.add_header("Range", "bytes=0-15")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", 200)
            chunk = resp.read(16)
            sz = _parse_content_range_total(resp.headers.get("Content-Range"))
            if sz <= 0:
                clen = resp.headers.get("Content-Length")
                try:
                    sz = int(clen) if (clen and status == 200) else 0
                except Exception:
                    sz = 0
            return status in (200, 206) and len(chunk) > 0, False, max(0, sz)
    except urllib.error.URLError as e:
        if isinstance(getattr(e, "reason", None), socket.timeout) or "timed out" in str(e.reason).lower():
            return False, True, 0
        return False, False, 0
    except socket.timeout:
        return False, True, 0
    except Exception:
        return False, False, 0


def _remote_file_exists_safe(box, ts_path, timeout=2.5):
    exists, timed_out, _sz = _remote_file_stat_safe(box, ts_path, timeout=timeout)
    return exists, timed_out


def _query_remote_findrec(box, timer_item, timeout=2.5, allow_any=False):
    # Rychly dotaz mimo OpenWebif pres port 49980 (/rt499_findrec)
    if not box or not box.get("ip"):
        return False, "", False, "", 0, 0
    q_params = {
        "filename": str(timer_item.get("filename") or ""),
        "dirname": str(timer_item.get("dirname") or ""),
        "name": str(timer_item.get("name") or ""),
        "begin": str(int(timer_item.get("begin") or 0)),
        "end": str(int(timer_item.get("end") or 0)),
    }
    if allow_any:
        q_params["allow_any"] = "1"
    qs = urllib.parse.urlencode(q_params)
    url = "http://%s:%d/rt499_findrec?%s" % (box["ip"], HDD_DIRS_SYNC_PORT, qs)
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(32768)
        data = json.loads(raw.decode("utf-8", errors="ignore"))
        if isinstance(data, dict):
            found = bool(data.get("found"))
            path = str(data.get("path") or "") if found else ""
            try:
                f_dur = int(data.get("duration") or 0)
            except Exception:
                f_dur = 0
            try:
                f_size = int(data.get("size") or 0)
            except Exception:
                f_size = 0
            return (
                True,
                path,
                bool(data.get("is_network")),
                str(data.get("hdd_host_ip") or "").strip(),
                max(0, f_dur),
                max(0, f_size),
            )
    except urllib.error.HTTPError as e:
        # Starsi plugin (4.17-4.24) ma port 49980 s /rt499_dirs, kde zjisti local_is_network
        if e.code == 404:
            try:
                d_url = "http://%s:%d/rt499_dirs" % (box["ip"], HDD_DIRS_SYNC_PORT)
                with urllib.request.urlopen(d_url, timeout=1.5) as resp:
                    d_raw = resp.read(32768)
                d_data = json.loads(d_raw.decode("utf-8", errors="ignore"))
                if isinstance(d_data, dict):
                    return False, "", bool(d_data.get("local_is_network")), "", 0, 0
            except Exception:
                pass
        return False, "", False, "", 0, 0
    except Exception:
        return False, "", False, "", 0, 0
    return False, "", False, "", 0, 0


def _resolve_remote_via_openwebif_safe(box, timer_item, is_known_hdd_host=False, allow_movielist=False, timeout=2.5):
    ts_path, basename, dir_part, rel_sub = _extract_timer_rel_info(timer_item)
    ip_s = str(box.get("ip") or "").strip()

    box_roots = []
    with _HDD_DIRS_LOCK:
        rem_entry = HDD_DIRS_CACHE.get("remote", {}).get(ip_s)
        if isinstance(rem_entry, dict):
            box_roots.extend(rem_entry.get("roots", []))
    for loc in get_cached_remote_locations(box):
        nloc = _normalize_dir_path(loc)
        if nloc and nloc not in box_roots:
            box_roots.append(nloc)
    if "/media/hdd/movie/" not in box_roots:
        box_roots.append("/media/hdd/movie/")
    box_roots = _sanitize_dir_list(box_roots, max_items=10)

    if basename:
        cand_paths = []

        def _add_p(p):
            if p and p.startswith("/") and p not in cand_paths:
                cand_paths.append(p)

        for r in box_roots:
            if rel_sub:
                _add_p(r + rel_sub + basename)
            _add_p(r + basename)
        if ts_path:
            _add_p(ts_path)

        for cp in cand_paths:
            exists, timed_out, sz = _remote_file_stat_safe(box, cp, timeout=timeout)
            if exists:
                return cp, sz
            if timed_out:
                return "", 0

    # /web/movielist jen kdyz chybi nazev souboru a box ma fyzicky HDD (nikdy na sitovem boxu)
    if not allow_movielist or (basename and not is_known_hdd_host):
        return "", 0

    query_urls = []
    if rel_sub and box_roots:
        query_urls.append(
            "http://%s:%d/web/movielist?%s"
            % (box["ip"], box["port"], urllib.parse.urlencode({"dirname": box_roots[0] + rel_sub}))
        )
    elif dir_part and is_known_hdd_host:
        query_urls.append(
            "http://%s:%d/web/movielist?%s"
            % (box["ip"], box["port"], urllib.parse.urlencode({"dirname": dir_part}))
        )
    query_urls.append("http://%s:%d/web/movielist" % (box["ip"], box["port"]))

    target_name = str(timer_item.get("name") or "").strip().lower()
    target_begin = int(timer_item.get("begin") or 0)
    if not target_name:
        return "", 0

    for url in query_urls:
        try:
            req = _build_request(box, url)
            with urllib.request.urlopen(req, timeout=3.0) as resp:
                xml_data = resp.read()
            root = ET.fromstring(xml_data)
            for movie in root.findall("e2movie"):
                m_sref = _xml_text(movie, "e2servicereference")
                m_file = _xml_text(movie, "e2filename")
                m_title = _xml_text(movie, "e2title").lower()
                m_time_str = _xml_text(movie, "e2time", "0")
                m_size_str = _xml_text(movie, "e2filesize", "0")
                try:
                    m_time = int(float(m_time_str))
                except Exception:
                    m_time = 0
                try:
                    m_size = int(float(m_size_str))
                except Exception:
                    m_size = 0
                if m_title == target_name:
                    if target_begin == 0 or m_time == 0 or abs(m_time - target_begin) < 3600:
                        found_p = ""
                        if m_file and m_file.startswith("/"):
                            found_p = m_file if m_file.endswith(".ts") else (m_file + ".ts")
                        else:
                            parts = m_sref.split(":", 10)
                            if len(parts) > 10 and parts[10].startswith("/"):
                                found_p = parts[10]
                        if found_p:
                            return found_p, max(0, m_size)
        except Exception:
            break
    return "", 0


def _fallback_timer_duration_sec(timer_item):
    try:
        b_ts = int(timer_item.get("begin") or 0)
        e_ts = int(timer_item.get("end") or 0)
        if b_ts > 0 and e_ts > b_ts:
            return e_ts - b_ts
    except Exception:
        pass
    return 0


def _parallel_query_findrec_boxes(boxes, timer_item, timeout=2.0, allow_any=False, skip_offline=True):
    # Paralelne oslovi online boxy pres port 49980 (/rt499_findrec) a vrati ihned prvni nalezeny vysledek
    targets = []
    seen = set()
    for b in (boxes or []):
        if not b or not b.get("ip"):
            continue
        ip_s = str(b["ip"]).strip()
        if not ip_s or ip_s in seen:
            continue
        seen.add(ip_s)
        if skip_offline and _is_box_known_offline(b):
            continue
        targets.append(b)
    if not targets:
        return None, {}

    done_ev = threading.Event()
    res_lock = threading.Lock()
    winner = [None]
    meta_by_ip = {}
    remaining = [len(targets)]

    def _worker(cand_box):
        cand_ip = str(cand_box.get("ip") or "").strip()
        res = (False, "", False, "", 0, 0)
        try:
            res = _query_remote_findrec(cand_box, timer_item, timeout=timeout, allow_any=allow_any)
        except Exception:
            res = (False, "", False, "", 0, 0)
        with res_lock:
            meta_by_ip[cand_ip] = (cand_box, res)
            if res[1] and winner[0] is None:
                winner[0] = (cand_box, res)
                done_ev.set()
            remaining[0] -= 1
            if remaining[0] <= 0:
                done_ev.set()

    for tb in targets:
        try:
            threading.Thread(target=_worker, args=(tb,), daemon=True).start()
        except Exception:
            with res_lock:
                remaining[0] -= 1
                if remaining[0] <= 0:
                    done_ev.set()

    done_ev.wait(timeout=float(timeout) + 0.6)
    with res_lock:
        return winner[0], dict(meta_by_ip)


def _resolve_recording_source_full(timer_item, need_stats=False, skip_local=False):
    # 0. Rychla kontrola zname fyzicke polohy v REC_STATS_CACHE (nulove skenovani site)
    if not need_stats:
        cached_hip, cached_path = _get_cached_rec_location(timer_item)
        if cached_hip and cached_path:
            my_ip = _get_local_lan_ip_cached()
            if cached_hip == "LOCAL" or (my_ip and cached_hip == my_ip):
                if os.path.isfile(cached_path):
                    return "LOCAL", cached_path, None, 0, 0
            else:
                for b in get_active_boxes():
                    if str(b.get("ip") or "").strip() == cached_hip and not _is_box_known_offline(b):
                        return "REMOTE", cached_path, b, 0, 0

    local_net_srv = ""
    # 1. Lokalni soubor / pripojeny disk na tomto boxu (bez sitoveho deep_scan)
    if not skip_local:
        local_ts, _is_net, local_net_srv = _find_recording_on_local_fs(
            timer_item, physical_only=False, allow_deep_scan=(not need_stats)
        )
        if local_ts:
            dur_s, sz_b = (
                _get_local_recording_stats(local_ts, timer_item)
                if need_stats
                else (0, 0)
            )
            loc_hip = _determine_host_ip_for_local_path(local_ts)
            if loc_hip:
                _store_rec_stats_for_timer(
                    timer_item, dur_s, sz_b, resolved_ts_path=local_ts, push=True, host_ip=loc_hip
                )
            return "LOCAL", local_ts, None, dur_s, sz_b
    else:
        for r in _get_local_hdd_roots():
            is_net, srv_ip, _fs, _mp = _detect_mount_info(r)
            if is_net and srv_ip:
                local_net_srv = srv_ip
                break

    # 2. Pripravime seznam vzdalenych boxu (boxy s fyzickym HDD maji prednost, offline boxy se preskoci)
    active_boxes = get_active_boxes()
    ip_to_box = {}
    for b in active_boxes:
        ip_s = str(b.get("ip") or "").strip()
        if ip_s and ip_s not in ip_to_box:
            ip_to_box[ip_s] = b

    timer_box = timer_item.get("box") if not timer_item.get("is_local") else None
    if timer_box and timer_box.get("ip"):
        t_ip = str(timer_box.get("ip")).strip()
        if t_ip and t_ip not in ip_to_box:
            ip_to_box[t_ip] = timer_box

    with _HDD_DIRS_LOCK:
        hdd_host_ips = set(HDD_DIRS_CACHE.get("remote", {}).keys())

    ordered_boxes = []
    seen_ips = set()

    def _add_box(b):
        if not b or not b.get("ip"):
            return
        ip_s = str(b["ip"]).strip()
        if not ip_s or ip_s in seen_ips:
            return
        seen_ips.add(ip_s)
        ordered_boxes.append(b)

    if local_net_srv and local_net_srv in ip_to_box:
        _add_box(ip_to_box[local_net_srv])
    if timer_box and str(timer_box.get("ip") or "").strip() in hdd_host_ips:
        _add_box(timer_box)
    for b in active_boxes:
        if str(b.get("ip") or "").strip() in hdd_host_ips:
            _add_box(b)
    if timer_box:
        _add_box(timer_box)
    for b in active_boxes:
        _add_box(b)

    # 2a. Prvni paralelni kolo (/rt499_findrec, physical_only=True) - vraci se ihned po prvnim nalezu!
    winner, meta_map = _parallel_query_findrec_boxes(
        ordered_boxes, timer_item, timeout=2.0, allow_any=False, skip_offline=True
    )
    if winner is not None:
        cand_box, (_sup, found_path, _is_net, _h_ip, f_dur, f_size) = winner
        if need_stats:
            if f_size <= 0:
                _ex, _to, f_size = _remote_file_stat_safe(cand_box, found_path, timeout=2.0)
            if f_dur <= 0:
                f_dur = _fallback_timer_duration_sec(timer_item)
        _store_rec_stats_for_timer(
            timer_item,
            f_dur,
            f_size,
            resolved_ts_path=found_path,
            push=True,
            host_ip=str(cand_box.get("ip") or "").strip(),
        )
        return "REMOTE", found_path, cand_box, f_dur, f_size

    # Zjisteni dodatecneho hdd_host_ip z odpovedi diskless boxu a fallback boxu bez 49980
    diskless_ips = set()
    fallback_boxes = []
    supported_boxes = []
    extra_hdd_boxes = []
    for cand_ip, (cand_box, (supported, _fp, is_net, hdd_host_ip, _fd, _fsz)) in meta_map.items():
        if supported:
            supported_boxes.append(cand_box)
        if is_net:
            diskless_ips.add(cand_ip)
            if hdd_host_ip and hdd_host_ip not in meta_map:
                target_b = ip_to_box.get(hdd_host_ip) or {
                    "ip": hdd_host_ip,
                    "port": 80,
                    "user": "",
                    "password": "",
                    "name": hdd_host_ip,
                }
                hdd_host_ips.add(hdd_host_ip)
                extra_hdd_boxes.append(target_b)
        if not supported and not is_net:
            fallback_boxes.append(cand_box)

    if extra_hdd_boxes:
        winner_ex, _m_ex = _parallel_query_findrec_boxes(
            extra_hdd_boxes, timer_item, timeout=2.0, allow_any=False, skip_offline=False
        )
        if winner_ex is not None:
            cand_box, (_sup, found_path, _is_net, _h_ip, f_dur, f_size) = winner_ex
            if need_stats:
                if f_size <= 0:
                    _ex, _to, f_size = _remote_file_stat_safe(cand_box, found_path, timeout=2.0)
                if f_dur <= 0:
                    f_dur = _fallback_timer_duration_sec(timer_item)
            _store_rec_stats_for_timer(
                timer_item,
                f_dur,
                f_size,
                resolved_ts_path=found_path,
                push=True,
                host_ip=str(cand_box.get("ip") or "").strip(),
            )
            return "REMOTE", found_path, cand_box, f_dur, f_size

    # 2b. Druhe paralelni kolo (/rt499_findrec s allow_any=1) jen pro boxy, ktere odpovedely na 49980
    retry_any_boxes = []
    seen_any = set()
    for cand_b in ([timer_box] if timer_box else []) + supported_boxes:
        if not cand_b or not cand_b.get("ip"):
            continue
        cip = str(cand_b["ip"]).strip()
        if not cip or cip in seen_any:
            continue
        if _is_box_known_offline(cand_b):
            continue
        if cip in meta_map and not meta_map[cip][1][0]:
            continue
        seen_any.add(cip)
        retry_any_boxes.append(cand_b)

    if retry_any_boxes:
        winner2, _m2 = _parallel_query_findrec_boxes(
            retry_any_boxes, timer_item, timeout=2.5, allow_any=True, skip_offline=True
        )
        if winner2 is not None:
            cand_box, (_sup, found_path, _is_net2, _host2, f_dur, f_size) = winner2
            if need_stats:
                if f_size <= 0:
                    _ex, _to, f_size = _remote_file_stat_safe(cand_box, found_path, timeout=2.0)
                if f_dur <= 0:
                    f_dur = _fallback_timer_duration_sec(timer_item)
            _store_rec_stats_for_timer(
                timer_item,
                f_dur,
                f_size,
                resolved_ts_path=found_path,
                push=True,
                host_ip=str(cand_box.get("ip") or "").strip(),
            )
            return "REMOTE", found_path, cand_box, f_dur, f_size

    # 3. Bezpecna zaloha pres OpenWebif pro boxy bez portu 49980 (nikdy na sitovych boxech bez HDD)
    if fallback_boxes:
        ordered_fb = [
            b for b in fallback_boxes if str(b.get("ip") or "").strip() in hdd_host_ips
        ] + [
            b for b in fallback_boxes if str(b.get("ip") or "").strip() not in hdd_host_ips
        ]
        for cand_box in ordered_fb:
            cand_ip = str(cand_box.get("ip") or "").strip()
            if cand_ip in diskless_ips or _is_box_known_offline(cand_box):
                continue
            is_known_hdd = cand_ip in hdd_host_ips
            allow_ml = is_known_hdd or (len(hdd_host_ips) == 0 and cand_box is timer_box)
            found_path, f_size = _resolve_remote_via_openwebif_safe(
                cand_box,
                timer_item,
                is_known_hdd_host=is_known_hdd,
                allow_movielist=allow_ml,
                timeout=2.5,
            )
            if found_path:
                f_dur = _fallback_timer_duration_sec(timer_item) if need_stats else 0
                return "REMOTE", found_path, cand_box, f_dur, f_size

    return "NONE", "", None, 0, 0


def _resolve_playback_source(timer_item):
    mode, ts_path, play_box, _dur, _sz = _resolve_recording_source_full(
        timer_item, need_stats=False
    )
    return mode, ts_path, play_box


def _resolve_recording_meta_text(timer_item):
    cached = _get_cached_rec_stats_text(timer_item)
    if cached:
        return cached
    mode, ts_path, play_box, dur_s, sz_b = _resolve_recording_source_full(
        timer_item, need_stats=True
    )
    if mode in ("LOCAL", "REMOTE") and ts_path:
        if dur_s > 0 or sz_b > 0:
            meta_hip = (
                str(play_box.get("ip") or "").strip()
                if (mode == "REMOTE" and isinstance(play_box, dict))
                else _determine_host_ip_for_local_path(ts_path)
            )
            _store_rec_stats_for_timer(
                timer_item, dur_s, sz_b, resolved_ts_path=ts_path, push=True, host_ip=meta_hip
            )
        return _format_recording_duration_size(dur_s, sz_b)
    return ""


def start_timer_recording_playback(session, timer_item, on_finished=None):
    def _finish(_res=None):
        if callable(on_finished):
            on_finished()

    if _is_timer_recording_now(timer_item):
        session.openWithCallback(
            _finish,
            MessageBox,
            "Hier können nur abgeschlossene Aufnahmen abgespielt werden!",
            MessageBox.TYPE_INFO,
            timeout=4,
        )
        return

    if not _is_timer_finished_recording(timer_item):
        session.openWithCallback(
            _finish,
            MessageBox,
            "Aufnahme existiert noch nicht!",
            MessageBox.TYPE_INFO,
            timeout=4,
        )
        return

    tag = timer_item.get("tag", "")
    detail = _format_station_event(timer_item.get("sname", ""), timer_item.get("name", ""))
    play_title = (
        "PLAY [%s]: %s" % (tag, detail)
        if detail
        else ("PLAY [%s]" % tag if tag else "PLAY")
    )

    def _launch_player_with_resume(play_url, play_sref, ts_path=""):
        pos_s, dur_s, is_done, _ratio = _get_rec_resume_info(
            timer_item, resolved_ts_path=ts_path
        )
        can_resume = (
            (not is_done)
            and pos_s >= 5
            and (dur_s <= 0 or pos_s < (dur_s - 15))
        )

        def _open_player(start_sec):
            if RT499NativeMoviePlayer is not None:
                try:
                    play_ref = _build_stream_sref(
                        play_url,
                        play_sref,
                        is_file_stream=True,
                    )
                    try:
                        play_ref.setName(play_title)
                    except Exception:
                        pass
                    session.openWithCallback(
                        _finish,
                        RT499NativeMoviePlayer,
                        play_ref,
                        resume_sec=int(start_sec or 0),
                        resume_timer_item=timer_item,
                        resume_ts_path=ts_path,
                    )
                    return
                except Exception:
                    pass
            session.openWithCallback(
                _finish,
                RemoteStreamPlayerScreen,
                play_url,
                play_sref,
                play_title,
                is_file_stream=True,
                is_recording=True,
                resume_sec=int(start_sec or 0),
                resume_timer_item=timer_item,
                resume_ts_path=ts_path,
            )

        if not can_resume:
            _open_player(0)
            return

        if dur_s > 0:
            time_info = "%s / %s" % (_format_resume_hms(pos_s), _format_resume_hms(dur_s))
        else:
            time_info = _format_resume_hms(pos_s)

        def _on_resume_answer(answer):
            if answer is None:
                _finish()
                return
            _open_player(pos_s if answer else 0)

        session.openWithCallback(
            _on_resume_answer,
            ResumePlaybackPromptScreen,
            time_info_txt=time_info,
            title_sub=str(timer_item.get("name") or ""),
        )

    # Rychla zkratka: pokud je to lokalni casovac a soubor je primo zde, pustime hned
    if timer_item.get("is_local"):
        quick_local = _resolve_local_recording_path(timer_item)
        if quick_local:
            _launch_player_with_resume(
                quick_local,
                "1:0:0:0:0:0:0:0:0:0:" + quick_local,
                ts_path=quick_local,
            )
            return

    box_label = timer_item.get("box_name") or (
        timer_item["box"]["name"] if timer_item.get("box") else tag
    )

    state = {
        "done": False,
        "ok": False,
        "url": "",
        "sref": "",
        "ts_path": "",
        "msg": "Achtung, die Aufnahme wurde von einem anderen Gerät als den Partner-Boxen gelöscht oder verschoben!",
        "is_error": False,
    }

    def _on_wait_closed(_res=None):
        if state["ok"] and state["url"]:
            _launch_player_with_resume(
                state["url"],
                state["sref"],
                ts_path=state.get("ts_path", ""),
            )
        else:
            mtype = MessageBox.TYPE_ERROR if state["is_error"] else MessageBox.TYPE_INFO
            session.openWithCallback(
                _finish,
                MessageBox,
                state["msg"],
                mtype,
                timeout=5 if state["is_error"] else 4,
            )

    wait_dlg = None
    try:
        wait_dlg = session.openWithCallback(
            _on_wait_closed,
            MessageBox,
            "Starte Wiedergabe...\n(%s)" % box_label,
            MessageBox.TYPE_INFO,
            enable_input=False,
        )
    except Exception:
        wait_dlg = None

    def _worker():
        try:
            mode, ts_path, play_box = _resolve_playback_source(timer_item)
            if mode == "LOCAL" and ts_path:
                state["url"] = ts_path
                state["sref"] = "1:0:0:0:0:0:0:0:0:0:" + ts_path
                state["ts_path"] = ts_path
                state["ok"] = True
                return
            if mode == "REMOTE" and ts_path and play_box:
                stream_url = ""
                # Univerzalni HTTP stream primo z pluginu (port 49980, funguje pro libovolny mount bez omezeni OpenWebif)
                rt_url = "http://%s:%d/rt499_stream?%s" % (
                    play_box["ip"],
                    HDD_DIRS_SYNC_PORT,
                    urllib.parse.urlencode({"file": ts_path}),
                )
                try:
                    h_req = urllib.request.Request(rt_url, method="HEAD")
                    with urllib.request.urlopen(h_req, timeout=2.0) as h_resp:
                        if getattr(h_resp, "status", 200) in (200, 206):
                            stream_url = rt_url
                except Exception:
                    stream_url = ""
                if not stream_url:
                    file_url = "http://%s:%d/file?%s" % (
                        play_box["ip"],
                        play_box["port"],
                        urllib.parse.urlencode({"file": ts_path}),
                    )
                    stream_url = _inject_stream_auth(play_box, file_url)
                state["url"] = stream_url
                state["sref"] = "1:0:0:0:0:0:0:0:0:0:" + ts_path
                state["ts_path"] = ts_path
                state["ok"] = True
                return
            state["ok"] = False
            state["is_error"] = False
            state["msg"] = "Achtung, die Aufnahme wurde von einem anderen Gerät als den Partner-Boxen gelöscht oder verschoben!"
        except Exception as e:
            state["ok"] = False
            state["is_error"] = True
            b_ip = timer_item["box"]["ip"] if timer_item.get("box") else ""
            state["msg"] = "Aufnahme von %s (%s) kann nicht abgespielt werden:\n%s" % (box_label, b_ip, str(e))
        finally:
            state["done"] = True

    poll_timer = eTimer()
    _ACTIVE_POLL_TIMERS.append(poll_timer)

    def _check_done():
        if not state["done"]:
            return
        try:
            poll_timer.stop()
        except Exception:
            pass
        try:
            _ACTIVE_POLL_TIMERS.remove(poll_timer)
        except Exception:
            pass
        if wait_dlg is not None:
            try:
                wait_dlg.close()
                return
            except Exception:
                pass
        _on_wait_closed()

    poll_timer.callback.append(_check_done)
    poll_timer.start(150, False)
    threading.Thread(target=_worker, daemon=True).start()


def _fetch_remote_active_bouquet(box, timeout=4.0):
    # 1. Primarne rychly LAN endpoint /rt499_bouquet na portu 49980 (presne aktivni seznam)
    url = "http://%s:%d/rt499_bouquet" % (box["ip"], HDD_DIRS_SYNC_PORT)
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(524288)
        data = json.loads(raw.decode("utf-8", errors="ignore"))
        if isinstance(data, dict) and data.get("items"):
            rem_items = list(data.get("items") or [])
            now_epg = int(time.time())
            for it in rem_items:
                if not isinstance(it, dict):
                    continue
                if not it.get("ename") or not int(it.get("ebegin") or 0) or not int(it.get("edur") or 0):
                    le_n, le_b, le_d = _lookup_local_epg_now(it.get("sref") or "", now_ts=now_epg)
                    if not it.get("ename") and le_n:
                        it["ename"] = le_n
                    if not int(it.get("ebegin") or 0) and le_b:
                        it["ebegin"] = le_b
                    if not int(it.get("edur") or 0) and le_d:
                        it["edur"] = le_d
            return (
                str(data.get("bouquet_name") or "").strip() or "Aktive Liste",
                str(data.get("current_sref") or "").strip(),
                rem_items,
            )
    except Exception:
        pass

    # 2. Zaloha pres OpenWebif /web/getcurrent + /web/getservices pro starsi verze pluginu
    cur_sref = ""
    try:
        url_cur = "http://%s:%d/web/getcurrent" % (box["ip"], box["port"])
        req_cur = _build_request(box, url_cur)
        with urllib.request.urlopen(req_cur, timeout=timeout) as resp:
            cur_root = ET.fromstring(resp.read())
        svc = cur_root.find("e2service")
        cur_sref = (
            _xml_text(svc, "e2servicereference", "")
            if svc is not None
            else _xml_text(cur_root, "e2servicereference", "")
        )
    except Exception:
        cur_sref = ""

    try:
        url_bqs = "http://%s:%d/web/getservices" % (box["ip"], box["port"])
        req_bqs = _build_request(box, url_bqs)
        with urllib.request.urlopen(req_bqs, timeout=timeout) as resp:
            bqs_root = ET.fromstring(resp.read())
        bqs = bqs_root.findall("e2service")
        if not bqs:
            return "Aktive Liste", cur_sref, []
        first_bq_ref = _xml_text(bqs[0], "e2servicereference", "")
        first_bq_name = _xml_text(bqs[0], "e2servicename", "") or "Aktive Liste"
        if not first_bq_ref:
            return first_bq_name, cur_sref, []

        url_svcs = "http://%s:%d/web/getservices?%s" % (
            box["ip"],
            box["port"],
            urllib.parse.urlencode({"sRef": first_bq_ref}),
        )
        req_svcs = _build_request(box, url_svcs)
        with urllib.request.urlopen(req_svcs, timeout=timeout) as resp:
            svcs_root = ET.fromstring(resp.read())
        items = []
        for sv in svcs_root.findall("e2service"):
            s_ref = _xml_text(sv, "e2servicereference", "").strip()
            s_name = _xml_text(sv, "e2servicename", "").strip()
            if not s_ref or s_ref.startswith("1:64:") or s_ref.startswith("1:7:"):
                continue
            le_n, le_b, le_d = _lookup_local_epg_now(s_ref)
            items.append(
                {
                    "sref": s_ref,
                    "name": s_name or s_ref,
                    "ename": le_n,
                    "ebegin": le_b,
                    "edur": le_d,
                }
            )
        return first_bq_name, cur_sref, items
    except Exception:
        return "Aktive Liste", cur_sref, []


class RemoteBouquetScreen(Screen):
    # Vyber stanice z prave aktivniho seznamu vzdaleneho boxu pro spusteni streamu
    def __init__(self, session, title, items, current_sref=""):
        Screen.__init__(self, session)
        self.setTitle("Kanalliste")
        self.channel_items = items or []
        self._init_idx = 0

        desktop_w = 1920
        desktop_h = 1080
        try:
            sz = getDesktop(0).size()
            desktop_w = sz.width()
            desktop_h = sz.height()
        except Exception:
            pass

        is_fhd = desktop_w >= 1920
        if is_fhd:
            win_w, win_h = 1440, 780
            pad_x = 25
            title_y, title_h, title_font = 16, 46, 32
            list_y, font_sz, item_h = 74, 32, 48
            rows_h = (630 // item_h) * item_h
            hint_y, hint_h, hint_font = win_h - 52, 36, 24
            col1_x, col1_w = 8, 355
            col2_x, col2_w = 373, 195
            col3_x, col3_w = 578, win_w - (2 * pad_x) - 586
        else:
            win_w, win_h = 980, 540
            pad_x = 15
            title_y, title_h, title_font = 10, 34, 22
            list_y, font_sz, item_h = 52, 22, 34
            rows_h = (430 // item_h) * item_h
            hint_y, hint_h, hint_font = win_h - 40, 28, 16
            col1_x, col1_w = 6, 245
            col2_x, col2_w = 257, 138
            col3_x, col3_w = 402, win_w - (2 * pad_x) - 408

        pos_x = max(0, (desktop_w - win_w) // 2)
        pos_y = max(0, (desktop_h - win_h) // 2)
        list_w = win_w - (2 * pad_x)

        self.skin = (
            '<screen name="RemoteBouquetScreen" position="%d,%d" size="%d,%d" title="Kanalliste">'
            '<widget source="title_text" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00ffcc33" valign="center" noWrap="1" />'
            '<widget name="list" position="%d,%d" size="%d,%d" font="Regular;%d" itemHeight="%d" scrollbarMode="showOnDemand" enableWrapAround="1" />'
            '<widget source="hint_text" render="Label" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00aaaaaa" valign="center" noWrap="1" />'
            "</screen>"
        ) % (
            pos_x,
            pos_y,
            win_w,
            win_h,
            pad_x,
            title_y,
            list_w,
            title_h,
            title_font,
            pad_x,
            list_y,
            list_w,
            rows_h,
            font_sz,
            item_h,
            pad_x,
            hint_y,
            list_w,
            hint_h,
            hint_font,
        )

        norm_cur = _normalize_sref(current_sref) if current_sref else ""
        flags = RT_HALIGN_LEFT | RT_VALIGN_CENTER
        mc_entries = []
        for idx, ch in enumerate(self.channel_items):
            is_cur = bool(norm_cur and _normalize_sref(ch.get("sref") or "") == norm_cur)
            if is_cur:
                self._init_idx = idx
                row_col = 0x00FFDD33
                row_col_sel = 0x00FFEE55
            else:
                row_col = None
                row_col_sel = None
            eb = int(ch.get("ebegin") or 0)
            ed = int(ch.get("edur") or 0)
            t_rng = _format_hhmm_range(eb, eb + ed) if (eb > 0 and ed > 0) else ""
            mc_entries.append(
                [
                    ch,
                    MultiContentEntryText(
                        pos=(col1_x, 0),
                        size=(col1_w, item_h),
                        font=0,
                        flags=flags,
                        text=str(ch.get("name") or ""),
                        color=row_col,
                        color_sel=row_col_sel,
                    ),
                    MultiContentEntryText(
                        pos=(col2_x, 0),
                        size=(col2_w, item_h),
                        font=0,
                        flags=flags,
                        text=t_rng,
                        color=row_col if is_cur else 0x0088CCFF,
                        color_sel=row_col_sel if is_cur else 0x00AADDFF,
                    ),
                    MultiContentEntryText(
                        pos=(col3_x, 0),
                        size=(col3_w, item_h),
                        font=0,
                        flags=flags,
                        text=str(ch.get("ename") or ""),
                        color=row_col if is_cur else 0x00CCCCCC,
                        color_sel=row_col_sel if is_cur else 0x00FFFFFF,
                    ),
                ]
            )

        self["title_text"] = StaticText(str(title or ""))
        self["hint_text"] = StaticText("OK = Stream starten  |  REC = Sofortaufnahme  |  LINKS/RECHTS = Seite  |  EXIT = zurück")
        self["list"] = MenuList(
            mc_entries,
            enableWrapAround=True,
            content=eListboxPythonMultiContent,
        )
        self["list"].l.setFont(0, gFont("Regular", font_sz))
        self["list"].l.setItemHeight(item_h)

        self["actions"] = ActionMap(
            [
                "OkCancelActions",
                "DirectionActions",
                "InfobarInstantRecord",
                "EPGSelectActions",
                "MediaPlayerActions",
            ],
            {
                "ok": self.keyOk,
                "cancel": self.keyCancel,
                "up": self.keyUp,
                "down": self.keyDown,
                "left": self.keyPageUp,
                "right": self.keyPageDown,
                "instantRecord": self.keyRecord,
                "timerAdd": self.keyRecord,
                "record": self.keyRecord,
            },
            -2,
        )
        self.onLayoutFinish.append(self._select_initial)

    def _select_initial(self):
        try:
            if self._init_idx > 0 and self._init_idx < len(self.channel_items):
                self["list"].moveToIndex(self._init_idx)
        except Exception:
            pass

    def keyUp(self):
        try:
            self["list"].up()
        except Exception:
            pass

    def keyDown(self):
        try:
            self["list"].down()
        except Exception:
            pass

    def keyPageUp(self):
        try:
            self["list"].pageUp()
        except Exception:
            pass

    def keyPageDown(self):
        try:
            self["list"].pageDown()
        except Exception:
            pass

    def keyOk(self):
        cur = self["list"].getCurrent()
        if cur and isinstance(cur[0], dict):
            self.close(cur[0])

    def keyRecord(self):
        cur = self["list"].getCurrent()
        if cur and isinstance(cur[0], dict):
            self.close(("REC", cur[0]))

    def keyCancel(self):
        self.close(None)


def _start_instant_rec_from_bouquet_channel(
    session,
    box,
    ch,
    on_rec_started=None,
    on_cancel=None,
):
    if not isinstance(ch, dict) or not ch.get("sref") or not box:
        if callable(on_cancel):
            on_cancel()
        return

    ch_sref = str(ch["sref"]).strip()
    ch_sname = str(ch.get("name") or "").strip()
    ch_ename = str(ch.get("ename") or "").strip()
    ch_eb = int(ch.get("ebegin") or 0)
    ch_ed = int(ch.get("edur") or 0)
    ch_desc = ""
    ch_eit = 0

    now_ts = int(time.time())
    le_n, le_b, le_d, le_desc, le_eit = _lookup_local_epg_full(ch_sref, now_ts=now_ts)
    if not ch_ename and le_n:
        ch_ename = le_n
    if (ch_eb <= 0 or ch_ed <= 0) and le_b > 0 and le_d > 0:
        ch_eb, ch_ed = le_b, le_d
    if le_desc:
        ch_desc = le_desc
    if le_eit:
        ch_eit = le_eit

    raw_begin = ch_eb if (ch_eb > 0 and ch_eb <= now_ts) else now_ts
    raw_end = (ch_eb + ch_ed) if (ch_eb > 0 and ch_ed > 0) else 0
    if raw_end <= (now_ts + 60):
        raw_end = now_ts + 3600

    timer_data = {
        "sref": ch_sref,
        "sname": ch_sname,
        "raw_begin": int(raw_begin),
        "raw_end": int(raw_end),
        "name": ch_ename or ch_sname or "Ohne Titel",
        "desc": ch_desc,
        "eit": int(ch_eit or 0),
    }

    # Prepneme vzdaleny box (pokud je zapnuty a nenahrava) na zvolenou stanici na pozadi
    def _zap_worker():
        try:
            _zap_remote_box_if_awake(box, ch_sref, timeout=4)
        except Exception:
            pass

    try:
        threading.Thread(target=_zap_worker, daemon=True).start()
    except Exception:
        pass

    saved_before, saved_after, saved_dir = get_box_saved_prefs(box)

    def _on_margins_confirmed(margins):
        if margins is None:
            if callable(on_cancel):
                on_cancel()
            return
        if isinstance(margins, tuple) and len(margins) == 2 and margins[0] == "ZAP_ONLY":
            send_timer_http(
                session,
                box,
                timer_data,
                0,
                0,
                justplay=True,
            )
            if callable(on_cancel):
                on_cancel()
            return

        m_before, m_after, is_infinite, selected_dirname = margins
        # U okamziteho nahravani neprepisujeme ulozeny posun pred poradem pro EPG
        save_box_prefs(box, saved_before, m_after, selected_dirname)

        cur_now = int(time.time())
        t_data = dict(timer_data)
        if int(t_data["raw_begin"]) > cur_now:
            t_data["raw_begin"] = cur_now
        if int(t_data["raw_end"]) <= (cur_now + 60):
            t_data["raw_end"] = cur_now + 3600

        rec_start = cur_now
        if is_infinite:
            rec_end = rec_start + 86400
        else:
            rec_end = int(t_data["raw_end"]) + (int(m_after) * 60)

        def _dispatch_send(override_ts=None):
            final_inf = False if override_ts else bool(is_infinite)
            final_end = int(override_ts) if override_ts else int(rec_end)

            def _after_send(ok):
                if ok and callable(on_rec_started):
                    rec_spec = {
                        "mode": "REC",
                        "raw_sref": ch_sref,
                        "sname": ch_sname,
                        "ename": t_data["name"],
                        "ebegin": int(t_data["raw_begin"] or 0),
                        "eend": int(final_end),
                    }
                    on_rec_started(rec_spec)
                elif (not ok) and callable(on_cancel):
                    on_cancel()

            send_timer_http(
                session,
                box,
                t_data,
                0,
                m_after,
                infinite=final_inf,
                selected_dirname=selected_dirname,
                override_end_ts=override_ts,
                is_truncated_instant=bool(override_ts is not None),
                was_infinite=bool(is_infinite),
                on_result_callback=_after_send,
            )

        conflict_t = find_conflict_future_timer_for_box(
            session, box, rec_start, rec_end, target_sref=t_data["sref"]
        )
        if conflict_t is not None:
            cut_end = int(conflict_t["begin"]) - 60

            def _on_warn_answer(proceed):
                if not proceed:
                    if callable(on_cancel):
                        on_cancel()
                    return
                ov_ts = cut_end if cut_end > (rec_start + 60) else None
                _dispatch_send(override_ts=ov_ts)

            session.openWithCallback(
                _on_warn_answer,
                ConflictWarningScreen,
                cut_end_ts=cut_end if cut_end > (rec_start + 60) else None,
            )
            return

        _dispatch_send(override_ts=None)

    session.openWithCallback(
        _on_margins_confirmed,
        RemoteTimerMarginScreen,
        box,
        timer_data,
        0,
        saved_after,
        existing_timer=None,
        default_dirname=saved_dir,
    )


def open_remote_stream_or_bouquet(session, box, spec=None):
    # Pokud vzdaleny box prave nahrava, seznam se nezobrazi - rovnou streamujeme nahravany kanal
    rec_info = get_remote_recording_info(box)
    is_rec_now = (
        (isinstance(spec, dict) and spec.get("mode") == "REC")
        or (rec_info[0] != 0)
    )
    if is_rec_now:
        if isinstance(spec, dict) and spec.get("mode") == "REC":
            rec_spec = dict(spec)
            if not rec_spec.get("ebegin") and rec_info[3]:
                rec_spec["ebegin"] = int(rec_info[3] or 0)
            if not rec_spec.get("eend") and rec_info[0] and rec_info[0] > 0:
                rec_spec["eend"] = int(rec_info[0] or 0)
        else:
            rec_spec = {
                "mode": "REC",
                "sname": rec_info[1],
                "ename": rec_info[2],
                "raw_sref": rec_info[4],
                "ebegin": int(rec_info[3] or 0),
                "eend": int(rec_info[0] or 0) if (rec_info[0] and rec_info[0] > 0) else 0,
            }

        def _after_rec_notice(_res=None):
            start_remote_box_stream(session, box, spec=rec_spec, guard_recording=False)

        session.openWithCallback(
            _after_rec_notice,
            DarkOverlayNoticeScreen,
            "Kanalliste wird nicht angezeigt - Box nimmt auf!\nStarte Stream des aufgenommenen Senders...",
            timeout=4,
            border_color="#00ffcc33",
            text_color="#00ffcc33",
        )
        return

    # Jinak nacteme aktivni seznam kanalu vzdaleneho boxu a nechame uzivatele vybrat
    state = {"done": False, "bname": "", "cur_sref": "", "items": []}

    def _on_bq_loaded(_res=None):
        if not state["items"]:
            session.open(
                MessageBox,
                "Kanalliste von Box %s konnte nicht geladen werden." % box["name"],
                MessageBox.TYPE_INFO,
                timeout=4,
            )
            return
        tag = box.get("tag", box["name"][:2].upper())
        title_txt = "Kanalliste [%s] - %s" % (tag, state["bname"] or "Aktive Liste")

        def _on_chan_picked(ch):
            if (
                isinstance(ch, tuple)
                and len(ch) == 2
                and ch[0] == "REC"
                and isinstance(ch[1], dict)
                and ch[1].get("sref")
            ):
                _start_instant_rec_from_bouquet_channel(
                    session,
                    box,
                    ch[1],
                    on_rec_started=lambda rec_spec: start_remote_box_stream(
                        session,
                        box,
                        spec=rec_spec,
                        guard_recording=False,
                    ),
                )
                return
            if not isinstance(ch, dict) or not ch.get("sref"):
                return
            eb = int(ch.get("ebegin") or 0)
            ed = int(ch.get("edur") or 0)
            ch_spec = {
                "mode": "CHAN",
                "raw_sref": str(ch["sref"]),
                "sname": str(ch.get("name") or ""),
                "ename": str(ch.get("ename") or ""),
                "ebegin": eb,
                "eend": (eb + ed) if (eb > 0 and ed > 0) else 0,
            }
            start_remote_box_stream(
                session,
                box,
                spec=ch_spec,
                guard_recording=True,
                bouquet_items=state["items"],
                bouquet_title=title_txt,
            )

        session.openWithCallback(
            _on_chan_picked,
            RemoteBouquetScreen,
            title_txt,
            state["items"],
            current_sref=state["cur_sref"],
        )

    wait_dlg = None
    try:
        wait_dlg = session.openWithCallback(
            _on_bq_loaded,
            MessageBox,
            "Lade Kanalliste...\n(%s)" % box["name"],
            MessageBox.TYPE_INFO,
            enable_input=False,
        )
    except Exception:
        wait_dlg = None

    def _worker():
        try:
            bname, cur_sref, items = _fetch_remote_active_bouquet(box, timeout=4.0)
            state["bname"] = bname
            state["cur_sref"] = cur_sref
            state["items"] = items
        except Exception:
            state["items"] = []
        finally:
            state["done"] = True

    poll_timer = eTimer()
    _ACTIVE_POLL_TIMERS.append(poll_timer)

    def _check_done():
        if not state["done"]:
            return
        try:
            poll_timer.stop()
        except Exception:
            pass
        try:
            _ACTIVE_POLL_TIMERS.remove(poll_timer)
        except Exception:
            pass
        if wait_dlg is not None:
            try:
                wait_dlg.close()
                return
            except Exception:
                pass
        _on_bq_loaded()

    poll_timer.callback.append(_check_done)
    poll_timer.start(150, False)
    threading.Thread(target=_worker, daemon=True).start()


def start_remote_box_stream(session, box, spec=None, guard_recording=False, bouquet_items=None, bouquet_title=""):
    state = {
        "done": False,
        "ok": False,
        "url": "",
        "sref": "",
        "title": "",
        "title_prefix": "",
        "epg_begin": 0,
        "epg_end": 0,
        "is_file": False,
        "is_remote_rec": False,
        "msg": "",
        "is_info": False,
    }

    def _on_wait_closed(_res=None):
        if state["ok"] and state["url"]:
            def _on_player_closed(res=None):
                if res == "REC_GUARD":
                    session.open(
                        MessageBox,
                        "Achtung! Die Box hat jetzt eine Aufnahme geplant!",
                        MessageBox.TYPE_WARNING,
                        timeout=6,
                    )

            session.openWithCallback(
                _on_player_closed,
                RemoteStreamPlayerScreen,
                state["url"],
                state["sref"],
                state["title"],
                is_file_stream=state["is_file"],
                stream_box=box,
                guard_recording=bool(guard_recording),
                epg_begin=state["epg_begin"],
                epg_end=state["epg_end"],
                title_prefix=state["title_prefix"],
                bouquet_items=bouquet_items,
                bouquet_title=bouquet_title,
                is_remote_rec=bool(state["is_remote_rec"]),
            )
        else:
            mtype = MessageBox.TYPE_INFO if state["is_info"] else MessageBox.TYPE_ERROR
            session.open(
                MessageBox,
                state["msg"] or ("Box %s spielt derzeit nichts ab." % box["name"]),
                mtype,
                timeout=5,
            )

    wait_dlg = None
    try:
        wait_dlg = session.openWithCallback(
            _on_wait_closed,
            MessageBox,
            "Starte Stream...\n(%s)" % box["name"],
            MessageBox.TYPE_INFO,
            enable_input=False,
        )
    except Exception:
        wait_dlg = None

    def _worker():
        try:
            tag = box.get("tag", box["name"][:2].upper())
            # 0. Pokud uzivatel vybral konkretni kanal ze seznamu vzdaleneho boxu
            if isinstance(spec, dict) and spec.get("mode") == "CHAN" and spec.get("raw_sref"):
                ch_sref = str(spec["raw_sref"]).strip()
                _zap_remote_box_if_awake(box, ch_sref, timeout=4)
                stream_url = _resolve_remote_stream_url(box, ch_sref, timeout=5)
                ch_sname = str(spec.get("sname") or "").strip()
                ch_ename = str(spec.get("ename") or "").strip()
                ch_eb = int(spec.get("ebegin") or 0)
                ch_ee = int(spec.get("eend") or 0)
                if not ch_ename or not ch_eb or not ch_ee:
                    le_n, le_b, le_d = _lookup_local_epg_now(ch_sref)
                    if not ch_ename and le_n:
                        ch_ename = le_n
                    if (not ch_eb or not ch_ee) and le_b > 0 and le_d > 0:
                        ch_eb, ch_ee = le_b, le_b + le_d
                detail = _format_station_event(ch_sname, ch_ename)
                state["url"] = stream_url
                state["sref"] = ch_sref
                state["title_prefix"] = ("STREAM [%s]: %s" % (tag, ch_sname)) if ch_sname else ("STREAM [%s]" % tag)
                state["epg_begin"] = ch_eb
                state["epg_end"] = ch_ee
                state["title"] = (
                    "STREAM [%s]: %s" % (tag, detail)
                    if detail
                    else "STREAM [%s]" % tag
                )
                state["is_file"] = False
                state["ok"] = True
                return

            # 1. Pokud vzdaleny box prave nahrava, streamujeme nahravany kanal
            if isinstance(spec, dict) and spec.get("mode") == "REC" and spec.get("raw_sref"):
                rec_sref = str(spec["raw_sref"]).strip()
                stream_url = _resolve_remote_stream_url(box, rec_sref, timeout=5)
                rec_sname = str(spec.get("sname") or "").strip()
                rec_ename = str(spec.get("ename") or "").strip()
                rec_eb = int(spec.get("ebegin") or 0)
                rec_ee = int(spec.get("eend") or 0)
                le_n, le_b, le_d = _lookup_local_epg_now(rec_sref)
                if not rec_ename and le_n:
                    rec_ename = le_n
                if le_b > 0 and le_d > 0:
                    rec_eb, rec_ee = le_b, le_b + le_d
                detail = _format_station_event(rec_sname, rec_ename)
                state["url"] = stream_url
                state["sref"] = rec_sref
                state["title_prefix"] = ("STREAM [%s]: %s" % (tag, rec_sname)) if rec_sname else ("STREAM [%s]" % tag)
                state["epg_begin"] = rec_eb
                state["epg_end"] = rec_ee
                state["title"] = (
                    "STREAM [%s]: %s" % (tag, detail)
                    if detail
                    else "STREAM [%s]" % tag
                )
                state["is_file"] = False
                state["is_remote_rec"] = True
                state["ok"] = True
                return

            # 2. Jinak zkontrolujeme powerstate a aktualne prehravany kanal
            url_ps = "http://%s:%d/web/powerstate" % (box["ip"], box["port"])
            req_ps = _build_request(box, url_ps)
            with urllib.request.urlopen(req_ps, timeout=4) as resp:
                ps_root = ET.fromstring(resp.read())
            if _xml_text(ps_root, "e2instandby", "").lower() == "true":
                state["ok"] = False
                state["is_info"] = True
                state["msg"] = "Box %s ist im Standby\n(spielt nichts ab und nimmt nicht auf)." % box["name"]
                return

            url_cur = "http://%s:%d/web/getcurrent" % (box["ip"], box["port"])
            req_cur = _build_request(box, url_cur)
            with urllib.request.urlopen(req_cur, timeout=4) as resp:
                cur_root = ET.fromstring(resp.read())
            svc = cur_root.find("e2service")
            cur_sref = (
                _xml_text(svc, "e2servicereference", "")
                if svc is not None
                else _xml_text(cur_root, "e2servicereference", "")
            )
            sname = (
                _xml_text(svc, "e2servicename", "")
                if svc is not None
                else _xml_text(cur_root, "e2servicename", "")
            )
            ev = None
            ev_list = cur_root.find("e2eventlist")
            if ev_list is not None:
                ev = ev_list.find("e2event")
            if ev is None:
                ev = cur_root.find("e2event")
            ename = _xml_text(ev, "e2eventname", "") if ev is not None else ""

            if not cur_sref or cur_sref.lower() in ("n/a", "none"):
                state["ok"] = False
                state["is_info"] = True
                state["msg"] = "Box %s spielt derzeit nichts ab." % box["name"]
                return

            # Kontrola, zda vzdaleny box zrovna neprehrava nahravku ze souboru
            parts = cur_sref.split(":", 10)
            if len(parts) > 10 and parts[10].startswith("/"):
                file_path = parts[10]
                file_url = "http://%s:%d/file?%s" % (
                    box["ip"],
                    box["port"],
                    urllib.parse.urlencode({"file": file_path}),
                )
                state["url"] = _inject_stream_auth(box, file_url)
                state["sref"] = cur_sref
                state["is_file"] = True
            else:
                state["url"] = _resolve_remote_stream_url(box, cur_sref, timeout=5)
                state["sref"] = cur_sref
                state["is_file"] = False

            detail = _format_station_event(sname, ename)
            state["title"] = (
                "STREAM [%s]: %s" % (tag, detail)
                if detail
                else "STREAM [%s]" % tag
            )
            state["ok"] = True
        except urllib.error.URLError as e:
            state["ok"] = False
            state["msg"] = "Stream von %s (%s) fehlgeschlagen:\n%s" % (box["name"], box["ip"], e.reason)
        except Exception as e:
            state["ok"] = False
            state["msg"] = "Stream von %s (%s) fehlgeschlagen:\n%s" % (box["name"], box["ip"], str(e))
        finally:
            state["done"] = True

    poll_timer = eTimer()
    _ACTIVE_POLL_TIMERS.append(poll_timer)

    def _check_done():
        if not state["done"]:
            return
        try:
            poll_timer.stop()
        except Exception:
            pass
        try:
            _ACTIVE_POLL_TIMERS.remove(poll_timer)
        except Exception:
            pass
        if wait_dlg is not None:
            try:
                wait_dlg.close()
                return
            except Exception:
                pass
        _on_wait_closed()

    poll_timer.callback.append(_check_done)
    poll_timer.start(150, False)
    threading.Thread(target=_worker, daemon=True).start()


def _pick_active_local_timer_obj(session, rec_spec=None):
    rec_timer = getattr(session.nav, "RecordTimer", None)
    if rec_timer is None:
        return None
    now_ts = int(time.time())
    actives = []
    for t in list(getattr(rec_timer, "timer_list", [])):
        if _is_local_timer_actually_recording(session, t):
            t_end = int(getattr(t, "end", 0) or 0)
            if t_end > now_ts:
                actives.append(t)
    if not actives:
        return None
    if isinstance(rec_spec, dict):
        want_begin = int(rec_spec.get("begin") or 0)
        want_name = str(rec_spec.get("ename") or "").strip().lower()
        for t in actives:
            tb = int(getattr(t, "begin", 0) or 0)
            tn = str(getattr(t, "name", "") or "").strip().lower()
            if want_begin > 0 and abs(tb - want_begin) <= 5 and (not want_name or tn == want_name):
                return t
        if want_name:
            for t in actives:
                if str(getattr(t, "name", "") or "").strip().lower() == want_name:
                    return t
    return actives[0]


def _pick_active_remote_timer(timers, rec_spec=None):
    now_ts = int(time.time())
    actives = [t for t in (timers or []) if _is_timer_recording_now(t) and int(t.get("end") or 0) > now_ts]
    if not actives:
        return None
    if isinstance(rec_spec, dict):
        want_begin = int(rec_spec.get("begin") or 0)
        want_name = str(rec_spec.get("ename") or "").strip().lower()
        for t in actives:
            tb = int(t.get("begin") or 0)
            tn = str(t.get("name") or "").strip().lower()
            if want_begin > 0 and abs(tb - want_begin) <= 5 and (not want_name or tn == want_name):
                return t
        if want_name:
            for t in actives:
                if str(t.get("name") or "").strip().lower() == want_name:
                    return t
    return actives[0]


def _compute_stop_go_new_range(orig_begin, orig_end, stop_end, now_ts):
    new_begin = max(int(now_ts), int(stop_end) + 1)
    is_inf = int(orig_begin) > 0 and (int(orig_end) - int(orig_begin)) >= 82800
    if is_inf:
        new_end = new_begin + 86400
    elif int(orig_end) > (new_begin + 60):
        new_end = int(orig_end)
    else:
        new_end = new_begin + 3600
    return new_begin, new_end, is_inf


def stop_and_go_recording(session, box, rec_spec=None, on_changed_callback=None):
    # Stop & Go!: bez varovani zastavi bezici zaznam (ulozi do Hotovo), znovu ho spusti a zobrazi cerveny ramecek
    def _show_red_notice(msg_txt, is_err=False):
        try:
            session.open(
                DarkOverlayNoticeScreen,
                msg_txt,
                timeout=5 if is_err else 4,
                border_color="#00ff5555",
                text_color="#00ff7777" if is_err else "#00ffffff",
            )
        except Exception:
            try:
                session.open(
                    MessageBox,
                    msg_txt,
                    MessageBox.TYPE_ERROR if is_err else MessageBox.TYPE_INFO,
                    timeout=5 if is_err else 4,
                )
            except Exception:
                pass

    if box is None:
        rec_timer = getattr(session.nav, "RecordTimer", None)
        if rec_timer is None:
            _show_red_notice("RecordTimer dieser Box konnte nicht abgerufen werden.", is_err=True)
            return
        t_obj = _pick_active_local_timer_obj(session, rec_spec=rec_spec)
        if t_obj is None:
            _show_red_notice("Auf der gewählten Box läuft keine aktive Aufnahme mehr.", is_err=True)
            return

        orig_sref = get_sref_string(getattr(t_obj, "service_ref", None))
        orig_name = str(getattr(t_obj, "name", "") or "Bez názvu")
        orig_desc = str(getattr(t_obj, "description", "") or "")
        orig_eit = int(getattr(t_obj, "eit", 0) or 0)
        orig_begin = int(getattr(t_obj, "begin", 0) or 0)
        orig_end = int(getattr(t_obj, "end", 0) or 0)
        orig_dir = str(getattr(t_obj, "dirname", "") or "")
        orig_tags = _tags_to_list(getattr(t_obj, "tags", None))
        trunc_state = _extract_trunc_state_from_tags(orig_tags)

        now_ts = int(time.time())
        stop_end = max(orig_begin + 1, now_ts - 1)
        try:
            if hasattr(t_obj, "afterEvent"):
                t_obj.afterEvent = 0
            t_obj.disabled = False
            t_obj.end = stop_end
            rec_timer.timeChanged(t_obj)
            clear_truncated_instant_rec(None, orig_end)
        except Exception as e:
            _show_red_notice("Stop & Go fehlgeschlagen:\n%s" % str(e), is_err=True)
            return

        # Kratka neblokujici pauza (1.2s), aby Enigma2 ciste uzavrela .ts a presunula zaznam do Hotovo
        restart_tm = eTimer()
        _ACTIVE_POLL_TIMERS.append(restart_tm)

        def _do_local_restart():
            try:
                restart_tm.stop()
            except Exception:
                pass
            try:
                _ACTIVE_POLL_TIMERS.remove(restart_tm)
            except Exception:
                pass
            try:
                from RecordTimer import AFTEREVENT, RecordTimerEntry
                from ServiceReference import ServiceReference

                new_begin, new_end, _is_inf = _compute_stop_go_new_range(
                    orig_begin, orig_end, stop_end, int(time.time())
                )
                after_ev = getattr(AFTEREVENT, "AUTO", 3)
                new_entry = RecordTimerEntry(
                    ServiceReference(orig_sref),
                    new_begin,
                    new_end,
                    orig_name,
                    orig_desc,
                    orig_eit,
                    disabled=False,
                    justplay=False,
                    afterEvent=after_ev,
                    dirname=orig_dir if orig_dir else None,
                    tags=list(orig_tags),
                )
                conflicts = rec_timer.record(new_entry)
                if conflicts is None:
                    if trunc_state in ("INFINITE", "NORMAL"):
                        mark_truncated_instant_rec(None, new_end, is_infinite=(trunc_state == "INFINITE"))
                    try:
                        if hasattr(rec_timer, "saveTimer"):
                            rec_timer.saveTimer()
                    except Exception:
                        pass
                    if callable(on_changed_callback):
                        try:
                            on_changed_callback()
                        except Exception:
                            pass
                    sync_timer_cache_async()
                    _show_red_notice("REC wurde unterbrochen und neu gestartet!\nAufnahme gespeichert.", is_err=False)
                else:
                    _show_red_notice(
                        "Stop & Go fehlgeschlagen:\n%s" % "Timer-Konflikt beim Neustart der Aufnahme.",
                        is_err=True,
                    )
            except Exception as e:
                _show_red_notice("Stop & Go fehlgeschlagen:\n%s" % str(e), is_err=True)

        restart_tm.callback.append(_do_local_restart)
        restart_tm.start(1200, True)
        return

    # Vzdaleny box: probehne na pozadi v daemon vlakne a po dokonceni ukaze cervenou hlasku
    sg_state = {"done": False, "ok": False, "err": ""}

    def _remote_stop_go_worker():
        try:
            rem_timers = fetch_remote_timers(box, timeout=5)
            active_t = _pick_active_remote_timer(rem_timers, rec_spec=rec_spec)
            if active_t is None:
                sg_state["err"] = "Auf der gewählten Box läuft keine aktive Aufnahme mehr."
                return

            orig_sref = str(active_t.get("sref") or "")
            orig_sname = str(active_t.get("sname") or "")
            orig_name = str(active_t.get("name") or "Bez názvu")
            orig_desc = str(active_t.get("desc") or "")
            orig_eit = int(active_t.get("eit") or 0)
            orig_begin = int(active_t.get("begin") or 0)
            orig_end = int(active_t.get("end") or 0)
            orig_dir = str(active_t.get("dirname") or "")
            orig_tags = str(active_t.get("tags") or "").strip()
            trunc_state = active_t.get("trunc_state") or _extract_trunc_state_from_tags(orig_tags)

            now_ts = int(time.time())
            stop_end = max(orig_begin + 1, now_ts - 1)
            ok_stop, stop_txt = _stop_remote_timer_raw(box, active_t)
            if not ok_stop:
                sg_state["err"] = stop_txt or "Stop failed"
                return
            clear_truncated_instant_rec(box, orig_end)

            # Pockame, az vzdalena Enigma2 ciste uzavre .ts soubor a presune casovac do Hotovo (state=3)
            time.sleep(1.3)
            for _chk in range(3):
                try:
                    chk_list = fetch_remote_timers(box, timeout=3)
                    still_rec = any(
                        _is_timer_recording_now(ct)
                        and abs(int(ct.get("begin") or 0) - orig_begin) <= 5
                        for ct in chk_list
                    )
                    if not still_rec:
                        break
                except Exception:
                    break
                time.sleep(0.5)

            new_begin, new_end, _is_inf = _compute_stop_go_new_range(
                orig_begin, orig_end, stop_end, int(time.time())
            )
            url_base = "http://%s:%d/web/timeradd?" % (box["ip"], box["port"])
            params = {
                "sRef": orig_sref,
                "begin": str(new_begin),
                "end": str(new_end),
                "name": orig_name,
                "description": orig_desc,
                "eit": str(orig_eit),
                "disabled": "0",
                "justplay": "0",
                "afterevent": "3",
            }
            if orig_tags:
                params["tags"] = orig_tags
            if orig_dir:
                params["dirname"] = orig_dir

            url = url_base + urllib.parse.urlencode(params)
            req = _build_request(box, url)
            with urllib.request.urlopen(req, timeout=15) as resp:
                xml_data = resp.read()
            root = ET.fromstring(xml_data)
            add_ok = _xml_text(root, "e2state").lower() == "true"
            add_txt = _xml_text(root, "e2statetext", "Error")
            if not add_ok:
                sg_state["err"] = add_txt
                return

            if trunc_state in ("INFINITE", "NORMAL"):
                mark_truncated_instant_rec(box, new_end, is_infinite=(trunc_state == "INFINITE"))

            # Okamzita aktualizace REMOTE_TIMER_CACHE pro tento box
            b_ip = box.get("ip")
            b_port = box.get("port")
            with _CACHE_LOCK:
                REMOTE_TIMER_CACHE[:] = [
                    x
                    for x in REMOTE_TIMER_CACHE
                    if not (
                        x.get("box")
                        and x["box"].get("ip") == b_ip
                        and x["box"].get("port") == b_port
                        and abs(int(x.get("begin") or 0) - orig_begin) <= 5
                        and str(x.get("name") or "") == orig_name
                    )
                ]
                REMOTE_TIMER_CACHE.append(
                    {
                        "box": box,
                        "tag": box.get("tag", box["name"][:2].upper()),
                        "state": "2",
                        "justplay": False,
                        "sref": _normalize_sref(orig_sref),
                        "raw_sref": orig_sref,
                        "sname": orig_sname,
                        "eit": orig_eit,
                        "begin": int(new_begin),
                        "end": int(new_end),
                        "name": orig_name,
                        "tags": orig_tags,
                        "trunc_state": trunc_state,
                    }
                )
            sync_timer_cache_async()
            sg_state["ok"] = True
        except Exception as e:
            sg_state["err"] = str(e)
        finally:
            sg_state["done"] = True

    poll_tm = eTimer()
    _ACTIVE_POLL_TIMERS.append(poll_tm)

    def _check_sg_done():
        if not sg_state["done"]:
            return
        try:
            poll_tm.stop()
        except Exception:
            pass
        try:
            _ACTIVE_POLL_TIMERS.remove(poll_tm)
        except Exception:
            pass
        if sg_state["ok"]:
            if callable(on_changed_callback):
                try:
                    on_changed_callback()
                except Exception:
                    pass
            _show_red_notice("REC wurde unterbrochen und neu gestartet!\nAufnahme gespeichert.", is_err=False)
        else:
            _show_red_notice(
                "Stop & Go fehlgeschlagen:\n%s" % (sg_state["err"] or "Error"),
                is_err=True,
            )

    poll_tm.callback.append(_check_sg_done)
    poll_tm.start(120, False)
    threading.Thread(target=_remote_stop_go_worker, daemon=True).start()


def on_box_selected(
    session,
    choice,
    timer_data,
    local_callback=None,
    on_changed_callback=None,
    existing_timers=None,
):
    if not choice:
        return

    action, payload = choice[1]
    ex_list = existing_timers or []

    if action == "SETUP":
        open_setup_screen(session)
        return

    if action == "UPDATE_PLUGIN":
        check_and_update_plugin(session)
        return

    if action == "STREAM_BOX":
        stream_box, stream_spec = payload
        open_remote_stream_or_bouquet(session, stream_box, spec=stream_spec)
        return

    if action == "DELETE":
        delete_timer_from_epg(session, payload, on_changed_callback=on_changed_callback)
        return

    if action == "ZAP_LOCAL":
        add_local_timer(
            session,
            timer_data,
            0,
            0,
            justplay=True,
            on_changed_callback=on_changed_callback,
        )
        return

    if action == "ZAP_BOX":
        send_timer_http(
            session,
            payload,
            timer_data,
            0,
            0,
            justplay=True,
            on_changed_callback=on_changed_callback,
        )
        return

    if action == "STOP_GO_LOCAL":
        stop_and_go_recording(
            session,
            None,
            rec_spec=payload,
            on_changed_callback=on_changed_callback,
        )
        return

    if action == "STOP_GO_BOX":
        target_b, r_spec = payload
        stop_and_go_recording(
            session,
            target_b,
            rec_spec=r_spec,
            on_changed_callback=on_changed_callback,
        )
        return

    if action == "LOCAL":
        local_existing = next((ex for ex in ex_list if ex.get("is_local")), None)
        saved_before, saved_after, saved_dir = get_box_saved_prefs(None)
        now_open_ts = int(time.time())
        is_instant_open = int(timer_data["raw_begin"]) <= now_open_ts < int(timer_data["raw_end"])
        init_before = 0 if is_instant_open else saved_before

        def on_local_margins_confirmed(margins):
            if margins is None:
                return
            if isinstance(margins, tuple) and len(margins) == 2 and margins[0] == "DELETE_EXISTING":
                delete_timer_from_epg(session, margins[1], on_changed_callback=on_changed_callback)
                return
            if isinstance(margins, tuple) and len(margins) == 2 and margins[0] == "ZAP_ONLY":
                add_local_timer(
                    session,
                    timer_data,
                    0,
                    0,
                    justplay=True,
                    on_changed_callback=on_changed_callback,
                )
                return
            m_before, m_after, is_infinite, selected_dirname = margins
            # U okamziteho nahravani neprepisujeme ulozeny posun pred poradem pro EPG
            save_before = saved_before if is_instant_open else m_before
            save_box_prefs(None, save_before, m_after, selected_dirname)

            now_ts = int(time.time())
            is_instant = int(timer_data["raw_begin"]) <= now_ts < int(timer_data["raw_end"])
            rec_start = int(timer_data["raw_begin"]) - (int(m_before) * 60)
            if rec_start < now_ts:
                rec_start = now_ts
            if is_infinite:
                rec_end = rec_start + 86400
            else:
                rec_end = int(timer_data["raw_end"]) + (int(m_after) * 60)

            conflict_t = find_conflict_future_timer_for_box(
                session, None, rec_start, rec_end, target_sref=timer_data["sref"]
            )
            if conflict_t is not None:
                cut_end = int(conflict_t["begin"]) - 60

                def on_warn_answer(proceed):
                    if not proceed:
                        return
                    override_ts = cut_end if cut_end > max(rec_start, now_ts) + 60 else None
                    add_local_timer(
                        session,
                        timer_data,
                        m_before,
                        m_after,
                        infinite=False if override_ts else is_infinite,
                        selected_dirname=selected_dirname,
                        on_changed_callback=on_changed_callback,
                        override_end_ts=override_ts,
                        is_truncated_instant=bool((is_instant or is_infinite) and override_ts is not None),
                        was_infinite=bool(is_infinite),
                    )

                session.openWithCallback(
                    on_warn_answer,
                    ConflictWarningScreen,
                    cut_end_ts=cut_end if cut_end > max(rec_start, now_ts) + 60 else None,
                )
                return

            add_local_timer(
                session,
                timer_data,
                m_before,
                m_after,
                infinite=is_infinite,
                selected_dirname=selected_dirname,
                on_changed_callback=on_changed_callback,
            )

        session.openWithCallback(
            on_local_margins_confirmed,
            RemoteTimerMarginScreen,
            None,
            timer_data,
            init_before,
            saved_after,
            existing_timer=local_existing,
            default_dirname=saved_dir,
        )
        return

    box = payload
    remote_existing = next(
        (
            ex
            for ex in ex_list
            if not ex.get("is_local")
            and ex.get("box")
            and ex["box"].get("ip") == box.get("ip")
            and ex["box"].get("port") == box.get("port")
        ),
        None,
    )
    saved_before, saved_after, saved_dir = get_box_saved_prefs(box)
    now_open_ts = int(time.time())
    is_instant_open = int(timer_data["raw_begin"]) <= now_open_ts < int(timer_data["raw_end"])
    init_before = 0 if is_instant_open else saved_before

    def on_margins_confirmed(margins):
        if margins is None:
            return
        if isinstance(margins, tuple) and len(margins) == 2 and margins[0] == "DELETE_EXISTING":
            delete_timer_from_epg(session, margins[1], on_changed_callback=on_changed_callback)
            return
        if isinstance(margins, tuple) and len(margins) == 2 and margins[0] == "ZAP_ONLY":
            send_timer_http(
                session,
                box,
                timer_data,
                0,
                0,
                justplay=True,
                on_changed_callback=on_changed_callback,
            )
            return
        m_before, m_after, is_infinite, selected_dirname = margins
        # U okamziteho nahravani neprepisujeme ulozeny posun pred poradem pro EPG
        save_before = saved_before if is_instant_open else m_before
        save_box_prefs(box, save_before, m_after, selected_dirname)

        now_ts = int(time.time())
        is_instant = int(timer_data["raw_begin"]) <= now_ts < int(timer_data["raw_end"])
        rec_start = int(timer_data["raw_begin"]) - (int(m_before) * 60)
        if rec_start < now_ts:
            rec_start = now_ts
        if is_infinite:
            rec_end = rec_start + 86400
        else:
            rec_end = int(timer_data["raw_end"]) + (int(m_after) * 60)

        conflict_t = find_conflict_future_timer_for_box(
            session, box, rec_start, rec_end, target_sref=timer_data["sref"]
        )
        if conflict_t is not None:
            cut_end = int(conflict_t["begin"]) - 60

            def on_warn_answer(proceed):
                if not proceed:
                    return
                override_ts = cut_end if cut_end > max(rec_start, now_ts) + 60 else None
                send_timer_http(
                    session,
                    box,
                    timer_data,
                    m_before,
                    m_after,
                    infinite=False if override_ts else is_infinite,
                    selected_dirname=selected_dirname,
                    on_changed_callback=on_changed_callback,
                    override_end_ts=override_ts,
                    is_truncated_instant=bool((is_instant or is_infinite) and override_ts is not None),
                    was_infinite=bool(is_infinite),
                )

            session.openWithCallback(
                on_warn_answer,
                ConflictWarningScreen,
                cut_end_ts=cut_end if cut_end > max(rec_start, now_ts) + 60 else None,
            )
            return

        send_timer_http(
            session,
            box,
            timer_data,
            m_before,
            m_after,
            infinite=is_infinite,
            selected_dirname=selected_dirname,
            on_changed_callback=on_changed_callback,
        )

    session.openWithCallback(
        on_margins_confirmed,
        RemoteTimerMarginScreen,
        box,
        timer_data,
        init_before,
        saved_after,
        existing_timer=remote_existing,
        default_dirname=saved_dir,
    )


def open_remote_stream_box_selector(session):
    def _build_stream_boxes_state():
        items = []
        active_boxes = get_active_boxes()
        for b in active_boxes:
            (
                rem_rec_end,
                rem_rec_sname,
                rem_rec_name,
                rem_rec_begin,
                rem_rec_sref,
                rem_rec_trunc,
            ) = get_remote_recording_info(b)
            rem_blink = ""
            if rem_rec_end:
                rem_right = _format_until_time(rem_rec_end)
                rem_color = 0x00FF5555
                rem_trunc_state = rem_rec_trunc or get_truncated_instant_rec_state(
                    b, rem_rec_end
                )
                if rem_trunc_state == "INFINITE":
                    rem_blink = ("INF", "unvollständig!")
                elif rem_trunc_state == "NORMAL":
                    rem_blink = " (unvollständig!)"
                rem_status = {
                    "mode": "REC",
                    "sname": rem_rec_sname,
                    "ename": rem_rec_name,
                    "begin": rem_rec_begin,
                    "raw_sref": rem_rec_sref,
                    "truncated_infinite": (rem_trunc_state == "INFINITE"),
                }
            else:
                rem_next, rem_next_sname, rem_next_name = get_remote_next_timer_info(b)
                rem_right = _format_plan_in_minutes(rem_next) if rem_next else ""
                rem_zap_rem = _get_recent_zap_remaining_sec(b)
                if rem_zap_rem > 0.0:
                    rem_color = 0x0055FF55
                else:
                    rem_color = 0x00FFDD33 if rem_right else None
                if rem_right:
                    rem_status = {
                        "mode": "WAIT",
                        "sname": rem_next_sname,
                        "ename": rem_next_name,
                    }
                else:
                    rem_status = {"mode": "PLAY_REMOTE", "box": b}
                if rem_zap_rem > 0.0:
                    rem_status["zap_expire_in"] = rem_zap_rem
            items.append(
                (
                    "%s [%s] (%s)" % (b["name"], b["tag"], b["ip"]),
                    rem_right,
                    rem_color,
                    ("STREAM_BOX", (b, rem_status)),
                    rem_blink,
                    rem_status,
                )
            )

        if not active_boxes:
            items.append(
                (
                    ">>> Entfernte Boxen einrichten... <<<",
                    "",
                    0x00FFCC33,
                    ("SETUP", None),
                    "",
                    {"mode": "NONE"},
                )
            )

        return [], [], items, ""

    title = "Auswahl entfernter Boxen für Stream:"
    active_remote_boxes = get_active_boxes()
    live_refresh_ctx = (
        {
            "lock": threading.Lock(),
            "boxes": list(active_remote_boxes),
            "pending": 0,
            "dirty": False,
            "started": False,
            "reopens": 0,
            "existing_timers_ref": [],
        }
        if active_remote_boxes
        else None
    )

    def _open_stream_selector_screen(initial_idx=0):
        _ex_t, _c_timers, b_items, _f_info = _build_stream_boxes_state()

        def _on_stream_selector_closed(choice):
            if (
                isinstance(choice, tuple)
                and len(choice) == 2
                and choice[0] == "__REOPEN_REFRESH__"
            ):
                re_idx, _re_focus = choice[1]
                _open_stream_selector_screen(initial_idx=re_idx)
                return
            if not choice:
                return
            action, payload = choice[1]
            if action == "SETUP":
                open_setup_screen(session)
                return
            if action == "UPDATE_PLUGIN":
                check_and_update_plugin(session)
                return
            if action == "STREAM_BOX" and payload:
                stream_box, stream_spec = payload
                open_remote_stream_or_bouquet(session, stream_box, spec=stream_spec)

        session.openWithCallback(
            _on_stream_selector_closed,
            BoxSelectorScreen,
            title,
            b_items,
            cancel_timers=None,
            footer_info="",
            live_refresh_cb=_build_stream_boxes_state,
            live_refresh_ctx=live_refresh_ctx,
            initial_idx=initial_idx,
            initial_focus_cancel=False,
            stream_only=True,
        )

    _open_stream_selector_screen()


def open_box_selector(session, event, service, local_callback=None, on_changed_callback=None, allow_stop_go=False):
    if event is None or service is None:
        session.open(
            MessageBox,
            "Sendungsdaten konnten nicht geladen werden (EPG oder Sender fehlt).",
            MessageBox.TYPE_ERROR,
            timeout=5,
        )
        return

    sref = get_sref_string(service)
    if not sref:
        session.open(
            MessageBox,
            "Service Reference (sRef) des ausgewählten Senders fehlt.",
            MessageBox.TYPE_ERROR,
            timeout=5,
        )
        return

    raw_begin = int(event.getBeginTime())
    raw_end = raw_begin + int(event.getDuration())

    timer_data = {
        "sref": sref,
        "sname": _get_service_name_safe(service),
        "raw_begin": raw_begin,
        "raw_end": raw_end,
        "name": event.getEventName() or "Ohne Titel",
        "desc": event.getShortDescription() or "",
        "eit": int(event.getEventId() or 0),
    }

    def _build_selector_state():
        # Slouceni casovacu pro vybrany porad + vsech prave bezicich nahravek (lokalni + az 4 vzdalene boxy)
        existing_timers = find_matching_timers_for_event(session, service, event)
        active_recs = find_all_active_recording_timers(session)
        cancel_timers = []
        seen_keys = set()
        for t in existing_timers + active_recs:
            key = (
                bool(t.get("is_local")),
                t.get("tag", ""),
                _normalize_sref(t.get("sref", "")),
                int(t.get("begin", 0)),
                int(t.get("end", 0)),
            )
            if key not in seen_keys:
                seen_keys.add(key)
                cancel_timers.append(t)

        # Polozky: (levy_text, pravy_text, barva, payload, blikajici_dodatek, status_spec)
        items = []

        local_rec_end, local_rec_sname, local_rec_name, local_rec_begin, local_rec_trunc = get_local_recording_info(session)
        local_blink = ""
        if local_rec_end:
            local_right = _format_until_time(local_rec_end)
            local_color = 0x00FF5555
            local_trunc_state = local_rec_trunc or get_truncated_instant_rec_state(None, local_rec_end)
            if local_trunc_state == "INFINITE":
                local_blink = ("INF", "unvollständig!")
            elif local_trunc_state == "NORMAL":
                local_blink = " (unvollständig!)"
            local_status = {
                "mode": "REC",
                "sname": local_rec_sname,
                "ename": local_rec_name,
                "begin": local_rec_begin,
                "truncated_infinite": (local_trunc_state == "INFINITE"),
            }
        else:
            local_next, local_next_sname, local_next_name = get_local_next_timer_info(session)
            local_right = _format_plan_in_minutes(local_next) if local_next else ""
            local_zap_rem = _get_recent_zap_remaining_sec(None, session=session)
            if local_zap_rem > 0.0:
                local_color = 0x0055FF55
            else:
                local_color = 0x00FFDD33 if local_right else None
            if local_right:
                local_status = {"mode": "WAIT", "sname": local_next_sname, "ename": local_next_name}
            else:
                p_kind, p_sname, p_ename = get_local_current_play(session)
                local_status = {"mode": "PLAY_LOCAL", "kind": p_kind, "sname": p_sname, "ename": p_ename}
            if local_zap_rem > 0.0:
                local_status["zap_expire_in"] = local_zap_rem
        items.append(
            (
                "(%s) Diese Box" % get_local_tag(),
                local_right,
                local_color,
                ("LOCAL", None),
                local_blink,
                local_status,
            )
        )

        active_boxes = get_active_boxes()
        for b in active_boxes:
            rem_rec_end, rem_rec_sname, rem_rec_name, rem_rec_begin, rem_rec_sref, rem_rec_trunc = get_remote_recording_info(b)
            rem_blink = ""
            if rem_rec_end:
                rem_right = _format_until_time(rem_rec_end)
                rem_color = 0x00FF5555
                rem_trunc_state = rem_rec_trunc or get_truncated_instant_rec_state(b, rem_rec_end)
                if rem_trunc_state == "INFINITE":
                    rem_blink = ("INF", "unvollständig!")
                elif rem_trunc_state == "NORMAL":
                    rem_blink = " (unvollständig!)"
                rem_status = {
                    "mode": "REC",
                    "sname": rem_rec_sname,
                    "ename": rem_rec_name,
                    "begin": rem_rec_begin,
                    "raw_sref": rem_rec_sref,
                    "truncated_infinite": (rem_trunc_state == "INFINITE"),
                }
            else:
                rem_next, rem_next_sname, rem_next_name = get_remote_next_timer_info(b)
                rem_right = _format_plan_in_minutes(rem_next) if rem_next else ""
                rem_zap_rem = _get_recent_zap_remaining_sec(b)
                if rem_zap_rem > 0.0:
                    rem_color = 0x0055FF55
                else:
                    rem_color = 0x00FFDD33 if rem_right else None
                if rem_right:
                    rem_status = {"mode": "WAIT", "sname": rem_next_sname, "ename": rem_next_name}
                else:
                    rem_status = {"mode": "PLAY_REMOTE", "box": b}
                if rem_zap_rem > 0.0:
                    rem_status["zap_expire_in"] = rem_zap_rem
            items.append(
                (
                    "%s [%s] (%s)" % (b["name"], b["tag"], b["ip"]),
                    rem_right,
                    rem_color,
                    ("BOX", b),
                    rem_blink,
                    rem_status,
                )
            )

        if not active_boxes:
            items.append(
                (
                    ">>> Entfernte Boxen einrichten... <<<",
                    "",
                    0x00FFCC33,
                    ("SETUP", None),
                    "",
                    {"mode": "NONE"},
                )
            )

        footer_info = ""
        if has_threatened_future_timer(session, raw_begin, raw_end, active_boxes, target_sref=sref):
            now_ts = int(time.time())
            if raw_begin <= now_ts < raw_end:
                dur_mins = max(1, (raw_end - now_ts + 59) // 60)
            else:
                dur_mins = max(1, (raw_end - raw_begin + 59) // 60)
            footer_info = "Geplante Aufnahmedauer: %d Min." % dur_mins
        return existing_timers, cancel_timers, items, footer_info

    title = "Aufnehmen mit: %s" % timer_data["name"]
    active_remote_boxes = get_active_boxes()
    existing_timers_ref = []
    live_refresh_ctx = (
        {
            "lock": threading.Lock(),
            "boxes": list(active_remote_boxes),
            "pending": 0,
            "dirty": False,
            "started": False,
            "reopens": 0,
            "existing_timers_ref": existing_timers_ref,
        }
        if active_remote_boxes
        else None
    )

    def _open_selector_screen(initial_idx=0, initial_focus_cancel=False):
        ex_t, c_timers, b_items, f_info = _build_selector_state()
        existing_timers_ref[:] = ex_t

        def _on_selector_closed(choice):
            if (
                isinstance(choice, tuple)
                and len(choice) == 2
                and choice[0] == "__REOPEN_REFRESH__"
            ):
                re_idx, re_focus = choice[1]
                _open_selector_screen(
                    initial_idx=re_idx,
                    initial_focus_cancel=re_focus,
                )
                return
            on_box_selected(
                session,
                choice,
                timer_data,
                local_callback=local_callback,
                on_changed_callback=on_changed_callback,
                existing_timers=list(existing_timers_ref),
            )

        session.openWithCallback(
            _on_selector_closed,
            BoxSelectorScreen,
            title,
            b_items,
            cancel_timers=c_timers,
            footer_info=f_info,
            live_refresh_cb=_build_selector_state,
            live_refresh_ctx=live_refresh_ctx,
            initial_idx=initial_idx,
            initial_focus_cancel=initial_focus_cancel,
            allow_stop_go=allow_stop_go,
        )

    _open_selector_screen()


# --- Souhrnny prehled, zastaveni, zmena konce a mazani casovacu i nahravek ---

def _format_timer_state(state_str, disabled_str, end_ts, now_ts, justplay=False):
    if disabled_str == "1":
        return "Deaktiviert"
    if state_str == "3":
        return "Fertig"
    if state_str == "2":
        return "Umgesch." if justplay else "Aufnahme"
    if end_ts > 0 and end_ts < now_ts:
        return "Fehlgeschlagen"
    if state_str == "1":
        return "Vorbereitung"
    if state_str == "0":
        return "Wartet"
    return ""


def _is_finished_or_failed(timer_item, now_ts):
    if timer_item["state"] == "3":
        return True
    if timer_item["state"] != "2" and timer_item["end"] > 0 and timer_item["end"] < now_ts:
        return True
    return False


def _format_time_range(begin_ts, end_ts, blink_step=None, force_infinite=False):
    try:
        dt_begin = datetime.fromtimestamp(begin_ts)
        is_inf = begin_ts > 0 and end_ts > begin_ts and ((end_ts - begin_ts) >= 82800 or force_infinite)
        if is_inf:
            prefix = "%s-" % dt_begin.strftime("%d.%m %H:%M")
            if blink_step is None:
                return prefix + "  \u221e"
            phase3 = int(blink_step) % 3
            if phase3 == 0:
                dt_end = datetime.fromtimestamp(end_ts)
                return prefix + dt_end.strftime("%H:%M")
            if phase3 == 1:
                dt_end = datetime.fromtimestamp(end_ts)
                return prefix + dt_end.strftime("%d.%m")
            return prefix + "  \u221e"
        dt_end = datetime.fromtimestamp(end_ts)
        return "%s-%s" % (dt_begin.strftime("%d.%m %H:%M"), dt_end.strftime("%H:%M"))
    except Exception:
        return "??:??"


def fetch_local_timers(session):
    now_ts = int(time.time())
    timers = []
    rec_timer = getattr(session.nav, "RecordTimer", None)
    if rec_timer is None:
        return timers

    l_tag = get_local_tag()
    all_local = list(getattr(rec_timer, "timer_list", [])) + list(
        getattr(rec_timer, "processed_timers", [])
    )

    for t in all_local:
        try:
            begin_ts = int(getattr(t, "begin", 0))
            end_ts = int(getattr(t, "end", 0))
            eit_val = int(getattr(t, "eit", 0) or 0)
            state_str = str(getattr(t, "state", 0))
            disabled_str = "1" if getattr(t, "disabled", False) else "0"
            if (
                state_str == "2"
                and disabled_str == "0"
                and not bool(getattr(t, "justplay", False))
                and not _is_local_timer_actually_recording(session, t)
            ):
                state_str = "0"
            name = str(getattr(t, "name", "Ohne Titel") or "Ohne Titel")
            filename = _get_timer_entry_filename(t)
            sref_obj = getattr(t, "service_ref", None)
            if sref_obj and hasattr(sref_obj, "getServiceName"):
                sname = sref_obj.getServiceName() or "Unbekannter Sender"
            else:
                sname = "Unbekannter Sender"
            sref_str = get_sref_string(sref_obj)

            raw_tags = getattr(t, "tags", None)
            tags_str = " ".join(_tags_to_list(raw_tags))
            trunc_state = _extract_trunc_state_from_tags(raw_tags)

            justplay_flag = bool(getattr(t, "justplay", False))
            raw_dirname = str(getattr(t, "dirname", "") or "").strip()
            if justplay_flag:
                dirname = ""
            elif raw_dirname.startswith("/"):
                dirname = _normalize_dir_path(raw_dirname)
            elif filename.startswith("/"):
                dirname = _normalize_dir_path(os.path.dirname(filename))
            else:
                local_roots = _get_local_hdd_roots()
                dirname = local_roots[0] if local_roots else ""

            time_txt = _format_time_range(begin_ts, end_ts)
            state_txt = _format_timer_state(state_str, disabled_str, end_ts, now_ts, justplay=justplay_flag)

            timers.append(
                {
                    "is_local": True,
                    "box": None,
                    "box_name": "Diese Box",
                    "tag": l_tag,
                    "local_obj": t,
                    "filename": filename,
                    "dirname": dirname,
                    "justplay": justplay_flag,
                    "sref": sref_str,
                    "sname": sname,
                    "name": name,
                    "desc": str(getattr(t, "description", "") or ""),
                    "eit": eit_val,
                    "begin": begin_ts,
                    "end": end_ts,
                    "state": state_str,
                    "state_txt": state_txt,
                    "disabled": disabled_str,
                    "time_txt": time_txt,
                    "tags": tags_str,
                    "trunc_state": trunc_state,
                }
            )
        except Exception:
            pass

    return timers


def fetch_remote_timers(box, timeout=4):
    url = "http://%s:%d/web/timerlist" % (box["ip"], box["port"])
    req = _build_request(box, url)

    with urllib.request.urlopen(req, timeout=timeout) as resp:
        xml_data = resp.read()

    root = ET.fromstring(xml_data)
    now_ts = int(time.time())
    tag = box.get("tag", box["name"][:2].upper())
    timers = []

    for item in root.findall("e2timer"):
        sref = _xml_text(item, "e2servicereference")
        sname = _xml_text(item, "e2servicename", "Unbekannter Sender")
        name = _xml_text(item, "e2name", "Ohne Titel")
        filename = _xml_text(item, "e2filename", "")
        if filename.lower() == "none":
            filename = ""
        eit_str = _xml_text(item, "e2eit", "0")
        begin_str = _xml_text(item, "e2timebegin", "0")
        end_str = _xml_text(item, "e2timeend", "0")
        state_str = _xml_text(item, "e2state", "0")
        disabled_str = _xml_text(item, "e2disabled", "0")
        tags_str = _xml_text(item, "e2tags", "")
        trunc_state = _extract_trunc_state_from_tags(tags_str)
        justplay_str = _xml_text(item, "e2justplay", "0")
        raw_loc = _xml_text(item, "e2location", "")
        if justplay_str == "1":
            dirname = ""
        elif raw_loc and raw_loc.lower() != "none" and raw_loc.startswith("/"):
            dirname = _normalize_dir_path(raw_loc)
        elif filename.startswith("/"):
            dirname = _normalize_dir_path(os.path.dirname(filename))
        else:
            rem_dirs = get_cached_hdd_dirs(box) or get_cached_remote_locations(box)
            dirname = _normalize_dir_path(rem_dirs[0]) if rem_dirs else ""

        try:
            begin_ts = int(float(begin_str))
            end_ts = int(float(end_str))
        except Exception:
            begin_ts = 0
            end_ts = 0
        try:
            eit_val = int(float(eit_str)) if eit_str else 0
        except Exception:
            eit_val = 0

        time_txt = _format_time_range(begin_ts, end_ts)
        state_txt = _format_timer_state(state_str, disabled_str, end_ts, now_ts, justplay=(justplay_str == "1"))

        timers.append(
            {
                "is_local": False,
                "box": box,
                "box_name": box["name"],
                "tag": tag,
                "local_obj": None,
                "filename": filename,
                "dirname": dirname,
                "justplay": (justplay_str == "1"),
                "sref": sref,
                "sname": sname,
                "name": name,
                "desc": _xml_text(item, "e2description", ""),
                "eit": eit_val,
                "begin": begin_ts,
                "end": end_ts,
                "state": state_str,
                "state_txt": state_txt,
                "disabled": disabled_str,
                "time_txt": time_txt,
                "tags": tags_str,
                "trunc_state": trunc_state,
            }
        )

    return timers


def _change_remote_timer_end_raw(box, timer_item, new_end_ts):
    url_base = "http://%s:%d/web/timerchange?" % (box["ip"], box["port"])
    clean_tags = " ".join(_strip_trunc_tags(timer_item.get("tags", "")))
    params = {
        "sRef": timer_item["sref"],
        "begin": str(timer_item["begin"]),
        "end": str(int(new_end_ts)),
        "name": timer_item["name"],
        "description": "",
        "channelOld": timer_item["sref"],
        "beginOld": str(timer_item["begin"]),
        "endOld": str(timer_item["end"]),
        "disabled": "0",
        "justplay": "0",
        "afterevent": "3",
        "tags": clean_tags,
        "deleteOldOnSave": "1",
    }
    if timer_item.get("dirname"):
        params["dirname"] = timer_item["dirname"]
    url = url_base + urllib.parse.urlencode(params)
    req = _build_request(box, url)
    with urllib.request.urlopen(req, timeout=6) as resp:
        xml_data = resp.read()
    root = ET.fromstring(xml_data)
    state_ok = _xml_text(root, "e2state").lower() == "true"
    statetext = _xml_text(root, "e2statetext", "Keine Antwort")
    if state_ok:
        clear_truncated_instant_rec(box, timer_item.get("end"))
    return state_ok, statetext


def _change_local_timer_end_raw(session, timer_item, new_end_ts):
    rec_timer = getattr(session.nav, "RecordTimer", None)
    t_obj = timer_item.get("local_obj")
    if rec_timer is None or t_obj is None:
        return False, "Lokaler Timer nicht gefunden"
    try:
        t_obj.end = int(new_end_ts)
        if hasattr(t_obj, "tags") and t_obj.tags:
            t_obj.tags = _strip_trunc_tags(t_obj.tags)
        rec_timer.timeChanged(t_obj)
        clear_truncated_instant_rec(None, timer_item.get("end"))
        return True, "Ende geändert"
    except Exception as e:
        return False, str(e)


def change_any_timer_end(session, timer_item, new_end_ts):
    try:
        dt_new = datetime.fromtimestamp(int(new_end_ts))
        new_end_str = dt_new.strftime("%d.%m %H:%M")
    except Exception:
        new_end_str = "??:??"

    if timer_item["is_local"]:
        ok, statetext = _change_local_timer_end_raw(session, timer_item, new_end_ts)
        if ok:
            msg = "Aufnahmeende geändert (%s):\n%s\nNeues Ende: %s" % (
                timer_item["box_name"],
                timer_item["name"],
                new_end_str,
            )
            session.openWithCallback(
                lambda _res: open_combined_timers(session),
                MessageBox,
                msg,
                MessageBox.TYPE_INFO,
                timeout=3,
            )
        else:
            msg = "Fehler beim Ändern des lokalen Timer-Endes:\n%s" % statetext
            session.openWithCallback(
                lambda _res: open_combined_timers(session),
                MessageBox,
                msg,
                MessageBox.TYPE_ERROR,
                timeout=6,
            )
        return

    box = timer_item["box"]
    try:
        state_ok, statetext = _change_remote_timer_end_raw(box, timer_item, new_end_ts)
        sync_timer_cache_async()
        if state_ok:
            msg = "Aufnahmeende geändert (%s):\n%s\nNeues Ende: %s" % (
                box["name"],
                timer_item["name"],
                new_end_str,
            )
            session.openWithCallback(
                lambda _res: open_combined_timers(session),
                MessageBox,
                msg,
                MessageBox.TYPE_INFO,
                timeout=3,
            )
        else:
            msg = "Box %s hat die Änderung abgelehnt:\n%s" % (box["name"], statetext)
            session.openWithCallback(
                lambda _res: open_combined_timers(session),
                MessageBox,
                msg,
                MessageBox.TYPE_ERROR,
                timeout=6,
            )
    except urllib.error.HTTPError as e:
        msg = "HTTP-Fehler beim Ändern auf %s: %s" % (box["name"], e.code)
        session.openWithCallback(
            lambda _res: open_combined_timers(session),
            MessageBox,
            msg,
            MessageBox.TYPE_ERROR,
            timeout=6,
        )
    except urllib.error.URLError as e:
        msg = "Verbindung zu %s fehlgeschlagen:\n%s" % (box["name"], e.reason)
        session.openWithCallback(
            lambda _res: open_combined_timers(session),
            MessageBox,
            msg,
            MessageBox.TYPE_ERROR,
            timeout=6,
        )
    except Exception as e:
        msg = "Fehler beim Ändern des Endes (%s):\n%s" % (box["name"], str(e))
        session.openWithCallback(
            lambda _res: open_combined_timers(session),
            MessageBox,
            msg,
            MessageBox.TYPE_ERROR,
            timeout=6,
        )


def _find_next_waiting_timer_on_same_box(timer_item, all_timers):
    best_t = None
    for t in all_timers:
        if t is timer_item:
            continue
        if t.get("disabled") == "1":
            continue
        if t.get("state") not in ("0", "1"):
            continue
        # Kontrola stejneho prijimace
        if timer_item["is_local"]:
            if not t["is_local"]:
                continue
        else:
            if t["is_local"]:
                continue
            b1 = timer_item.get("box")
            b2 = t.get("box")
            if not b1 or not b2:
                continue
            if b1.get("ip") != b2.get("ip") or b1.get("port") != b2.get("port"):
                continue
        if int(t["begin"]) > int(timer_item["begin"]):
            if best_t is None or int(t["begin"]) < int(best_t["begin"]):
                best_t = t
    return best_t


def _stop_remote_timer_raw(box, timer_item):
    now_ts = int(time.time())
    new_end = max(int(timer_item["begin"]) + 1, now_ts - 1)
    url_base = "http://%s:%d/web/timerchange?" % (box["ip"], box["port"])
    params = {
        "sRef": timer_item["sref"],
        "begin": str(timer_item["begin"]),
        "end": str(new_end),
        "name": timer_item["name"],
        "description": str(timer_item.get("desc") or ""),
        "channelOld": timer_item["sref"],
        "beginOld": str(timer_item["begin"]),
        "endOld": str(timer_item["end"]),
        "disabled": "0",
        "justplay": "0",
        "afterevent": "0",
        "deleteOldOnSave": "1",
    }
    if timer_item.get("dirname"):
        params["dirname"] = timer_item["dirname"]
    url = url_base + urllib.parse.urlencode(params)
    req = _build_request(box, url)
    with urllib.request.urlopen(req, timeout=5) as resp:
        xml_data = resp.read()
    root = ET.fromstring(xml_data)
    state_ok = _xml_text(root, "e2state").lower() == "true"
    statetext = _xml_text(root, "e2statetext", "Keine Antwort")
    return state_ok, statetext


def _stop_local_timer_raw(session, timer_item):
    rec_timer = getattr(session.nav, "RecordTimer", None)
    t_obj = timer_item.get("local_obj")
    if rec_timer is None or t_obj is None:
        return False, "Lokaler Timer nicht gefunden"
    try:
        now_ts = int(time.time())
        begin_ts = int(getattr(t_obj, "begin", 0) or timer_item.get("begin") or 0)
        new_end = max(begin_ts + 1, now_ts - 1)
        if hasattr(t_obj, "afterEvent"):
            t_obj.afterEvent = 0
        # Zkracenim konce na now-1 Enigma2 zaznam ciste ukonci a zaradi do Hotovo (state=3)
        t_obj.disabled = False
        t_obj.end = new_end
        rec_timer.timeChanged(t_obj)
        return True, "Aufnahme gestoppt"
    except Exception as e:
        return False, str(e)


def _delete_single_timer_raw(box, timer_item):
    url_base = "http://%s:%d/web/timerdelete?" % (box["ip"], box["port"])
    params = {
        "sRef": timer_item["sref"],
        "begin": str(timer_item["begin"]),
        "end": str(timer_item["end"]),
    }
    url = url_base + urllib.parse.urlencode(params)
    req = _build_request(box, url)
    with urllib.request.urlopen(req, timeout=5) as resp:
        xml_data = resp.read()
    root = ET.fromstring(xml_data)
    state_ok = _xml_text(root, "e2state").lower() == "true"
    statetext = _xml_text(root, "e2statetext", "Keine Antwort")
    if state_ok:
        clear_truncated_instant_rec(box, timer_item.get("end"))
    return state_ok, statetext


def _delete_local_timer_raw(session, timer_item):
    rec_timer = getattr(session.nav, "RecordTimer", None)
    t_obj = timer_item.get("local_obj")
    if rec_timer is None or t_obj is None:
        return False, "Lokaler Timer nicht gefunden"
    try:
        if hasattr(t_obj, "afterEvent"):
            t_obj.afterEvent = 0
        rec_timer.removeEntry(t_obj)
        clear_truncated_instant_rec(None, timer_item.get("end"))
        return True, "Gelöscht"
    except Exception as e:
        return False, str(e)


def _delete_local_recording_raw(timer_item):
    filename = timer_item.get("filename", "")
    if not filename:
        t_obj = timer_item.get("local_obj")
        if t_obj is not None:
            filename = _get_timer_entry_filename(t_obj)
    if not filename:
        return False, "Pfad zur Aufnahmedatei nicht gefunden"

    ts_path = filename if filename.endswith(".ts") else (filename + ".ts")
    base_no_ext = ts_path[:-3]

    # 1. Nativni smazani pres Enigma2 eServiceCenter (smaze i doprovodne soubory)
    try:
        sref = eServiceReference("1:0:0:0:0:0:0:0:0:0:" + ts_path)
        service_handler = eServiceCenter.getInstance()
        offline = service_handler.offlineOperations(sref)
        if offline is not None and offline.deleteFromDisk(0) == 0:
            return True, "Aufnahme gelöscht"
    except Exception:
        pass

    # 2. Zalozni prime smazani ze souboroveho systemu
    removed_any = False
    for ext in (".ts", ".ts.meta", ".ts.cuts", ".ts.ap", ".ts.sc", ".eit"):
        fpath = base_no_ext + ext
        try:
            if os.path.exists(fpath):
                os.remove(fpath)
                removed_any = True
        except Exception:
            pass

    if removed_any:
        return True, "Aufnahme gelöscht"
    return False, "Aufnahmedatei auf der Festplatte nicht gefunden"


def _find_remote_movie_sref(box, timer_item):
    filename = (timer_item.get("filename") or "").strip()
    if filename:
        ts_path = filename if filename.endswith(".ts") else (filename + ".ts")
        return "1:0:0:0:0:0:0:0:0:0:" + ts_path

    # Zaloha: dohledani nahravky pres /web/movielist (nejprve cilova podslozka, pak vychozi)
    cand_urls = []
    t_dir = str(timer_item.get("dirname") or "").strip()
    if t_dir.startswith("/"):
        cand_urls.append(
            "http://%s:%d/web/movielist?%s"
            % (box["ip"], box["port"], urllib.parse.urlencode({"dirname": t_dir}))
        )
    cand_urls.append("http://%s:%d/web/movielist" % (box["ip"], box["port"]))
    target_name = (timer_item.get("name") or "").strip().lower()
    target_begin = int(timer_item.get("begin") or 0)
    for url in cand_urls:
        try:
            req = _build_request(box, url)
            with urllib.request.urlopen(req, timeout=5) as resp:
                xml_data = resp.read()
            root = ET.fromstring(xml_data)
            for movie in root.findall("e2movie"):
                m_sref = _xml_text(movie, "e2servicereference")
                m_title = _xml_text(movie, "e2title").lower()
                m_time_str = _xml_text(movie, "e2time", "0")
                try:
                    m_time = int(float(m_time_str))
                except Exception:
                    m_time = 0
                if m_sref and target_name and m_title == target_name:
                    if target_begin == 0 or abs(m_time - target_begin) < 1800:
                        return m_sref
        except Exception:
            pass
    return ""


def _delete_remote_recording_raw(box, timer_item):
    movie_sref = _find_remote_movie_sref(box, timer_item)
    if not movie_sref:
        return False, "Pfad zur Aufnahme nicht gefunden"

    url_base = "http://%s:%d/web/moviedelete?" % (box["ip"], box["port"])
    params = {"sRef": movie_sref}
    url = url_base + urllib.parse.urlencode(params)
    req = _build_request(box, url)
    with urllib.request.urlopen(req, timeout=6) as resp:
        xml_data = resp.read()
    root = ET.fromstring(xml_data)
    state_ok = _xml_text(root, "e2state").lower() == "true"
    statetext = _xml_text(root, "e2statetext", "Keine Antwort")
    return state_ok, statetext


def _stop_and_delete_remote_timer_raw(box, timer_item):
    # Nejprve ciste zastavi bezici zaznam na vzdalenem boxu, pote smaze samotny casovac
    now_ts = int(time.time())
    orig_begin = int(timer_item.get("begin") or 0)
    orig_end = int(timer_item.get("end") or 0)
    new_end = max(orig_begin + 1, now_ts - 1)

    url_base = "http://%s:%d/web/timerchange?" % (box["ip"], box["port"])
    params = {
        "sRef": timer_item["sref"],
        "begin": str(orig_begin),
        "end": str(new_end),
        "name": timer_item["name"],
        "description": "",
        "channelOld": timer_item["sref"],
        "beginOld": str(orig_begin),
        "endOld": str(orig_end),
        "disabled": "0",
        "justplay": "0",
        "afterevent": "0",
        "deleteOldOnSave": "1",
    }
    if timer_item.get("dirname"):
        params["dirname"] = timer_item["dirname"]
    url = url_base + urllib.parse.urlencode(params)
    req = _build_request(box, url)
    with urllib.request.urlopen(req, timeout=5) as resp:
        xml_data = resp.read()
    root = ET.fromstring(xml_data)
    stop_ok = _xml_text(root, "e2state").lower() == "true"
    stop_txt = _xml_text(root, "e2statetext", "Keine Antwort")
    if not stop_ok:
        return False, stop_txt, ""

    # Kratka pauza na ciste ukonceni zaznamu a presun casovace na vzdalenem boxu
    time.sleep(0.6)

    found_filename = str(timer_item.get("filename") or "").strip()

    # 1. Smazani s novym casem konce (new_end), ktery nastavil /web/timerchange
    stopped_item = dict(timer_item)
    stopped_item["end"] = new_end
    del_ok, del_txt = _delete_single_timer_raw(box, stopped_item)
    if del_ok:
        clear_truncated_instant_rec(box, orig_end)
        clear_truncated_instant_rec(box, new_end)
        return True, del_txt, found_filename

    # 2. Zaloha: smazani s puvodnim casem konce
    if orig_end != new_end:
        del_ok2, del_txt2 = _delete_single_timer_raw(box, timer_item)
        if del_ok2:
            clear_truncated_instant_rec(box, orig_end)
            clear_truncated_instant_rec(box, new_end)
            return True, del_txt2, found_filename

    # 3. Zaloha: dohledani presneho zaznamu v /web/timerlist podle sRef a casu zahajeni
    try:
        rem_list = fetch_remote_timers(box, timeout=4)
        norm_sref = _normalize_sref(timer_item.get("sref") or "")
        target_name = str(timer_item.get("name") or "").strip()
        for rt in rem_list:
            if _normalize_sref(rt.get("sref") or "") != norm_sref:
                continue
            if abs(int(rt.get("begin") or 0) - orig_begin) > 10:
                continue
            if target_name and str(rt.get("name") or "").strip() != target_name:
                continue
            if rt.get("filename") and not found_filename:
                found_filename = str(rt.get("filename") or "").strip()
            del_ok3, del_txt3 = _delete_single_timer_raw(box, rt)
            if del_ok3:
                clear_truncated_instant_rec(box, orig_end)
                clear_truncated_instant_rec(box, new_end)
                return True, del_txt3, found_filename
    except Exception:
        pass

    return False, del_txt, found_filename


def _delete_local_ts_files_threadsafe(ts_path):
    if not ts_path or not str(ts_path).startswith("/"):
        return False
    p = str(ts_path)
    if not p.endswith(".ts"):
        p = p + ".ts"
    base_no_ext = p[:-3]
    removed_any = False
    for ext in (".ts", ".ts.meta", ".ts.cuts", ".ts.ap", ".ts.sc", ".eit"):
        fpath = base_no_ext + ext
        try:
            if os.path.exists(fpath):
                os.remove(fpath)
                removed_any = True
        except Exception:
            pass
    return removed_any


def _delete_remote_file_via_sync_port(target_ip, ts_path, timeout=4.0):
    # Prime bleskove smazani souboru zaznamu pres nas LAN port 49980 (/rt499_deleterec)
    if not target_ip or not ts_path:
        return False, False
    ts_p = str(ts_path).strip()
    if not ts_p.startswith("/"):
        return False, False
    if not ts_p.lower().endswith(".ts"):
        ts_p = ts_p + ".ts"
    try:
        del_url = "http://%s:%d/rt499_deleterec" % (str(target_ip).strip(), HDD_DIRS_SYNC_PORT)
        del_body = json.dumps({"file": ts_p}).encode("utf-8")
        del_req = urllib.request.Request(
            del_url,
            data=del_body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(del_req, timeout=timeout) as d_resp:
            d_data = json.loads(d_resp.read(8192).decode("utf-8", errors="ignore"))
        if isinstance(d_data, dict):
            return True, bool(d_data.get("ok"))
        return True, False
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return False, False
        return True, False
    except Exception:
        return False, False


def _delete_recording_for_timer(timer_item, pre_resolved=None):
    # 0. Predem dohledana poloha (napr. tesne pred smazanim vzdaleneho casovace)
    if isinstance(pre_resolved, tuple) and len(pre_resolved) == 3:
        p_mode, p_path, p_box = pre_resolved
        if p_mode == "LOCAL" and p_path:
            if _delete_local_ts_files_threadsafe(p_path):
                return True, 'Aufnahme gelöscht'
        elif p_mode == "REMOTE" and p_path and p_box and p_box.get("ip"):
            _sup, ok_fast = _delete_remote_file_via_sync_port(p_box["ip"], p_path, timeout=4.0)
            if ok_fast:
                return True, 'Aufnahme gelöscht'

    # 1. Bleskova cesta pres REC_STATS_CACHE (prime smazani na fyzickem HDD serveru bez skenovani site ~50-150 ms)
    try:
        cached_hip, cached_path = _get_cached_rec_location(timer_item)
        if cached_hip and cached_path:
            my_ip = _get_local_lan_ip_cached()
            if cached_hip == "LOCAL" or (my_ip and cached_hip == my_ip):
                if _delete_local_ts_files_threadsafe(cached_path):
                    return True, 'Aufnahme gelöscht'
            else:
                _sup, ok_fast = _delete_remote_file_via_sync_port(cached_hip, cached_path, timeout=3.5)
                if ok_fast:
                    return True, 'Aufnahme gelöscht'
    except Exception:
        pass

    # 2. Rychle prime smazani podle zname cesty souboru na lokalnim FS (~1 ms)
    fn = str(timer_item.get("filename") or "").strip()
    if fn.startswith("/"):
        if _delete_local_ts_files_threadsafe(fn):
            return True, 'Aufnahme gelöscht'

    # 3. Lokalni HDD nebo pripojeny mount (bez sitoveho deep_scan!)
    try:
        local_ts, _is_net, _srv_ip = _find_recording_on_local_fs(
            timer_item, physical_only=False, allow_deep_scan=True
        )
        if local_ts and _delete_local_ts_files_threadsafe(local_ts):
            return True, 'Aufnahme gelöscht'
    except Exception:
        pass

    # 4. Paralelni dohledani na online vzdalenych boxech (/rt499_findrec, skip_local=True) a prime smazani (/rt499_deleterec)
    try:
        mode, found_path, target_box, _dur, _sz = _resolve_recording_source_full(
            timer_item, need_stats=False, skip_local=True
        )
        if mode == "LOCAL" and found_path:
            if _delete_local_ts_files_threadsafe(found_path):
                return True, 'Aufnahme gelöscht'
        elif mode == "REMOTE" and found_path and target_box:
            ts_p = found_path if found_path.endswith(".ts") else (found_path + ".ts")
            # Primarne pres nas port 49980 (/rt499_deleterec) - rychly a funguje na libovolnem mountu
            _sup, ok_fast = _delete_remote_file_via_sync_port(target_box.get("ip"), ts_p, timeout=4.0)
            if ok_fast:
                return True, 'Aufnahme gelöscht'
            # Zaloha pres OpenWebif /web/moviedelete pro starsi verze pluginu
            url_base = "http://%s:%d/web/moviedelete?" % (target_box["ip"], target_box["port"])
            url = url_base + urllib.parse.urlencode({"sRef": "1:0:0:0:0:0:0:0:0:0:" + ts_p})
            req = _build_request(target_box, url)
            with urllib.request.urlopen(req, timeout=5) as resp:
                xml_data = resp.read()
            root = ET.fromstring(xml_data)
            state_ok = _xml_text(root, "e2state").lower() == "true"
            statetext = _xml_text(root, "e2statetext", 'Keine Antwort')
            if state_ok:
                return True, statetext
    except Exception:
        pass

    # 5. Zaloha pres OpenWebif /web/moviedelete primo na boxu casovace
    box = timer_item.get("box") if not timer_item.get("is_local") else None
    if box and not _is_box_known_offline(box):
        try:
            ok_r, txt_r = _delete_remote_recording_raw(box, timer_item)
            if ok_r:
                return True, txt_r
            return False, txt_r
        except Exception as e:
            return False, str(e)

    return False, 'Aufnahmedatei nicht gefunden'

def stop_any_timer(session, timer_item, delete_after=False):
    if timer_item["is_local"]:
        if delete_after:
            ok_del, del_txt = _delete_local_timer_raw(session, timer_item)
            if not ok_del:
                msg = "Fehler beim Stoppen und Löschen:\n%s" % del_txt
                session.openWithCallback(
                    lambda _res: open_combined_timers(session),
                    MessageBox,
                    msg,
                    MessageBox.TYPE_ERROR,
                    timeout=6,
                )
                return

            time.sleep(1.2)
            ok_rec, rec_txt = _delete_local_recording_raw(timer_item)
            if ok_rec:
                msg = "Aufnahme gestoppt, Timer und Aufnahme gelöscht (%s):\n%s" % (
                    timer_item["box_name"],
                    timer_item["name"],
                )
                session.openWithCallback(
                    lambda _res: open_combined_timers(session),
                    MessageBox,
                    msg,
                    MessageBox.TYPE_INFO,
                    timeout=4,
                )
            else:
                msg = "Timer gelöscht, aber Löschen der Aufnahme fehlgeschlagen (%s):\n%s" % (
                    timer_item["box_name"],
                    rec_txt,
                )
                session.openWithCallback(
                    lambda _res: open_combined_timers(session),
                    MessageBox,
                    msg,
                    MessageBox.TYPE_ERROR,
                    timeout=6,
                )
            return

        ok, statetext = _stop_local_timer_raw(session, timer_item)
        if ok:
            msg = "Aufnahme gestoppt (%s):\n%s" % (
                timer_item["box_name"],
                timer_item["name"],
            )
            session.openWithCallback(
                lambda _res: open_combined_timers(session),
                MessageBox,
                msg,
                MessageBox.TYPE_INFO,
                timeout=3,
            )
        else:
            msg = "Fehler beim Stoppen der lokalen Aufnahme:\n%s" % statetext
            session.openWithCallback(
                lambda _res: open_combined_timers(session),
                MessageBox,
                msg,
                MessageBox.TYPE_ERROR,
                timeout=6,
            )
        return

    box = timer_item["box"]
    try:
        if delete_after:
            del_ok, del_txt = _delete_single_timer_raw(box, timer_item)
            sync_timer_cache_async()
            if not del_ok:
                msg = "Box %s hat Stoppen und Löschen des Timers abgelehnt:\n%s" % (
                    box["name"],
                    del_txt,
                )
                session.openWithCallback(
                    lambda _res: open_combined_timers(session),
                    MessageBox,
                    msg,
                    MessageBox.TYPE_ERROR,
                    timeout=6,
                )
                return

            time.sleep(1.2)
            rec_ok, rec_txt = _delete_remote_recording_raw(box, timer_item)
            if rec_ok:
                msg = "Aufnahme gestoppt, Timer und Aufnahme gelöscht (%s):\n%s" % (
                    box["name"],
                    timer_item["name"],
                )
                session.openWithCallback(
                    lambda _res: open_combined_timers(session),
                    MessageBox,
                    msg,
                    MessageBox.TYPE_INFO,
                    timeout=4,
                )
            else:
                msg = "Timer gelöscht, aber Box %s hat die Aufnahme nicht gelöscht:\n%s" % (
                    box["name"],
                    rec_txt,
                )
                session.openWithCallback(
                    lambda _res: open_combined_timers(session),
                    MessageBox,
                    msg,
                    MessageBox.TYPE_ERROR,
                    timeout=6,
                )
            return

        state_ok, statetext = _stop_remote_timer_raw(box, timer_item)
        sync_timer_cache_async()
        if state_ok:
            msg = "Aufnahme gestoppt (%s):\n%s" % (box["name"], timer_item["name"])
            session.openWithCallback(
                lambda _res: open_combined_timers(session),
                MessageBox,
                msg,
                MessageBox.TYPE_INFO,
                timeout=3,
            )
        else:
            msg = "Box %s hat das Stoppen abgelehnt:\n%s" % (box["name"], statetext)
            session.openWithCallback(
                lambda _res: open_combined_timers(session),
                MessageBox,
                msg,
                MessageBox.TYPE_ERROR,
                timeout=6,
            )
    except urllib.error.HTTPError as e:
        msg = "HTTP-Fehler beim Stoppen auf %s: %s" % (box["name"], e.code)
        session.openWithCallback(
            lambda _res: open_combined_timers(session),
            MessageBox,
            msg,
            MessageBox.TYPE_ERROR,
            timeout=6,
        )
    except urllib.error.URLError as e:
        msg = "Verbindung zu %s fehlgeschlagen:\n%s" % (box["name"], e.reason)
        session.openWithCallback(
            lambda _res: open_combined_timers(session),
            MessageBox,
            msg,
            MessageBox.TYPE_ERROR,
            timeout=6,
        )
    except Exception as e:
        msg = "Fehler beim Stoppen (%s):\n%s" % (box["name"], str(e))
        session.openWithCallback(
            lambda _res: open_combined_timers(session),
            MessageBox,
            msg,
            MessageBox.TYPE_ERROR,
            timeout=6,
        )


def auto_cleanup_old_timers(box):
    days = get_auto_cleanup_days()
    timers = fetch_remote_timers(box)
    now_ts = int(time.time())
    cutoff_ts = now_ts - (days * 86400) if days > 0 else 0
    deleted = 0

    for t in timers:
        is_exp_zap = _is_expired_justplay_timer(t, now_ts)
        is_old_fin = (
            days > 0
            and _is_finished_or_failed(t, now_ts)
            and t["end"] > 0
            and t["end"] < cutoff_ts
        )
        if is_exp_zap or is_old_fin:
            try:
                ok, _ = _delete_single_timer_raw(box, t)
                if ok:
                    deleted += 1
            except Exception:
                pass
    return deleted


def auto_cleanup_old_local_timers(session):
    days = get_auto_cleanup_days()
    timers = fetch_local_timers(session)
    now_ts = int(time.time())
    cutoff_ts = now_ts - (days * 86400) if days > 0 else 0
    deleted = 0

    for t in timers:
        is_exp_zap = _is_expired_justplay_timer(t, now_ts)
        is_old_fin = (
            days > 0
            and _is_finished_or_failed(t, now_ts)
            and t["end"] > 0
            and t["end"] < cutoff_ts
        )
        if is_exp_zap or is_old_fin:
            ok, _ = _delete_local_timer_raw(session, t)
            if ok:
                deleted += 1
    return deleted


def cleanup_all_finished_and_failed(session, timers_to_delete):
    deleted = 0
    touched_boxes = []

    for t in timers_to_delete:
        if t["is_local"]:
            ok, _ = _delete_local_timer_raw(session, t)
            if ok:
                deleted += 1
        else:
            box = t["box"]
            if box not in touched_boxes:
                touched_boxes.append(box)
            try:
                ok, _ = _delete_single_timer_raw(box, t)
                if ok:
                    deleted += 1
            except Exception:
                pass

    for box in touched_boxes:
        try:
            url = "http://%s:%d/web/timercleanup?cleanup=true" % (box["ip"], box["port"])
            req = _build_request(box, url)
            with urllib.request.urlopen(req, timeout=4) as resp:
                resp.read()
        except Exception:
            pass

    _remove_rec_stats_for_timers(timers_to_delete)
    sync_timer_cache_async()
    msg = "%d fertige/fehlgeschlagene Timer auf allen Boxen gelöscht." % deleted
    session.openWithCallback(
        lambda _res: open_combined_timers(session),
        MessageBox,
        msg,
        MessageBox.TYPE_INFO,
        timeout=3,
    )


def delete_any_timer(session, timer_item):
    if timer_item["is_local"]:
        ok, statetext = _delete_local_timer_raw(session, timer_item)
        if ok:
            _remove_rec_stats_for_timers([timer_item])
            msg = "Lösche Timer:\n%s" % timer_item["name"]
            session.openWithCallback(
                lambda _res: open_combined_timers(session),
                MessageBox,
                msg,
                MessageBox.TYPE_INFO,
                timeout=3,
            )
        else:
            msg = "Fehler beim Löschen des lokalen Timers:\n%s" % statetext
            session.open(MessageBox, msg, MessageBox.TYPE_ERROR, timeout=6)
        return

    box = timer_item["box"]
    try:
        state_ok, statetext = _delete_single_timer_raw(box, timer_item)
        if state_ok:
            _remove_rec_stats_for_timers([timer_item])
            sync_timer_cache_async()
            msg = "Lösche Timer:\n%s" % timer_item["name"]
            session.openWithCallback(
                lambda _res: open_combined_timers(session),
                MessageBox,
                msg,
                MessageBox.TYPE_INFO,
                timeout=3,
            )
        else:
            msg = "Box %s hat das Löschen abgelehnt:\n%s" % (box["name"], statetext)
            session.open(MessageBox, msg, MessageBox.TYPE_ERROR, timeout=6)
    except urllib.error.HTTPError as e:
        msg = "HTTP-Fehler beim Löschen auf %s: %s" % (box["name"], e.code)
        session.open(MessageBox, msg, MessageBox.TYPE_ERROR, timeout=6)
    except urllib.error.URLError as e:
        msg = "Verbindung zu %s fehlgeschlagen:\n%s" % (box["name"], e.reason)
        session.open(MessageBox, msg, MessageBox.TYPE_ERROR, timeout=6)
    except Exception as e:
        msg = "Fehler beim Löschen (%s):\n%s" % (box["name"], str(e))
        session.open(MessageBox, msg, MessageBox.TYPE_ERROR, timeout=6)



def _timers_same_channel(t1, t2):
    s1 = _normalize_sref(t1.get("sref", ""))
    s2 = _normalize_sref(t2.get("sref", ""))
    if s1 and s2 and s1 == s2:
        return True
    n1 = (t1.get("sname") or "").strip().lower()
    n2 = (t2.get("sname") or "").strip().lower()
    unknown = ("neznámý kanál", "unbekannter sender", "unknown channel", "")
    if n1 not in unknown and n2 not in unknown and n1 == n2:
        return True
    return False


def _timers_same_broadcast(t1, t2):
    name1 = (t1.get("name") or "").strip().lower()
    name2 = (t2.get("name") or "").strip().lower()
    if not name1 or name1 != name2:
        return False
    if not _timers_same_channel(t1, t2):
        return False

    b1 = int(t1.get("begin") or 0)
    e1 = int(t1.get("end") or 0)
    b2 = int(t2.get("begin") or 0)
    e2 = int(t2.get("end") or 0)
    if b1 <= 0 or e1 <= b1 or b2 <= 0 or e2 <= b2:
        return False

    eit1 = int(t1.get("eit") or 0)
    eit2 = int(t2.get("eit") or 0)
    if eit1 > 0 and eit2 > 0 and eit1 == eit2 and abs(b1 - b2) <= 7200:
        return True

    ov = min(e1, e2) - max(b1, b2)
    if ov <= 0:
        return False
    min_dur = min(e1 - b1, e2 - b2)
    # Pokud maji oba rozdilne EIT, vyzadujeme vetsi prekryv (65 %), aby se nesloucily 2 dily za sebou
    threshold = 0.65 if (eit1 > 0 and eit2 > 0 and eit1 != eit2) else 0.50
    return ov >= (min_dur * threshold)


def _recompute_duplicate_timer_flags(all_timers, now_ts):
    # Prepocita priznak is_duplicate pro vsechny aktivni/cekajici casovace na 2+ ruznych boxech
    eligible_idx = []
    for i, t in enumerate(all_timers):
        t["is_duplicate"] = False
        t.pop("_dup_sort_begin", None)
        t.pop("_dup_group_id", None)
        if t.get("disabled") == "1" or _is_finished_or_failed(t, now_ts):
            continue
        if t.get("state") in ("0", "1", "2"):
            eligible_idx.append(i)

    parent = {i: i for i in eligible_idx}

    def _find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def _union(a, b):
        ra = _find(a)
        rb = _find(b)
        if ra != rb:
            parent[rb] = ra

    for pos_a in range(len(eligible_idx)):
        ia = eligible_idx[pos_a]
        for pos_b in range(pos_a + 1, len(eligible_idx)):
            ib = eligible_idx[pos_b]
            if _timers_same_broadcast(all_timers[ia], all_timers[ib]):
                _union(ia, ib)

    groups = {}
    for i in eligible_idx:
        r = _find(i)
        groups.setdefault(r, []).append(i)

    group_id = 0
    for idxs in groups.values():
        if len(idxs) < 2:
            continue
        box_keys = set(_box_rec_key(all_timers[i].get("box")) for i in idxs)
        if len(box_keys) < 2:
            continue
        group_id += 1
        min_begin = min(all_timers[i]["begin"] for i in idxs)
        for i in idxs:
            all_timers[i]["is_duplicate"] = True
            all_timers[i]["_dup_sort_begin"] = min_begin
            all_timers[i]["_dup_group_id"] = group_id


def _mark_and_sort_combined_timers(all_timers, now_ts):
    _recompute_duplicate_timer_flags(all_timers, now_ts)

    move_done_end = is_finished_rec_at_end_enabled()
    newest_done_first = is_finished_rec_newest_first_enabled()

    def _sort_key(t):
        is_done = _is_finished_or_failed(t, now_ts)
        end_grp = 1 if (move_done_end and is_done) else 0
        if end_grp == 1 and newest_done_first:
            end_v = int(t.get("end") or 0)
            beg_v = int(t.get("begin") or 0)
            primary_ts = end_v if end_v > 0 else beg_v
            return (1, -primary_ts, 1, 0, -beg_v, -end_v, t["name"])
        if t.get("is_duplicate"):
            return (end_grp, t["_dup_sort_begin"], 0, t["_dup_group_id"], t["begin"], t["end"], t["tag"])
        return (end_grp, t["begin"], 1, 0, t["begin"], t["end"], t["name"])

    all_timers.sort(key=_sort_key)


def open_combined_timers(session, initial_select_key=None, **kwargs):
    if is_plugin_disabled():
        session.open(
            MessageBox,
            "Das Plugin ist deaktiviert.\nSie können es unter Entfernte Boxen - Einstellungen wieder aktivieren.",
            MessageBox.TYPE_INFO,
            timeout=5,
        )
        return
    all_timers = []
    offline_boxes = []
    active_boxes = get_active_boxes()

    try:
        auto_cleanup_old_local_timers(session)
        now_loc_ts = int(time.time())
        for lt in fetch_local_timers(session):
            if _is_expired_justplay_timer(lt, now_loc_ts):
                try:
                    _delete_local_timer_raw(session, lt)
                except Exception:
                    pass
            else:
                all_timers.append(lt)
    except Exception:
        pass

    if active_boxes:
        cleanup_days = get_auto_cleanup_days()
        now_fetch_ts = int(time.time())
        cutoff_ts = now_fetch_ts - (cleanup_days * 86400) if cleanup_days > 0 else 0
        results_lock = threading.Lock()
        to_cleanup_bg = []

        def _fetch_one_box(b):
            try:
                b_timers = fetch_remote_timers(b, timeout=2)
                # Okamzita aktualizace cache pro EPG a okno Cim nahrat
                _update_remote_timer_cache_for_box(
                    b, _cache_items_from_remote_timers(b, b_timers)
                )
                keep = []
                expired = []
                for t in b_timers:
                    if _is_expired_justplay_timer(t, now_fetch_ts) or (
                        cleanup_days > 0
                        and _is_finished_or_failed(t, now_fetch_ts)
                        and t["end"] > 0
                        and t["end"] < cutoff_ts
                    ):
                        expired.append(t)
                    else:
                        keep.append(t)
                with results_lock:
                    all_timers.extend(keep)
                    if expired:
                        to_cleanup_bg.append((b, expired))
            except Exception:
                with results_lock:
                    offline_boxes.append(b["name"])

        threads = []
        for box in active_boxes:
            th = threading.Thread(target=_fetch_one_box, args=(box,), daemon=True)
            th.start()
            threads.append(th)

        for th in threads:
            th.join(timeout=2.5)

        # Smazani starych casovacu na pozadi, aby se nebrzdilo otevreni menu
        if to_cleanup_bg:
            def _bg_delete_worker(items_to_del):
                for b, exp_list in items_to_del:
                    for t in exp_list:
                        try:
                            _delete_single_timer_raw(b, t)
                        except Exception:
                            pass

            try:
                threading.Thread(
                    target=_bg_delete_worker, args=(to_cleanup_bg,), daemon=True
                ).start()
            except Exception:
                pass

    # Detekce dublovanych casovacu (2+ prijimace) a razeni pod sebe
    now_ts = int(time.time())
    _mark_and_sort_combined_timers(all_timers, now_ts)
    finished_or_failed = [t for t in all_timers if _is_finished_or_failed(t, now_ts)]

    rows_spec = []
    if not active_boxes:
        rows_spec.append(
            ("BANNER", "OPEN_SETUP", ">>> Keine entfernte Box eingerichtet – Einstellungen öffnen <<<")
        )

    if offline_boxes:
        rows_spec.append(
            ("BANNER", "OFFLINE_INFO", "[!] Nicht erreichbar: %s" % ", ".join(offline_boxes))
        )

    if finished_or_failed:
        rows_spec.append(
            (
                "BANNER",
                "CLEANUP_ALL",
                ">>> ALLE FERTIGEN & FEHLGESCHLAGENEN LÖSCHEN (%d) <<<" % len(finished_or_failed),
            )
        )

    for t in all_timers:
        rows_spec.append(("TIMER", t, ""))

    if not rows_spec:
        rows_spec.append(
            ("BANNER", "OPEN_SETUP", "Keine Timer vorhanden (GELBE Taste = Box-Einstellungen)")
        )

    def on_screen_closed(result):
        if not result:
            return
        cmd, selected = result

        if cmd == "REFRESH_TIMERS":
            open_combined_timers(session)
            return

        if cmd == "OPEN_SETUP" or selected == "OPEN_SETUP":
            open_setup_screen(
                session,
                callback=lambda _saved: (
                    None if is_plugin_disabled() else open_combined_timers(session)
                ),
            )
            return

        if cmd == "CHANGE_END":
            if (
                not isinstance(selected, dict)
                or selected.get("disabled") == "1"
                or selected.get("state") not in ("0", "1", "2")
            ):
                session.openWithCallback(
                    lambda _res: open_combined_timers(session),
                    MessageBox,
                    "Das Ende kann nur bei laufenden oder wartenden Timern geändert werden.",
                    MessageBox.TYPE_INFO,
                    timeout=3,
                )
                return

            t_item = selected
            next_t = _find_next_waiting_timer_on_same_box(t_item, all_timers)
            max_end_ts = (int(next_t["begin"]) - 60) if next_t else None
            next_info = ""
            if next_t:
                try:
                    dt_next = datetime.fromtimestamp(int(next_t["begin"]))
                    next_info = "Nächster wartender Timer auf [%s]: %s (%s)" % (
                        t_item["tag"],
                        dt_next.strftime("%d.%m %H:%M"),
                        next_t["name"],
                    )
                except Exception:
                    next_info = ""

            sel_key_ce = _timer_selection_key(t_item)

            def on_end_changed(new_end_ts):
                if new_end_ts is None:
                    open_combined_timers(session, initial_select_key=sel_key_ce)
                    return
                change_any_timer_end(session, t_item, new_end_ts)

            session.openWithCallback(
                on_end_changed,
                ChangeTimerEndScreen,
                t_item,
                max_end_ts=max_end_ts,
                next_timer_info=next_info,
            )
            return

        if cmd == "ADD_SAME_EPG":
            if isinstance(selected, dict) and selected.get("sref"):
                ev_obj = _SimpleEpgEvent(selected)
                srv_ref = eServiceReference(str(selected["sref"]))
                open_box_selector(
                    session,
                    ev_obj,
                    srv_ref,
                    on_changed_callback=sync_timer_cache_async,
                )
            else:
                open_combined_timers(session)
            return

        if cmd == "PLAY_REC":
            if isinstance(selected, dict):
                sel_key = _timer_selection_key(selected)
                start_timer_recording_playback(
                    session,
                    selected,
                    on_finished=lambda sk=sel_key: open_combined_timers(session, initial_select_key=sk),
                )
            else:
                open_combined_timers(session)
            return

        if cmd == "DELETE_TIMER":
            if isinstance(selected, dict):
                delete_any_timer(session, selected)
            else:
                open_combined_timers(session)
            return

        if cmd == "STOP_REC":
            if not isinstance(selected, dict) or not _is_timer_recording_now(selected):
                open_combined_timers(session)
                return

            t_item = selected

            sel_key_st = _timer_selection_key(t_item)

            def on_confirm_stop(answer):
                if answer:
                    stop_any_timer(session, t_item, delete_after=False)
                else:
                    open_combined_timers(session, initial_select_key=sel_key_st)

            session.openWithCallback(
                on_confirm_stop,
                MessageBox,
                "Aufnahme stoppen?",
                MessageBox.TYPE_YESNO,
            )
            return

        if selected is None:
            return

        if selected == "OFFLINE_INFO":
            open_combined_timers(session)
            return

        if selected == "CLEANUP_ALL":
            now_cl = int(time.time())
            cur_finished = [
                payload
                for rt, payload, _txt in rows_spec
                if rt == "TIMER" and _is_finished_or_failed(payload, now_cl)
            ]
            if not cur_finished:
                open_combined_timers(session)
                return
            confirm_all = (
                "Alle fertigen und fehlgeschlagenen Timer (%d) von allen Boxen löschen?"
                % len(cur_finished)
            )

            def on_confirm_all(answer):
                if answer:
                    cleanup_all_finished_and_failed(session, cur_finished)
                else:
                    open_combined_timers(session)

            session.openWithCallback(
                on_confirm_all, MessageBox, confirm_all, MessageBox.TYPE_YESNO
            )
            return

        if isinstance(selected, dict):
            sel_key = _timer_selection_key(selected)
            start_timer_recording_playback(
                session,
                selected,
                on_finished=lambda sk=sel_key: open_combined_timers(session, initial_select_key=sk),
            )
            return

    legend_parts = ["[%s]=Dieser" % get_local_tag()] + [
        "[%s]=%s" % (b.get("tag", b["name"][:2].upper()), b["name"]) for b in active_boxes
    ]
    title = "Alle Timer: " + "  ".join(legend_parts)
    session.openWithCallback(on_screen_closed, CombinedTimersScreen, title, rows_spec, initial_select_key=initial_select_key)


def timer_menu_entry(menuid, **kwargs):
    if is_plugin_disabled():
        if menuid == "timermenu":
            return [
                ("Entfernte Boxen - Einstellungen", open_setup_screen, "remote_timer_setup", 51),
            ]
        return []
    if menuid == "mainmenu":
        return [("Alle Timer", open_combined_timers, "remote_timer_main", 15)]
    if menuid == "timermenu":
        return [
            ("Alle Timer", open_combined_timers, "remote_timer_select", 50),
            ("Entfernte Boxen - Einstellungen", open_setup_screen, "remote_timer_setup", 51),
        ]
    return []


# --- EPG Hook (tlacitko REC + automaticke znacky v EPG) ---

def _patch_method(cls, method_name):
    if cls is None or not hasattr(cls, method_name):
        return False

    orig_method = getattr(cls, method_name)
    if getattr(orig_method, "_rts_patched", False):
        return True

    def wrapped_timer_action(self, *args, **kwargs):
        if is_plugin_disabled():
            return orig_method(self, *args, **kwargs)

        def refresh_epg_ui():
            try:
                lst = self["list"]
                if hasattr(lst, "l") and lst.l is not None:
                    lst.l.invalidate()
                if hasattr(lst, "instance") and lst.instance is not None:
                    lst.instance.invalidate()
            except Exception:
                pass

        try:
            cur = self["list"].getCurrent()
            if cur and len(cur) >= 2 and cur[0] is not None and cur[1] is not None:
                event, service = cur[0], cur[1]
                open_box_selector(
                    self.session,
                    event,
                    service,
                    local_callback=lambda: orig_method(self, *args, **kwargs),
                    on_changed_callback=refresh_epg_ui,
                )
                return
        except Exception:
            pass
        return orig_method(self, *args, **kwargs)

    wrapped_timer_action._rts_patched = True
    setattr(cls, method_name, wrapped_timer_action)
    return True


def install_epg_hook():
    global _EPG_HOOKED
    if _EPG_HOOKED:
        return

    modules = []
    for mod_name in ("Screens.EpgSelectionBase", "Screens.EpgSelection"):
        try:
            mod = __import__(mod_name, fromlist=["*"])
            modules.append(mod)
        except Exception:
            pass

    class_names = (
        "EPGSelectionBase",
        "EPGSelection",
        "EPGSelectionSingle",
        "EPGSelectionMulti",
        "EPGSelectionGrid",
    )
    method_names = (
        "RecordTimerQuestion",
        "recordTimerQuestion",
        "timerAdd",
        "addTimer",
    )

    patched_any = False
    for mod in modules:
        for cls_name in class_names:
            cls = getattr(mod, cls_name, None)
            if cls is None:
                continue
            for m_name in method_names:
                if _patch_method(cls, m_name):
                    patched_any = True

    if patched_any:
        _EPG_HOOKED = True


def _patch_live_rec_method(cls, method_name):
    if cls is None or not hasattr(cls, method_name):
        return False

    orig_method = getattr(cls, method_name)
    if getattr(orig_method, "_rts_live_patched", False):
        return True

    def wrapped_live_rec(self, *args, **kwargs):
        global _BYPASS_LIVE_REC
        if _BYPASS_LIVE_REC or is_plugin_disabled() or not is_live_rec_selector_enabled():
            return orig_method(self, *args, **kwargs)

        def call_orig():
            global _BYPASS_LIVE_REC
            _BYPASS_LIVE_REC = True
            try:
                return orig_method(self, *args, **kwargs)
            finally:
                _BYPASS_LIVE_REC = False

        try:
            event, service = get_current_live_event(self.session)
            if event is not None and service is not None:
                open_box_selector(
                    self.session,
                    event,
                    service,
                    local_callback=call_orig,
                    allow_stop_go=True,
                )
                return
        except Exception:
            pass
        return call_orig()

    wrapped_live_rec._rts_live_patched = True
    setattr(cls, method_name, wrapped_live_rec)
    return True


_LIVE_RED_HOOKED = False


def _is_infobar_active_screen(infobar_obj):
    try:
        sess = getattr(infobar_obj, "session", None)
        if sess is None:
            return False
        cur_dlg = getattr(sess, "current_dialog", None)
        if cur_dlg is infobar_obj:
            return True
        ib_mod = __import__("Screens.InfoBar", fromlist=["InfoBar"])
        ib_cls = getattr(ib_mod, "InfoBar", None)
        if ib_cls is not None and isinstance(cur_dlg, ib_cls):
            return True
    except Exception:
        return False
    return False


def _attach_red_stream_to_infobar_instance(ib_inst):
    if ib_inst is None or getattr(ib_inst, "_rts_red_inst_patched", False):
        return False

    def _on_live_red():
        if is_plugin_disabled() or not _is_infobar_active_screen(ib_inst):
            return False
        open_remote_stream_box_selector(ib_inst.session)
        return True

    patched_existing = False
    try:
        for key in list(ib_inst.keys()):
            act_map = ib_inst[key]
            if hasattr(act_map, "actions") and isinstance(act_map.actions, dict):
                if "red" in act_map.actions:
                    orig_red_fn = act_map.actions["red"]

                    def _make_wrapped(orig_fn):
                        def _wrapped_red(*args, **kwargs):
                            if _on_live_red():
                                return
                            if callable(orig_fn):
                                return orig_fn(*args, **kwargs)

                        return _wrapped_red

                    act_map.actions["red"] = _make_wrapped(orig_red_fn)
                    patched_existing = True
    except Exception:
        pass

    if not patched_existing:
        try:
            ib_inst["RTSRedStreamActions"] = ActionMap(
                ["ColorActions"],
                {
                    "red": _on_live_red,
                },
                -1,
            )
            patched_existing = True
        except Exception:
            pass

    if patched_existing:
        ib_inst._rts_red_inst_patched = True
    return patched_existing


def install_live_red_stream_hook():
    global _LIVE_RED_HOOKED
    if _LIVE_RED_HOOKED:
        return

    patched_any = False
    try:
        mod = __import__("Screens.InfoBarGenerics", fromlist=["InfoBarRedButton"])
        cls = getattr(mod, "InfoBarRedButton", None)
        if cls is not None:
            for m_name in ("activateRedButton", "redButton"):
                orig_m = getattr(cls, m_name, None)
                if callable(orig_m) and not getattr(orig_m, "_rts_red_patched", False):
                    def _make_cls_wrapper(orig_fn):
                        def _wrapped_cls_red(self, *args, **kwargs):
                            if not is_plugin_disabled() and _is_infobar_active_screen(self):
                                open_remote_stream_box_selector(self.session)
                                return
                            return orig_fn(self, *args, **kwargs)

                        _wrapped_cls_red._rts_red_patched = True
                        return _wrapped_cls_red

                    setattr(cls, m_name, _make_cls_wrapper(orig_m))
                    patched_any = True
    except Exception:
        pass

    try:
        ib_mod = __import__("Screens.InfoBar", fromlist=["InfoBar"])
        ib_cls = getattr(ib_mod, "InfoBar", None)
        if ib_cls is not None:
            orig_ib_init = getattr(ib_cls, "__init__", None)
            if callable(orig_ib_init) and not getattr(orig_ib_init, "_rts_red_init_patched", False):
                def _wrapped_ib_init(self, *args, **kwargs):
                    orig_ib_init(self, *args, **kwargs)
                    _attach_red_stream_to_infobar_instance(self)

                _wrapped_ib_init._rts_red_init_patched = True
                ib_cls.__init__ = _wrapped_ib_init
                patched_any = True

            ib_inst = getattr(ib_cls, "instance", None)
            if ib_inst is not None and _attach_red_stream_to_infobar_instance(ib_inst):
                patched_any = True
    except Exception:
        pass

    if patched_any:
        _LIVE_RED_HOOKED = True


def install_live_rec_hook():
    global _LIVE_REC_HOOKED
    if _LIVE_REC_HOOKED:
        return

    try:
        mod = __import__("Screens.InfoBarGenerics", fromlist=["InfoBarInstantRecord"])
        cls = getattr(mod, "InfoBarInstantRecord", None)
        if cls is None:
            return

        target_methods = ("keyInstantRecord", "instantRecord")
        patched_any = False
        for m_name in target_methods:
            if _patch_live_rec_method(cls, m_name):
                patched_any = True

        # Aktualizace jiz bezici instance InfoBar (vznika pred WHERE_SESSIONSTART)
        try:
            ib_mod = __import__("Screens.InfoBar", fromlist=["InfoBar"])
            ib_cls = getattr(ib_mod, "InfoBar", None)
            ib_inst = getattr(ib_cls, "instance", None) if ib_cls is not None else None
            if ib_inst is not None:
                for m_name in target_methods:
                    bound_wrapped = getattr(ib_inst, m_name, None)
                    if bound_wrapped is None:
                        continue
                    for key in list(ib_inst.keys()):
                        act_map = ib_inst[key]
                        if hasattr(act_map, "actions") and isinstance(act_map.actions, dict):
                            for a_key, a_val in list(act_map.actions.items()):
                                if a_key == m_name or getattr(a_val, "__name__", "") == m_name:
                                    act_map.actions[a_key] = bound_wrapped
        except Exception:
            pass

        if patched_any:
            _LIVE_REC_HOOKED = True
    except Exception:
        pass


def _is_tuner_switch_notification(args, kwargs):
    try:
        parts = []
        for a in args:
            if isinstance(a, str):
                parts.append(a)
        for k in ("text", "message"):
            v = kwargs.get(k)
            if isinstance(v, str):
                parts.append(v)
        if not parts:
            return False
        full_txt = " ".join(parts).lower()
        markers = (
            "uvolnit tuner",
            "přepnuta na nahrávaný",
            "in order to record a timer",
            "switched to the recording service",
            "um einen timer aufzunehmen",
            "auf den aufnahmesender umgeschaltet",
        )
        return any(m in full_txt for m in markers)
    except Exception:
        return False


_TIMER_FILENAME_COMPAT_HOOKED = False


class _TimerFilenameCompatDescriptor(object):
    # Non-data deskriptor: na starsim OpenATV nerusi zapis/cteni self.Filename,
    # na OpenATV 8.0 (kde chybi Filename a je PVRFilename) zabrani padu MovieList.pyc
    def __get__(self, obj, objtype=None):
        if obj is None:
            return self
        try:
            val = getattr(obj, "PVRFilename", "")
            if val is None:
                return ""
            return str(val)
        except Exception:
            return ""


def install_recordtimer_filename_compat_hook():
    global _TIMER_FILENAME_COMPAT_HOOKED
    if _TIMER_FILENAME_COMPAT_HOOKED:
        return
    try:
        mod = __import__("RecordTimer", fromlist=["RecordTimerEntry"])
        cls = getattr(mod, "RecordTimerEntry", None)
        if cls is None:
            return
        if not hasattr(cls, "Filename"):
            cls.Filename = _TimerFilenameCompatDescriptor()
        _TIMER_FILENAME_COMPAT_HOOKED = True
    except Exception:
        pass


def install_notification_timeout_hook():
    global _NOTIF_HOOKED
    if _NOTIF_HOOKED:
        return

    try:
        orig_init = MessageBox.__init__
        if getattr(orig_init, "_rts_timeout_patched", False):
            _NOTIF_HOOKED = True
            return

        def wrapped_init(self, *args, **kwargs):
            try:
                if not is_plugin_disabled() and _is_tuner_switch_notification(args, kwargs):
                    # args: (session, text, type, timeout, ...)
                    if len(args) >= 4:
                        args_list = list(args)
                        args_list[3] = int(TUNER_SWITCH_MSG_TIMEOUT_SEC)
                        args = tuple(args_list)
                    else:
                        kwargs["timeout"] = int(TUNER_SWITCH_MSG_TIMEOUT_SEC)
            except Exception:
                pass
            return orig_init(self, *args, **kwargs)

        wrapped_init._rts_timeout_patched = True
        MessageBox.__init__ = wrapped_init
        _NOTIF_HOOKED = True
    except Exception:
        pass


def _colorize_epg_result(res, color=EPG_MARK_COLOR):
    if not isinstance(res, list) or len(res) < 2:
        return res
    new_res = [res[0]]
    for entry in res[1:]:
        if (
            isinstance(entry, tuple)
            and len(entry) >= 8
            and entry[0] == eListboxPythonMultiContent.TYPE_TEXT
        ):
            lst = list(entry)
            if len(lst) == 8:
                lst.append(color)
                lst.append(color)
            elif len(lst) == 9:
                lst[8] = color
                lst.append(color)
            else:
                lst[8] = color
                lst[9] = color
            new_res.append(tuple(lst))
        else:
            new_res.append(entry)
    return new_res


def _wrap_epg_builder(orig_fn):
    try:
        sig = inspect.signature(orig_fn)
    except Exception:
        return orig_fn

    def wrapped(*args, **kwargs):
        if is_plugin_disabled():
            return orig_fn(*args, **kwargs)
        try:
            bound = sig.bind(*args, **kwargs)
            bound.apply_defaults()
            b_args = bound.arguments

            service = None
            for k in ("service", "srv", "service_ref", "serviceRef", "sref"):
                if k in b_args and b_args[k] is not None:
                    service = b_args[k]
                    break

            name_key = None
            for k in ("eventName", "EventName", "event_name", "name", "title"):
                if k in b_args and isinstance(b_args[k], str):
                    name_key = k
                    break

            if name_key is not None:
                event_id = None
                for k in ("eventId", "event_id", "eit", "id"):
                    if k in b_args and b_args[k] is not None:
                        event_id = b_args[k]
                        break

                begin_time = None
                for k in ("beginTime", "begin_time", "begin", "startTime", "start_time"):
                    if k in b_args and b_args[k] is not None:
                        begin_time = b_args[k]
                        break

                duration = None
                for k in ("duration", "dur", "length"):
                    if k in b_args and b_args[k] is not None:
                        duration = b_args[k]
                        break

                marks = get_epg_marks(service, event_id, begin_time, duration)
                if marks:
                    if not b_args[name_key].startswith(marks):
                        b_args[name_key] = marks + b_args[name_key]
                    res = orig_fn(*bound.args, **bound.kwargs)
                    return _colorize_epg_result(res, EPG_MARK_COLOR)

            event_obj = None
            for k in ("event", "ev", "epgEvent", "epg_event"):
                if k in b_args and b_args[k] is not None and hasattr(b_args[k], "getBeginTime"):
                    event_obj = b_args[k]
                    break

            if event_obj is not None:
                if service is None:
                    service = getattr(event_obj, "service_reference", None)
                ev_id = event_obj.getEventId() if hasattr(event_obj, "getEventId") else 0
                ev_begin = event_obj.getBeginTime()
                ev_dur = event_obj.getDuration() if hasattr(event_obj, "getDuration") else 0
                orig_name = event_obj.getEventName() if hasattr(event_obj, "getEventName") else ""

                marks = get_epg_marks(service, ev_id, ev_begin, ev_dur)
                res = orig_fn(*bound.args, **bound.kwargs)
                if marks and isinstance(res, list):
                    if orig_name and not orig_name.startswith(marks):
                        new_res = []
                        for entry in res:
                            if isinstance(entry, tuple) and orig_name in entry:
                                entry = tuple(
                                    (marks + x if x == orig_name else x) for x in entry
                                )
                            new_res.append(entry)
                        res = new_res
                    return _colorize_epg_result(res, EPG_MARK_COLOR)
                return res
        except Exception:
            pass

        return orig_fn(*args, **kwargs)

    wrapped._rts_marked = True
    return wrapped


def install_epg_list_marks_hook():
    global _EPG_LIST_HOOKED
    if _EPG_LIST_HOOKED:
        return

    patched_any = False
    for mod_name in ("Components.EpgList", "Components.EpgListSingle", "Components.EpgListMulti"):
        try:
            mod = __import__(mod_name, fromlist=["*"])
        except Exception:
            continue

        for cls_name, cls in inspect.getmembers(mod, inspect.isclass):
            if "epg" not in cls_name.lower():
                continue
            for m_name, m_obj in list(cls.__dict__.items()):
                if not m_name.startswith("build"):
                    continue
                if callable(m_obj) and not getattr(m_obj, "_rts_marked", False):
                    setattr(cls, m_name, _wrap_epg_builder(m_obj))
                    patched_any = True

    if patched_any:
        _EPG_LIST_HOOKED = True


def stop_cache_timer():
    global _CACHE_TIMER
    if _CACHE_TIMER is not None:
        try:
            _CACHE_TIMER.stop()
        except Exception:
            pass
        _CACHE_TIMER = None


def start_cache_timer():
    global _CACHE_TIMER
    if is_plugin_disabled():
        stop_cache_timer()
        return
    if _CACHE_TIMER is None:
        try:
            _CACHE_TIMER = eTimer()
            _CACHE_TIMER.callback.append(sync_timer_cache_async)
            _CACHE_TIMER.start(CACHE_REFRESH_SEC * 1000, False)
        except Exception:
            pass




# --- Auto refresh EPG (04:01) & Test refresh EPG za 1 min ---
AUTO_EPG_REFRESH_LOG_PATH = "/etc/enigma2/rt499_epg_refresh.log"
AUTO_EPG_REFRESH_CFG_PATH = "/etc/enigma2/rt499_epg_refresh.json"
AUTO_EPG_REFRESH_LOG_MAX_LINES = 200
AUTO_EPG_REFRESH_MAX_CHANNELS = 12
AUTO_EPG_REFRESH_DWELL_SEC = 120
AUTO_EPG_REFRESH_TEST_DELAY_SEC = 60
_EPG_ALL_TV_REF = "1:7:1:0:0:0:0:0:0:0:(type == 1) || (type == 17) || (type == 22) || (type == 25) || (type == 31) || (type == 134) || (type == 195) ORDER BY name"

_EPG_SETUP_OPEN = False
_EPG_REFRESH_SCHED_TIMER = None
_EPG_REFRESH_TEST_TIMER = None
_EPG_REFRESH_STEP_TIMER = None
_EPG_REFRESH_GUARD_TIMER = None
_EPG_REFRESH_STATE = {
    "running": False,
    "mode": "",
    "last_run_date": "",
    "plan": [],
    "step_idx": 0,
    "started_in_standby": False,
    "orig_sref": "",
    "orig_sname": "",
    "orig_sl_state": None,
    "expected_sref": "",
    "prev_expected_sref": "",
    "switching": False,
    "switch_grace_until": 0.0,
    "nav_hooked": False,
}


def _load_epg_refresh_channels(cfg_path=AUTO_EPG_REFRESH_CFG_PATH):
    # Nacte spolecny seznam vybranych stanic pro refresh EPG (vychozi prazdny, max 12)
    if not os.path.isfile(cfg_path):
        return []
    try:
        with open(cfg_path, "r", encoding="utf-8", errors="ignore") as f:
            raw = json.load(f)
    except Exception:
        return []
    items = raw.get("channels", []) if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
    out = []
    seen = set()
    for it in items:
        if not isinstance(it, dict):
            continue
        sref = str(it.get("sref") or "").strip()
        if not sref:
            continue
        norm = _normalize_sref(sref)
        if not norm or norm in seen:
            continue
        seen.add(norm)
        out.append(
            {
                "sref": sref,
                "name": str(it.get("name") or "").strip() or sref,
                "bq_ref": str(it.get("bq_ref") or "").strip(),
                "bq_name": str(it.get("bq_name") or "").strip(),
            }
        )
        if len(out) >= AUTO_EPG_REFRESH_MAX_CHANNELS:
            break
    return out


def _save_epg_refresh_channels(channels, cfg_path=AUTO_EPG_REFRESH_CFG_PATH):
    # Atomicke ulozeni spolecneho seznamu vybranych stanic (max 12)
    clean = []
    seen = set()
    for it in (channels or []):
        if not isinstance(it, dict):
            continue
        sref = str(it.get("sref") or "").strip()
        if not sref:
            continue
        norm = _normalize_sref(sref)
        if not norm or norm in seen:
            continue
        seen.add(norm)
        clean.append(
            {
                "sref": sref,
                "name": str(it.get("name") or "").strip() or sref,
                "bq_ref": str(it.get("bq_ref") or "").strip(),
                "bq_name": str(it.get("bq_name") or "").strip(),
            }
        )
        if len(clean) >= AUTO_EPG_REFRESH_MAX_CHANNELS:
            break
    try:
        parent = os.path.dirname(cfg_path)
        if parent and not os.path.isdir(parent):
            os.makedirs(parent, exist_ok=True)
        tmp_path = cfg_path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump({"channels": clean}, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, cfg_path)
        return True
    except Exception:
        return False


def _list_local_tv_bouquets(sc=None):
    # Vrati seznam vsech oblibenych TV buketu [(bq_ref, bq_name), ...]; zaloha vsechny TV stanice
    if sc is None:
        try:
            sc = eServiceCenter.getInstance()
        except Exception:
            sc = None
    if sc is None:
        return []

    root_bq = '1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "bouquets.tv" ORDER BY bouquet'
    bouquets = []
    seen_bq = set()
    visited = set()

    def _walk(container_ref, depth=0):
        if depth > 3 or not container_ref or container_ref in visited:
            return
        visited.add(container_ref)
        try:
            blist = sc.list(eServiceReference(container_ref))
            raw = blist.getContent("SN", True) if blist is not None else []
        except Exception:
            raw = []
        for sref_s, sname_s in raw:
            s_str = str(sref_s or "").strip()
            if not s_str:
                continue
            if _is_userbouquet_ref(s_str):
                if s_str in seen_bq:
                    continue
                seen_bq.add(s_str)
                bname = str(sname_s or "").strip()
                if not bname:
                    try:
                        bref_obj = eServiceReference(s_str)
                        binfo = sc.info(bref_obj)
                        if binfo is not None:
                            bname = str(binfo.getName(bref_obj) or "").strip()
                    except Exception:
                        bname = ""
                bouquets.append((s_str, bname or s_str))
            elif s_str.startswith("1:7:") and "from bouquet" in s_str.lower():
                _walk(s_str, depth + 1)

    _walk(root_bq, 0)
    if not bouquets:
        bouquets.append((_EPG_ALL_TV_REF, 'Alle TV-Sender'))
    return bouquets


def _list_bouquet_tv_channels(bq_ref_str, sc=None):
    # Vrati vsechny TV stanice ve zvolenem buketu [(sref, name), ...] bez zbytecneho zatizeni CPU
    if not bq_ref_str:
        return []
    if sc is None:
        try:
            sc = eServiceCenter.getInstance()
        except Exception:
            sc = None
    if sc is None:
        return []
    entries = []
    seen = set()
    try:
        blist = sc.list(eServiceReference(bq_ref_str))
        raw_items = blist.getContent("SN", True) if blist is not None else []
    except Exception:
        raw_items = []
    for sref_s, sname_s in raw_items:
        s_str = str(sref_s or "").strip()
        if not s_str or s_str.startswith("1:64:") or s_str.startswith("1:7:"):
            continue
        norm = _normalize_sref(s_str)
        if not norm or norm in seen:
            continue
        seen.add(norm)
        nm = str(sname_s or "").strip()
        if not nm:
            try:
                sref_obj = eServiceReference(s_str)
                sinfo = sc.info(sref_obj)
                if sinfo is not None:
                    nm = str(sinfo.getName(sref_obj) or "").strip()
            except Exception:
                nm = ""
        entries.append((s_str, nm or s_str))
    return entries


def _append_epg_refresh_log(station_name, log_path=AUTO_EPG_REFRESH_LOG_PATH, now_dt=None):
    try:
        dt = now_dt if now_dt is not None else datetime.now()
        sname = str(station_name or "").strip() or 'Unbekannter Sender'
        line = '%s umgeschaltet auf: %s\\n'.replace("\\n", "\n") % (dt.strftime("%d.%m. %H:%M"), sname)
        lines = []
        if os.path.isfile(log_path):
            try:
                with open(log_path, "r", encoding="utf-8", errors="ignore") as f:
                    lines = f.readlines()
            except Exception:
                lines = []
        lines.append(line)
        if len(lines) > AUTO_EPG_REFRESH_LOG_MAX_LINES:
            lines = lines[-AUTO_EPG_REFRESH_LOG_MAX_LINES:]
        tmp_path = log_path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            f.writelines(lines)
        os.replace(tmp_path, log_path)
    except Exception:
        pass


def _resolve_epg_refresh_plan(cfg_path=AUTO_EPG_REFRESH_CFG_PATH, sc=None):
    # Sestavi plan prepinani ze spolecneho seznamu vybranych stanic (kazda na 2 min = 120 s).
    # Pokud stanice v cilovem buketu na tomto boxu neexistuje, automaticky se preskoci.
    channels = _load_epg_refresh_channels(cfg_path=cfg_path)
    if not channels:
        return []
    local_bouquets = _list_local_tv_bouquets(sc=sc)
    bq_by_ref = {ref: name for ref, name in local_bouquets}
    bq_by_name_exact = {}
    bq_by_name_lower = {}
    for ref, name in local_bouquets:
        if ref == _EPG_ALL_TV_REF:
            continue
        nm = str(name or "").strip()
        if nm:
            bq_by_name_exact.setdefault(nm, ref)
            bq_by_name_lower.setdefault(nm.lower(), ref)

    bq_channels_cache = {}

    def _get_bq_lookup(target_bq_ref):
        if target_bq_ref not in bq_channels_cache:
            ch_list = _list_bouquet_tv_channels(target_bq_ref, sc=sc)
            by_norm = {}
            by_name = {}
            for s_ref, s_nm in ch_list:
                ns = _normalize_sref(s_ref)
                if ns and ns not in by_norm:
                    by_norm[ns] = (s_ref, s_nm)
                ln = str(s_nm or "").strip().lower()
                if ln and ln not in by_name:
                    by_name[ln] = (s_ref, s_nm)
            bq_channels_cache[target_bq_ref] = (by_norm, by_name)
        return bq_channels_cache[target_bq_ref]

    plan = []
    for ch in channels:
        sref_str = str(ch.get("sref") or "").strip()
        if not sref_str:
            continue
        ch_name = str(ch.get("name") or "").strip()
        bq_ref = str(ch.get("bq_ref") or "").strip()
        bq_name = str(ch.get("bq_name") or "").strip()

        resolved_bq = ""
        if bq_ref and bq_ref in bq_by_ref:
            resolved_bq = bq_ref
        elif bq_name:
            resolved_bq = bq_by_name_exact.get(bq_name) or bq_by_name_lower.get(bq_name.lower()) or ""
        elif bq_ref == _EPG_ALL_TV_REF:
            resolved_bq = _EPG_ALL_TV_REF

        if resolved_bq:
            by_norm, by_name = _get_bq_lookup(resolved_bq)
            norm_s = _normalize_sref(sref_str)
            matched = by_norm.get(norm_s)
            if matched is None and ch_name:
                matched = by_name.get(ch_name.lower())
            if matched is None:
                # Stanice v tomto buketu na tomto boxu neexistuje -> preskocit
                continue
            use_sref, use_name = matched
            disp_name = use_name or ch_name or _get_service_name_safe(use_sref) or use_sref
            use_bq = "" if resolved_bq == _EPG_ALL_TV_REF else resolved_bq
            plan.append((disp_name, use_sref, int(AUTO_EPG_REFRESH_DWELL_SEC), use_bq))
        elif not bq_name:
            disp_name = ch_name or _get_service_name_safe(sref_str) or sref_str
            plan.append((disp_name, sref_str, int(AUTO_EPG_REFRESH_DWELL_SEC), ""))
        else:
            # Buket s timto nazvem uz na boxu neexistuje -> preskocit
            continue
    return plan

def _resolve_epg_refresh_channels_with_bq_names(channels=None, sc=None):
    # Doplni nazev buketu (bq_name) u vsech vybranych stanic pred odeslanim na jine boxy
    ch_list = [dict(x) for x in (channels if channels is not None else _load_epg_refresh_channels())]
    if not ch_list:
        return []
    if all(str(ch.get("bq_name") or "").strip() for ch in ch_list):
        return ch_list
    local_bqs = _list_local_tv_bouquets(sc=sc)
    bq_name_by_ref = {ref: str(name or "").strip() for ref, name in local_bqs}
    for ch in ch_list:
        if not str(ch.get("bq_name") or "").strip():
            bref = str(ch.get("bq_ref") or "").strip()
            if bref in bq_name_by_ref:
                ch["bq_name"] = bq_name_by_ref[bref]
    return ch_list


def _apply_synced_epg_refresh_config(in_channels, enable_auto=True, sc=None):
    # Prijme nastaveni Auto refresh EPG ze vzdaleneho boxu (bezi v hlavnim vlakne Enigma2).
    # Kontroluje POUZE existenci buketu se stejnym nazvem; jednotlive stanice se overuji az pri behu
    # a chybejici stanice se automaticky preskoci. Nikdy nesaha na test_epg_refresh.
    if not isinstance(in_channels, list) or not in_channels:
        return {"ok": False, "code": "EMPTY", "err": "No channels"}

    local_bqs = _list_local_tv_bouquets(sc=sc)
    exact_map = {}
    lower_map = {}
    for bq_ref, bq_name in local_bqs:
        if bq_ref == _EPG_ALL_TV_REF:
            continue
        nm = str(bq_name or "").strip()
        if nm:
            exact_map.setdefault(nm, bq_ref)
            lower_map.setdefault(nm.lower(), bq_ref)

    missing_bouquets = []
    mapped_channels = []
    seen_norms = set()

    for item in in_channels:
        if not isinstance(item, dict):
            continue
        sref = str(item.get("sref") or "").strip()
        if not sref:
            continue
        norm = _normalize_sref(sref)
        if not norm or norm in seen_norms:
            continue
        seen_norms.add(norm)
        want_bq_name = str(item.get("bq_name") or "").strip()
        want_bq_ref = str(item.get("bq_ref") or "").strip()

        if want_bq_ref == _EPG_ALL_TV_REF and not want_bq_name:
            matched_ref = _EPG_ALL_TV_REF
        else:
            if not want_bq_name:
                if "???" not in missing_bouquets:
                    missing_bouquets.append("???")
                continue
            matched_ref = exact_map.get(want_bq_name) or lower_map.get(want_bq_name.lower())
            if not matched_ref:
                if want_bq_name not in missing_bouquets:
                    missing_bouquets.append(want_bq_name)
                continue

        mapped_channels.append(
            {
                "sref": sref,
                "name": str(item.get("name") or "").strip() or sref,
                "bq_ref": matched_ref,
                "bq_name": want_bq_name,
            }
        )
        if len(mapped_channels) >= AUTO_EPG_REFRESH_MAX_CHANNELS:
            break

    if missing_bouquets:
        return {"ok": False, "code": "NO_BOUQUET", "missing": missing_bouquets}
    if not mapped_channels:
        return {"ok": False, "code": "EMPTY", "err": "No valid channels"}

    if not _save_epg_refresh_channels(mapped_channels):
        return {"ok": False, "code": "ERR", "err": "Save failed"}

    if enable_auto:
        try:
            cfg = config.plugins.remotetimerselect
            if hasattr(cfg, "auto_epg_refresh"):
                cfg.auto_epg_refresh.value = True
                cfg.auto_epg_refresh.save()
                configfile.save()
        except Exception:
            pass
        try:
            if not is_plugin_disabled():
                _start_auto_epg_refresh_scheduler()
        except Exception:
            pass

    return {"ok": True, "code": "OK", "saved_count": len(mapped_channels)}


def _push_epg_refresh_config_to_peer(target_box, channels, timeout=5.0):
    # Odesle vybrane stanice a zapnuti Auto refresh EPG (Ano) na cilovy box; test nikdy neposila
    url = "http://%s:%d/rt499_sync_epg_refresh" % (target_box["ip"], HDD_DIRS_SYNC_PORT)
    body = json.dumps(
        {
            "channels": list(channels or []),
            "enable_auto": True,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read(32768)
    data = json.loads(raw.decode("utf-8", errors="ignore"))
    if isinstance(data, dict):
        if data.get("ok"):
            return True, "OK", ""
        return False, str(data.get("code") or "ERR"), str(data.get("err") or "")
    return False, "ERR", "Invalid response"



def _has_local_timer_in_window(win_start_ts, win_end_ts, rec_timer=None):
    # Vrati True, pokud prave probiha zaznam nebo je jakykoliv casovac v okne [win_start_ts, win_end_ts]
    if rec_timer is None:
        try:
            nav = None
            if _GLOBAL_SESSION is not None and getattr(_GLOBAL_SESSION, "nav", None) is not None:
                nav = _GLOBAL_SESSION.nav
            if nav is None:
                nav = getattr(NavigationInstance, "instance", None)
            rec_timer = getattr(nav, "RecordTimer", None) if nav is not None else None
        except Exception:
            rec_timer = None
    if rec_timer is None:
        return False
    try:
        for t in list(getattr(rec_timer, "timer_list", [])):
            if getattr(t, "disabled", False):
                continue
            st = str(getattr(t, "state", 0))
            if st == "3":
                continue
            # Aktivni nahravani prave ted
            if st == "2" and (not getattr(t, "justplay", False) or getattr(t, "record_service", None) is not None):
                return True
            if getattr(t, "record_service", None) is not None:
                return True
            tb = int(getattr(t, "begin", 0) or 0)
            te = int(getattr(t, "end", 0) or 0)
            if te <= tb:
                te = tb + 60
            if tb < win_end_ts and te > win_start_ts:
                return True
    except Exception:
        return True
    return False


def _reset_test_epg_refresh_flag():
    # Vrati polozku Test refresh EPG za 1 min vzdy zpet na Ne a ulozi konfiguraci
    try:
        cfg = config.plugins.remotetimerselect
        if hasattr(cfg, "test_epg_refresh") and cfg.test_epg_refresh.value:
            cfg.test_epg_refresh.value = False
            cfg.test_epg_refresh.save()
            configfile.save()
    except Exception:
        pass


def _cancel_test_epg_refresh_countdown():
    global _EPG_REFRESH_TEST_TIMER
    if _EPG_REFRESH_TEST_TIMER is not None:
        try:
            _EPG_REFRESH_TEST_TIMER.stop()
        except Exception:
            pass
        _EPG_REFRESH_TEST_TIMER = None


def _get_epg_refresh_nav_and_sl():
    nav = None
    try:
        if _GLOBAL_SESSION is not None and getattr(_GLOBAL_SESSION, "nav", None) is not None:
            nav = _GLOBAL_SESSION.nav
        if nav is None:
            nav = getattr(NavigationInstance, "instance", None)
    except Exception:
        nav = None
    sl = None
    try:
        from Screens.InfoBar import InfoBar
        ib = getattr(InfoBar, "instance", None)
        sl = getattr(ib, "servicelist", None) if ib is not None else None
    except Exception:
        sl = None
    return nav, sl


def _save_local_servicelist_state(sl):
    state = {"path": [], "root": "", "lastroot": ""}
    if sl is not None:
        try:
            sp = getattr(sl, "servicePath", None)
            if sp:
                state["path"] = [r.toString() for r in sp if hasattr(r, "toString") and r.toString()]
        except Exception:
            pass
        try:
            cur_r = sl.getRoot() if hasattr(sl, "getRoot") else None
            if cur_r is not None and hasattr(cur_r, "toString"):
                state["root"] = cur_r.toString()
        except Exception:
            pass
    try:
        state["lastroot"] = str(getattr(config.tv, "lastroot", None).value or "")
    except Exception:
        pass
    return state


def _restore_local_servicelist_state(sl, nav, saved_state, orig_sref):
    # Obnovi puvodni seznam (buket / vsechny stanice) i puvodni stanici pred spustenim refresh EPG
    restored_via_sl = False
    if sl is not None and isinstance(saved_state, dict):
        try:
            if hasattr(sl, "setModeTv"):
                sl.setModeTv()
            path_list = list(saved_state.get("path") or [])
            root_str = str(saved_state.get("root") or "").strip()
            if not path_list and root_str:
                path_list = [root_str]
            if not path_list and saved_state.get("lastroot"):
                path_list = [p.strip() for p in str(saved_state["lastroot"]).split(";") if p.strip()]
            if path_list:
                if hasattr(sl, "clearPath"):
                    sl.clearPath()
                for p_str in path_list:
                    if hasattr(sl, "enterPath"):
                        sl.enterPath(eServiceReference(p_str))
                if hasattr(sl, "saveRoot"):
                    sl.saveRoot()
            if orig_sref:
                if hasattr(sl, "setCurrentSelection"):
                    sl.setCurrentSelection(eServiceReference(orig_sref))
                if hasattr(sl, "zap"):
                    sl.zap()
                    restored_via_sl = True
        except Exception:
            restored_via_sl = False
    if (not restored_via_sl) and nav is not None and orig_sref:
        try:
            nav.playService(eServiceReference(orig_sref))
        except Exception:
            pass


def _epg_refresh_stop_active_timers_and_hooks():
    global _EPG_REFRESH_STEP_TIMER, _EPG_REFRESH_GUARD_TIMER
    for tm_name in ("_EPG_REFRESH_STEP_TIMER", "_EPG_REFRESH_GUARD_TIMER"):
        tm = globals().get(tm_name)
        if tm is not None:
            try:
                tm.stop()
            except Exception:
                pass
            globals()[tm_name] = None
    if _EPG_REFRESH_STATE.get("nav_hooked"):
        try:
            nav, _sl = _get_epg_refresh_nav_and_sl()
            if nav is not None and hasattr(nav, "event") and _on_epg_refresh_nav_event in nav.event:
                nav.event.remove(_on_epg_refresh_nav_event)
        except Exception:
            pass
        _EPG_REFRESH_STATE["nav_hooked"] = False


def _epg_refresh_abort():
    was_test = (_EPG_REFRESH_STATE.get("mode") == "test")
    _epg_refresh_stop_active_timers_and_hooks()
    _EPG_REFRESH_STATE["running"] = False
    _EPG_REFRESH_STATE["mode"] = ""
    _EPG_REFRESH_STATE["switching"] = False
    _EPG_REFRESH_STATE["expected_sref"] = ""
    _EPG_REFRESH_STATE["prev_expected_sref"] = ""
    _EPG_REFRESH_STATE["plan"] = []
    if was_test:
        _reset_test_epg_refresh_flag()


def _on_epg_refresh_nav_event(ev):
    if not _EPG_REFRESH_STATE.get("running") or _EPG_REFRESH_STATE.get("switching"):
        return
    try:
        from enigma import iPlayableService
        if ev in (iPlayableService.evStart, iPlayableService.evEnd):
            _epg_refresh_check_user_interrupt()
    except Exception:
        pass


def _epg_refresh_check_user_interrupt():
    if not _EPG_REFRESH_STATE.get("running") or _EPG_REFRESH_STATE.get("switching"):
        return
    if is_plugin_disabled():
        _epg_refresh_abort()
        return
    cur_mode = _EPG_REFRESH_STATE.get("mode") or "auto"
    if cur_mode == "auto" and not is_auto_epg_refresh_enabled():
        _epg_refresh_abort()
        return
    if cur_mode == "test" and not is_test_epg_refresh_enabled():
        _epg_refresh_abort()
        return

    # Zmena stavu Standby (uzivatel probudil box nebo ho uspal) -> ihned ukoncit
    if _is_local_in_standby() != bool(_EPG_REFRESH_STATE.get("started_in_standby")):
        _epg_refresh_abort()
        return

    # Pokud zacalo nahravani nebo se blizi novy casovac do 45 s -> ihned ukoncit
    try:
        if get_local_recording_info(_GLOBAL_SESSION)[0] != 0:
            _epg_refresh_abort()
            return
        now_i = int(time.time())
        if _has_local_timer_in_window(now_i, now_i + 45):
            _epg_refresh_abort()
            return
    except Exception:
        pass

    nav, _sl = _get_epg_refresh_nav_and_sl()
    if nav is None:
        _epg_refresh_abort()
        return
    cur_norm = ""
    try:
        cur_ref = nav.getCurrentlyPlayingServiceReference()
        if cur_ref is not None:
            cur_norm = _normalize_sref(cur_ref.toString())
    except Exception:
        cur_norm = ""

    exp_sref = _EPG_REFRESH_STATE.get("expected_sref") or ""
    prev_sref = _EPG_REFRESH_STATE.get("prev_expected_sref") or ""
    if cur_norm and cur_norm == exp_sref:
        _EPG_REFRESH_STATE["switch_grace_until"] = 0.0
        return

    now_m = time.monotonic()
    if now_m < float(_EPG_REFRESH_STATE.get("switch_grace_until") or 0.0):
        # Behem kratke prechodove pauzy povolime jen stary kanal nebo prazdny prechod
        if cur_norm and cur_norm != prev_sref:
            _epg_refresh_abort()
        return

    # Uzivatel prepnul na jinou stanici nebo zastavil prehravani -> okamzite ukoncit cely cyklus
    _epg_refresh_abort()


def _epg_refresh_finish_and_restore():
    if not _EPG_REFRESH_STATE.get("running"):
        return
    was_test = (_EPG_REFRESH_STATE.get("mode") == "test")
    was_auto = (_EPG_REFRESH_STATE.get("mode") == "auto")
    orig_sref = _EPG_REFRESH_STATE.get("orig_sref") or ""
    orig_sname = _EPG_REFRESH_STATE.get("orig_sname") or ""
    orig_sl_state = _EPG_REFRESH_STATE.get("orig_sl_state")
    started_stby = bool(_EPG_REFRESH_STATE.get("started_in_standby"))

    _EPG_REFRESH_STATE["switching"] = True
    _epg_refresh_stop_active_timers_and_hooks()
    _EPG_REFRESH_STATE["running"] = False
    _EPG_REFRESH_STATE["mode"] = ""
    if was_auto:
        try:
            _EPG_REFRESH_STATE["last_ok_date"] = datetime.now().strftime("%Y-%m-%d")
        except Exception:
            pass

    nav, sl = _get_epg_refresh_nav_and_sl()
    try:
        if started_stby and _is_local_in_standby():
            # Ve Standby ciste zastavime tuner, puvodni stanice v inStandby.prev_running_service zustava nedotcena
            if nav is not None:
                nav.stopService()
            if orig_sname or orig_sref:
                _append_epg_refresh_log(orig_sname or _get_service_name_safe(orig_sref))
        elif orig_sref:
            _restore_local_servicelist_state(sl, nav, orig_sl_state, orig_sref)
            _append_epg_refresh_log(orig_sname or _get_service_name_safe(orig_sref))
    except Exception:
        pass
    finally:
        _EPG_REFRESH_STATE["switching"] = False
        _EPG_REFRESH_STATE["expected_sref"] = ""
        _EPG_REFRESH_STATE["prev_expected_sref"] = ""
        _EPG_REFRESH_STATE["plan"] = []
        if was_test:
            _reset_test_epg_refresh_flag()


def _epg_refresh_run_next_step():
    global _EPG_REFRESH_STEP_TIMER
    if _EPG_REFRESH_STEP_TIMER is not None:
        try:
            _EPG_REFRESH_STEP_TIMER.stop()
        except Exception:
            pass
        _EPG_REFRESH_STEP_TIMER = None

    if not _EPG_REFRESH_STATE.get("running"):
        return

    plan = _EPG_REFRESH_STATE.get("plan") or []
    idx = int(_EPG_REFRESH_STATE.get("step_idx") or 0)
    if idx >= len(plan):
        _epg_refresh_finish_and_restore()
        return

    # Posledni kontrola tesne pred prepnutim na dalsi krok
    if idx > 0:
        _epg_refresh_check_user_interrupt()
        if not _EPG_REFRESH_STATE.get("running"):
            return

    disp_name, sref_str, dwell_sec, bq_ref = plan[idx]
    _EPG_REFRESH_STATE["step_idx"] = idx + 1

    nav, sl = _get_epg_refresh_nav_and_sl()
    if nav is None:
        _epg_refresh_abort()
        return

    _EPG_REFRESH_STATE["prev_expected_sref"] = _EPG_REFRESH_STATE.get("expected_sref") or ""
    _EPG_REFRESH_STATE["expected_sref"] = _normalize_sref(sref_str)
    _EPG_REFRESH_STATE["switching"] = True
    _EPG_REFRESH_STATE["switch_grace_until"] = time.monotonic() + 4.0

    tuned_ok = False
    try:
        if _EPG_REFRESH_STATE.get("started_in_standby"):
            # Ve Standby ladime potichu bez zasahu do servicelist a bez probuzeni TV
            nav.playService(eServiceReference(sref_str))
            tuned_ok = True
        else:
            if bq_ref and sl is not None:
                tuned_ok = _sync_servicelist_to_bouquet(sl, bq_ref, sref_str, is_radio=False, do_zap=True)
            if not tuned_ok:
                nav.playService(eServiceReference(sref_str))
                tuned_ok = True
    except Exception:
        tuned_ok = False
    finally:
        _EPG_REFRESH_STATE["switching"] = False

    if not tuned_ok:
        _epg_refresh_run_next_step()
        return

    _append_epg_refresh_log(disp_name)

    try:
        tm = eTimer()
        tm.callback.append(_epg_refresh_run_next_step)
        tm.start(max(1000, int(dwell_sec) * 1000), True)
        _EPG_REFRESH_STEP_TIMER = tm
    except Exception:
        _epg_refresh_abort()


def _start_auto_epg_refresh_cycle(mode="auto"):
    global _EPG_REFRESH_GUARD_TIMER
    if _EPG_SETUP_OPEN:
        if mode == "test":
            _reset_test_epg_refresh_flag()
        return False
    if _EPG_REFRESH_STATE.get("running"):
        if mode == "test":
            _reset_test_epg_refresh_flag()
        return False
    plan = _resolve_epg_refresh_plan()
    if not plan:
        if mode == "test":
            _reset_test_epg_refresh_flag()
        return False

    nav, sl = _get_epg_refresh_nav_and_sl()
    if nav is None:
        if mode == "test":
            _reset_test_epg_refresh_flag()
        return False

    in_stby = _is_local_in_standby()
    orig_sref = ""
    if in_stby:
        try:
            from Screens.Standby import inStandby
            prev_r = getattr(inStandby, "prev_running_service", None)
            if prev_r is not None and hasattr(prev_r, "toString"):
                orig_sref = prev_r.toString()
        except Exception:
            orig_sref = ""
        if not orig_sref:
            try:
                orig_sref = str(getattr(config.tv, "lastservice", None).value or "")
            except Exception:
                orig_sref = ""
    else:
        try:
            cur_r = nav.getCurrentlyPlayingServiceReference()
            if cur_r is not None and hasattr(cur_r, "toString"):
                orig_sref = cur_r.toString()
        except Exception:
            orig_sref = ""

    orig_sname = _get_service_name_safe(orig_sref) if orig_sref else ""
    orig_sl_state = _save_local_servicelist_state(sl)

    _EPG_REFRESH_STATE.update(
        {
            "running": True,
            "mode": str(mode or "auto"),
            "plan": plan,
            "step_idx": 0,
            "started_in_standby": in_stby,
            "orig_sref": orig_sref,
            "orig_sname": orig_sname,
            "orig_sl_state": orig_sl_state,
            "expected_sref": "",
            "prev_expected_sref": _normalize_sref(orig_sref),
            "switching": False,
            "switch_grace_until": 0.0,
        }
    )

    try:
        if hasattr(nav, "event") and _on_epg_refresh_nav_event not in nav.event:
            nav.event.append(_on_epg_refresh_nav_event)
            _EPG_REFRESH_STATE["nav_hooked"] = True
    except Exception:
        _EPG_REFRESH_STATE["nav_hooked"] = False

    try:
        gtm = eTimer()
        gtm.callback.append(_epg_refresh_check_user_interrupt)
        gtm.start(2000, False)
        _EPG_REFRESH_GUARD_TIMER = gtm
    except Exception:
        _EPG_REFRESH_GUARD_TIMER = None

    _epg_refresh_run_next_step()
    return True


def _on_test_epg_refresh_fire():
    _cancel_test_epg_refresh_countdown()
    if _EPG_SETUP_OPEN or is_plugin_disabled() or not is_test_epg_refresh_enabled():
        _reset_test_epg_refresh_flag()
        return
    if _EPG_REFRESH_STATE.get("running"):
        _reset_test_epg_refresh_flag()
        return
    plan = _resolve_epg_refresh_plan()
    if not plan:
        _reset_test_epg_refresh_flag()
        return

    now_i = int(time.time())
    total_dur = len(plan) * AUTO_EPG_REFRESH_DWELL_SEC
    # Ochrana: tesne pred startem testu znovu overime nahravani a naplanovane casovace v celem okne
    if _has_local_timer_in_window(now_i, now_i + total_dur + 60):
        _reset_test_epg_refresh_flag()
        if not _is_local_in_standby():
            sess = _get_active_session()
            if sess is not None:
                try:
                    sess.open(
                        MessageBox,
                        'EPG kann nicht aktualisiert werden - eine Aufnahme ist geplant!!!',
                        MessageBox.TYPE_WARNING,
                        timeout=6,
                    )
                except Exception:
                    pass
        return

    _start_auto_epg_refresh_cycle(mode="test")


def _schedule_test_epg_refresh(delay_sec=AUTO_EPG_REFRESH_TEST_DELAY_SEC):
    global _EPG_REFRESH_TEST_TIMER
    _cancel_test_epg_refresh_countdown()
    if _EPG_SETUP_OPEN or is_plugin_disabled() or not is_test_epg_refresh_enabled():
        return False
    try:
        tm = eTimer()
        tm.callback.append(_on_test_epg_refresh_fire)
        tm.start(max(1000, int(delay_sec) * 1000), True)
        _EPG_REFRESH_TEST_TIMER = tm
        return True
    except Exception:
        _EPG_REFRESH_TEST_TIMER = None
        _reset_test_epg_refresh_flag()
        return False


def _epg_refresh_scheduler_tick():
    if is_plugin_disabled() or not is_auto_epg_refresh_enabled():
        if _EPG_REFRESH_STATE.get("running") and _EPG_REFRESH_STATE.get("mode") == "auto":
            _epg_refresh_abort()
        return
    if _EPG_SETUP_OPEN or _EPG_REFRESH_STATE.get("running"):
        return

    now_dt = datetime.now()
    today_key = now_dt.strftime("%Y-%m-%d")
    is_morning_slot = (now_dt.hour == 4 and now_dt.minute == 1)
    is_retry_slot = (now_dt.hour == 6 and now_dt.minute == 0)
    if not (is_morning_slot or is_retry_slot):
        return

    if is_morning_slot:
        if _EPG_REFRESH_STATE.get("last_run_date") == today_key:
            return
        _EPG_REFRESH_STATE["last_run_date"] = today_key
        slot_h, slot_m = 4, 1
        win_start_h, win_start_m = 4, 0
    else:
        # Opakovani v 06:00 pouze pokud ranni cyklus ve 04:01 nedobehl uspesne do konce
        if _EPG_REFRESH_STATE.get("last_ok_date") == today_key:
            return
        if _EPG_REFRESH_STATE.get("last_retry_date") == today_key:
            return
        _EPG_REFRESH_STATE["last_retry_date"] = today_key
        slot_h, slot_m = 6, 0
        win_start_h, win_start_m = 5, 59

    plan = _resolve_epg_refresh_plan()
    if not plan:
        return

    total_dur = len(plan) * AUTO_EPG_REFRESH_DWELL_SEC
    try:
        win_start = int(now_dt.replace(hour=win_start_h, minute=win_start_m, second=0, microsecond=0).timestamp())
        win_end = int(now_dt.replace(hour=slot_h, minute=slot_m, second=0, microsecond=0).timestamp()) + total_dur + 120
    except Exception:
        now_i = int(time.time())
        win_start = now_i - 60
        win_end = now_i + total_dur + 120

    # Pokud v dynamickem okne existuje casovac nebo bezi REC, cyklus se nezahaji
    if _has_local_timer_in_window(win_start, win_end):
        return

    _start_auto_epg_refresh_cycle(mode="auto")


def _start_auto_epg_refresh_scheduler():
    global _EPG_REFRESH_SCHED_TIMER
    if _EPG_REFRESH_SCHED_TIMER is not None:
        return
    try:
        tm = eTimer()
        tm.callback.append(_epg_refresh_scheduler_tick)
        tm.start(20000, False)
        _EPG_REFRESH_SCHED_TIMER = tm
    except Exception:
        _EPG_REFRESH_SCHED_TIMER = None


def _stop_auto_epg_refresh_scheduler(stop_test=False):
    global _EPG_REFRESH_SCHED_TIMER
    if _EPG_REFRESH_SCHED_TIMER is not None:
        try:
            _EPG_REFRESH_SCHED_TIMER.stop()
        except Exception:
            pass
        _EPG_REFRESH_SCHED_TIMER = None
    if stop_test:
        _cancel_test_epg_refresh_countdown()
    if _EPG_REFRESH_STATE.get("running"):
        if stop_test or _EPG_REFRESH_STATE.get("mode") == "auto":
            _epg_refresh_abort()


def apply_plugin_enabled_state():
    if is_plugin_disabled():
        _stop_auto_epg_refresh_scheduler(stop_test=True)
        stop_box_health_monitor()
        stop_cache_timer()
        stop_hdd_dir_services()
        stop_lan_sync_server()
        uninstall_rec_stats_timer_hook()
        clear_timer_cache()
    else:
        sync_timer_cache_async()
        start_cache_timer()
        start_lan_sync_server()
        start_box_health_monitor()
        install_rec_stats_timer_hook()
        _pull_all_remote_rec_stats_async()
        if is_hdd_folder_picker_enabled():
            start_hdd_dir_services()
        else:
            stop_hdd_dir_services()
        if is_auto_epg_refresh_enabled():
            _start_auto_epg_refresh_scheduler()
        else:
            _stop_auto_epg_refresh_scheduler(stop_test=False)


_SESSION_BOOT_TS = 0
_BOOT_RESUMED_TIMER_CHECK = None


def _stop_boot_resumed_timer_check():
    global _BOOT_RESUMED_TIMER_CHECK
    if _BOOT_RESUMED_TIMER_CHECK is not None:
        try:
            _BOOT_RESUMED_TIMER_CHECK.stop()
        except Exception:
            pass
        _BOOT_RESUMED_TIMER_CHECK = None


def _sync_resumed_infinite_timers_on_boot():
    # Po restartu Enigma2 posune cas zahajeni (begin) pokracujiciho nekonecneho zaznamu na cas restartu
    boot_ts = int(_SESSION_BOOT_TS or 0)
    if boot_ts <= 0:
        return False
    try:
        nav = getattr(NavigationInstance, "instance", None)
        rec_timer = getattr(nav, "RecordTimer", None) if nav is not None else None
        if rec_timer is None:
            return False
        updated_any = False
        for t in list(getattr(rec_timer, "timer_list", [])):
            try:
                if getattr(t, "disabled", False) or getattr(t, "justplay", False):
                    continue
                st_val = int(getattr(t, "state", 0) or 0)
                if st_val not in (1, 2):
                    continue
                b_ts = int(getattr(t, "begin", 0) or 0)
                e_ts = int(getattr(t, "end", 0) or 0)
                if b_ts <= 0 or e_ts <= b_ts:
                    continue
                # Zaznam musel zacit pred touto relaci Enigma2 (tj. prezil restart)
                if b_ts >= (boot_ts - 10):
                    continue
                orig_dur = e_ts - b_ts
                raw_tags = _tags_to_list(getattr(t, "tags", None))
                is_trunc_inf = (
                    (TRUNC_TAG_INF in raw_tags)
                    or (get_truncated_instant_rec_state(None, e_ts) == "INFINITE")
                )
                is_inf = (orig_dur >= 82800) or is_trunc_inf
                if not is_inf:
                    continue

                new_begin = int(boot_ts)
                if is_trunc_inf and e_ts > (new_begin + 60):
                    new_end = int(e_ts)
                    if (new_end - new_begin) < 82800 and TRUNC_TAG_INF not in raw_tags:
                        new_tags = list(raw_tags) + [TRUNC_TAG_INF]
                        if isinstance(getattr(t, "tags", None), str):
                            t.tags = " ".join(new_tags)
                        else:
                            t.tags = new_tags
                else:
                    span = orig_dur if orig_dur >= 82800 else 86400
                    new_end = int(new_begin + span)

                t.begin = int(new_begin)
                t.end = int(new_end)
                updated_any = True
            except Exception:
                continue

        if updated_any:
            try:
                if hasattr(rec_timer, "saveTimer"):
                    rec_timer.saveTimer()
            except Exception:
                pass
            try:
                sync_timer_cache_async()
            except Exception:
                pass
        return updated_any
    except Exception:
        return False


def on_session_start(reason, **kwargs):
    global _GLOBAL_SESSION, _SESSION_BOOT_TS, _BOOT_RESUMED_TIMER_CHECK
    if reason == 0:
        _SESSION_BOOT_TS = int(time.time())
        if kwargs.get("session") is not None:
            _GLOBAL_SESSION = kwargs.get("session")
        install_epg_hook()
        install_live_rec_hook()
        install_live_red_stream_hook()
        install_epg_list_marks_hook()
        install_notification_timeout_hook()
        install_recordtimer_filename_compat_hook()
        _sync_resumed_infinite_timers_on_boot()
        _stop_boot_resumed_timer_check()
        try:
            def _delayed_boot_timer_sync():
                global _BOOT_RESUMED_TIMER_CHECK
                _BOOT_RESUMED_TIMER_CHECK = None
                _sync_resumed_infinite_timers_on_boot()

            _BOOT_RESUMED_TIMER_CHECK = eTimer()
            _BOOT_RESUMED_TIMER_CHECK.callback.append(_delayed_boot_timer_sync)
            _BOOT_RESUMED_TIMER_CHECK.start(3000, True)
        except Exception:
            _BOOT_RESUMED_TIMER_CHECK = None
        _reset_test_epg_refresh_flag()
        _flush_pending_silent_mail()
        _start_update_restart_watcher()
        apply_plugin_enabled_state()
    elif reason == 1:
        _GLOBAL_SESSION = None
        _stop_auto_epg_refresh_scheduler(stop_test=True)
        _stop_update_restart_watcher()
        _stop_boot_resumed_timer_check()
        _cleanup_free_hdd_toast()
        stop_box_health_monitor()
        stop_cache_timer()
        stop_hdd_dir_services()
        stop_lan_sync_server()
        uninstall_rec_stats_timer_hook()


def get_current_live_event(session):
    srv_ref = session.nav.getCurrentlyPlayingServiceReference()
    cur_srv = session.nav.getCurrentService()
    event = None
    if cur_srv:
        info = cur_srv.info()
        if info:
            event = info.getEvent(0)
    return event, srv_ref


def eventinfo(session, selectedevent=None, service=None, event=None, **kwargs):
    if is_plugin_disabled():
        session.open(
            MessageBox,
            "Das Plugin ist deaktiviert.\nSie können es unter Entfernte Boxen - Einstellungen wieder aktivieren.",
            MessageBox.TYPE_INFO,
            timeout=5,
        )
        return
    if selectedevent is not None:
        if isinstance(selectedevent, (tuple, list)) and len(selectedevent) >= 2:
            event = selectedevent[0]
            service = selectedevent[1]
        else:
            event = selectedevent

    if event is None or service is None:
        live_event, live_srv = get_current_live_event(session)
        if event is None:
            event = live_event
        if service is None:
            service = live_srv

    open_box_selector(session, event, service)


def main_extension(session, **kwargs):
    if is_plugin_disabled():
        session.open(
            MessageBox,
            "Das Plugin ist deaktiviert.\nSie können es unter Entfernte Boxen - Einstellungen wieder aktivieren.",
            MessageBox.TYPE_INFO,
            timeout=5,
        )
        return
    event, service = get_current_live_event(session)
    open_box_selector(session, event, service, allow_stop_go=True)


def Plugins(**kwargs):
    return [
        PluginDescriptor(
            where=PluginDescriptor.WHERE_SESSIONSTART,
            fnc=on_session_start,
        ),
        PluginDescriptor(
            name="Alle Timer",
            description="Gesamtübersicht aller Timer von allen Boxen",
            where=PluginDescriptor.WHERE_MENU,
            fnc=timer_menu_entry,
            needsRestart=False,
        ),
        PluginDescriptor(
            name="Remote-Aufnahme",
            description="Timer auf einer entfernten Box hinzufügen",
            where=PluginDescriptor.WHERE_EVENTINFO,
            fnc=eventinfo,
            needsRestart=False,
        ),
        PluginDescriptor(
            name="Remote-Aufnahme",
            description="Aktuelle Sendung auf einer entfernten Box aufnehmen",
            where=PluginDescriptor.WHERE_EXTENSIONSMENU,
            fnc=main_extension,
            needsRestart=False,
        ),
        PluginDescriptor(
            name="Alle Timer",
            description="Gesamtübersicht und Löschen von Timern aller Boxen",
            where=[
                PluginDescriptor.WHERE_EXTENSIONSMENU,
                PluginDescriptor.WHERE_PLUGINMENU,
            ],
            fnc=open_combined_timers,
            needsRestart=False,
        ),
        PluginDescriptor(
            name="Entfernte Boxen - Einstellungen",
            description="Konfiguration von IP-Adressen und Kennungen entfernter Boxen",
            where=PluginDescriptor.WHERE_PLUGINMENU,
            fnc=open_setup_screen,
            needsRestart=False,
        ),
    ]