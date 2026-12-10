# Publish Director — Algerian peaks, honest platform limits

## Job

Schedule each passing video into an Algerian peak window and publish it — or hand
over an unmistakably complete package when the platform will not accept an
automated post.

## Scheduling

```
python -m montage_dz schedule --count 3 --days 2
```

| Rule | Value |
|---|---|
| Peak windows | 21:00–22:30 (post-Isha, best), 19:00–20:30, 17:00–18:30 |
| Weekend | Friday/Saturday weight highest |
| Dead zone | 00:30–05:30 never |
| Lunch | 12:00–13:30 avoided |
| Max per day | 3 |
| Min gap per product | 210 min |
| Ramadan | Evening windows shift +90 min |
| Override | `--at HH:MM` (logged as `operator override`) |

Learned data beats priors: drop a TikTok Studio "most active times" export into
`montage_dz_data/analytics/` and the scheduler blends it in.

## Publishing modes

| Mode | When | Result |
|---|---|---|
| `direct` | App audited + creator authorized | Public post via `video.publish` |
| `draft` | Token exists, app unaudited | Sends to the creator's TikTok inbox |
| `queue` | No token / no verified URL | Full package in `publishing/queue/<variant>/` |

**Never claim a video was published when it was queued.** The result object
carries `status` and the reason; the run report records it.

## Metadata

- Caption: hook echo + price + delivery + CTA, in Darja, ≤2,100 chars.
- Hashtags: `#الجزائر` + keyword + delivery + 2 broad + product slug (≤8).
- `is_aigc: true` for AI-heavy creative — the label does not reduce reach.
- Cover frame at ~1.2s (the hook).

## Daily cadence

3 videos/day on the same product: three different archetypes, three different
hooks, three different palettes; slots spread across the evening so the same
audience sees all three without fatigue.
