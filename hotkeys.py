"""Keyboard handling for calendar and day views.

Key tables live at module level; each view dispatches through
handle_calendar / handle_day. Letter keys are case-insensitive, so
uppercase HJKL etc. behave like their lowercase counterparts.
"""

import calendar as cal_module
import copy
import curses
import sys
from datetime import date, timedelta

from tracker_data import SaveError, load_day, load_defaults, save_day, save_defaults
from ui_dialogs import (
    confirm_delete_entry_dialog, confirm_delete_note_dialog, entry_dialog,
    form_dialog, note_dialog, notes_list_dialog,
)

ESC = 27
ENTER_KEYS = (10, 13, curses.KEY_ENTER)
UNDO_LIMIT = 50

# Movement keys -> day offset applied to app.focus.
NAV_DELTAS = {
    curses.KEY_LEFT: -1,
    curses.KEY_RIGHT: 1,
    curses.KEY_UP: -7,
    curses.KEY_DOWN: 7,
    ord("h"): -1,
    ord("l"): 1,
    ord("k"): -7,
    ord("j"): 7,
}


def _norm(key):
    """Fold printable ASCII letters to lowercase; leave other keys intact."""
    if 32 <= key < 127:
        return ord(chr(key).lower())
    return key


def _show_defaults(app):
    """Open a dialog to set global pay per hour, evening bonus, and night bonus."""
    defaults = load_defaults()
    pay = _as_form_str(defaults.get("pay_per_hour"))
    ev = _as_form_str(defaults.get("evening_bonus"))
    nt = _as_form_str(defaults.get("night_bonus"))

    # simple form dialog with 3 fields
    fields = [
        {"key": "pay", "label": "Pay €/h", "value": pay,
         "validator": _validate_pay, "maxlen": 10},
        {"key": "evening", "label": "Evening bonus €/h (18-00)", "value": ev,
         "validator": _validate_pay, "maxlen": 10},
        {"key": "night", "label": "Night bonus €/h (00-06)", "value": nt,
         "validator": _validate_pay, "maxlen": 10},
    ]
    res = form_dialog(app, "DEFAULTS", fields,
                      default_hint="Leave empty to set 0")
    if res is None:
        return
    # save the new values to the global defaults
    previous = copy.deepcopy(defaults)
    defaults["pay_per_hour"] = res.get("pay") if res.get("pay") is not None else 0.0
    defaults["evening_bonus"] = res.get("evening") if res.get("evening") is not None else 0.0
    defaults["night_bonus"] = res.get("night") if res.get("night") is not None else 0.0
    if save_defaults(defaults):
        _record_undo(app, None, previous)
        app.status = "defaults saved"
    else:
        app.status = "save failed"


def _as_form_str(v):
    """Coerce a stored setting (None/number/str) to a display string."""
    if v is None:
        return ""
    if isinstance(v, str):
        return v
    return str(v)


def _validate_pay(s):
    """Return float if valid positive number, else None."""
    if not isinstance(s, str):
        # If already a number (int or float from old saved data), accept it
        if isinstance(s, (int, float)):
            if s < 0:
                return "Must be non-negative"
            return float(s)
        return None  # reject other types
    s = s.strip()
    if s == "":
        return 0.0  # empty = 0
    try:
        v = float(s.replace(",", "."))
        if v < 0:
            return "Must be non-negative"
        return v
    except ValueError:
        return "Invalid number"


# ---------------------------------------------------------------------------
# Calendar actions
# ---------------------------------------------------------------------------

def _prev_month(app):
    app._shift_month(-1)
    app.note_sel = 0
    app.status = app.focus.strftime("%B %Y")


def _next_month(app):
    app._shift_month(1)
    app.note_sel = 0
    app.status = app.focus.strftime("%B %Y")


def _open_day(app):
    app.mode = "day"
    app.day_sel = 0
    app.status = ""


def _goto_today(app):
    app.focus = date.today()
    app.note_sel = 0
    app.status = "jumped to today"


def _month_notes(app):
    """(date, note) pairs for days in the displayed month that have notes."""
    year, month = app.focus.year, app.focus.month
    last = cal_module.monthrange(year, month)[1]
    found = []
    for day in range(1, last + 1):
        d = date(year, month, day)
        for text in load_day(d)["notes"]:
            found.append((d, text))
    return found


def _undo(app):
    if not app.undo_stack:
        app.status = "nothing to undo"
        return
    when, previous = app.undo_stack.pop()
    try:
        if when is None:
            save_defaults(previous)
        else:
            save_day(when, previous)
    except SaveError as exc:
        app.undo_stack.append((when, previous))
        app.status = f"save failed: {exc}"
        return
    app.focus = when
    app.status = f"reverted last change on {when.isoformat()}"


def _open_notes(app):
    notes = _month_notes(app)
    if not notes:
        app.status = "no notes this month"
        return
    chosen = notes_list_dialog(app, notes, app.focus.strftime("%B %Y"))
    if chosen is None:
        app.status = ""
        return
    app.focus = chosen
    app.status = f"jumped to {chosen.isoformat()}"


CALENDAR_ACTIONS = {
    ord("["): _prev_month,
    ord("p"): _prev_month,
    ord("]"): _next_month,
    ord("n"): _open_notes,
    ord("t"): _goto_today,
    ord("r"): _undo,
    ord("d"): _show_defaults,
}


# ---------------------------------------------------------------------------
# Day actions
# ---------------------------------------------------------------------------

def _back_to_calendar(app):
    app.mode = "calendar"
    app.day_sel = 0
    app.status = ""


def _save(app, data):
    """Persist a day, reporting write failures in the status line."""
    try:
        save_day(app.focus, data)
        return True
    except SaveError as exc:
        app.status = f"save failed: {exc}"
        return False


def _record_undo(app, when, snapshot):
    """Push a pre-mutation snapshot after a successful save."""
    app.undo_stack.append((when, snapshot))
    if len(app.undo_stack) > UNDO_LIMIT:
        del app.undo_stack[:-UNDO_LIMIT]


def _clamp_sel(app, data):
    """Keep the day-view selection inside entries + notes."""
    total = len(data["entries"]) + len(data["notes"])
    app.day_sel = max(0, min(app.day_sel, total - 1)) if total else 0


def _move_sel(app, delta):
    """Move the day-view selection across entries and notes."""
    data = load_day(app.focus)
    total = len(data["entries"]) + len(data["notes"])
    if not total:
        app.day_sel = 0
        app.status = ""
        return
    cur = max(0, min(app.day_sel, total - 1))
    app.day_sel = max(0, min(total - 1, cur + delta))
    app.status = ""


def _selected(app, data):
    """(kind, index, value) for the selected item, or None on an empty day."""
    entries = data["entries"]
    notes = data["notes"]
    total = len(entries) + len(notes)
    if not total:
        return None
    idx = max(0, min(app.day_sel, total - 1))
    app.day_sel = idx
    if idx < len(entries):
        return ("entry", idx, entries[idx])
    return ("note", idx - len(entries), notes[idx - len(entries)])


def _add_entry(app):
    res = entry_dialog(app, "ADD ENTRY")
    if not res:
        return
    data = load_day(app.focus)
    previous = copy.deepcopy(data)
    data["entries"].append({"start": res["start"], "end": res["end"]})
    if _save(app, data):
        _record_undo(app, app.focus, previous)
        app.day_sel = len(data["entries"]) - 1
        app.status = f"added {res['start']} - {res['end']}"


def _edit_selected(app):
    data = load_day(app.focus)
    target = _selected(app, data)
    if target is None:
        app.status = "nothing to edit"
        return
    kind, idx, item = target
    previous = copy.deepcopy(data)
    if kind == "entry":
        res = entry_dialog(app, "EDIT ENTRY",
                           start=item.get("start", ""),
                           end=item.get("end", ""))
        if not res:
            return
        item.update({"start": res["start"], "end": res["end"]})
        status = f"updated entry {idx + 1}"
    else:
        res = note_dialog(app, "EDIT NOTE", value=item)
        if not res:
            return
        data["notes"][idx] = res["note"]
        status = "updated note"
    if _save(app, data):
        _record_undo(app, app.focus, previous)
        app.status = status


def _delete_selected(app):
    data = load_day(app.focus)
    target = _selected(app, data)
    if target is None:
        app.status = "nothing to delete"
        return
    kind, idx, item = target
    if kind == "note":
        if not confirm_delete_note_dialog(app, item):
            app.status = "delete cancelled"
            return
        previous = copy.deepcopy(data)
        data["notes"].pop(idx)
        if _save(app, data):
            _record_undo(app, app.focus, previous)
            _clamp_sel(app, data)
            app.status = "deleted note"
        return
    if not confirm_delete_entry_dialog(app, item):
        app.status = "delete cancelled"
        return
    start = item.get("start") or "--:--"
    end = item.get("end") or "--:--"
    previous = copy.deepcopy(data)
    data["entries"].pop(idx)
    if _save(app, data):
        _record_undo(app, app.focus, previous)
        _clamp_sel(app, data)
        app.status = f"deleted entry {idx + 1} ({start} - {end})"


def _set_label(app):
    """Set a label on the selected entry."""
    data = load_day(app.focus)
    target = _selected(app, data)
    if target is None:
        app.status = "nothing to label"
        return
    kind, idx, item = target
    if kind != "entry":
        app.status = "selection is not an entry"
        return
    res = note_dialog(app, "SET LABEL", value=item.get("label") or "")
    if not res:
        return
    previous = copy.deepcopy(data)
    item["label"] = res["note"]
    if _save(app, data):
        _record_undo(app, app.focus, previous)
        app.status = f"labeled entry {idx + 1}"
    else:
        app.status = "save failed"


def _add_note(app):
    res = note_dialog(app)
    if not res:
        return
    data = load_day(app.focus)
    previous = copy.deepcopy(data)
    data["notes"].append(res["note"])
    if _save(app, data):
        _record_undo(app, app.focus, previous)
        app.day_sel = len(data["entries"]) + len(data["notes"]) - 1
        app.status = "note saved"


DAY_ACTIONS = {
    ord("a"): _add_entry,
    ord("e"): _edit_selected,
    ord("d"): _delete_selected,
    ord("n"): _add_note,
    ord("r"): _undo,
    ord("l"): _set_label,
}


# ---------------------------------------------------------------------------
# Entry points
# ---------------------------------------------------------------------------

def handle_key(app, key):
    if app.mode == "calendar":
        handle_calendar(app, key)
    else:
        handle_day(app, key)


def handle_calendar(app, key):
    k = _norm(key)
    if k in (ord("q"), ESC):
        sys.exit(0)
    delta = NAV_DELTAS.get(k)
    if delta is not None:
        app.focus += timedelta(days=delta)
        app.status = app.focus.isoformat()
        return
    if k in ENTER_KEYS:
        _open_day(app)
        return
    action = CALENDAR_ACTIONS.get(k)
    if action is not None:
        action(app)


def handle_day(app, key):
    k = _norm(key)
    if k == ord("q"):
        sys.exit(0)
    if k in (ESC, ord("b")):
        _back_to_calendar(app)
        return
    if k in (curses.KEY_UP, ord("k")):
        _move_sel(app, -1)
        return
    if k in (curses.KEY_DOWN, ord("j")):
        _move_sel(app, 1)
        return
    action = DAY_ACTIONS.get(k)
    if action is not None:
        action(app)
