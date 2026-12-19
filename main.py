#!/usr/bin/env python3
"""Work Time Tracker - a polished TUI calendar for tracking work hours.

Features:
- Box-drawn calendar grid (Monday..Sunday) with weekly totals
- Arrow keys + HJKL navigation
- Per-day time entries (start/end) with auto hour totals
- Notes per day
- Modal dialogs for start/end times with live duration preview
- All data stays in ./data/ next to the app files (Git-safe, per-day JSON)
"""

import calendar as cal_module
import curses
import signal
from datetime import date

from hotkeys import handle_key
from ui_calendar import draw_calendar
from ui_common import (
    C_ACCENT, C_ERR, C_FOCUS, C_HOURS, C_NOTE, C_TITLE,
)
from ui_day import draw_day


class Tracker:
    def __init__(app, stdscr):
        app.stdscr = stdscr
        app.focus = date.today()
        app.mode = "calendar"
        app.status = ""
        app.note_sel = 0
        app.day_sel = 0
        app.undo_stack = []

    def _shift_month(app, delta):
        y, m, d = app.focus.year, app.focus.month, app.focus.day
        m += delta
        while m < 1:
            m += 12
            y -= 1
        while m > 12:
            m -= 12
            y += 1
        last = cal_module.monthrange(y, m)[1]
        app.focus = date(y, m, min(d, last))

    def _safe_addstr(app, y, x, text, attr=0):
        h, w = app.stdscr.getmaxyx()
        if y < 0 or y >= h or x < 0 or x >= w:
            return
        maxlen = w - x
        if maxlen <= 0:
            return
        try:
            app.stdscr.addstr(y, x, text[:maxlen], attr)
        except curses.error:
            pass

    def run(app):
        try:
            curses.curs_set(0)
        except curses.error:
            pass
        app.stdscr.keypad(True)          # enables KEY_UP/DOWN/LEFT/RIGHT
        curses.noecho()
        curses.cbreak()
        try:
            curses.set_escdelay(25)      # make Esc react instantly
        except (AttributeError, curses.error):
            pass
        try:
            curses.start_color()
            curses.use_default_colors()
            curses.init_pair(C_TITLE, curses.COLOR_CYAN, -1)
            curses.init_pair(C_ACCENT, curses.COLOR_BLUE, -1)
            curses.init_pair(C_HOURS, curses.COLOR_GREEN, -1)
            curses.init_pair(C_NOTE, curses.COLOR_YELLOW, -1)
            curses.init_pair(C_FOCUS, curses.COLOR_BLACK, curses.COLOR_CYAN)
            curses.init_pair(C_ERR, curses.COLOR_RED, -1)
        except curses.error:
            pass

        try:
            while True:
                try:
                    app._draw_current()
                    key = app.stdscr.getch()
                    handle_key(app, key)
                except curses.error:
                    continue
        except KeyboardInterrupt:
            return

    def _draw_current(app):
        app.stdscr.erase()
        if app.mode == "calendar":
            draw_calendar(app)
        else:
            draw_day(app)
        app.stdscr.refresh()


def main(stdscr):
    try:
        Tracker(stdscr).run()
    except KeyboardInterrupt:
        pass


def _handle_signal(signum, frame):
    """Turn SIGTERM/SIGHUP into the same clean exit path as Ctrl-C."""
    raise KeyboardInterrupt


if __name__ == "__main__":
    for _sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(_sig, _handle_signal)
    try:
        curses.wrapper(main)
    except KeyboardInterrupt:
        pass
