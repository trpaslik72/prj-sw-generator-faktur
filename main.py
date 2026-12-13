from __future__ import annotations

import ctypes
import sys

from app.gui import CykloFakturyApp


def is_already_running() -> bool:
    if sys.platform != "win32":
        return False
    mutex = ctypes.windll.kernel32.CreateMutexW(None, True, "Local\\CykloFaktury-SingleInstance")
    return ctypes.windll.kernel32.GetLastError() == 183


def main() -> None:
    if is_already_running():
        ctypes.windll.user32.MessageBoxW(
            0,
            "Aplikace CykloFaktury je již spuštěna.",
            "CykloFaktury",
            0x40,
        )
        return
    app = CykloFakturyApp()
    app.mainloop()


if __name__ == "__main__":
    main()
