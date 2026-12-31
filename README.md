# Polymarket & Kalshi Prediction Market Odds & Arbitrage API

<p align="left"><img src="https://chengmun58.github.io/pulselab-studio-portfolio/icons/prediction-arb.png" alt="Polymarket & Kalshi Prediction Market Odds & Arbitrage API" width="72" height="72" style="border-radius:14px;" /></p>

Scan **live prediction market odds, implied probabilities, bid-ask spreads, 24h volume, liquidity/open interest, and cross-platform discrepancies** across **Polymarket** and **Kalshi** in a single fast API call — with **zero proxy costs, zero API keys, and zero start fee**.

## Why Use This Actor?
- **Unified Multi-Platform Schema:** Combines Polymarket Gamma API and Kalshi Trade API v2 (supporting Kalshi's fixed-point `*_dollars` and `*_fp` schemas) into one clean JSON/CSV dataset.
- **Cross-Platform Odds Matching:** Automatically matches related Polymarket and Kalshi events and computes `crossPlatformEdgePct` so trading bots and AI agents can spot odds divergences immediately.
- **Liquidity & Spread Filters:** Filter by `minVolume24hUsd`, `maxSpreadPct`, or `searchQuery` (`"Bitcoin"`, `"Fed"`, `"AI"`, `"Election"`) to eliminate noisy illiquid markets.
- **AI Agent, MCP & n8n Ready:** Ships with formal `input_schema.json`, `output_schema.json`, and `dataset_schema.json` and runs in ~3 seconds on 512 MB RAM.

## Sample Output
```json
{
  "platform": "polymarket",
  "marketId": "540123",
  "title": "Will Bitcoin hit $120,000 before July?",
  "category": "Crypto",
  "yesProbPct": 41.5,
  "noProbPct": 58.5,
  "yesBidPct": 41.0,
  "yesAskPct": 42.0,
  "spreadPct": 1.0,
  "volume24hUsd": 1482910.45,
  "totalVolumeUsd": 12450100.0,
  "liquidityOrOiUsd": 385400.2,
  "closeDate": "2026-07-01T00:00:00Z",
  "url": "https://polymarket.com/event/bitcoin-120k-july"
}
```

## Pricing & Cost Transparency
- **Zero Start Fee (Pay-Per-Result):** `$0.00` start fee + `$0.002` per verified prediction market returned (`$2` per 1,000 markets). Built-in `$2` default max-charge safety cap and zero proxy costs. If 0 markets match your query, you pay `$0`.
