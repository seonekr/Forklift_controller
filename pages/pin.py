from pathlib import Path

from PySide6.QtCore import Qt, QSize, Signal, QTimer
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


class PinWindow(QWidget):
    pin_verified = Signal()
    change_pin_requested = Signal()
    skip_pin = Signal()
    def __init__(self):
        super().__init__()
        self.setMinimumSize(QSize(800, 480))

        self._pin_file = Path(__file__).resolve().parent.parent / "PIN.txt"
        self._init_pin_file()

        self._init_layers()
        self._build_pin_panel()

    def _init_pin_file(self):
        """สร้างไฟล์ PIN.txt ถ้ายังไม่มี พร้อมรหัสเริ่มต้น"""
        if not self._pin_file.exists():
            default_pin = "123456"
            self._pin_file.write_text(default_pin, encoding="utf-8")

    def _get_pin(self) -> str:
        """อ่านรหัส PIN จากไฟล์"""
        try:
            if self._pin_file.exists():
                return self._pin_file.read_text(encoding="utf-8").strip()
            return ""
        except Exception as e:
            print(f"Error reading PIN: {e}")
            return ""

    def _verify_pin(self, entered_pin: str) -> bool:
        """ตรวจสอบรหัส PIN"""
        stored_pin = self._get_pin()
        return entered_pin == stored_pin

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
# พื้นหลัง
        pix_path = Path(__file__).resolve().parent.parent / "GB2.jpg"
        self._background_pixmap = QPixmap(str(pix_path))
        if self._background_pixmap.isNull():
            self._background_label.setText("GB2.jpg 파일을 찾을 수 없습니다")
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

    def _build_pin_panel(self):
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

        title = QLabel("Pin을 입력 하세요")
        title_font = QFont("Arial", 20, QFont.Weight.Bold)
        title.setFont(title_font)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("color: rgba(255, 255, 255, 220);")

        self.pin_input = QLineEdit()
        self.pin_input.setMaxLength(6)
        self.pin_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.pin_input.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.pin_input.setFont(QFont("Arial", 18, QFont.Weight.Medium))
        self.pin_input.setFixedHeight(52)
        self.pin_input.setStyleSheet(
            """
            QLineEdit {
                background: white;
                border-radius: 22px;
                border: 2px solid rgba(255, 255, 255, 210);
                color: #111;
            }
            """
        )

        hint_label = QLabel("비밀번호는 최소 6자 이상이어야 합니다")
        hint_label.setFont(QFont("Arial", 10, QFont.Weight.Normal))
        hint_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint_label.setStyleSheet("color: rgba(255, 220, 0, 220);")

        self.enter_btn = QPushButton("Enter")
        self.enter_btn.setFixedHeight(52)
        self.enter_btn.setFont(QFont("Arial", 18, QFont.Weight.Bold))
        self.enter_btn.setStyleSheet(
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
        self.enter_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.enter_btn.setVisible(False)

        self.change_pin_btn = QPushButton("비밀번호 변경")
        self.change_pin_btn.setFixedHeight(52)
        self.change_pin_btn.setFont(QFont("Arial", 18, QFont.Weight.Bold))
        self.change_pin_btn.setStyleSheet(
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
        self.change_pin_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.change_pin_btn.setVisible(False)

        self.skip_btn = QPushButton("건너뛰기")
        self.skip_btn.setFixedHeight(52)
        self.skip_btn.setFont(QFont("Arial", 16, QFont.Weight.Normal))
        self.skip_btn.setStyleSheet(
            """
            QPushButton {
                background-color: rgba(80, 80, 80, 160);
                color: rgba(255, 255, 255, 180);
                border-radius: 22px;
                border: 2px solid rgba(255, 255, 255, 100);
            }
            QPushButton:hover {
                background-color: rgba(100, 100, 100, 180);
                color: rgba(255, 255, 255, 220);
            }
            QPushButton:pressed {
                background-color: rgba(60, 60, 60, 160);
            }
            """
        )
        self.skip_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.skip_btn.setVisible(False)

        content_layout.addWidget(title)
        content_layout.addWidget(self.pin_input)
        content_layout.addSpacing(4)
        content_layout.addWidget(hint_label)
        content_layout.addWidget(self.enter_btn)
        content_layout.addWidget(self.change_pin_btn)
        content_layout.addSpacing(12)
        content_layout.addWidget(self.skip_btn)

        self.pin_input.textChanged.connect(self._on_pin_changed)
        self.pin_input.returnPressed.connect(self._on_enter_clicked)
        self.enter_btn.clicked.connect(self._on_enter_clicked)
        self.change_pin_btn.clicked.connect(self._on_change_pin_clicked)
        self.skip_btn.clicked.connect(self._on_skip_clicked)

        # แสดงปุ่มข้ามหลังจาก 3 วินาที
        self.skip_timer = QTimer(self)
        self.skip_timer.setSingleShot(True)
        self.skip_timer.timeout.connect(self._show_skip_button)
        self.skip_timer.start(3000)

        main_layout.addWidget(content, alignment=Qt.AlignmentFlag.AlignTop)
        main_layout.addStretch()

    def _on_pin_changed(self, text: str):
        """แสดงปุ่ม Enter และเปลี่ยนรหัส เมื่อป้อนรหัสครบ 6 ตัวอักษร"""
        is_complete = len(text) == 6
        self.enter_btn.setVisible(is_complete)
        self.change_pin_btn.setVisible(is_complete)

    def _on_enter_clicked(self):
        """จัดการเมื่อกดปุ่ม Enter หรือกด Enter ในช่องกรอก"""
        pin = self.pin_input.text()
        if pin:
            if self.parent_window._verify_pin(pin):
                print("PIN verified successfully")
                self.parent_window.pin_verified.emit()
            else:
                msg = QMessageBox(self.window())
                msg.setIcon(QMessageBox.Icon.Warning)
                msg.setWindowTitle("PIN 오류")
                msg.setText("입력한 PIN이 올바르지 않습니다")
                msg.setStandardButtons(QMessageBox.StandardButton.Ok)
                style_message_box(msg, min_width=320, min_height=160)
                msg.exec()
                self.pin_input.clear()

    def _on_change_pin_clicked(self):
        """จัดการเมื่อกดปุ่มเปลี่ยนรหัส"""
        pin = self.pin_input.text()
        if pin:
            if self.parent_window._verify_pin(pin):
                # รหัสถูกต้อง ให้ไปหน้าเปลี่ยนรหัส
                self.parent_window.change_pin_requested.emit()
            else:
                # รหัสไม่ถูกต้อง แสดงข้อความแจ้งเตือน
                msg = QMessageBox(self.window())
                msg.setIcon(QMessageBox.Icon.Warning)
                msg.setWindowTitle("PIN 오류")
                msg.setText("입력한 PIN이 올바르지 않습니다")
                msg.setStandardButtons(QMessageBox.StandardButton.Ok)
                style_message_box(msg, min_width=320, min_height=160)
                msg.exec()
                self.pin_input.clear()

    def _on_skip_clicked(self):
        """จัดการเมื่อกดปุ่มข้าม"""
        self.parent_window.skip_pin.emit()

    def _show_skip_button(self):
        """แสดงปุ่มข้ามหลังจาก 3 วินาที"""
        self.skip_btn.setVisible(True)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "_blur_background"):
            self._blur_background.setGeometry(self.rect())


def main():
    app = QApplication([])
    window = PinWindow()
    window.show()
    app.exec()


if __name__ == "__main__":
    main()

