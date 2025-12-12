from PySide6.QtCore import Qt
from PySide6.QtGui import QPainterPath, QRegion
from PySide6.QtWidgets import QMessageBox


def style_message_box(
    msg: QMessageBox,
    *,
    min_width: int = 360,
    min_height: int = 180,
    radius: int = 15,
) -> QMessageBox:
    """Apply unified styling to QMessageBox instances."""
    msg.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
    msg.setMinimumSize(min_width, min_height)
    msg.setStyleSheet(
        """
        QMessageBox {
            background-color: rgb(30, 30, 30);
            border-radius: 15px;
            border: 2px solid rgba(255, 255, 255, 100);
            padding: 18px;
        }
        QMessageBox QLabel {
            color: white;
            font-size: 18px;
            font-weight: bold;
            background-color: transparent;
        }
        QMessageBox QPushButton {
            background-color: rgba(60, 120, 200, 220);
            color: white;
            border: 2px solid rgba(255, 255, 255, 180);
            border-radius: 12px;
            padding: 10px 26px;
            font-size: 16px;
            font-weight: bold;
            min-width: 100px;
            min-height: 38px;
        }
        QMessageBox QPushButton:hover {
            background-color: rgba(80, 140, 220, 240);
        }
        QMessageBox QPushButton:pressed {
            background-color: rgba(50, 100, 180, 200);
        }
        QMessageBox QPushButton[text="취소"] {
            background-color: rgba(120, 120, 120, 200);
        }
        QMessageBox QPushButton[text="취소"]:hover {
            background-color: rgba(140, 140, 140, 220);
        }
        QMessageBox QPushButton[text="취소"]:pressed {
            background-color: rgba(100, 100, 100, 180);
        }
        """
    )

    # Apply rounded mask so that opaque background keeps smooth corners
    msg.show()
    msg.adjustSize()
    size = msg.size()
    path = QPainterPath()
    path.addRoundedRect(0, 0, size.width(), size.height(), radius, radius)
    region = QRegion(path.toFillPolygon().toPolygon())
    msg.setMask(region)
    return msg

