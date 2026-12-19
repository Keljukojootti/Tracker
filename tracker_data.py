"""Data layer for Work Time Tracker.

Per-day JSON files stored in ./data/ next to the app (Git-safe, no shared paths).
Malformed files are quarantined as *.corrupt instead of being silently dropped.
"""

import json
import os

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(APP_DIR, "data")


class SaveError(Exception):
    """Raised when a day file could not be written."""


def _data_path(d):
    """Path for a date object."""
    return os.path.join(DATA_DIR, f"{d.year:04d}-{d.month:02d}-{d.day:02d}.json")


def _empty_day():
    return {"entries": [], "notes": []}


def _normalize(data):
    """Coerce a decoded JSON value into the canonical day shape."""
    if not isinstance(data, dict):
        raise ValueError("day file is not a JSON object")
    entries = data.get("entries", [])
    if not isinstance(entries, list):
        entries = []
    clean = []
    for e in entries:
        if isinstance(e, dict):
            ne = {
                "start": str(e.get("start", "")),
                "end": str(e.get("end", "")),
            }
            if e.get("label") is not None:
                ne["label"] = str(e["label"])
            clean.append(ne)
    raw_notes = data.get("notes", [])
    if isinstance(raw_notes, str):
        raw_notes = [raw_notes] if raw_notes.strip() else []
    if not isinstance(raw_notes, list):
        raw_notes = []
    notes = [n.strip() for n in raw_notes if isinstance(n, str) and n.strip()]
    # Per-day pay/bonus settings are gone: they are global defaults
    # (see load_defaults / save_defaults).
    return {"entries": clean, "notes": notes}


def _quarantine(path):
    """Move an unreadable day file aside so the next save can't destroy it."""
    try:
        os.replace(path, path + ".corrupt")
    except OSError:
        pass


def load_day(d):
    path = _data_path(d)
    try:
        with open(path, "r", encoding="utf-8") as f:
            return _normalize(json.load(f))
    except FileNotFoundError:
        return _empty_day()
    except (OSError, ValueError):
        _quarantine(path)
        return _empty_day()


def save_day(d, data):
    """Atomically write a day file as UTF-8 JSON."""
    path = _data_path(d)
    tmp = path + ".tmp"
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(_normalize(data), f, indent=2, ensure_ascii=False)
            f.write("\n")
        os.replace(tmp, path)
    except OSError as exc:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise SaveError(str(exc)) from exc


DEFAULTS_PATH = os.path.join(DATA_DIR, "defaults.json")


def _empty_defaults():
    return {"pay_per_hour": None, "evening_bonus": None, "night_bonus": None}


def load_defaults():
    """Global pay/bonus defaults (None means ignored)."""
    try:
        with open(DEFAULTS_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("defaults file is not a JSON object")

        def _num(v):
            if isinstance(v, (int, float)):
                return float(v)
            if isinstance(v, str):
                try:
                    return float(v.replace(",", "."))
                except ValueError:
                    return 0.0
            return 0.0

        return {
            "pay_per_hour": _num(data.get("pay_per_hour")),
            "evening_bonus": _num(data.get("evening_bonus")),
            "night_bonus": _num(data.get("night_bonus")),
        }
    except (FileNotFoundError, OSError, ValueError):
        return _empty_defaults()


def save_defaults(data):
    """Atomically write the global defaults."""
    path = DEFAULTS_PATH
    tmp = path + ".tmp"
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.write("\n")
        os.replace(tmp, path)
    except OSError as exc:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise SaveError(str(exc)) from exc


def _entry_minutes(start, end):
    """Minutes between two HH:MM strings; overnight shifts wrap past midnight."""
    try:
        sh, sm = map(int, start.split(":"))
        eh, em = map(int, end.split(":"))
        s = sh * 60 + sm
        en = eh * 60 + em
        if en == s:
            return 0
        if en < s:
            en += 24 * 60
        return en - s
    except (ValueError, AttributeError):
        return 0


def entry_hours(start, end):
    """Hours between two HH:MM strings; handles overnight shifts."""
    return round(_entry_minutes(start, end) / 60.0, 2)


def total_hours(entries):
    """Sum hours over a day's entries, rounding once at the end."""
    minutes = sum(
        _entry_minutes(str(e.get("start", "")), str(e.get("end", "")))
        for e in entries if isinstance(e, dict)
    )
    return round(minutes / 60.0, 2)


def parse_hhmm(s):
    """Validate/normalize HH:MM -> 'HH:MM' or None."""
    s = (s or "").strip()
    if ":" not in s:
        return None
    parts = s.split(":")
    if len(parts) != 2:
        return None
    if not all(p.isascii() and p.isdigit() for p in parts):
        return None
    hh, mm = int(parts[0]), int(parts[1])
    if not (0 <= hh < 24 and 0 <= mm < 60):
        return None
    return f"{hh:02d}:{mm:02d}"


def fmt_hours(h):
    """Compact hours display, e.g. 8 -> '8h', 8.5 -> '8.5h'."""
    if h == int(h):
        return f"{int(h)}h"
    return f"{h:g}h"


def _minutes_in_range(start_str, end_str, range_start_h, range_end_h):
    """How many minutes of the shift fall within [range_start_h, range_end_h).
    Overnight shifts (end < start) wrap past midnight.
    Returns minutes (int)."""
    try:
        sh, sm = map(int, start_str.split(":"))
        eh, em = map(int, end_str.split(":"))
    except (ValueError, AttributeError):
        return 0
    s = sh * 60 + sm
    en = eh * 60 + em
    if en == s:
        return 0
    MINUTES_PER_DAY = 24 * 60
    # Duration of the shift in minutes (always positive, may wrap midnight)
    duration = en - s if en > s else MINUTES_PER_DAY - s + en
    # Range start/end in minutes from midnight
    r_start = range_start_h * 60
    r_end = range_end_h * 60
    # Compute overlap between shift [s, s+duration) and range [r_start, r_end)
    # by checking the range shifted by 0 and 24h (covers all alignments)
    overlap = 0
    for shift_offset in (0, MINUTES_PER_DAY):
        r_window_start = r_start + shift_offset
        r_window_end = r_end + shift_offset
        os_ = max(s, r_window_start)
        oe_ = min(s + duration, r_window_end)
        if oe_ > os_:
            overlap += oe_ - os_
    return overlap
def calculate_pay(entries, pay_per_hour, evening_bonus, night_bonus):
    """Return total estimated income (float euros) for the given entries.

    - pay_per_hour: €/h or None (ignored)
    - evening_bonus: €/h for 18:00-00:00 or None (ignored)
    - night_bonus: €/h for 00:00-06:00 or None (ignored)
    pay_per_hour is applied to the total worked hours (all minutes).
    Bonuses are applied to their band minutes on top.
    """
    def _num(v):
        if isinstance(v, (int, float)):
            return float(v)
        if isinstance(v, str):
            try:
                return float(v.replace(",", "."))
            except ValueError:
                return None
        return None

    pay_per_hour = _num(pay_per_hour)
    evening_bonus = _num(evening_bonus)
    night_bonus = _num(night_bonus)
    if pay_per_hour is None and evening_bonus is None and night_bonus is None:
        return 0.0
    total = 0.0
    for e in entries:
        if not isinstance(e, dict):
            continue
        start = e.get("start") or ""
        end = e.get("end") or ""
        if not start or not end:
            continue
        # night minutes (00:00-06:00)
        n_min = _minutes_in_range(start, end, 0, 6)
        # evening minutes (18:00-24:00)
        e_min = _minutes_in_range(start, end, 18, 24)
        # total worked minutes (all of them)
        total_min = _entry_minutes(start, end)

        if pay_per_hour is not None and total_min > 0:
            total += total_min / 60.0 * pay_per_hour
        if night_bonus is not None and n_min > 0:
            total += n_min / 60.0 * night_bonus
        if evening_bonus is not None and e_min > 0:
            total += e_min / 60.0 * evening_bonus
    return round(total, 2)
