from pathlib import Path
import json

from PySide6.QtCore import Qt, QSize, Signal
from PySide6.QtGui import QFont, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QMainWindow,
    QPushButton,
    QWidget,
    QStackedLayout,
    QHBoxLayout,
    QVBoxLayout,
    QGridLayout,
    QFrame,
    QMessageBox,
)
from utils.dialogs import style_message_box
from pages.camera import CameraWidget
from PySide6.QtCore import QTimer

try:
    from sensors import weight_sensor
except Exception as e:
    weight_sensor = None
    print(f"⚠️ Failed to import weight_sensor: {e}")

try:
    from sensors import distance_sensor
except Exception as e:
    distance_sensor = None
    print(f"⚠️ Failed to import distance_sensor: {e}")


class SettingsWindow(QWidget):
    back_to_main = Signal()
    stage_heights_reset = Signal(dict)
    def __init__(self, camera_widget=None):
        super().__init__()
        self.setMinimumSize(QSize(800, 480))

        self._heights_file = Path(__file__).resolve().parent.parent / "stage_heights.json"
        self._saved_heights = self._load_stage_heights()
        self._shared_camera_widget = camera_widget  # เก็บ reference ของกล้องที่แชร์
        
        # ตัวแปรสำหรับเซ็นเซอร์
        self.current_height = 0
        self.current_weight = 0
        self._weight_sensor_available = False
        self._distance_sensor_available = False
        self._weight_poll_timer = None
        self._distance_poll_timer = None
        
        self._init_layers()
        self._build_status_bar()
        self._build_camera_widget()
        self._build_control_panel()
        self._build_back_button()
        
        # เตรียมช่องทางรับค่าความสูง/น้ำหนักจากเซ็นเซอร์
        self._setup_height_input()
        self._setup_weight_input()

    def _load_stage_heights(self) -> dict:
        """โหลดข้อมูลความสูงของแต่ละชั้นจากไฟล์"""
        if self._heights_file.exists():
            try:
                return json.loads(self._heights_file.read_text(encoding="utf-8"))
            except Exception as e:
                print(f"Error loading stage heights: {e}")
        return {}

    def update_saved_heights(self, heights: dict):
        """อัพเดทข้อมูลความสูงที่บันทึกไว้และอัพเดท UI"""
        self._saved_heights = heights
        self._update_manual_indicators()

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

    def showEvent(self, event):
        """แสดงหน้าต่าง settings"""
        super().showEvent(event)
        if hasattr(self, "_panel_container"):
            from PySide6.QtCore import QTimer
            QTimer.singleShot(0, self._adjust_panel_position)
        if hasattr(self, "_camera_widget"):
            from PySide6.QtCore import QTimer
            QTimer.singleShot(0, self._adjust_camera_position)
            # เริ่ม timer อัพเดทภาพเมื่อแสดง settings
            if hasattr(self, "_camera_update_timer") and self._camera_update_timer:
                self._camera_update_timer.start(33)  # ~30 FPS
        if hasattr(self, "_back_btn"):
            from PySide6.QtCore import QTimer
            QTimer.singleShot(0, self._adjust_back_button_position)
        # เริ่ม timer อัพเดทเซ็นเซอร์เมื่อแสดง settings
        if hasattr(self, "_weight_poll_timer") and self._weight_poll_timer:
            self._weight_poll_timer.start()
        if hasattr(self, "_distance_poll_timer") and self._distance_poll_timer:
            self._distance_poll_timer.start()
    
    def _adjust_panel_position(self):
        if hasattr(self, "_panel_container") and hasattr(self, "_status_bar"):
            overlay_rect = self._overlay.geometry()
            # ใช้ตำแหน่ง Y ของ status_bar โดยตรง
            status_bar_geo = self._status_bar.geometry()
            status_bar_y = status_bar_geo.y()
            # คำนวณความกว้างและความสูงของ panel_container
            panel_width = 500
            panel_height = self._panel_container.sizeHint().height()
            if panel_height <= 0:
                # ถ้ายังไม่มี sizeHint ให้คำนวณจาก grid layout
                panel_height = 6 * 22 + 5 * 65 + 5 * 12 + 10  # header + rows + spacing + margin
            panel_x = overlay_rect.width() - panel_width - 8
            self._panel_container.setGeometry(panel_x, status_bar_y, panel_width, panel_height)

    def _update_background_pixmap(self):
        if not hasattr(self, "_background_pixmap") or self._background_pixmap.isNull():
            return
        scaled = self._background_pixmap.scaled(
            self.size(),
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        self._background_label.setPixmap(scaled)

    def _build_status_bar(self):
        overlay_layout = QVBoxLayout(self._overlay)
        overlay_layout.setContentsMargins(20, 10, 20, 20)
        overlay_layout.setSpacing(0)

        status_bar = QWidget()
        status_bar.setFixedHeight(46)
        status_bar.setStyleSheet(
            """
            QWidget {
                background-color: rgba(0, 0, 0, 180);
                border-radius: 8px;
            }
            """
        )
        status_layout = QHBoxLayout(status_bar)
        status_layout.setContentsMargins(12, 6, 12, 6)
        status_layout.setSpacing(12)

        load_label = QLabel("하중")
        load_label.setFont(QFont("Arial", 9, QFont.Weight.Bold))
        load_label.setStyleSheet("color: white;")

        self.load_value = QLabel("0 kg")
        self.load_value.setFont(QFont("Arial", 10, QFont.Weight.Bold))
        self.load_value.setStyleSheet("color: white;")

        separator1 = QFrame()
        separator1.setFrameShape(QFrame.Shape.VLine)
        separator1.setStyleSheet("background-color: rgba(255, 255, 255, 150);")

        height_label = QLabel("현재높이")
        height_label.setFont(QFont("Arial", 9, QFont.Weight.Bold))
        height_label.setStyleSheet("color: white;")

        self.height_value = QLabel("0 mm")
        self.height_value.setFont(QFont("Arial", 10, QFont.Weight.Bold))
        self.height_value.setStyleSheet("color: white;")

        status_layout.addWidget(load_label)
        status_layout.addWidget(self.load_value)
        status_layout.addWidget(separator1)
        status_layout.addWidget(height_label)
        status_layout.addWidget(self.height_value)
        status_layout.addStretch()

        overlay_layout.addWidget(status_bar, alignment=Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        overlay_layout.addStretch()
        
        # เก็บ reference สำหรับปรับตำแหน่ง
        self._status_bar = status_bar

    def _build_camera_widget(self):
        """สร้างเฟรมกล้องด้านซ้าย - ใช้กล้องที่แชร์จากหน้า main"""
        if self._shared_camera_widget:
            # ใช้กล้องที่แชร์มา (จากหน้า main)
            # สร้าง container และ QLabel ใหม่เพื่อแสดงภาพจากกล้องเดียวกัน
            camera_container = QWidget()
            camera_container.setParent(self._overlay)
            camera_container.setStyleSheet("background: transparent;")
            
            layout = QVBoxLayout(camera_container)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(0)
            
            # สร้าง QLabel ใหม่เพื่อแสดงภาพจากกล้อง
            camera_view = QLabel("카메라를 초기화하는 중입니다…")
            camera_view.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
            camera_view.setStyleSheet(
                """
                background-color: transparent;
                border: none;
                border-radius: 0px;
                color: rgba(255, 255, 255, 180);
                font: 600 18px 'Arial';
                """
            )
            camera_view.setFixedWidth(350)
            camera_view.setFixedHeight(500)
            camera_view.setScaledContents(False)
            layout.addWidget(camera_view)
            
            # สร้าง timer เพื่ออัพเดทภาพจากกล้อง
            self._camera_update_timer = QTimer(self)
            self._camera_update_timer.timeout.connect(lambda: self._update_camera_view(camera_view))
            self._camera_update_timer.start(33)  # ~30 FPS
            
            camera_container.show()
            self._camera_widget = camera_container
            self._camera_view_label = camera_view
        else:
            # ถ้าไม่มีกล้องแชร์ ให้สร้างใหม่ (fallback)
            camera_widget = CameraWidget(camera_index=0, parent=self._overlay)
            camera_widget.setParent(self._overlay)
            
            # ปรับขนาด view ของกล้องให้เหมาะสมกับพื้นที่ด้านซ้าย
            if hasattr(camera_widget, 'view'):
                camera_widget.view.setFixedWidth(350)
                camera_widget.view.setFixedHeight(500)
            
            camera_widget.show()
            self._camera_widget = camera_widget
            self._camera_update_timer = None
        
        # ปรับตำแหน่งให้อยู่ด้านซ้าย
        self._adjust_camera_position()
    
    def _update_camera_view(self, view_label):
        """อัพเดทภาพใน view_label จากกล้องที่แชร์"""
        if self._shared_camera_widget:
            pixmap = self._shared_camera_widget.get_current_pixmap()
            if pixmap:
                # Scale ให้พอดีกับขนาด view
                scaled_pixmap = pixmap.scaledToWidth(
                    350,
                    Qt.TransformationMode.SmoothTransformation
                )
                view_label.setPixmap(scaled_pixmap)
            else:
                # ถ้ายังไม่มีภาพ ให้แสดงข้อความจากกล้อง
                if hasattr(self._shared_camera_widget, 'view'):
                    text = self._shared_camera_widget.view.text()
                    if text:
                        view_label.setText(text)
    
    def _adjust_camera_position(self):
        """ปรับตำแหน่งกล้องให้อยู่ด้านซ้าย"""
        if hasattr(self, "_camera_widget") and hasattr(self, "_status_bar"):
            overlay_rect = self._overlay.geometry()
            status_bar_geo = self._status_bar.geometry()
            status_bar_y = status_bar_geo.y()
            status_bar_height = status_bar_geo.height()
            
            # วางกล้องด้านซ้าย ใต้ status bar
            camera_x = 20  # margin จากซ้าย
            camera_y = status_bar_y + status_bar_height + 10  # ใต้ status bar + spacing
            camera_width = 350  # ความกว้างของกล้อง (เพิ่มจาก 280)
            camera_height = 550  # ความสูงของกล้อง (เพิ่ม 20% จาก 210)
            
            self._camera_widget.setGeometry(camera_x, camera_y, camera_width, camera_height)

    def _build_control_panel(self):
        overlay_layout = self._overlay.layout()
        
        panel_container = QWidget()
        panel_layout = QHBoxLayout(panel_container)
        panel_layout.setContentsMargins(0, 0, 0, 0)
        panel_layout.addStretch()

        panel = QWidget()
        panel.setFixedWidth(500)
        panel.setStyleSheet("background: transparent;")

        grid_layout = QGridLayout(panel)
        grid_layout.setContentsMargins(10, 0, 0, 10)
        grid_layout.setHorizontalSpacing(6)
        grid_layout.setVerticalSpacing(9)

        columns = ["마스트 이동", "수동 설정", "AI 자동 설정"]
        rows = ["5단", "4단", "3단", "2단", "1단"]

        column_colors = [
            "rgba(60, 60, 60, 200)",  # Dark gray for 마스트 이동
            "rgba(180, 180, 180, 200)",  # Light gray for 수동 설정
            "rgba(60, 120, 200, 220)",  # Blue for AI 자동 설정
        ]

        # เก็บ reference ของ indicators ในคอลัมน์ "수동 설정" (col_idx = 1)
        self._manual_indicators = {}
        self._manual_value_labels = {}

        for col_idx, col_name in enumerate(columns):
            header = QLabel(col_name)
            header.setFont(QFont("Arial", 13, QFont.Weight.Bold))
            header.setAlignment(Qt.AlignmentFlag.AlignCenter)
            header.setStyleSheet("color: white; background: transparent;")
            grid_layout.addWidget(header, 0, col_idx + 1)

        for row_idx, row_name in enumerate(rows):
            row_header = QLabel(row_name)
            row_header.setFont(QFont("Arial", 13, QFont.Weight.Bold))
            row_header.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            row_header.setStyleSheet("color: white; background: transparent;")
            grid_layout.addWidget(row_header, row_idx + 1, 0)

            for col_idx, col_color in enumerate(column_colors):
                # คอลัมน์ตรงกลาง (수동 설정) และคอลัมน์ขวาสุด (AI 자동 설정) ให้เล็กลง
                cell_width = 115 if col_idx in [1, 2] else 130
                cell, indicator, value_label = self._create_cell("9999 mm", col_color, cell_width)
                grid_layout.addWidget(cell, row_idx + 1, col_idx + 1)
                
                # เก็บ reference ของ indicator ในคอลัมน์ "수동 설정" (col_idx = 1)
                if col_idx == 1:
                    stage_number = 5 - row_idx  # 5단 (row_idx=0) → stage_5
                    key = f"stage_{stage_number}"
                    self._manual_indicators[key] = indicator
                    self._manual_value_labels[key] = value_label

        panel_layout.addWidget(panel)
        
        # เก็บ reference สำหรับปรับตำแหน่ง
        self._panel_container = panel_container
        
        # ใช้ absolute positioning แทน layout เพื่อให้สามารถควบคุมตำแหน่งได้
        panel_container.setParent(self._overlay)
        panel_container.show()
        
        # อัพเดท indicators ตามข้อมูลที่บันทึกไว้
        self._update_manual_indicators()

    def _create_cell(self, value: str, bg_color: str, width: int = 130):
        cell = QFrame()
        cell.setFixedSize(width, 65)
        cell.setStyleSheet(
            f"""
            QFrame {{
                background-color: {bg_color};
                border-radius: 16px;
                border: none;
            }}
            """
        )

        layout = QVBoxLayout(cell)
        layout.setContentsMargins(7, 6, 7, 7)
        layout.setSpacing(4)

        indicator = QLabel()
        indicator.setFixedSize(26, 8)
        indicator.setStyleSheet(
            """
            background-color: rgba(20, 20, 20, 255);
            border-radius: 4px;
            """
        )

        value_label = QLabel(value)
        value_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        value_label.setFont(QFont("Arial", 13, QFont.Weight.Bold))
        value_label.setStyleSheet("color: white; background-color: transparent;")

        layout.addWidget(indicator, alignment=Qt.AlignmentFlag.AlignHCenter)
        layout.addStretch()
        layout.addWidget(value_label)
        layout.addStretch()

        return cell, indicator, value_label

    def _build_back_button(self):
        """สร้างปุ่มกลับสู่หน้าหลักที่มุมล่างขวา พร้อมปุ่มรีเซ็ต"""
        button_style = """
            QPushButton {
                background-color: rgba(120, 120, 120, 200);
                color: white;
                border-radius: 10px;
                border: 2px solid rgba(255, 255, 255, 180);
            }
            QPushButton:hover {
                background-color: rgba(140, 140, 140, 220);
            }
            QPushButton:pressed {
                background-color: rgba(100, 100, 100, 180);
            }
        """
        reset_btn = QPushButton("초기화")
        reset_btn.setFixedSize(95, 42)
        reset_btn.setFont(QFont("Arial", 12, QFont.Weight.Bold))
        reset_btn.setStyleSheet(button_style)
        reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        reset_btn.setParent(self._overlay)
        reset_btn.clicked.connect(self._on_reset_clicked)

        back_btn = QPushButton("뒤로")
        back_btn.setFixedSize(85, 42)
        back_btn.setFont(QFont("Arial", 12, QFont.Weight.Bold))
        back_btn.setStyleSheet(button_style)
        back_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        back_btn.setParent(self._overlay)
        back_btn.clicked.connect(self._on_back_clicked)
        
        # เก็บ reference สำหรับปรับตำแหน่ง
        self._reset_btn = reset_btn
        self._back_btn = back_btn
        reset_btn.show()
        back_btn.show()
        
        # ปรับตำแหน่งให้อยู่มุมล่างขวา
        self._adjust_back_button_position()
    
    def _adjust_back_button_position(self):
        """ปรับตำแหน่งปุ่มกลับและปุ่มรีเซ็ตให้อยู่มุมล่างขวา"""
        if hasattr(self, "_back_btn") and hasattr(self, "_reset_btn"):
            overlay_rect = self._overlay.geometry()
            margin = 20
            spacing = 12
            back_width = self._back_btn.width()
            back_height = self._back_btn.height()
            reset_width = self._reset_btn.width()
            btn_y = overlay_rect.height() - back_height - margin

            back_x = overlay_rect.width() - back_width - margin
            reset_x = back_x - spacing - reset_width

            self._back_btn.setGeometry(back_x, btn_y, back_width, back_height)
            self._reset_btn.setGeometry(reset_x, btn_y, reset_width, back_height)
    
    def _update_manual_indicators(self):
        """อัพเดทสีของ indicators ในคอลัมน์ 수동 설정 ตามข้อมูลที่บันทึกไว้"""
        for stage_name, indicator in self._manual_indicators.items():
            value = self._saved_heights.get(stage_name)
            if value is None:
                indicator_style = """
                    background-color: rgba(20, 20, 20, 255);
                    border-radius: 4px;
                """
                display_value = "---"
            else:
                indicator_style = (
                    """
                    background-color: rgba(91, 255, 75, 255);
                    border-radius: 4px;
                    """
                    if value > 0
                    else """
                    background-color: rgba(20, 20, 20, 255);
                    border-radius: 4px;
                    """
                )
                display_value = f"{value} mm"

            indicator.setStyleSheet(indicator_style)

            # อัพเดทค่าที่แสดงใน cell
            if stage_name in self._manual_value_labels:
                self._manual_value_labels[stage_name].setText(display_value)
    
    def _on_reset_clicked(self):
        """รีเซ็ตข้อมูล stage_heights.json"""
        confirm = QMessageBox(self)
        confirm.setIcon(QMessageBox.Icon.Warning)
        confirm.setWindowTitle("재설정 확인")
        confirm.setText("저장된 높이 정보를 모두 초기화하시겠습니까?")
        confirm.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        confirm.setDefaultButton(QMessageBox.StandardButton.No)
        style_message_box(confirm)
        result = confirm.exec()

        if result == QMessageBox.StandardButton.Yes:
            self._reset_stage_heights()

    def _reset_stage_heights(self):
        """เขียนไฟล์ stage_heights.json ใหม่และอัพเดท UI"""
        self._saved_heights = {}
        try:
            self._heights_file.write_text(
                json.dumps(self._saved_heights, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            self._update_manual_indicators()
            self.stage_heights_reset.emit(self._saved_heights)
            complete = QMessageBox(self)
            complete.setIcon(QMessageBox.Icon.Information)
            complete.setWindowTitle("완료")
            complete.setText("모든 저장된 높이가 초기화되었습니다.")
            complete.setStandardButtons(QMessageBox.StandardButton.Ok)
            style_message_box(complete)
            complete.exec()
        except Exception as e:
            error_dialog = QMessageBox(self)
            error_dialog.setIcon(QMessageBox.Icon.Critical)
            error_dialog.setWindowTitle("오류")
            error_dialog.setText(f"데이터를 초기화할 수 없습니다: {e}")
            error_dialog.setStandardButtons(QMessageBox.StandardButton.Ok)
            style_message_box(error_dialog)
            error_dialog.exec()
    
    def _on_back_clicked(self):
        """จัดการเมื่อกดปุ่มกลับ"""
        self.back_to_main.emit()
    
    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_background_pixmap()
        if hasattr(self, "_panel_container"):
            self._adjust_panel_position()
        if hasattr(self, "_camera_widget"):
            self._adjust_camera_position()
        if hasattr(self, "_back_btn"):
            self._adjust_back_button_position()
    
    def _setup_height_input(self):
        """ตั้งค่าเซ็นเซอร์ความสูง"""
        if distance_sensor and distance_sensor.ensure_sensor_connected():
            self._distance_sensor_available = True
            try:
                distance_sensor.print_distance_sensor_status()
            except Exception:
                pass
            self._distance_poll_timer = QTimer(self)
            self._distance_poll_timer.setInterval(100)
            self._distance_poll_timer.timeout.connect(self._poll_distance_sensor)
            self._distance_poll_timer.start()
        else:
            print("⚠️ Distance sensor is not available")

    def _setup_weight_input(self):
        """ตั้งค่าเซ็นเซอร์น้ำหนัก"""
        if weight_sensor and getattr(weight_sensor, "ADS1115_AVAILABLE", False):
            self._weight_sensor_available = True
            try:
                weight_sensor.print_weight_sensor_status()
            except Exception:
                pass
            self._weight_poll_timer = QTimer(self)
            self._weight_poll_timer.setInterval(100)
            self._weight_poll_timer.timeout.connect(self._poll_weight_sensor)
            self._weight_poll_timer.start()
        else:
            print("⚠️ Weight sensor is not available")

    def _poll_weight_sensor(self):
        """อ่านค่าจากเซ็นเซอร์น้ำหนัก"""
        if not weight_sensor:
            return
        
        # ตรวจสอบสถานะการเชื่อมต่อ
        if not self._weight_sensor_available:
            # พยายามเชื่อมต่อใหม่
            if hasattr(weight_sensor, 'ensure_weight_sensor_connected'):
                if weight_sensor.ensure_weight_sensor_connected():
                    self._weight_sensor_available = True
                    print("✅ Weight sensor connected successfully")
            return
        
        try:
            _, _, weight_value = weight_sensor.read_weight_filtered()
            if isinstance(weight_value, (int, float)):
                self.current_weight = weight_value
                if hasattr(self, "load_value"):
                    self.load_value.setText(f"{int(weight_value)} kg")
        except RuntimeError as exc:
            # ถ้าเซ็นเซอร์ขาดหายไป ให้ทำการ reconnect
            print(f"⚠️ Failed to read weight from sensor: {exc}")
            self._weight_sensor_available = False
            # จะพยายาม reconnect ในครั้งถัดไป
        except Exception as exc:
            print(f"⚠️ Failed to read weight from sensor: {exc}")

    def _poll_distance_sensor(self):
        """อ่านค่าจากเซ็นเซอร์ความสูง"""
        if not distance_sensor:
            return
        
        # ตรวจสอบสถานะการเชื่อมต่อ
        if not self._distance_sensor_available:
            # พยายามเชื่อมต่อใหม่
            if hasattr(distance_sensor, 'ensure_sensor_connected'):
                if distance_sensor.ensure_sensor_connected():
                    self._distance_sensor_available = True
                    print("✅ Distance sensor connected successfully")
            return
        
        try:
            distance_value = distance_sensor.read_distance_mm()
            if distance_value is not None and isinstance(distance_value, (int, float)):
                self.current_height = distance_value
                if hasattr(self, "height_value"):
                    self.height_value.setText(f"{int(distance_value)} mm")
        except Exception as exc:
            # ถ้าเซ็นเซอร์ขาดหายไป ให้ทำการ reconnect
            print(f"⚠️ Failed to read height from sensor: {exc}")
            self._distance_sensor_available = False
            # จะพยายาม reconnect ในครั้งถัดไป

    def hideEvent(self, event):
        """ซ่อนหน้าต่าง settings"""
        super().hideEvent(event)
        # หยุด timer อัพเดทภาพเมื่อซ่อน settings
        if hasattr(self, "_camera_update_timer") and self._camera_update_timer:
            self._camera_update_timer.stop()
        # หยุด timer อัพเดทเซ็นเซอร์เมื่อซ่อน settings
        if hasattr(self, "_weight_poll_timer") and self._weight_poll_timer:
            self._weight_poll_timer.stop()
        if hasattr(self, "_distance_poll_timer") and self._distance_poll_timer:
            self._distance_poll_timer.stop()


def main():
    app = QApplication([])
    window = SettingsWindow()
    window.show()
    app.exec()


if __name__ == "__main__":
    main()

