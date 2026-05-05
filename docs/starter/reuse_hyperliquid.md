Reuse able code from other project: /root/MarketMaker_Spread

ไฟล์ที่ควรใช้
  นี่คือแกน reusable ถ้าต้องการแค่เชื่อมต่อ Hyperliquid, รับ market data, รับ private stream, ส่ง/ยกเลิก order, normalize rules โดยไม่เอา MM logic ไปด้วย

  - MarketMaker_Spread/src/adapters/exchange/hyperliquid/rest_client.py
      - REST /info และ account/query ต่าง ๆ
  - MarketMaker_Spread/src/adapters/exchange/hyperliquid/websocket_client.py
      - public WS, market data subscriptions
  - MarketMaker_Spread/src/adapters/exchange/hyperliquid/private_websocket.py
      - private WS, user/order/fill stream
  - MarketMaker_Spread/src/adapters/exchange/hyperliquid/market_data.py
      - parsing/normalization ของ market-data payload
  - MarketMaker_Spread/src/adapters/exchange/hyperliquid/gateway.py
      - market-data gateway orchestration
  - MarketMaker_Spread/src/adapters/exchange/hyperliquid/execution_gateway.py
      - order submit/cancel/open-orders/fills/truth handling
  - MarketMaker_Spread/src/adapters/exchange/hyperliquid/sdk_gateway.py
      - SDK-backed execution path
  - MarketMaker_Spread/src/adapters/exchange/hyperliquid/signer.py
      - signing / auth
  - MarketMaker_Spread/src/adapters/exchange/hyperliquid/rules.py
      - exchange rules / symbol constraints / min qty / normalization

  ตัว support ที่มักต้องเอาไปด้วย:

  - MarketMaker_Spread/src/domain/events/base.py
  - MarketMaker_Spread/src/domain/events/market.py
  - MarketMaker_Spread/src/domain/events/order.py
  - MarketMaker_Spread/src/execution/order_tracker.py
  - MarketMaker_Spread/src/execution/symbol_rules.py
  - MarketMaker_Spread/src/utils/time.py

  ไฟล์ที่ไม่ควรเอาไป
  ถ้าจุดประสงค์คือ reuse Hyperliquid integration โดยไม่ปน MM

  - MarketMaker_Spread/src/apps/hyperliquid_market_maker.py
  - ทุกอย่างใน src/strategy
  - ทุกอย่างใน src/analytics
  - BFF / replay / runtime monitor / supervisor
  - shadow / canary / pacing / inventory / markout / close-ladder / protection policy
  - quote manager ถ้าไม่ต้องการ market-making flow โดยตรง:
      - MarketMaker_Spread/src/execution/quote_manager.py

  สรุปสั้น
  ถ้าจะ reuse ไปโปรเจคอื่น ให้คิดว่าเอาแค่:

  - transport
  - auth/signing
  - market data parsing
  - execution/order primitives
  - symbol rules
  - minimal events

  และอย่าเอา:

  - quoting policy
  - pacing
  - MM state machine
  - shutdown governance
  - analytics/economics layer