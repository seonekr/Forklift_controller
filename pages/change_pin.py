from pathlib import Path

from PySide6.QtCore import Qt, QSize, Signal
from PySide6.QtGui import QFont, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QWidget,
    QVBoxLayout,
    QStackedLayout,
)
from utils.dialogs import style_message_box


class ChangePinWindow(QWidget):
    pin_changed = Signal()
    back_requested = Signal()
    def __init__(self):
        super().__init__()
        self.setMinimumSize(QSize(800, 480))

        self._pin_file = Path(__file__).resolve().parent.parent / "PIN.txt"

        self._init_layers()
        self._build_change_pin_panel()

    def _init_layers(self):
        self._central = QWidget()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._central)

        self._stack = QStackedLayout(self._central)
        self._stack.setContentsMargins(0, 0, 0, 0)
        self._stack.setStackingMode(QStackedLayout.StackingMode.StackAll)

        self._background_label = QLabel()
        self._background_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._background_label.setScaledContents(True)
        self._stack.addWidget(self._background_label)

        self._overlay = QWidget()
        self._overlay.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        self._overlay.setStyleSheet("background: transparent;")
        self._stack.addWidget(self._overlay)
        self._background_label.lower()
        self._overlay.raise_()

        pix_path = Path(__file__).resolve().parent.parent / "GB.jpg"
        self._background_pixmap = QPixmap(str(pix_path))
        if self._background_pixmap.isNull():
            self._background_label.setText("GB.jpg 파일을 찾을 수 없습니다")
            self._background_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        else:
            self._update_background_pixmap()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_background_pixmap()

    def _update_background_pixmap(self):
        if not hasattr(self, "_background_pixmap") or self._background_pixmap.isNull():
            return
        scaled = self._background_pixmap.scaled(
            self.size(),
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        self._background_label.setPixmap(scaled)

    def _build_change_pin_panel(self):
        layout = QVBoxLayout(self._overlay)
        layout.setContentsMargins(420, 10, 80, 10)

        self._glass_container = GlassPanel(self)
        layout.addWidget(self._glass_container, stretch=1)


class GlassPanel(QWidget):
    def __init__(self, parent_window):
        super().__init__()
        self.parent_window = parent_window
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setMinimumWidth(360)
        self.setMinimumHeight(0)
        self.setStyleSheet("background: transparent; border-radius: 0px;")

        self._blur_background = QWidget(self)
        self._blur_background.setObjectName("BlurBackground")
        self._blur_background.setStyleSheet(
            """
            QWidget#BlurBackground {
                background: rgba(0, 0, 0, 140);
                border-radius: 0px;
            }
            """
        )
        self._blur_background.lower()

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(30, 26, 30, 26)
        main_layout.setSpacing(0)

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(12)

        title = QLabel("비밀번호 변경")
        title_font = QFont("Arial", 20, QFont.Weight.Bold)
        title.setFont(title_font)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("color: rgba(255, 255, 255, 220);")

        hint_label = QLabel("비밀번호는 최소 6자 이상이어야 합니다")
        hint_label.setFont(QFont("Arial", 10, QFont.Weight.Normal))
        hint_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint_label.setStyleSheet("color: rgba(255, 220, 0, 220);")

        new_pin_label = QLabel("새 비밀번호")
        new_pin_label.setFont(QFont("Arial", 14, QFont.Weight.Medium))
        new_pin_label.setStyleSheet("color: rgba(255, 255, 255, 200);")

        self.new_pin_input = QLineEdit()
        self.new_pin_input.setMaxLength(6)
        self.new_pin_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.new_pin_input.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.new_pin_input.setFont(QFont("Arial", 18, QFont.Weight.Medium))
        self.new_pin_input.setFixedHeight(52)
        self.new_pin_input.setStyleSheet(
            """
            QLineEdit {
                background: white;
                border-radius: 22px;
                border: 2px solid rgba(255, 255, 255, 210);
                color: #111;
            }
            """
        )

        confirm_pin_label = QLabel("비밀번호 확인")
        confirm_pin_label.setFont(QFont("Arial", 14, QFont.Weight.Medium))
        confirm_pin_label.setStyleSheet("color: rgba(255, 255, 255, 200);")

        self.confirm_pin_input = QLineEdit()
        self.confirm_pin_input.setMaxLength(6)
        self.confirm_pin_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.confirm_pin_input.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.confirm_pin_input.setFont(QFont("Arial", 18, QFont.Weight.Medium))
        self.confirm_pin_input.setFixedHeight(52)
        self.confirm_pin_input.setStyleSheet(
            """
            QLineEdit {
                background: white;
                border-radius: 22px;
                border: 2px solid rgba(255, 255, 255, 210);
                color: #111;
            }
            """
        )

        self.change_btn = QPushButton("변경")
        self.change_btn.setFixedHeight(52)
        self.change_btn.setFont(QFont("Arial", 18, QFont.Weight.Bold))
        self.change_btn.setStyleSheet(
            """
            QPushButton {
                background-color: rgba(60, 120, 200, 220);
                color: white;
                border-radius: 22px;
                border: 2px solid rgba(255, 255, 255, 180);
            }
            QPushButton:hover {
                background-color: rgba(80, 140, 220, 240);
            }
            QPushButton:pressed {
                background-color: rgba(50, 100, 180, 200);
            }
            """
        )
        self.change_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.change_btn.setVisible(False)

        self.back_btn = QPushButton("뒤로")
        self.back_btn.setFixedHeight(52)
        self.back_btn.setFont(QFont("Arial", 18, QFont.Weight.Bold))
        self.back_btn.setStyleSheet(
            """
            QPushButton {
                background-color: rgba(120, 120, 120, 200);
                color: white;
                border-radius: 22px;
                border: 2px solid rgba(255, 255, 255, 180);
            }
            QPushButton:hover {
                background-color: rgba(140, 140, 140, 220);
            }
            QPushButton:pressed {
                background-color: rgba(100, 100, 100, 180);
            }
            """
        )
        self.back_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        content_layout.addWidget(title)
        content_layout.addSpacing(8)
        content_layout.addWidget(new_pin_label)
        content_layout.addWidget(self.new_pin_input)
        content_layout.addWidget(confirm_pin_label)
        content_layout.addWidget(self.confirm_pin_input)
        content_layout.addSpacing(4)
        content_layout.addWidget(hint_label)
        content_layout.addWidget(self.change_btn)
        content_layout.addWidget(self.back_btn)

        self.new_pin_input.textChanged.connect(self._on_inputs_changed)
        self.confirm_pin_input.textChanged.connect(self._on_inputs_changed)
        self.change_btn.clicked.connect(self._on_change_clicked)
        self.back_btn.clicked.connect(self._on_back_clicked)

        main_layout.addWidget(content, alignment=Qt.AlignmentFlag.AlignTop)
        main_layout.addStretch()

    def _on_inputs_changed(self):
        """ตรวจสอบว่าทุกช่องกรอกครบ 6 ตัวอักษรหรือไม่"""
        new_complete = len(self.new_pin_input.text()) == 6
        confirm_complete = len(self.confirm_pin_input.text()) == 6
        
        all_complete = new_complete and confirm_complete
        self.change_btn.setVisible(all_complete)

    def _on_change_clicked(self):
        """จัดการเมื่อกดปุ่มเปลี่ยนรหัส"""
        new_pin = self.new_pin_input.text()
        confirm_pin = self.confirm_pin_input.text()
        
        if new_pin != confirm_pin:
            msg = QMessageBox(self.window())
            msg.setIcon(QMessageBox.Icon.Warning)
            msg.setWindowTitle("오류")
            msg.setText("새 비밀번호가 일치하지 않습니다")
            msg.setStandardButtons(QMessageBox.StandardButton.Ok)
            style_message_box(msg, min_width=320, min_height=160)
            msg.exec()
            return
        
        # บันทึก PIN ใหม่
        try:
            self.parent_window._pin_file.write_text(new_pin, encoding="utf-8")
            msg = QMessageBox(self.window())
            msg.setIcon(QMessageBox.Icon.Information)
            msg.setWindowTitle("성공")
            msg.setText("비밀번호가 변경되었습니다")
            msg.setStandardButtons(QMessageBox.StandardButton.Ok)
            style_message_box(msg, min_width=320, min_height=160)
            msg.exec()
            self.parent_window.pin_changed.emit()
        except Exception as e:
            msg = QMessageBox(self.window())
            msg.setIcon(QMessageBox.Icon.Critical)
            msg.setWindowTitle("오류")
            msg.setText(f"비밀번호 변경 실패: {e}")
            msg.setStandardButtons(QMessageBox.StandardButton.Ok)
            style_message_box(msg, min_width=320, min_height=160)
            msg.exec()

    def _on_back_clicked(self):
        """จัดการเมื่อกดปุ่มกลับ"""
        self.parent_window.back_requested.emit()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "_blur_background"):
            self._blur_background.setGeometry(self.rect())


def main():
    app = QApplication([])
    window = ChangePinWindow()
    window.show()
    app.exec()


if __name__ == "__main__":
    main()

