"""
Trace where a shutting-down exchange's clients went, using the Arkham API.
Worked example: BitMEX (wind-down announced 2026-07-23, closed 2026-09-23).

Source: verbatim from the blog post
https://www.scalolabs.com/blog/web3-analytics/where-did-bitmex-clients-go-tracing-an-exchange-wind-down-with-the-arkham-api
(the "full script, top to bottom" block).

Changes vs the post (nothing else is altered):
  1. API_KEY is read from the ARKHAM_API_KEY environment variable
     (falls back to the post's "YOUR_API_KEY" placeholder).
  2. The "\n" at the start of four print(f"...") headers was restored; the blog
     page rendering had collapsed them into literal line breaks.

Requires: pip install requests
"""

import json
import os
import time
from collections import defaultdict
from pathlib import Path
import requests

API_KEY = os.environ.get("ARKHAM_API_KEY", "YOUR_API_KEY")
HEADERS = {"API-Key": API_KEY}
BASE = "https://api.arkm.com"
EXCHANGE = "bitmex"
START = "2026-07-23"          # shutdown announced
LIMIT = 100                   # sample: top 100 rows per call

PHASES = {
    "voluntary":   ("2026-07-23", "2026-08-26"),
    "reduce_only": ("2026-08-26", "2026-09-23"),
    "after_close": ("2026-09-23", None),
}
NAMED_TYPES = ("fund", "otc", "custodian")
TOP_FIRMS = 2                 # each second hop is another full call
TOP_WALLETS = 1

CACHE = Path("arkham_cache")
CACHE.mkdir(exist_ok=True)

def counterparties(kind, target, flow, gte, lte=None):
    cache_file = CACHE / f"{kind}_{target}_{flow}_{gte}_{lte}_{LIMIT}.json"
    if cache_file.exists():
        return json.loads(cache_file.read_text())

    params = {"flow": flow, "limit": LIMIT, "timeGte": gte}
    if lte:
        params["timeLte"] = lte
    for attempt in range(5):
        resp = requests.get(f"{BASE}/counterparties/{kind}/{target}",
                            params=params, headers=HEADERS)
        if resp.status_code == 429:
            time.sleep(2 ** attempt)
            continue
        resp.raise_for_status()
        data = resp.json()
        cache_file.write_text(json.dumps(data))
        time.sleep(1.1)       # heavy endpoint, 1 request per second
        return data
    raise RuntimeError(f"rate limited on {target}")

def destination(row):
    addr = row["address"]
    entity = addr.get("arkhamEntity") or {}
    dep = addr.get("depositServiceID")
    if entity.get("id") == EXCHANGE or dep == EXCHANGE:
        return None, "internal"
    if dep:
        return dep, "venue"
    if entity.get("type") == "cex":
        return entity["id"], "exchange_direct"
    if entity:
        return entity["id"], entity.get("type")
    return addr.get("address"), "unlabeled"

# Step 1: where BitMEX money went, phase by phase
venue_usd = defaultdict(lambda: defaultdict(float))
exchange_direct = defaultdict(float)
firms = defaultdict(float)
unlabeled = defaultdict(float)
types_seen = set()

for phase, (gte, lte) in PHASES.items():
    data = counterparties("entity", EXCHANGE, "out", gte, lte)
    for chain, rows in data.items():
        for row in rows:
            dest, kind = destination(row)
            types_seen.add(kind)
            usd = row.get("usd") or 0
            if kind == "venue":
                venue_usd[dest][phase] += usd
            elif kind == "exchange_direct":
                exchange_direct[dest] += usd
            elif kind in NAMED_TYPES:
                firms[dest] += usd
            elif kind == "unlabeled":
                unlabeled[dest] += usd

print(f"Destination types seen: {sorted(t for t in types_seen if t)}")
print(f"{len(venue_usd)} venues, {len(firms)} named firms, {len(unlabeled)} unlabeled wallets")

# Step 2: second hop for the top named firms and the biggest unlabeled wallet
def next_venues(kind, target):
    data = counterparties(kind, target, "out", START)
    found = defaultdict(float)
    for chain, rows in data.items():
        for row in rows:
            dest, k = destination(row)
            if k == "venue":
                found[dest] += row.get("usd") or 0
    return found

top_firms = sorted(firms.items(), key=lambda x: x[1], reverse=True)[:TOP_FIRMS]
top_wallets = sorted(unlabeled.items(), key=lambda x: x[1], reverse=True)[:TOP_WALLETS]

second_hop = {}
for firm_id, usd in top_firms:
    try:
        second_hop[firm_id] = (usd, next_venues("entity", firm_id))
    except requests.HTTPError as e:
        print(f"  skipped {firm_id}: {e}")
for wallet, usd in top_wallets:
    try:
        second_hop[wallet] = (usd, next_venues("address", wallet))
    except requests.HTTPError as e:
        print(f"  skipped {wallet[:10]}: {e}")

# Step 3: venues ranked by client money received, split by phase
print(f"\n{'Venue':24} {'Voluntary':>14} {'Reduce-only':>14} {'After close':>14} {'Total':>15}")
print("-" * 85)
ranked = sorted(venue_usd.items(), key=lambda x: sum(x[1].values()), reverse=True)
for venue, phases in ranked[:20]:
    v, r, a = phases["voluntary"], phases["reduce_only"], phases["after_close"]
    print(f"{venue[:24]:24} {v:>14,.0f} {r:>14,.0f} {a:>14,.0f} {v + r + a:>15,.0f}")

# Step 4: direct exchange-to-exchange moves, likely BitMEX treasury, not clients
print(f"\n{'Exchange (direct)':24} {'USD':>15}")
print("-" * 40)
for ex, usd in sorted(exchange_direct.items(), key=lambda x: x[1], reverse=True):
    print(f"{ex[:24]:24} {usd:>15,.0f}")

# Step 5: where the named firms and whales went next
print(f"\n{'Firm / wallet':30} {'Left BitMEX':>14}  Next venues")
print("-" * 85)
for who, (usd, venues) in second_hop.items():
    top = sorted(venues.items(), key=lambda x: x[1], reverse=True)[:3]
    names = ", ".join(v for v, _ in top) or "not on a venue yet"
    print(f"{who[:30]:30} {usd:>14,.0f}  {names}")
