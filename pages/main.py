from pathlib import Path
import json

from PySide6.QtCore import Qt, QSize, Signal, QTimer, QPoint
from PySide6.QtGui import QFont, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QMainWindow,
    QMessageBox,
    QWidget,
    QStackedLayout,
    QHBoxLayout,
    QVBoxLayout,
    QPushButton,
    QButtonGroup,
    QSizePolicy,
)
from utils.dialogs import style_message_box
from pages.camera import CameraWidget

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


class ForkliftWindow(QWidget):
    settings_requested = Signal()
    logout_requested = Signal()
    heights_updated = Signal(dict)  # Signal เมื่อมีการอัพเดทความสูง
    emergency_stop_requested = Signal()  # Signal เมื่อกดปุ่มหยุดฉุกเฉิน
    manual_lift_requested = Signal()  # Signal เมื่อสั่งยก Forklift แบบทันที
    manual_lower_requested = Signal()  # Signal เมื่อสั่งลดระดับ Forklift แบบทันที
    """หน้าต่างหลักที่แสดงพื้นหลังจากไฟล์ GB.jpg"""

    def __init__(self):
        super().__init__()
        self.setMinimumSize(QSize(800, 480))

        base_path = Path(__file__).resolve().parent.parent
        self._heights_file = base_path / "stage_heights.json"
        self._stage_heights = self._load_stage_heights()
        self.current_height = 0  # เริ่มต้นด้วยค่าศูนย์จนกว่าจะได้รับการบันทึก
        self.current_weight = 0
        self._last_sensor_value = 0
        self._last_weight_value = 0
        self.sensor_zero_offset = 0
        self.weight_zero_offset = 0
        self._is_authenticated = False  # เริ่มต้นด้วย False (ต้อง login ด้วย PIN)
        self._weight_sensor_available = False
        self._weight_poll_timer = None
        self._distance_sensor_available = False
        self._distance_poll_timer = None

        self._active_stage = None
        self._active_manual_button = None

        self._init_layers()
        self._build_stage_panel()
        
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

    def _setup_height_input(self):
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
            self._process_weight_value(weight_value)
        except RuntimeError as exc:
            # ถ้าเซ็นเซอร์ขาดหายไป ให้ทำการ reconnect
            print(f"⚠️ Failed to read weight from sensor: {exc}")
            self._weight_sensor_available = False
            # จะพยายาม reconnect ในครั้งถัดไป
        except Exception as exc:
            print(f"⚠️ Failed to read weight from sensor: {exc}")

    def _process_weight_value(self, new_weight):
        if not isinstance(new_weight, (int, float)):
            return
        self._last_weight_value = new_weight
        adjusted_weight = new_weight - self.weight_zero_offset
        if adjusted_weight != self.current_weight:
            self.current_weight = adjusted_weight
            if hasattr(self, "weight_value_label"):
                self.weight_value_label.setText(str(int(adjusted_weight)))

    def _poll_distance_sensor(self):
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
            if distance_value is not None:
                self._process_height_value(distance_value)
            # ถ้า distance_value เป็น None แสดงว่าอาจจะเซ็นเซอร์ขาดหายไป
            # แต่ไม่ต้องทำอะไร เพราะ ensure_sensor_connected() ใน read_distance_mm() จะจัดการ reconnect เอง
            # และมีการตรวจสอบ timeout (2 วินาที) ภายใน read_distance_mm() แล้ว
        except Exception as exc:
            # ถ้าเซ็นเซอร์ขาดหายไป ให้ทำการ reconnect
            print(f"⚠️ Failed to read height from sensor: {exc}")
            self._distance_sensor_available = False
            # จะพยายาม reconnect ในครั้งถัดไป

    def _process_height_value(self, new_height):
        if not isinstance(new_height, (int, float)):
            return
        self._last_sensor_value = new_height
        adjusted_height = new_height - self.sensor_zero_offset
        if adjusted_height != self.current_height:
            self.current_height = adjusted_height
            if hasattr(self, "height_value_label"):
                self.height_value_label.setText(str(int(adjusted_height)))
            # อัพเดทไฟสถานะของปุ่ม stage
            self._update_active_stage_match_indicator()

    def _save_stage_heights(self):
        """บันทึกข้อมูลความสูงของแต่ละชั้นลงไฟล์"""
        try:
            self._heights_file.write_text(json.dumps(self._stage_heights, indent=2, ensure_ascii=False), encoding="utf-8")
            self.heights_updated.emit(self._stage_heights)
        except Exception as e:
            print(f"Error saving stage heights: {e}")

    def _save_current_height_to_stage(self, stage_index: int):
        """บันทึกความสูงปัจจุบันลงในชั้นที่เลือก"""
        if not self._is_authenticated:
            return  # ไม่สามารถบันทึกความสูงได้ถ้าไม่ได้ authenticate
        # stage_index: 0=5단, 1=4단, 2=3단, 3=2단, 4=1단
        # แปลงเป็น: 5단=stage_5, 4단=stage_4, 3단=stage_3, 2단=stage_2, 1단=stage_1
        stage_number = 5 - stage_index  # 0→5, 1→4, 2→3, 3→2, 4→1
        stage_name = f"stage_{stage_number}"
        self._update_stage_button_display(stage_number, self.current_height, save=True)
        self._update_active_stage_match_indicator()
        
        # แสดงข้อความยืนยัน
        msg = QMessageBox(self.window())
        msg.setIcon(QMessageBox.Icon.Information)
        msg.setWindowTitle("저장 완료")
        msg.setText(f"{stage_number}단에 높이 {self.current_height} mm를 저장했습니다")
        msg.setStandardButtons(QMessageBox.StandardButton.Ok)
        style_message_box(msg)
        msg.exec()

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

        # โหลดรูปภาพพื้นหลังสำหรับแต่ละ stage
        base_path = Path(__file__).resolve().parent.parent
        self._stage_backgrounds = {}
        stage_images = [
            ("Picture1.jpg", 4),  # stage_id 4 = 1단
            ("Picture2.jpg", 3),  # stage_id 3 = 2단
            ("Picture3.jpg", 2),  # stage_id 2 = 3단
            ("Picture4.jpg", 1),  # stage_id 1 = 4단
            ("Picture5.jpg", 0),  # stage_id 0 = 5단
        ]
        
        for image_name, stage_id in stage_images:
            img_path = base_path / image_name
            pixmap = QPixmap(str(img_path))
            if not pixmap.isNull():
                self._stage_backgrounds[stage_id] = pixmap
            else:
                print(f"⚠️ Failed to load {image_name}")
        
        # โหลดรูปภาพเริ่มต้น (GB.jpg) หรือใช้รูป stage แรกถ้าไม่มี
        pix_path = base_path / "GB.jpg"
        default_pixmap = QPixmap(str(pix_path))
        if default_pixmap.isNull():
            # ถ้าไม่มี GB.jpg ให้ใช้รูปแรกที่มี
            if self._stage_backgrounds:
                first_stage_id = min(self._stage_backgrounds.keys())
                default_pixmap = self._stage_backgrounds[first_stage_id]
            else:
                self._background_label.setText("GB.jpg 파일을 찾을 수 없습니다")
                self._background_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
                return
        
        # เก็บพื้นหลังเริ่มต้นไว้
        self._default_background_pixmap = default_pixmap
        self._background_pixmap = default_pixmap.copy()
        self._update_background_pixmap()

        self._overlay_layout = QHBoxLayout(self._overlay)
        self._overlay_layout.setContentsMargins(0, 8, 8, 8)
        self._overlay_layout.setSpacing(12)

        self._left_column_container = QWidget()
        self._left_column_container.setSizePolicy(
            QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding
        )
        self._left_column_layout = QVBoxLayout(self._left_column_container)
        self._left_column_layout.setContentsMargins(0, 0, 0, 0)
        self._left_column_layout.setSpacing(8)  # ลด spacing เพื่อให้ชิดกัน

        self._status_widget = self._build_status_strip()
        self._left_column_layout.addWidget(
            self._status_widget, alignment=Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
        )
        
        self._camera_container = self._build_camera_section()
        # เพิ่ม flag เพื่อติดตามสถานะการแสดงกล้อง
        self._camera_visible = True
        self._left_column_layout.addWidget(
            self._camera_container, alignment=Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
        )
        
        # ตั้งค่าให้ container สามารถรับ mouse event และเพิ่ม double click handler
        self._camera_container.mouseDoubleClickEvent = lambda event: self._on_camera_double_click(event)
        self._camera_container.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)

        self._overlay_layout.addWidget(self._left_column_container, alignment=Qt.AlignmentFlag.AlignLeft)
        self._overlay_layout.addStretch()

        # สร้างปุ่มยกแบบแมนนวลทับบนพื้นที่กล้อง
        self._create_manual_lift_button()

    def _build_camera_section(self):
        container = QWidget()
        # ตั้งขนาดให้พอดีกับ view (600x480) โดยไม่ต้องมีพื้นที่ว่าง
        container.setFixedSize(600, 480)
        container.setStyleSheet(
            """
            QWidget {
                background-color: transparent;
                border-radius: 0px;
                border: none;
            }
            """
        )
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self._camera_widget = CameraWidget(parent=container, offset_left=-32, offset_top=2)
        # ตั้งขนาดให้เท่ากับ container เพื่อไม่ให้มีพื้นที่ว่าง
        self._camera_widget.setFixedSize(600, 480)
        layout.addWidget(self._camera_widget)
        
        # เพิ่ม flag เพื่อติดตามสถานะการแสดงกล้อง
        self._camera_visible = True
        
        # ตั้งค่าให้ container สามารถรับ mouse event
        container.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        
        return container

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_background_pixmap()
        self._position_manual_lift_button()

    def _update_background_pixmap(self):
        if not hasattr(self, "_background_pixmap") or self._background_pixmap.isNull():
            return
        # ตรวจสอบ size ก่อนเพื่อป้องกันการ scale เมื่อ size เป็น 0
        widget_size = self.size()
        if widget_size.width() <= 0 or widget_size.height() <= 0:
            return
        scaled = self._background_pixmap.scaled(
            widget_size,
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        self._background_label.setPixmap(scaled)
        # บังคับให้อัพเดท UI ทันที
        self._background_label.repaint()
        QApplication.processEvents()

    def _change_background_by_stage(self, stage_id: int):
        """เปลี่ยนพื้นหลังตาม stage ที่เลือก"""
        if hasattr(self, "_stage_backgrounds") and stage_id in self._stage_backgrounds:
            # ใช้ copy() เพื่อป้องกันปัญหาการ reference
            self._background_pixmap = self._stage_backgrounds[stage_id].copy()
            # อัพเดทพื้นหลังทันที
            self._update_background_pixmap()

    def _get_stage_target_height(self, stage_index: int):
        """คืนค่าความสูงเป้าหมายของปุ่ม stage ที่ระบุ"""
        stage_number = 5 - stage_index  # stage_5 -> index 0
        return self._stage_heights.get(f"stage_{stage_number}")

    def _update_active_stage_match_indicator(self):
        """อัพเดทไฟสถานะของปุ่ม stage ตามค่าความสูงปัจจุบัน"""
        if not hasattr(self, "stage_buttons"):
            return

        # รีเซ็ตสถานะของทุกปุ่มก่อน
        for button in self.stage_buttons:
            button.set_match_state(False)

        if self._active_stage is None:
            return

        target_height = self._get_stage_target_height(self._active_stage)
        if target_height is None:
            self.stage_buttons[self._active_stage].set_match_state(False)
            return

        try:
            target_value = int(target_height)
            current_value = int(self.current_height)
        except (TypeError, ValueError):
            self.stage_buttons[self._active_stage].set_match_state(False)
            return

        is_match = current_value == target_value
        self.stage_buttons[self._active_stage].set_match_state(is_match)
        if is_match and getattr(self, "_active_manual_button", None) is not None:
            self._clear_manual_button_selection()
# ปุ่มควบคุม
    def _build_stage_panel(self):
        panel = QWidget()
        panel.setFixedWidth(180)
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(0, 0, 0, 0)
        panel_layout.setSpacing(8)

        stages = [
            ("5단", "---", False),
            ("4단", "---", False),
            ("3단", "---", False),
            ("2단", "---", False),
            ("1단", "---", False),
        ]

        self.stage_group = QButtonGroup(self)
        self.stage_group.setExclusive(True)  # ใช้แบบ exclusive เพื่อให้คลิกปกติทำงานถูกต้อง

        self.stage_buttons = []
        for index, (stage_text, value_text, active) in enumerate(stages):
            row_widget, card_widget = self._create_stage_row(stage_text, value_text, active)
            panel_layout.addWidget(row_widget)
            self.stage_group.addButton(card_widget, id=index)
            self.stage_buttons.append(card_widget)
            
            # เชื่อม long press signal
            card_widget.long_pressed.connect(lambda idx=index: self._on_stage_long_pressed(idx))
            # เชื่อม uncheck signal สำหรับ double click
            card_widget.uncheck_requested.connect(lambda idx=index: self._on_stage_unchecked(idx))
            
            if active:
                card_widget.setChecked(True)
                self._active_stage = index

        self.stage_group.idClicked.connect(self._handle_stage_clicked)
# ขอบของแผงควบคุม
        panel_layout.addSpacing(10)
        panel_layout.addStretch(1)

        # สร้าง container สำหรับปุ่ม logout และ settings (เรียงแนวนอน)
        buttons_container = QWidget()
        buttons_layout = QHBoxLayout(buttons_container)
        buttons_layout.setContentsMargins(0, 0, 0, 0)
        buttons_layout.setSpacing(8)

        self.logout_btn = QPushButton("로그아웃")
        self.logout_btn.setMinimumSize(120, 44)
        self.logout_btn.setFont(QFont("Arial", 11, QFont.Weight.Bold))
        self.logout_btn.setStyleSheet(
            """
            QPushButton {
                background-color: rgba(200, 80, 80, 180);
                color: white;
                border: 2px solid rgba(255, 255, 255, 180);
                border-radius: 10px;
            }
            QPushButton::hover {
                background-color: rgba(220, 100, 100, 200);
            }
            QPushButton::pressed {
                background-color: rgba(180, 60, 60, 160);
            }
            """
        )
        self.logout_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.logout_btn.clicked.connect(self.logout_requested.emit)

        self.settings_btn = QPushButton("⚙")
        self.settings_btn.setFixedSize(44, 44)
        self.settings_btn.setStyleSheet(
            """
            QPushButton {
                background-color: rgba(0, 0, 0, 160);
                color: white;
                border: 2px solid rgba(255, 255, 255, 180);
                border-radius: 10px;
                font-size: 20px;
            }
            QPushButton::hover {
                background-color: rgba(40, 40, 40, 200);
            }
            """
        )
        self.settings_btn.clicked.connect(self.settings_requested.emit)

        buttons_layout.addWidget(self.settings_btn)
        buttons_layout.addWidget(self.logout_btn)
        buttons_layout.addStretch()

        panel_layout.addWidget(buttons_container, alignment=Qt.AlignmentFlag.AlignRight)

        self._overlay_layout.addWidget(panel)
        self._apply_saved_heights_to_stage_buttons()

    def _build_status_strip(self):
        container = QWidget()
        layout = QHBoxLayout(container)
        layout.setSpacing(18)
        layout.setContentsMargins(6, 0, 0, 0)

        def build_block(prefix: str, value: str, unit: str, clickable: bool = False):
            block_widget = QWidget()
            block = QHBoxLayout(block_widget)
            block.setSpacing(4)
            block.setContentsMargins(0, 0, 0, 0)

            if clickable:
                prefix_btn = QPushButton(prefix)
                prefix_btn.setFixedSize(52, 52)
                prefix_btn.setCursor(Qt.CursorShape.PointingHandCursor)
                prefix_btn.setStyleSheet(
                    """
                    QPushButton {
                        background-color: white;
                        color: black;
                        border-radius: 16px;
                        border: 3px solid #111;
                        font: 700 18px 'Arial';
                    }
                    QPushButton:hover {
                        background-color: rgba(240, 240, 240, 255);
                    }
                    QPushButton:pressed {
                        background-color: rgba(220, 220, 220, 255);
                    }
                    """
                )
                prefix_widget = prefix_btn
            else:
                prefix_label = QLabel(prefix)
                prefix_label.setFixedSize(52, 52)
                prefix_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
                prefix_label.setStyleSheet(
                    """
                    background-color: white;
                    color: black;
                    border-radius: 16px;
                    border: 3px solid #111;
                    font: 700 18px 'Arial';
                    """
                )
                prefix_widget = prefix_label

            value_label = QLabel(value)
            value_label.setFixedSize(110, 52)
            value_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            value_label.setStyleSheet(
                """
                background-color: white;
                color: black;
                border-radius: 16px;
                border: 3px solid #111;
                font: 700 18px 'Arial';
                """
            )

            unit_label = QLabel(unit)
            unit_label.setStyleSheet("color: white; font: 700 18px 'Arial';")

            block.addWidget(prefix_widget)
            block.addWidget(value_label)
            block.addWidget(unit_label)
            return block_widget, value_label, prefix_widget

        height_block, self.height_value_label, height_prefix = build_block("H", str(self.current_height), "mm", clickable=True)
        weight_block, self.weight_value_label, weight_prefix = build_block("W", str(self.current_weight), "kg", clickable=True)
        
        # เก็บ reference ของปุ่ม H และ W
        self.height_reset_btn = height_prefix if isinstance(height_prefix, QPushButton) else None
        self.weight_reset_btn = weight_prefix if isinstance(weight_prefix, QPushButton) else None
        
        # เชื่อม event สำหรับการคลิกที่ H และ W
        if isinstance(height_prefix, QPushButton):
            height_prefix.clicked.connect(self._reset_height)
        if isinstance(weight_prefix, QPushButton):
            weight_prefix.clicked.connect(self._reset_weight)
        
        layout.addWidget(height_block)
        layout.addWidget(weight_block)
        
        # เพิ่มปุ่มหยุดฉุกเฉิน
        self.emergency_stop_btn = QPushButton("⚠ STOP")
        self.emergency_stop_btn.setFixedSize(120, 45)
        self.emergency_stop_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.emergency_stop_btn.setFont(QFont("Arial", 16, QFont.Weight.Bold))
        self.emergency_stop_btn.setStyleSheet(
            """
            QPushButton {
                background-color: #FF4444;
                color: white;
                border-radius: 16px;
                border: 3px solid #CC0000;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #FF6666;
                border-color: #FF0000;
            }
            QPushButton:pressed {
                background-color: #CC0000;
                border-color: #990000;
            }
            """
        )
        self.emergency_stop_btn.clicked.connect(self._on_emergency_stop)
        layout.addWidget(self.emergency_stop_btn)
        
        layout.addStretch()
        return container

    def _create_manual_lift_button(self):
        """สร้างปุ่มยกแมนนวลและวางทับบนพื้นที่กล้อง"""
        if hasattr(self, "lift_btn"):
            return

        self._manual_buttons = {}

        def build_button(key, text, base_color, hover_color, pressed_color):
            btn = QPushButton(text, parent=self._overlay)
            btn.setFixedSize(120, 44)
            btn.setFont(QFont("Arial", 11, QFont.Weight.Bold))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _, k=key: self._handle_manual_button_press(k))
            btn.raise_()
            self._manual_buttons[key] = {
                "button": btn,
                "colors": (base_color, hover_color, pressed_color),
            }
            self._apply_manual_button_style(key)
            return btn

        self.lift_btn = build_button(
            "lift", "올리기", "#FF9500", "#FFB347", "#E67E00"
        )
        self.lower_btn = build_button(
            "lower", "내리기", "#4A90E2", "#6BB3FF", "#2C6CB3"
        )

        QTimer.singleShot(0, self._position_manual_lift_button)

    def _position_manual_lift_button(self):
        """อัปเดตตำแหน่งปุ่มยกให้อยู่บริเวณมุมขวาบนเลยขอบกล้องออกเล็กน้อย"""
        if not hasattr(self, "lift_btn") or not hasattr(self, "_camera_container"):
            return

        camera_pos = self._camera_container.mapTo(self._overlay, QPoint(0, 0))
        camera_width = self._camera_container.width()
        camera_height = self._camera_container.height()

        # จัดปุ่มให้อยู่มุมขวาล่างและเลยขอบกล้องออกมานิดหน่อย เพื่อไม่ทับพื้นที่ภาพ
        bottom_margin = 8  # ลด margin เพื่อให้ปุ่มลงต่ำกว่าเดิมเล็กน้อย
        outside_offset = 10
        left_shift_px = 120  # ขยับกลับเข้ามาทางซ้ายรวมราว 3 ซม. (ที่ ~96 DPI)
        x_pos = camera_pos.x() + camera_width + outside_offset - left_shift_px
        cm_to_px = 96 / 2.54  # ค่าแปลง ~96 DPI
        x_pos -= int(3.5 * cm_to_px)  # ขยับไปทางซ้าย 2 ซม. เพื่อไม่ทับปุ่มตั้งค่า
        y_pos = camera_pos.y() + camera_height - self.lift_btn.height() - bottom_margin
        y_pos -= int(0.01 * cm_to_px)  # ยกปุ่มขึ้นจากขอบล่างราว 1 ซม.

        # ป้องกันไม่ให้ปุ่มหลุดออกจาก overlay
        if hasattr(self, "lower_btn"):
            spacing = 12
            total_width = self.lift_btn.width() + spacing + self.lower_btn.width()
            x_pos = max(min(x_pos, self._overlay.width() - total_width), 0)
        else:
            x_pos = max(min(x_pos, self._overlay.width() - self.lift_btn.width()), 0)
        y_pos = max(min(y_pos, self._overlay.height() - self.lift_btn.height()), 0)

        self.lift_btn.move(x_pos, y_pos)
        self.lift_btn.raise_()

        if hasattr(self, "lower_btn"):
            spacing = 12
            lower_x = x_pos + self.lift_btn.width() + spacing
            lower_x = max(min(lower_x, self._overlay.width() - self.lower_btn.width()), 0)
            self.lower_btn.move(lower_x, y_pos)
            self.lower_btn.raise_()

    @staticmethod
    def _manual_rgba(color_hex, alpha):
        color_hex = color_hex.lstrip("#")
        r = int(color_hex[0:2], 16)
        g = int(color_hex[2:4], 16)
        b = int(color_hex[4:6], 16)
        return f"rgba({r}, {g}, {b}, {alpha})"

    def _build_manual_button_stylesheet(self, base_color, hover_color, pressed_color, alpha, text_color="#111"):
        return f"""
            QPushButton {{
                background-color: {self._manual_rgba(base_color, alpha)};
                color: {text_color};
                border: 2px solid rgba(255, 255, 255, 180);
                border-radius: 10px;
                font-weight: 700;
            }}
            QPushButton:hover {{
                background-color: {self._manual_rgba(hover_color, alpha)};
            }}
            QPushButton:pressed {{
                background-color: {self._manual_rgba(pressed_color, alpha)};
            }}
        """

    def _apply_manual_button_style(self, key):
        if not hasattr(self, "_manual_buttons"):
            return
        button_info = self._manual_buttons.get(key)
        if not button_info:
            return
        is_active = key == getattr(self, "_active_manual_button", None)
        base_color, hover_color, pressed_color = button_info["colors"]
        if is_active:
            active_base = "#28C76F"
            active_hover = "#51E08E"
            active_pressed = "#1D9A53"
            button_info["button"].setStyleSheet(
                self._build_manual_button_stylesheet(active_base, active_hover, active_pressed, 0.95, "#FFFFFF")
            )
        else:
            button_info["button"].setStyleSheet(
                self._build_manual_button_stylesheet(base_color, hover_color, pressed_color, 0.5)
            )

    def _refresh_manual_button_styles(self):
        if not hasattr(self, "_manual_buttons"):
            return
        for key in self._manual_buttons.keys():
            self._apply_manual_button_style(key)

    def _set_active_manual_button(self, button_type: str):
        self._active_manual_button = button_type
        self._refresh_manual_button_styles()

    def _handle_manual_button_press(self, button_type: str):
        # คลิกซ้ำที่ปุ่มเดิมเพื่อยกเลิกการเลือก
        if button_type == getattr(self, "_active_manual_button", None):
            self._set_active_manual_button(None)
            return

        if button_type == "lift":
            self._on_manual_lift_clicked()
        elif button_type == "lower":
            self._on_manual_lower_clicked()
        self._set_active_manual_button(button_type)

    def _clear_manual_button_selection(self):
        self._set_active_manual_button(None)

    def _reset_stage_button_flags(self, button):
        """รีเซ็ต flag ของปุ่ม stage"""
        if hasattr(button, '_is_double_click'):
            button._is_double_click = False
        if hasattr(button, '_pending_uncheck'):
            button._pending_uncheck = False

    def _handle_stage_clicked(self, stage_id: int):
        """จัดการการคลิกปุ่มปกติ"""
        if 0 <= stage_id < len(self.stage_buttons):
            button = self.stage_buttons[stage_id]
            # ตรวจสอบ flag สำหรับ double click (ต้องตรวจสอบเสมอ)
            if hasattr(button, '_is_double_click') and button._is_double_click:
                # ถ้าเป็น double click ให้ข้ามการทำงานของ single click
                return
            # ตรวจสอบ pending uncheck - แต่ถ้า _active_stage เป็น None แล้ว แสดงว่ายกเลิกเสร็จแล้ว ให้ข้ามการตรวจสอบนี้
            if hasattr(button, '_pending_uncheck') and button._pending_uncheck and self._active_stage is not None:
                # ถ้ากำลังรอ uncheck และยังไม่ยกเลิก ให้ข้ามการทำงาน
                return
        
        # ตรวจสอบว่าเป็นปุ่มเดิมที่ถูกเลือกอยู่หรือไม่
        # ถ้าเป็นปุ่มเดิมและยังถูกเลือกอยู่ (ไม่ใช่ None) ไม่ต้องทำอะไร
        if stage_id == self._active_stage and self._active_stage is not None:
            return
        
        # เปลี่ยนพื้นหลังก่อนเพื่อให้เห็นการเปลี่ยนแปลงทันที
        self._change_background_by_stage(stage_id)
        
        # อัพเดท _active_stage
        self._active_stage = stage_id
        self._update_active_stage_match_indicator()

    def _on_stage_long_pressed(self, stage_index: int):
        """เมื่อกดค้างที่ปุ่มชั้น ให้บันทึกความสูงปัจจุบัน"""
        self._save_current_height_to_stage(stage_index)

    def _on_stage_unchecked(self, stage_index: int):
        """เมื่อดับไฟสถานะ (double click) ให้รีเซ็ต _active_stage และ uncheck ปุ่ม"""
        if self._active_stage == stage_index:
            # ชั่วคราวเปลี่ยนเป็น non-exclusive เพื่อ uncheck ได้
            self.stage_group.setExclusive(False)
            if 0 <= stage_index < len(self.stage_buttons):
                button = self.stage_buttons[stage_index]
                button.setChecked(False)
            self._active_stage = None
            # เปลี่ยนกลับเป็น exclusive
            self.stage_group.setExclusive(True)
            # เปลี่ยนกลับไปใช้พื้นหลังเริ่มต้น (GB.jpg)
            if hasattr(self, "_default_background_pixmap"):
                self._background_pixmap = self._default_background_pixmap.copy()
                self._update_background_pixmap()
            # Reset flag หลังจากหน่วงเวลาเล็กน้อยเพื่อให้การคลิกครั้งถัดไปทำงานได้
            if 0 <= stage_index < len(self.stage_buttons):
                button = self.stage_buttons[stage_index]
                QTimer.singleShot(300, lambda: self._reset_stage_button_flags(button))
        # อัพเดทไฟสถานะ (ปิดทั้งหมด)
        self._update_active_stage_match_indicator()

    def set_settings_button_visible(self, visible: bool):
        """แสดงหรือซ่อนปุ่ม settings"""
        self.settings_btn.setVisible(visible)

    def set_logout_button_visible(self, visible: bool):
        """แสดงหรือซ่อนปุ่ม logout"""
        self.logout_btn.setVisible(visible)

    def set_logout_button_text(self, text: str):
        """เปลี่ยนข้อความปุ่ม logout"""
        self.logout_btn.setText(text)

    def _on_manual_lift_clicked(self):
        """สั่งยก Forklift แบบทันที"""
        self.manual_lift_requested.emit()
        print("⬆️ Manual forklift lift requested")

    def _on_manual_lower_clicked(self):
        """สั่งลด Forklift แบบทันที"""
        self.manual_lower_requested.emit()
        print("⬇️ Manual forklift lower requested")

    def set_authenticated_mode(self, enabled: bool):
        """เปิด/ปิดฟีเจอร์ที่ต้อง authenticate (ตั้งค่า 0 และบันทึกความสูง)"""
        self._is_authenticated = enabled
        
        # Enable/disable ปุ่มตั้งค่า 0
        if self.height_reset_btn:
            self.height_reset_btn.setEnabled(enabled)
            if not enabled:
                # เปลี่ยนเป็น disabled style
                self.height_reset_btn.setStyleSheet("""
                    QPushButton {
                        background-color: rgba(200, 200, 200, 200);
                        color: rgba(100, 100, 100, 255);
                        border-radius: 16px;
                        border: 3px solid rgba(150, 150, 150, 255);
                        font: 700 18px 'Arial';
                    }
                """)
            else:
                # เปลี่ยนกลับเป็น style ปกติ
                self.height_reset_btn.setStyleSheet("""
                    QPushButton {
                        background-color: white;
                        color: black;
                        border-radius: 16px;
                        border: 3px solid #111;
                        font: 700 18px 'Arial';
                    }
                    QPushButton:hover {
                        background-color: rgba(240, 240, 240, 255);
                    }
                    QPushButton:pressed {
                        background-color: rgba(220, 220, 220, 255);
                    }
                """)
        
        if self.weight_reset_btn:
            self.weight_reset_btn.setEnabled(enabled)
            if not enabled:
                # เปลี่ยนเป็น disabled style
                self.weight_reset_btn.setStyleSheet("""
                    QPushButton {
                        background-color: rgba(200, 200, 200, 200);
                        color: rgba(100, 100, 100, 255);
                        border-radius: 16px;
                        border: 3px solid rgba(150, 150, 150, 255);
                        font: 700 18px 'Arial';
                    }
                """)
            else:
                # เปลี่ยนกลับเป็น style ปกติ
                self.weight_reset_btn.setStyleSheet("""
                    QPushButton {
                        background-color: white;
                        color: black;
                        border-radius: 16px;
                        border: 3px solid #111;
                        font: 700 18px 'Arial';
                    }
                    QPushButton:hover {
                        background-color: rgba(240, 240, 240, 255);
                    }
                    QPushButton:pressed {
                        background-color: rgba(220, 220, 220, 255);
                    }
                """)
        
        # Enable/disable long press บน stage buttons
        if hasattr(self, 'stage_buttons'):
            for btn in self.stage_buttons:
                if hasattr(btn, 'set_long_press_enabled'):
                    btn.set_long_press_enabled(enabled)

    def _reset_height(self):
        """ตั้งค่าความสูงเป็น 0"""
        if not self._is_authenticated:
            return  # ไม่สามารถตั้งค่า 0 ได้ถ้าไม่ได้ authenticate
        # ตั้ง offset ให้เท่ากับค่าปัจจุบันของเซ็นเซอร์ เพื่อให้จุดนี้เป็น 0
        self.sensor_zero_offset = self._last_sensor_value
        # คำนวณค่าปัจจุบันใหม่ (ควรเป็น 0)
        self.current_height = self._last_sensor_value - self.sensor_zero_offset
        if hasattr(self, 'height_value_label'):
            self.height_value_label.setText(str(int(self.current_height)))

    def _reset_weight(self):
        """ตั้งค่าน้ำหนักเป็น 0"""
        if not self._is_authenticated:
            return  # ไม่สามารถตั้งค่า 0 ได้ถ้าไม่ได้ authenticate
        # ตั้ง offset ให้เท่ากับค่าปัจจุบันของเซ็นเซอร์ เพื่อให้จุดนี้เป็น 0
        self.weight_zero_offset = self._last_weight_value
        # คำนวณค่าปัจจุบันใหม่ (ควรเป็น 0)
        self.current_weight = self._last_weight_value - self.weight_zero_offset
        if hasattr(self, 'weight_value_label'):
            self.weight_value_label.setText(str(int(self.current_weight)))

    def _on_emergency_stop(self):
        """จัดการเมื่อกดปุ่มหยุดฉุกเฉิน"""
        # ส่ง signal เพื่อให้หน้าอื่นๆ ทราบและทำงานทันที
        self.emergency_stop_requested.emit()

        # TODO: เพิ่มการทำงานหยุดฉุกเฉินจริงๆ เช่น:
        # - หยุดเซ็นเซอร์
        # - หยุดมอเตอร์
        # - บันทึกสถานะ
        print("🛑 Emergency stop activated!")
        self._clear_manual_button_selection()
        if self._active_stage is not None:
            self._on_stage_unchecked(self._active_stage)

    def set_current_height(self, height: int):
        """ตั้งค่าความสูงปัจจุบัน"""
        self.current_height = height
        if hasattr(self, 'height_value_label'):
            self.height_value_label.setText(str(height))

    def _apply_saved_heights_to_stage_buttons(self):
        """อัพเดทค่าที่แสดงบนปุ่มตามข้อมูลที่บันทึกไว้"""
        for stage_number in range(1, 6):
            height = self._stage_heights.get(f"stage_{stage_number}")
            self._update_stage_button_display(stage_number, height, save=False)
        self._update_active_stage_match_indicator()

    def on_stage_heights_reset(self, heights: dict):
        """อัพเดทข้อมูลความสูงเมื่อถูกรีเซ็ตจากหน้า settings"""
        self._stage_heights = heights or {}
        self._apply_saved_heights_to_stage_buttons()

    def _update_stage_button_display(self, stage_number: int, height, save: bool = False):
        """อัพเดทข้อความของปุ่มชั้น"""
        stage_index = 5 - stage_number  # stage_5 -> index 0
        if 0 <= stage_index < len(self.stage_buttons):
            button = self.stage_buttons[stage_index]
            display_text = f"{height} mm" if height is not None else "---"
            button.set_value_text(display_text)
        if save and height is not None:
            self._stage_heights[f"stage_{stage_number}"] = height
            self._save_stage_heights()

    def _create_stage_row(self, stage_label: str, value_label: str, active: bool):
        row = QWidget()
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(10)

        left_label = QLabel(stage_label)
        left_label.setFont(QFont("Arial", 14, QFont.Weight.Bold))
        left_label.setStyleSheet("color: white;")

        card = StageButton(value_text=value_label, active=active)

        row_layout.addWidget(left_label)
        row_layout.addWidget(card, stretch=1)
        return row, card

    def get_camera_widget(self):
        """คืนค่า camera widget เพื่อให้หน้าอื่นใช้ร่วมกัน"""
        return self._camera_widget if hasattr(self, "_camera_widget") else None

    def _on_camera_double_click(self, event):
        """จัดการเมื่อ double click ที่พื้นที่กล้อง"""
        if event.button() == Qt.MouseButton.LeftButton:
            self._toggle_camera_visibility()
        # เรียก super() เพื่อให้ event ถูกจัดการต่อไป
        QWidget.mouseDoubleClickEvent(self._camera_container, event)

    def _toggle_camera_visibility(self):
        """สลับการแสดง/ซ่อนกล้อง"""
        if self._camera_visible:
            # ซ่อนกล้อง (ซ่อนแค่ camera widget ไม่ใช่ container เพื่อให้ยัง double click ได้)
            if hasattr(self, "_camera_widget") and self._camera_widget:
                self._camera_widget.setVisible(False)
                self._camera_widget.stop_camera()
            self._camera_visible = False
            print("📷 Camera hidden")
        else:
            # แสดงกล้อง
            if hasattr(self, "_camera_widget") and self._camera_widget:
                self._camera_widget.setVisible(True)
                self._camera_widget.start_camera()
            self._camera_visible = True
            print("📷 Camera shown")

    def closeEvent(self, event):
        if hasattr(self, "_camera_widget"):
            self._camera_widget.stop_camera()
        super().closeEvent(event)


class StageButton(QPushButton):
    long_pressed = Signal()  # Signal เมื่อกดค้าง
    uncheck_requested = Signal()  # Signal เมื่อต้องการ uncheck ปุ่ม
    
    def __init__(self, value_text: str, active: bool = False):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(active)
        self.setObjectName("StageButton")
        self.setFixedHeight(70)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(
            """
            QPushButton#StageButton {
                background-color: rgba(60, 90, 120, 180);
                border-radius: 18px;
                border: 2px solid rgba(255, 255, 255, 190);
            }
            QPushButton#StageButton:pressed {
                background-color: rgba(70, 110, 145, 200);
            }
            """
        )
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 10)
        layout.setSpacing(6)

        self._indicator = QLabel()
        self._indicator.setFixedSize(28, 8)

        self._value_label = QLabel(value_text)
        self._value_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._value_label.setFont(QFont("Arial", 16, QFont.Weight.Bold))
        self._value_label.setStyleSheet("color: white;")

        layout.addWidget(self._indicator, alignment=Qt.AlignmentFlag.AlignHCenter)
        layout.addStretch()
        layout.addWidget(self._value_label)
        layout.addStretch()

        self.toggled.connect(self._update_styles)
        self._update_styles()
        
        # สำหรับ long press detection
        self._long_press_timer = QTimer(self)
        self._long_press_timer.setSingleShot(True)
        self._long_press_timer.timeout.connect(self._on_long_press)
        self._press_position = None
        self._long_press_enabled = True  # เริ่มต้นด้วย True
        self._double_click_enabled = True  # สำหรับ double click
        self._is_double_click = False  # flag สำหรับตรวจสอบว่าเป็น double click หรือไม่
        self._pending_uncheck = False  # flag สำหรับบอกว่ากำลังรอ uncheck
        self._is_match = False  # แสดงสถานะว่าความสูงตรงกับค่าที่ตั้งไว้หรือไม่
        self._was_checked_before_double_click = False  # เก็บสถานะก่อน double click

    def set_long_press_enabled(self, enabled: bool):
        """เปิด/ปิดฟีเจอร์ long press"""
        self._long_press_enabled = enabled

    def mousePressEvent(self, event):
        """เริ่มจับเวลาเมื่อกดปุ่ม"""
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_position = event.pos()
            # เก็บสถานะปัจจุบันก่อนที่จะมีการคลิก (สำหรับกรณี double click)
            if not self._pending_uncheck:
                self._was_checked_before_double_click = self.isChecked()
            if self._long_press_enabled:
                self._long_press_timer.start(1000)  # 1 วินาที
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        """หยุดจับเวลาเมื่อปล่อยปุ่ม"""
        self._long_press_timer.stop()
        # ถ้ามี pending uncheck ให้ข้ามการทำงานของ single click
        if self._pending_uncheck:
            self._press_position = None
            event.ignore()  # ป้องกันไม่ให้ single click event ทำงาน
            return
        # ถ้าเป็น double click ให้รีเซ็ต flag หลังจากหน่วงเวลาเล็กน้อย
        if self._is_double_click:
            QTimer.singleShot(200, lambda: setattr(self, '_is_double_click', False))
        self._press_position = None
        super().mouseReleaseEvent(event)

    def mouseMoveEvent(self, event):
        """หยุดจับเวลาถ้าเมาส์เลื่อนออกจากตำแหน่งกด"""
        if self._press_position and (event.pos() - self._press_position).manhattanLength() > 10:
            self._long_press_timer.stop()
        super().mouseMoveEvent(event)

    def _on_long_press(self):
        """เมื่อกดค้างครบเวลา"""
        self.long_pressed.emit()

    def mouseDoubleClickEvent(self, event):
        """เมื่อ double click ให้ดับไฟสถานะ (uncheck)"""
        if event.button() == Qt.MouseButton.LeftButton and self._double_click_enabled:
            # ตั้ง flag เพื่อบอกว่าเป็น double click
            self._is_double_click = True
            # หยุด long press timer ถ้ายังทำงานอยู่
            self._long_press_timer.stop()
            
            # ตรวจสอบสถานะก่อน single click (ถ้าปุ่มถูก check ก่อน double click)
            if self._was_checked_before_double_click:
                # ตั้ง flag เพื่อบอกว่ากำลังรอ uncheck
                self._pending_uncheck = True
                # ย้อนกลับการเปลี่ยนแปลงที่ single click ทำให้เกิดขึ้น
                if not self.isChecked():
                    self.setChecked(True)
                
                # ใช้ QTimer เพื่อหน่วงการ uncheck หลัง double click event จบ
                def uncheck_and_reset():
                    self.uncheck_requested.emit()
                    QTimer.singleShot(200, lambda: setattr(self, '_pending_uncheck', False))
                QTimer.singleShot(50, uncheck_and_reset)
        # ต้อง accept event เพื่อป้องกันการ propagate และไม่เรียก super()
        event.accept()

    def _update_styles(self):
        if self.isChecked():
            indicator_color = "#5BFF4B" if self._is_match else "#FFA500"
        else:
            indicator_color = "#0B0B0B"
        self._indicator.setStyleSheet(
            f"""
            background-color: {indicator_color};
            border-radius: 4px;
            """
        )

    def set_value_text(self, text: str):
        """ปรับข้อความที่แสดงในปุ่ม"""
        self._value_label.setText(text)

    def set_match_state(self, is_match: bool):
        """กำหนดว่าความสูงปัจจุบันตรงกับค่าของปุ่มหรือไม่"""
        self._is_match = is_match
        self._update_styles()


def main():
    app = QApplication([])
    window = ForkliftWindow()
    window.show()
    app.exec()


if __name__ == "__main__":
    main()

