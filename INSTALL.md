# Installation

## Requirements

- Python 3.8+ (the code uses only the standard library: `curses`, `json`, `os`, `calendar`, `textwrap`, `datetime`, `copy`, `sys`)
- A terminal that supports curses (any Linux/macOS terminal, or Windows Terminal)

No third-party packages are needed.

## Setup

1. Clone or download the project folder.
2. Run it with:

   ```
   python3 main.py
   ```

   (or `python main.py` if `python` points to Python 3)

That's it. The app creates a `data/` folder next to the source files on first save.

## Notes

- The TUI needs a real terminal (it uses `curses.wrapper`).
- If you run it inside an IDE's built-in terminal, make sure that terminal supports ANSI escape sequences.
