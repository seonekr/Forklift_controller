#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import time
import board
import busio
import adafruit_ads1x15.ads1115 as ADS
from adafruit_ads1x15.analog_in import AnalogIn

# =============================
# ====== ADS1115 + HPS-P950LV Setup =====
# =============================
# ตรวจสอบว่า ADS1115 sensor มีการเชื่อมต่อหรือไม่
ADS1115_AVAILABLE = False
ads = None
chan = None
i2c = None
V_OFFSET = 2.5  # ค่าเริ่มต้น
_sensor_initialized = False

def _initialize_weight_sensor():
    """เริ่มต้นการเชื่อมต่อกับ weight sensor"""
    global ads, chan, i2c, ADS1115_AVAILABLE, V_OFFSET, _sensor_initialized
    
    try:
        # ปิดการเชื่อมต่อเก่าถ้ามี
        if i2c:
            try:
                i2c.deinit()
            except Exception:
                pass
        
        i2c = busio.I2C(board.SCL, board.SDA)
        ads = ADS.ADS1115(i2c)
        ads.gain = 1   # Set gain
        chan = AnalogIn(ads, ADS.P0)
        ADS1115_AVAILABLE = True
        _sensor_initialized = True
        print("✅ ADS1115 sensor detected and connected successfully")
        
        # Weight calibration เมื่อมี sensor
        weight_samples = []
        for _ in range(10):  # ลดจาก CAL_SAMPLES (50) เป็น 10
            voltage = chan.voltage
            weight_samples.append(voltage)
            time.sleep(0.01)  # ลดจาก 0.05 เป็น 0.01

        if weight_samples:
            V_OFFSET = sum(weight_samples)/len(weight_samples)
            print(f"📊 ADS1115 calibrated - V_OFFSET: {V_OFFSET:.3f}V")
        
        return True
    except Exception as e:
        ADS1115_AVAILABLE = False
        _sensor_initialized = False
        print(f"⚠️  ADS1115 sensor not found or failed to connect: {e}")
        return False

# เริ่มต้นการเชื่อมต่อครั้งแรก
_initialize_weight_sensor()

# Weight calibration constants
CAL_SAMPLES = 50
WEIGHT_THRESHOLD = 5.0  # kg

V_SUPPLY = 5.0
V_FULLSCALE = 4.5
P_MAX = 950000    # Pa
AREA = 0.01       # m^2

def ensure_weight_sensor_connected():
    """ตรวจสอบและเชื่อมต่อ weight sensor ถ้ายังไม่เชื่อมต่อ"""
    global ads, chan, i2c, ADS1115_AVAILABLE
    
    # ตรวจสอบว่ามีการเชื่อมต่ออยู่แล้วหรือไม่
    if ADS1115_AVAILABLE and ads is not None and chan is not None:
        try:
            # ทดสอบการอ่านค่าเพื่อตรวจสอบว่าการเชื่อมต่อยังใช้งานได้หรือไม่
            _ = chan.voltage
            return True
        except Exception:
            # ถ้าเกิดข้อผิดพลาด ให้ทำการ reconnect
            ADS1115_AVAILABLE = False
            ads = None
            chan = None
    
    # พยายามเชื่อมต่อใหม่
    return _initialize_weight_sensor()

def read_weight_filtered():
    """อ่านค่าน้ำหนักจาก ADS1115 sensor"""
    # ตรวจสอบและเชื่อมต่อ sensor ถ้ายังไม่เชื่อมต่อ
    if not ensure_weight_sensor_connected():
        raise RuntimeError("ADS1115 sensor is not available")

    try:
        voltage = chan.voltage
        voltage_diff = voltage - V_OFFSET

        if voltage_diff < 0:
            voltage_diff = 0

        pressure = voltage_diff * (P_MAX / (V_FULLSCALE - V_OFFSET))
        force = pressure * AREA
        weight = force / 9.81
        return voltage, pressure, weight
    except Exception as e:
        # ถ้าเกิดข้อผิดพลาด ให้ทำการ reconnect และลองอีกครั้ง
        ADS1115_AVAILABLE = False
        if ensure_weight_sensor_connected():
            try:
                voltage = chan.voltage
                voltage_diff = voltage - V_OFFSET

                if voltage_diff < 0:
                    voltage_diff = 0

                pressure = voltage_diff * (P_MAX / (V_FULLSCALE - V_OFFSET))
                force = pressure * AREA
                weight = force / 9.81
                return voltage, pressure, weight
            except Exception as e2:
                raise RuntimeError(f"ADS1115 read failed: {e2}") from e2
        raise RuntimeError(f"ADS1115 read failed: {e}") from e

# ฟังก์ชันแสดงสถานะ weight sensor
def print_weight_sensor_status():
    """แสดงสถานะการเชื่อมต่อ weight sensor"""
    print(f"⚖️  ADS1115 (Weight):     {'✅ Connected' if ADS1115_AVAILABLE else '❌ Not connected'}")

# แสดงสถานะ weight sensor เมื่อโหลดไฟล์
if __name__ == "__main__":
    print_weight_sensor_status()
    # ทดสอบการอ่านข้อมูล
    for i in range(5):
        try:
            voltage, pressure, weight = read_weight_filtered()
            print(f"Test {i+1}: Voltage={voltage:.3f}V, Pressure={pressure:.2f}Pa, Weight={weight:.3f}kg")
        except RuntimeError as exc:
            print(f"Test {i+1}: {exc}")
        time.sleep(1)

