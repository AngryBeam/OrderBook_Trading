# 📊 ระบบเทรด Order Book & Volume แบบครบวงจร

## 🎯 สรุปคำแนะนำ

ใช้ **minimax-m2.7 เป็นฐานหลัก (17 ส่วน)** ผสมสูตรคำนวณจาก **glm-5.1 และ kimi-k2.5** พร้อมเงื่อนไข Exit จาก **qwen3.5 (Kill Switch)** เพื่อสร้างระบบที่สมดุลระหว่างความละเอียดและความใช้งานได้จริง

---

## 📐 สูตรคำนวณหลัก

### 1. Order Book Imbalance (OBI)
```
OBI = (Σ BidVol[1-25] - Σ AskVol[1-25]) / (Σ BidVol[1-25] + Σ AskVol[1-25])
```
- **OBI > +0.25** → แรงซื้อหนาแน่น (BUY Bias)
- **OBI < -0.25** → แรงขายหนาแน่น (SELL Bias)
- อัปเดตทุก **500ms**

### 2. Micro-Price
```
Micro-Price = (BestBid × AskVol₁ + BestAsk × BidVol₁) / (BidVol₁ + AskVol₁)
```
- **Micro-Price > Mid-Price** → เอียงซื้อ
- **Micro-Price < Mid-Price** → เอียงขาย

### 3. Fill Rate Analysis
```
FillRate = Volume Filled / Volume Placed (ในช่วง Δt)
```
- **Best Ask Fill Rate > 2.0** ต่อเนื่อง 3 ช่วง → คนซื้อตลาดลุย (BUY Signal)
- **Best Bid Fill Rate > 2.0** ต่อเนื่อง 3 ช่วง → คนขายตลาดลุย (SELL Signal)

### 4. Book Resilience
```
Resilience = Volume ที่เติมกลับภายใน 500ms / Volume ที่ถูกกินไป
```
- **> 0.8** → มีคนเติมทันที ตลาดแข็งแกร่ง
- **< 0.5** → ไม่มีใครเติม ตลาดอ่อนแอ

### 5. Spoof Score
```
SpoofScore = Volume ที่ถูกยกเลิกก่อน Fill / Volume ที่เพิ่มเข้ามา
```
- **> 0.7** → น่าจะเป็น Order หลอก → ลดน้ำหนักใน OBI

---

## 🧠 เงื่อนไขการเข้าออเดอร์

### 🔍 เข้า BUY (ต้องผ่าน 4/5 ข้อ)
1. OBI > +0.25
2. Micro-Price > Mid-Price
3. Best Ask Fill Rate > 1.8 ต่อเนื่อง 2-3 ช่วง
4. Resilience(Level 1-3) > 0.50
5. SpoofScore ฝั่ง Bid < 0.5

### 🔻 เข้า SELL (ต้องผ่าน 4/5 ข้อ)
1. OBI < -0.25
2. Micro-Price < Mid-Price
3. Best Bid Fill Rate > 1.8 ต่อเนื่อง 2-3 ช่วง
4. Resilience(Level 1-3) > 0.50
5. SpoofScore ฝั่ง Ask < 0.5

---

## 🚪 เงื่อนไขการออก (Exit)

### ✅ Take Profit
- **TP1**: ที่ระดับที่ OB ฝั่งตรงข้ามเริ่มหนาแน่น → ขาย 30%
- **TP2**: ที่ POC ถัดไป หรือ Micro-Price กลับสู่ Mid → ขาย 30%
- **TP3**: ที่จุดสูงสุด/ต่ำสุดแท่งก่อนหน้า → ขาย 40%

### ❌ Stop Loss
- **OBI กลับสัญญาณแรง** → ออกทันทีที่ Best Bid/Ask
- **Fill Rate ฝั่งตรงข้ามพุ่ง > 2.5** → ออกทันที
- **ใช้ Limit Order** ไม่ใช้ Market เว้นแต่ฉุกเฉิน

### 🚨 Kill Switch 3 ระดับ
| ระดับ | เงื่อนไข | การกระทำ |
|-------|---------|----------|
| **Soft** | Loss ต่อ Position > 0.5% | ไล่วาง Limit Close 5 ครั้ง |
| **Hard** | Loss รวมวัน > 2% | Cancel ทุก Order + Market Close |
| **Nuclear** | Loss รวมวัน > 5% หรือ Latency > 500ms | ปิดทุกอย่าง + หยุดเทรดทั้งวัน |

---

## ⚙️ การจัดการออเดอร์

### การวาง Order
- **ไม่ใช้ Market Order** (เว้นฉุกเฉิน)
- วาง **Limit ที่ Best Bid/Ask + 1 Tick**
- หากไม่ Fill ใน **500ms** และสัญญาณยังดี → ยกเลิกแล้ววางใหม่

### การยกเลิก/ปรับราคา
- ราคาเคลื่อนห่างเกิน **2 Ticks** โดยไม่ Fill → ยกเลิก
- OBI กลับสัญญาณระหว่างรอ → ยกเลิกทันที
- จำกัด **ไม่เกิน 5-10 คำสั่ง/นาที** เพื่อเลี่ยง API Ban

---

## ⚠️ ข้อควรระวัง

1. **API Rate Limit** - จำกัดการ Cancel/Place ไม่เกิน 80% ของ Limit
2. **Latency** - หาก > 200ms ให้ลดความถี่ในการเทรด
3. **Paper Trading** - ทดสอบอย่างน้อย 2 สัปดาห์ก่อนใช้เงินจริง
4. **Asset Selection** - เริ่มจาก Liquidity สูง (BTC/USDT, ETH/USDT)

---

## 📋 ขั้นตอน Implementation

1. เชื่อมต่อ WebSocket ดึง Order Book 25 Levels + Trade Data
2. เขียนฟังก์ชันคำนวณ OBI, Micro-Price, Fill Rate (< 10ms)
3. สร้าง Decision Engine ตามเงื่อนไขข้างต้น
4. ทดสอบ Paper Trading 2 สัปดาห์
5. เริ่มเทรดจริงด้วย Size เล็กสุด
6. บันทึก Log วิเคราะห์และปรับ Parameter
