# Claim Extraction & Verification — Meta Skill

## When to Use

After the **script** stage produces its artifact and before it is checkpointed (and again before **assets**). You are the fact-check layer: every atomic factual statement in the script becomes a tracked claim. This skill is the instruction-driven companion to `lib/evidence_ledger.py` and `schemas/artifacts/claim_record.schema.json`.

## Protocol

### Step 1: Extract atomic claims

Read the script artifact and split it into atomic statements. A statement is atomic when it carries exactly one number, date, event, quote, or causal assertion.

Extract at least:
- every number (revenue, market share, valuation, headcount, dates, percentages),
- every event ("company X filed for bankruptcy in 2018"),
- every causal assertion ("the merger destroyed the brand"),
- every quote attributed to a person.

Ignore opinions, transitions, and pure narration filler.

### Step 2: Create claim records

For each atomic claim write a record with `add_claim(project_id, record)` (see `lib/evidence_ledger.py`):

```json
{
  "claim_id": "clm-001",
  "claim": "Sears потерял $6.8 млрд за пять лет до банкротства",
  "claim_type": "financial",
  "event_date": "2018-10-15",
  "source_date": "2018-10-12",
  "source": {
    "url": "https://...",
    "source_type": "news",
    "publisher": "Los Angeles Times",
    "page": null
  },
  "verification": {"status": "unverified", "confidence": 0.0, "limitations": [], "reviewer": ""},
  "scene_id": "scene-2",
  "narration_range": "00:12.5-00:18.0",
  "on_screen_credit": "Source: LA Times, 2018"
}
```

`claim_type` выбирай из: `financial`, `causal`, `statistic`, `date`, `event`, `quote`, `other`.
Пока источник не найден, оставляй поле `source` отсутствующим и `verification.status: unverified`.

### Step 3: Verify each claim

For each claim, find a primary source (filing, official statement, court document) or a reputable secondary one (news, report, book). When found, call:

```python
update_verification(project_id, claim_id, {
    "status": "verified",   # verified | disputed | rejected
    "confidence": 0.9,
    "limitations": ["цифра отличается в другом источнике"],
    "reviewer": "agent",
})
```

- `verified` — источник подтверждает формулировку.
- `disputed` — источники расходятся; зафиксируй расхождения в `limitations`.
- `rejected` — утверждение опровергнуто; его нельзя оставлять в сценарии.

### Step 4: Gate before assets

Правило (критическая находка ревьюера, не предупреждение):

> Claim с типом `financial` или `causal` о **реальной компании** БЕЗ источника (`source.url` или `source.publisher`) блокирует переход script → assets.

Проверка в коде:

```python
from lib.evidence_ledger import script_approval_blocked
gate = script_approval_blocked(project_id)
if not gate["allowed"]:
    # НЕ переходить в assets: исправить claim (найти источник) или убрать утверждение.
    raise SystemExit(gate["reason"])
```

Если гейт не проходит: найти источник, убрать утверждение или пометить `claim_type` корректно (если это на самом деле не утверждение о компании). Смягчать тип claim, чтобы обойти гейт, запрещено.

### Step 5: On-screen credits

Для каждого claim с источником заполни `on_screen_credit` (короткая строка «Source: <издатель>, <год>»), чтобы сценаристы и композиция могли вывести дисклеймер на экран.

## Quality rules

- Один claim = одно утверждение. Не склеивай два числа в одну запись.
- Цитаты из spreadsheets/отчётов хранят `page` источника.
- Даты событий (`event_date`) и даты источника (`source_date`) различать.
- Если источник недоступен (paywall, удалён) — записать это в `limitations`, статус не выше `verified` с низким `confidence`.
- Не выдумывать URL. Без ссылки claim остаётся `unverified` и (для risky типов) блокирует переход.
