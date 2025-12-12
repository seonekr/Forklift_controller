import os
import serial
import time
from threading import Lock

class SDBM60:
    """คลาสสำหรับควบคุม SDBM-60 Laser Distance Sensor"""
    
    def __init__(self, port='COM8', baudrate=19200, address=0x00):
        """
        เริ่มต้นการเชื่อมต่อกับเซ็นเซอร์
        
        Parameters:
        - port: พอร์ต COM (ตามเอกสาร baudrate ควรเป็น 19200)
        - baudrate: ความเร็วในการสื่อสาร (ค่าเริ่มต้น 19200 ตามเอกสาร)
        - address: ที่อยู่ของโมดูล (0x00-0x7F, ค่าเริ่มต้น 0x00)
        """
        self.port = port
        self.baudrate = baudrate
        self.address = address
        self.ser = None
        
        # สถานะต่างๆ
        self.STATUS_CODES = {
            0x0000: "No error",
            0xFFFF: "Low supply voltage (≥2.2V)",
            0xFFFD: "Temperature too low (<-20°C)",
            0xFFFC: "Temperature too high (>+40°C)",
            0xFFFB: "Target out of range",
            0xFFFA: "Invalid measurement",
            0xFFF9: "Ambient light too bright",
            0xFFF8: "Laser signal too weak",
            0xFFF7: "Laser signal too strong",
            0xFFF6: "Hardware fault 1",
            0xFFF5: "Hardware fault 2",
            0xFFF4: "Hardware fault 3",
            0xFFF3: "Hardware fault 4",
            0xFFF2: "Hardware fault 5",
            0xFFF1: "Laser signal unstable",
            0xFFC3: "Communication error",
        }
    
    def connect(self):
        """เชื่อมต่อกับเซ็นเซอร์"""
        try:
            self.ser = serial.Serial(
                port=self.port,
                baudrate=self.baudrate,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                timeout=1
            )
            time.sleep(0.1)
            self.ser.reset_input_buffer()
            self.ser.reset_output_buffer()
            print(f"✅ Connected on {self.port} ({self.baudrate} baud)")
            return True
        except Exception as e:
            print(f"❌ Connection failed: {e}")
            return False
    
    def disconnect(self):
        """ตัดการเชื่อมต่อ"""
        if self.ser and self.ser.is_open:
            self.ser.close()
            print("🔌 Disconnected")
    
    def _calculate_checksum(self, data):
        """คำนวณ checksum (ผลรวมของ byte ที่ 1-7, ไม่รวม 0xAA)"""
        return sum(data[1:]) & 0xFF
    
    def _send_command(self, register, data_bytes=None, read=False):
        """
        ส่งคำสั่งไปยังเซ็นเซอร์
        
        Parameters:
        - register: ที่อยื่ register (2 bytes)
        - data_bytes: ข้อมูลที่จะส่ง (list of bytes)
        - read: True=อ่าน, False=เขียน
        """
        if not self.ser or not self.ser.is_open:
            print("❌ Sensor is not connected")
            return None
        
        # สร้างคำสั่ง
        cmd = [0xAA]  # Header
        
        # R/W bit + Address
        if read:
            cmd.append(0x80 | (self.address & 0x7F))
        else:
            cmd.append(self.address & 0x7F)
        
        # Register (2 bytes)
        cmd.append((register >> 8) & 0xFF)
        cmd.append(register & 0xFF)
        
        # Data bytes
        if data_bytes:
            cmd.extend(data_bytes)
        
        # Checksum
        checksum = self._calculate_checksum(cmd)
        cmd.append(checksum)
        
        # ส่งคำสั่ง
        try:
            self.ser.write(bytes(cmd))
            print(f"📤 Sent: {' '.join([f'{b:02X}' for b in cmd])}")
            time.sleep(0.1)
            
            # อ่านการตอบกลับ
            if self.ser.in_waiting > 0:
                response = self.ser.read(self.ser.in_waiting)
                print(f"📥 Received: {' '.join([f'{b:02X}' for b in response])}")
                return response
            else:
                print("⚠️ No response")
                return None
                
        except Exception as e:
            print(f"❌ Command error: {e}")
            return None
    
    def laser_on(self):
        """เปิดเลเซอร์"""
        print("\n🔴 Turning laser ON...")
        # Register 0x01BE, data = 0x01 (เปิด)
        data = [0x00, 0x01, 0x00, 0x01]  # valid_count, valid_bytes, data
        return self._send_command(0x01BE, data)
    
    def laser_off(self):
        """ปิดเลเซอร์"""
        print("\n⚫ Turning laser OFF...")
        # Register 0x01BE, data = 0x00 (ปิด)
        data = [0x00, 0x01, 0x00, 0x00]
        return self._send_command(0x01BE, data)
    
    def single_measurement_auto(self):
        """วัดระยะทางครั้งเดียว (โหมดอัตโนมัติ)"""
        print("\n📏 Single measurement (auto mode)...")
        # Register 0x0020, data = 0x00 (auto mode)
        data = [0x00, 0x01, 0x00, 0x00]
        response = self._send_command(0x0020, data)
        
        if response:
            return self._parse_distance(response)
        return None
    
    def single_measurement_fast(self):
        """วัดระยะทางครั้งเดียว (โหมดเร็ว)"""
        print("\n📏 Single measurement (fast mode)...")
        # Register 0x0020, data = 0x02 (fast mode)
        data = [0x00, 0x01, 0x00, 0x02]
        response = self._send_command(0x0020, data)
        
        if response:
            return self._parse_distance(response)
        return None
    
    def continuous_measurement_auto(self):
        """เริ่มวัดระยะทางแบบต่อเนื่อง (อัตโนมัติ)"""
        print("\n🔄 Start continuous measurement (auto mode)...")
        # Register 0x0020, data = 0x04 (continuous auto mode)
        data = [0x00, 0x01, 0x00, 0x04]
        return self._send_command(0x0020, data)
    
    def continuous_measurement_fast(self):
        """เริ่มวัดระยะทางแบบต่อเนื่อง (เร็ว)"""
        print("\n🔄 Start continuous measurement (fast mode)...")
        # Register 0x0020, data = 0x06 (continuous fast mode)
        data = [0x00, 0x01, 0x00, 0x06]
        return self._send_command(0x0020, data)
    
    def stop_continuous_measurement(self):
        """หยุดการวัดแบบต่อเนื่อง"""
        print("\n⏹️ Stop continuous measurement...")
        try:
            self.ser.write(b'\x58')  # ส่ง 'X' (0x58)
            time.sleep(0.1)
            self.ser.reset_input_buffer()
            print("✅ Continuous measurement stopped")
        except Exception as e:
            print(f"❌ Stop command failed: {e}")
    
    def read_continuous_data(self, duration=None):
        """
        อ่านข้อมูลจากการวัดแบบต่อเนื่อง
        
        Parameters:
        - duration: ระยะเวลาในการอ่าน (วินาที), ถ้าเป็น None จะอ่านจนกว่าจะกด Ctrl+C
        """
        if duration:
            print(f"\n📊 Reading data for {duration} seconds... (Ctrl+C to stop early)")
        else:
            print(f"\n📊 Reading data continuously... (Ctrl+C to stop)")
        
        start_time = time.time()
        count = 0
        
        try:
            while True:
                # ตรวจสอบเวลาถ้ามีกำหนด duration
                if duration and (time.time() - start_time >= duration):
                    break
                
                if self.ser.in_waiting > 0:
                    data = self.ser.read(self.ser.in_waiting)
                    
                    # Find packets starting with 0xAA
                    for i in range(len(data)):
                        if data[i] == 0xAA and i + 12 < len(data):
                            packet = data[i:i+13]
                            
                            # Verify distance packet (register 0x0022)
                            if len(packet) >= 13 and packet[3] == 0x22:
                                result = self._parse_distance(packet)
                                if result:
                                    count += 1
                                    distance_mm = result['distance_mm']
                                    distance_cm = distance_mm / 10
                                    distance_m = distance_mm / 1000
                                    quality = result['signal_quality']
                                    
                                    # Show elapsed time
                                    elapsed = time.time() - start_time
                                    print(f"[{count:4d}] ⏱️ {elapsed:6.1f}s | 📏 {distance_mm:6d} mm = {distance_cm:7.1f} cm = {distance_m:6.3f} m | 📶 Quality: {quality:4d}")
                
                time.sleep(0.01)
                
        except KeyboardInterrupt:
            print("\n⏹️ Stopped by user")
        
        elapsed_total = time.time() - start_time
        if count > 0:
            avg_rate = count / elapsed_total
            print(f"\n✅ Received {count} samples in {elapsed_total:.1f} seconds")
            print(f"   Average rate: {avg_rate:.2f} samples/sec")
        else:
            print(f"\n⚠️ No data received")
    
    def _parse_distance(self, data):
        """แปลงข้อมูลเป็นระยะทาง"""
        try:
            # ตรวจสอบว่าเป็น error packet หรือไม่
            if data[0] == 0xEE:
                error_code = (data[6] << 8) | data[7]
                error_msg = self.STATUS_CODES.get(error_code, f"Unknown error: 0x{error_code:04X}")
                print(f"❌ {error_msg}")
                return None
            
            # ตรวจสอบว่าเป็น distance packet
            if len(data) < 13 or data[0] != 0xAA or data[3] != 0x22:
                return None
            
            # แยกระยะทาง (bytes 6-9, big-endian)
            distance_bytes = data[6:10]
            distance_mm = int.from_bytes(distance_bytes, byteorder='big')
            
            # แยกคุณภาพสัญญาณ (bytes 10-11)
            signal_quality = (data[10] << 8) | data[11]
            
            return {
                'distance_mm': distance_mm,
                'distance_cm': distance_mm / 10,
                'distance_m': distance_mm / 1000,
                'signal_quality': signal_quality
            }
            
        except Exception as e:
            print(f"❌ Failed to parse distance packet: {e}")
            return None
    
    def read_voltage(self):
        """อ่านแรงดันไฟเลี้ยง"""
        print("\n🔋 Reading supply voltage...")
        response = self._send_command(0x0006, read=True)
        
        if response and len(response) >= 9:
            # แรงดันอยู่ที่ bytes 6-7 (BCD encoding)
            voltage = (response[6] << 8) | response[7]
            print(f"⚡ Voltage: {voltage} mV = {voltage/1000:.2f} V")
            return voltage
        return None
    
    def read_status(self):
        """อ่านสถานะของเซ็นเซอร์"""
        print("\n📊 Reading sensor status...")
        response = self._send_command(0x0000, read=True)
        
        if response and len(response) >= 9:
            status_code = (response[6] << 8) | response[7]
            status_msg = self.STATUS_CODES.get(status_code, f"Unknown: 0x{status_code:04X}")
            print(f"📋 Status: {status_msg}")
            return status_code
        return None


# ============================================================
# ===== Utility functions for real-time integration ==========
# ============================================================

_DEFAULT_PORT = os.getenv(
    "DISTANCE_SENSOR_PORT",
    "COM8" if os.name == "nt" else "/dev/ttyUSB0",
)
_DEFAULT_BAUDRATE = int(os.getenv("DISTANCE_SENSOR_BAUD", "19200"))

DISTANCE_SENSOR_AVAILABLE = False
_distance_sensor = None
_distance_buffer = bytearray()
_buffer_lock = Lock()
_last_distance_mm = None
_sensor_initialized = False


def ensure_sensor_connected() -> bool:
    """พยายามเชื่อมต่อเซ็นเซอร์ถ้ายังไม่เชื่อมต่อ"""
    global _distance_sensor, DISTANCE_SENSOR_AVAILABLE, _sensor_initialized
    if DISTANCE_SENSOR_AVAILABLE:
        return True
    if _sensor_initialized:
        return False

    _sensor_initialized = True
    port = _DEFAULT_PORT
    baud = _DEFAULT_BAUDRATE

    try:
        sensor = SDBM60(port=port, baudrate=baud)
        if sensor.connect():
            # เริ่มโหมดอ่านต่อเนื่องเพื่อให้เซ็นเซอร์ส่งค่าตลอดเวลา
            sensor.continuous_measurement_auto()
            _distance_sensor = sensor
            DISTANCE_SENSOR_AVAILABLE = True
            print(f"📡 Distance sensor ready on {port}")
            return True
    except Exception as exc:
        print(f"⚠️  Unable to connect to distance sensor: {exc}")

    return False


def _teardown_sensor():
    """ปิดการเชื่อมต่อเมื่อเกิดข้อผิดพลาด"""
    global _distance_sensor, DISTANCE_SENSOR_AVAILABLE, _sensor_initialized
    if _distance_sensor:
        try:
            _distance_sensor.stop_continuous_measurement()
        except Exception:
            pass
        try:
            _distance_sensor.disconnect()
        except Exception:
            pass
    _distance_sensor = None
    DISTANCE_SENSOR_AVAILABLE = False
    _sensor_initialized = False


def _feed_distance_buffer(data: bytes):
    """สะสมข้อมูล serial แล้วดึง packet ออกมาแปลงเป็นระยะ"""
    global _last_distance_mm
    if not _distance_sensor:
        return

    with _buffer_lock:
        _distance_buffer.extend(data)

        while True:
            start_idx = _find_packet_start(_distance_buffer)
            if start_idx == -1:
                _distance_buffer.clear()
                break
            if start_idx > 0:
                del _distance_buffer[:start_idx]

            if len(_distance_buffer) < 13:
                break  # ยังไม่ครบแพ็กเกจ

            packet = bytes(_distance_buffer[:13])
            del _distance_buffer[:13]
            result = _distance_sensor._parse_distance(packet)
            if result and "distance_mm" in result:
                _last_distance_mm = result["distance_mm"]


def _find_packet_start(buffer: bytearray) -> int:
    """หาจุดเริ่มต้นของ packet (0xAA หรือ 0xEE)"""
    idx_aa = buffer.find(b"\xAA")
    idx_ee = buffer.find(b"\xEE")
    candidates = [idx for idx in (idx_aa, idx_ee) if idx != -1]
    if not candidates:
        return -1
    return min(candidates)


def read_distance_mm():
    """
    อ่านค่าระยะล่าสุดจากเซ็นเซอร์
    Returns ระยะเป็นมิลลิเมตร หรือ None ถ้าไม่มีข้อมูล
    """
    if not ensure_sensor_connected():
        return None

    if not _distance_sensor or not _distance_sensor.ser:
        return None

    try:
        waiting = _distance_sensor.ser.in_waiting
        if waiting:
            data = _distance_sensor.ser.read(waiting)
            _feed_distance_buffer(data)
    except Exception as exc:
        print(f"⚠️  Failed to read distance sensor data: {exc}")
        _teardown_sensor()
        return None

    return _last_distance_mm


def print_distance_sensor_status():
    """แสดงสถานะการเชื่อมต่อเซ็นเซอร์"""
    if DISTANCE_SENSOR_AVAILABLE:
        print("📡 Distance sensor: ✅ Connected")
    else:
        print("📡 Distance sensor: ❌ Not connected")
def main():
    """ฟังก์ชันหลักสำหรับทดสอบ"""
    print("="*70)
    print("🚀 SDBM-60 Laser Distance Sensor - Reader")
    print("="*70)
    
    # สร้าง object
    sensor = SDBM60(port='COM8', baudrate=19200)
    
    # Connect
    if not sensor.connect():
        print("\n❌ Unable to connect")
        print("\n💡 Please verify:")
        print("   1. The COM port (COM8) is correct")
        print("   2. Wiring is correct:")
        print("      - Red (VCC) → 3.3V")
        print("      - Black (GND) → GND")
        print("      - Blue (TX) → USB-TTL RX")
        print("      - Yellow (RX) → USB-TTL TX")
        print("   3. The CH340 driver is installed")
        return
    
    try:
        # Menu loop
        while True:
            print("\n" + "="*70)
            print("📋 Menu:")
            print("="*70)
            print("1. Toggle laser")
            print("2. Single measurement (auto)")
            print("3. Single measurement (fast)")
            print("4. Continuous measurement 10s (auto)")
            print("5. Continuous measurement 10s (fast)")
            print("6. Continuous measurement unlimited (auto) - Ctrl+C to stop")
            print("7. Continuous measurement unlimited (fast) - Ctrl+C to stop")
            print("8. Read supply voltage")
            print("9. Read sensor status")
            print("0. Exit")
            print("="*70)
            
            choice = input("Select menu: ").strip()
            
            if choice == '1':
                laser_choice = input("Turn ON (1) or OFF (0) laser: ").strip()
                if laser_choice == '1':
                    sensor.laser_on()
                elif laser_choice == '0':
                    sensor.laser_off()
            
            elif choice == '2':
                result = sensor.single_measurement_auto()
                if result:
                    print(f"\n✅ Distance: {result['distance_mm']} mm = {result['distance_cm']:.1f} cm = {result['distance_m']:.3f} m")
                    print(f"   Signal quality: {result['signal_quality']}")
            
            elif choice == '3':
                result = sensor.single_measurement_fast()
                if result:
                    print(f"\n✅ Distance: {result['distance_mm']} mm = {result['distance_cm']:.1f} cm = {result['distance_m']:.3f} m")
                    print(f"   Signal quality: {result['signal_quality']}")
            
            elif choice == '4':
                sensor.continuous_measurement_auto()
                sensor.read_continuous_data(duration=10)
                sensor.stop_continuous_measurement()
            
            elif choice == '5':
                sensor.continuous_measurement_fast()
                sensor.read_continuous_data(duration=10)
                sensor.stop_continuous_measurement()
            
            elif choice == '6':
                sensor.continuous_measurement_auto()
                sensor.read_continuous_data(duration=None)  # Unlimited
                sensor.stop_continuous_measurement()
            
            elif choice == '7':
                sensor.continuous_measurement_fast()
                sensor.read_continuous_data(duration=None)  # Unlimited
                sensor.stop_continuous_measurement()
            
            elif choice == '8':
                sensor.read_voltage()
            
            elif choice == '9':
                sensor.read_status()
            
            elif choice == '0':
                break
            
            else:
                print("❌ Invalid menu selection")
    
    except KeyboardInterrupt:
        print("\n\n⏹️ Stopped by user")
    
    finally:
        sensor.disconnect()
        print("\n👋 Goodbye!")


if __name__ == "__main__":
    main()

