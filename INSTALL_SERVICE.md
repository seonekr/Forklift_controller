# คำแนะนำการติดตั้ง Service สำหรับ Forklift GUI

ไฟล์นี้จะช่วยให้โปรแกรม Forklift GUI รันอัตโนมัติเมื่อเปิดเครื่อง Raspberry Pi 5

## ขั้นตอนการติดตั้ง

### 0. ติดตั้งแพ็กเกจที่จำเป็น (ครั้งแรกเท่านั้น)
Qt/PySide6 ต้องใช้ปลั๊กอิน `xcb` บน Raspberry Pi OS ให้ติดตั้งแพ็กเกจเหล่านี้ก่อน
```bash
sudo apt update
sudo apt install -y \
    libxcb-cursor0 \
    libxcb-icccm4 \
    libxcb-image0 \
    libxcb-keysyms1 \
    libxcb-render-util0 \
    libxkbcommon-x11-0
```
รันคำสั่งนี้เพียงครั้งเดียว หลังติดตั้งแล้วจึงทำขั้นตอนต่อไป

### 1. ตรวจสอบ path และ UID ของ user
ตรวจสอบว่าโปรเจคอยู่ที่ `/home/raspi5/FORKLIFTGUI` หรือไม่
- ถ้า path ต่างกัน ให้แก้ไข path ในไฟล์ `forklift-gui.service` และ `start_forklift.sh`

ตรวจสอบ UID ของ user `raspi5`:
```bash
id -u raspi5
```
- ถ้า UID ไม่ใช่ 1000 ให้แก้ไข `XDG_RUNTIME_DIR` ในไฟล์ `forklift-gui.service` จาก `/run/user/1000` เป็น `/run/user/<UID>` (เช่น ถ้า UID เป็น 1001 ให้เปลี่ยนเป็น `/run/user/1001`)

### 2. ให้สิทธิ์ execute กับ startup script
```bash
chmod +x start_forklift.sh
```

### 3. คัดลอก service file ไปยัง systemd
```bash
sudo cp forklift-gui.service /etc/systemd/system/
```

### 4. Reload systemd เพื่อให้รู้จัก service ใหม่
```bash
sudo systemctl daemon-reload
```

### 5. Enable service เพื่อให้รันอัตโนมัติเมื่อ boot
```bash
sudo systemctl enable forklift-gui.service
```

### 6. เริ่ม service ทันที (ไม่ต้องรอ reboot)
```bash
sudo systemctl start forklift-gui.service
```

### 7. ตรวจสอบสถานะ service
```bash
sudo systemctl status forklift-gui.service
```

## คำสั่งที่มีประโยชน์

### ดู log ของ service
```bash
sudo journalctl -u forklift-gui.service -f
```

### หยุด service
```bash
sudo systemctl stop forklift-gui.service
```

### เริ่ม service ใหม่
```bash
sudo systemctl restart forklift-gui.service
```

### ปิดการรันอัตโนมัติ (disable)
```bash
sudo systemctl disable forklift-gui.service
```

## การแก้ไขปัญหา

### ถ้าโปรแกรมไม่รัน
1. ตรวจสอบ log: `sudo journalctl -u forklift-gui.service -n 50`
2. ตรวจสอบว่า X server พร้อม: `xset q`
3. ตรวจสอบว่า virtual environment ถูกต้อง: `ls -la .venv`
4. ทดสอบรันด้วยตนเอง: `./start_forklift.sh`

### ถ้าโปรแกรมรันแต่ไม่แสดง GUI
1. ตรวจสอบ DISPLAY: `echo $DISPLAY` (ควรเป็น `:0`)
2. ตรวจสอบว่า X server ทำงาน: `ps aux | grep X`
3. ตรวจสอบ X server permissions: `xhost` (ควรมี `localuser:raspi5`)
4. ตั้งค่า X server permissions: `xhost +SI:localuser:raspi5`
5. ตรวจสอบว่าติดตั้งแพ็กเกจ Qt plugin แล้ว (ดูขั้นตอนที่ 0) ถ้าขึ้น error `Could not load the Qt platform plugin "xcb"` ให้ติดตั้ง `libxcb-cursor0` และแพ็กเกจอื่นตามขั้นตอน
6. ตรวจสอบ UID: `id -u raspi5` และแก้ไข `XDG_RUNTIME_DIR` ใน service file ถ้าจำเป็น
7. ลองรันด้วยตนเอง: `DISPLAY=:0 python3 app.py`

### ถ้าต้องการเปลี่ยน user
แก้ไขไฟล์ `/etc/systemd/system/forklift-gui.service`:
- เปลี่ยน `User=raspi5` เป็น user ที่ต้องการ
- เปลี่ยน `Group=raspi5` เป็น group ที่ต้องการ
- เปลี่ยน path ใน `WorkingDirectory` และ `ExecStart` ให้ตรงกับ user

## หมายเหตุ

- Service จะ restart อัตโนมัติถ้าโปรแกรม crash (ทุก 10 วินาที)
- Service จะรอให้ graphical.target และ display-manager พร้อมก่อนรัน
- Service จะรอให้ X server พร้อม (รอสูงสุด 30 วินาที)
- Service จะตั้งค่า X server permissions อัตโนมัติ (`xhost +SI:localuser:raspi5`)
- Service ใช้ `QT_QPA_PLATFORM=xcb` สำหรับ Qt/PySide6
- Service ใช้ `XDG_RUNTIME_DIR` สำหรับ Qt runtime (ตรวจสอบ UID ก่อนใช้งาน)

