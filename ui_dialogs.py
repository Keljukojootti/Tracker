"""Modal form dialogs (add/edit entry, notes, notes list)."""

import curses

from tracker_data import entry_hours, fmt_hours, parse_hhmm
from ui_common import (
    BL, BR, C_ACCENT, C_ERR, C_FOCUS, C_HOURS, C_NOTE, C_TITLE,
    HZ, LT, RT, TL, TR, VT,
)

MIN_BOX_W = 44


def draw_modal_frame(app, y, x, bh, bw, title):
    """Bordered, centered-look dialog frame with the title in the top border."""
    attr = curses.color_pair(C_ACCENT) | curses.A_BOLD
    t = f" {title} "[: max(1, bw - 3)]
    rem = max(0, bw - 3 - len(t))
    blank = " " * max(0, bw - 2)
    for i in range(1, bh - 1):
        app._safe_addstr(y + i, x + 1, blank)
    app._safe_addstr(y, x, TL + HZ + t + HZ * rem + TR, attr)
    for i in range(1, bh - 1):
        app._safe_addstr(y + i, x, VT, attr)
        app._safe_addstr(y + i, x + bw - 1, VT, attr)
    app._safe_addstr(y + bh - 1, x, BL + HZ * max(0, bw - 2) + BR, attr)


def form_dialog(app, title, fields, subtitle="", preview_fn=None, default_hint=""):
    """Modal form dialog.

    fields: list of dicts with keys:
      key, label, value, validator(callable str->str|None),
      charset (str or None for all printable), maxlen, error (optional),
      placeholder (optional hint shown while the field is empty)
    Returns dict {key: value} on submit, or None on cancel.
    """
    n = len(fields)
    keys = [f["key"] for f in fields]

    def _field_str(v):
        if v is None:
            return ""
        if isinstance(v, str):
            return v
        return str(v)

    vals = {f["key"]: _field_str(f.get("value", "")) for f in fields}

    label_w = max(len(f["label"]) for f in fields) + 2
    field_w = max(20, min(40, max(f.get("maxlen", 20) for f in fields) + 2))
    fw_inner = field_w - 2
    content_w = 3 + label_w + field_w + 2

    idx = 0
    buf = _field_str(vals[keys[0]])
    err = ""

    try:
        curses.curs_set(1)
    except curses.error:
        pass

    try:
        while True:
            # Re-read the screen size every pass so the dialog survives a resize.
            h, w = app.stdscr.getmaxyx()
            box_w = min(max(0, w - 4), max(MIN_BOX_W, content_w))
            box_h = n + 7 + (1 if subtitle else 0)
            x0 = max(0, (w - box_w) // 2)
            y0 = max(0, (h - box_h) // 2)
            ix = x0 + 3               # left edge of the content column
            field_row0 = y0 + (4 if subtitle else 3)
            prow = field_row0 + n + 1  # preview / error row
            text_w = max(0, box_w - 4)

            # Redraw the underlying view, then wipe the dialog band and draw on top.
            app._draw_current()
            blank_row = " " * max(0, w - 1)
            for ry in range(y0, min(h, y0 + box_h)):
                app._safe_addstr(ry, 0, blank_row)

            draw_modal_frame(app, y0, x0, box_h, box_w, title)
            if subtitle:
                app._safe_addstr(y0 + 1, ix, subtitle[:text_w], curses.A_DIM)
                app._safe_addstr(y0 + 2, x0, LT + HZ * max(0, box_w - 2) + RT,
                                 curses.color_pair(C_ACCENT))

            bracket = curses.color_pair(C_ACCENT) | curses.A_BOLD
            cursor_pos = None
            for i, f in enumerate(fields):
                row = field_row0 + i
                active = (i == idx)
                value = buf if active else _field_str(vals[f["key"]])

                if active:
                    app._safe_addstr(row, x0 + 1, "▸",
                                     curses.color_pair(C_ACCENT) | curses.A_BOLD)
                app._safe_addstr(row, ix, f"{f['label']:<{label_w}}",
                                 curses.A_BOLD if active else curses.A_DIM)

                fx = ix + label_w
                app._safe_addstr(row, fx, "[", bracket)
                app._safe_addstr(row, fx + field_w - 1, "]", bracket)

                # Scroll the value horizontally so the caret stays visible.
                placeholder = f.get("placeholder", "")
                shown = value if len(value) <= fw_inner - 2 else value[-(fw_inner - 2):]
                if shown:
                    app._safe_addstr(row, fx + 1,
                                     (" " + shown).ljust(fw_inner)[:fw_inner],
                                     (curses.color_pair(C_FOCUS) | curses.A_BOLD)
                                     if active else curses.color_pair(C_HOURS))
                elif active and not placeholder:
                    app._safe_addstr(row, fx + 1, " " * fw_inner,
                                     curses.color_pair(C_FOCUS))
                if active:
                    if not value and placeholder:
                        app._safe_addstr(row, fx + 1,
                                         (" " + placeholder).ljust(fw_inner)[:fw_inner],
                                         curses.A_DIM)
                    cursor_pos = (row, fx + 2 + len(shown))

            # Preview line (or the current validation error).
            if err:
                app._safe_addstr(prow, ix, ("! " + err)[:text_w],
                                 curses.color_pair(C_ERR) | curses.A_BOLD)
            else:
                snapshot = {k: (buf if i == idx else vals[k])
                            for i, k in enumerate(keys)}
                msg = preview_fn(snapshot) if preview_fn else ""
                if msg:
                    app._safe_addstr(prow, ix, msg[:text_w],
                                     curses.color_pair(C_HOURS) | curses.A_BOLD)
                elif default_hint:
                    app._safe_addstr(prow, ix, default_hint[:text_w], curses.A_DIM)


            if cursor_pos:
                try:
                    app.stdscr.move(cursor_pos[0], min(cursor_pos[1], w - 2))
                except curses.error:
                    pass
            app.stdscr.refresh()

            key = app.stdscr.getch()

            if key == 27:  # Esc
                return None

            if n > 1 and key in (curses.KEY_BTAB, curses.KEY_UP):
                vals[keys[idx]] = buf
                idx = (idx - 1) % n
                buf = _field_str(vals[keys[idx]])
                err = ""
                continue

            if n > 1 and key in (curses.KEY_DOWN, 9):  # 9 = Tab
                vals[keys[idx]] = buf
                idx = (idx + 1) % n
                buf = _field_str(vals[keys[idx]])
                err = ""
                continue

            if key in (10, 13, curses.KEY_ENTER):
                norm = fields[idx]["validator"](buf)
                if norm is None:
                    err = fields[idx].get("error") or "Invalid value"
                    continue
                err = ""
                vals[keys[idx]] = norm
                buf = _field_str(norm)
                if idx < n - 1:
                    idx += 1
                    buf = _field_str(vals[keys[idx]])
                    continue
                # Last field: re-check everything (arrow keys can skip fields).
                for i, k in enumerate(keys):
                    if fields[i]["validator"](vals[k]) is None:
                        idx = i
                        buf = vals[k]
                        err = fields[i].get("error") or "Invalid value"
                        break
                else:
                    return {k: fields[i]["validator"](vals[k])
                            for i, k in enumerate(keys)}
                continue

            if key in (curses.KEY_BACKSPACE, 127, 8):
                buf = buf[:-1]
                err = ""
                continue

            if 32 <= key < 127:
                charset = fields[idx].get("charset")
                if ((charset is None or chr(key) in charset)
                        and len(buf) < fields[idx].get("maxlen", 64)):
                    buf += chr(key)
                    err = ""
    finally:
        try:
            curses.curs_set(0)
        except curses.error:
            pass


def entry_dialog(app, title="ADD ENTRY", start="", end=""):
    def preview(vals):
        s = parse_hhmm(vals.get("start", ""))
        e = parse_hhmm(vals.get("end", ""))
        if not (s and e):
            return ""
        dur = entry_hours(s, e)
        extra = "  (overnight)" if e <= s else ""
        return f"Duration: {fmt_hours(dur)}{extra}"

    fields = [
        {"key": "start", "label": "Start time", "value": start,
         "validator": parse_hhmm, "charset": "0123456789:", "maxlen": 5,
         "placeholder": "HH:MM",
         "error": "Invalid start time (use HH:MM)"},
        {"key": "end", "label": "End time", "value": end,
         "validator": parse_hhmm, "charset": "0123456789:", "maxlen": 5,
         "placeholder": "HH:MM",
         "error": "Invalid end time (use HH:MM)"},
    ]
    return form_dialog(
        app, title, fields,
        subtitle=f"{app.focus.strftime('%A')}  ·  {app.focus.isoformat()}",
        preview_fn=preview,
        default_hint="24-hour format, e.g. 09:00 and 17:30",
    )


def note_dialog(app, title="ADD NOTE", value=""):
    def validate_note(s):
        s = s.strip()
        return s if s else None

    fields = [{
        "key": "note", "label": "Note", "value": value,
        "validator": validate_note, "charset": None, "maxlen": 60,
        "placeholder": "what did you work on?",
        "error": "Note can't be empty",
    }]
    return form_dialog(
        app, title, fields,
        subtitle=f"{app.focus.strftime('%A')}  ·  {app.focus.isoformat()}",
        default_hint="Up to 60 characters",
    )


def notes_list_dialog(app, notes, month_label):
    """Modal list of a month's notes with live search.

    Type to filter (all words must match, case-insensitive), arrows select,
    Enter jumps to the note's day, Esc closes. Returns chosen date or None.
    """
    sel = max(0, min(app.note_sel, len(notes) - 1))
    query = ""

    def words(q):
        return q.lower().split()

    while True:
        h, w = app.stdscr.getmaxyx()
        max_rows = max(1, min(len(notes), h - 11))
        box_w = min(max(0, w - 4), 68)
        box_h = max_rows + 6
        x0 = max(0, (w - box_w) // 2)
        y0 = max(0, (h - box_h) // 2)
        inner_w = max(0, box_w - 6)

        toks = words(query)
        filtered = [(d, t) for d, t in notes
                    if all(tok in t.lower() for tok in toks)]
        sel = max(0, min(sel, len(filtered) - 1)) if filtered else 0

        app._draw_current()
        blank_row = " " * max(0, w - 1)
        for ry in range(y0, min(h, y0 + box_h)):
            app._safe_addstr(ry, 0, blank_row)

        draw_modal_frame(app, y0, x0, box_h, box_w,
                         f"NOTES · {month_label}")

        # Search box.
        ix = x0 + 3
        app._safe_addstr(y0 + 1, ix, "Search",
                         curses.color_pair(C_ACCENT) | curses.A_BOLD)
        field_w = max(4, min(28, inner_w - 12))
        bx = ix + 8
        if query:
            txt = query + "_"
            if len(txt) > field_w:
                txt = "…" + txt[-(field_w - 1):]
            txt_attr = curses.A_BOLD
        else:
            txt = "type to filter".ljust(field_w)
            txt_attr = curses.A_DIM
        app._safe_addstr(y0 + 1, bx, "[",
                         curses.color_pair(C_ACCENT) | curses.A_BOLD)
        app._safe_addstr(y0 + 1, bx + 2, txt.ljust(field_w),
                         txt_attr)
        app._safe_addstr(y0 + 1, bx + 2 + field_w, "]",
                         curses.color_pair(C_ACCENT) | curses.A_BOLD)
        if filtered:
            counter = f"{sel + 1}/{len(filtered)}"
            cx = x0 + box_w - 3 - len(counter)
            if cx > bx + 4 + field_w:
                app._safe_addstr(y0 + 1, cx, counter, curses.A_DIM)

        # Rows.
        top = max(0, min(sel - max_rows + 1, len(filtered) - max_rows))
        for i, (d, text) in enumerate(filtered[top:top + max_rows]):
            idx = top + i
            ry = y0 + 3 + i
            date_part = f"{d.day:>2} {d.strftime('%a')}  "
            if idx == sel:
                line = (date_part + text)[:inner_w].ljust(inner_w)
                app._safe_addstr(ry, x0 + 3, line,
                                 curses.color_pair(C_FOCUS) | curses.A_BOLD)
                continue
            app._safe_addstr(ry, x0 + 3, date_part[:inner_w],
                             curses.color_pair(C_TITLE) | curses.A_BOLD)
            room = inner_w - len(date_part)
            if room > 0:
                shown = text
                if len(shown) > room:
                    shown = shown[: max(0, room - 1)] + "…"
                app._safe_addstr(ry, x0 + 3 + len(date_part), shown,
                                 curses.color_pair(C_NOTE))
        if not filtered:
            msg = "no matching notes"
            app._safe_addstr(y0 + 3, x0 + 3 + max(0, (inner_w - len(msg)) // 2),
                             msg, curses.A_DIM)

        app._safe_addstr(
            y0 + box_h - 2, x0 + 3,
            "type to filter · ↑↓ select · Enter jump · Esc close"[:inner_w],
            curses.A_DIM)
        app.stdscr.refresh()

        key = app.stdscr.getch()
        if key == 27:
            if filtered:
                chosen = filtered[sel][0]
                app.note_sel = next(
                    (i for i, (d, _) in enumerate(notes) if d == chosen), 0)
            return None
        if key in (curses.KEY_UP,):
            if filtered:
                sel = max(0, sel - 1)
        elif key in (curses.KEY_DOWN,):
            if filtered:
                sel = min(len(filtered) - 1, sel + 1)
        elif key in (curses.KEY_BACKSPACE, 127, 8):
            query = query[:-1]
            sel = 0
        elif key in (10, 13, curses.KEY_ENTER):
            if filtered:
                chosen = filtered[sel][0]
                app.note_sel = next(
                    (i for i, (d, _) in enumerate(notes) if d == chosen), 0)
                return chosen
        elif 32 <= key < 127:
            query += chr(key)
            sel = 0


def _confirm_delete(app, title, what, preview, question):
    """Generic delete confirmation. Returns True on Enter, False on Esc."""
    while True:
        h, w = app.stdscr.getmaxyx()
        box_w = min(max(0, w - 4), max(MIN_BOX_W, 54))
        box_h = 8
        x0 = max(0, (w - box_w) // 2)
        y0 = max(0, (h - box_h) // 2)
        ix = x0 + 3
        inner_w = max(0, box_w - 6)

        app._draw_current()
        blank_row = " " * max(0, w - 1)
        for ry in range(y0, min(h, y0 + box_h)):
            app._safe_addstr(ry, 0, blank_row)

        draw_modal_frame(app, y0, x0, box_h, box_w, title)
        app._safe_addstr(y0 + 2, ix, what, curses.A_DIM)
        if len(preview) > inner_w:
            preview = preview[: max(0, inner_w - 1)] + "…"
        app._safe_addstr(y0 + 3, ix, preview,
                         curses.color_pair(C_NOTE) | curses.A_BOLD)
        app._safe_addstr(y0 + 5, ix, question, curses.A_BOLD)
        app._safe_addstr(y0 + 6, ix, "Enter delete · Esc cancel",
                         curses.A_DIM)
        app.stdscr.refresh()

        key = app.stdscr.getch()
        if key in (10, 13) or key == curses.KEY_ENTER:
            return True
        if key == 27:
            return False


def confirm_delete_dialog(app, title, what, preview, question):
    """Ask a delete confirmation. Returns True on Enter, False on Esc."""
    return _confirm_delete(app, title, what, preview, question)


def confirm_delete_note_dialog(app, note):
    """Ask before deleting a day's note. Returns True on Enter, False on Esc."""
    return confirm_delete_dialog(
        app, "DELETE NOTE", "This day has a note:",
        f'"{note}"', "Delete this note?")


def confirm_delete_entry_dialog(app, item):
    """Ask before deleting an entry. Returns True on Enter, False on Esc."""
    start = item.get("start") or "--:--"
    end = item.get("end") or "--:--"
    return confirm_delete_dialog(
        app, "DELETE ENTRY", f"Entry {start} - {end}",
        f"({start} - {end})", "Delete this entry?")
