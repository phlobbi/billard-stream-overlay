"""Application entry point."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication, QMessageBox

from control_panel import ControlPanel
from state import MatchState


def main() -> int:
    application = QApplication(sys.argv)
    application.setApplicationName("Pyramid Scoreboard")
    application.setOrganizationName("Pyramid Scoreboard")
    try:
        state = MatchState()
    except (OSError, ValueError) as error:
        QMessageBox.critical(
            None,
            "Не удалось загрузить матч",
            f"Проверьте файл сохранённого матча.\n\n{error}",
        )
        return 1

    window = ControlPanel(state)
    window.show()
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())
