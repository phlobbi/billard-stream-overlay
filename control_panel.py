"""Russian-language PySide6 control panel for the OBS scoreboard."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from server import HOST, PORT, OverlayServerThread
from state import MatchState


class ControlPanel(QMainWindow):
    def __init__(self, state: MatchState):
        super().__init__()
        self.state = state
        self.server = OverlayServerThread(state, self)
        self.player_names: dict[int, QLineEdit] = {}
        self.score_values: dict[tuple[int, str], QLabel] = {}
        self.setting_inputs: dict[str, QLineEdit] = {}
        self.setting_spins: dict[str, QSpinBox] = {}
        self._build_ui()
        self.server.listening.connect(self._server_started)
        self.server.startup_failed.connect(self._server_failed)
        self.server.server_error.connect(self._server_failed)
        self.server.start()
        self._install_shortcuts()
        self._sync_controls()

    def _build_ui(self) -> None:
        self.setWindowTitle("Табло — Русский бильярд")
        self.setMinimumSize(780, 690)
        self.resize(920, 790)
        self.setStyleSheet(
            """
            QMainWindow, QWidget { background: #11151b; color: #e8edf5; }
            QGroupBox {
                background: #1a2029; border: 1px solid #303947;
                border-radius: 12px; margin-top: 12px; padding: 14px;
                font-weight: 700;
            }
            QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 5px; }
            QLabel { color: #e8edf5; }
            QLabel#muted { color: #9aa8ba; }
            QLineEdit, QSpinBox {
                background: #10141a; border: 1px solid #394554;
                border-radius: 7px; padding: 8px; color: #f4f6fa;
                selection-background-color: #b38736;
            }
            QLineEdit:focus, QSpinBox:focus { border: 1px solid #d5a848; }
            QPushButton {
                background: #2a3441; border: 1px solid #3c4857;
                border-radius: 8px; padding: 9px 13px; font-weight: 600;
            }
            QPushButton:hover { background: #354354; }
            QPushButton:pressed { background: #202a35; }
            QPushButton#positive { background: #176f55; border-color: #26896c; }
            QPushButton#positive:hover { background: #208363; }
            QPushButton#negative { background: #843e42; border-color: #a35358; }
            QPushButton#negative:hover { background: #9a4a4e; }
            QPushButton#primary { background: #84621f; border-color: #b18b3b; }
            QPushButton#primary:hover { background: #9b762b; }
            """
        )

        central = QWidget(self)
        root = QVBoxLayout(central)
        root.setContentsMargins(26, 22, 26, 22)
        root.setSpacing(16)

        title = QLabel("УПРАВЛЕНИЕ ТАБЛО")
        title.setStyleSheet("font-size: 23px; font-weight: 800; letter-spacing: 1px;")
        root.addWidget(title)

        players = QHBoxLayout()
        players.setSpacing(14)
        players.addWidget(self._player_card(1), 1)
        players.addWidget(self._player_card(2), 1)
        root.addLayout(players)

        settings_box = QGroupBox("ПАРАМЕТРЫ МАТЧА")
        settings = QGridLayout(settings_box)
        settings.setHorizontalSpacing(14)
        settings.setVerticalSpacing(10)
        self._add_text_setting(settings, "tournament", "Турнир", 0, 0)
        self._add_text_setting(settings, "stage", "Этап матча", 0, 2)
        self._add_spin_setting(settings, "race_to", "Игра до", 1, 0, 999)
        self._add_spin_setting(settings, "current_rack", "Номер партии", 1, 2, 9999)
        root.addWidget(settings_box)

        actions = QGridLayout()
        actions.setHorizontalSpacing(10)
        actions.setVerticalSpacing(10)
        self._add_button(actions, "Следующая партия", self.state.next_rack, "primary", 0, 0)
        self._add_button(actions, "Сбросить шары", self.state.reset_balls, "", 0, 1)
        self._add_button(actions, "Сбросить матч", self.state.reset_match, "negative", 0, 2)
        self._add_button(actions, "Поменять игроков", self.state.swap_players, "", 1, 0)
        self._add_button(actions, "Отменить действие", self._undo, "", 1, 1, apply=False)
        self._add_button(actions, "Показать табло", lambda: self._set_visible(True), "positive", 1, 2)
        self._add_button(actions, "Скрыть табло", lambda: self._set_visible(False), "", 2, 0)
        root.addLayout(actions)

        self.status_label = QLabel("Запуск локального сервера…")
        self.status_label.setObjectName("muted")
        self.status_label.setWordWrap(True)
        root.addWidget(self.status_label)
        endpoints = QLabel(
            f"OBS: http://{HOST}:{PORT}/overlay  ·  WebSocket: ws://{HOST}:{PORT}/ws"
        )
        endpoints.setObjectName("muted")
        endpoints.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        root.addWidget(endpoints)
        self.setCentralWidget(central)

    def _player_card(self, player: int) -> QGroupBox:
        card = QGroupBox(f"ИГРОК {player}")
        layout = QVBoxLayout(card)
        layout.setSpacing(12)
        name = QLineEdit()
        name.setPlaceholderText(f"Имя игрока {player}")
        name.editingFinished.connect(
            lambda number=player, edit=name: self._commit_text(f"name{number}", edit)
        )
        self.player_names[player] = name
        layout.addWidget(QLabel("Имя"))
        layout.addWidget(name)
        layout.addWidget(self._score_row(player, "balls", "Шары"))
        layout.addWidget(self._score_row(player, "racks", "Партии"))
        layout.addStretch(1)
        return card

    def _score_row(self, player: int, score_type: str, title: str) -> QWidget:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        label = QLabel(title)
        label.setMinimumWidth(75)
        value = QLabel("0")
        value.setAlignment(Qt.AlignmentFlag.AlignCenter)
        value.setStyleSheet("font-size: 25px; font-weight: 800; min-width: 46px;")
        self.score_values[(player, score_type)] = value
        minus = QPushButton("−")
        minus.setObjectName("negative")
        plus = QPushButton("+")
        plus.setObjectName("positive")
        minus.setFixedWidth(42)
        plus.setFixedWidth(42)
        minus.clicked.connect(
            lambda _checked=False, p=player, kind=score_type: self._change_score(p, kind, -1)
        )
        plus.clicked.connect(
            lambda _checked=False, p=player, kind=score_type: self._change_score(p, kind, 1)
        )
        layout.addWidget(label)
        layout.addStretch(1)
        layout.addWidget(minus)
        layout.addWidget(value)
        layout.addWidget(plus)
        return row

    def _add_text_setting(
        self, layout: QGridLayout, key: str, label: str, row: int, column: int
    ) -> None:
        field = QLineEdit()
        field.editingFinished.connect(
            lambda field_key=key, edit=field: self._commit_text(field_key, edit)
        )
        self.setting_inputs[key] = field
        layout.addWidget(QLabel(label), row, column)
        layout.addWidget(field, row, column + 1)

    def _add_spin_setting(
        self,
        layout: QGridLayout,
        key: str,
        label: str,
        row: int,
        column: int,
        maximum: int,
    ) -> None:
        spin = QSpinBox()
        spin.setRange(1, maximum)
        spin.valueChanged.connect(
            lambda value, field_key=key: self._apply(
                lambda: self.state.update(**{field_key: value})
            )
        )
        self.setting_spins[key] = spin
        layout.addWidget(QLabel(label), row, column)
        layout.addWidget(spin, row, column + 1)

    def _add_button(
        self,
        layout: QGridLayout,
        text: str,
        action: Callable[[], Any],
        style: str,
        row: int,
        column: int,
        apply: bool = True,
    ) -> None:
        button = QPushButton(text)
        if style:
            button.setObjectName(style)
        if apply:
            button.clicked.connect(lambda _checked=False: self._apply(action))
        else:
            button.clicked.connect(lambda _checked=False: action())
        layout.addWidget(button, row, column)

    def _install_shortcuts(self) -> None:
        shortcuts = {
            "F1": lambda: self._change_score(1, "balls", 1),
            "F2": lambda: self._change_score(1, "balls", -1),
            "F3": lambda: self._change_score(2, "balls", 1),
            "F4": lambda: self._change_score(2, "balls", -1),
            "F5": self._toggle_visible,
            "Ctrl+Z": self._undo,
        }
        self._shortcuts: list[QShortcut] = []
        for key, action in shortcuts.items():
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.activated.connect(action)
            self._shortcuts.append(shortcut)

    def _change_score(self, player: int, kind: str, delta: int) -> None:
        self._apply(lambda: self.state.adjust_score(player, kind, delta))

    def _commit_text(self, key: str, field: QLineEdit) -> None:
        value = field.text()
        self._apply(lambda: self.state.update(**{key: value}))

    def _set_visible(self, visible: bool) -> None:
        self._apply(lambda: self.state.update(visible=visible))

    def _toggle_visible(self) -> None:
        self._set_visible(not self.state.snapshot()["visible"])

    def _undo(self) -> None:
        try:
            result = self.state.undo()
        except OSError as error:
            QMessageBox.warning(self, "Не удалось сохранить", str(error))
            return
        if result is None:
            self.status_label.setText("Нет действий для отмены.")
            return
        self._sync_controls()
        self.server.broadcast()
        self.status_label.setText("Последнее действие отменено.")

    def _apply(self, action: Callable[[], Any]) -> None:
        try:
            action()
        except (OSError, ValueError) as error:
            self._sync_controls()
            QMessageBox.warning(self, "Не удалось сохранить", str(error))
            return
        self._sync_controls()
        self.server.broadcast()

    def _sync_controls(self) -> None:
        current = self.state.snapshot()
        for player in (1, 2):
            name = self.player_names[player]
            name.blockSignals(True)
            name.setText(current[f"name{player}"])
            name.blockSignals(False)
            for kind in ("balls", "racks"):
                self.score_values[(player, kind)].setText(str(current[f"{kind}{player}"]))
        for key, field in self.setting_inputs.items():
            field.blockSignals(True)
            field.setText(current[key])
            field.blockSignals(False)
        for key, spin in self.setting_spins.items():
            spin.blockSignals(True)
            spin.setValue(current[key])
            spin.blockSignals(False)

    def _server_started(self, _url: str) -> None:
        self.status_label.setText("Сервер готов. Табло подключается через OBS Browser Source.")

    def _server_failed(self, message: str) -> None:
        self.status_label.setText(message)
        QMessageBox.critical(self, "Ошибка локального сервера", message)

    def closeEvent(self, event: Any) -> None:
        current = self.state.snapshot()
        pending = {
            key: field.text()
            for key, field in {
                **{f"name{player}": edit for player, edit in self.player_names.items()},
                **self.setting_inputs,
            }.items()
            if field.text() != current[key]
        }
        try:
            if pending:
                self.state.update(**pending)
        except OSError as error:
            QMessageBox.warning(self, "Не удалось сохранить", str(error))
            event.ignore()
            return
        self.server.stop()
        event.accept()
