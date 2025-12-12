from PySide6.QtCore import Qt, Signal, QPoint
from PySide6.QtWidgets import QApplication, QMainWindow, QMessageBox, QStackedWidget, QWidget

from pages.pin import PinWindow
from pages.main import ForkliftWindow
from pages.change_pin import ChangePinWindow
from pages.settings import SettingsWindow
from utils.dialogs import style_message_box


class MainApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Forklift Control System")
        self.resize(800, 480)
        self.setMinimumSize(800, 480)
        self._is_authenticated = False
        # เอา title bar ออกให้หน้าต่างเป็นแบบ frameless
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint)
        
        # สร้าง QStackedWidget เป็น central widget
        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)
        
        # สร้างหน้าต่างต่างๆ
        self.pin_window = PinWindow()
        self.main_window = ForkliftWindow()
        self.change_pin_window = ChangePinWindow()
        # ส่ง camera widget จาก main ไปให้ settings เพื่อใช้กล้องตัวเดียวกัน
        camera_widget = self.main_window.get_camera_widget()
        self.settings_window = SettingsWindow(camera_widget=camera_widget)
        
        # เพิ่มหน้าต่างเข้า stack
        self.stack.addWidget(self.pin_window)
        self.stack.addWidget(self.main_window)
        self.stack.addWidget(self.change_pin_window)
        self.stack.addWidget(self.settings_window)
        
        # เชื่อม signal สำหรับเปลี่ยนหน้า
        self._connect_signals()
        
        # เริ่มต้นที่หน้า PIN
        self.stack.setCurrentWidget(self.pin_window)
    
    def _connect_signals(self):
        """เชื่อม signal ระหว่างหน้าต่าง"""
        # เมื่อ PIN ถูกต้อง ให้ไปหน้า main
        self.pin_window.pin_verified.connect(self._on_pin_verified)
        
        # เมื่อกดปุ่มเปลี่ยนรหัส ให้ไปหน้า change_pin
        self.pin_window.change_pin_requested.connect(self._on_change_pin_requested)
        
        # เมื่อกดปุ่มข้าม PIN ให้ไปหน้า main (แต่ซ่อนปุ่มตั้งค่า)
        self.pin_window.skip_pin.connect(self._on_skip_pin)
        
        # เมื่อเปลี่ยนรหัสเสร็จ ให้กลับมาหน้า PIN
        self.change_pin_window.pin_changed.connect(self._on_pin_changed)
        
        # เมื่อกดปุ่มกลับในหน้า change_pin ให้กลับมาหน้า PIN
        self.change_pin_window.back_requested.connect(self._on_back_from_change_pin)
        
        # เมื่อกดปุ่ม settings ในหน้า main ให้ไปหน้า settings
        self.main_window.settings_requested.connect(self._on_settings_requested)
        
        # เมื่อกดปุ่ม logout ในหน้า main ให้กลับไปหน้า PIN
        self.main_window.logout_requested.connect(self._on_logout_requested)
        
        # เมื่อกดปุ่มกลับในหน้า settings ให้กลับมาหน้า main
        self.settings_window.back_to_main.connect(self._on_back_from_settings)
        
        # เมื่อมีการอัพเดทความสูงที่บันทึกไว้ ให้ส่งไปยัง settings
        self.main_window.heights_updated.connect(self.settings_window.update_saved_heights)

        # เมื่อรีเซ็ตข้อมูลความสูงจากหน้า settings ให้รีเฟรช main
        self.settings_window.stage_heights_reset.connect(self._on_stage_heights_reset)
    
    def _on_pin_verified(self):
        """เมื่อ PIN ถูกต้อง ให้ไปหน้า main"""
        self._is_authenticated = True
        self.main_window.set_settings_button_visible(True)
        self.main_window.set_logout_button_visible(True)
        self.main_window.set_logout_button_text("로그아웃")
        self.main_window.set_authenticated_mode(True)  # เปิดฟีเจอร์ตั้งค่า 0 และบันทึกความสูง
        self.stack.setCurrentWidget(self.main_window)
    
    def _on_skip_pin(self):
        """เมื่อกดปุ่มข้าม PIN ให้ไปหน้า main (แต่ซ่อนปุ่มตั้งค่า)"""
        self._is_authenticated = False
        self.main_window.set_settings_button_visible(False)
        self.main_window.set_logout_button_visible(True)
        self.main_window.set_logout_button_text("PIN 페이지로")
        self.main_window.set_authenticated_mode(False)  # ปิดฟีเจอร์ตั้งค่า 0 และบันทึกความสูง
        self.stack.setCurrentWidget(self.main_window)
    
    def _on_change_pin_requested(self):
        """เมื่อกดปุ่มเปลี่ยนรหัส ให้ไปหน้า change_pin"""
        self.stack.setCurrentWidget(self.change_pin_window)
    
    def _on_pin_changed(self):
        """เมื่อเปลี่ยนรหัสเสร็จ ให้กลับมาหน้า PIN"""
        self.stack.setCurrentWidget(self.pin_window)
        # รีเซ็ตช่องกรอก PIN
        self.pin_window._glass_container.pin_input.clear()
    
    def _on_back_from_change_pin(self):
        """เมื่อกดปุ่มกลับในหน้า change_pin ให้กลับมาหน้า PIN"""
        self.stack.setCurrentWidget(self.pin_window)
    
    def _on_settings_requested(self):
        """เมื่อกดปุ่ม settings ในหน้า main ให้ไปหน้า settings"""
        # อัพเดทข้อมูลความสูงที่บันทึกไว้ก่อนเปิดหน้า settings
        self.settings_window.update_saved_heights(self.main_window._stage_heights)
        self.stack.setCurrentWidget(self.settings_window)
    
    def _on_back_from_settings(self):
        """เมื่อกดปุ่มกลับในหน้า settings ให้กลับมาหน้า main"""
        self.stack.setCurrentWidget(self.main_window)

    def _on_stage_heights_reset(self, heights: dict):
        """เมื่อรีเซ็ตข้อมูลความสูงจากหน้า settings"""
        self.main_window.on_stage_heights_reset(heights)
    
    def _on_logout_requested(self):
        """เมื่อกดปุ่ม logout/back ให้แสดง dialog ยืนยันตามสถานะการล็อกอิน"""
        if self._is_authenticated:
            title = "로그아웃 확인"
            message = "로그아웃하시겠습니까?"
        else:
            title = "로그인 화면으로 이동"
            message = "로그인 화면으로 돌아가시겠습니까?"

        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Icon.Question)
        msg.setWindowTitle(title)
        msg.setText(message)
        msg.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        msg.setDefaultButton(QMessageBox.StandardButton.No)
        style_message_box(msg, min_width=400, min_height=200)
        
        yes_btn = msg.button(QMessageBox.StandardButton.Yes)
        no_btn = msg.button(QMessageBox.StandardButton.No)
        yes_btn.setText("확인")
        no_btn.setText("취소")
        
        result = msg.exec()
        
        if result == QMessageBox.StandardButton.Yes:
            # ยืนยัน logout
            self.stack.setCurrentWidget(self.pin_window)
            # รีเซ็ตช่องกรอก PIN
            self.pin_window._glass_container.pin_input.clear()



def main():
    app = QApplication([])
    window = MainApp()
    window.show()
    app.exec()


if __name__ == "__main__":
    main()

