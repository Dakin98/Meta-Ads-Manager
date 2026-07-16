# Meta Ads Campaign Automation

Automates Meta (Facebook/Instagram) Ads campaign creation across a
message → creative → audience testing funnel, driven through the
[`meta-ads-mcp`](https://github.com/pipeboard-co/meta-ads-mcp) MCP server.

## The 4 phases

| # | Phase | Objective | What's fixed | What's tested | Winner rule |
|---|-------|-----------|---------------|----------------|-------------|
| 1 | Message Testing | Traffic | 1 proven creative (image) + body copy | Headlines, in batches of 5 per ad set | Highest CTR once every ad in a batch hits 2,000 impressions |
| 2 | Creative Testing | Sales | Winning headline/message from phase 1 | Images/creatives | Same batch + CTR rule |
| 3 | Audience Testing | Sales | Winning creative+message from phase 2 | Audiences/targeting | Same CTR rule, compared as one batch |
| 4 | Scaling | Sales | Winning combo from phase 3 | — | **Not implemented yet** — budget/CBO ramp rules TBD |

Each phase's `create` command builds the campaign/ad sets/ads via MCP (all
created `PAUSED` so you can review before flipping them live) and records
everything locally. Each phase's `evaluate` command re-pulls insights,
pauses losing variants once they have enough data, and — once every batch
in the phase is resolved — flags the single best-performing ad as that
phase's winner. The next phase's `create` command reads that winner
straight out of local state, so you never have to copy-paste IDs by hand.

## Setup

```bash
pip install -e .
cp .env.example .env
# fill in PIPEBOARD_TOKEN, META_AD_ACCOUNT_ID, META_PAGE_ID, META_PIXEL_ID
```

Get a Pipeboard token at https://pipeboard.co/api-tokens (this is what
authenticates you against the hosted `meta-ads-mcp` server — no local MCP
process to run).

State (which campaigns/ad sets/ads belong to which phase, their metrics,
and winners) is kept in a local SQLite file (`META_ADS_DB_PATH`, default
`meta_ads_automation.sqlite3`). Back it up / commit it somewhere durable if
you care about resuming a test later — it's the only record of phase→phase
lineage.

## Usage

### 1. Upload your proven creative

```bash
meta-ads upload-image --path ./creative.jpg --name "hero-creative-v1"
# -> prints {"hash": "...", ...} - use that hash below
```

### 2. Phase 1 — Message Testing

```bash
cat > headlines.json <<'EOF'
["Save 20% today", "Free shipping this week", "New arrivals just dropped", "Limited stock left", "Your favorites are back"]
EOF

cat > targeting.json <<'EOF'
{"geo_locations": {"countries": ["DE"]}, "age_min": 18, "age_max": 45}
EOF

meta-ads phase1 create \
  --product-key "summer-launch" \
  --image-hash "<hash from step 1>" \
  --link-url "https://example.com/product" \
  --message "Shop the collection before it's gone." \
  --headlines-file headlines.json \
  --targeting-file targeting.json \
  --daily-budget 2000   # account currency minor units, e.g. cents
# -> "Phase 3: product='summer-launch' phase_number=1 status=testing meta_campaign_id=..."
```

Set the ad sets/ads live in Meta Ads Manager (or extend the CLI to do it —
everything is created `PAUSED` by design so a human reviews before spend
starts). Then, once traffic has been running for a bit:

```bash
meta-ads phase1 evaluate 3
```

Re-run `evaluate` periodically. Once every batch has >= 2,000 impressions
per ad, it prints the overall winning headline and pauses the rest.

### 3. Phase 2 — Creative Testing

```bash
cat > images.json <<'EOF'
["<image_hash_1>", "<image_hash_2>", "<image_hash_3>"]
EOF

meta-ads phase2 create \
  --parent-phase-id 3 \
  --image-hashes-file images.json \
  --targeting-file targeting.json \
  --daily-budget 2000

meta-ads phase2 evaluate <phase2-id>
```

### 4. Phase 3 — Audience Testing

```bash
cat > audiences.json <<'EOF'
[
  {"label": "Broad DE 18-45", "targeting": {"geo_locations": {"countries": ["DE"]}, "age_min": 18, "age_max": 45}},
  {"label": "Interest: Fitness", "targeting": {"geo_locations": {"countries": ["DE"]}, "interests": [{"id": "6003107902433", "name": "Fitness"}]}},
  {"label": "Lookalike 1%", "targeting": {"geo_locations": {"countries": ["DE"]}, "custom_audiences": [{"id": "<lookalike_audience_id>"}]}}
]
EOF

meta-ads phase3 create \
  --parent-phase-id <phase2-id> \
  --audiences-file audiences.json \
  --daily-budget 3000

meta-ads phase3 evaluate <phase3-id>
```

### 5. Phase 4 — Scaling

```bash
meta-ads phase4 create --parent-phase-id <phase3-id>
```

This currently raises a clear "not implemented" error — the budget
ramp-up / CBO structure for the scaling campaign hasn't been decided yet.
`phases/phase4_scaling.py` already resolves the phase-3 winner ad
(`winning_ad_for`); only the campaign-building logic is missing.

### Check on a phase anytime

```bash
meta-ads status <phase-id>
```

## Tests

```bash
pip install -e ".[dev]"  # or: pip install pytest
pytest
```

Tests cover the pure batching/winner-selection logic (`selection.py`) and
the SQLite state store; they don't hit the network or Meta's API.
