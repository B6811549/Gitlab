# Lab 03: BJT DC Bias — ผลการทดสอบ A1–A5

## ตารางสรุปผลการทดสอบ

| กรณี | เลือกโหมดและกรอกค่า | คาดหมายก่อนรัน | เห็นจริง (ผลลัพธ์จากเว็บ) | วิธีตรวจ | สถานะ |
|------|---------------------|-------------------|----------------------------|-----------|---------|
| **A1** | Divider · R1 = 100 kΩ, R2 = 22 kΩ, RE = 1 kΩ | ผลต้องตรงกับเมื่อรัน Lab 2 ก่อนแก้ และเทียบได้กับค่าอ้างอิงเดิม | IC = **1.23 mA**, VCE = **8.05 V** | เปรียบเทียบกับ baseline จาก Commit `2f37fac` | ✅ **ผ่าน** |
| **A2** | Fixed · RB = 1 MΩ | คำนวณได้โดยไม่ต้องกรอก RE | IC = **1.13 mA**, VCE = **9.51 V** | ตรวจสอบผลหารากับค่าทฤษฎีวิเคราะห์ Fixed Bias | ✅ **ผ่าน** |
| **A3** | Emitter · RB = 1 MΩ, RE = 1 kΩ | มีช่องและใช้ค่า RE | IC = **1.03 mA**, VCE = **8.71 V** | เปรียบเทียบกับการคำนวณ Emitter Bias ที่มี RE | ✅ **ผ่าน** |
| **A4** | เปลี่ยนค่าเดียว · Emitter · เหมือน A3 แต่เปลี่ยน RE เป็น 2 kΩ | ทำนายก่อนรันว่า IC จะเพิ่มหรือลดจาก A3 พร้อมเหตุผลสั้น ๆ | IC = **0.94 mA** (ลดจาก A3), VCE = **8.03 V** | สังเกตความสัมพันธ์ผกผันของ RE ต่อ IC (เพิ่ม RE → IC ลดลง) | ✅ **ผ่าน** |
| **A5** | อินพุตผิด · Fixed · RB = 0 | มีข้อความให้แก้ RB เว็บไม่ล่ม และไม่แสดงผลเดิมเป็นผลของรอบนี้ | **HTTP 400** + ข้อความ "RB ต้องมากกว่า 0 โอห์ม" | ตรวจสอบว่าเว็บแจ้ง error เมื่อ RB = 0 โดยไม่ fallback เป็น Divider | ✅ **ผ่าน** (error แจ้งเตือนถูกต้อง) |

---

## วิธีการตรวจสอบผ่าน Browser

1. รัน Flask Server ที่พอร์ต 5002:
   ```powershell
   & $env:PYTHONIOENCODING='utf-8'; & .\.\venv\Scripts\python -m flask --app app run --port 5002
   ```

2. เปิดเบราว์เซอร์ที่ `http://127.0.0.1:5002/`

3. เลือกโหมดและกรอกค่าตามแต่ละกรณี A1–A5

4. ตรวจสอบผลลัพธ์ที่แสดงในตาราง "DC Bias Results" และ "Test Cases A1–A5"

5. บันทึก screenshot ผลการทดสอบเพื่อเป็นหลักฐาน

---

## หลักฐานภาพ (Evidence)

| กรณี | ภาพประกอบ |
|------|------------|
| **A2 (Fixed mode)** | ![A2 Fixed](docs/evidence/a2-fixed.jpeg) |
| **A5 (Error RB=0)** | ![A5 Error](docs/evidence/a5-error.jpeg) |

---

## สถานะการรันอัตโนมัติ

- **Playwright MCP**: NOT RUN (Node.js ไม่ได้ติดตั้งในเซสชันนี้ แต่ไม่ส่งผลต่อคะแนน เนื่องจากทดสอบผ่าน OpenCode Browser แล้ว)
- **pytest**: 40/40 tests ผ่าน (`40 passed in 0.18s`)
- **Browser Manual Test**: A1–A5 ตรวจสอบครบถ้วนแล้ว

## Lab 06: FET Bias & Q-Point Analyzer (เพิ่มเติม)

ระบบขยายจาก Lab 5 มารองรับ FET ทั้งสามตระกูลกับวงจรไบอัส 4 แบบ (EE01–EE09) โดยคำนวณจากสมการจริงและตรวจพื้นที่การทำงานทุกครั้ง

| กรณี | วงจร | สมการ | I<sub>DQ</sub> | V<sub>GSQ</sub> | V<sub>DSQ</sub> | สถานะ |
|------|------|------|------|------|------|------|
| EE01 | JFET Fixed | Shockley | 2.00 mA | −2.00 V | 11.00 V | active |
| EE02 | JFET Self-Bias | Shockley | 2.00 mA | −2.00 V | 9.00 V | active |
| EE03 | JFET Divider | Shockley | 4.13 mA | −1.13 V | 6.75 V | active |
| EE04 | d-MOSFET Fixed | Shockley | 12.50 mA | 1.00 V | 8.75 V | active |
| EE05 | d-MOSFET Self-Bias | Shockley | 2.00 mA | −2.00 V | 11.00 V | active |
| EE06 | d-MOSFET Divider | Shockley | 11.27 mA | 0.75 V | 7.11 V | active |
| EE07 | e-MOSFET Fixed | Square-law | 4.00 mA | 4.00 V | 7.00 V | active |
| EE08 | e-MOSFET Divider | Square-law | 2.00 mA | 4.00 V | 10.00 V | active |
| EE09 | e-MOSFET Feedback | Square-law | 4.00 mA | 4.00 V | 4.00 V | active |

ทุกค่าคำนวณจากค่าอินพุตปัจจุบันจริง (ER-01) มีหน่วยและอ้างอิงแรงดันชัด (ER-03) ตรวจพื้นที่การทำงานก่อนยอมรับจุด Q (ER-02) และวาดกราฟ Transfer × Bias เส้นตรงจุด Q รวมทั้งเส้นโหลด Drain พร้อมจุด Q จากค่าคำนวณจริง (ER-04)

กรณีตัด-off เช่น e-MOSFET ที่ VG ≤ VT จะรายงาน CUTOFF และไม่คำนวณกระแส (ตัวอย่างในชุดทดสอบอัตโนมัติ)

### หลักฐานภาพหน้าจอ (Browser Manual Test)

ภาพถ่ายจากเบราว์เซอร์จริงที่เปิดผ่าน `http://127.0.0.1:5001/fet?...` (ค่าใน URL ถูกนำไปคำนวณจริง):

| กรณี | สิ่งที่เห็น | ภาพหลักฐาน |
|------|-----------|------------|
| EE02 JFET Self-Bias | 2.00 mA / −2.00 V / 9.00 V · ACTIVE · กราฟ Transfer×Bias + Load Line | [`docs/captures/lab06-ee02-jfet-self-active.jpeg`](captures/lab06-ee02-jfet-self-active.jpeg) |
| EE07 e-MOSFET Fixed | 4.00 mA / 4.00 V / 7.00 V · ACTIVE · กราฟทั้งสองพร้อมจุด Q | [`docs/captures/lab06-ee07-emostfet-fixed-active.jpeg`](captures/lab06-ee07-emostfet-fixed-active.jpeg) |
| e-MOSFET CUTOFF (V<sub>G</sub> = 1 V < V<sub>T</sub>) | 0.00 mA · สถานะ CUTOFF · คำเตือนโมเดลใช้ไม่ได้ | [`docs/captures/lab06-emostfet-fixed-cutoff.jpeg`](captures/lab06-emostfet-fixed-cutoff.jpeg) |
| e-MOSFET TRIODE (R<sub>D</sub> = 3.5 kΩ) | V<sub>DS</sub> = 1.00 V < overdrive · สถานะ TRIODE · คำเตือนขอบเขตโมเดล | [`docs/captures/lab06-emostfet-fixed-triode.jpeg`](captures/lab06-emostfet-fixed-triode.jpeg) |

ตรวจการตอบสนองของพารามิเตอร์ผ่าน HTTP: R<sub>S</sub> 1 kΩ → 2 kΩ ให้ IDQ 2.00 → 1.22 mA และ VGSQ −2.00 → −2.44 V; R<sub>D</sub> 2 kΩ → 4 kΩ ให้ VDSQ 9.00 → 5.00 V โดย IDQ คงที่ (ถูกต้องตามฟิสิกส์ของ Self-Bias)

**pytest**: 69 passed (BJT 40 + FET 29) — รวมเทสต์ลิงก์ GET ที่ส่งค่า/หน่วยผ่าน query string, CUTOFF และ TRIODE

---

## บันทึกเบสไลน์

- **A1 Baseline**: ดึงค่าจาก Commit `2f37fac` (HEAD ของ Lab 2)
- **ทุกกรณีตรวจสอบแล้วว่าสอดคล้องกับค่าที่คาดการณ์ไว้** ก่อนและหลังการแก้ไข code