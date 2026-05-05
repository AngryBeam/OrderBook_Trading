## Model Responses

### Gemini 3.1 Pro Preview
ไอเดียเริ่มต้นของคุณมีความเป็น **Microstructure Trading** และ **High-Frequency Trading (HFT)** สูงมาก ซึ่งเป็นแนวทางที่เน้นความได้เปรียบทางสถิติในระดับ Millisecond ถึง Second การเทรดด้วยกราฟราคา (Price Action) ทั่วไปจะสู้ไม่ได้เลยใน Timeframe นี้

เพื่อนำแนวคิดของคุณไปสู่ **Implementation ระดับโปรดักชั่น** ผมได้รวบรวม, จัดหมวดหมู่, และต่อยอดแนวคิดของคุณให้ออกมาเป็น **"Trade Framework"** ที่มีสูตรคณิตศาสตร์ (Quant) และ Logic การเข้า/ออกที่ชัดเจน ดังนี้ครับ

---

### Phase 1: Core Metrics & Formulas (การแปลงข้อมูลเป็นตัวเลขชี้วัด)

เราจะไม่ใช้ตาดู แต่เราจะใช้คอมพิวเตอร์คำนวณแบบ Real-time ทุกๆ ครั้งที่มี Tick data (การขยับของ Order book หรือมี Trade เกิดขึ้น)

#### 1. Order Book Imbalance (OBI) - ดูความเทของฝั่งใดฝั่งหนึ่ง
การดู Volume รวมซ้ายขวาเฉยๆ อาจหลอกตาได้ เพราะ Volume ที่อยู่ไกล (เช่น ชั้นที่ 25) ไม่มีนัยสำคัญเท่า Volume ในชั้น Best Bid/Ask ดังนั้นเราต้องใช้ **Weighted Demand/Supply**
*   **สูตรคำนวณ:** ให้ $W_i$ คือน้ำหนัก (ยิ่งใกล้ Best Price ยิ่งน้ำหนักเยอะ เช่น $W_1=1, W_2=0.9, ...$)
    *   $Weighted\_Bid = \sum_{i=1}^{25} (Bid\_Volume_i \times W_i \times \frac{1}{Bid\_Price_i - Best\_Ask})$
    *   $Weighted\_Ask = \sum_{i=1}^{25} (Ask\_Volume_i \times W_i \times \frac{1}{Best\_Bid - Ask\_Price_i})$
    *   **$OBI = \frac{Weighted\_Bid - Weighted\_Ask}{Weighted\_Bid + Weighted\_Ask}$**
*   **การแปลผล:** ค่าอยู่ระหว่าง -1 ถึง +1 (บวก = แรงซื้อจ่อคิวเยอะ, ลบ = แรงขายจ่อคิวเยอะ)

#### 2. Order Flow Imbalance (OFI) - ดูอัตราการเปลี่ยนแปลง (ความถี่ในการเติม/ถอนออเดอร์)
ตอบโจทย์ข้อ 3 ดูว่าออเดอร์ที่ตั้งไว้มีการเติมเข้า (Add) หรือชักออก (Cancel)
*   **สูตร (เทียบ ณ เวลา $t$ กับ $t-1$):**
    *   $e_t$ (แรงซื้อสุทธิ) =
        *   ถ้า $BestBid_t > BestBid_{t-1}$ : $e_t = BidVol_t$
        *   ถ้า $BestBid_t = BestBid_{t-1}$ : $e_t = BidVol_t - BidVol_{t-1}$
        *   ถ้า $BestBid_t < BestBid_{t-1}$ : $e_t = -BidVol_{t-1}$
    *   (ทำเช่นเดียวกันกับฝั่ง Ask ให้เป็น $f_t$ แรงขายสุทธิ)
    *   **$OFI = e_t - f_t$**
*   **การแปลผล:** ค่า OFI ที่เป็นบวกสะสม แสดงถึงความก้าวร้าวของฝั่งซื้อที่มีการไล่ราคาหรือเติม Bid สู้ตลอดเวลา

#### 3. Trade Agression (Taker Buy/Sell Ratio) - ตอบโจทย์ข้อ 4, 5 (อัตราการเคาะซื้อ/ขาย)
แยกประเภท Volume ที่ Match กัน ว่าก้อนไหนเป็น Market Buy (เคาะขวา) ก้อนไหนเป็น Market Sell (โยนซ้าย)
*   **สูตร:** $Taker\_Imbalance = \frac{Taker\_Buy\_Vol_{1s}}{Taker\_Buy\_Vol_{1s} + Taker\_Sell\_Vol_{1s}}$
    *(คำนวณแบบ Rolling Window เช่น ย้อนหลัง 1 วินาที หรือ 5 วินาที)*
*   **Iceberg Detection:** ถ้าราคาอยู่ที่เดิม ฝั่ง Ask มีแค่ 100 เหรียญ แต่ $Taker\_Buy\_Vol$ ปาเข้าไป 500 เหรียญแล้ว Ask ยังไม่หมด แปลว่ามี **Iceberg Order (ออเดอร์ซ่อน)** ฝั่ง Sell -> สัญญาณอันตรายสำหรับหน้า Buy

#### 4. Volume Profile / Point of Control (POC) - ตอบโจทย์ข้อ 6
เก็บข้อมูล Trade Volume ตามระดับราคา (Price Bin)
*   คำนวณ **Value Area (VA) 70%** และหา **POC (ราคาที่มี Volume กองหนาที่สุด)**
*   ใช้เป็นตัวกรองภาพใหญ่: เราจะ Buy เมื่อราคาอยู่ต่ำกว่า หรือแตะ VAH (Value Area High) และมี OBI/OFI สนับสนุน

#### 5. Spoofing Detection Ratio (SDR) - ตอบโจทย์ข้อ 7 (ป้องกันการหลอก)
*   **สูตร:** $SDR = \frac{Canceled\_Volume_{<100ms}}{Added\_Volume_{<100ms}}$
*   **การแปลผล:** ถ้ามีออเดอร์ก้อนใหญ่โผล่มาที่ Bid ชั้น 3 (ล่อให้เราอยากซื้อ) แต่ภายในเสี้ยววินาที SDR พุ่งทะลุ 80% (แปลว่าโดนชักออก) ระบบเราต้องตัดคะแนนความน่าเชื่อถือของ OBI ลงทันที

---

### Phase 2: Trading State Machine (เงื่อนไขการเข้า-ออก-แก้ไขออเดอร์)

การเทรดสาย Order Book จะใช้ระบบ State Machine คือเช็คสถานะตัวเองตลาดเวลาว่าอยู่สเตจไหน

#### State 1: Signal Generation (ค้นหาจุดเข้า)
ระบบจะเข้าสถานะ **"Ready to Open"** ก็ต่อเมื่อ:
1.  **Imbalance Confluence:** $OBI > 0.6$ (Bid หนามาก) **และ** $OFI\ (Rolling\ 5s) > 0$ (มีแรงซื้อสะสมต่อเนื่อง)
2.  **Tape Confirmation:** $Taker\_Imbalance > 0.7$ (คนเคาะซื้อ Market order เยอะกว่า 70%)
3.  **Spoofing Filter:** $SDR_{Bid} < 0.2$ (ออเดอร์ฝั่งมารับ ไม่ได้ถูกชักดิ้นชักงอ)
4.  **Location:** ราคาไม่ได้ติดแนว VAH ขาขึ้นระดับใหญ่

#### State 2: Order Execution (การเข้าออเดอร์แบบไม่ใช้ Market)
*   **Action:** ส่งคำสั่ง **Limit Buy (Maker Order)** ไปที่ $Best\_Bid$ หรือ $Best\_Bid - 1$ (Tick) เพื่อรับ Rebate fee และป้องกัน Slippage
*   **Queue Tracking:** ระบบต้องจำว่าเราต่อคิวอยู่ที่เท่าไหร่ (Estimated Queue Position)
*   **Chasing (การไล่ราคา - ตอบโจทย์ข้อ 10):**
    *   ถ้าราคาขยับหนีไป 1 Tick: เช็คว่า $OBI$ และ $Taker\_Imbalance$ ยังแข็งแกร่งหรือไม่ ถ้าใช่ -> **Cancel & Replace (ไล่ราคาขยับตามไป 1 ชั้น)**
    *   **Max Chase Limit:** วางกฎว่าไล่ราคาเต็มที่ไม่เกิน 3 Ticks เท่านั้น ถ้าราคาพุ่งไปไกลกว่านี้ ให้ **Cancel & Abandon** (ตกรถยอมปล่อย ไม่งั้นจะกลายเป็นไปรับของดอย)

#### State 3: Active Position Management (เมื่อของคามือ)
*   คำนวณ Stop Loss และ Take Profit แบบ ไดนามิก
*   เอา Order book เป็นตัวกำหนด TP: หากราคาขึ้นไปถึงโซนที่ $Ask\_Volume$ สะสมมากกว่าปกติ 3 เท่า (แนวต้านของ Order book) ให้ทำการรินขาย (Limit Sell) นำหน้าไม้นั้น 1 Tick ยิ่งดี

#### State 4: Ejection / Exit (การหนี เมื่อโดนหลอก หรือเปลี่ยนทิศ)
อยู่ใน Position Buy แต่อยู่ดีๆ สัญญาณพลิก:
1.  **เงื่อนไขหนี:** $OBI < -0.4$ (กำแพง Ask โผล่) หรือเกิด $Taker\_Sell\_Vol$ ก้อนใหญ่มากผิดปกติกวาด Best Bid หายวับไป
2.  **วิธีการหนี (Smart Escape):** ตามแนวคิดข้อ 10 ของคุณ
    *   **พยายามวาง Limit ก่อน:** วาง Limit Sell ที่ $Best\_Ask$ ทันที
    *   **Fast Reprice:** ถ้าภายใน 100ms ของเรายังไม่ Mach (เพราะคนอื่นก็แย่งเทขาย) และ $Best\_Ask$ ลดระดับลง -> ให้ส่งคำสั่ง Cancel/Replace ไปที่ $Best\_Ask$ ใหม่ทันที (ไล่ราคาลง)
    *   **Panic Condition:** ถ้าราคาไหลลงแรงมาก ($OFI < -500$, ความเร็วในการทะลุระดับราคาเร็วเกิน $X$ ms/tier) -> อนุญาตให้เปลี่ยนจาก Limit เป็น **Market Sell (Hit the bid)** เพื่อรักษาเงินต้น

---

### Phase 3: การประเมินเพื่อนำไป Implement (System Architecture)

เพื่อจะทำให้ระบบของคุณทำงานได้จริงตามคุณสมบัติ 10 ข้อด้านบน คุณต้องเตรียมระบบดังนี้:

1.  **Data Source (โครตสำคัญ):**
    *   API ธรรมดาของ Exchange (REST) ใช้ไม่ได้ เพราะช้าเกินไป (ติด Rate limit และดีเลย์)
    *   ต้องใช้ **WebSocket API** เท่านั้น โดย Subscribe ช่อง `depth20` หรือ `L2_orderbook` ที่ Update freq สูงสุด (เช่น 100ms หรือ 0ms tick-by-tick) และช่อง `trade` (Trade history realtime)
2.  **Local Order Book Builder:**
    *   คุณต้องเขียนโปรแกรมเพื่อจำลอง Order Book ไว้ใน RAM ของเครื่องตัวเอง โดยอัปเดตตาม WebSocket Data สดๆ เพื่อจะได้คำนวณ OBI, OFI ได้ทันที
3.  **Low Latency Tech Stack:**
    *   **ภาษาที่เหมาะสม:** C++, Rust, GO หรือถ้าใช้ Python ต้องใช้ `asyncio` คู่กับ `numba` / `Cython` ประมวลผล Array เร็วๆ (Numpy)
    *   **ระบบเครือข่าย:** Server หรือ VPS ที่คุณใช้รันบอท **ต้องอยู่ใกล้ Data Center ของ Exchange มากที่สุด** (เช่น เทรด Binance อาจจะต้องเช่า AWS แถว Tokyo) Ping ไม่ควรเกิน 5-10ms

### ขั้นตอนการเริ่มสร้าง (Action Plan สำหรับคุณ)
1.  **Backtest ไม่ได้ด้วยกราฟแท่งเทียน:** คุณต้องไปหาซื้อ (หรือโหลด) ข้อมูลประเภท **Tick Data + L2 Orderbook Snapshot** มา (เช่น จาก Tardis.dev หรือ Binance Historical Data)
2.  เริ่มเขียนบอทดึงข้อมูลมาคำนวณตัวแปร *OBI, OFI, Taker_Imbalance* ก่อน แล้วพล็อตกราฟคู่กับราคา เพื่อดูด้วยตาตัวเองอีกรอบว่า "ตอน OBI พุ่งเป็นบวก ราคามันวิ่งตามจริงไหมใน 3-5 วินาทีต่อมา"
3.  ทดสอบใน Paper Trade แบบต่อตรงเข้า WebSocket เพื่อทดสอบความเร็วของการ **Cancel & Replace** ออเดอร์ (ตามจุดประสงค์ข้อ 7 และ 10 ของคุณ)

**สรุป:** ไอเดียของคุณถูกต้องและเป็นหลักการทำงานของ Market Maker / HFT ที่แท้จริงครับ ความยากไม่ได้อยู่ที่ "คิดสูตรไม่ออก" แต่อยู่ที่ "การเขียนโปรแกรมให้ดึงดาต้าและตัดสินใจแก้ไขออเดอร์ให้เร็วกว่าบอทตัวอื่นในตลาด" ครับ

### GPT-5.4 Pro
ได้ครับ — สิ่งที่คุณคิดมาถูกทางมากแล้ว  
ถ้าจะทำให้ “ใช้ได้จริงจนเอาไป implement” ผมแนะนำให้เปลี่ยนจากภาพกว้าง เป็น **ระบบ 5 ชั้น** แบบนี้:

1. **State ของ Order Book ตอนนี้เป็นอย่างไร**  
2. **Flow จริงกำลังกินฝั่งไหน**  
3. **สภาพคล่องที่เห็น “น่าเชื่อถือ” หรือ “หลอก”**  
4. **ถ้าเข้า order เรามีโอกาสโดน fill ทันไหม**  
5. **ถ้าเข้าแล้ว ต้อง cancel / reprice / exit ยังไง**

แก่นจริงของแนวนี้คือ:

- **Order book = เจตนา**
- **Aggressive trade volume = การลงมือจริง**
- **Refill / cancel = ความน่าเชื่อถือของเจตนา**
- **Queue position = เราจะได้ฟิลจริงหรือไม่**

ดังนั้น เวลาสัญญาณขัดกัน ให้เชื่อ **“ของที่โดนกินจริง” มากกว่า “ของที่ตั้งรออยู่”**

---

# 1) กำหนดขอบเขตก่อน

แนวนี้เหมาะกับ **short-horizon trading** เช่นระดับ 100ms – 5s  
ไม่ใช่ swing trade

แนะนำแบ่ง depth ที่ดูเป็น 3 โซน:

- **L1–L3** = trigger / timing
- **L4–L10** = path ข้างหน้าอีก 1–3 ticks
- **L11–L25** = context / wall / โซนรับต้าน

อย่าถ่วงน้ำหนักเท่ากันทุก level  
เพราะ level ใกล้สุดมีผลกับราคาเร็วที่สุด

---

# 2) ข้อมูลที่ระบบต้องเก็บ

## 2.1 Book state
ทุกเวลา \(t\)

- Bid prices/sizes: \(P^B_k(t), Q^B_k(t)\)
- Ask prices/sizes: \(P^A_k(t), Q^A_k(t)\)
- \(k = 1..25\)

## 2.2 Trade prints / execution volume
ควรมีอย่างน้อย:

- price
- size
- timestamp
- ถ้ารู้ aggressor side ได้ยิ่งดี  
  - buy aggressive = ไปกิน ask
  - sell aggressive = ไปกิน bid

ถ้าไม่มี aggressor side ให้ infer จาก quote test / tick rule

## 2.3 Rolling windows
อย่างน้อย 4 horizon:

- **100ms** = timing
- **500ms** = pressure ระยะสั้น
- **2s** = persistence
- **session / 30m rolling** = volume profile

---

# 3) ตัวแปรหลักที่ควรคำนวณ

---

## 3.1 Spread / Mid / Microprice

### Mid
\[
m_t = \frac{P^A_1(t) + P^B_1(t)}{2}
\]

### Spread
\[
s_t = P^A_1(t) - P^B_1(t)
\]

### Microprice
ตัวนี้สำคัญมากกว่า mid ในเชิง microstructure

\[
\mu_t = \frac{P^A_1(t)\cdot Q^B_1(t) + P^B_1(t)\cdot Q^A_1(t)}{Q^A_1(t)+Q^B_1(t)+\varepsilon}
\]

### Microprice skew
\[
MP_t = \frac{\mu_t - m_t}{tick}
\]

- \(MP > 0\) = เอนขึ้น
- \(MP < 0\) = เอนลง

---

## 3.2 Weighted Book Imbalance

อย่าดู volume ดิบเฉยๆ ให้ใส่น้ำหนักลดตามระยะห่างจาก best price

\[
D^B_N = \sum_{k=1}^{N} w_k Q^B_k,\quad
D^A_N = \sum_{k=1}^{N} w_k Q^A_k
\]

เช่น

\[
w_k = e^{-\lambda (k-1)}
\]

แล้วคำนวณ imbalance:

\[
I_N = \frac{D^B_N - D^A_N}{D^B_N + D^A_N + \varepsilon}
\]

แนะนำเก็บหลายตัว:

- \(I_3\)
- \(I_5\)
- \(I_{10}\)
- \(I_{25}\)

### การตีความ
- \(I_3\) = timing ทันที
- \(I_{25}\) = context
- ถ้า \(I_3\) และ \(I_{25}\) ไปทางเดียวกัน = สัญญาณแรงกว่า
- ถ้า \(I_3\) bullish แต่ \(I_{25}\) bearish = scalp only, อย่าถือนาน

---

## 3.3 OFI — Order Flow Imbalance

ตัวนี้สำคัญมาก เพราะมันวัด “แรงเปลี่ยนแปลง” ของ best quote

ใช้สูตรแบบ Cont et al. ได้เลย:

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

แล้วรวมใน window \(W\):

\[
OFI_W = \sum_{t \in W} e_t
\]

### การตีความ
- \(OFI > 0\) = pressure ขึ้น
- \(OFI < 0\) = pressure ลง

เก็บหลาย horizon:

- OFI_100ms
- OFI_500ms
- OFI_2s

---

## 3.4 Aggressive Volume Imbalance / CVD

ถ้ามี trade side

\[
V^{buy}_{aggr}(W), \quad V^{sell}_{aggr}(W)
\]

\[
AVI_W = \frac{V^{buy}_{aggr}(W) - V^{sell}_{aggr}(W)}
{V^{buy}_{aggr}(W) + V^{sell}_{aggr}(W) + \varepsilon}
\]

\[
CVD_t = \sum (V^{buy}_{aggr} - V^{sell}_{aggr})
\]

### การตีความ
- Buy aggression สูง + ask โดนกิน = bullish จริง
- ถ้า book ดู bullish แต่ aggressive sell กำลังมากกว่า = อย่าเชื่อ book อย่างเดียว

---

## 3.5 Fill / Add / Cancel แยกต่อ level

นี่คือหัวใจของสิ่งที่คุณคิดข้อ 4-5-7

ให้เก็บต่อ side/level/window:

- **AddVol**
- **CancelVol**
- **ExecVol** (fill จริง)

### ถ้ามีทั้ง book delta + trade prints
กรณี ask level เดิม qty ลดลง:

- ส่วนที่ตรงกับ aggressive buy print = **fill**
- ส่วนที่เหลือ = **cancel**

ทำแบบเดียวกันกับ bid

---

## 3.6 Fill Rate / Cancel Rate / Add Rate

แบบ normalized:

\[
Exposure^A_k(W) = \int_W Q^A_k(t)\,dt
\]

\[
FillRate^A_k(W) = \frac{ExecBuyVol@Ask_k(W)}{Exposure^A_k(W)+\varepsilon}
\]

\[
CancelRate^A_k(W) = \frac{CancelAsk_k(W)}{Exposure^A_k(W)+\varepsilon}
\]

\[
AddRate^A_k(W) = \frac{AddAsk_k(W)}{W}
\]

เหมือนกันฝั่ง bid

### ใช้ดูอะไร
- ชั้นไหนกำลังโดนกินจริง
- ชั้นไหนมีแต่ตั้งโชว์แล้วถอน
- ชั้นไหนโดนกินแล้วเติมกลับ

---

## 3.7 Hit Share — reduction ที่มาจาก fill จริงกี่ %  

อันนี้ช่วยแยก “ยุบเพราะโดนกิน” กับ “ยุบเพราะถอนหนี”

\[
HitShare^A_k =
\frac{Fill^A_k}{Fill^A_k + Cancel^A_k + \varepsilon}
\]

- สูง = ask ถูกกินจริง
- ต่ำ = ask หายเพราะ cancel มากกว่า

### การตีความ
- Long continuation ต้องการ **ask ยุบแบบ fill-driven**
- ถ้า ask หายเพราะ cancel อย่างเดียว แต่ไม่มี buy aggression ตามมา อาจเป็น fake vacuum

---

## 3.8 Refill Rate / Iceberg proxy

โดนกินแล้วเติมกลับหรือไม่

\[
Refill^A_k =
\frac{AddAsk_k^{after\ hit}}{Fill^A_k + \varepsilon}
\]

\[
Refill^B_k =
\frac{AddBid_k^{after\ hit}}{Fill^B_k + \varepsilon}
\]

### การตีความ
- **Ask refill สูง** = มีแรงขายดูดซับอยู่, long ยาก
- **Bid refill สูง** = มีคนรับจริง, support ดี
- ถ้าโดนเคาะรัวแต่ size ไม่หมด = มีโอกาสเป็น iceberg

---

## 3.9 Net Depletion / Estimated Time to Deplete

แทนที่จะดู volume เฉยๆ ให้ดูว่า **คิวกำลังบางลงเร็วแค่ไหน**

สำหรับ ask:

\[
ND^A_k = Fill^A_k + Cancel^A_k - Add^A_k
\]

สำหรับ bid:

\[
ND^B_k = Fill^B_k + Cancel^B_k - Add^B_k
\]

ถ้า \(ND > 0\) = คิวกำลังยุบ  
ถ้า \(ND < 0\) = คิวกำลังหนาขึ้น

### Estimated time to deplete
รวม 1–3 levels:

\[
ETD_{ask,1:3} =
\frac{\sum_{k=1}^{3} Q^A_k}
{\max(\varepsilon,\sum_{k=1}^{3}(Fill^A_k + Cancel^A_k - Add^A_k))}
\]

\[
ETD_{bid,1:3} =
\frac{\sum_{k=1}^{3} Q^B_k}
{\max(\varepsilon,\sum_{k=1}^{3}(Fill^B_k + Cancel^B_k - Add^B_k))}
\]

### การตีความ
- ถ้า \(ETD_{ask}\) สั้นกว่ามาก = ด้านบนกำลังจะโดนทะลุ
- ถ้า \(ETD_{bid}\) สั้นกว่ามาก = ด้านล่างกำลังจะพัง

---

## 3.10 Queue position / Fill probability ของออเดอร์เรา

อันนี้สำคัญมากถ้าจะใช้ passive order จริง

ถ้าเรา buy ที่ bid1 แบบ FIFO

### Queue ahead ตอนเข้า
\[
Q_{ahead,0} = Q^B_1(t_{submit^-})
\]

จากนั้นประมาณคิวข้างหน้า:

\[
Q_{ahead}(t+\Delta) =
\max\left(0,\,
Q_{ahead}(t)
- TradeToBid1
- \rho \cdot CancelBid1
\right)
\]

- \(\rho\) = สัดส่วน cancel ที่คิดว่าเกิด “หน้าเรา”
- เริ่มต้นใช้ \(0.5\) แบบ conservative

### Expected fill time
\[
E[T_{fill}] =
\frac{Q_{ahead} + q_{own}}
{\max(\varepsilon,\; TradeToBid1Rate + \rho\cdot CancelBid1Rate)}
\]

### Fill probability by horizon \(H\)
\[
P_{fill}(H) \approx 1 - e^{-H/E[T_{fill}]}
\]

### Decision ที่สำคัญมาก
สำหรับ long:

- ถ้า **ask กำลังจะหมดก่อน** ที่ bid ของเราจะโดน fill  
  => อย่าหวัง passive, ควรเป็น **aggressive limit buy ที่ ask**

พูดอีกแบบ:

- ถ้า \(ETD_{ask,1:3} < E[T_{fill@bid1}]\) และสัญญาณแรง  
  => **cross ไปเลย**

---

## 3.11 Wall credibility / spoof score

อย่าดูแค่ wall ใหญ่ ต้องดูว่า **ใหญ่ + อยู่ทนนาน + โดนกินจริง**

สำหรับ order ใหญ่ที่ราคา \(p\)

ให้ดู 3 อย่าง:

1. **Size z-score**
2. **Lifetime**
3. **HitShare**

ตัวอย่าง score:

\[
CredWall(p) =
z(size_p)\cdot \min(1,\frac{lifetime_p}{T_0})\cdot HitShare_p
\]

### Spoof score
\[
SpoofSide =
\frac{LargeShortLivedCanceledVolume}{LargeAddedVolume + \varepsilon}
\]

ตัวอย่างเกณฑ์เริ่มต้น:

- large = ใหญ่กว่า percentile 95 ของขนาดออเดอร์
- short-lived = อายุ < 300ms
- cancel ก่อนโดนกินเกือบหมด

### การตีความ
- Wall ใหญ่แต่หายไว = อย่าเชื่อ
- Wall ใหญ่ อยู่ทน และมักโดนกินจริง = credible support/resistance

---

## 3.12 Absorption

นี่คือ “โดนเคาะเยอะ แต่ราคาไม่ไป”

ตัวอย่างฝั่ง ask:

\[
AbsorbAsk =
\frac{V^{buy}_{aggr}(W)}
{|\Delta m^+_{ticks}(W)| + 1}
\]

- Buy aggression สูง แต่ราคาแทบไม่ขึ้น = มีคนขาย absorb อยู่
- ใช้เป็น reversal / avoid-long signal

---

## 3.13 Volume Profile

เก็บ traded volume ตามราคา

\[
VP(p;W) = \sum_{\text{trades in }W} volume \cdot \mathbf{1}_{price=p}
\]

หา:

- **HVN** = จุดที่มี volume สะสมหนา
- **LVN** = จุด volume บาง

### ใช้ยังไง
- ราคาอยู่ใน/ใกล้ **HVN** = มัก chop / mean-revert
- ราคาออกจาก HVN ไปหา **LVN** = ถ้ากระแสตรงกัน อาจวิ่งไว
- Long ใต้ HVN หนาๆ แค่ 1–2 ticks = risk/reward ไม่ดี

---

## 3.14 Speed / Churn / Toxicity

สิ่งที่คุณพูดเรื่อง “ความเร็ว/ถี่”

### Book speed
\[
BookSpeed_W = \frac{\sum_{k=1}^{N}(|\Delta Q^B_k| + |\Delta Q^A_k|)}{W}
\]

### Best quote change rate
\[
BestChangeRate = \frac{\#(best\ bid/ask\ changes)}{W}
\]

### Churn ratio
\[
Churn = \frac{AddVol + CancelVol}{ExecVol + \varepsilon}
\]

### ใช้ยังไง
- Churn สูงมาก + trade จริงน้อย = ตลาด noisy / spoof-heavy
- Speed สูง + trade flow ไปทิศเดียว + ask/bid กำลังยุบจริง = breakout mode

---

# 4) ลำดับความสำคัญของสัญญาณ

เวลาข้อมูลขัดกัน อย่า vote เท่ากันทุกตัว  
ให้ลำดับแบบนี้:

1. **Aggressive executed flow**
2. **Best level depletion / refill**
3. **Microprice + top 3–5 imbalance**
4. **L6–L25 context**
5. **Raw displayed wall size**

สรุปสั้นๆ:

> “ของที่โดนกินจริง” สำคัญกว่า “ของที่ตั้งโชว์”

---

# 5) Market regime ที่ควรจำแนกก่อนยิงคำสั่ง

---

## Regime A: Buy pressure continuation
ลักษณะ:

- \(I_3, I_5 > 0\)
- \(MP > 0\)
- OFI > 0
- buy aggressive volume > sell
- ask 1–3 กำลัง deplete
- ask refill ต่ำ
- ไม่มี credible ask wall ใกล้ๆ

Action: หา long

---

## Regime B: Sell pressure continuation
ตรงข้ามทุกอย่าง

Action: หา short

---

## Regime C: Buy absorption at resistance
ลักษณะ:

- buy aggression สูง
- แต่ราคาขึ้นไม่ค่อยได้
- ask refill สูง
- iceberg ask สูง
- HVN / credible ask wall อยู่เหนือใกล้ๆ

Action: หลีกเลี่ยง long หรือเล่น fade short ขนาดเล็ก

---

## Regime D: Sell absorption at support
ตรงข้าม

Action: หลีกเลี่ยง short หรือเล่น bounce long ขนาดเล็ก

---

## Regime E: Balanced / chop
ลักษณะ:

- imbalance ใกล้ศูนย์
- OFI แกว่ง
- refill ทั้งสองฝั่ง
- volume profile อยู่ใน HVN
- signal flip บ่อย

Action: ไม่เทรด

---

## Regime F: Toxic / spoof-heavy
ลักษณะ:

- churn สูง
- spoof score สูง
- wall โผล่มาหายไว
- signal ไม่ persistent

Action: ไม่เทรด

---

# 6) Rule set สำหรับเข้าออเดอร์

ผมแนะนำให้เริ่มจาก **2 strategy ก่อน**

1. **Continuation**
2. **Absorption reversal** (ค่อยเพิ่มทีหลัง)

เริ่มจาก continuation ก่อนจะเสถียรกว่า

---

# 6.1 Long continuation — เงื่อนไขเข้า

## Filter ก่อน
- spread \(\le 2\) ticks
- spoof score ต่ำ
- churn ไม่สูงผิดปกติ
- ไม่มี position/working order ฝั่งตรงข้าม
- signal ต้อง persistent อย่างน้อย 100–300ms ไม่ใช่กระพริบ 1 event

## Confirmation groups
ให้ใช้แบบ “ต้องผ่านอย่างน้อย 4/5 กลุ่ม”

### G1. Book pressure
- \(I_5 > 0.12\)
- \(MP > 0.08\) tick

### G2. Real flow
- \(OFI_{500ms} > 0\)
- \(AVI_{500ms} > 0.10\)

### G3. Ask side depleting
- \(ETD_{ask,1:3} < 0.8 \cdot ETD_{bid,1:3}\)  
  หรือ
- \(ND^A_1 > ND^B_1 + \theta\)

### G4. Credibility
- \(Refill^A_1 < 0.9\)
- \(HitShare^A_1 > 0.5\)
- Ask iceberg/spoof ต่ำ

### G5. Path/context
- ไม่มี credible resistance ภายใน 2 ticks
- หรือ L1–L3 ask บาง / LVN ด้านบนเปิดทาง

---

## เลือก passive หรือ aggressive

### ใช้ passive long ที่ bid1 ถ้า
- \(P_{fill@bid1}(1\text{–}2s) > 0.6\)
- \(E[T_{fill@bid1}] < ETD_{ask,1:3}\)
- expected edge หลังหัก fee ยังบวก

### ใช้ aggressive long ที่ ask1 ถ้า
- signal แรงมาก
- \(ETD_{ask,1:3} < E[T_{fill@bid1}]\)
- ask1 กำลังจะหมด
- path ขึ้นโล่ง 1–2 ticks
- expected move > spread + fee + slippage

พูดง่ายๆ:

- **ถ้าจะขึ้นก่อนที่ bid เราจะโดน fill → อย่ารอ passive**

---

# 6.2 Short continuation
สมมาตรกับ long:

- \(I_5 < -0.12\)
- \(MP < -0.08\)
- OFI < 0
- sell aggressive > buy aggressive
- bid 1–3 depleting
- bid refill ต่ำ
- support ใต้ไม่หนา

---

# 6.3 Absorption reversal (optional)
อันนี้ยากกว่า แต่มีประโยชน์มาก

## Short fade จาก ask absorption
- buy aggressive สูง
- แต่ price ไม่ไป
- ask refill สูง
- iceberg ask สูง
- credible resistance ใกล้
- \(MP\) ไม่ยืนยันขึ้น

Action:
- short ขนาดเล็กกว่า continuation
- target สั้น
- ถ้าทะลุ resistance จริงต้องยอมออกเร็ว

Long fade จาก bid absorption ก็กลับด้าน

---

# 7) Score model ที่ implement ได้ทันที

คุณทำได้ 2 แบบ:

## แบบ A — rule-based score
ให้คะแนนทีละข้อ

### ตัวอย่าง LongScore
- +1 ถ้า \(I_5 > 0.12\)
- +1 ถ้า \(MP > 0.08\)
- +1 ถ้า OFI_500ms > 0
- +1 ถ้า AVI_500ms > 0.10
- +1 ถ้า \(ETD_{ask,1:3} < 0.8 ETD_{bid,1:3}\)
- +1 ถ้า AskRefill < 0.9
- +1 ถ้า HitShareAsk > 0.5
- +1 ถ้าไม่มี resistance ใกล้
- -1 ถ้า SpoofAsk สูง
- -1 ถ้า AbsorbAsk สูง

ตัวอย่าง:
- **Long passive**: score ≥ 5
- **Long aggressive**: score ≥ 7

Short ก็ทำฝั่งตรงข้าม

---

## แบบ B — weighted formula
ถ้าอยากเป็นเชิงปริมาณมากขึ้น

ใช้ robust z-score ก่อน:

\[
rz(x)=\frac{x-\text{median}(x)}{1.4826\cdot MAD(x)+\varepsilon}
\]

แล้วสร้าง score:

\[
Score =
0.20\,rz(I_5)
+0.10\,rz(I_{25})
+0.15\,rz(MP)
+0.20\,rz(OFI_{500ms})
+0.10\,rz(AVI_{500ms})
+0.10\,rz(DepletionEdge)
+0.05\,rz(RefillBid-RefillAsk)
-0.05\,rz(AbsorbAsk-AbsorbBid)
-0.03\,rz(SpoofRisk)
-0.02\,rz(ResistanceNear)
\]

โดย

\[
DepletionEdge = \log\left(\frac{ETD_{bid,1:3}+\varepsilon}{ETD_{ask,1:3}+\varepsilon}\right)
\]

### threshold เริ่มต้น
- **Enter passive long**: Score > 1.2
- **Enter aggressive long**: Score > 2.0
- **Cancel working long**: Score < 0.4
- **Flip / urgent exit long**: Score < -0.8 ติดต่อกัน 100ms+

เป็นค่าเริ่มต้นเท่านั้น ต้อง fit ตามตลาดจริง

---

# 8) เงื่อนไข cancel / reprice / move order

นี่คือส่วนที่ทำให้ระบบ “เทรดได้จริง”

---

## 8.1 Cancel order เมื่อ
สำหรับ passive buy ที่ bid1:

- signal หลุด threshold
- best bid ขยับลง
- bid support หาย / bid cancel spike
- queue ETA นานเกิน hold horizon
- มี opposite pressure เกิดขึ้น
- order อายุเกิน เช่น 1–1.5s แล้วไม่โดน
- spoof / toxic regime เกิดขึ้น
- resistance ด้านบนโผล่ขึ้นมาใหม่แบบ credible

---

## 8.2 Reprice เมื่อ
- best bid ขยับขึ้น และ signal ยัง long อยู่
- order เดิมไม่โดน fill และยังอยากรักษา join-at-best
- แต่ต้องเช็คว่าการย้ายราคา **ไม่ทำให้คิวใหม่ยาวเกินไป**

### กฎที่ดี
ถ้า long ยัง valid:
- best bid ขึ้น 1 tick
- order เดิมอยู่ต่ำกว่า best
- ถ้า \(P_{fill@newBid}\) ยังดี → cancel/rejoin
- ถ้า ask จะหมดก่อน → เปลี่ยนเป็น aggressive buy

---

## 8.3 อย่า reprice แบบไล่ไม่จบ
ต้องมี max chase เช่น:

- reprice ทุก 50–100ms
- สูงสุด 3–5 ครั้ง
- ถ้าเกินแล้วยังไม่โดน → ยอม skip หรือใช้ protected aggressive limit

---

# 9) กฎออกจาก position

---

## 9.1 Take profit แบบปกติ
ถ้า long แล้ว:

- ได้กำไร 1–2 ticks
- หรือชนใกล้ resistance / HVN / credible ask wall
- หรือ score ยังบวกแต่เริ่ม decay

ให้เริ่มขายออกแบบ passive ที่ ask1 ได้

### target ที่ดี
\[
TargetPrice =
\min(
NearestResistance - 1tick,\;
Entry + ExpectedMove
)
\]

---

## 9.2 Soft stop / signal stop
สำหรับ long ให้รีบออกเมื่อ:

- score กลายเป็นลบ
- bid1 deplete เร็ว
- bid refill หาย
- sell aggression มาแรง
- microprice พลิกลง
- support ใต้ถูกถอน

นี่ควรสำคัญกว่า fixed stop ธรรมดาในกลยุทธ์ microstructure

---

## 9.3 Hard stop
ถึงจะใช้ signal stop ก็ยังต้องมี hard stop เผื่อระบบ/latency

เช่น:
- ขาดทุน 2–3 ticks
- หรือเกิน volatility budget
- หรือ connection/latency fail

แล้วใช้ **marketable limit** ออกทันที

---

## 9.4 วิธี exit แบบ “ไม่ใช้ Market”
ตามที่คุณต้องการ

### ถ้า long แล้วต้องรีบปิด
- วาง sell limit ที่ **current best bid**
- ถ้า best bid ขยับลง → cancel แล้วไล่ใหม่ที่ best bid ล่าสุด
- ตั้ง guard:
  - reprice interval = 50–100ms
  - max chase = 3–5 ครั้ง
  - protect = 1 tick ถ้าจำเป็น

### Practical rule
ถ้า urgent มาก:
- ใช้ **aggressive limit** (marketable limit)
- ไม่ใช้ pure market
- เช่น sell ที่ bid1 หรือ bid1-1tick (ถ้าต้องการแน่ใจว่าหลุด)

---

# 10) Position sizing

อย่าใหญ่เกิน top of book

ตัวอย่าง:

\[
Qty =
\min\Big(
Q_{max},
\frac{RiskBudget}{HardStopTicks},
0.1 \cdot \min(Q^A_1,Q^B_1),
0.15 \cdot AvgTradedVolPerSec \cdot HoldSec
\Big)
\]

หลักการ:
- ไม่เกิน 5–10% ของ liquidity ใกล้สุด
- continuation ใช้ size มากกว่า reversal
- ถ้า spoof/churn เริ่มสูง → ลด size

---

# 11) No-trade conditions

ระบบดีต้องมี “ไม่ทำอะไร” เป็น state หลักด้วย

ไม่เทรดเมื่อ:

- spread > 2 ticks
- liquidity บางเกินไป
- churn สูงมาก
- spoof score สูง
- signal flip ถี่
- อยู่กลาง HVN หนาๆ แบบไม่มี bias
- latency ของคุณสูงเมื่อเทียบกับอายุของ best quote

กฎที่ใช้ได้จริง:
ถ้า RTT ของคุณ > 30–40% ของ median best-level lifetime  
กลยุทธ์ chase / queue priority จะเสียเปรียบมาก

---

# 12) โครงสร้าง implementation ที่แนะนำ

---

## 12.1 Modules
1. **OrderBookState**
2. **TradeTapeState**
3. **FeatureEngine**
4. **RegimeClassifier**
5. **SignalEngine**
6. **QueueEstimator**
7. **ExecutionManager**
8. **RiskManager**

---

## 12.2 Event loop (pseudo-code)

```python
on_market_event(event):
    update_book_and_trades(event)
    infer_add_cancel_fill()
    update_rolling_windows()

    feat = compute_features()
    regime = classify_regime(feat)

    if regime in ["TOXIC", "BALANCED_NO_EDGE"]:
        cancel_working_orders_if_any()
        manage_existing_position_conservatively()
        return

    score = compute_alpha_score(feat)

    # no position
    if position == 0 and no_working_order():
        if long_setup(feat, score):
            if passive_edge_long(feat) > aggressive_edge_long(feat):
                place_post_only_buy_at_best_bid()
            elif aggressive_edge_long(feat) > min_edge:
                place_marketable_limit_buy_at_best_ask()
        elif short_setup(feat, score):
            if passive_edge_short(feat) > aggressive_edge_short(feat):
                place_post_only_sell_at_best_ask()
            elif aggressive_edge_short(feat) > min_edge:
                place_marketable_limit_sell_at_best_bid()

    # working entry order
    elif working_entry_order():
        if should_cancel_entry(feat, score):
            cancel_order()
        elif should_reprice_entry(feat, score):
            cancel_replace()

    # in position
    else:
        if should_urgent_exit(feat, score):
            chase_exit_at_best_opposite()
        elif should_take_profit(feat, score):
            place_passive_exit()
        elif should_time_exit():
            flatten_with_marketable_limit()
```

---

# 13) สูตร edge สำหรับเลือก passive vs aggressive

อันนี้ useful มาก

## Passive edge (long)
\[
Edge_{passive,long} =
P_{fill} \cdot E[\Delta m_{H}]
- P_{adverse} \cdot Cost_{adverse}
- Fees
\]

## Aggressive edge (long)
\[
Edge_{aggr,long} =
E[\Delta m_{H}]
- SpreadCost
- TakerFees
- Slippage
\]

เลือก execution แบบที่ edge สูงกว่า และต้อง > 0

### หลักจำง่าย
- signal กลางๆ + fill ง่าย → passive
- signal แรง + ask กำลังจะหมด → aggressive

---

# 14) สิ่งที่ควร backtest / monitor

ถ้าจะให้ใช้ได้จริง ต้องวัดไม่ใช่แค่ win rate

วัด:

1. **Markout หลัง fill**
   - 100ms
   - 500ms
   - 1s

2. **Fill rate**
3. **Adverse selection**
   - พอโดน fill แล้ว price ไปผิดทางกี่ ticks
4. **Queue ETA accuracy**
5. **PnL หลัง fee/rebate**
6. **Cancel-to-fill ratio**
7. **Score bucket vs future return**

สิ่งที่สำคัญมาก:
> กลยุทธ์ order book ที่ดี ต้อง optimize “post-fill markout” ไม่ใช่แค่ทายถูกทิศทางเฉยๆ

---

# 15) ค่าตั้งต้นที่ใช้เริ่ม implement ได้

```yaml
levels_trigger: 5
levels_context: 25
depth_decay_lambda: 0.5

windows_ms:
  fast: 100
  mid: 500
  slow: 2000
  vp: 1800000   # 30 min

enter_score_passive: 1.2
enter_score_aggressive: 2.0
cancel_score: 0.4
flip_exit_score: -0.8

max_spread_ticks: 2
max_order_age_ms: 1500
max_hold_ms: 4000

reprice_interval_ms: 75
max_chase_count: 4
queue_cancel_ahead_rho: 0.5

spoof_large_order_quantile: 0.95
spoof_max_lifetime_ms: 300

min_fill_prob_passive: 0.60
min_persistence_ms: 150
```

---

# 16) สรุป framework แบบสั้นที่สุด

ถ้าจะย่อเป็น decision tree:

## Long เมื่อ
- top book เอนขึ้น
- real aggressive buy มากกว่า sell
- ask กำลังยุบ
- ask ไม่ refill หนา
- resistance ข้างหน้าไม่หนัก
- spoof ต่ำ
- ถ้า bid เราคิวจะไม่ทัน → ข้ามไปกิน ask

## Short เมื่อ
กลับด้านทั้งหมด

## Cancel เมื่อ
- เหตุผลที่เข้าไม่อยู่แล้ว
- คิวช้าเกิน
- support/resistance เปลี่ยน
- spoof/toxic เกิด

## Exit เมื่อ
- target ถึง
- score decay
- opposite pressure มา
- support/pull liquidity พัง
- time stop / hard stop

---

ถ้าคุณต้องการ รอบต่อไปผมสามารถต่อให้เป็น 1 ใน 3 แบบนี้ได้เลย:

1. **Pseudo-code ระดับ Python class พร้อมฟังก์ชันคำนวณ feature**  
2. **Spec สำหรับ backtest engine แบบ event-driven**  
3. **Rule table แบบ Long/Short/Cancel/Reprice/Exit ที่เอาไปเขียน bot ได้ตรงๆ**

ถ้าต้องการ ผมแนะนำให้ผมทำต่อเป็น **“เวอร์ชัน implement ได้จริง V1”** โดยผมจะร่างเป็น:
- โครงสร้างข้อมูล
- สูตรทุกตัว
- decision rules
- state machine ของ order
- pseudo-code แบบใกล้ Python/JS มากที่สุดให้เลยครับ

### Claude Opus 4.7
# 🎯 Order Book & Volume Trading System — Blueprint ฉบับ Implement ได้จริง

ผมจะเรียบเรียงจากไอเดีย 10 ข้อของคุณ แล้วต่อยอดให้เป็นระบบที่ครอบคลุม พร้อมสูตรและ pseudo-code ที่เอาไป code ต่อได้เลย แบ่งเป็น 8 ชั้น (Layer)

---

## 🧱 Layer 0: ปรัชญาและสมมติฐานของระบบ

ก่อนจะลงรายละเอียด ต้องตั้งหลักก่อน:

**สิ่งที่ระบบนี้เชื่อ:**
- ราคาในระยะสั้นถูกขับเคลื่อนด้วย **Order Flow Imbalance (OFI)** ไม่ใช่ข่าวหรือ TA
- Order Book คือ "อดีตที่จะเกิด" — liquidity หนา = แรงต้าน, liquidity บาง = แรงผ่าน
- **Market Order กิน Limit Order** → ฝั่งที่โดน fill เยอะ = ฝั่งที่กำลังแพ้ในระยะสั้น
- Spoofing มีจริง → ห้ามเชื่อ depth อย่างเดียว ต้องดู **lifetime** ของออเดอร์

**สิ่งที่ระบบนี้ไม่เชื่อ / ไม่ทำ:**
- ไม่ใช้ Market Order เวลาปิด (ยกเว้น emergency stop) — ตามข้อ 10 ของคุณ
- ไม่ถือ position ข้ามสัญญาณกลับตัว
- ไม่ trade เวลา spread กว้างผิดปกติ

---

## 📡 Layer 1: Data Collection & Normalization

### 1.1 Data ที่ต้องเก็บ (stream แบบ real-time)

| Data | Source | Frequency |
|---|---|---|
| L2 Order Book (25 levels ต่อฝั่ง) | WebSocket depth stream | every update |
| Trade Tape (price, qty, side, ts) | WebSocket trade stream | every trade |
| Book snapshot | REST | ทุก 5 วินาที (ไว้ reconcile) |

### 1.2 โครงสร้างข้อมูลที่ควรเก็บใน memory

```python
# ต่อ level
{
  "price": 42150.5,
  "size": 1.234,
  "first_seen_ts": 1699999999.123,  # เอาไว้คำนวณ lifetime
  "last_updated_ts": ...,
  "size_history": deque([...], maxlen=100),  # track spoofing
}

# Ring buffer สำหรับ events
trade_buffer = deque(maxlen=5000)   # ~หลายนาที
book_event_buffer = deque(maxlen=10000)
```

### 1.3 Time window ที่ใช้วิเคราะห์
- **Ultra-short (200ms–1s)**: micro-flow, spoof detection
- **Short (1s–10s)**: fill rate, OFI
- **Mid (10s–1min)**: volume profile, trend bias
- **Context (1–5min)**: VPOC, liquidity regime

---

## 📐 Layer 2: Feature Engineering (สูตรคำนวณหลัก)

นี่คือหัวใจ — ทุกตัวคำนวณแบบ rolling window

### 2.1 Order Book Imbalance (OBI) — ตอบข้อ 2

**แบบ flat (ไม่ weight):**
$$OBI_{flat} = \frac{\sum_{i=1}^{N} V^{bid}_i - \sum_{i=1}^{N} V^{ask}_i}{\sum_{i=1}^{N} V^{bid}_i + \sum_{i=1}^{N} V^{ask}_i}$$

ค่าอยู่ใน [-1, +1] — บวก = Bid หนา (bullish bias)

**แบบ Distance-weighted (แนะนำ เพราะ level ใกล้สำคัญกว่าไกล):**
$$w_i = e^{-\lambda \cdot |P_i - P_{mid}|/P_{mid}}$$
$$OBI_w = \frac{\sum w_i V^{bid}_i - \sum w_i V^{ask}_i}{\sum w_i V^{bid}_i + \sum w_i V^{ask}_i}$$

แนะนำ λ ≈ 50–200 (ปรับตาม tick size)

### 2.2 Microprice (Weighted Mid) — ใช้เป็น "ราคาจริง"

$$P_{micro} = \frac{P_{ask} \cdot V_{bid}^{L1} + P_{bid} \cdot V_{ask}^{L1}}{V_{bid}^{L1} + V_{ask}^{L1}}$$

ถ้า `microprice > mid` → book เอียงขึ้น

### 2.3 Order Flow Imbalance (OFI) — ตอบข้อ 3, 5

สำหรับทุก event ของ best bid/ask:
$$e_n = \begin{cases} V^{bid}_n - V^{bid}_{n-1} & P^{bid}_n \geq P^{bid}_{n-1} \\ -V^{bid}_n & P^{bid}_n < P^{bid}_{n-1} \end{cases}$$

$$f_n = \begin{cases} -V^{ask}_n + V^{ask}_{n-1} & P^{ask}_n \leq P^{ask}_{n-1} \\ V^{ask}_n & P^{ask}_n > P^{ask}_{n-1} \end{cases}$$

$$OFI_t = \sum_{n \in t} (e_n + f_n)$$

นี่คือตัว "ดูความเร็วของการเปลี่ยนแปลง" (ข้อ 3, 8) แบบตัวเลขจริง

### 2.4 Trade Flow Imbalance (TFI) / Aggressor Ratio — ตอบข้อ 5

ทุก trade จะรู้ว่าเป็น buyer-initiated หรือ seller-initiated (tick rule หรือ side flag)

$$TFI_t = \frac{\sum V^{buy\_aggr} - \sum V^{sell\_aggr}}{\sum V^{buy\_aggr} + \sum V^{sell\_aggr}}$$

เมื่อ TFI > 0.3 ใน window 5s → "เคาะซื้อรัวๆ"

### 2.5 Fill Rate ต่อ level — ตอบข้อ 4, 5

นิยาม: **qty ที่หายไปจาก level นั้นเพราะโดน trade (ไม่ใช่ cancel)**

```
fill_rate[level] = Σ filled_qty[level] / Δt
cancel_rate[level] = Σ cancelled_qty[level] / Δt
add_rate[level]   = Σ added_qty[level] / Δt
```

ถ้า `fill_rate[best_ask] >> fill_rate[best_bid]` → คนเคาะซื้อ → bullish
ถ้า level ลึกๆ มี `add_rate` สูงมากแต่ `fill_rate` ต่ำ → **น่าจะเป็น wall ของจริง** (มีคนดักรอ)
ถ้า level ลึกๆ `add_rate` สูง แล้ว `cancel_rate` สูงตาม → **spoofing**

### 2.6 Spoofing / Ghost Liquidity Detection — ตอบข้อ 7

สำหรับแต่ละ order ที่เห็น ติดตาม:

$$Lifetime = t_{removed} - t_{added}$$
$$SpoofScore_{level} = \frac{\text{cancelled\_qty}}{\text{added\_qty} + \epsilon} \times \mathbb{1}[avg\_lifetime < \tau]$$

ถ้า SpoofScore > 0.7 และ avg_lifetime < 500ms → **ignore level นั้นในการคำนวณ OBI**

### 2.7 Book Update Intensity — ตอบข้อ 8

$$\text{Intensity}_t = \frac{\text{จำนวน book update ใน window}}{\Delta t}$$

ใช้เป็น "regime filter" — ถ้า intensity สูงผิดปกติ (z-score > 2) = ตลาดกำลังร้อน ให้ลด size

### 2.8 Volume Profile / VPOC — ตอบข้อ 6

แบ่งราคาเป็น bucket (เช่นทุก 0.5 tick):
```
volume_profile[price_bucket] += trade_qty
```

- **POC (Point of Control)** = bucket ที่ volume สูงสุด → เป็น magnet
- **HVN (High Volume Node)** = โซน support/resistance
- **LVN (Low Volume Node)** = ราคา "ทะลุเร็ว"

คำนวณทุก window 1–5 นาที (rolling)

### 2.9 Spread & Liquidity Health

$$Spread_{bps} = \frac{P_{ask} - P_{bid}}{P_{mid}} \times 10000$$

ถ้า spread > spread_percentile_95 → หยุดเทรด (market illiquid)

---

## 🧮 Layer 3: Composite Signal (สัญญาณรวม)

รวม feature ทั้งหมดเป็น **Signal Score** ใน [-1, +1]

### 3.1 Weighted Composite Score

$$S_t = w_1 \cdot OBI_w + w_2 \cdot \tanh(\alpha \cdot OFI) + w_3 \cdot TFI + w_4 \cdot \tanh(\beta \cdot (P_{micro}-P_{mid})/P_{mid}) + w_5 \cdot VP_{bias}$$

ข้อแนะนำเริ่มต้น:
```
w1 (OBI)      = 0.20
w2 (OFI)      = 0.30   ← สำคัญสุด (real momentum)
w3 (TFI)      = 0.25   ← aggressor flow
w4 (Micro)    = 0.15
w5 (VP bias)  = 0.10
Σw = 1.0
```

### 3.2 Filter & Gating

ก่อน signal จะใช้ได้ ต้องผ่าน gate ทั้งหมด:

| Gate | เงื่อนไข |
|---|---|
| Spread gate | `spread_bps < spread_p90` |
| Intensity gate | `update_intensity z-score ∈ [-2, +2]` |
| Spoof gate | top 3 levels spoof_score < 0.5 |
| Consistency gate | OBI, OFI, TFI ต้องเห็นด้วยกัน ≥ 2 ตัวจาก 3 |

### 3.3 Signal States

```
if S > +S_enter and gates_pass: signal = "STRONG_BUY"
elif S > +S_weak:                signal = "WEAK_BUY"
elif S < -S_enter:               signal = "STRONG_SELL"
elif S < -S_weak:                signal = "WEAK_SELL"
else:                            signal = "NEUTRAL"
```
เริ่มต้น: `S_enter = 0.35`, `S_weak = 0.15`

---

## 🎯 Layer 4: Entry Logic (หาราคาเข้า)

ไม่ใช่แค่รู้ทิศ แต่ต้อง **รู้ว่าวาง limit ที่ level ไหน** — ตอบข้อ 9

### 4.1 หา Target Entry Price

**BUY entry:**
1. หา **HVN ฝั่ง bid** ที่ใกล้ที่สุดจาก mid (support)
2. หา level ที่ `add_rate > 2×mean` และ `spoof_score < 0.3` (wall จริง)
3. Entry price = `max(best_bid, HVN_price, wall_price)` — วางที่ best bid หรือ join wall ที่หนาที่สุด
4. ถ้า signal = STRONG_BUY + TFI สูงมาก → ยอม cross spread วางที่ `best_ask - 1 tick` เพื่อคว้า fill

**SELL entry:** mirror ของด้านบน

### 4.2 Position Sizing

$$Size = Size_{base} \times |S_t| \times LiquidityFactor \times VolatilityFactor$$

```
LiquidityFactor  = min(1, total_depth_25 / depth_reference)
VolatilityFactor = min(1, vol_ref / realized_vol_1min)
```

กฎ: `Size ≤ 10% ของ volume ที่ queue ข้างหน้าใน level นั้น` (ไม่งั้น queue ยาวเกินไป ไม่ได้ fill)

---

## 🚪 Layer 5: Exit Logic

### 5.1 Exit triggers (เรียงความสำคัญ)

| # | Trigger | Action |
|---|---|---|
| 1 | **Signal flip** (S เปลี่ยนข้างเกิน S_weak) | **Aggressive exit** (ตามข้อ 10) |
| 2 | **OFI เริ่มเปลี่ยนทิศ** แม้ S ยังไม่ flip | Start trailing, ลด size ครึ่ง |
| 3 | Take Profit: ถึง HVN ฝั่งตรงข้าม | Limit exit ที่ HVN |
| 4 | Stop Loss: ราคาทะลุ LVN ผิดทาง | Aggressive limit exit |
| 5 | Time stop: ถือเกิน N วินาทีโดยไม่ขยับ | Limit exit |
| 6 | Spread blow out | Limit exit |

### 5.2 Aggressive Exit (ข้อ 10 ของคุณ)

**สำคัญ:** ห้าม market order แต่ต้อง **fill เร็ว**

```
Algorithm: "Pegged-to-opposite-side"
place limit at best_ask (ถ้าจะ sell) / best_bid (ถ้าจะ buy)
every book_update:
    if my_order.price != current_best_same_side:
        cancel + replace at new best
    if time_since_entry > T_panic (เช่น 2s) and not filled:
        replace at best_opposite ± 1 tick (cross a bit)
    if time_since_entry > T_emergency (เช่น 5s):
        allow market order (last resort)
```

---

## ⚙️ Layer 6: Order Management (ไล่ราคา/ย้าย/ยกเลิก)

### 6.1 Order Lifecycle States

```
PENDING → PLACED → [PARTIAL_FILLED] → FILLED
                 ↓
             REPRICING → PLACED
                 ↓
             CANCELLED
```

### 6.2 Repricing Rules — ตอบข้อ 7, 10

ออเดอร์ที่ยังไม่ fill ต้อง reprice เมื่อ:

| เงื่อนไข | Action |
|---|---|
| Best bid/ask เคลื่อนออกจากเรา > 1 tick (ฝั่งเรา "ตกชั้น") | **Chase**: cancel + replace ที่ new best |
| Queue ข้างหน้าเราโตผิดปกติ (add_rate spike) | Stay (คนมา back) |
| Level เรามี cancel_rate spike (คนถอน รอบตัวเรา) | **Withdraw**: cancel + รอ re-evaluate |
| Signal S อ่อนลง < S_weak | Cancel + รอ |
| Signal S flip | Cancel + flip direction |
| Spoof detected ที่ level ใกล้ๆ | Cancel |

### 6.3 Anti-Chasing Throttle

ห้าม cancel+replace ถี่เกิน (ประหยัด rate limit + หลีก whipsaw):

```
min_reprice_interval = 150 ms
max_reprices_per_minute = 60
ถ้าเกิน → ยอม passive รอ หรือ market exit ไปเลย
```

### 6.4 Partial Fill Handling

```
ถ้า filled_qty >= min_lot:
    treat as active position, set exit conditions
    ส่วนที่เหลือ: keep chasing หรือ cancel ตาม signal ปัจจุบัน
```

---

## 🛡️ Layer 7: Risk Management

### 7.1 ระดับป้องกัน

| Layer | Limit |
|---|---|
| Per-trade | stop loss = X ticks หรือ % ของ entry |
| Per-minute | max N trades (กัน overtrade) |
| Per-hour loss | ขาดทุนถึง Y% → หยุด 30 นาที |
| Daily loss | ขาดทุนถึง Z% → kill switch ปิดระบบทั้งวัน |
| Inventory | |net_position| ≤ MAX_INV |
| Latency | ถ้า book update delay > 500ms → หยุด |

### 7.2 Kill Switch Conditions

- Exchange disconnect > 1s
- Realized volatility spike > 5×baseline
- Consecutive losses ≥ K trades
- PnL drawdown > daily limit

---

## 💻 Layer 8: Pseudo-code สำหรับ Implement

```python
class OrderBookStrategy:
    def __init__(self, cfg):
        self.ob = OrderBook(depth=25)
        self.trades = TradeTape()
        self.position = 0
        self.open_orders = {}
        self.cfg = cfg

    # ---------- event handlers ----------
    def on_book_update(self, event):
        self.ob.apply(event)
        self.update_features()
        self.manage_open_orders()   # reprice/cancel
        self.evaluate_signal()

    def on_trade(self, trade):
        self.trades.add(trade)
        self.update_fill_rates(trade)

    # ---------- feature pipeline ----------
    def update_features(self):
        self.f = {
            'obi_w'     : self.compute_obi_weighted(),
            'ofi'       : self.compute_ofi(window=1.0),
            'tfi'       : self.compute_tfi(window=5.0),
            'micro'     : self.compute_microprice(),
            'vp_bias'   : self.compute_vp_bias(),
            'spread_bps': self.compute_spread_bps(),
            'intensity' : self.compute_update_intensity(),
            'spoof'     : self.compute_spoof_scores(),
        }

    def compute_signal(self):
        f = self.f
        s = (self.cfg.w1 * f['obi_w']
           + self.cfg.w2 * math.tanh(self.cfg.a * f['ofi'])
           + self.cfg.w3 * f['tfi']
           + self.cfg.w4 * math.tanh(self.cfg.b * (f['micro']-self.ob.mid)/self.ob.mid)
           + self.cfg.w5 * f['vp_bias'])
        return s

    def gates_pass(self):
        f = self.f
        return (f['spread_bps'] < self.cfg.spread_max
                and abs(f['intensity_z']) < 2
                and max(f['spoof'][:3]) < 0.5
                and self.consistency_check() >= 2)

    # ---------- decision ----------
    def evaluate_signal(self):
        s = self.compute_signal()
        if not self.gates_pass():
            self.cancel_all_entries()
            return

        if s > self.cfg.S_enter:
            self.handle_buy_signal(s)
        elif s < -self.cfg.S_enter:
            self.handle_sell_signal(s)
        elif abs(s) < self.cfg.S_exit and self.position != 0:
            self.start_exit()

        # signal flip → urgent flip
        if self.position > 0 and s < -self.cfg.S_weak:
            self.urgent_exit(side='SELL')
        if self.position < 0 and s > self.cfg.S_weak:
            self.urgent_exit(side='BUY')

    # ---------- entry ----------
    def handle_buy_signal(self, s):
        if self.position >= self.cfg.max_inv: return
        target_price = self.find_buy_entry_price()
        size = self.compute_size(s)
        self.place_or_update_order('BUY', target_price, size)

    def find_buy_entry_price(self):
        candidates = [
            self.ob.best_bid,
            self.nearest_hvn_below(),
            self.nearest_real_wall_below(),  # ไม่ใช่ spoof
        ]
        return max(c for c in candidates if c is not None)

    # ---------- order management ----------
    def manage_open_orders(self):
        for oid, o in list(self.open_orders.items()):
            if self.should_reprice(o):
                self.cancel_and_replace(o)
            elif self.should_cancel(o):
                self.cancel_order(o)

    def should_reprice(self, o):
        if o.side == 'BUY' and self.ob.best_bid > o.price:
            return True   # ตกชั้น ไล่
        if o.side == 'SELL' and self.ob.best_ask < o.price:
            return True
        if self.rate_limit_hit(): return False
        return False

    def should_cancel(self, o):
        if self.level_cancel_spike(o.price): return True
        if self.f['spoof_at'](o.price) > 0.7: return True
        if self.signal_changed_side(o.side):  return True
        return False

    # ---------- urgent exit (ข้อ 10) ----------
    def urgent_exit(self, side):
        qty = abs(self.position)
        price = self.ob.best_ask if side=='SELL' else self.ob.best_bid
        oid = self.place_limit(side, price, qty, tag='URGENT')

        # attach aggressive repricer
        self.urgent_tracker[oid] = {
            't0': now(), 'last_price': price, 'phase': 'passive'
        }

    def on_urgent_tick(self, oid):
        t = self.urgent_tracker[oid]
        age = now() - t['t0']
        new_best = self.ob.best_ask if side=='SELL' else self.ob.best_bid

        if age < self.cfg.T_panic:
            # passive: ไล่ best ฝั่งตัวเอง
            if new_best != t['last_price']:
                self.cancel_and_replace_at(oid, new_best)
        elif age < self.cfg.T_emergency:
            # cross 1 tick
            cross = self.ob.best_bid if side=='SELL' else self.ob.best_ask
            self.cancel_and_replace_at(oid, cross)
        else:
            # emergency market
            self.market_close(side, qty_remaining)
```

---

## 📊 Layer 9: Parameters Cheat Sheet (ค่าเริ่มต้น)

| Param | ความหมาย | ค่าเริ่ม |
|---|---|---|
| `depth_levels` | จำนวน level ที่ดู | 25 |
| `λ` | decay OBI weight | 100 |
| `window_ofi` | หน้าต่าง OFI | 1.0 s |
| `window_tfi` | หน้าต่าง TFI | 5.0 s |
| `window_vp` | หน้าต่าง Volume Profile | 180 s |
| `S_enter` | threshold เข้า | 0.35 |
| `S_weak` | threshold ออก/flip | 0.15 |
| `spread_max_bps` | spread สูงสุดที่ยอม | P90 historical |
| `T_panic` | เวลารอ passive urgent | 2.0 s |
| `T_emergency` | เวลาก่อน market | 5.0 s |
| `min_reprice_interval` | กัน chase ถี่ | 150 ms |
| `max_reprices_per_min` | rate limit | 60 |
| `spoof_threshold` | SpoofScore ตัดทิ้ง | 0.7 |
| `size_base` | base lot | ตาม risk budget |
| `daily_loss_limit` | kill switch | 2% equity |

---

## 🧪 Layer 10: ขั้นตอนก่อน live

1. **Record raw data** อย่างน้อย 2 สัปดาห์ (L2 + trades) — ระบบจะ backtest ได้ต่อเมื่อมีข้อมูลนี้
2. **Build simulator** ที่ replay book event-by-event + simulate queue position ของ order เรา (นี่คือหัวใจของ HFT backtest — ง่ายที่สุดคือสมมุติ pessimistic: เราอยู่ท้ายคิวเสมอ)
3. **Grid search** ค่า weight (w1–w5), S_enter, λ
4. **Walk-forward validation** — อย่าใช้ in-sample tune
5. **Paper trade** 1–2 สัปดาห์ วัด slippage จริง vs sim
6. **Live micro-size** เริ่มที่ 1/10 ของ target size
7. **Scale up** เมื่อ live Sharpe ≥ 80% ของ sim Sharpe

---

## 🔑 สรุปหลักที่คุณอาจยังไม่ได้มองใน 10 ข้อแรก

ที่เพิ่มให้จากไอเดียของคุณ:
1. ✅ **Microprice** — สำคัญกว่า mid เยอะ
2. ✅ **OFI แบบคณิตศาสตร์จริง** (Cont, Kukanov, Stoikov 2014)
3. ✅ **แยก cancel vs fill vs add** — คุณพูดถึง fill rate แต่ต้องเทียบกับ add/cancel ด้วยถึงจะจับ spoof ได้
4. ✅ **Queue position awareness** — size ต้องสัมพันธ์กับ queue ข้างหน้า
5. ✅ **Gating / Regime filter** — signal ที่ดีใน regime หนึ่งอาจพังในอีก regime
6. ✅ **Rate limit throttle** — จำเป็นมากเวลา reprice ถี่
7. ✅ **Kill switch หลายชั้น** — ต้องมีก่อน live เสมอ

---

ถ้าอยากให้ผมเจาะลึกส่วนไหนเพิ่ม — เช่น **สูตร OFI ขยายแบบหลาย level**, **วิธี simulate queue position ใน backtest**, หรือ **การ tune weight ด้วย Bayesian optimization** — บอกได้เลยครับ เดี๋ยวต่อให้ส่วนนั้นโดยเฉพาะ