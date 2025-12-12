#!/bin/bash

# Script สำหรับเปิด ForkUI Application
# ใช้เมื่อต้องการเรียกใช้ manual หรือจาก autostart

# รอให้ระบบ boot เสร็จ
sleep 4

# ไปที่ directory ของโปรเจค
cd /home/raspi5/FORKLIFTGUI

# เปิดใช้งาน virtual environment
source .venv/bin/activate

# เรียกใช้โปรแกรม
python3 app.py