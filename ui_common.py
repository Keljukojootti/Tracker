"""Shared UI constants for Work Time Tracker."""

# Box drawing characters (UTF-8, works on SSH / modern terminals)
TL, TR, BL, BR = "┌", "┐", "└", "┘"
HZ, VT = "─", "│"
TT, BT, LT, RT, CR = "┬", "┴", "├", "┤", "┼"

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
CW = 8  # inner width of each day cell

# Color pair ids
C_TITLE, C_ACCENT, C_HOURS, C_NOTE, C_FOCUS, C_ERR = 1, 2, 3, 4, 5, 6
