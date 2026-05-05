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