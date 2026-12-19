"""Day view for Work Time Tracker."""

import curses
import textwrap
from datetime import date

from tracker_data import entry_hours, fmt_hours, load_day, total_hours
from ui_common import (
    BL, BR, C_ACCENT, C_FOCUS, C_HOURS, C_NOTE, C_TITLE, HZ, LT, RT, TL, TR, VT,
)

MIN_BOX_W = 46


def _ellipsis(text, width):
    """Trim text to width, ending with an ellipsis when it doesn't fit."""
    if width <= 0:
        return ""
    if len(text) <= width:
        return text
    if width == 1:
        return "…"
    return text[: width - 1].rstrip() + "…"


def _border(app, y, x0, box_w, left, right):
    app._safe_addstr(y, x0, left + HZ * max(0, box_w - 2) + right,
                     curses.color_pair(C_ACCENT))


def _row(app, y, x0, box_w, text, attr=0):
    """Draw one padded interior row of the box."""
    inner = max(0, box_w - 2)
    app._safe_addstr(y, x0, VT, curses.color_pair(C_ACCENT))
    app._safe_addstr(y, x0 + 1, text[:inner].ljust(inner), attr)
    app._safe_addstr(y, x0 + box_w - 1, VT, curses.color_pair(C_ACCENT))


def draw_day(app):
    h, w = app.stdscr.getmaxyx()
    d = app.focus
    data = load_day(d)
    entries = data["entries"]
    notes = data["notes"]
    n = len(entries)
    m = len(notes)
    total = n + m
    sel = max(0, min(app.day_sel, total - 1)) if total else 0
    app.day_sel = sel
    tot = total_hours(entries)
    acc = curses.color_pair(C_ACCENT)
    focus_attr = curses.color_pair(C_FOCUS) | curses.A_BOLD

    # Header: app name + weekday/date, tagged when it's today.
    today = "  ·  TODAY" if d == date.today() else ""
    title = f"  WORK TIME TRACKER  ·  {d.strftime('%A')} {d.isoformat()}{today}  "
    app._safe_addstr(0, 0, " " * max(0, w - 1), curses.color_pair(C_TITLE))
    app._safe_addstr(0, max(0, (w - len(title)) // 2), title,
                     curses.color_pair(C_TITLE) | curses.A_BOLD)

    # Column widths: entry number and right-aligned duration.
    iw = max(2, len(str(n)))
    durs = [fmt_hours(entry_hours(e.get("start") or "", e.get("end") or ""))
            for e in entries]
    dw = max([4] + [len(s) for s in durs])

    body_w = 1 + iw + 2 + 5 + 3 + 5 + 2 + dw + 1
    box_w = min(max(0, w - 4), max(MIN_BOX_W, body_w))
    inner = max(0, box_w - 2)
    x0 = max(0, (w - box_w) // 2)

    # Totals row: hours on the left, entry count on the right.
    total_txt = f" Total hours: {fmt_hours(tot)}"
    count_txt = f"{n} {'entry' if n == 1 else 'entries'} "
    y = 3
    _border(app, y, x0, box_w, TL, TR)
    y += 1

    _row(app, y, x0, box_w, "")
    app._safe_addstr(y, x0 + 1, total_txt[:inner],
                     curses.color_pair(C_HOURS) | curses.A_BOLD)
    if inner >= len(total_txt) + len(count_txt) + 1:
        app._safe_addstr(y, x0 + 1 + inner - len(count_txt), count_txt,
                         curses.A_DIM)
    y += 1

    _border(app, y, x0, box_w, LT, RT)
    y += 1

    if n == 0:
        _row(app, y, x0, box_w, "")
        y += 1
        _row(app, y, x0, box_w, "No entries yet".center(inner),
             curses.A_DIM | curses.A_BOLD)
        y += 1
        _row(app, y, x0, box_w, "press  a  to add your first entry".center(inner),
             acc | curses.A_DIM)
        y += 1
    else:
        for i, e in enumerate(entries, 1):
            start = e.get("start") or "--:--"
            end = e.get("end") or "--:--"
            dur = durs[i - 1]
            head = f" {i:>{iw}}. {start} - {end}"
            if e.get("label"):
                head += f"  [{e['label']}]"
            row_attr = focus_attr if i - 1 == sel else 0
            if inner >= len(head) + dw + 2:
                _row(app, y, x0, box_w, head, row_attr)
                app._safe_addstr(y, x0 + 1 + inner - dw - 1, dur.rjust(dw),
                                 curses.color_pair(C_HOURS) | curses.A_BOLD)
            else:
                _row(app, y, x0, box_w, f"{head} {dur}", row_attr)
                app._safe_addstr(y, x0 + 1 + inner - len(dur) - 1, dur,
                                 curses.color_pair(C_HOURS) | curses.A_BOLD)
            y += 1

    _border(app, y, x0, box_w, BL, BR)

    # Notes: each note displayed on its own line below the box.
    if notes:
        ny = y + 2  # blank row under the box, then the header
        app._safe_addstr(ny, x0, " Notes",
                         curses.color_pair(C_NOTE) | curses.A_BOLD)
        avail = max(0, (h - 1) - (ny + 1))
        # Draw notes, clipped to available rows
        for i, note in enumerate(notes):
            if i >= avail:
                break
            row_y = ny + 1 + i
            note_attr = focus_attr if (sel >= n and i == sel - n) else curses.color_pair(C_NOTE)
            wrapped = textwrap.wrap(note, width=max(1, inner - 4))
            for k, chunk in enumerate(wrapped):
                if row_y + k >= h:
                    break
                app._safe_addstr(row_y + k, x0, chunk[:inner].ljust(inner),
                                 note_attr)

    if app.status:
        app._safe_addstr(h - 1, 0, f" {app.status}"[: max(0, w - 1)],
                         curses.color_pair(C_NOTE) | curses.A_BOLD)
