import asyncio
import json
import re
from datetime import datetime, timezone
from typing import Any

import httpx
from apify import Actor

HEADERS = {
    "User-Agent": "PulseLabStudio/1.0 (+https://chengmun58.github.io/pulselab-studio-portfolio/)",
    "Accept": "application/json",
}

STOPWORDS = {
    "will", "the", "a", "an", "in", "on", "of", "to", "by", "for", "at", "be",
    "is", "are", "was", "were", "before", "after", "above", "below", "over",
    "under", "than", "more", "less", "or", "and", "end", "this", "next", "what",
    "who", "when", "does", "do", "has", "have", "yes", "no", "market", "price",
}


def _to_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _tokens(title: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", (title or "").lower())
    return {w for w in words if len(w) > 1 and w not in STOPWORDS}


async def fetch_polymarket(client: httpx.AsyncClient, limit: int = 120) -> list[dict[str, Any]]:
    url = (
        "https://gamma-api.polymarket.com/markets"
        f"?active=true&closed=false&order=volume24hr&ascending=false&limit={min(limit, 200)}"
    )
    rows: list[dict[str, Any]] = []
    try:
        r = await client.get(url, headers=HEADERS, timeout=20.0)
        r.raise_for_status()
        data = r.json()
        if not isinstance(data, list):
            return []
        for m in data:
            question = (m.get("question") or "").strip()
            if not question:
                continue
            raw_prices = m.get("outcomePrices")
            if isinstance(raw_prices, str):
                try:
                    raw_prices = json.loads(raw_prices)
                except Exception:
                    raw_prices = []
            yes_p = _to_float(raw_prices[0]) if isinstance(raw_prices, list) and len(raw_prices) >= 1 else None
            no_p = _to_float(raw_prices[1]) if isinstance(raw_prices, list) and len(raw_prices) >= 2 else None
            if yes_p is None:
                continue
            yes_pct = round(yes_p * 100.0, 2)
            no_pct = round((no_p * 100.0) if no_p is not None else max(0.0, 100.0 - yes_pct), 2)

            best_bid = _to_float(m.get("bestBid"))
            best_ask = _to_float(m.get("bestAsk"))
            yes_bid_pct = round(best_bid * 100.0, 2) if best_bid is not None else None
            yes_ask_pct = round(best_ask * 100.0, 2) if best_ask is not None else None
            spread_pct = (
                round(max(0.0, yes_ask_pct - yes_bid_pct), 2)
                if (yes_bid_pct is not None and yes_ask_pct is not None)
                else None
            )

            vol_24h = _to_float(m.get("volume24hr")) or 0.0
            vol_total = _to_float(m.get("volumeNum") or m.get("volume")) or 0.0
            liq = _to_float(m.get("liquidityNum") or m.get("liquidity")) or 0.0

            slug = m.get("slug") or ""
            events = m.get("events") or []
            ev_slug = events[0].get("slug") if (isinstance(events, list) and events and isinstance(events[0], dict)) else ""
            cat = (
                (events[0].get("category") if (isinstance(events, list) and events and isinstance(events[0], dict)) else None)
                or m.get("category")
                or "General"
            )
            market_url = f"https://polymarket.com/event/{ev_slug}" if ev_slug else (f"https://polymarket.com/market/{slug}" if slug else "https://polymarket.com")

            rows.append({
                "platform": "polymarket",
                "marketId": str(m.get("id") or m.get("conditionId") or slug),
                "title": question,
                "category": str(cat),
                "yesProbPct": yes_pct,
                "noProbPct": no_pct,
                "yesBidPct": yes_bid_pct,
                "yesAskPct": yes_ask_pct,
                "spreadPct": spread_pct,
                "volume24hUsd": round(vol_24h, 2),
                "totalVolumeUsd": round(vol_total, 2),
                "liquidityOrOiUsd": round(liq, 2),
                "closeDate": str(m.get("endDate") or m.get("endDateIso") or ""),
                "url": market_url,
            })
    except Exception as exc:
        Actor.log.warning(f"Polymarket fetch warning: {exc}")
    return rows


async def fetch_kalshi(client: httpx.AsyncClient, max_pages: int = 3) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    cursor: str | None = None
    for _ in range(max_pages):
        url = "https://api.elections.kalshi.com/trade-api/v2/events?status=open&with_nested_markets=true&limit=60"
        if cursor:
            url += f"&cursor={cursor}"
        try:
            r = await client.get(url, headers=HEADERS, timeout=20.0)
            r.raise_for_status()
            payload = r.json()
        except Exception as exc:
            Actor.log.warning(f"Kalshi fetch warning: {exc}")
            break

        events = payload.get("events") or []
        for ev in events:
            ev_title = (ev.get("title") or "").strip()
            ev_cat = (ev.get("category") or "General").strip()
            ev_ticker = (ev.get("event_ticker") or "").strip()
            series_ticker = (ev.get("series_ticker") or ev_ticker).strip().lower()
            for m in ev.get("markets") or []:
                status = (m.get("status") or "").lower()
                if status not in ("active", "open", ""):
                    continue
                ticker = (m.get("ticker") or "").strip()
                m_title = (m.get("title") or "").strip()
                sub = (m.get("yes_sub_title") or "").strip()
                full_title = m_title or ev_title
                if sub and sub.lower() not in full_title.lower() and len(sub) < 60:
                    full_title = f"{full_title} ({sub})"
                if not full_title:
                    continue

                # Support both 2026 *_dollars/*_fp fields and legacy cent fields
                yes_bid = _to_float(m.get("yes_bid_dollars"))
                yes_ask = _to_float(m.get("yes_ask_dollars"))
                last_p = _to_float(m.get("last_price_dollars"))
                if yes_bid is None and m.get("yes_bid") is not None:
                    yes_bid = _to_float(m.get("yes_bid")) / 100.0
                if yes_ask is None and m.get("yes_ask") is not None:
                    yes_ask = _to_float(m.get("yes_ask")) / 100.0
                if last_p is None and m.get("last_price") is not None:
                    last_p = _to_float(m.get("last_price")) / 100.0

                mid: float | None = None
                if yes_bid is not None and yes_ask is not None and yes_ask > 0:
                    mid = (yes_bid + yes_ask) / 2.0
                elif last_p is not None and last_p > 0:
                    mid = last_p
                elif yes_ask is not None and yes_ask > 0:
                    mid = yes_ask
                elif yes_bid is not None and yes_bid > 0:
                    mid = yes_bid
                if mid is None or mid <= 0 or mid >= 1:
                    continue

                yes_pct = round(mid * 100.0, 2)
                no_pct = round(max(0.0, 100.0 - yes_pct), 2)
                yes_bid_pct = round(yes_bid * 100.0, 2) if yes_bid is not None else None
                yes_ask_pct = round(yes_ask * 100.0, 2) if yes_ask is not None else None
                spread_pct = (
                    round(max(0.0, yes_ask_pct - yes_bid_pct), 2)
                    if (yes_bid_pct is not None and yes_ask_pct is not None)
                    else None
                )

                vol_24h = _to_float(m.get("volume_24h_fp"))
                if vol_24h is None:
                    vol_24h = _to_float(m.get("volume_24h")) or 0.0
                vol_total = _to_float(m.get("volume_fp"))
                if vol_total is None:
                    vol_total = _to_float(m.get("volume")) or 0.0
                oi = _to_float(m.get("open_interest_fp"))
                if oi is None:
                    oi = _to_float(m.get("open_interest")) or 0.0

                market_url = f"https://kalshi.com/markets/{series_ticker}" if series_ticker else "https://kalshi.com/markets"
                rows.append({
                    "platform": "kalshi",
                    "marketId": ticker or ev_ticker,
                    "title": full_title,
                    "category": ev_cat,
                    "yesProbPct": yes_pct,
                    "noProbPct": no_pct,
                    "yesBidPct": yes_bid_pct,
                    "yesAskPct": yes_ask_pct,
                    "spreadPct": spread_pct,
                    "volume24hUsd": round(vol_24h, 2),
                    "totalVolumeUsd": round(vol_total, 2),
                    "liquidityOrOiUsd": round(oi, 2),
                    "closeDate": str(m.get("close_time") or m.get("expected_expiration_time") or ""),
                    "url": market_url,
                })

        cursor = payload.get("cursor")
        if not cursor or not events:
            break
    return rows


def annotate_cross_platform_matches(rows: list[dict[str, Any]]) -> int:
    pm_rows = [r for r in rows if r["platform"] == "polymarket"]
    ks_rows = [r for r in rows if r["platform"] == "kalshi"]
    if not pm_rows or not ks_rows:
        return 0

    pm_toks = [_tokens(r["title"]) for r in pm_rows]
    ks_toks = [_tokens(r["title"]) for r in ks_rows]
    matches = 0

    for i, pr in enumerate(pm_rows):
        pt = pm_toks[i]
        if len(pt) < 3:
            continue
        best_j = -1
        best_score = 0.0
        for j, kt in enumerate(ks_toks):
            if len(kt) < 3:
                continue
            inter = pt & kt
            if len(inter) < 3:
                continue
            sim = len(inter) / float(len(pt | kt))
            if sim > best_score:
                best_score = sim
                best_j = j
        if best_j >= 0 and best_score >= 0.45:
            kr = ks_rows[best_j]
            edge = round(abs(pr["yesProbPct"] - kr["yesProbPct"]), 2)
            pr["matchedCounterpartPlatform"] = "kalshi"
            pr["matchedCounterpartTitle"] = kr["title"]
            pr["matchedCounterpartYesPct"] = kr["yesProbPct"]
            pr["crossPlatformEdgePct"] = edge
            pr["matchedCounterpartUrl"] = kr["url"]
            if "crossPlatformEdgePct" not in kr or edge > (kr.get("crossPlatformEdgePct") or 0):
                kr["matchedCounterpartPlatform"] = "polymarket"
                kr["matchedCounterpartTitle"] = pr["title"]
                kr["matchedCounterpartYesPct"] = pr["yesProbPct"]
                kr["crossPlatformEdgePct"] = edge
                kr["matchedCounterpartUrl"] = pr["url"]
            matches += 1
    return matches


async def main() -> None:
    async with Actor:
        inp = await Actor.get_input() or {}
        platforms = [str(p).lower().strip() for p in (inp.get("platforms") or ["polymarket", "kalshi"])]
        search_query = str(inp.get("searchQuery") or "").strip().lower()
        min_vol_24h = float(inp.get("minVolume24hUsd") or 0)
        max_spread = float(inp.get("maxSpreadPct") or 0)
        sort_by = str(inp.get("sortBy") or "volume24h")
        find_matches = bool(inp.get("findCrossPlatformMatches", True))
        max_results = max(1, min(int(inp.get("maxResults") or 40), 500))

        fetched_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        tasks = []
        async with httpx.AsyncClient(follow_redirects=True) as client:
            if "polymarket" in platforms:
                tasks.append(fetch_polymarket(client, limit=max(120, max_results * 2)))
            if "kalshi" in platforms:
                tasks.append(fetch_kalshi(client, max_pages=3))
            results_nested = await asyncio.gather(*tasks)

        all_rows: list[dict[str, Any]] = []
        for batch in results_nested:
            all_rows.extend(batch)

        # Deduplicate by (platform, marketId)
        seen: set[tuple[str, str]] = set()
        deduped: list[dict[str, Any]] = []
        for r in all_rows:
            key = (r["platform"], r["marketId"])
            if key in seen:
                continue
            seen.add(key)
            deduped.append(r)

        if find_matches:
            match_count = annotate_cross_platform_matches(deduped)
        else:
            match_count = 0

        # Apply filters
        filtered: list[dict[str, Any]] = []
        for r in deduped:
            if search_query:
                hay = f"{r['title']} {r['category']} {r['marketId']}".lower()
                if search_query not in hay:
                    continue
            if r["volume24hUsd"] < min_vol_24h:
                continue
            if max_spread > 0 and r.get("spreadPct") is not None and r["spreadPct"] > max_spread:
                continue
            r["fetchedAt"] = fetched_at
            filtered.append(r)

        # Sort
        if sort_by == "liquidity":
            filtered.sort(key=lambda x: x.get("liquidityOrOiUsd", 0.0), reverse=True)
        elif sort_by == "spread":
            filtered.sort(key=lambda x: x.get("spreadPct") if x.get("spreadPct") is not None else 999.0)
        elif sort_by == "closingSoon":
            filtered.sort(key=lambda x: x.get("closeDate") or "9999-12-31")
        else:
            filtered.sort(key=lambda x: x.get("volume24hUsd", 0.0), reverse=True)

        # If both platforms requested & no search query, ensure balanced visibility if one dominates volume
        final_rows = filtered[:max_results]
        if final_rows:
            await Actor.push_data(final_rows)

        summary = {
            "fetchedAt": fetched_at,
            "platformsScanned": platforms,
            "totalRawMarkets": len(deduped),
            "returnedMarkets": len(final_rows),
            "crossPlatformMatches": match_count,
            "topMarket": final_rows[0]["title"] if final_rows else None,
        }
        await Actor.set_value("OUTPUT", summary)
        Actor.log.info(f"Pushed {len(final_rows)} prediction markets (raw={len(deduped)}, matches={match_count})")
