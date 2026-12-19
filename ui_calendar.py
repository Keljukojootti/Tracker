"""Calendar month view for Work Time Tracker."""

import calendar as cal_module
import curses
import textwrap
from datetime import date

from tracker_data import calculate_pay, fmt_hours, load_day, load_defaults, total_hours
from ui_common import (
    BL, BR, CR, CW, C_ACCENT, C_FOCUS, C_HOURS, C_NOTE, C_TITLE,
    HZ, LT, RT, TL, TR, TT, VT, WEEKDAYS,
)

WORK_MARK = "●"   # day has time entries
NOTE_MARK = "○"   # day has a note
SIDE_W = 7        # weekly-total column to the right of the grid


def draw_calendar(app):
    h, w = app.stdscr.getmaxyx()
    year, month = app.focus.year, app.focus.month
    today = date.today()
    acc = curses.color_pair(C_ACCENT)

    # Title: app name, month name + year, ISO month.
    title = (f"  WORK TIME TRACKER  ·  {cal_module.month_name[month]} {year}"
             f"  ·  {year}-{month:02d}  ")
    app._safe_addstr(0, 0, " " * max(0, w - 1), curses.color_pair(C_TITLE))
    app._safe_addstr(0, max(0, (w - len(title)) // 2), title,
                     curses.color_pair(C_TITLE) | curses.A_BOLD)

    # Transient status, right-aligned above the grid.
    if app.status:
        st = f" {app.status}"
        sx = max(0, w - len(st) - 1)
        app._safe_addstr(1, sx, st[: w - 1],
                         curses.color_pair(C_NOTE) | curses.A_BOLD)

    # Geometry: grid, plus a weekly-total column on the right when it fits.
    cw = max(3, min(CW, (w - 1 - 2 - SIDE_W) // 7 - 1))
    grid_w = 1 + 7 * (cw + 1)
    inner_w = grid_w - 2
    side = w >= grid_w + 2 + SIDE_W
    block_w = grid_w + (2 + SIDE_W if side else 0)
    x0 = max(0, (w - block_w) // 2)
    side_x = x0 + grid_w + 2
    marker_w = 2 if cw >= 4 else 0
    day_w = cw - marker_w
    y = 2

    def hline(left, mid, right):
        return left + mid.join([HZ * cw] * 7) + right

    # Calendar weeks, Monday..Sunday, including adjacent-month dates.
    weeks = cal_module.Calendar(firstweekday=0).monthdatescalendar(year, month)
    cache = {}

    def day_data(d):
        if d not in cache:
            cache[d] = load_day(d)
        return cache[d]

    def week_sum(week):
        total = 0.0
        for d in week:
            if (d.year, d.month) == (year, month):
                total += total_hours(day_data(d)["entries"])
        return round(total, 2)

    # top border / weekday header / separator
    app._safe_addstr(y, x0, hline(TL, TT, TR), acc)
    y += 1
    header = VT + VT.join([f"{n:^{cw}}" for n in WEEKDAYS]) + VT
    app._safe_addstr(y, x0, header, acc | curses.A_BOLD)
    y += 1
    app._safe_addstr(y, x0, hline(LT, CR, RT), acc)
    y += 1

    focus_attr = curses.color_pair(C_FOCUS) | curses.A_BOLD
    today_attr = curses.color_pair(C_HOURS)
    work_attr = curses.color_pair(C_HOURS) | curses.A_BOLD
    note_attr = curses.color_pair(C_NOTE)

    for wi, week in enumerate(weeks):
        app._safe_addstr(y, x0, VT, acc)
        for ci, d in enumerate(week):
            cx = x0 + 1 + ci * (cw + 1)
            if (d.year, d.month) == (year, month):
                data = day_data(d)
                has_work = bool(data["entries"])
                has_note = bool(data["notes"])
                focused = d == app.focus
                is_today = d == today and not focused

                label = str(d.day)
                pad = max(0, day_w - len(label))
                day_text = (" " * ((pad + 1) // 2) + label).ljust(day_w)

                if focused:
                    base_attr = mark_work = mark_note = focus_attr
                else:
                    base_attr = today_attr if is_today else 0
                    mark_work, mark_note = work_attr, note_attr

                app._safe_addstr(y, cx, day_text, base_attr)
                mx = cx + day_w
                if marker_w >= 2:
                    if has_work:
                        app._safe_addstr(y, mx, WORK_MARK, mark_work)
                    if has_note:
                        app._safe_addstr(y, mx + 1, NOTE_MARK, mark_note)
            app._safe_addstr(y, cx + cw, VT, acc)

        # Weekly total sits outside the grid, aligned with the week's row.
        if side:
            week_total = week_sum(week)
            hrs_attr = work_attr if week_total > 0 else curses.A_DIM
            app._safe_addstr(y, side_x,
                             f"{fmt_hours(week_total):>{SIDE_W}}", hrs_attr)
        y += 1

        if wi == len(weeks) - 1:
            app._safe_addstr(y, x0, BL + HZ * inner_w + BR, acc)
        else:
            app._safe_addstr(y, x0, hline(LT, TT, RT), acc)
        y += 1

    # Narrow fallback: weekly totals as one compact line below the grid.
    if not side:
        parts = [fmt_hours(week_sum(week)) for week in weeks]
        app._safe_addstr(y, x0, "  ".join(parts)[: max(0, w - x0 - 1)],
                         curses.A_DIM)
        y += 1

    # Month totals for the estimated income: all days of the displayed month.
    y0, m0 = app.focus.year, app.focus.month
    last_day = cal_module.monthrange(y0, m0)[1]
    income = 0.0
    g = load_defaults()
    for day in range(1, last_day + 1):
        dd = date(y0, m0, day)
        dd_data = day_data(dd)
        income += calculate_pay(dd_data["entries"],
                                g.get("pay_per_hour"),
                                g.get("evening_bonus"),
                                g.get("night_bonus"))
    income = round(income, 2)

    est_txt = f"Estimated income: €{income}" if income > 0 else ""
    if est_txt and h > 1:
        sx = max(0, (w - len(est_txt)) // 2)
        app._safe_addstr(1, sx, est_txt[: max(0, w - sx - 1)],
                         curses.color_pair(C_HOURS) | curses.A_BOLD)

    # Info for the hovered (focused) day, at the top of the block.
    d = app.focus
    d_data = day_data(d)
    all_notes = list(d_data["notes"])
    d_tot = total_hours(d_data["entries"])
    d_n = len(d_data["entries"])
    hours_txt = f"{fmt_hours(d_tot)} worked"
    if d_n:
        rest = f"  ·  {d_n} entr{'y' if d_n == 1 else 'ies'}"
    else:
        rest = "  ·  no entries yet"

    sy = y + 1
    if sy >= h:
        return
    ix = x0 + 3
    app._safe_addstr(sy, x0, f" ▸ {d.strftime('%a %d %b %Y')}",
                     curses.color_pair(C_TITLE) | curses.A_BOLD)
    if sy + 1 >= h:
        return
    app._safe_addstr(sy + 1, ix, hours_txt, work_attr)
    app._safe_addstr(sy + 1, ix + len(hours_txt), rest, curses.A_DIM)

    # Entry lines: one per entry, each on its own line below the info row.
    entry_y = sy + 2
    for e in d_data["entries"]:
        if entry_y >= h:
            break
        line = f"{e.get('start') or '--:--'} - {e.get('end') or '--:--'}"
        if e.get("label"):
            line += f"  [{e['label']}]"
        app._safe_addstr(entry_y, ix, line, curses.color_pair(C_NOTE))
        entry_y += 1

    # Notes: drawn below the entry lines so they don't overlap them.
    note_y = entry_y
    for note in all_notes:
        if note_y >= h:
            break
        app._safe_addstr(note_y, ix, "Note:",
                         curses.color_pair(C_NOTE) | curses.A_BOLD)
        note_y += 1
        text_x = ix + 6
        wrap_w = max(8, min(grid_w - 6, w - text_x - 1))
        for ln in textwrap.wrap(note, width=wrap_w):
            if note_y >= h:
                break
            app._safe_addstr(
                note_y, text_x, ln,
                curses.color_pair(C_NOTE)
            )
            note_y += 1
