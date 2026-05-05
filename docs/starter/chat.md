# ช่วยฉันคิดวิธีการเทรด โดยอาศัยหลักการดูเ

**User - --**

ช่วยฉันคิดวิธีการเทรด โดยอาศัยหลักการดูเพียง Order Book และ Volume จากที่ฉันคิดเบื้องต้น
1. ดู Order Book แต่ละฟากสูงสุด 25 ลำดับ
2. ดูวอลุ่ม ของแต่ละฝาก เปรียบเทียบกัน เช่นถ้าฝั่ง Buy มีวอลุ่มรองรับหนาแน่น กว่า Sell ตลาดมีโอกาสขึ้น
3. อัตราการเพิ่มขึ้น เปลี่ยนแปลงของวอลุ่ม (Rate ถี่บ่อย เปลี่ยนแปลงมากน้อยแค่ไหน)
4. อัตราการ Fill Rate ของแต่ละชั้นของ Order Book เพื่อหาดูว่า ชั้นไหน ที่โอกาสจะมีคนดักรอมากที่สุด
5. อัตราการ Fill Rate ของ Best Bid/Ask ดูว่าชั้น แรกสุด ฝั่งไหน fill rate มากกว่ากัน (แปลว่าฝั่งนั้นกำลังโดน) เช่น ถ้าฝั่ง Sell โดน Fill Rate ถี่ แปลว่ามีคนเคาะซื้อรัวๆ
6. เก็บ volume profile แต่ละช่วงระดับราคา เพื่อดูความหนาแน่น แต่ละช่วงราคาว่าเป็นโซน Buy/Sell
7. order book fillrate ที่เพิ่มๆ ลดๆไว้ อาจจะหลอกให้เข้า แล้วโดนถอนของ เป็นจังหว่ะที่ระบบก็ควรถอนย้าย Bid/Ask เช่นกัน
8. order book ความเร็ว/ถี่ ในการเปลี่ยนระดับ
9. เมื่อนำข้อมูลทั้งหมด มารวมแล้ววิเคราะห์จะทำให้เห็นภาพว่า ตอนนี้ควรเข้า Buy/Sell ที่ระดับราคาไหน หากสภาพ order book เปลี่ยนไป ก็พร้อมที่จะปรับเปลี่ยนตามไปทันที
10. กรณีมีสัญญาณตรงข้าม ข้อมูลข้างต้นบอกว่าน่าจะต้อง Sell แต่มี position Buy อยู่แสดงว่า ควร รีบเร่งปิด แต่ไม่ใช้ Market ควรไล่วางที่ best bid/ask หากราคาขยับเปลี่ยนไป ต้องไล่เปลี่ยนให้ทัน

ช่วยฉันคิดหลักการที่มันครอบคุม และละเอียดกว่าภาพกว้างๆ ตามที่ฉันยก รวมถึง ถ้ามีสูตรใช้คำนวนได้ก็ยิ่งดี รวมไปถึงเงื่อนไข การเข้าออก ยกเลิกออเดอร์ เปลี่ยนราคา ต่างๆ ช่วยฉันร่างตั้งแต่หลักการ มีอะไรบ้าง ดูอะไรบ้าง เงื่อนไขอะไรบ้าง จนไปถึงขั้น นำเอาไป implement ได้เลย

**User - --**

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

**User - --**

## Analysis

### Agreement
- This is a short-horizon microstructure strategy; candle-only or broad price-action views are not enough.
- A usable system needs real-time L2 order book plus trade prints, maintained locally from event streams.
- Raw bid-vs-ask volume is too naive; depth near the best bid/ask should carry more weight than distant levels.
- Displayed liquidity must be combined with executed flow (OFI/taker or trade-flow imbalance), not used alone.
- Add, cancel, and fill need to be separated so spoofing or short-lived walls do not mislead the signal.
- Entry, cancel, reprice, and exit should be event-driven, with fast cancel/replace tied to quote movement and signal changes.
- Passive-order logic must consider queue/fill realism; a directional signal is not enough if the order cannot get filled in time.
- Volume-profile context and no-trade filters like spread/liquidity/toxicity are important to avoid forcing trades.
- Backtesting should use tick/L2 replay or paper trading with realistic latency and fees, not candle bars.

### Key Differences
- How to weight depth in order-book imbalance
  - Gemini 3.1 Pro Preview: Uses weighted depth plus inverse distance to the best quote, making near-touch liquidity dominate strongly.
  - GPT-5.4 Pro: Uses exponential decay by level index and tracks separate imbalances for 3/5/10/25 levels.
  - Claude Opus 4.7: Uses exponential decay by price distance from mid, not by level index.
- How to combine features into the master signal
  - Gemini 3.1 Pro Preview: Uses hard confluence gates: OBI + OFI + taker imbalance + spoof filter + location filter.
  - GPT-5.4 Pro: Offers either a rule-based point score or a weighted robust-z alpha score, plus regime classification.
  - Claude Opus 4.7: Builds a single weighted composite score in [-1,1] with gating and consistency checks.
- Default execution style for entries
  - Gemini 3.1 Pro Preview: Maker-first at best bid/ask or one tick behind, with bounded chasing and abandonment rules.
  - GPT-5.4 Pro: Chooses passive vs aggressive from fill probability, depletion timing, and expected edge.
  - Claude Opus 4.7: Joins best quote/HVN/real wall by default, but will cross the spread when signal strength and aggressor flow are strong.
- Whether to ever use pure market orders on exits
  - Gemini 3.1 Pro Preview: Allows switching to market in panic conditions when flow collapses fast enough.
  - GPT-5.4 Pro: Tries to avoid pure market and prefers marketable limits even for urgent exits.
  - Claude Opus 4.7: Uses staged limit chasing first, then allows market only as a last-resort emergency after time thresholds.
- Role of volume profile in the strategy
  - Gemini 3.1 Pro Preview: Uses POC/VAH as a higher-level location filter so book signals do not fight larger auction structure.
  - GPT-5.4 Pro: Uses HVN/LVN mainly to classify chop vs open path and to reject poor risk/reward trades.
  - Claude Opus 4.7: Uses HVN/VPOC directly in entry-price selection and as take-profit targets.

### Partial Coverage
- They treat microprice as a first-class short-term fair-value/pressure signal; Gemini did not emphasize it. (raised by: GPT-5.4 Pro, Claude Opus 4.7)
- They explicitly discuss iceberg/refill or hidden-liquidity proxies rather than relying only on visible depth. (raised by: Gemini 3.1 Pro Preview, GPT-5.4 Pro)
- They define explicit market regimes or no-trade states such as chop, balanced, or toxic/spoof-heavy conditions. (raised by: GPT-5.4 Pro, Claude Opus 4.7)
- They provide explicit position-sizing formulas tied to risk budget and displayed liquidity; Gemini barely covered sizing. (raised by: GPT-5.4 Pro, Claude Opus 4.7)
- They add repricing throttles or rate-limit safeguards to stop over-chasing and reduce execution noise. (raised by: GPT-5.4 Pro, Claude Opus 4.7)
- They go beyond win rate in validation, calling for markout, queue realism, and/or walk-forward testing. (raised by: GPT-5.4 Pro, Claude Opus 4.7)

### Unique Insights
- Defines a very simple spoof filter as short-lived canceled volume divided by added volume over sub-100ms windows, then down-weights the book signal when it spikes. (from: Gemini 3.1 Pro Preview)
- Uses an unusually concrete exit heuristic: take profit one tick ahead of an abnormally thick opposing wall detected in the live book. (from: Gemini 3.1 Pro Preview)
- Compares expected passive fill time with estimated time-to-deplete of the opposing top levels to decide whether to stay passive or cross the spread. (from: GPT-5.4 Pro)
- Introduces HitShare, Refill, CredWall, and Absorption to distinguish true pressure from cancellations or hidden absorption. (from: GPT-5.4 Pro)
- Recommends periodic REST snapshot reconciliation so the local book is validated instead of trusting the stream blindly. (from: Claude Opus 4.7)
- Suggests a pessimistic queue assumption in simulation and only scaling live once live performance stays close to simulated performance. (from: Claude Opus 4.7)

### Blind Spots
- None of the responses squarely address the MBP-vs-MBO limitation: with aggregated L2 depth, exact per-order lifetime, queue position, and fill-vs-cancel attribution are not truly observable without strong inference assumptions.
- No response fully specifies exchange-grade book reconstruction details such as sequence numbers, gap recovery, checksums, dropped packets, receive-vs-exchange timestamps, and clock synchronization.
- Venue-specific matching and order semantics—FIFO vs pro-rata, hidden-order priority, post-only/reduce-only/STP flags, min tick/lot/notional—were not integrated even though they directly affect fill models and execution logic.
- No model seriously tackles whether a fixed top-25 depth is appropriate per instrument, or how to adapt level count and price bins to different liquidity, spread, and tick-size regimes.

**Assistant - --**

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

**User - --**

ช่วยทำเป็นเอกสาร สรุป requirement -> design -> task และ
โครงสร้าง class Python
schema ของ feature/rolling window
ฟังก์ชันคำนวณแต่ละ metric
state machine ของ order
rule table Long/Short/Cancel/Reprice/Exit แบบพร้อมนำไปเขียน bot ต่อได้เลย
ทำเป็นไฟล์ .md แล้ว zip รวมมาเลยได้ไหม

**Assistant - --**

### Reasoning

**Considering file creation**

I need to mention that I can’t attach actual zip files here since there’s no tool for that. I want to ensure that any math I include uses dollar signs, but we might not need it at all. The user asked specifically for `.md` files and a zip, so I could provide a Python script named `build_orderbook_docs.py` that generates all the requested `.md` documents and zips them. It could be easiest to give the script plus a preview of the documents.**Planning documentation creation**

I’m thinking we could provide both a concise package plan and a Python script called `generate_docs_zip.py` that creates all the markdown documents and zips them up. However, this could result in a large output. I need to balance the response length while ensuring it’s still comprehensive. Another option is to provide one `spec.md` file along with a zip command. The user specifically requested detailed content, so maybe offering a comprehensive `.md` file and optional split files is best. 

I could say, "ด้านล่างเป็นแพ็กไฟล์ 9 ไฟล์ + สคริปต์สร้าง zip." I can include the contents of each `.md` file, even though it’ll be lengthy. I should note that direct zipping isn't possible here.**Preparing markdown files and script**

I’m thinking of saying: "แน่นอน — I'll prepare a set of markdown files along with a Python script to generate and zip everything on your machine since I can't send binary `.zip` files directly here."

I'll show the project tree and provide a single Python generator script that writes all the necessary content and zips it up. This approach might fulfill the user's request for easy implementation and allow them to run the script directly. I'll use `pathlib` and `zipfile`, and ensure the script covers all requested topics, even if it becomes large. 

Maybe I can also provide actual document content for copy-paste, but the script seems more user-friendly. I can include both the `deliverables/` tree and the `build_docs_zip.py` script. If the user wants, I could expand into a source code package skeleton next, likely including class structure code in the documentation, and maybe even actual Python class skeletons under `src/`, since the user asked about "Python class structure."**Creating markdown documentation**

The user asks if I can create `.md` files and zip them together, which suggests they primarily want documentation. However, they also mention needing class schema and function calculations. I can certainly include those in markdown. I think the best approach would be to:

1. Acknowledge that I can't attach a zip file directly. 
2. Provide a `generate_orderbook_docs.py` script that creates various markdown files, like `README.md`, `requirements.md`, `design.md`, etc., and then zips `orderbook_bot_spec.zip`.
3. Maybe I can include the script code since it will contain all document content as strings. 

I need to ensure code fences use triple backticks and names are formatted properly. While crafting detailed documentation, I'll include relevant formulas and rule tables, keeping them structured but not too large. I must also handle any special formatting within the Python triple quotes correctly, using raw strings when necessary.**Deciding on documentation formatting**

I'm considering using `textwrap.dedent` with triple single quotes for the documentation. Do I need to escape triple quotes if they're inside the docs? I want to avoid triple backticks within markdown files, but since the script will generate markdown containing them, it should be fine as long as the outer code block in the chat doesn’t conflict. 

I can include the entire Python script in a code fence and place triple backticks as plain text in the Python strings. Managing quoting is essential here. Using triple double quotes for Python strings could work, and I could also use raw strings and triple single quotes, especially since the docs may contain apostrophes. 

It might be easier to provide all document content directly in separate code blocks for copying instead of a massive generator script, but that would mean no zip. Combining my ideas might be best: I could offer one bash or Python script to create the documentation. That seems like the most practical solution!**Considering user needs for documentation**

The user can run the provided script and instantly generate the zip file. I’m pondering whether I should suggest, "ถ้าต้องการ ผมสามารถรอบถัดไปแตกเป็นไฟล์ `.py` skeleton เพิ่มให้," or if it's better to hold off for now since they've only requested documentation. However, it seems like adding class structures and metrics in the documentation could be beneficial, so maybe I should include that in the current offering instead. Balancing their request with helpful details is key!**Designing documentation content**

I'm working on the content layout for the documentation. 

For `README.md`, I'll include an overview of the package, a list of files, and instructions on how to use everything.

The `01_requirements.md` should cover goals, assumptions, data and functional requirements, risks, and success metrics. 

In `02_design.md`, I’ll outline system architecture, module details, event flow, and persistence.

I also want to provide a breakdown of implementation tasks in `03_tasks.md`, along with a definition of done.

For `04_python_class_structure.md`, I can include a list of core classes, possibly with dataclasses, and method signatures. 

Then, `05_feature_schema.md` will detail schemas for real-time state and rolling windows, while `06_metric_functions.md` will list each metric's function signatures and edge cases.

After that, `07_order_state_machine.md` will describe states and transitions, and `08_rule_tables.md` will cover priority rules and thresholds. 

I’ll potentially include actual formulas throughout the documentation as well.**Finalizing documentation and scripts**

I need to ensure all equations are formatted with `$...$`. I'm considering adding a `09_config_template.md` that includes an example YAML config, even though the user didn’t specifically ask for it. It could fit well with the design or tasks, but it's not strictly necessary.

I should include a Python script named `build_zip.py` that writes all the documentation files. It might make sense to also have minimal documentation for a `config.yaml`. The user expressed a desire for markdown files and a zip package, but since I can't attach a binary zip directly, I'll clarify that while I'm providing a generator for it.

I could ask if they want me to generate `.py` source skeletons, but I should probably stick with just the markdown files to keep the scope clear. I’ll focus on drafting the generator script to ensure the code is valid and meets the necessary requirements.**Structuring documentation content**

I’m planning to map out the documentation as a dictionary with filenames and their corresponding content. I'll be using `pathlib.Path` and `zipfile.ZipFile` for file handling. For each document, I'll write `textwrap.dedent(content).strip() + "\n"` to ensure proper formatting before zipping everything together. 

It's important to include the documentation content itself, ensuring that formulas are consistently formatted with `$...$`, even within the documents. 

For the README, I plan to include an overview, instructions for building the zip with `python build_docs_zip.py`, a project tree, and intended usage. 

The requirements document will have sections covering product goals, scope, assumptions, input data requirements, functional and non-functional requirements, risk requirements, and acceptance criteria, possibly including identifiers like FR-001. 

The design document will detail the architecture, event-driven pipeline, data flow, local book reconstruction, feature pipeline, decision pipeline, execution pipeline, fault handling, and possibly module interfaces.

For the tasks section, I'll outline a roadmap by phases and tasks, including a backlog table with IDs like T001 for prioritization and estimation.**Outlining project phases and classes**

I'm thinking of structuring the roadmap into several phases to clearly outline the progression. The phases could include: Phase 1 for Data Infrastructure, Phase 2 for Feature Engine, Phase 3 for Signal Rules, Phase 4 for Execution, Phase 5 for Replay/Backtesting, and Phase 6 for Live Safeguards. Each phase would also include a Definition of Done.

In the Python class structure document, I plan to detail classes and method signatures, using dataclasses to describe components such as `BookLevel`, `TradePrint`, `WorkingOrder`, and many others. I can show complete dataclass definitions along with class stubs since the user has asked for structure.

For the feature schema, I’ll create namespaces like `book.*`, `flow.*`, and `meta.*`. Each feature will include essential details like name, data type, window, description, formula, dependencies, and default handling for missing data. Adding a sample JSON dictionary structure could also be helpful!**Detailing metrics and order state machine**

For the metrics section, I'm listing each metric like `mid_price`, `spread_ticks`, `microprice`, and so on. I should include Python signatures, short formulas, and note any edge cases for clarity.

In the order state machine section, I want to define states and transitions, possibly formatted in a table with columns for state, event, guard, action, and next state. For example, the transition from FLAT to SUBMITTING_ENTRY on a signal or from WORKING_ENTRY to LONG_ACTIVE on a full fill. I'll also note invariants for each state and mention that urgent exit precedence is important, such as moving quickly from LONG_ACTIVE to SUBMITTING_EXIT when conditions change.**Creating rule tables and scripts**

For the rule tables, I’m planning to provide entries for scenarios like no trade filters, long and short setups, and take profit strategies, among others. Including threshold defaults and maybe a truth table could make the tables clearer. 

I’m considering adding a YAML config template in `09_config_template.md` for helpful context, though it wasn't part of the user's request. 

I’ll also indicate that I can send a `.py` skeleton file if needed. Integrating aspects from their analysis, such as MBP/MBO and sequence numbers, seems essential for clarity. The final script will need to be concise, ensuring it doesn't exceed length limitations.**Drafting the script content**

I want to ensure the script maintains a manageable size, targeting around 100-200 lines per file, and possibly totaling about 700 lines. I’m wondering if presenting file contents in collapsible sections might be helpful, though the user requested specific files. 

Instead, I might create a concise generator (`docs = {filename: content}`) with reduced content detail while still being informative. I need to be careful with the math notation, using dollar signs for formulas, and avoid parentheses for non-math text to keep things clear and consistent!**Addressing document limitations**

I need to clarify that we can include formulas in the docs, which is great! However, I also have to mention that I can't send binary zip files directly. I can explain in Thai: "ได้ครับ — ในแชตนี้ผมส่งไฟล์ไบนารี `.zip` ตรงๆ ไม่ได้ แต่ผมจัดให้เป็นสคริปต์ตัวเดียวที่สร้างไฟล์ `.md` และ zip ให้อัตโนมัติ." This is just a limitation of the interface, not an unsolved problem. 

While it might be worth asking if they want a version split by venue, I'll focus on creating the script for now, ensuring proper Python string use for the document contents.**Structuring the script**

I'm laying out my script for generating documentation for the order book bot. It starts with imports like `Path`, `ZipFile`, and `dedent`. I want to keep the content in the `docs` dictionary organized. For the README.md, I'll aim for a concise approach. 

In the 01_requirements.md, I might add a table for functional requirement IDs, which sounds helpful. For 02_design.md, I could include architectural details, but maybe skip Mermaid since it's not universally supported. A simple pseudograph code block could work instead. 

Also, in the 04_class_structure, I plan to define a code skeleton for classes, like showing method signatures. And for the 05_feature_schema, I may present a sample dataclass or dictionary structure with tables detailing key, type, window, formula, and notes. Let's begin crafting these!**Drafting documentation and code**

In section 06, I'll include code stubs for metric functions, giving enough detail for users to build on rather than full implementations. For section 07, a state machine table should be organized using clear tables, and in section 08, I can create rule tables with specified thresholds.

I ponder if this setup satisfies the user’s request for a bot-ready format — I think it could! Since they specifically asked for class structures, I’ll add code skeleton snippets and formulas throughout the documentation. 

It might be helpful to also include a task backlog with different priority levels (P0/P1/P2) along with deliverables. I want to ensure that while crafting this content, each part is comprehensive but manageable, especially since my final output will just be the script with brief instructions. I’ll watch for potential issues with triple backticks in markdown within Python code as well. Let’s proceed thoughtfully!**Finalizing the documentation approach**

I realize that including triple backticks inside the Python script in the chat code fence is fine since the markdown parser won’t mind what's inside a code fence. So, I’ll write concise yet complete documentation, aiming for around eight documents, each between 80-150 lines.

It would be helpful to include default config thresholds in the rule tables. Since the user is Thai, I think producing the documents in Thai is best, using English technical terms in parentheses. I'd like to incorporate all formulas throughout the docs using the appropriate markdown for inline and block formulas.

I don’t need to call any external tools for this. The final answer should consist of a brief note, a code fence with the generator script, and clear commands on how to use it, along with a sample expected output tree for better clarity. Let's get this organized!**Drafting documentation content**

I’m ready to build the docs content! First, I need to ensure there aren’t too many unsupported characters. I’m not going to include an additional file like `docs/09_acceptance_checklist.md`. I’ll start with `README.md` and move on to `01_requirements.md`, which will contain the objective, assumptions, functional requirements (FRs) like consuming L2+trades and maintaining rolling windows, non-functional requirements (NFRs), constraints, and possibly acceptance criteria.

Moving to `02_design.md`, I’ll describe the architecture, illustrating the block connections and event flow, like FeedHandler to LocalOrderBook and so forth. I’ll include details on fault handling and data integrity.

For `03_tasks.md`, I'll outline the phases and tasks, including the definition of done (DoD), aiming for around six phases.

Finally, in `04_python_class_structure.md`, I’ll list the classes and their method signatures to provide clarity on the structure. Let’s get to crafting this content!**Structuring code and documentation**

I’m crafting the structure for several components. For the `TradePrint` and `LocalOrderBook` classes, I think of methods like `load_snapshot()`, `apply_delta()`, and `top_n()` to maintain functionality, along with `StrategyEngine.on_market_event` for event handling.

In `05_feature_schema.md`, I'll present example dictionaries and tables organized by namespace. Then, for `06_metric_functions.md`, I’ll outline function signatures and formulas, such as calculating mid and microprice and be sure to note input, output, and edge cases.

Moving on to `07_order_state_machine.md`, I’ll include a table for states, events, guard conditions, and pseudocode.

Next, in `08_rule_tables.md`, I might present around ten subtables showcasing rules. Even though the user didn't request it, including a `09_config_template.md` with YAML could be beneficial, but maybe I’ll limit the size of the documentation. I might include a sample folder tree for organization, along with a `docs/09_config_defaults.md` if it doesn’t complicate things too much. Let’s keep pushing through this documentation!**Drafting the final script**

I want to make sure I mention that if the user is interested, I can generate a skeleton for the `src/` package in `.py` format as the next step. Now I’m ready to produce the final answer, which will include the script, ensuring it’s valid. I’ll keep the details concise but sufficient for the user's needs. While there might be some Unicode issues, I think it will work fine. Now, let's get to drafting the actual script!

ได้ครับ — **ในแชตนี้ผมแนบไฟล์ไบนารี `.zip` ตรงๆ ไม่ได้**  
แต่ผมจัดให้เป็น **สคริปต์ Python ตัวเดียว** ที่เมื่อรันแล้วจะ:

1. สร้างชุดไฟล์ `.md` ตามที่คุณต้องการ  
2. รวมเป็นไฟล์ `orderbook_bot_spec.zip` ให้อัตโนมัติ

ด้านล่างนี้คือไฟล์ `build_orderbook_docs_zip.py`  
คัดลอกไปบันทึก แล้วรันได้เลย

```python
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from textwrap import dedent

ROOT = Path("orderbook_bot_spec")

docs = {
    "README.md": r"""
# Order Book + Volume Trading Bot Spec

เอกสารชุดนี้เป็น blueprint สำหรับพัฒนาระบบเทรดแบบ microstructure โดยใช้ข้อมูลหลักจาก:

- L2 Order Book
- Trade Prints / Tape
- Rolling Window Features
- Event-driven Execution

## โครงสร้างไฟล์

- `README.md`
- `docs/01_requirements.md`
- `docs/02_design.md`
- `docs/03_tasks.md`
- `docs/04_python_class_structure.md`
- `docs/05_feature_schema.md`
- `docs/06_metric_functions.md`
- `docs/07_order_state_machine.md`
- `docs/08_rule_tables.md`

## วิธีใช้งาน

1. บันทึกสคริปต์นี้เป็นไฟล์ `build_orderbook_docs_zip.py`
2. รันคำสั่ง:

```bash
python build_orderbook_docs_zip.py
```

3. จะได้:
   - โฟลเดอร์ `orderbook_bot_spec/`
   - ไฟล์ `orderbook_bot_spec.zip`

## จุดประสงค์ของเอกสาร

เอกสารนี้ถูกจัดลำดับจาก:

1. Requirement
2. Design
3. Task Breakdown
4. Python Class Structure
5. Feature / Rolling Window Schema
6. Metric Functions
7. Order State Machine
8. Rule Tables สำหรับ Long / Short / Cancel / Reprice / Exit

## หมายเหตุสำคัญ

ระบบนี้ออกแบบภายใต้สมมติฐานว่า:

- เป็น **short-horizon strategy**
- ใช้ **event-driven architecture**
- ต้องมี **local order book reconstruction**
- ถ้าใช้ข้อมูลแบบ **MBP / aggregated L2** จะมีข้อจำกัดเรื่อง:
  - queue position จริง
  - lifetime ของออเดอร์รายตัว
  - fill vs cancel attribution
  - hidden / iceberg detection

ดังนั้นบาง metric จะเป็น **estimate** ไม่ใช่ ground truth

## Next Step ที่แนะนำ

หลังจากได้เอกสารนี้แล้ว ให้ทำต่อเป็น 2 ส่วน:

1. `src/` โค้ดจริงสำหรับ strategy engine
2. `replay/` ระบบ backtest แบบ event-driven

ถ้าต้องการ รอบถัดไปสามารถต่อยอดเป็น:

- skeleton โค้ด `.py`
- config `.yaml`
- test cases
- replay engine
- execution simulator
""",

    "docs/01_requirements.md": r"""
# 01 — Requirements

## 1) เป้าหมายของระบบ

สร้างระบบเทรดแบบ microstructure ที่ใช้ข้อมูลจาก:

- top-of-book และ L2 order book
- trade tape / aggressive flow
- rolling features
- execution feedback

เพื่อช่วยตัดสินใจ:

- ควรเข้า Long หรือ Short หรือไม่
- ควรใช้ passive หรือ aggressive execution
- ควร cancel / reprice / exit เมื่อใด
- ควรงดเทรดใน regime แบบใด

---

## 2) ขอบเขต

### In Scope
- Local order book reconstruction
- Trade tape ingestion
- Feature computation แบบ real-time
- Rolling windows หลายช่วงเวลา
- Regime classification
- Entry / exit / reprice rules
- Queue estimation
- Execution state machine
- Recorder / replay readiness

### Out of Scope
- Portfolio allocation หลายสินทรัพย์
- Cross-exchange arbitrage
- News / NLP signal
- Candlestick-based discretionary logic
- Machine learning model ขนาดใหญ่ใน V1

---

## 3) สมมติฐานหลัก

1. ราคาในระยะสั้นได้รับผลจาก order flow และ liquidity imbalance
2. Displayed liquidity เพียงอย่างเดียวเชื่อถือไม่ได้
3. Executed flow สำคัญกว่า displayed depth
4. Add / Cancel / Fill ต้องแยกจากกัน
5. Queue position มีผลกับ edge ของ passive order
6. Venue-specific rules มีผลต่อผลลัพธ์อย่างมีนัยสำคัญ

---

## 4) Functional Requirements

| ID | Requirement | รายละเอียด |
|---|---|---|
| FR-001 | Market Data Ingestion | รับ L2 incremental updates + trades |
| FR-002 | Snapshot Sync | โหลด snapshot และ apply delta ตาม sequence |
| FR-003 | Integrity Check | ตรวจ gap, checksum, stale state |
| FR-004 | Local Book | สร้าง local order book อย่างน้อย 25 levels |
| FR-005 | Trade Tape | เก็บ trade prints พร้อม timestamp และ side ถ้ามี |
| FR-006 | Rolling Windows | เก็บ rolling windows ระดับ 100ms / 500ms / 2s / 5m / 30m |
| FR-007 | Feature Engine | คำนวณ imbalance, OFI, AVI, fill/cancel/add, refill, ETD, spoof, VP |
| FR-008 | Regime Classifier | จัดตลาดเป็น continuation / absorption / chop / toxic / illiquid |
| FR-009 | Signal Engine | สร้าง score และ setup rules สำหรับ long/short |
| FR-010 | Queue Estimator | ประเมิน queue ahead, fill ETA, fill probability |
| FR-011 | Execution Selector | เลือก passive vs aggressive จาก edge + fill model |
| FR-012 | Order State Machine | จัดการ order lifecycle แบบ event-driven |
| FR-013 | Cancel / Reprice | ตัดสินใจยกเลิก/ย้ายราคา/ไล่ราคา |
| FR-014 | Exit Logic | TP, soft stop, hard stop, urgent exit |
| FR-015 | Risk Management | size, max position, kill switch, stale halt |
| FR-016 | Logging | บันทึก decisions, features, orders, fills |
| FR-017 | Replay Readiness | สามารถใช้ข้อมูลย้อนหลัง replay ได้ |
| FR-018 | Venue Config | รองรับ tick/lot/notional/fees/TIF/STP |

---

## 5) Non-Functional Requirements

| ID | Requirement | รายละเอียด |
|---|---|---|
| NFR-001 | Low Latency | Event loop ต้องประมวลผลเร็วและไม่ block |
| NFR-002 | Deterministic Replay | replay เดียวกันต้องได้ผลเหมือนเดิม |
| NFR-003 | Fault Tolerance | gap/checksum fail ต้อง resync ได้ |
| NFR-004 | Observability | มี metrics, logs, and decision traces |
| NFR-005 | Configurable | threshold และ weight ต้องปรับได้ผ่าน config |
| NFR-006 | Testability | metric functions ต้อง unit test ได้ |
| NFR-007 | Safe Failure | ถ้า data stale หรือ feed fail ต้อง halt entries |
| NFR-008 | Extensibility | เพิ่ม venue หรือ strategy variant ได้ง่าย |

---

## 6) Data Requirements

ระบบต้องการข้อมูลอย่างน้อย:

### Market Data
- `snapshot`
- `incremental depth updates`
- `trade prints`

### Metadata
- `symbol`
- `tick_size`
- `lot_size`
- `min_notional`
- `maker_fee`
- `taker_fee`
- `time_in_force`
- `matching_rule`

### Timestamp
- `exchange_ts`
- `recv_ts`
- `mono_ts`

---

## 7) ข้อจำกัดที่ต้องรับรู้

### MBP vs MBO
ถ้าข้อมูลเป็น MBP:
- queue position เป็น estimate
- order lifetime เป็น estimate
- fill/cancel separation เป็น estimate
- iceberg detection เป็น proxy

### Matching Rule
ถ้า venue ไม่ใช่ FIFO:
- fill probability ต้องเปลี่ยนสูตร
- queue model แบบ FIFO ใช้ตรงๆ ไม่ได้

### Rate Limits
กลยุทธ์ cancel/reprice ต้องเคารพ rate limits ของ venue

---

## 8) Success Criteria

ระบบ V1 ถือว่าใช้ได้เมื่อ:

1. local order book มีความถูกต้องและ resync ได้
2. features คำนวณได้ครบทุก event
3. replay ทำงาน deterministic
4. มี no-trade filters ที่หยุดเทรดเมื่อ data unreliable
5. entry/exit logic ทำงานตาม state machine ชัดเจน
6. คำนวณ passive vs aggressive edge ได้
7. มี logging พอสำหรับตรวจสอบ decision ย้อนหลัง

---

## 9) Acceptance Checklist

- [ ] โหลด snapshot และ apply delta ตามลำดับได้
- [ ] ตรวจจับ sequence gap ได้
- [ ] ตรวจ stale state ได้
- [ ] คำนวณ `I_3`, `I_5`, `I_10`, `I_25` ได้
- [ ] คำนวณ `OFI`, `AVI`, `CVD` ได้
- [ ] แยก `Add`, `Cancel`, `Fill` ได้ในระดับประมาณการ
- [ ] คำนวณ `HitShare`, `Refill`, `ETD`, `Spoof`, `Absorption` ได้
- [ ] มี regime classifier
- [ ] มี order state machine
- [ ] มี rule table สำหรับ Long/Short/Cancel/Reprice/Exit
- [ ] มี replay-ready logs
""",

    "docs/02_design.md": r"""
# 02 — Design

## 1) ภาพรวมสถาปัตยกรรม

ระบบควรเป็นแบบ event-driven

```text
Exchange Feed
    -> Feed Handler
    -> Snapshot Sync / Sequence Validator
    -> Local Order Book + Trade Tape
    -> Rolling Window Store
    -> Feature Engine
    -> Regime Classifier
    -> Signal Engine
    -> Queue Estimator
    -> Execution Manager
    -> Risk Manager
    -> Exchange Adapter
    -> Recorder / Logger
```

---

## 2) Module Breakdown

### 2.1 Feed Handler
หน้าที่:
- รับ websocket messages
- แยกประเภท snapshot / delta / trade
- timestamp receive time
- ส่ง event เข้า pipeline

### 2.2 Sequence Validator
หน้าที่:
- ตรวจ sequence continuity
- ตรวจ checksum
- แจ้ง `stale` หรือ `resync_required`

### 2.3 Local Order Book
หน้าที่:
- เก็บ bid/ask levels
- update ตาม incremental events
- query top levels
- query by price
- สร้าง snapshot ปัจจุบันสำหรับ feature engine

### 2.4 Trade Tape
หน้าที่:
- เก็บ trade prints ตามเวลา
- infer aggressor side หากไม่มีมาให้
- support rolling window queries

### 2.5 Rolling Window Store
หน้าที่:
- เก็บ aggregates ตาม windows:
  - 100ms
  - 500ms
  - 2s
  - 5m
  - 30m
- ควรแยก fast features กับ context features

### 2.6 Feature Engine
หน้าที่:
- คำนวณ metrics ทั้งหมด
- คืน `FeatureSnapshot`

### 2.7 Regime Classifier
หน้าที่:
- แยกตลาดเป็น:
  - `BUY_CONTINUATION`
  - `SELL_CONTINUATION`
  - `BUY_ABSORPTION`
  - `SELL_ABSORPTION`
  - `BALANCED`
  - `TOXIC`
  - `ILLIQUID`
  - `STALE`

### 2.8 Signal Engine
หน้าที่:
- คำนวณ score
- ตรวจ setup rules
- คืน recommendation:
  - `LONG_PASSIVE`
  - `LONG_AGGRESSIVE`
  - `SHORT_PASSIVE`
  - `SHORT_AGGRESSIVE`
  - `NO_TRADE`

### 2.9 Queue Estimator
หน้าที่:
- ประเมิน `queue_ahead`
- ประเมิน `fill_eta`
- ประเมิน `fill_probability`
- รองรับ FIFO เป็นหลักใน V1

### 2.10 Execution Manager
หน้าที่:
- place / cancel / replace / chase
- manage order state machine
- handle partial fills
- urgent exit flow

### 2.11 Risk Manager
หน้าที่:
- size checks
- max inventory
- max spread
- daily loss
- stale halt
- kill switch

### 2.12 Recorder / Logger
หน้าที่:
- log events
- log feature snapshots
- log decisions
- log order lifecycle
- log fills และ markouts

---

## 3) Event Flow

### 3.1 Book Update Flow
1. receive delta
2. validate sequence
3. apply to local book
4. derive book-change events
5. update rolling store
6. recompute features
7. classify regime
8. evaluate signals
9. manage orders

### 3.2 Trade Flow
1. receive trade
2. store trade print
3. infer aggressor if needed
4. update rolling trade aggregates
5. update add/cancel/fill attribution
6. recompute affected features

### 3.3 Order Update Flow
1. submit order
2. receive ack / reject / fill / cancel_ack
3. update working order state
4. update position
5. update risk
6. update next action

---

## 4) Local Order Book Design

### Data Structure
แนะนำ:
- bids: sorted descending by price
- asks: sorted ascending by price
- map by price for O(1) update
- top-N cache เพื่อดึงเร็ว

### Required Operations
- `load_snapshot()`
- `apply_delta()`
- `best_bid()`
- `best_ask()`
- `top_n(side, n)`
- `get_qty(side, price)`
- `spread_ticks()`
- `mid_price()`
- `microprice()`

### Integrity
เมื่อเกิด:
- sequence gap
- checksum mismatch
- crossed book
- stale feed

ให้:
- block new entries
- cancel passive entries
- request resync

---

## 5) Feature Pipeline Design

### 5.1 Feature Groups
- `book.*`
- `flow.*`
- `liquidity.*`
- `queue.*`
- `vp.*`
- `risk.*`
- `meta.*`

### 5.2 Update Frequency
- top-of-book features: every book event
- flow features: every book/trade event
- volume profile: every trade event
- context baselines: every few seconds or rolling updates

### 5.3 Windows
ขั้นต่ำ:
- `100ms`
- `500ms`
- `2s`
- `5m`
- `30m`

---

## 6) Decision Design

ใช้ 2 ชั้น:

### Layer A: Gating
ตลาดต้องผ่าน filter ก่อน เช่น:
- spread ไม่กว้าง
- data ไม่ stale
- spoof risk ไม่สูง
- churn ไม่สูงผิดปกติ
- regime ไม่ toxic

### Layer B: Score + Rule
เมื่อผ่าน gate แล้ว:
- คำนวณ long/short score
- ตรวจ must-have conditions
- เลือก passive หรือ aggressive จาก edge + fill model

---

## 7) Execution Design

### 7.1 Execution Modes
- `PASSIVE_POST_ONLY`
- `MARKETABLE_LIMIT`
- `URGENT_EXIT`
- `EMERGENCY_FLATTEN`

### 7.2 Execution Goals
- ลด adverse selection
- ไม่ chase เกินจำเป็น
- เคารพ rate limit
- maintain queue priority เมื่อคุ้มค่า

### 7.3 Urgent Exit
สำหรับ long:
- ปกติส่ง sell marketable limit ที่ `best_bid`
- ถ้า `best_bid` ขยับลงให้ reprice ตาม
- ถ้าเวลานานเกิน `T_emergency` ค่อยพิจารณา pure market

---

## 8) Risk Design

### Entry Block Conditions
- stale data
- spread > threshold
- invalid book
- max position reached
- kill switch active

### Active Position Protections
- soft stop by signal flip
- hard stop by ticks / volatility
- time stop
- emergency flatten

---

## 9) Venue-Aware Design

ต้องมี layer config แยก venue สำหรับ:

- matching rule
- hidden liquidity behavior
- post-only behavior
- STP
- min tick/lot/notional
- cancel/replace rate limits
- maker/taker fee

---

## 10) Observability Design

ต้องเก็บอย่างน้อย:

### Decision Log
- timestamp
- feature snapshot
- regime
- score
- chosen action
- reason codes

### Order Log
- client_order_id
- venue_order_id
- state transitions
- price
- qty
- remaining_qty
- ack_ts
- fill_ts

### Markout Log
- fill time
- price after 100ms / 500ms / 1s / 2s
- adverse/favorable excursion

---

## 11) Replay Design

Replay ต้องอ่าน:
- snapshots
- deltas
- trades
- order events

Replay ควร:
- deterministic
- configurable latency
- configurable queue assumptions
- support pessimistic MBP fill model

---

## 12) Design Principle สรุป

1. เชื่อ executed flow มากกว่า displayed size
2. เชื่อ persistent signals มากกว่า one-tick flicker
3. ใช้ book เป็น path และ timing
4. ใช้ tape เป็น confirmation
5. ใช้ queue model ก่อนเลือก passive
6. ถ้า data ไม่ reliable ให้ไม่เทรด
""",

    "docs/03_tasks.md": r"""
# 03 — Tasks

## 1) Phase Plan

| Phase | เป้าหมาย | Priority |
|---|---|---|
| P1 | Data Ingestion + Local Book | P0 |
| P2 | Feature Engine V1 | P0 |
| P3 | Signal + Regime + Rules | P0 |
| P4 | Execution + Order State Machine | P0 |
| P5 | Recorder + Replay | P1 |
| P6 | Risk + Monitoring + Kill Switch | P1 |
| P7 | Parameter Tuning + Validation | P1 |

---

## 2) Detailed Tasks

### P1 — Data Ingestion + Local Book

| ID | Task | Output | Priority |
|---|---|---|---|
| T001 | สร้าง market data adapter | parser สำหรับ snapshot/delta/trade | P0 |
| T002 | ทำ sequence validator | ตรวจ gap/checksum ได้ | P0 |
| T003 | สร้าง `LocalOrderBook` | query best/top-N ได้ | P0 |
| T004 | ทำ resync flow | recover จาก stale/gap ได้ | P0 |
| T005 | เก็บ timestamps 3 แบบ | `exchange_ts`, `recv_ts`, `mono_ts` | P0 |

### P2 — Feature Engine V1

| ID | Task | Output | Priority |
|---|---|---|---|
| T101 | คำนวณ mid/spread/microprice | top-of-book features | P0 |
| T102 | คำนวณ weighted imbalance | `I_3/I_5/I_10/I_25` | P0 |
| T103 | คำนวณ OFI | `OFI_100ms/500ms/2s` | P0 |
| T104 | คำนวณ AVI/CVD | trade-flow features | P0 |
| T105 | แยก add/cancel/fill แบบ estimate | liquidity deltas | P0 |
| T106 | คำนวณ fill/cancel/add rate | level metrics | P0 |
| T107 | คำนวณ hitshare/refill | credibility metrics | P0 |
| T108 | คำนวณ ETD / net depletion | path metrics | P0 |
| T109 | คำนวณ spoof ratio | spoof filter | P0 |
| T110 | คำนวณ absorption | continuation vs trap | P1 |
| T111 | คำนวณ volume profile | HVN/LVN/POC | P1 |

### P3 — Signal + Regime

| ID | Task | Output | Priority |
|---|---|---|---|
| T201 | สร้าง regime classifier | continuation / chop / toxic | P0 |
| T202 | สร้าง score model | `Score_L`, `Score_S` | P0 |
| T203 | ทำ gating rules | no-trade filters | P0 |
| T204 | ทำ passive vs aggressive selector | execution recommendation | P0 |

### P4 — Execution + OMS

| ID | Task | Output | Priority |
|---|---|---|---|
| T301 | สร้าง `WorkingOrder` model | local OMS object | P0 |
| T302 | สร้าง order state machine | state transitions ครบ | P0 |
| T303 | ทำ cancel/reprice logic | bounded chasing | P0 |
| T304 | ทำ urgent exit flow | marketable-limit escape | P0 |
| T305 | partial fill handling | correct position updates | P0 |
| T306 | rate limit throttle | safe execution | P1 |

### P5 — Recorder + Replay

| ID | Task | Output | Priority |
|---|---|---|---|
| T401 | event recorder | raw feed logs | P1 |
| T402 | feature recorder | offline analysis ได้ | P1 |
| T403 | decision log | debug signal ได้ | P1 |
| T404 | replay engine | deterministic simulation | P1 |
| T405 | queue simulation | conservative fill model | P1 |

### P6 — Risk + Monitoring

| ID | Task | Output | Priority |
|---|---|---|---|
| T501 | position sizing | qty allocator | P1 |
| T502 | hard stop / time stop | safety rules | P1 |
| T503 | daily loss kill switch | runtime protection | P1 |
| T504 | stale data halt | feed safety | P1 |
| T505 | monitoring dashboard/logs | observability | P1 |

### P7 — Validation

| ID | Task | Output | Priority |
|---|---|---|---|
| T601 | score bucket analysis | score vs future return | P1 |
| T602 | markout analysis | 100ms/500ms/1s/2s | P1 |
| T603 | passive vs aggressive comparison | execution edge analysis | P1 |
| T604 | walk-forward validation | robust thresholds | P1 |
| T605 | live shadow mode | paper trade validation | P1 |

---

## 3) Suggested Build Order

1. `LocalOrderBook`
2. `TradeTape`
3. `RollingWindowStore`
4. `FeatureEngine`
5. `RegimeClassifier`
6. `SignalEngine`
7. `QueueEstimator`
8. `ExecutionManager`
9. `RiskManager`
10. `ReplayEngine`

---

## 4) Definition of Done

### DoD — Data Layer
- [ ] snapshot + delta sync ทำงานได้
- [ ] gap/checksum fail แล้ว resync ได้
- [ ] top-of-book ถูกต้อง
- [ ] no crossed book after recovery

### DoD — Feature Layer
- [ ] ทุก feature คืนค่าได้แม้มี missing events บางส่วน
- [ ] edge cases เช่น zero volume ไม่ crash
- [ ] rolling windows update ตรงเวลา

### DoD — Signal Layer
- [ ] no-trade filters ทำงาน
- [ ] long/short rules อธิบาย reason ได้
- [ ] score มี traceable components

### DoD — Execution Layer
- [ ] order states ครบ
- [ ] cancel/reprice ไม่ loop ไม่จบ
- [ ] urgent exit ทำงานแม้ signal flip รุนแรง

### DoD — Replay Layer
- [ ] replay deterministic
- [ ] latency configurable
- [ ] fee / spread / slippage configurable

---

## 5) Testing Tasks

### Unit Tests
- metrics ทุกตัว
- book reconstruction
- queue update logic
- state transitions

### Integration Tests
- snapshot + delta + trade flow
- stale state handling
- urgent exit flow

### Simulation Tests
- continuation case
- spoof-heavy case
- chop regime
- spread blowout
- exchange reconnect

---

## 6) Delivery Recommendation

### Milestone 1
- data layer + basic features

### Milestone 2
- signal + basic execution

### Milestone 3
- replay + validation

### Milestone 4
- live shadow mode

### Milestone 5
- live micro-size
""",

    "docs/04_python_class_structure.md": r"""
# 04 — Python Class Structure

เอกสารนี้ให้โครงสร้าง class สำหรับ V1 โดยแยก responsibility ชัดเจน

---

## 1) Core Data Models

```python
from dataclasses import dataclass, field
from typing import Optional, Literal, Deque, Dict, List

Side = Literal["BUY", "SELL"]
OrderState = Literal[
    "NEW",
    "SUBMITTING",
    "WORKING",
    "PARTIAL",
    "FILLED",
    "CANCEL_PENDING",
    "CANCELED",
    "REJECTED",
]

StrategyState = Literal[
    "FLAT",
    "WORKING_ENTRY",
    "LONG_ACTIVE",
    "SHORT_ACTIVE",
    "WORKING_EXIT",
    "HALTED",
]

Regime = Literal[
    "BUY_CONTINUATION",
    "SELL_CONTINUATION",
    "BUY_ABSORPTION",
    "SELL_ABSORPTION",
    "BALANCED",
    "TOXIC",
    "ILLIQUID",
    "STALE",
]
```

```python
@dataclass
class BookLevel:
    price: float
    qty: float
```

```python
@dataclass
class TradePrint:
    symbol: str
    price: float
    qty: float
    side: Optional[Side]
    exchange_ts: int
    recv_ts: int
    mono_ts: int
```

```python
@dataclass
class BookDelta:
    symbol: str
    bids: list[tuple[float, float]]
    asks: list[tuple[float, float]]
    seq_start: int
    seq_end: int
    checksum: Optional[int]
    exchange_ts: int
    recv_ts: int
    mono_ts: int
```

```python
@dataclass
class WorkingOrder:
    client_order_id: str
    venue_order_id: Optional[str]
    symbol: str
    side: Side
    price: float
    qty: float
    remaining_qty: float
    state: OrderState
    is_entry: bool
    is_post_only: bool
    submit_ts: int
    ack_ts: Optional[int] = None
    last_reprice_ts: Optional[int] = None
    chase_count: int = 0
    tag: str = ""
```

```python
@dataclass
class Position:
    symbol: str
    qty: float = 0.0
    avg_price: float = 0.0
    realized_pnl: float = 0.0
    unrealized_pnl: float = 0.0
    side: Optional[Side] = None
```

---

## 2) Market Data Classes

### `LocalOrderBook`

หน้าที่:
- เก็บ bids / asks
- apply snapshot
- apply delta
- คืน best bid/ask
- คืน top levels
- ตรวจ crossed book

```python
class LocalOrderBook:
    def __init__(self, depth_cap: int = 25):
        self.depth_cap = depth_cap
        self.bids: dict[float, float] = {}
        self.asks: dict[float, float] = {}
        self.last_seq: int | None = None
        self.is_stale: bool = False
        self.last_exchange_ts: int | None = None
        self.last_recv_ts: int | None = None

    def load_snapshot(self, bids: list[tuple[float, float]], asks: list[tuple[float, float]], seq: int) -> None:
        ...

    def apply_delta(self, delta: BookDelta) -> bool:
        ...

    def best_bid(self) -> float | None:
        ...

    def best_ask(self) -> float | None:
        ...

    def top_n_bids(self, n: int) -> list[BookLevel]:
        ...

    def top_n_asks(self, n: int) -> list[BookLevel]:
        ...

    def get_qty(self, side: Side, price: float) -> float:
        ...

    def mid_price(self) -> float | None:
        ...

    def spread(self) -> float | None:
        ...

    def spread_ticks(self, tick_size: float) -> float | None:
        ...

    def is_crossed(self) -> bool:
        ...
```

### `TradeTape`

```python
from collections import deque

class TradeTape:
    def __init__(self, maxlen: int = 100000):
        self.trades = deque(maxlen=maxlen)

    def add(self, trade: TradePrint) -> None:
        ...

    def query_window(self, now_ts: int, window_ms: int) -> list[TradePrint]:
        ...

    def volume_by_side(self, now_ts: int, window_ms: int) -> dict[str, float]:
        ...
```

---

## 3) Rolling Storage

### `RollingWindowStore`

หน้าที่:
- เก็บ aggregates ต่อ window
- ลดภาระ recompute ทั้งหมดทุกครั้ง

```python
class RollingWindowStore:
    def __init__(self, windows_ms: list[int]):
        self.windows_ms = sorted(windows_ms)
        self.state: dict[int, dict] = {}

    def update_book_event(self, event_ts: int, payload: dict) -> None:
        ...

    def update_trade_event(self, event_ts: int, payload: dict) -> None:
        ...

    def get(self, window_ms: int) -> dict:
        ...
```

---

## 4) Feature Layer

### `FeatureSnapshot`

```python
@dataclass
class FeatureSnapshot:
    symbol: str
    ts: int

    mid: float | None = None
    spread: float | None = None
    spread_ticks: float | None = None
    microprice: float | None = None
    microprice_skew_ticks: float | None = None

    imbalance_3: float | None = None
    imbalance_5: float | None = None
    imbalance_10: float | None = None
    imbalance_25: float | None = None

    ofi_100ms: float | None = None
    ofi_500ms: float | None = None
    ofi_2s: float | None = None

    avi_100ms: float | None = None
    avi_500ms: float | None = None
    avi_2s: float | None = None
    cvd: float | None = None

    fill_rate_bid_1: float | None = None
    fill_rate_ask_1: float | None = None
    cancel_rate_bid_1: float | None = None
    cancel_rate_ask_1: float | None = None
    add_rate_bid_1: float | None = None
    add_rate_ask_1: float | None = None

    hitshare_bid_1: float | None = None
    hitshare_ask_1: float | None = None
    refill_bid_1: float | None = None
    refill_ask_1: float | None = None

    etd_bid_1_3_ms: float | None = None
    etd_ask_1_3_ms: float | None = None

    spoof_bid: float | None = None
    spoof_ask: float | None = None
    absorb_bid: float | None = None
    absorb_ask: float | None = None

    poc_price: float | None = None
    nearest_hvn_above: float | None = None
    nearest_hvn_below: float | None = None
    nearest_lvn_above: float | None = None
    nearest_lvn_below: float | None = None

    queue_ahead_bid1: float | None = None
    fill_eta_bid1_ms: float | None = None
    fill_prob_bid1_2s: float | None = None

    score_long: float | None = None
    score_short: float | None = None
    regime: str | None = None

    stale: bool = False
```

### `FeatureEngine`

```python
class FeatureEngine:
    def __init__(self, cfg):
        self.cfg = cfg

    def compute(self, book: LocalOrderBook, tape: TradeTape, rolling: RollingWindowStore, now_ts: int) -> FeatureSnapshot:
        ...
```

---

## 5) Decision Layer

### `RegimeClassifier`

```python
class RegimeClassifier:
    def __init__(self, cfg):
        self.cfg = cfg

    def classify(self, feat: FeatureSnapshot) -> Regime:
        ...
```

### `SignalEngine`

```python
class SignalEngine:
    def __init__(self, cfg):
        self.cfg = cfg

    def score_long(self, feat: FeatureSnapshot) -> float:
        ...

    def score_short(self, feat: FeatureSnapshot) -> float:
        ...

    def long_setup(self, feat: FeatureSnapshot) -> bool:
        ...

    def short_setup(self, feat: FeatureSnapshot) -> bool:
        ...

    def choose_execution_mode(self, feat: FeatureSnapshot, side: Side) -> str:
        ...
```

### `QueueEstimator`

```python
class QueueEstimator:
    def __init__(self, cfg):
        self.cfg = cfg

    def estimate_queue_ahead(self, book: LocalOrderBook, side: Side, price: float, own_qty: float) -> float:
        ...

    def estimate_fill_eta_ms(self, queue_ahead: float, trade_rate: float, cancel_rate: float) -> float:
        ...

    def estimate_fill_probability(self, horizon_ms: int, eta_ms: float) -> float:
        ...
```

---

## 6) Execution Layer

### `ExecutionManager`

```python
class ExecutionManager:
    def __init__(self, adapter, cfg):
        self.adapter = adapter
        self.cfg = cfg
        self.working_orders: dict[str, WorkingOrder] = {}

    def place_entry(self, side: Side, price: float, qty: float, post_only: bool, tag: str) -> str:
        ...

    def place_exit(self, side: Side, price: float, qty: float, post_only: bool, tag: str) -> str:
        ...

    def cancel(self, client_order_id: str) -> None:
        ...

    def replace(self, client_order_id: str, new_price: float, new_qty: float | None = None) -> str:
        ...

    def on_order_ack(self, event: dict) -> None:
        ...

    def on_fill(self, event: dict) -> None:
        ...

    def on_cancel_ack(self, event: dict) -> None:
        ...
```

### `RiskManager`

```python
class RiskManager:
    def __init__(self, cfg):
        self.cfg = cfg
        self.daily_loss = 0.0
        self.kill_switch = False

    def can_enter(self, feat: FeatureSnapshot, position: Position) -> bool:
        ...

    def compute_order_qty(self, feat: FeatureSnapshot, position: Position) -> float:
        ...

    def should_hard_stop(self, feat: FeatureSnapshot, position: Position) -> bool:
        ...

    def should_halt(self, feat: FeatureSnapshot) -> bool:
        ...
```

---

## 7) Strategy Orchestrator

### `StrategyEngine`

```python
class StrategyEngine:
    def __init__(self, cfg, adapter):
        self.cfg = cfg
        self.book = LocalOrderBook(depth_cap=cfg.depth_cap)
        self.tape = TradeTape(maxlen=cfg.trade_tape_maxlen)
        self.rolling = RollingWindowStore(cfg.windows_ms)
        self.features = FeatureEngine(cfg)
        self.regimes = RegimeClassifier(cfg)
        self.signals = SignalEngine(cfg)
        self.queue = QueueEstimator(cfg)
        self.exec = ExecutionManager(adapter, cfg)
        self.risk = RiskManager(cfg)
        self.position = Position(symbol=cfg.symbol)
        self.state: StrategyState = "FLAT"

    def on_snapshot(self, snapshot: dict) -> None:
        ...

    def on_book_delta(self, delta: BookDelta) -> None:
        ...

    def on_trade(self, trade: TradePrint) -> None:
        ...

    def on_order_event(self, event: dict) -> None:
        ...

    def evaluate(self, now_ts: int) -> None:
        ...
```

---

## 8) Suggested Separation of Concerns

### ห้ามปะปนกัน
- `FeatureEngine` ไม่ควรยิง order เอง
- `ExecutionManager` ไม่ควรคำนวณ score เอง
- `RiskManager` ไม่ควร rebuild book เอง

### หลักการ
- state mutation ต้อง traceable
- pure functions ใช้กับ metrics
- side effects อยู่ใน execution / adapter เท่านั้น

---

## 9) Optional Supporting Classes

```python
class ExchangeAdapter:
    def place_limit(self, side: Side, price: float, qty: float, post_only: bool) -> str:
        ...

    def cancel_order(self, venue_order_id: str) -> None:
        ...
```

```python
class Recorder:
    def log_market_event(self, event: dict) -> None:
        ...

    def log_feature_snapshot(self, feat: FeatureSnapshot) -> None:
        ...

    def log_decision(self, decision: dict) -> None:
        ...
```

```python
class ReplayEngine:
    def run(self, path: str) -> None:
        ...
```

---

## 10) Recommended Package Structure

```text
src/
  adapters/
    exchange_adapter.py
    market_data_adapter.py
  core/
    types.py
    local_order_book.py
    trade_tape.py
    rolling_store.py
  features/
    metrics.py
    feature_engine.py
    volume_profile.py
  strategy/
    regime_classifier.py
    signal_engine.py
    queue_estimator.py
    strategy_engine.py
  execution/
    execution_manager.py
    order_state_machine.py
  risk/
    risk_manager.py
  replay/
    recorder.py
    replay_engine.py
  config/
    settings.py
tests/
```
""",

    "docs/05_feature_schema.md": r"""
# 05 — Feature Schema / Rolling Window Schema

## 1) แนวคิดการจัด namespace

เพื่อให้ง่ายต่อการ log, replay, debug และส่งเข้า model ต่อในอนาคต  
แนะนำให้ตั้งชื่อ feature เป็น namespace ดังนี้:

- `book.*`
- `flow.*`
- `liq.*`
- `queue.*`
- `vp.*`
- `signal.*`
- `meta.*`

---

## 2) Rolling Windows มาตรฐาน

| Window Key | ค่า | ใช้สำหรับ |
|---|---:|---|
| `w100` | 100ms | timing |
| `w500` | 500ms | short-term pressure |
| `w2000` | 2s | persistence |
| `w300000` | 5m | intraday micro context |
| `w1800000` | 30m | volume profile context |

---

## 3) Feature Snapshot Schema

ตัวอย่าง dictionary ที่แนะนำ:

```python
feature_snapshot = {
    "ts": 1710000000123,
    "symbol": "BTCUSDT",

    "meta": {
        "stale": False,
        "regime": "BUY_CONTINUATION",
        "latency_ms": 8.1,
        "quote_life_ms": 35.0,
    },

    "book": {
        "best_bid": 100.0,
        "best_ask": 100.1,
        "mid": 100.05,
        "spread": 0.1,
        "spread_ticks": 1.0,
        "microprice": 100.07,
        "microprice_skew_ticks": 0.2,
        "imbalance_3": 0.14,
        "imbalance_5": 0.19,
        "imbalance_10": 0.11,
        "imbalance_25": 0.07,
        "book_speed_100ms": 412.0,
        "best_change_rate_500ms": 18.0,
    },

    "flow": {
        "ofi_100ms": 21.0,
        "ofi_500ms": 84.0,
        "ofi_2s": 210.0,
        "avi_100ms": 0.22,
        "avi_500ms": 0.17,
        "avi_2s": 0.09,
        "cvd": 154.0,
        "buy_aggr_vol_500ms": 42.0,
        "sell_aggr_vol_500ms": 18.0,
    },

    "liq": {
        "fill_rate_bid_1": 0.31,
        "fill_rate_ask_1": 0.49,
        "cancel_rate_bid_1": 0.12,
        "cancel_rate_ask_1": 0.08,
        "add_rate_bid_1": 14.0,
        "add_rate_ask_1": 10.0,
        "hitshare_bid_1": 0.44,
        "hitshare_ask_1": 0.71,
        "refill_bid_1": 1.20,
        "refill_ask_1": 0.62,
        "nd_bid_1": -4.0,
        "nd_ask_1": 8.0,
        "etd_bid_1_3_ms": 1200.0,
        "etd_ask_1_3_ms": 340.0,
        "spoof_bid": 0.11,
        "spoof_ask": 0.18,
        "absorb_bid": 0.22,
        "absorb_ask": 0.09,
    },

    "queue": {
        "queue_ahead_bid1": 15.0,
        "fill_eta_bid1_ms": 640.0,
        "fill_prob_bid1_2s": 0.78,
    },

    "vp": {
        "poc_price": 100.0,
        "nearest_hvn_above": 100.4,
        "nearest_hvn_below": 99.8,
        "nearest_lvn_above": 100.2,
        "nearest_lvn_below": 99.9,
        "vah": 100.5,
        "val": 99.7,
    },

    "signal": {
        "score_long": 1.85,
        "score_short": -1.85,
        "execution_mode": "AGGRESSIVE_LONG",
    }
}
```

---

## 4) Book Features

| Key | Type | Window | สูตร / ความหมาย |
|---|---|---|---|
| `book.best_bid` | float | instant | ราคา bid ที่ดีที่สุด |
| `book.best_ask` | float | instant | ราคา ask ที่ดีที่สุด |
| `book.mid` | float | instant | $m_t = \frac{P^A_1 + P^B_1}{2}$ |
| `book.spread` | float | instant | $P^A_1 - P^B_1$ |
| `book.spread_ticks` | float | instant | `spread / tick_size` |
| `book.microprice` | float | instant | $\mu_t = \frac{P^A_1Q^B_1 + P^B_1Q^A_1}{Q^A_1 + Q^B_1 + \varepsilon}$ |
| `book.microprice_skew_ticks` | float | instant | $(\mu_t - m_t) / tick$ |
| `book.imbalance_3` | float | instant | weighted imbalance 3 levels |
| `book.imbalance_5` | float | instant | weighted imbalance 5 levels |
| `book.imbalance_10` | float | instant | weighted imbalance 10 levels |
| `book.imbalance_25` | float | instant | weighted imbalance 25 levels |
| `book.book_speed_100ms` | float | 100ms | ผลรวม absolute size changes ต่อเวลา |
| `book.best_change_rate_500ms` | float | 500ms | จำนวน best quote changes ต่อเวลา |

---

## 5) Flow Features

| Key | Type | Window | ความหมาย |
|---|---|---|---|
| `flow.ofi_100ms` | float | 100ms | OFI ระยะสั้นมาก |
| `flow.ofi_500ms` | float | 500ms | OFI หลักสำหรับ entry |
| `flow.ofi_2s` | float | 2s | persistence |
| `flow.avi_100ms` | float | 100ms | aggressive volume imbalance |
| `flow.avi_500ms` | float | 500ms | confirmation |
| `flow.avi_2s` | float | 2s | continuation context |
| `flow.cvd` | float | rolling | cumulative volume delta |
| `flow.buy_aggr_vol_500ms` | float | 500ms | buy aggressive volume |
| `flow.sell_aggr_vol_500ms` | float | 500ms | sell aggressive volume |

---

## 6) Liquidity Features

| Key | Type | Window | ความหมาย |
|---|---|---|---|
| `liq.fill_rate_bid_1` | float | 500ms | fill rate ที่ bid1 |
| `liq.fill_rate_ask_1` | float | 500ms | fill rate ที่ ask1 |
| `liq.cancel_rate_bid_1` | float | 500ms | cancel rate ที่ bid1 |
| `liq.cancel_rate_ask_1` | float | 500ms | cancel rate ที่ ask1 |
| `liq.add_rate_bid_1` | float | 500ms | add rate ที่ bid1 |
| `liq.add_rate_ask_1` | float | 500ms | add rate ที่ ask1 |
| `liq.hitshare_bid_1` | float | 500ms | สัดส่วนที่ bid ยุบเพราะ fill |
| `liq.hitshare_ask_1` | float | 500ms | สัดส่วนที่ ask ยุบเพราะ fill |
| `liq.refill_bid_1` | float | 500ms | bid refill หลังโดนกิน |
| `liq.refill_ask_1` | float | 500ms | ask refill หลังโดนกิน |
| `liq.nd_bid_1` | float | 500ms | net depletion ฝั่ง bid |
| `liq.nd_ask_1` | float | 500ms | net depletion ฝั่ง ask |
| `liq.etd_bid_1_3_ms` | float | 500ms | เวลาโดยประมาณที่ bid 1-3 จะหมด |
| `liq.etd_ask_1_3_ms` | float | 500ms | เวลาโดยประมาณที่ ask 1-3 จะหมด |
| `liq.spoof_bid` | float | 100ms / 500ms | spoof risk ฝั่ง bid |
| `liq.spoof_ask` | float | 100ms / 500ms | spoof risk ฝั่ง ask |
| `liq.absorb_bid` | float | 500ms | sell pressure absorbed by bids |
| `liq.absorb_ask` | float | 500ms | buy pressure absorbed by asks |

---

## 7) Queue Features

| Key | Type | Window | ความหมาย |
|---|---|---|---|
| `queue.queue_ahead_bid1` | float | instant | ปริมาณคิวหน้าเรา |
| `queue.fill_eta_bid1_ms` | float | derived | เวลาคาดการณ์ที่จะโดน fill |
| `queue.fill_prob_bid1_2s` | float | derived | ความน่าจะเป็นโดน fill ใน 2s |

---

## 8) Volume Profile Features

| Key | Type | Window | ความหมาย |
|---|---|---|---|
| `vp.poc_price` | float | 5m / 30m | ราคาที่ traded volume มากสุด |
| `vp.nearest_hvn_above` | float | 5m / 30m | HVN ใกล้ที่สุดด้านบน |
| `vp.nearest_hvn_below` | float | 5m / 30m | HVN ใกล้ที่สุดด้านล่าง |
| `vp.nearest_lvn_above` | float | 5m / 30m | LVN ใกล้ที่สุดด้านบน |
| `vp.nearest_lvn_below` | float | 5m / 30m | LVN ใกล้ที่สุดด้านล่าง |
| `vp.vah` | float | 30m | value area high |
| `vp.val` | float | 30m | value area low |

---

## 9) Meta / Health Features

| Key | Type | Window | ความหมาย |
|---|---|---|---|
| `meta.stale` | bool | instant | data unreliable |
| `meta.latency_ms` | float | rolling | receive / processing latency |
| `meta.quote_life_ms` | float | rolling | อายุเฉลี่ยของ best quote |
| `meta.regime` | str | instant | market regime ปัจจุบัน |

---

## 10) Missing Value Policy

### กฎแนะนำ
- ถ้าไม่มี data พอ ให้ใช้ `None`
- ห้ามแทนด้วย 0 โดยอัตโนมัติ ยกเว้น metric ที่ 0 มีความหมาย
- signal engine ต้อง reject feature snapshot ที่ critical field ยัง `None`

### Critical Fields
- `best_bid`
- `best_ask`
- `spread_ticks`
- `imbalance_5`
- `ofi_500ms`
- `avi_500ms`

---

## 11) Baseline / Normalization Fields

สำหรับ robust z-score ให้เก็บ baseline ของแต่ละ feature:
- median
- MAD
- update time

ตัวอย่าง:

```python
normalizers = {
    "book.imbalance_5": {"median": 0.01, "mad": 0.06},
    "flow.ofi_500ms": {"median": 2.0, "mad": 15.0},
}
```

---

## 12) Logging Recommendation

ควร log ทั้ง:
- raw feature value
- normalized value
- threshold result
- decision reason code

เช่น:

```python
decision_trace = {
    "score_long": 1.85,
    "components": {
        "imbalance_5_rz": 1.2,
        "ofi_500ms_rz": 2.1,
        "avi_500ms_rz": 1.5,
        "etd_edge_rz": 0.8,
        "spoof_penalty_rz": -0.2,
    },
    "reason_codes": ["BOOK_PRESSURE", "REAL_FLOW", "ASK_DEPLETING"]
}
```
""",

    "docs/06_metric_functions.md": r"""
# 06 — Metric Functions

เอกสารนี้ให้ function signatures, สูตร, และข้อควรระวังสำหรับ metric หลัก

---

## 1) Mid / Spread / Microprice

### `compute_mid`

```python
def compute_mid(best_bid: float, best_ask: float) -> float:
    return (best_bid + best_ask) / 2.0
```

สูตร:
$$m_t = \frac{P^A_1 + P^B_1}{2}$$

---

### `compute_spread`

```python
def compute_spread(best_bid: float, best_ask: float) -> float:
    return best_ask - best_bid
```

สูตร:
$$s_t = P^A_1 - P^B_1$$

---

### `compute_spread_ticks`

```python
def compute_spread_ticks(best_bid: float, best_ask: float, tick_size: float) -> float:
    return (best_ask - best_bid) / tick_size
```

---

### `compute_microprice`

```python
def compute_microprice(best_bid: float, best_ask: float, bid_qty_1: float, ask_qty_1: float, eps: float = 1e-12) -> float:
    return (best_ask * bid_qty_1 + best_bid * ask_qty_1) / (bid_qty_1 + ask_qty_1 + eps)
```

สูตร:
$$\mu_t = \frac{P^A_1Q^B_1 + P^B_1Q^A_1}{Q^A_1 + Q^B_1 + \varepsilon}$$

---

### `compute_microprice_skew_ticks`

```python
def compute_microprice_skew_ticks(microprice: float, mid: float, tick_size: float) -> float:
    return (microprice - mid) / tick_size
```

---

## 2) Weighted Book Imbalance

### `compute_weighted_depth`

```python
def compute_weighted_depth(levels: list[tuple[float, float]], best_price: float, tick_size: float, lambda_: float) -> float:
    total = 0.0
    for price, qty in levels:
        distance_ticks = abs(price - best_price) / tick_size
        weight = pow(2.718281828, -lambda_ * distance_ticks)
        total += weight * qty
    return total
```

### `compute_book_imbalance`

```python
def compute_book_imbalance(weighted_bid: float, weighted_ask: float, eps: float = 1e-12) -> float:
    return (weighted_bid - weighted_ask) / (weighted_bid + weighted_ask + eps)
```

สูตร:
$$I_N = \frac{D^B_N - D^A_N}{D^B_N + D^A_N + \varepsilon}$$

---

## 3) OFI

### `compute_ofi_event`

```python
def compute_ofi_event(prev_best_bid: float, prev_bid_qty: float,
                      prev_best_ask: float, prev_ask_qty: float,
                      best_bid: float, bid_qty: float,
                      best_ask: float, ask_qty: float) -> float:
    e = 0.0
    e += bid_qty if best_bid >= prev_best_bid else 0.0
    e -= prev_bid_qty if best_bid <= prev_best_bid else 0.0
    e -= ask_qty if best_ask <= prev_best_ask else 0.0
    e += prev_ask_qty if best_ask >= prev_best_ask else 0.0
    return e
```

สูตร:
$$
e_t =
\mathbf{1}_{P^B_t \ge P^B_{t-1}} Q^B_t
-
\mathbf{1}_{P^B_t \le P^B_{t-1}} Q^B_{t-1}
-
\mathbf{1}_{P^A_t \le P^A_{t-1}} Q^A_t
+
\mathbf{1}_{P^A_t \ge P^A_{t-1}} Q^A_{t-1}
$$

### `aggregate_ofi`

```python
def aggregate_ofi(events: list[float]) -> float:
    return float(sum(events))
```

---

## 4) Aggressive Volume Imbalance

### `compute_avi`

```python
def compute_avi(buy_aggr_vol: float, sell_aggr_vol: float, eps: float = 1e-12) -> float:
    return (buy_aggr_vol - sell_aggr_vol) / (buy_aggr_vol + sell_aggr_vol + eps)
```

สูตร:
$$AVI_W = \frac{V^{buy}_{aggr}(W) - V^{sell}_{aggr}(W)}{V^{buy}_{aggr}(W) + V^{sell}_{aggr}(W) + \varepsilon}$$

---

### `update_cvd`

```python
def update_cvd(prev_cvd: float, buy_aggr_vol: float, sell_aggr_vol: float) -> float:
    return prev_cvd + buy_aggr_vol - sell_aggr_vol
```

---

## 5) Add / Cancel / Fill Attribution

### แนวคิด
ใน MBP, เมื่อ qty ที่ price ระดับหนึ่งลดลง:
- ส่วนที่ตรงกับ traded volume ที่ระดับนั้น = fill
- ส่วนที่เหลือ = cancel

### `attribute_level_delta`

```python
def attribute_level_delta(prev_qty: float, new_qty: float, traded_vol_at_price: float) -> dict:
    if new_qty > prev_qty:
        return {"add": new_qty - prev_qty, "cancel": 0.0, "fill": 0.0}

    reduction = prev_qty - new_qty
    fill = min(reduction, traded_vol_at_price)
    cancel = max(0.0, reduction - fill)
    return {"add": 0.0, "cancel": cancel, "fill": fill}
```

ข้อควรระวัง:
- เป็น estimate ถ้าไม่มี MBO
- ต้อง align trade timestamps กับ book changes ให้ดี

---

## 6) Exposure / Fill Rate / Cancel Rate / Add Rate

### `compute_exposure`

```python
def compute_exposure(samples: list[tuple[float, float]]) -> float:
    total = 0.0
    for dt_ms, qty in samples:
        total += (dt_ms / 1000.0) * qty
    return total
```

สูตร:
$$Exposure_k(W) = \int_W Q_k(t)\,dt$$

### `compute_fill_rate`

```python
def compute_fill_rate(fill_vol: float, exposure: float, eps: float = 1e-12) -> float:
    return fill_vol / (exposure + eps)
```

### `compute_cancel_rate`

```python
def compute_cancel_rate(cancel_vol: float, exposure: float, eps: float = 1e-12) -> float:
    return cancel_vol / (exposure + eps)
```

### `compute_add_rate`

```python
def compute_add_rate(add_vol: float, window_seconds: float) -> float:
    return add_vol / max(window_seconds, 1e-12)
```

---

## 7) HitShare / Refill

### `compute_hitshare`

```python
def compute_hitshare(fill_vol: float, cancel_vol: float, eps: float = 1e-12) -> float:
    return fill_vol / (fill_vol + cancel_vol + eps)
```

สูตร:
$$HitShare_k = \frac{Fill_k}{Fill_k + Cancel_k + \varepsilon}$$

### `compute_refill_ratio`

```python
def compute_refill_ratio(add_after_hit: float, fill_vol: float, eps: float = 1e-12) -> float:
    return add_after_hit / (fill_vol + eps)
```

สูตร:
$$Refill_k = \frac{AddAfterHit_k}{Fill_k + \varepsilon}$$

---

## 8) Net Depletion / ETD

### `compute_net_depletion`

```python
def compute_net_depletion(fill_vol: float, cancel_vol: float, add_vol: float) -> float:
    return fill_vol + cancel_vol - add_vol
```

สูตร:
$$ND_k = Fill_k + Cancel_k - Add_k$$

### `compute_etd_ms`

```python
def compute_etd_ms(total_qty: float, depletion_rate_per_sec: float, eps: float = 1e-12) -> float:
    return 1000.0 * total_qty / max(depletion_rate_per_sec, eps)
```

สูตร:
$$ETD = \frac{Q}{rate}$$

---

## 9) Spoof Ratio

### `compute_spoof_ratio`

```python
def compute_spoof_ratio(short_lived_canceled_vol: float, short_lived_added_vol: float, eps: float = 1e-12) -> float:
    return short_lived_canceled_vol / (short_lived_added_vol + eps)
```

สูตร:
$$SDR_W = \frac{CanceledVol_{life<\tau}(W)}{AddedVol_{life<\tau}(W) + \varepsilon}$$

การใช้งาน:
- ถ้า `SDR` สูง ให้ down-weight book-based features

---

## 10) Absorption

### `compute_absorption`

```python
def compute_absorption(aggressive_vol: float, favorable_price_move_ticks: float) -> float:
    return aggressive_vol / (1.0 + max(0.0, favorable_price_move_ticks))
```

สูตร:
$$Absorption = \frac{AggressiveVol}{1 + FavorablePriceMoveTicks}$$

แปลผล:
- volume มาก แต่ราคาไปน้อย = absorption สูง

---

## 11) Volume Profile

### `update_volume_profile`

```python
def update_volume_profile(vp: dict[float, float], price: float, qty: float) -> None:
    vp[price] = vp.get(price, 0.0) + qty
```

### `compute_poc`

```python
def compute_poc(vp: dict[float, float]) -> float | None:
    if not vp:
        return None
    return max(vp.items(), key=lambda kv: kv[1])[0]
```

### `find_nearest_hvn_lvn`
หลักการ:
- HVN = local maxima ของ traded volume
- LVN = local minima ที่ volume ต่ำผิดปกติ

---

## 12) Queue Model

### `estimate_queue_ahead_fifo`

```python
def estimate_queue_ahead_fifo(visible_qty_at_level: float) -> float:
    return visible_qty_at_level
```

### `update_queue_ahead_fifo`

```python
def update_queue_ahead_fifo(queue_ahead: float, trade_to_level: float, cancel_at_level: float, rho: float = 0.5) -> float:
    return max(0.0, queue_ahead - trade_to_level - rho * cancel_at_level)
```

สูตร:
$$Q_{ahead}(t+\Delta) = \max(0, Q_{ahead}(t) - TradeToLevel - \rho \cdot CancelAtLevel)$$

### `estimate_fill_eta_ms`

```python
def estimate_fill_eta_ms(queue_ahead: float, own_qty: float, fill_rate_per_sec: float, eps: float = 1e-12) -> float:
    return 1000.0 * (queue_ahead + own_qty) / max(fill_rate_per_sec, eps)
```

### `estimate_fill_probability`

```python
def estimate_fill_probability(horizon_ms: float, eta_ms: float) -> float:
    if eta_ms <= 0:
        return 1.0
    # simple exponential approximation
    from math import exp
    return 1.0 - exp(-horizon_ms / eta_ms)
```

---

## 13) Edge Functions

### `edge_passive_long`

```python
def edge_passive_long(p_fill: float, expected_move_ticks: float, adverse_prob: float, adverse_cost_ticks: float,
                      maker_rebate_ticks: float, fee_ticks: float) -> float:
    return p_fill * expected_move_ticks + maker_rebate_ticks - adverse_prob * adverse_cost_ticks - fee_ticks
```

### `edge_aggressive_long`

```python
def edge_aggressive_long(expected_move_ticks: float, spread_cost_ticks: float, taker_fee_ticks: float, slippage_ticks: float) -> float:
    return expected_move_ticks - spread_cost_ticks - taker_fee_ticks - slippage_ticks
```

---

## 14) Normalization

### `robust_zscore`

```python
def robust_zscore(x: float, median: float, mad: float, eps: float = 1e-12) -> float:
    return (x - median) / (1.4826 * mad + eps)
```

---

## 15) Implementation Notes

1. metric functions ควรเป็น pure functions
2. side-specific metrics ให้แยกฟังก์ชันหรือส่ง side เป็น parameter
3. ถ้า feature ใช้ estimate จาก MBP ให้ tag ไว้ใน docs และ logs
4. ทุกฟังก์ชันต้อง handle:
   - zero division
   - missing best quotes
   - empty windows
   - out-of-order timestamps
""",

    "docs/07_order_state_machine.md": r"""
# 07 — Order State Machine

เอกสารนี้นิยาม state machine สำหรับ order และ strategy

---

## 1) Strategy State

| State | ความหมาย |
|---|---|
| `FLAT` | ไม่มี position และไม่มี working entry |
| `WORKING_ENTRY` | มี entry order ค้างอยู่ |
| `LONG_ACTIVE` | ถือ long position |
| `SHORT_ACTIVE` | ถือ short position |
| `WORKING_EXIT` | มี exit order ค้างอยู่ |
| `HALTED` | หยุดส่ง entry ใหม่ |

---

## 2) Order State

| State | ความหมาย |
|---|---|
| `NEW` | เพิ่งสร้าง local object |
| `SUBMITTING` | ส่งไป venue แล้ว รอ ack |
| `WORKING` | อยู่บน book แล้ว |
| `PARTIAL` | fill บางส่วน |
| `FILLED` | fill ครบ |
| `CANCEL_PENDING` | ส่ง cancel ไปแล้ว |
| `CANCELED` | cancel สำเร็จ |
| `REJECTED` | venue reject |

---

## 3) Strategy Transition Table

| Current State | Event | Guard | Action | Next State |
|---|---|---|---|---|
| `FLAT` | long setup | risk pass | place entry buy | `WORKING_ENTRY` |
| `FLAT` | short setup | risk pass | place entry sell | `WORKING_ENTRY` |
| `WORKING_ENTRY` | order filled long | qty > 0 | open long position | `LONG_ACTIVE` |
| `WORKING_ENTRY` | order filled short | qty > 0 | open short position | `SHORT_ACTIVE` |
| `WORKING_ENTRY` | partial fill | remaining > 0 | update position + order | `WORKING_ENTRY` |
| `WORKING_ENTRY` | cancel ack and no fill | — | clear working order | `FLAT` |
| `WORKING_ENTRY` | signal invalid | — | cancel entry | `WORKING_ENTRY` |
| `LONG_ACTIVE` | TP setup | — | place exit sell | `WORKING_EXIT` |
| `LONG_ACTIVE` | urgent exit | — | place/replace sell at best bid | `WORKING_EXIT` |
| `SHORT_ACTIVE` | TP setup | — | place exit buy | `WORKING_EXIT` |
| `SHORT_ACTIVE` | urgent exit | — | place/replace buy at best ask | `WORKING_EXIT` |
| `WORKING_EXIT` | exit filled | pos flat | clear position | `FLAT` |
| `WORKING_EXIT` | partial exit | pos not flat | keep chasing exit | `WORKING_EXIT` |
| any | stale / kill switch | — | cancel entries / flatten if needed | `HALTED` |

---

## 4) Order-Level Transition Table

| Current Order State | Event | Action | Next State |
|---|---|---|---|
| `NEW` | submit | send to venue | `SUBMITTING` |
| `SUBMITTING` | ack | store venue id | `WORKING` |
| `SUBMITTING` | reject | log reason | `REJECTED` |
| `WORKING` | partial fill | update remaining | `PARTIAL` |
| `WORKING` | full fill | finalize | `FILLED` |
| `WORKING` | cancel request | send cancel | `CANCEL_PENDING` |
| `PARTIAL` | more fill | update remaining | `PARTIAL` / `FILLED` |
| `PARTIAL` | cancel request | send cancel | `CANCEL_PENDING` |
| `CANCEL_PENDING` | cancel ack | finalize | `CANCELED` |
| `CANCEL_PENDING` | fill before cancel ack | update remaining | `PARTIAL` / `FILLED` |

---

## 5) Priority Rules

เมื่อมีหลายเหตุการณ์พร้อมกัน ให้เรียงความสำคัญดังนี้:

1. `kill switch / stale / invalid book`
2. `hard stop`
3. `urgent exit`
4. `cancel invalid entry`
5. `reprice`
6. `take profit`
7. `new entry`

---

## 6) Entry State Flow

### Passive Entry
1. signal valid
2. place post-only order
3. wait for ack
4. estimate queue position
5. monitor:
   - signal decay
   - queue ETA
   - reprice conditions
   - spoof / toxicity
6. if invalid -> cancel
7. if partial fill -> manage inventory immediately

### Aggressive Entry
1. signal strong
2. place marketable limit
3. expect immediate or near-immediate fill
4. if not filled quickly:
   - cancel/replace if still valid
   - abandon if edge decays

---

## 7) Exit State Flow

### Normal TP Exit
- place passive at best opposite display side:
  - long -> sell at best ask
  - short -> buy at best bid

### Urgent Exit
- long -> sell marketable limit at best bid
- short -> buy marketable limit at best ask
- if quote moves away -> reprice with throttle
- if `T_emergency` exceeded -> escalate

---

## 8) Reprice Logic

### Reprice Allowed If
- order still valid
- time since last reprice > min interval
- chase count < max chase
- not rate-limited

### Reprice Trigger
- fell out of best quote
- better price needed to preserve fill probability
- urgent exit needs to follow opposite best quote

---

## 9) Cancel Logic

### Entry Cancel Triggers
- score below cancel threshold
- regime turns toxic / balanced / stale
- spoof score spikes
- queue ETA too long
- order age too old
- support/resistance structure changed

### Exit Cancel Triggers
- usually avoid cancel without replacement
- only cancel if replacing immediately
- unless emergency flatten path chosen

---

## 10) State Invariants

### `FLAT`
- no position
- no working exit
- at most one working entry

### `WORKING_ENTRY`
- position may be 0 or partial
- if partial fill exists, risk manager must track live exposure

### `LONG_ACTIVE`
- position qty > 0
- no opposite entry orders allowed

### `SHORT_ACTIVE`
- position qty < 0
- no opposite entry orders allowed

### `HALTED`
- no new entries
- entries canceled
- exits still allowed if carrying inventory

---

## 11) Suggested Internal Flags

```python
flags = {
    "entry_reason_codes": [],
    "exit_reason_codes": [],
    "reprice_allowed": True,
    "urgent_mode": False,
    "stale": False,
    "kill_switch": False,
}
```

---

## 12) Example Pseudocode

```python
if state == "FLAT":
    if can_long:
        place_entry_buy()
        state = "WORKING_ENTRY"
    elif can_short:
        place_entry_sell()
        state = "WORKING_ENTRY"

elif state == "WORKING_ENTRY":
    if entry_invalid:
        cancel_entry()
    elif should_reprice:
        replace_entry()
    elif fill_received and position_qty > 0:
        state = "LONG_ACTIVE"
    elif fill_received and position_qty < 0:
        state = "SHORT_ACTIVE"

elif state == "LONG_ACTIVE":
    if hard_stop or urgent_flip:
        place_or_replace_urgent_sell()
        state = "WORKING_EXIT"
    elif tp_ready:
        place_passive_sell()
        state = "WORKING_EXIT"

elif state == "WORKING_EXIT":
    if position_qty == 0:
        state = "FLAT"
    elif should_reprice_exit:
        replace_exit()

if stale or kill_switch:
    cancel_entries()
    if position_qty != 0:
        emergency_flatten()
    state = "HALTED"
```
""",

    "docs/08_rule_tables.md": r"""
# 08 — Rule Tables

เอกสารนี้ให้ rule tables ที่พร้อมเอาไปเขียน logic ต่อ

---

## 1) Global No-Trade Filters

| Rule ID | เงื่อนไข | Action |
|---|---|---|
| NTF-01 | `stale == True` | ห้ามเข้า, cancel entries |
| NTF-02 | `spread_ticks > 2` | ห้ามเข้า |
| NTF-03 | `spoof_risk_side > 0.7` | down-weight book และอาจห้ามเข้า |
| NTF-04 | `regime in {BALANCED, TOXIC, ILLIQUID, STALE}` | ห้ามเข้า |
| NTF-05 | `latency_ms > 0.4 * quote_life_ms` | ห้ามใช้ chase-heavy logic |
| NTF-06 | `kill_switch == True` | ห้ามเข้า |
| NTF-07 | local book invalid / crossed | halt entries |
| NTF-08 | max position reached | ห้ามเพิ่ม position |

---

## 2) Long Setup Rules

### Must-Have Conditions

| Rule ID | เงื่อนไข | Required |
|---|---|---|
| L-01 | `book.imbalance_5 > 0.12` | Yes |
| L-02 | `book.microprice_skew_ticks > 0.08` | Yes |
| L-03 | `flow.ofi_500ms > 0` | Yes |
| L-04 | `flow.avi_500ms > 0.10` | Yes |

### Confirmation Conditions

| Rule ID | เงื่อนไข | Required |
|---|---|---|
| L-05 | `liq.etd_ask_1_3_ms < 0.8 * liq.etd_bid_1_3_ms` | Any 2 |
| L-06 | `liq.hitshare_ask_1 > 0.5` | Any 2 |
| L-07 | `liq.refill_ask_1 < 0.9` | Any 2 |
| L-08 | `liq.absorb_ask` ไม่สูงผิดปกติ | Any 2 |
| L-09 | ไม่มี credible ask wall ภายใน 2 ticks | Any 2 |
| L-10 | ด้านบนเป็น LVN / open path | Any 2 |

### Final Long Setup
- ผ่าน no-trade filters
- ผ่าน must-have ทั้งหมด
- ผ่าน confirmation อย่างน้อย 2 ข้อ
- `score_long > 1.2`

---

## 3) Short Setup Rules

### Must-Have Conditions

| Rule ID | เงื่อนไข | Required |
|---|---|---|
| S-01 | `book.imbalance_5 < -0.12` | Yes |
| S-02 | `book.microprice_skew_ticks < -0.08` | Yes |
| S-03 | `flow.ofi_500ms < 0` | Yes |
| S-04 | `flow.avi_500ms < -0.10` | Yes |

### Confirmation Conditions

| Rule ID | เงื่อนไข | Required |
|---|---|---|
| S-05 | `liq.etd_bid_1_3_ms < 0.8 * liq.etd_ask_1_3_ms` | Any 2 |
| S-06 | `liq.hitshare_bid_1 > 0.5` | Any 2 |
| S-07 | `liq.refill_bid_1 < 0.9` | Any 2 |
| S-08 | `liq.absorb_bid` ไม่สูงผิดปกติ | Any 2 |
| S-09 | ไม่มี credible bid wall ภายใน 2 ticks | Any 2 |
| S-10 | ด้านล่างเป็น LVN / open path | Any 2 |

### Final Short Setup
- ผ่าน no-trade filters
- ผ่าน must-have ทั้งหมด
- ผ่าน confirmation อย่างน้อย 2 ข้อ
- `score_short > 1.2`

---

## 4) Passive vs Aggressive Selector

### Long

| Condition | Execution Mode |
|---|---|
| `fill_prob_bid1_2s > 0.60` และ `fill_eta_bid1_ms < etd_ask_1_3_ms` และ `edge_passive_long >= edge_aggressive_long` | `PASSIVE_LONG` |
| `score_long > 2.0` และ `etd_ask_1_3_ms < fill_eta_bid1_ms` | `AGGRESSIVE_LONG` |
| `score_long > 2.0` และ ask 1-3 กำลังจะหมด | `AGGRESSIVE_LONG` |
| ไม่เข้าเงื่อนไข | `NO_TRADE` |

### Short

| Condition | Execution Mode |
|---|---|
| `fill_prob_ask1_2s > 0.60` และ `fill_eta_ask1_ms < etd_bid_1_3_ms` และ `edge_passive_short >= edge_aggressive_short` | `PASSIVE_SHORT` |
| `score_short > 2.0` และ `etd_bid_1_3_ms < fill_eta_ask1_ms` | `AGGRESSIVE_SHORT` |
| ไม่เข้าเงื่อนไข | `NO_TRADE` |

---

## 5) Entry Cancel Rules

| Rule ID | เงื่อนไข | Action |
|---|---|---|
| C-01 | `score_side < 0.4` | cancel entry |
| C-02 | `regime becomes TOXIC/BALANCED/STALE` | cancel entry |
| C-03 | `queue_eta_ms > max_entry_eta_ms` | cancel entry |
| C-04 | `order_age_ms > max_order_age_ms` | cancel entry |
| C-05 | support/resistance structure invalidated | cancel entry |
| C-06 | spoof spike on our side | cancel entry |
| C-07 | data integrity fail | cancel entry + halt |

---

## 6) Entry Reprice Rules

| Rule ID | เงื่อนไข | Action |
|---|---|---|
| R-01 | fell out of best quote | consider replace |
| R-02 | signal still valid | allow replace |
| R-03 | `time_since_last_reprice > reprice_interval_ms` | allow replace |
| R-04 | `chase_count < max_chase_count` | allow replace |
| R-05 | queue at new level still acceptable | replace |
| R-06 | ask/bid depletion suggests opposite side will run first | switch to aggressive |

### Reprice Guard
ถ้าไม่ผ่านทุกข้อ:
- ห้าม reprice
- ให้คง order เดิมหรือ cancel

---

## 7) Take Profit Rules

### Long TP

| Rule ID | เงื่อนไข | Action |
|---|---|---|
| TP-L1 | ชน credible ask wall | place passive sell at wall - 1 tick |
| TP-L2 | ใกล้ HVN / VAH | place passive sell |
| TP-L3 | score ยังบวกแต่เริ่ม decay | partial TP |
| TP-L4 | favorable move ถึง expected target | passive TP |

### Short TP

| Rule ID | เงื่อนไข | Action |
|---|---|---|
| TP-S1 | ชน credible bid wall | place passive buy at wall + 1 tick |
| TP-S2 | ใกล้ HVN / VAL | place passive buy |
| TP-S3 | score ยังลบแต่เริ่ม decay | partial TP |
| TP-S4 | favorable move ถึง expected target | passive TP |

---

## 8) Soft Stop Rules

### Long Soft Stop

| Rule ID | เงื่อนไข | Action |
|---|---|---|
| SS-L1 | `score_long < -0.8` ต่อเนื่อง > 100ms | urgent exit |
| SS-L2 | `flow.ofi_500ms < 0` หลังเข้า | urgent exit |
| SS-L3 | `flow.avi_500ms < 0` หลังเข้า | urgent exit |
| SS-L4 | bid support ถูกถอนเร็ว | urgent exit |
| SS-L5 | microprice พลิกลงชัดเจน | urgent exit |

### Short Soft Stop
ใช้ฝั่งตรงข้ามแบบสมมาตร

---

## 9) Hard Stop Rules

| Rule ID | เงื่อนไข | Action |
|---|---|---|
| HS-01 | ขาดทุนเกิน 3 ticks | marketable limit flatten |
| HS-02 | เกิน volatility budget | marketable limit flatten |
| HS-03 | feed disconnect / stale severe | emergency flatten |
| HS-04 | daily kill switch | flatten + halt |

---

## 10) Urgent Exit Rules

### Long
- sell marketable limit ที่ `best_bid`
- ถ้า `best_bid` ขยับลง -> cancel/replace ที่ `best_bid` ใหม่
- ถ้า `T_panic` ผ่านไปแล้วยังไม่ออก -> อาจ cross เพิ่ม 1 tick
- ถ้า `T_emergency` ผ่านไป -> emergency flatten

### Short
- buy marketable limit ที่ `best_ask`
- logic สมมาตร

---

## 11) Position Sizing Rules

| Rule ID | เงื่อนไข | Logic |
|---|---|---|
| SZ-01 | base risk budget | `risk_budget / hard_stop_ticks` |
| SZ-02 | top-of-book cap | ไม่เกิน 5–10% ของ `min(q_bid1, q_ask1)` |
| SZ-03 | traded volume cap | ไม่เกิน 10–15% ของ expected traded volume ใน hold horizon |
| SZ-04 | toxic regime | ลด size หรือไม่เข้า |
| SZ-05 | reversal setup | size น้อยกว่า continuation |

---

## 12) Conflict Resolution Rules

เมื่อสัญญาณขัดกัน ให้ใช้ priority นี้:

1. data integrity / stale
2. hard stop
3. urgent exit
4. executed flow
5. best-level depletion / refill
6. top-book imbalance
7. deep-book context
8. displayed wall size

สรุป:
> เชื่อของที่โดนกินจริง มากกว่าของที่ตั้งโชว์

---

## 13) Starter Thresholds

| Parameter | Default |
|---|---:|
| `passive_entry_score` | 1.2 |
| `aggressive_entry_score` | 2.0 |
| `cancel_score` | 0.4 |
| `urgent_exit_score` | -0.8 |
| `max_spread_ticks` | 2 |
| `min_signal_persistence_ms` | 150 |
| `reprice_interval_ms` | 75 |
| `max_chase_count` | 4 |
| `max_order_age_ms` | 1200 |
| `hard_stop_ticks` | 3 |
| `min_fill_prob_passive` | 0.60 |

---

## 14) Recommended Reason Codes

### Entry
- `BOOK_PRESSURE`
- `REAL_FLOW`
- `ASK_DEPLETING`
- `BID_DEPLETING`
- `LOW_REFILL`
- `OPEN_PATH`
- `PASSIVE_EDGE_BETTER`
- `AGGRESSIVE_EDGE_BETTER`

### Cancel
- `SCORE_DECAY`
- `QUEUE_TOO_LONG`
- `SPOOF_SPIKE`
- `REGIME_FLIP`
- `DATA_STALE`

### Exit
- `TP_WALL`
- `TP_HVN`
- `SOFT_STOP`
- `HARD_STOP`
- `URGENT_EXIT`
- `TIME_STOP`
""",
}


def write_docs() -> None:
    for rel_path, content in docs.items():
        path = ROOT / rel_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(dedent(content).strip() + "\n", encoding="utf-8")


def build_zip() -> Path:
    zip_path = Path(f"{ROOT.name}.zip")
    if zip_path.exists():
        zip_path.unlink()

    with ZipFile(zip_path, "w", ZIP_DEFLATED) as zf:
        for file_path in sorted(ROOT.rglob("*")):
            if file_path.is_file():
                zf.write(file_path, file_path.as_posix())
    return zip_path


def main() -> None:
    write_docs()
    zip_path = build_zip()

    print(f"Generated folder: {ROOT.resolve()}")
    print(f"Generated zip   : {zip_path.resolve()}")
    print("\nFiles:")
    for file_path in sorted(ROOT.rglob("*")):
        if file_path.is_file():
            print(f" - {file_path.as_posix()}")


if __name__ == "__main__":
    main()
```

## วิธีรัน

```bash
python build_orderbook_docs_zip.py
```

จะได้:

```text
orderbook_bot_spec/
orderbook_bot_spec.zip
```

<details>
<summary>สิ่งที่เอกสารชุดนี้ครอบคลุม</summary>

- Requirement
- Design
- Task breakdown
- Python class structure
- Feature / rolling window schema
- Metric function signatures + formulas
- Order state machine
- Rule tables สำหรับ Long / Short / Cancel / Reprice / Exit

</details>

<details>
<summary>ถ้าคุณต้องการให้ผมต่อให้เลยในรอบถัดไป</summary>

ผมทำต่อให้ได้เป็นชุดโค้ดจริง เช่น:

- `src/` skeleton โครงสร้างโปรเจกต์ Python
- `config.yaml`
- `metrics.py`
- `feature_engine.py`
- `strategy_engine.py`
- `order_state_machine.py`
- `rule_engine.py`
- `tests/` เบื้องต้น

ถ้าต้องการ ผมแนะนำให้สั่งต่อว่า:

> ช่วยทำ package `src/` พร้อมไฟล์ `.py` skeleton ตามเอกสารนี้ และเพิ่ม `config.yaml` กับ `tests/` ให้ด้วย

</details>

ถ้าคุณต้องการ ผมสามารถตอบถัดไปเป็น **เวอร์ชันเต็มที่สร้างทั้ง `docs/` + `src/` + `config/` + `zip script` ในชุดเดียว** ให้เลยครับ