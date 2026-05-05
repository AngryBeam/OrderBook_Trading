You are extracting a reusable Hyperliquid integration layer from this repository.

  Repository root:
  - /root/MarketMaker_Spread

  Goal:
  - keep only reusable Hyperliquid connection / transport / execution code
  - exclude all MarketMaker strategy logic, pacing, inventory management, analytics, BFF, replay, and runtime supervision

  I want a clean reusable “Hyperliquid core” that supports:
  1. REST market/account queries
  2. public websocket market data
  3. private websocket user/order/fill stream
  4. order signing / submit / cancel
  5. symbol-rule / price / size normalization
  6. minimal event/data models needed by the above

  Prefer these files:
  - /root/MarketMaker_Spread/src/adapters/exchange/hyperliquid/rest_client.py
  - /root/MarketMaker_Spread/src/adapters/exchange/hyperliquid/websocket_client.py
  - /root/MarketMaker_Spread/src/adapters/exchange/hyperliquid/private_websocket.py
  - /root/MarketMaker_Spread/src/adapters/exchange/hyperliquid/market_data.py
  - /root/MarketMaker_Spread/src/adapters/exchange/hyperliquid/gateway.py
  - /root/MarketMaker_Spread/src/adapters/exchange/hyperliquid/execution_gateway.py
  - /root/MarketMaker_Spread/src/adapters/exchange/hyperliquid/sdk_gateway.py
  - /root/MarketMaker_Spread/src/adapters/exchange/hyperliquid/signer.py
  - /root/MarketMaker_Spread/src/adapters/exchange/hyperliquid/rules.py
  - /root/MarketMaker_Spread/src/domain/events/base.py
  - /root/MarketMaker_Spread/src/domain/events/market.py
  - /root/MarketMaker_Spread/src/domain/events/order.py
  - /root/MarketMaker_Spread/src/execution/order_tracker.py
  - /root/MarketMaker_Spread/src/execution/symbol_rules.py
  - /root/MarketMaker_Spread/src/utils/time.py

  Do NOT pull in:
  - /root/MarketMaker_Spread/src/apps/hyperliquid_market_maker.py
  - anything under /root/MarketMaker_Spread/src/strategy
  - anything under /root/MarketMaker_Spread/src/analytics
  - BFF/replay/runtime supervisor files
  - any market-making quote logic
  - pacing / inventory skew / markout / protection / shutdown strategy code

  Instructions:
  - identify the smallest reusable Hyperliquid core
  - map dependencies between the preferred files
  - explicitly list any dependencies that are still MM-specific and should be replaced with thinner interfaces
  - keep connector/execution code only
  - do not mix reusable exchange integration with market-making behavior
  - propose a clean package structure for extraction
  - list which classes/functions should be copied as-is, which should be wrapped, and which should be rewritten

  Output format:
  1. Reusable files to keep
  2. Files to exclude
  3. Dependency cleanup needed
  4. Proposed extracted package structure
  5. Minimal bootstrap example for using the extracted Hyperliquid core