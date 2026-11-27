# Arkham API Exchange Wind-Down Tracer: Where Did a CEX's Clients Go? (BitMEX Case Study)

> **Full write-up:** [Where Did BitMEX's Clients Go? Tracing an Exchange Wind-Down With the Arkham API](https://www.scalolabs.com/blog/web3-analytics/where-did-bitmex-clients-go-tracing-an-exchange-wind-down-with-the-arkham-api)

## What this does

When an exchange shuts down, every client withdraws somewhere and those withdrawals are public. [Arkham](https://www.arkm.com/) labels many of the wallets on the other end, so you can see which venues picked up the book and which named firms left early versus waited.

The script uses BitMEX as the worked example (wind-down announced 2026-07-23; reduce-only from 2026-08-26; closed 2026-09-23) and splits outflows into three phases: **voluntary** leavers, **reduce-only**, and **after close**.

1. Pulls the top 100 outflow destinations per phase from `/counterparties/entity/bitmex`.
2. Classifies each destination (`destination()`): internal shuffling (dropped), client **venue** deposit addresses (best signal), direct **CEX-to-CEX** moves (likely treasury, kept separate), named `fund`/`otc`/`custodian` firms, or unlabeled self-custody.
3. Takes a **second hop** for the top named firms and the biggest unlabeled wallet to see their next venues.
4. Prints venues ranked by client money received per phase, direct exchange moves, and where named firms and whales went next.
5. Caches every API response in `arkham_cache/` so re-runs cost nothing, and sleeps 1.1s between calls (the endpoint is limited to one request per second).

## Business use case for marketers

If you compete with a venue, or run a product that could capture migrating users, this shows who won a shrinking venue's book and whether they won it on product (voluntary window) or on inertia (reduce-only window). The same script works on any venue that is shrinking: swap the entity id and the dates.

## Caveats from the post

- `arkhamEntity` is a confirmed attribution; `predictedEntity` is a guess. The script ignores predictions.
- Not everything leaves on-chain: OTC desks and off-exchange settlement rails, and fiat withdrawals, never show up.
- Money moved is not volume traded. This shows where balances landed, the leading indicator.

## Setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export ARKHAM_API_KEY=your_arkham_api_key_here
python trace_winddown.py
```

Change `EXCHANGE`, `START`, `PHASES`, `LIMIT`, `TOP_FIRMS`, `TOP_WALLETS` at the top of [`trace_winddown.py`](trace_winddown.py). Every labeled row also counts against a separate Arkham Intel label lookup quota, so keep `LIMIT` modest.

## Required keys

| Variable | Required | Purpose |
|---|---|---|
| `ARKHAM_API_KEY` | Yes | Arkham API access (`API-Key` header). Never commit a real key. |

The script is the stitched, runnable version from the post. Field names follow the Arkham API responses as shown there; check Arkham's API docs if a field changes.

## Files

| File | Source |
|---|---|
| `trace_winddown.py` | Verbatim from the post's full script. Changes: key read from `ARKHAM_API_KEY`; four collapsed `\n` print headers restored. |
| `requirements.txt` | `requests` |
| `.env.example` | Placeholder for the API key |

## Author

Built by [Adil Khan](https://www.scalolabs.com) at [Scalo Labs](https://www.scalolabs.com) · [LinkedIn](https://www.linkedin.com/in/madilkhan) · [All write-ups](https://www.scalolabs.com/blog)

Questions or improvements? Open an issue.

## License

MIT. See [LICENSE](LICENSE).
