# Framework เทรดด้วย Order Book + Volume แบบเอาไป Implement ได้จริง

แนวที่คุณคิดมาคือ **microstructure trading / order-flow trading** ชัดเจนมาก  
ถ้าจะทำให้ “ใช้ได้จริง” ต้องเปลี่ยนจากการดูภาพกว้าง เป็นระบบ 4 ชั้น:

1. **Data Layer** — สร้าง local order book + trade tape ที่เชื่อถือได้  
2. **Feature Layer** — แปลง book/trade เป็นตัวเลข เช่น imbalance, fill, cancel, refill, queue  
3. **Decision Layer** — แยก regime + คิด score + ตัดสินใจเข้า/ออก  
4. **Execution Layer** — วาง/ยกเลิก/ไล่ราคา/ปิดสถานะ โดยคุม queue, latency, risk

---

## 0) หลักคิดหลักของระบบนี้

สรุปให้สั้นที่สุด:

- **Order book = เจตนา**
- **Trade ที่เกิดจริง = การลงมือ**
- **Add / Cancel / Refill = ความน่าเชื่อถือของเจตนา**
- **Queue position = เราจะโดน fill ทันหรือไม่**

ดังนั้น เวลาสัญญาณขัดกัน ให้เชื่อ:

> **ของที่โดนกินจริง (executed flow) สำคัญกว่า ของที่ตั้งโชว์อยู่ (displayed depth)**

---

# 1) ขอบเขตของกลยุทธ์

กลยุทธ์นี้เหมาะกับ:

- horizon ระดับ **100ms – 5s**
- ตลาดที่มี **L2 order book** และ **trade prints** แบบ real-time
- สินทรัพย์ที่มี liquidity พอสมควร

ไม่เหมาะกับ:

- swing trade
- ตลาดที่ spread กว้างมาก
- ตลาดที่ depth บางและเปลี่ยนเร็วเกิน latency ของคุณ

---

# 2) จุดที่ผมแนะนำ “ให้เลือกแบบนี้เลย”

มีบางเรื่องที่ควรตัดสินใจให้ชัดตั้งแต่แรก:

## 2.1 วิธีถ่วงน้ำหนัก depth
**แนะนำ:** ใช้ **exponential decay ตามระยะห่างจาก best price เป็นจำนวน ticks**  
และคำนวณหลายช่วงพร้อมกัน: **3 / 5 / 10 / 25 levels**

ไม่แนะนำให้ใช้อินเวอร์สดิสแทนซ์แรงๆ เพียงตัวเดียว เพราะมันไวเกินและแกว่งมาก โดยเฉพาะตลาดที่ quote กระชากเร็ว

### สูตร
ให้

\[
d^B_k = \frac{P^B_1 - P^B_k}{tick}, \quad
d^A_k = \frac{P^A_k - P^A_1}{tick}
\]

\[
w_k = e^{-\lambda d_k}
\]

\[
D^B_N = \sum_{k=1}^{N} w_k Q^B_k,\quad
D^A_N = \sum_{k=1}^{N} w_k Q^A_k
\]

\[
I_N = \frac{D^B_N - D^A_N}{D^B_N + D^A_N + \varepsilon}
\]

เก็บอย่างน้อย:

- \(I_3\) = trigger
- \(I_5\) = timing
- \(I_{10}\) = path
- \(I_{25}\) = context

---

## 2.2 วิธีรวมสัญญาณ
**แนะนำ:** ใช้ **2 ชั้นพร้อมกัน**
- ชั้นแรก = **gating/filter**
- ชั้นสอง = **weighted score**

เหตุผล:
- ถ้าใช้ hard rule อย่างเดียว จะกระด้างเกิน
- ถ้าใช้ score อย่างเดียว จะโดนตลาด toxic หลอกง่าย

ดังนั้นต้อง:

1. ตัดตลาดที่ไม่ควรเล่นก่อน  
2. แล้วค่อยเอา feature ที่เหลือมาสร้าง score

---

## 2.3 วิธีเข้า order
**แนะนำ:** อย่า maker-first ตลอด  
ให้เลือก **passive หรือ aggressive จาก fill model + depletion model**

หลักคิด:

- ถ้า bid ที่เราวาง **มีโอกาสโดน fill ก่อน** ด้านตรงข้ามถูกกินหมด → ใช้ passive
- ถ้า ask กำลังจะหมดก่อนที่ bid เราจะโดน fill → **ข้าม spread ด้วย marketable limit**

---

## 2.4 วิธีออกจาก position
**แนะนำ:**  
- ปกติใช้ **limit / marketable limit**
- **ไม่ใช้ pure market เป็นค่าเริ่มต้น**
- แต่ **อนุญาต pure market เฉพาะ emergency จริงๆ** เช่น book พัง, disconnect, signal collapse รุนแรง

**จุดสำคัญ:**  
สำหรับการ “รีบออก” จาก long ควรใช้ **sell marketable limit ที่ best bid**  
ไม่ใช่รอ passive ที่ best ask

- **TP / slow exit** → วางขายที่ **best ask**
- **urgent exit / flip** → วางขายที่ **best bid** แล้วไล่ลงตาม bid ใหม่

---

## 2.5 บทบาทของ Volume Profile
**แนะนำ:** ใช้ทั้ง 3 อย่างพร้อมกัน

1. **filter** — อย่า long ตรงใต้ HVN/VAH หนาๆ
2. **path analysis** — ถ้าด้านบนเป็น LVN อาจวิ่งเร็ว
3. **target** — ใช้ HVN / credible wall เป็นจุด take profit

---

# 3) ข้อจำกัดสำคัญที่ต้องยอมรับก่อน

นี่คือจุดที่หลายคนมองข้าม แต่สำคัญมาก

## 3.1 MBP vs MBO
ถ้าข้อมูลของคุณเป็น **L2 aggregated depth (MBP: Market-By-Price)**  
คุณ **ไม่เห็น order รายตัว**

ดังนั้นสิ่งต่อไปนี้เป็นแค่ **estimate** ไม่ใช่ truth:

- lifetime ของ order รายตัว
- queue position จริง
- fill vs cancel ที่ level เดียวกัน
- iceberg / hidden liquidity

ถ้า venue มี **MBO / order IDs** ให้ใช้เลย จะดีขึ้นมาก  
ถ้าไม่มี ต้องทำแบบ **inference + conservative assumptions**

---

## 3.2 Matching rule ของ venue สำคัญมาก
ต้องรู้ว่า venue นั้นเป็น:

- **FIFO**
- **Pro-rata**
- มี hidden/iceberg priority ไหม
- post-only / reduce-only / STP ใช้ยังไง
- min tick / min lot / min notional เท่าไร
- maker fee / taker fee / rebate เป็นเท่าไร

เพราะทั้งหมดนี้กระทบ:

- fill model
- queue model
- execution logic
- edge หลังหัก fee

---

## 3.3 Top 25 levels ไม่ควร hardcode ตายตัว
25 levels ใช้เป็น **ceiling** ได้  
แต่ไม่ควรถือว่า “ทุกตลาด 25 level เหมือนกัน”

แนะนำแบ่งเป็น 3 band:

- **L1–L3** = trigger
- **L4–L10** = path ข้างหน้า
- **L11–L25** = context

และให้ปรับตามสินทรัพย์ด้วย เช่นใช้ “ระยะเป็น ticks/bps” ร่วมกับจำนวน levels

---

# 4) Data Layer ที่ต้องมี

## 4.1 ข้อมูลที่ต้อง subscribe
อย่างน้อยต้องมี:

1. **L2 order book incremental updates**
2. **Trade prints**
3. **Snapshot เริ่มต้น**
4. ถ้า exchange มี:
   - checksum
   - sequence number
   - exchange timestamp
   - aggressor side  
   ให้ใช้ทั้งหมด

---

## 4.2 การสร้าง Local Book ที่ถูกต้อง
ลำดับที่ควรทำ:

1. ดึง **REST snapshot**
2. เปิด **WebSocket incremental stream**
3. เก็บ delta ไว้จนกว่า snapshot มา
4. Apply delta ตาม **sequence number**
5. ถ้า sequence gap / checksum fail:
   - mark system = `STALE`
   - cancel entries
   - resync snapshot ใหม่

**แนะนำมาก:** ทำ **periodic snapshot reconciliation** ทุก 3–10 วินาที  
เพื่อเช็คว่า local book ยังไม่ drift

---

## 4.3 Timestamp
ควรเก็บ 3 เวลาแยกกัน:

- `exchange_ts`
- `recv_ts` (เวลาที่เครื่องคุณรับ packet)
- `mono_ts` (monotonic local time)

และ sync clock ด้วย **NTP/PTP**

เพราะถ้าไม่แยกเวลา คุณจะวัดไม่ได้ว่า:

- data stale แค่ไหน
- trade/book stream ไหนมาช้ากว่า
- latency สูงจนสัญญาณหมดอายุหรือยัง

---

# 5) Feature Set หลักที่ควรคำนวณ

---

## 5.1 Mid / Spread / Microprice

### Mid
\[
m_t = \frac{P^A_1 + P^B_1}{2}
\]

### Spread
\[
s_t = P^A_1 - P^B_1
\]

### Microprice
ตัวนี้ควรใช้เป็น **short-term fair value** หลัก

\[
\mu_t = \frac{P^A_1 Q^B_1 + P^B_1 Q^A_1}{Q^A_1 + Q^B_1 + \varepsilon}
\]

### Microprice skew
\[
MP_t = \frac{\mu_t - m_t}{tick}
\]

แปลผล:
- \(MP > 0\) = book เอียงขึ้น
- \(MP < 0\) = book เอียงลง

> ถ้าคุณยังไม่ได้ให้ microprice เป็น feature หลัก ให้เพิ่มตัวนี้ก่อนเลย

---

## 5.2 Weighted Book Imbalance

ใช้สูตรในข้อ 2.1 และเก็บหลายช่วง \(I_3, I_5, I_{10}, I_{25}\)

### การแปลผล
- \(I_3\) = จังหวะสั้นมาก
- \(I_5\) = entry timing
- \(I_{25}\) = บริบท
- ถ้า \(I_5\) และ \(I_{25}\) ไปทางเดียวกัน → ดีกว่า
- ถ้า \(I_5\) bullish แต่ \(I_{25}\) bearish → scalp only

---

## 5.3 OFI — Order Flow Imbalance
ใช้สูตรมาตรฐานที่ best quote

\[
e_t =
\mathbf{1}_{P^B_t \ge P^B_{t-1}} Q^B_t
-
\mathbf{1}_{P^B_t \le P^B_{t-1}} Q^B_{t-1}
-
\mathbf{1}_{P^A_t \le P^A_{t-1}} Q^A_t
+
\mathbf{1}_{P^A_t \ge P^A_{t-1}} Q^A_{t-1}
\]

\[
OFI_W = \sum_{t \in W} e_t
\]

เก็บหลายหน้าต่าง:
- `OFI_100ms`
- `OFI_500ms`
- `OFI_2s`

OFI คือ “แรงเปลี่ยนแปลงของ quote” ไม่ใช่แค่ขนาดคงค้าง

---

## 5.4 Aggressive Trade Imbalance / CVD
ถ้ามี aggressor side:

\[
AVI_W =
\frac{V^{buy}_{aggr}(W) - V^{sell}_{aggr}(W)}
{V^{buy}_{aggr}(W) + V^{sell}_{aggr}(W) + \varepsilon}
\]

\[
CVD_t = \sum (V^{buy}_{aggr} - V^{sell}_{aggr})
\]

ถ้าไม่มี aggressor side ให้ infer ด้วย quote test / tick rule

### ใช้ดูอะไร
- Buy aggression สูง + ask ถูกกิน = bullish จริง
- Book ดูหนา แต่ sell aggression กำลังชนะ = อย่าเชื่อ book

---

## 5.5 แยก Add / Cancel / Fill
นี่คือหัวใจของระบบ

สำหรับแต่ละ side/price/level/window ให้เก็บ:

- `AddVol`
- `CancelVol`
- `ExecVol`

### ถ้าใช้ L2 MBP
เมื่อ size ที่ ask price เดิมลดลง:
- ส่วนที่ match กับ buy-aggressive trades = `Fill`
- ส่วนที่เหลือ = `Cancel`

เช่น:
- ask 100 เหลือ 60
- มี aggressive buy print 30 ที่ราคานั้น
- สรุป:
  - fill = 30
  - cancel = 10

> หมายเหตุ: ใน MBP การแยกนี้เป็น “การประมาณ” ไม่ใช่การเห็นจริงระดับ order

---

## 5.6 Fill Rate / Cancel Rate / Add Rate
แบบ normalize ด้วย exposure

\[
Exposure^A_k(W) = \int_W Q^A_k(t)\,dt
\]

\[
FillRate^A_k(W) = \frac{Fill^A_k(W)}{Exposure^A_k(W)+\varepsilon}
\]

\[
CancelRate^A_k(W) = \frac{Cancel^A_k(W)}{Exposure^A_k(W)+\varepsilon}
\]

\[
AddRate^A_k(W) = \frac{Add^A_k(W)}{W}
\]

เหมือนกันกับฝั่ง bid

### ใช้ดู
- ชั้นไหนโดนกินจริง
- ชั้นไหนมีแต่ตั้งโชว์แล้วถอน
- ชั้นไหนโดนกินแล้วเติมกลับ

---

## 5.7 HitShare
แยก “ยุบเพราะโดนกิน” กับ “ยุบเพราะถอน”

\[
HitShare^A_k =
\frac{Fill^A_k}{Fill^A_k + Cancel^A_k + \varepsilon}
\]

- สูง = ask ถูกกินจริง
- ต่ำ = ask หายเพราะ cancel มากกว่า

### ใช้กับ long
- long continuation ต้องการ **HitShare ที่ ask สูง**
- ถ้า ask หายแต่เป็น cancel ล้วนๆ ยังไม่พอ ต้องมี aggressive buy ตาม

---

## 5.8 Refill / Iceberg Proxy
โดนกินแล้วเติมกลับหรือไม่

\[
Refill^A_k =
\frac{AddAfterHit^A_k}{Fill^A_k + \varepsilon}
\]

\[
Refill^B_k =
\frac{AddAfterHit^B_k}{Fill^B_k + \varepsilon}
\]

### การตีความ
- **Ask refill สูง** = มี hidden supply / absorption → long ยาก
- **Bid refill สูง** = มีคนรับจริง → support ดี

### Iceberg proxy
ถ้าราคาค้างอยู่ที่เดิม แต่ฝั่ง ask โดนเคาะซื้อสะสมมากกว่า visible size หลายเท่า และ ask ยังอยู่:
- มีโอกาสเป็น **iceberg ask**

ตัวอย่าง rule:
\[
IcebergAsk(p,W)=
\mathbf{1}\left(
V^{buy}_{aggr}@p >
\gamma \cdot \overline{Q^A(p)}
\ \land \
Refill^A(p)>1
\ \land \
price\ not\ lifting
\right)
\]

เริ่มต้นใช้ \(\gamma = 3\)

---

## 5.9 Net Depletion + Estimated Time to Deplete (ETD)

\[
ND^A_k = Fill^A_k + Cancel^A_k - Add^A_k
\]

\[
ND^B_k = Fill^B_k + Cancel^B_k - Add^B_k
\]

ถ้า \(ND > 0\) = คิวกำลังยุบ  
ถ้า \(ND < 0\) = คิวกำลังหนาขึ้น

### ETD
\[
ETD_{ask,1:3} =
\frac{\sum_{k=1}^{3} Q^A_k}
{\max(\varepsilon,\sum_{k=1}^{3} ND^A_k / W)}
\]

\[
ETD_{bid,1:3} =
\frac{\sum_{k=1}^{3} Q^B_k}
{\max(\varepsilon,\sum_{k=1}^{3} ND^B_k / W)}
\]

### ใช้ตัดสินใจ
- ถ้า \(ETD_{ask}\) สั้นกว่าเยอะ = ด้านบนกำลังจะโดนทะลุ
- ถ้า \(ETD_{bid}\) สั้นกว่าเยอะ = ด้านล่างกำลังจะพัง

---

## 5.10 Spoof / Ghost Liquidity
แนะนำให้มีทั้ง **simple** และ **advanced**

### Simple spoof ratio
แนวคิดง่ายและใช้ได้จริงมาก:

\[
SDR_W =
\frac{CanceledVol_{life<\tau}(W)}
{AddedVol_{life<\tau}(W)+\varepsilon}
\]

โดยใช้ \(\tau = 100\text{–}300ms\)

### การใช้งาน
ถ้า `SDR` ฝั่งใด spike สูง:
- อย่าทิ้งสัญญาณ book ทั้งหมด
- แต่ให้ **down-weight สัญญาณ book**

เช่น

\[
I_N^\* = I_N \cdot (1 - \min(1, SDR))
\]

### Advanced wall credibility
\[
CredWall(p) =
z(size_p)\cdot \min\left(1,\frac{lifetime_p}{T_0}\right)\cdot HitShare_p \cdot (1-SDR_p)
\]

wall ที่น่าเชื่อถือ ต้อง:
- ใหญ่จริง
- อยู่ทนนานพอ
- ไม่ใช่ตั้งแล้วถอน
- มักโดนกินจริงบ้าง

---

## 5.11 Absorption
“โดนเคาะเยอะ แต่ราคาไม่ไป”

ตัวอย่างฝั่ง ask:

\[
AbsorbAsk(W) =
\frac{V^{buy}_{aggr}(W)}
{1 + \max(0,\Delta p^+_W/tick)}
\]

ถ้า buy aggression เยอะ แต่ราคาขึ้นน้อย → absorption สูง

### ใช้ยังไง
- long continuation ไม่ชอบ `AbsorbAsk` สูง
- ถ้า `AbsorbAsk` สูงใกล้ resistance/HVN → ระวัง reversal

---

## 5.12 Volume Profile / POC / HVN / LVN
เก็บเฉพาะ **trade volume ตามราคา** ไม่ใช่ book volume

\[
VP(p;W)=\sum_{\text{trades in }W} vol \cdot \mathbf{1}_{price=p}
\]

หา:
- **POC** = traded volume มากสุด
- **HVN** = โซน volume หนา
- **LVN** = โซน volume บาง
- **VAH / VAL** = value area 70%

### ใช้ในระบบนี้
- อย่าเปิด long ตรงใต้ HVN/VAH หนาๆ ถ้าด้านบนปิดทาง
- ถ้าด้านบนเป็น LVN + flow สนับสนุน → continuation ดี
- ใช้ HVN / credible wall เป็น TP target ได้

---

## 5.13 Book Speed / Intensity / Churn

### Book speed
\[
BookSpeed_W =
\frac{\sum_{k=1}^{N}(|\Delta Q^B_k|+|\Delta Q^A_k|)}{W}
\]

### Best quote change rate
\[
BestChangeRate = \frac{\#(\text{best changes})}{W}
\]

### Churn ratio
\[
Churn =
\frac{AddVol + CancelVol}{ExecVol + \varepsilon}
\]

### ใช้ดู regime
- speed สูง + trade flow ทางเดียว + depletion จริง = breakout mode
- churn สูงมาก + trade น้อย = noisy / spoof-heavy

---

## 5.14 Queue Position + Fill Probability
ถ้าจะใช้ passive จริง ต้องมีตัวนี้

### FIFO case
ตอนเราส่ง buy ที่ bid1:

\[
Q_{ahead,0} = Q^B_1(t_{submit^-})
\]

ประมาณคิวข้างหน้า:

\[
Q_{ahead}(t+\Delta)=
\max\left(
0,\,
Q_{ahead}(t)-TradeToBid1-\rho \cdot CancelBid1
\right)
\]

โดย \(\rho\) = สัดส่วน cancel ที่คิดว่าอยู่ “หน้าเรา”

### เวลาคาดว่าจะโดน fill
\[
E[T_{fill}] =
\frac{Q_{ahead}+q_{own}}
{\max(\varepsilon,\ TradeRate+\rho \cdot CancelRate)}
\]

### ความน่าจะเป็นโดน fill ภายใน horizon \(H\)
\[
P_{fill}(H) \approx 1-e^{-H/E[T_{fill}]}
\]

> **ข้อจำกัด:** สูตรนี้ใช้ได้ดีสุดกับ FIFO และ MBP แบบประมาณค่า  
> ถ้า venue เป็น pro-rata ต้องใช้ fill model คนละแบบ

### Pro-rata case แบบง่าย
\[
E[fill] \approx q_{own}\cdot \frac{TradeVolAtLevel}{Q_{level}}
\]

---

# 6) Regime Classification

ก่อนส่ง order ต้องรู้ตลาดอยู่ในโหมดไหน

## 6.1 Buy Continuation
ลักษณะ:
- \(I_5, I_{10} > 0\)
- \(MP > 0\)
- `OFI > 0`
- `AVI > 0`
- ask 1–3 กำลัง deplete
- ask refill ต่ำ
- ไม่มี credible ask wall ใกล้

**Action:** หา long

---

## 6.2 Sell Continuation
ตรงข้ามทุกข้อ

**Action:** หา short

---

## 6.3 Buy Absorption at Resistance
ลักษณะ:
- buy aggression สูง
- แต่ราคาไม่ยก
- ask refill สูง
- iceberg ask สูง
- HVN / credible ask wall อยู่ใกล้

**Action:** เลี่ยง long หรือเล่น short fade ขนาดเล็ก

---

## 6.4 Sell Absorption at Support
ตรงข้ามข้อบน

**Action:** เลี่ยง short หรือเล่น bounce long เล็ก

---

## 6.5 Balanced / Chop
ลักษณะ:
- imbalance ใกล้ศูนย์
- OFI แกว่ง
- refill ทั้งสองฝั่ง
- ราคาอยู่กลาง HVN / POC
- signal พลิกถี่

**Action:** ไม่เทรด

---

## 6.6 Toxic / Spoof-heavy
ลักษณะ:
- churn สูง
- spoof score สูง
- wall มาไวหายไว
- signal ไม่ persistent

**Action:** ไม่เทรด

---

## 6.7 Illiquid / Latency-degraded
ลักษณะ:
- spread กว้าง
- book lifetime สั้นกว่า latency ของเรา
- snapshot/checksum fail บ่อย
- data stale

**Action:** halt entries

---

# 7) Master Signal: ใช้ Gate + Score

---

## 7.1 Gate ก่อน
ถ้าไม่ผ่าน gate ห้ามเข้า

### Gate ขั้นต่ำ
- `spread <= 2 ticks`
- `latency < threshold`
- `not stale`
- `spoof risk` ไม่สูงเกิน
- `churn` ไม่สูงผิดปกติ
- `signal persistence >= 100–300ms`
- ไม่อยู่ regime = `BALANCED`, `TOXIC`, `ILLQUID`

---

## 7.2 Robust normalization
แนะนำใช้ robust z-score

\[
rz(x)=\frac{x-\text{median}(x)}{1.4826\cdot MAD(x)+\varepsilon}
\]

คำนวณจาก rolling calibration window เช่น 30–60 นาที

---

## 7.3 Long Score
ให้สัญญาณ book ถูก down-weight ด้วย spoof risk ก่อน

\[
I_5^\* = I_5 \cdot (1-\min(1,SDR_{100ms}))
\]

\[
I_{25}^\* = I_{25} \cdot (1-\min(1,SDR_{100ms}))
\]

แล้วใช้ score:

\[
\begin{aligned}
Score_L =\;&
0.18\,rz(I_5^\*)
+0.07\,rz(I_{25}^\*)
+0.15\,rz(MP) \\
&+0.20\,rz(OFI_{500ms})
+0.15\,rz(AVI_{500ms}) \\
&+0.10\,rz\!\left(\log\frac{ETD_{bid,1:3}+\varepsilon}{ETD_{ask,1:3}+\varepsilon}\right) \\
&+0.05\,rz(RefillBid-RefillAsk)
+0.05\,rz(HitShareAsk-HitShareBid) \\
&-0.03\,rz(AbsorbAsk-AbsorbBid)
-0.02\,rz(SpoofRisk)
-0.05\,\mathbf{1}_{ResistanceNear}
\end{aligned}
\]

### Threshold เริ่มต้น
- `Passive Long`: `Score_L > 1.2`
- `Aggressive Long`: `Score_L > 2.0`
- `Cancel working long`: `Score_L < 0.4`
- `Urgent exit long`: `Score_L < -0.8` ต่อเนื่องเกิน `100ms`

Short ก็ใช้สูตร mirrored หรือใช้ `Score_S = -Score_L` หลังสลับฝั่ง

---

# 8) Rules การเข้า Long / Short

---

## 8.1 Long Continuation Entry

### ต้องผ่านอย่างน้อย 4 จาก 6 กลุ่มนี้

**G1. Book pressure**
- \(I_5 > 0.12\)
- \(MP > 0.08\) tick

**G2. Real flow**
- `OFI_500ms > 0`
- `AVI_500ms > 0.10`

**G3. Ask side depleting**
- \(ETD_{ask,1:3} < 0.8 \cdot ETD_{bid,1:3}\)
  หรือ
- \(ND^A_1 > ND^B_1 + \theta\)

**G4. Credibility**
- `RefillAsk < 0.9`
- `HitShareAsk > 0.5`
- `SpoofAsk` ต่ำ

**G5. Path/context**
- ไม่มี credible ask wall ภายใน 2 ticks
- ด้านบนเป็น LVN/open path

**G6. Not absorbed**
- `AbsorbAsk` ไม่สูงผิดปกติ

---

## 8.2 Short Continuation Entry
กลับด้านทั้งหมด:
- imbalance ลบ
- microprice ลบ
- OFI ลบ
- sell aggression มากกว่า
- bid depleting
- bid refill ต่ำ
- ไม่มี support ใต้หนา

---

# 9) เลือก Passive หรือ Aggressive ยังไง

นี่คือจุดที่ทำให้กลยุทธ์ “ใช้งานได้จริง”

## 9.1 Passive Long ที่ bid1 เมื่อ
- \(P_{fill@bid1}(1\text{–}2s) > 0.6\)
- \(E[T_{fill@bid1}] < ETD_{ask,1:3}\)
- `Score_L > 1.2`
- edge หลัง fee ยังบวก

## 9.2 Aggressive Long ที่ ask1 เมื่อ
- `Score_L > 2.0`
- \(ETD_{ask,1:3} < E[T_{fill@bid1}]\)
- ask1–3 กำลังจะหมด
- path ด้านบนเปิด
- expected move > spread + fee + slippage

### สูตรเปรียบเทียบ edge
\[
Edge_{passive,long} =
P_{fill}\cdot E[\Delta p_H \mid fill] + Rebate
- P_{adverse}\cdot Cost_{adverse}
- Fees
\]

\[
Edge_{aggr,long} =
E[\Delta p_H]
- SpreadCost
- TakerFee
- Slippage
\]

> **หลักจำง่าย:**  
> ถ้าตลาดจะขึ้นก่อนที่ bid เราจะโดน fill → อย่ารอ passive

---

# 10) การกำหนดราคาเข้า

## 10.1 สำหรับ Passive Entry
เลือกจาก:

- `best_bid` / `best_ask`
- credible wall ที่ไม่ใช่ spoof
- HVN support/resistance ใกล้ๆ

แต่ใน microstructure horizon สั้นมาก  
ส่วนใหญ่ priority คือ:

1. best quote
2. queue realism
3. path ข้างหน้า

---

## 10.2 สำหรับ Aggressive Entry
ใช้ **marketable limit** ไม่ใช่ pure market

- Long → buy ที่ `best_ask`
- Short → sell ที่ `best_bid`

อาจใส่ price protection 1 tick ถ้าตลาดวิ่งเร็ว

---

# 11) Order Management: Cancel / Reprice / Move

---

## 11.1 State Machine ที่ควรมี
- `FLAT`
- `WORKING_ENTRY`
- `LONG_ACTIVE`
- `SHORT_ACTIVE`
- `WORKING_EXIT`
- `HALTED`

---

## 11.2 Cancel Entry เมื่อ
สำหรับ passive buy:

- `Score_L < 0.4`
- bid support หาย
- bid cancel spike
- queue ETA นานเกิน hold horizon
- resistance ด้านบนโผล่ขึ้นมาใหม่แบบ credible
- regime กลายเป็น toxic / balanced
- order age เกิน limit เช่น `> 1.0–1.5s`
- snapshot/checksum fail หรือ book stale

---

## 11.3 Reprice เมื่อ
- best bid ขยับขึ้น แล้ว long signal ยังอยู่
- order เดิมตกชั้น
- order ใหม่ยังมี fill probability ดี
- หรือ ask กำลังจะหมด → เปลี่ยนเป็น aggressive

### Reprice throttle
เพื่อกัน over-chasing:
- `min_reprice_interval = 50–100ms`
- `max_chase_count = 3–5`
- เกินนี้แล้วไม่โดน → abandon หรือ switch execution mode

---

## 11.4 Partial Fill
ถ้า entry partial fill:
- ส่วนที่โดนแล้ว → treat as active position
- ส่วนที่เหลือ → ตัดสินใจใหม่ว่าจะ chase หรือ cancel จาก signal ปัจจุบัน

---

# 12) Exit Logic

---

## 12.1 Take Profit ปกติ
ถ้า long:

- เริ่มขายออกที่ `best_ask` แบบ passive
- หรือใช้ target จาก context:
  - HVN
  - VAH
  - credible ask wall

### heuristic ที่ดีมาก
ถ้าพบ **opposing wall หนาและน่าเชื่อถือ** ให้ตั้ง TP **1 tick ก่อน wall นั้น**

\[
TP_{long} =
\min(\text{CredAskWallPrice} - 1tick,\ Entry + ExpectedMove)
\]

Short ก็ mirror กัน

---

## 12.2 Soft Stop / Signal Stop
รีบออกเมื่อ:
- score พลิกลบ
- microprice พลิกลง
- bid depleting เร็ว
- sell aggression เร่ง
- support ใต้ถูกถอน
- absorption ฝั่งตรงข้ามเพิ่ม

---

## 12.3 Hard Stop
ถึงจะใช้ signal stop ก็ยังต้องมี hard stop

ตัวอย่าง:
- `2–3 ticks`
- หรือ volatility-adjusted stop
- หรือ max loss per trade

เวลาตัดจริง ใช้ **marketable limit** ก่อน  
pure market เฉพาะ emergency เท่านั้น

---

## 12.4 Urgent Exit แบบไม่ใช้ Pure Market
ถ้าถือ long แล้วต้องรีบออก:

### วิธีที่แนะนำ
1. ส่ง **sell marketable limit ที่ best bid**
2. ถ้า best bid ขยับลง → cancel/replace ที่ best bid ใหม่
3. ถ้าไหลแรงมาก → อนุญาต `best_bid - 1 tick`
4. ถ้าเกิน `T_emergency` หรือ data ผิดปกติ → pure market ได้

### Parameter เริ่มต้น
- `reprice_interval = 75ms`
- `max_chase_count = 4`
- `T_panic = 500–1000ms`
- `T_emergency = 2000–3000ms`

> สำหรับ “รีบออก” อย่าใช้ passive ที่ best ask  
> best ask เหมาะกับ TP/slow exit มากกว่า

---

# 13) Position Sizing

อย่าใหญ่เกิน top of book

\[
Qty =
\min\Big(
Q_{max},
\frac{RiskBudget}{HardStopTicks},
\eta \cdot \min(Q^A_1,Q^B_1),
\kappa \cdot AvgTradedVolPerSec \cdot HoldSec
\Big)
\]

แนะนำค่าเริ่มต้น:
- \(\eta = 0.05 \text{ ถึง } 0.10\)
- \(\kappa = 0.10 \text{ ถึง } 0.15\)

หลักการ:
- ไม่เกิน 5–10% ของ liquidity ใกล้สุด
- continuation size > reversal size
- ถ้า spoof/churn สูง → ลด size

---

# 14) No-Trade Conditions

ระบบดีต้อง “ไม่เทรด” เป็นด้วย

ไม่เทรดเมื่อ:
- spread > 2 ticks
- book บางเกินไป
- churn สูงมาก
- spoof risk สูง
- signal flip ถี่
- อยู่กลาง HVN/POC แบบไม่มี bias
- exchange/feed stale
- sequence gap/checksum fail
- RTT ของคุณ > 30–40% ของ median best-level lifetime

---

# 15) เรื่อง venue-specific ที่ต้องใส่ใน implementation

ต้อง config แยกต่อ venue/market:

- matching rule: FIFO / pro-rata
- hidden order / iceberg priority
- post-only
- reduce-only
- self-trade prevention (STP)
- min tick
- min lot
- min notional
- maker/taker fee
- cancel/replace rate limit
- time-in-force

เพราะ logic ต่อไปนี้เปลี่ยนหมดตาม venue:
- queue estimator
- fill probability
- order type ที่ควรใช้
- edge หลังค่าธรรมเนียม

---

# 16) การปรับจำนวน levels และ bin ให้เข้ากับแต่ละตลาด

อย่ายึด top 25 ตายตัว

## 16.1 แนะนำแบบ adaptive
ใช้ 25 เป็น **cap** แต่ให้เลือกด้วยรัศมีราคา:

- `trigger band` = ภายใน `max(2 ticks, 1x median spread)`
- `path band` = ภายใน `max(5 ticks, 3x median spread)`
- `context band` = ภายใน `max(10 ticks, 5x median spread)` แต่ไม่เกิน 25 levels

## 16.2 Volume profile bin
ให้ใช้:
- 1 tick ถ้าตลาดแน่น
- 2–5 ticks ถ้าตลาด noisy / spread กว้าง

---

# 17) Backtest / Replay / Validation

## 17.1 ห้ามใช้ candle backtest
ต้องใช้:
- tick-by-tick trades
- L2 snapshots + increments
- event-driven replay

---

## 17.2 ต้องจำลองสิ่งเหล่านี้
- latency
- order ack delay
- cancel/replace delay
- fees / rebate
- spread/slippage
- queue model
- dropped packets / stale state

---

## 17.3 Queue simulation
ถ้าไม่มี MBO ให้ใช้ **pessimistic queue assumption**

ตัวอย่าง conservative:
- assume visible size ตอน submit อยู่หน้าเราทั้งหมด
- cancellations ช่วยเราน้อยกว่าที่คิด
- hidden liquidity อาจอยู่ก่อนเรา

พูดง่ายๆ:
> จำลองให้ fill ยากกว่าความจริงเล็กน้อย ดีกว่ามองโลกสวย

---

## 17.4 Metrics ที่ต้องดู
อย่าดูแค่ win rate

ดูอย่างน้อย:
1. **Markout หลัง fill**
   - 100ms
   - 500ms
   - 1s
   - 2s
2. **Fill rate**
3. **Adverse selection**
4. **Queue ETA accuracy**
5. **PnL หลัง fee**
6. **Cancel-to-fill ratio**
7. **Score bucket vs future return**
8. **Passive vs aggressive edge comparison**
9. **Slippage ของ urgent exit**

---

## 17.5 Walk-forward และการขึ้น live
ลำดับที่แนะนำ:

1. เก็บข้อมูลจริง 2–4 สัปดาห์
2. ทำ replay/backtest
3. ทำ paper trading
4. เข้า live ด้วย micro-size
5. scale up ก็ต่อเมื่อผล live ใกล้ผล sim พอสมควร

ตัวอย่างเกณฑ์:
- live markout / fill behavior ต้องไม่แย่กว่าซิมมาก
- live performance ควรได้อย่างน้อยประมาณ **70–80% ของ sim** ก่อนขยาย size

---

# 18) Pseudo-code ระดับใช้เริ่มเขียนได้

```python
class MicrostructureStrategy:
    def __init__(self, cfg):
        self.cfg = cfg
        self.book = LocalOrderBook(depth_cap=25)
        self.trades = TradeTape()
        self.position = 0
        self.working_order = None
        self.state = "FLAT"

    def on_book_delta(self, delta):
        ok = self.book.apply_delta_with_seq(delta)
        if not ok or self.book.checksum_failed:
            self.state = "HALTED"
            self.cancel_entries()
            self.book.request_resync()
            return

        self.update_all()

    def on_trade(self, trade):
        self.trades.add(trade)
        self.update_all()

    def update_all(self):
        feat = self.compute_features()
        regime = self.classify_regime(feat)

        if self.is_no_trade(feat, regime):
            self.cancel_entries()
            self.manage_open_position_defensively(feat)
            return

        score_l = self.compute_long_score(feat)
        score_s = -score_l

        if self.state == "FLAT":
            if self.long_setup(feat, score_l):
                self.enter_long(feat, score_l)
            elif self.short_setup(feat, score_s):
                self.enter_short(feat, score_s)

        elif self.state == "WORKING_ENTRY":
            if self.should_cancel_entry(feat):
                self.cancel_working_order()
            elif self.should_reprice_entry(feat):
                self.cancel_replace_entry(feat)

        elif self.state in ("LONG_ACTIVE", "SHORT_ACTIVE"):
            if self.should_urgent_exit(feat):
                self.urgent_exit(feat)
            elif self.should_take_profit(feat):
                self.place_passive_tp(feat)
            elif self.should_time_exit(feat):
                self.marketable_limit_flatten(feat)

    def enter_long(self, feat, score):
        exec_mode = self.choose_execution_mode_long(feat, score)
        qty = self.compute_size(feat, score)

        if exec_mode == "PASSIVE":
            px = self.book.best_bid
            self.place_post_only_buy(px, qty)
            self.state = "WORKING_ENTRY"
        else:
            px = self.book.best_ask
            self.place_marketable_limit_buy(px, qty)
            self.state = "WORKING_ENTRY"

    def choose_execution_mode_long(self, feat, score):
        if (
            feat["p_fill_bid1_2s"] > 0.60
            and feat["e_t_fill_bid1"] < feat["etd_ask_1_3"]
            and feat["edge_passive_long"] > feat["edge_aggr_long"]
        ):
            return "PASSIVE"
        return "AGGRESSIVE"

    def should_cancel_entry(self, feat):
        return (
            feat["score_long"] < self.cfg.cancel_score
            or feat["spoof_risk"] > self.cfg.max_spoof
            or feat["stale"]
            or feat["queue_eta_ms"] > self.cfg.max_entry_eta_ms
            or feat["order_age_ms"] > self.cfg.max_order_age_ms
        )

    def should_reprice_entry(self, feat):
        return (
            feat["fell_out_of_best"]
            and feat["score_long"] > self.cfg.cancel_score
            and feat["time_since_last_reprice_ms"] > self.cfg.reprice_interval_ms
            and feat["chase_count"] < self.cfg.max_chase_count
        )

    def urgent_exit(self, feat):
        # long -> sell at best bid; short -> buy at best ask
        if self.position > 0:
            self.place_or_replace_marketable_limit_sell(self.book.best_bid, abs(self.position))
        else:
            self.place_or_replace_marketable_limit_buy(self.book.best_ask, abs(self.position))
```

---

# 19) Starter Parameters สำหรับ V1

```yaml
depth_cap: 25

windows_ms:
  fast: 100
  mid: 500
  slow: 2000
  vp: 300000    # 5 นาที
  context: 1800000  # 30 นาที

depth_decay_lambda: 0.5   # ต่อ tick
min_signal_persistence_ms: 150

thresholds:
  passive_entry_score: 1.2
  aggressive_entry_score: 2.0
  cancel_score: 0.4
  urgent_exit_score: -0.8

market_filters:
  max_spread_ticks: 2
  max_spoof_risk: 0.7
  max_churn_z: 2.0
  max_data_staleness_ms: 200
  max_rtt_ratio_to_quote_life: 0.4

execution:
  reprice_interval_ms: 75
  max_chase_count: 4
  max_order_age_ms: 1200
  max_hold_ms: 4000
  min_fill_prob_passive: 0.60

spoof:
  short_life_ms: 150
  large_order_quantile: 0.95

risk:
  hard_stop_ticks: 3
  max_position_pct_top_book: 0.08
  daily_loss_limit_pct: 2.0
```

---

# 20) Blueprint การทำงานจริงแบบย่อ

## Long continuation ที่ดี ต้องเห็นครบประมาณนี้
- top book เอียงขึ้น
- microprice บวก
- OFI บวก
- buy aggression มากกว่า
- ask ยุบแบบ **fill-driven**
- ask ไม่ refill หนา
- ไม่มี credible ask wall ข้างหน้า
- spoof ต่ำ
- ถ้า bid เราจะไม่โดน fill ทัน → ข้ามไป buy ask

## Short continuation ก็กลับด้านทั้งหมด

## Cancel เมื่อ
- เหตุผลที่เข้าไม่อยู่แล้ว
- queue ช้าเกิน
- support/resistance เปลี่ยน
- spoof/toxic มา
- signal decay

## Exit เมื่อ
- ชน HVN / credible wall
- score decay
- opposite pressure มา
- hard stop / time stop

---

# 21) Roadmap ลงมือทำจริง

## Phase 1 — Data & Recorder
- ต่อ websocket depth + trades
- ทำ snapshot + incremental sync
- ใส่ seq / checksum / resync
- บันทึก raw data

## Phase 2 — Feature Engine
เริ่มจาก:
- microprice
- \(I_5, I_{25}\)
- OFI_500ms
- AVI_500ms
- Fill/Cancel/Add
- HitShare / Refill / ETD
- spoof ratio
- volume profile

## Phase 3 — Replay & Validation
- วัด score vs 500ms / 1s markout
- แยก passive vs aggressive
- เช็ค adverse selection

## Phase 4 — Execution Manager
- state machine
- queue estimator
- cancel/reprice throttle
- urgent exit manager

## Phase 5 — Paper → Live Micro-size
- paper 1–2 สัปดาห์
- live size เล็ก
- scale เฉพาะเมื่อ live behavior ใกล้ sim

---

# สรุปสุดท้าย

ถ้าจะสรุปเป็นแกนของระบบนี้จริงๆ:

1. **อย่าดู book volume ดิบ** → ต้องถ่วงน้ำหนัก depth ใกล้ best มากกว่าไกล  
2. **อย่าดู displayed liquidity อย่างเดียว** → ต้องดู executed flow (OFI / aggressor volume)  
3. **ต้องแยก add / cancel / fill** → ไม่งั้นโดน spoof หลอก  
4. **ต้องดู refill / iceberg / absorption** → เพราะของจริงมักซ่อนอยู่  
5. **ต้องมี queue model** → ทายถูกแต่ไม่โดน fill = ไม่มีประโยชน์  
6. **ต้องเลือก passive/aggressive จาก fill probability vs depletion timing**  
7. **ต้องมี cancel/reprice rules ที่ชัดและมี throttle**  
8. **ต้องมี no-trade regimes**  
9. **ต้อง backtest แบบ event-driven พร้อม latency/fee/queue realism**  
10. **ต้องเคารพข้อจำกัดของ MBP/L2 และ venue-specific rules เสมอ**

ถ้าคุณต้องการ ขั้นต่อไปผมสามารถเขียนต่อให้เป็น  
**สเปก V1 แบบลงโค้ดได้ทันที** เช่น:

- โครงสร้าง class Python
- schema ของ feature/rolling window
- ฟังก์ชันคำนวณแต่ละ metric
- state machine ของ order
- rule table Long/Short/Cancel/Reprice/Exit แบบพร้อมนำไปเขียน bot ต่อได้เลย