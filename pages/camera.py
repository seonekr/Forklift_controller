import sys
from pathlib import Path
from typing import Optional
from threading import Thread, Lock
import time

from PySide6.QtCore import Qt, QTimer, QThread, Signal, QObject
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QLabel, QSizePolicy, QVBoxLayout, QWidget

try:
    import cv2
except ImportError:
    cv2 = None

try:
    from ultralytics import YOLO
except ImportError:
    YOLO = None

try:
    # เพิ่ม parent directory เข้า path เพื่อ import predict.py
    base_path = Path(__file__).resolve().parent.parent
    if str(base_path) not in sys.path:
        sys.path.insert(0, str(base_path))
    from predict import detect_holes, load_model
    PREDICT_AVAILABLE = True
except ImportError as e:
    PREDICT_AVAILABLE = False
    print(f"⚠️ Cannot import predict module: {e}")


class CameraWidget(QWidget):
    """Simple USB camera preview widget."""

    def __init__(
        self,
        camera_index: int = 0,
        parent: Optional[QWidget] = None,
        offset_left: int = -24,
        offset_top: int = 0,
    ):
        super().__init__(parent)
        self.camera_index = camera_index
        self._offset_left = offset_left
        self._offset_top = offset_top
        self._capture = None
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._update_frame)
        self._is_running = False
        self._reconnect_timer = QTimer(self)
        self._reconnect_timer.setSingleShot(True)
        self._reconnect_timer.timeout.connect(self._attempt_reconnect)
        self._reconnect_attempts = 0
        self._max_reconnect_attempts = 10
        self._reconnect_interval = 2000  # 2 วินาที
        self._camera_indices_to_try = [0, 1, 2]  # ลอง camera index หลายตัว
        self._current_index_idx = 0  # index ปัจจุบันใน list

        self.view = QLabel("카메라를 초기화하는 중입니다…")
        self.view.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        self.view.setStyleSheet(
            """
            background-color: transparent;
            border: none;
            border-radius: 0px;
            color: rgba(255, 255, 255, 180);
            font: 600 18px 'Arial';
            """
        )
        self.view.setFixedWidth(600)  # ตั้งความกว้างคงที่
        self.view.setFixedHeight(480)  # ตั้งความสูงคงที่
        self.view.setScaledContents(False)
        self.view.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(self._offset_left, self._offset_top, 0, 0)
        layout.addWidget(self.view)

        self._current_pixmap = None  # เก็บ pixmap ปัจจุบันเพื่อแชร์ให้หน้าอื่น
        
        # ใช้ predict.py สำหรับตรวจจับรู
        self._model = None
        self._use_predict = PREDICT_AVAILABLE
        self._detection_enabled = True  # เปิด/ปิดการตรวจจับ
        self._detection_interval = 10  # ตรวจจับทุก 10 เฟรม (ลดความถี่มากขึ้น)
        self._frame_counter = 0
        self._current_detections = []  # เก็บ bounding boxes ปัจจุบัน
        self._detection_lock = Lock()  # สำหรับ thread safety
        self._is_detecting = False  # ตรวจสอบว่ากำลังตรวจจับอยู่หรือไม่
        
        if self._use_predict:
            # โหลดโมเดลผ่าน predict.py
            self._model = load_model()
            if self._model is None:
                print("⚠️ ไม่สามารถโหลดโมเดลได้")
                self._use_predict = False

        self.start_camera()


    def start_camera(self):
        """Start capturing from USB camera."""
        if self._is_running:
            return

        if cv2 is None:
            self.view.setText("opencv-python 라이브러리가 준비되지 않았습니다\n'opencv-python'을 설치하세요")
            return

        # ลอง camera_index หลายตัว
        backend = cv2.CAP_DSHOW if sys.platform.startswith("win") else cv2.CAP_ANY
        found_camera = False
        
        for idx in self._camera_indices_to_try:
            try:
                self._capture = cv2.VideoCapture(idx, backend)
                if self._capture and self._capture.isOpened():
                    # ทดสอบอ่านเฟรมเพื่อยืนยันว่ากล้องทำงานจริง
                    ret, _ = self._capture.read()
                    if ret:
                        self.camera_index = idx
                        found_camera = True
                        print(f"✅ Camera found at index {idx}")
                        break
                    else:
                        self._capture.release()
                        self._capture = None
                else:
                    if self._capture:
                        self._capture.release()
                        self._capture = None
            except Exception as e:
                print(f"⚠️ Failed to open camera index {idx}: {e}")
                if self._capture:
                    try:
                        self._capture.release()
                    except:
                        pass
                    self._capture = None
        
        if not found_camera:
            indices_str = ", ".join(map(str, self._camera_indices_to_try))
            self.view.setText(f"USB 카메라를 찾을 수 없습니다\n(시도한 인덱스: {indices_str})")
            self._capture = None
            return

        # ตั้งค่าความละเอียดพื้นฐาน (ลดลงเพื่อเพิ่มความเร็ว)
        self._capture.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        self._capture.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        
        # ตั้งค่า FPS ของกล้อง
        self._capture.set(cv2.CAP_PROP_FPS, 30)

        self._timer.start(33)  # ~30 FPS สำหรับแสดงผล
        self._is_running = True
        self.view.setText("카메라 연결 중…")

    def get_current_pixmap(self):
        """คืนค่า pixmap ปัจจุบันเพื่อให้หน้าอื่นใช้"""
        return self._current_pixmap
    
    def stop_camera(self):
        """Stop capturing and release camera."""
        if self._timer.isActive():
            self._timer.stop()
        if self._capture:
            self._capture.release()
            self._capture = None
        self._is_running = False

    def _update_frame(self):
        # ตรวจสอบการเชื่อมต่อกล้อง
        if not (self._capture and self._capture.isOpened()):
            # ถ้ากล้องขาดหายไป ให้พยายาม reconnect
            if not self._reconnect_timer.isActive():
                self._attempt_reconnect()
            return

        ret, frame = self._capture.read()
        if not ret:
            # ถ้าอ่านภาพไม่ได้ อาจจะกล้องขาดหายไป
            if not self._reconnect_timer.isActive():
                self._attempt_reconnect()
            return
        
        # ถ้าเชื่อมต่อสำเร็จ ให้รีเซ็ตตัวนับ
        self._reconnect_attempts = 0

        # ตรวจจับรูด้วย predict.py (ลดความถี่)
        self._frame_counter += 1
        should_detect = (self._frame_counter % self._detection_interval == 0) and \
                       self._use_predict and self._model is not None and \
                       self._detection_enabled and not self._is_detecting
        
        if should_detect:
            # ตรวจจับใน thread แยกเพื่อไม่ให้บล็อก UI
            self._is_detecting = True
            Thread(target=self._detect_in_thread, args=(frame.copy(),), daemon=True).start()
        
        # วาด bounding boxes จาก detection ล่าสุดทับเฟรมปัจจุบัน
        with self._detection_lock:
            if self._current_detections:
                for det in self._current_detections:
                    x1, y1, x2, y2 = det['bbox']
                    label = f"{det['class_name']} {det['confidence']:.2f}"
                    color = (0, 255, 0)  # สีเขียว
                    
                    # วาด bounding box
                    cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
                    
                    # วาด label
                    (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
                    cv2.rectangle(frame, (x1, max(0, y1 - th - 6)), (x1 + tw + 6, y1), color, -1)
                    cv2.putText(frame, label, (x1 + 3, max(15, y1 - 3)),
                               cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 2, cv2.LINE_AA)

        # แสดงเฟรมปัจจุบันทันที (ไม่รอ detection)
        frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        height, width, _ = frame.shape
        image = QImage(frame.data, width, height, width * 3, QImage.Format_RGB888).copy()
        pixmap = QPixmap.fromImage(image)
        
        # Scale ให้พอดีกับความกว้างของ view และรักษาอัตราส่วน
        # เพื่อให้ส่วนบนของภาพแสดงทั้งหมด
        view_width = self.view.width()
        scaled_pixmap = pixmap.scaledToWidth(
            view_width,
            Qt.TransformationMode.SmoothTransformation
        )
        self.view.setPixmap(scaled_pixmap)
        self._current_pixmap = scaled_pixmap  # เก็บเพื่อแชร์ให้หน้าอื่น
    
    def _detect_in_thread(self, frame):
        """ตรวจจับใน thread แยก"""
        try:
            # ใช้ฟังก์ชัน detect_holes จาก predict.py
            detected_frame, detections = detect_holes(
                frame, 
                model=self._model, 
                conf_threshold=0.25,
                detect_pallet=True  # ตรวจจับทั้ง pallet และ hole
            )
            
            # เก็บ detections เพื่อวาดทับเฟรมปัจจุบัน
            with self._detection_lock:
                self._current_detections = detections
                # Debug: แสดงจำนวน detections
                if detections:
                    print(f"✅ พบ {len(detections)} detections")
        except Exception as e:
            print(f"⚠️ Detection error: {e}")
            import traceback
            traceback.print_exc()
        finally:
            self._is_detecting = False

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if isinstance(self.view.pixmap(), QPixmap):
            # Scale ให้พอดีกับความกว้างของ view และรักษาอัตราส่วน
            view_width = self.view.width()
            self.view.setPixmap(
                self.view.pixmap().scaledToWidth(
                    view_width,
                    Qt.TransformationMode.SmoothTransformation
                )
            )

    def _attempt_reconnect(self):
        """พยายามเชื่อมต่อกล้องใหม่"""
        if self._reconnect_attempts >= self._max_reconnect_attempts:
            self.view.setText("카메라에 연결할 수 없습니다\n프로그램을 다시 시작하세요")
            return
        
        self._reconnect_attempts += 1
        self.view.setText(f"카메라 재연결 중... ({self._reconnect_attempts}/{self._max_reconnect_attempts})")
        # ปิดการเชื่อมต่อเก่าถ้ามี
        if self._capture:
            try:
                self._capture.release()
            except Exception:
                pass
            self._capture = None
        
        # พยายามเชื่อมต่อใหม่ โดยลอง camera_index หลายตัว
        backend = cv2.CAP_DSHOW if sys.platform.startswith("win") else cv2.CAP_ANY
        found_camera = False
        
        for idx in self._camera_indices_to_try:
            try:
                self._capture = cv2.VideoCapture(idx, backend)
                if self._capture and self._capture.isOpened():
                    # ทดสอบอ่านเฟรมเพื่อยืนยันว่ากล้องทำงานจริง
                    ret, _ = self._capture.read()
                    if ret:
                        self.camera_index = idx
                        found_camera = True
                        print(f"✅ Camera reconnected at index {idx}")
                        break
                    else:
                        self._capture.release()
                        self._capture = None
                else:
                    if self._capture:
                        self._capture.release()
                        self._capture = None
            except Exception as e:
                print(f"⚠️ Failed to reconnect camera index {idx}: {e}")
                if self._capture:
                    try:
                        self._capture.release()
                    except:
                        pass
                    self._capture = None
        
        if found_camera:
            # ตั้งค่าความละเอียดพื้นฐาน (ลดลงเพื่อเพิ่มความเร็ว)
            self._capture.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            self._capture.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            self._reconnect_attempts = 0
            self.view.setText("카메라 연결 중…")
        else:
            # ถ้ายังเชื่อมต่อไม่ได้ ให้ลองใหม่ในภายหลัง
            self._reconnect_timer.start(self._reconnect_interval)

    def closeEvent(self, event):
        self.stop_camera()
        if self._reconnect_timer.isActive():
            self._reconnect_timer.stop()
        super().closeEvent(event)

