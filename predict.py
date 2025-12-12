from ultralytics import YOLO
import os
import cv2
import numpy as np
from pathlib import Path
from typing import Optional, Tuple

# ค่าคงที่สำหรับการกรองขนาด
PAL_MIN_W, PAL_MIN_H = 100, 50  # ขนาดขั้นต่ำของส้อม (ความกว้าง, ความสูง) ในหน่วยพิกเซล
HOLE_MIN_W, HOLE_MIN_H = 70, 20  # ขนาดขั้นต่ำของรู (ความกว้าง, ความสูง) ในหน่วยพิกเซล

# ระบบสีสำหรับการแสดงผล (คงที่)
def get_color(cls_id: int):
    """สร้างสีแบบแฮชสำหรับแต่ละ class"""
    rng = np.random.default_rng(seed=cls_id)
    return tuple(int(x) for x in rng.integers(64, 255, size=3))  # BGR

# ตัวแปร global สำหรับเก็บโมเดล
_model = None
_model_path = None

def load_model(model_path: Optional[str] = None) -> Optional[YOLO]:
    """
    โหลดโมเดล YOLO
    Args:
        model_path: เส้นทางไปยังไฟล์โมเดล (ถ้าไม่ระบุจะใช้ค่า default)
    Returns:
        YOLO model object หรือ None ถ้าโหลดไม่สำเร็จ
    """
    global _model, _model_path
    
    # ถ้าโมเดลถูกโหลดแล้วและ path เดิม ให้คืนค่าโมเดลเดิม
    if _model is not None and (model_path is None or model_path == _model_path):
        return _model
    
    # กำหนด path เริ่มต้น
    if model_path is None:
        # ลองหาโมเดลในหลายตำแหน่ง
        possible_paths = [
            # "model/best.pt",
            "yolov12s1_train_params_purified_model/weights/best.pt",
        ]
        for path in possible_paths:
            if os.path.exists(path):
                model_path = path
                break
        
        if model_path is None:
            print("⚠️ ไม่พบไฟล์โมเดล")
            return None
    
    if not os.path.exists(model_path):
        print(f"⚠️ ไม่พบไฟล์โมเดล: {model_path}")
        return None
    
    try:
        _model = YOLO(model_path)
        _model_path = model_path
        print(f"✅ โหลดโมเดลสำเร็จ: {model_path}")
        return _model
    except Exception as e:
        print(f"⚠️ ไม่สามารถโหลดโมเดลได้: {e}")
        _model = None
        return None

def detect_holes(frame, model: Optional[YOLO] = None, conf_threshold: float = 0.25, 
                 detect_pallet: bool = False) -> Tuple[np.ndarray, list]:
    """
    ตรวจจับรู (และส้อมถ้าต้องการ) ในเฟรม
    Args:
        frame: ภาพ BGR จาก OpenCV
        model: YOLO model (ถ้าไม่ระบุจะใช้โมเดลที่โหลดไว้แล้ว)
        conf_threshold: confidence threshold (default: 0.25)
        detect_pallet: ถ้า True จะตรวจจับส้อมด้วย (class 0)
    Returns:
        (annotated_frame, detections): ภาพที่วาด bounding box แล้ว และรายการ detections
    """
    global _model
    
    # โหลดโมเดลถ้ายังไม่ได้โหลด
    if model is None:
        model = _model
        if model is None:
            model = load_model()
            if model is None:
                return frame, []
    
    # ลดขนาดภาพก่อนตรวจจับเพื่อเพิ่มความเร็ว
    original_shape = frame.shape[:2]
    original_frame = frame.copy()  # เก็บภาพต้นฉบับไว้
    
    # ถ้าภาพใหญ่เกินไป ให้ลดขนาดก่อน
    max_size = 416  # เพิ่มขึ้นเล็กน้อยเพื่อความแม่นยำ
    scale = 1.0
    if max(original_shape) > max_size:
        scale = max_size / max(original_shape)
        new_width = int(frame.shape[1] * scale)
        new_height = int(frame.shape[0] * scale)
        frame_small = cv2.resize(frame, (new_width, new_height), interpolation=cv2.INTER_LINEAR)
    else:
        frame_small = frame
        scale = 1.0
    
    # ตรวจจับ
    results = model.predict(
        frame_small,
        conf=conf_threshold,
        verbose=False,
        device='cpu',
        imgsz=640,  # เพิ่มขึ้นเล็กน้อยเพื่อความแม่นยำ
        half=False
    )
    
    result = results[0]
    img = original_frame.copy()  # ใช้ภาพต้นฉบับสำหรับวาด
    detections = []
    
    if result.boxes is not None and len(result.boxes) > 0:
        xyxy = result.boxes.xyxy.cpu().numpy()  # (N, 4)
        confs = result.boxes.conf.cpu().numpy()  # (N,)
        clses = result.boxes.cls.cpu().numpy().astype(int)  # (N,)
        names = result.names  # class names
        
        # ไม่แปลงพิกัดที่นี่ จะแปลงใน loop ข้างล่าง
        
        CLASS_CONF = {
            0: 0.25,  # pallet
            1: 0.25,  # hole
        }
        DEFAULT_CONF = 0.66
        
        keep_idx = []
        for i, (c, cls_id) in enumerate(zip(confs, clses)):
            cls_id = int(cls_id)
            th = CLASS_CONF.get(cls_id, DEFAULT_CONF)
            
            if c >= th:
                # แปลงพิกัดก่อนคำนวณขนาด
                x1, y1, x2, y2 = xyxy[i]
                if scale != 1.0:
                    x1, y1, x2, y2 = x1 / scale, y1 / scale, x2 / scale, y2 / scale
                x1, y1, x2, y2 = int(x1), int(y1), int(x2), int(y2)
                w_box, h_box = (x2 - x1), (y2 - y1)
                
                # กรองตาม class และขนาด (ใช้ขนาดที่แปลงแล้วเป็นพิกเซลของภาพต้นฉบับ)
                if cls_id == 0 and detect_pallet:
                    # ตรวจจับส้อม (pallet)
                    if w_box >= PAL_MIN_W and h_box >= PAL_MIN_H:
                        keep_idx.append((i, x1, y1, x2, y2))
                elif cls_id == 1:
                    # ตรวจจับรู (hole) - ตรวจจับเสมอไม่ว่า detect_pallet จะเป็นอะไร
                    if w_box >= HOLE_MIN_W and h_box >= HOLE_MIN_H:
                        keep_idx.append((i, x1, y1, x2, y2))
        
        # วาด bounding box
        for item in keep_idx:
            if isinstance(item, tuple):
                i, x1, y1, x2, y2 = item
                w_box = x2 - x1
                h_box = y2 - y1
            else:
                i = item
                x1, y1, x2, y2 = xyxy[i]
                if scale != 1.0:
                    x1, y1, x2, y2 = x1 / scale, y1 / scale, x2 / scale, y2 / scale
                x1, y1, x2, y2 = int(x1), int(y1), int(x2), int(y2)
                w_box, h_box = (x2 - x1), (y2 - y1)
            
            cls_id = int(clses[i])
            score = float(confs[i])
            label = f"{names.get(cls_id, str(cls_id))} {score:.2f}"
            
            color = get_color(cls_id)
            
            # วาด bounding box
            cv2.rectangle(img, (x1, y1), (x2, y2), color, 2)
            
            # วาด label
            (tw, th), bl = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
            cv2.rectangle(img, (x1, max(0, y1 - th - 6)), (x1 + tw + 6, y1), color, -1)
            cv2.putText(img, label, (x1 + 3, max(15, y1 - 3)),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 2, cv2.LINE_AA)
            
            # เก็บข้อมูล detection
            detections.append({
                'class_id': cls_id,
                'class_name': names.get(cls_id, str(cls_id)),
                'confidence': score,
                'bbox': (x1, y1, x2, y2),
                'size': (w_box, h_box)
            })
    
    return img, detections

# สำหรับการทดสอบ (ถ้าต้องการรันไฟล์นี้โดยตรง)
# ถ้าไม่ต้องการใช้ส่วนนี้ สามารถลบออกได้
if __name__ == '__main__':
    import cv2
    
    # โหลดโมเดล
    model = load_model()
    if model is None:
        print("ไม่สามารถโหลดโมเดลได้")
        exit(1)
    
    # เปิดกล้อง
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("ไม่สามารถเปิดกล้องได้")
        exit(1)
    
    print("กำลังตรวจจับรู... กด 'q' เพื่อออก")
    
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        
        # ตรวจจับรู
        annotated_frame, detections = detect_holes(frame, model, detect_pallet=False)
        
        # แสดงผล
        cv2.imshow('Hole Detection', annotated_frame)
        
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break
    
    cap.release()
    cv2.destroyAllWindows()
    print("[เสร็จสิ้น]")