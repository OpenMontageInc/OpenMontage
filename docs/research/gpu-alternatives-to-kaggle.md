# Замена Kaggle для GPU: сравнение альтернатив для OpenMontage

**Дата проверки цен/условий:** 2026-12-19. **Ветка:** `track/gpu-alternatives`.
**Статус:** только исследование и документация. Код, `tools/`, `lib/`, `skills/`, `schemas/`, `pipeline_defs/`, `styles/`, `scripts/` не менялись. Аккаунты не создавались, платные API не вызывались, карта не привязывалась.
**Дисклеймер:** цены, квоты и условия сервисов меняются; это не юридическая и не финансовая консультация. Перед любым платным запуском сверяйте первоисточник на дату использования. Все суммы ниже — в USD, если не указано иное.

---

## 0. Краткий вывод

1. **Если ИИ-генерация не нужна (основной путь corporate-falls/2D-фабрики)** — никакой GPU-провайдер не нужен вообще: стек `HyperFrames + FFmpeg + легальный сток/архив + SVG + TTS` даёт **$0 GPU-расходов**. Замена Kaggle нужна только для опциональных ИИ-картинок/видео.
2. **Если ИИ-генерация одобрена и можно добавить карту:** первый выбор — **Modal** (нативный `MODAL_LTX2_ENDPOINT_URL`, $30/мес бесплатного compute, API/CLI, serverless без очереди как у Kaggle, можно поднять и ComfyUI); запасной — **RunPod** (постоянный ComfyUI через `COMFYUI_VIDEO_SERVER_URL`, от $0.50–$0.89/час за 24 ГБ GPU, минимальный депозит $10); бюджетный запасной — **Vast.ai** (рынок от $0.45/час медиана за RTX 4090, но host-риски) или **Salad** (от $0.16–$0.44/час за RTX 4090, но interruptible и нужен job queue для видео >100 с); для hosted API без инфраструктуры — **fal.ai** (уже есть путь `FAL_KEY` в OpenMontage).
3. **Если карту привязывать нельзя прямо сейчас:** бесплатный GPU-кредит без карты по официальной странице есть у **Nebius Builder Program** ($25 AI Cloud credit, «No credit card required», только для тестов/экспериментов, не production); ещё есть **Colab Free** (T4 best-effort, тип GPU не гарантирован, автоматизация на free-tier ограничена правилами Colab), **Paperspace Free** (M4000 8 ГБ, только ноутбуки и очередь), **Cloudflare Workers AI** (10 000 neurons/день, только картинки/текст, без видео) и **HF ZeroGPU Free** (5 минут GPU/день, Gradio-only). Полноценный видеогенератор без карты и очереди они не заменяют.
4. **Что не брать как основу:** Together AI (бесплатного триала нет, первый платёж от $15, видео-моделей в прайсе на проверке нет), Cloudflare Workers AI для видео (видео-моделей нет), HF ZeroGPU для пакетного видео (5 мин/день и Gradio-only), Paperspace Free для WAN 14B (8 ГБ VRAM мало), Replicate public models для регулярного батча (общая очередь/cold boots), Colab Free для полностью автономного продакшена (лимиты и запрет обхода notebook UI без paid compute units), Salad для интерактивного постоянного сервера (ноды преемптивны, gateway timeout 100 с).

---

## 1. Что должно быть совместимо в OpenMontage

В коде уже есть два конкретных пути, которые важнее «красоты» провайдера:

1. **ComfyUI через `COMFYUI_VIDEO_SERVER_URL`** (приоритетнее общего `COMFYUI_SERVER_URL`; см. `tools/video/comfyui_video.py`, `tools/_comfyui/client.py`, `.env.example`):
   - клиент ждёт нативный ComfyUI REST: `GET /system_stats`, `POST /prompt`, `GET /history/{id}`, `GET /view`, `POST /upload/image`;
   - публичного URL из Codespaces должно хватать для HTTP-доступа; клиент не добавляет кастомные auth-заголовки, поэтому провайдер с обязательным собственным header/прокси потребует reverse-proxy или правки кода (в этой задаче код не меняется);
   - bundled WAN 2.2 14B FP8 требует **≥16 ГБ VRAM и ≥32 ГБ RAM**; low-VRAM custom workflows — примерно 8–12 ГБ VRAM; локальный MiniMax H3 stack тяжелее;
   - значит, подходят провайдеры, где можно поднять **свой ComfyUI-контейнер/VM и открыть порт 8188** (RunPod Pod, Vast.ai, Paperspace Machine, Nebius/Lambda VM, Modal `@modal.web_server`, Lightning Studio/Deployment, Salad Container Gateway/Job Queue — с оговорками).
2. **LTX-2 на Modal через `MODAL_LTX2_ENDPOINT_URL`** (см. `tools/video/ltx_video_modal.py`, `tools/video/_shared.py`, `.agents/skills/ltx2/SKILL.md`):
   - адаптер шлёт JSON `{prompt, width, height, num_frames, fps, steps, ...}` POST-запросом на ваш endpoint и ждёт бинарный видео-ответ или JSON с `video_url`/`url`;
   - внутренняя оценка адаптера (не замер): `$0.25` и `180 с` на один клип; это удобная база для сравнения;
   - для LTX-2 нужен A100-80GB (по скиллу `ltx2`), поэтому Modal Starter с $30/мес — самый прямой путь.
3. **Hosted API-пути** (fal.ai и др.) не заменяют ComfyUI URL: для fal уже есть `FAL_KEY` и готовые инструменты; для Replicate/Together/Cloudflare/прочих новых провайдеров понадобился бы отдельный адаптер (вне рамок этой задачи).

Внутренние ссылки: `.env.example` (строки с `MODAL_LTX2_ENDPOINT_URL`, `COMFYUI_VIDEO_SERVER_URL`), `docs/PROVIDERS.md`, `docs/KAGGLE_BRIDGE.md`, `docs/KAGGLE_LIVE_REPORT.md`, `tools/_comfyui/metadata.py`.

---

## 2. Сводная таблица (13 основных + 3 дополнительных варианта)

Все цены/квоты проверены **2026-12-19** по ссылкам из раздела 9. «Очередь» — риск ожидания/недоступности по сравнению с Kaggle.

| Провайдер | Бесплатно / кредиты (на 2026-12-19) | Цена GPU/генерации | GPU / модели | Автоматизация из Codespaces | Ограничения нового аккаунта | Совместимость с OpenMontage | Риск очереди |
|---|---|---|---|---|---|---|---|
| **Google Colab** | Free: T4/другие ускорители «best-effort», тип GPU не гарантирован, лимиты не публикуются, сессия ≤12 ч; GPU не гарантирован. Платно: Pay-as-you-go $9.99/100 CU; Pro $9.99/мес (100 CU/мес); Pro+ $49.99/мес (600 CU/мес); CU живут 90 дней [S1][S2] | Цена за GPU-час не опубликована Google; зависит от CU-баланса. Пакет 100 CU = $9.99 | T4, L4, G4, A100, H100 (CLI/API; часть GPU — только платно/Pro+) [S3] | **Да, официально с 2026:** CLI `colab run --gpu T4 script.py`, OAuth2/ADC; REST API `colaboratory.googleapis.com` v1beta [S3][S4][S5] | Нужен Google-аккаунт; на **free-tier** FAQ прямо запрещает remote control/SSH/обход notebook UI без положительного CU-баланса, сессии могут убивать; платно — оплата Google | ComfyUI напрямую не поднимает как постоянный endpoint; можно гонять скрипты/ComfyUI внутри VM, но публичный URL нестабилен. Для Modal-контракта не подходит | **Высокий** на free (очередь/обрывы), средний на платных |
| **Lightning AI** | Free: 1 бесплатный CPU Studio 24/7 (рестарт каждые 4 ч), без карты; **включённых GPU-кредитов в Free нет** (в сравнении — прочерк); Pro $50/мес включает 40 кредитов/мес, Teams $140/мес — 50/мес; 1 кредит = $1 [S6][S7] | T4 от $0.55/ч, L4 от $0.79/ч, L40S от $3.54/ч, H100 $5.82/ч, H200 $4.50/ч, B200 $9.86/ч (зависит от облака/тарифа); биллинг по секундам [S6] | T4, L4, L40S, RTX Pro 6000, H100/H200/B200, TPU; до 2 GPU одновременно на Free, 6 на Pro [S6] | Да: CLI `lightning` (Jobs, Studio, Deployment, SSH), Python SDK, API-ключ [S8] | Для GPU/кредитов нужна оплата (карта); телефон для anti-abuse; free-кредиты промо, могут меняться [S7] | Можно поднять ComfyUI/HTTP-сервер в Studio/Deployment, но это не готовый `COMFYUI_VIDEO_SERVER_URL` из коробки; нужен проброс/endpoint | Средний (общий пул; на бесплатном GPU нет) |
| **Hugging Face Spaces / ZeroGPU / Inference** | Free ZeroGPU: **5 мин GPU/день** (unauth 2 мин), сброс через 24 ч; Free-аккаунт может хостить до 2 Gradio ZeroGPU Spaces (email подтверждён, аккаунт >30 дней). PRO $9/мес: 40 мин/день + $2 кредитов/мес; доп. GPU $1/10 мин. Inference Providers: Free — кредитов нет, PRO — $2/мес [S9][S10][S11][S12][S13] | Платный GPU Spaces: T4 $0.40/ч, L4 $0.80/ч, L40S $1.80/ч, A10G $1.00/ч, A100 80GB $2.50/ч, RTX Pro 6000 $2.75/ч; ZeroGPU free—5 мин/день, PRO—40 мин/день; сверх — $6/ч экв. [S9][S11] | ZeroGPU: half/full RTX Pro 6000 Blackwell (48/96 ГБ VRAM), Gradio SDK; Spaces: T4/L4/L40S/A10G/A100 [S10][S11] | Да: `huggingface_hub`/REST API, Gradio API, управление Spaces программно [S10] | PRO/платные compute — только карта [S13]; ZeroGPU — только Gradio SDK, не Docker/ComfyUI; очередь зависит от остатка квоты и тарифа | **Не подходит** для `COMFYUI_VIDEO_SERVER_URL` (Gradio-only ZeroGPU) и не является Modal LTX endpoint; можно только как демо/API-обёртка | **Высокий** (маленькая дневная квота, приоритет очереди) |
| **Modal** | Starter $0 + usage: **$30/мес бесплатного compute** (GPU+CPU+memory), 3 seat, 250 containers, до 10 GPU одновременно; **обязательно payment method on file** даже для бесплатных кредитов; Model APIs с 01.09.2026 не входят в $30 [S14][S15] | По секундам: T4 $0.000150/с ≈ $0.54/ч; L4 ≈ $0.74/ч; A10 ≈ $0.99/ч; L40S ≈ $1.99/ч; A100 40GB ≈ $2.19/ч; A100 80GB ≈ $2.69/ч; H100 ≈ $4.29/ч; H200 ≈ $4.99/ч; B200 ≈ $7.49/ч [S14] | T4, L4, A10, L40S, A100 (40/80), RTX Pro 6000, H100/H200/B200/B300 [S14] | Да: Python SDK/CLI, `modal deploy`, web endpoints, `@modal.web_server` для ComfyUI, `MODAL_LTX2_ENDPOINT_URL` [S15][S16] | Нужна карта/платёжный метод на аккаунте; биллинг включает загрузку образа и idle keep-alive (по умолчанию 60 с); Starter 10 GPU concurrency [S14][S15] | **Лучшая:** нативный путь LTX-2 через `MODAL_LTX2_ENDPOINT_URL`; также можно поднять ComfyUI на порту 8188 | **Низкий/средний** (serverless autoscale; возможны cold start и лимит concurrency) |
| **RunPod** | Бесплатного тарифа/кредитов нет; старт с депозита **от $10** (карта или крипто; кредиты невозвратные; реферальный бонус $5–$500 только по ссылке/Google SSO) [S17][S18] | Pods (Secure): RTX A5000 24GB $0.27/ч, RTX A6000 48GB $0.69/ч, RTX 3090 $0.50/ч, RTX 4090 $0.89/ч, L4 $0.69/ч, L40S $1.09/ч, A100 80GB PCIe $2.09/ч, H100 PCIe $2.89/ч, H200 $5.29/ч; биллинг по секундам [S17] | RTX 3090/4090/5090, A5000/A6000/A40, L4/L40/L40S, A100, H100, H200, B200/B300; Serverless-цены выше (A100 $2.99/ч, H100 $5.89/ч) [S17] | Да: REST/GraphQL API, CLI (`runpodctl`), Pods + Serverless; публичный порт для ComfyUI [S18] | Минимум $10; карта/крипто (для крипто KYC); дефолтный лимит $80/ч; остановленный Pod без network volume теряет данные; storage платный | **Хорошая:** можно поднять нативный ComfyUI и указать `COMFYUI_VIDEO_SERVER_URL`; для Serverless нужен адаптер | **Низкий/средний** (Pods on-demand без преемпции; возможен дефицит GPU по регионам) |
| **Vast.ai** | Бесплатного триала нет; требуется предоплата, минимум **$5** (карта через Stripe или крипто); refund только unspent по карте [S20] | Рынок хостов: RTX 4090 от $0.07/ч (медиана ~$0.45/ч), RTX 3090 ~$0.10–0.21/ч, H100 SXM от $1.60–1.73/ч (медиана ~$3.34–3.54/ч), H200 ~$3.29–4.61/ч, B200 ~$7–8/ч; цены меняются ежечасно [S19] | 68+ типов GPU от RTX 3060 до B200/H200/B300; on-demand, interruptible, reserved [S19] | Да: CLI `vastai`, Python SDK, API; SSH; можно запускать Docker/ComfyUI | Карта или крипто; минимум $5; storage и bandwidth платятся отдельно, **даже у остановленного инстанса**; interruptible может быть вытеснен; надёжность хоста переменная | **Средняя:** можно поднять ComfyUI в Docker и открыть порт/тоннель, но без managed endpoint и с host-рисками | **Средний** (нет очереди как у Kaggle, но офферы могут исчезать/прерываться) |
| **Replicate** | Нет публичного стартового кредита; «Try for Free» — ограниченное число запусков только на избранных моделях, без публикации лимита; после — нужен billing/credit [S21][S22][S24] | Public models: за активное время/выход. Железо: T4 $0.81/ч, L40S $3.51/ч, A100 80GB $5.04/ч, H100 $5.49/ч, H200 $5.49/ч; примеры: FLUX.1 schnell $3/1000 изображений ($0.003/изобр.), FLUX dev $0.025/изобр., WAN 2.1 I2V 480p $0.09/с, 720p $0.25/с [S21] | Модели сообщества + private deployments (Cog); GPU hardware по тарифу выше [S21] | Да: HTTP API, Python/Node клиенты, webhooks; predictions; нет постоянного endpoint без deployment [S22] | Аккаунт через GitHub; для продолжения после free runs — карта/биллинг; credit живёт 1 год и невозвратен [S22][S23] | Нет готового адаптера в OpenMontage (нужен HTTP-адаптер); ComfyUI через деплой возможен, но это отдельная работа | **Высокий/средний** для public models (общая очередь, cold boots); deployment — платите за idle |
| **fal.ai** | Постоянного бесплатного тарифа нет; free credits/coupons — переменные, срок 1 неделя–1 год (зависят от гранта); новые аккаунты — 2 concurrent request [S25][S26] | Serverless GPU: H100 $4.50/ч list (от $2.49/ч), H200 $6.00/ч, B200 $7.99/ч, RTX Pro 6000 $4.00/ч; Model APIs: H3 Max Turbo $0.025/с, Kling v2.6 $0.07/с, Veo 3.1 Fast $0.15/с, FLUX.1 schnell $0.003/MP [S25] | Serverless GPU + hosted video/image/audio модели (1500+ моделей); H100/H200/B200/B300/RTX Pro 6000 [S25] | Да: `fal` CLI/SDK, HTTP API, webhooks; в OpenMontage уже есть `FAL_KEY`-путь для image/video [S25][S26] | Для оплаты — prepaid credits/карта; бесплатные кредиты не гарантированы; лимит concurrency (новый аккаунт 2), очереди при превышении; generated URLs публичны по умолчанию и живут ≥7 дней [S26] | **Хорошая для hosted API** (уже есть интеграция fal), **не заменяет** ComfyUI/Modal endpoint; можно использовать как API без своей GPU | **Средний** (hosted-очередь/concurrency; cold start не биллингуется) |
| **Cloudflare Workers AI** | **10 000 Neurons/день** бесплатно на Workers Free (сброс 00:00 UTC); Workers Paid — $5/мес минимум + $0.011/1000 Neurons сверх; часть frontier-моделей требует Paid [S27][S28] | $0.011 / 1 000 Neurons; примеры: FLUX.1 schnell $0.0000528/512×512 tile + $0.0001056/step; Whisper $0.0005/мин; многие LLM — центы за 1M токенов [S27] | Только hosted-модели (LLM, embeddings, Whisper, FLUX и др.); **нет аренды GPU и нет видеомоделей** в прайсе на 2026-12-19 [S27] | Да: REST API (`/accounts/{id}/ai/run`), OpenAI-совместимый `/v1`, Workers binding; токен API [S27] | Workers Free без оплаты (карта для Free не требуется по условиям Workers Free; для Paid — billing); дневной hard cap, после — ошибки | **Не подходит** для ComfyUI/видео; годится только как дешёвый/бесплатный API для картинок/текста/Whisper | Нет GPU-очереди; есть дневной лимит и rate limit |
| **Together AI** | **Бесплатного триала нет**; новый organization на Limited tier, пока не купит кредиты минимум на **$15**; API-ключи и inference заблокированы (402); free-промо-кредиты не считаются покупкой [S30][S31] | Serverless по токенам/запросам; dedicated H100 $5.49/ч, H200 $5.99/ч, B200 $9.29/ч; GPU-кластеры: H100 $3.99/ч on-demand ($2.00 preemptible), H200 $5.99/ч, B200 $9.29/ч; биллинг по минутам/секундам [S29] | H100/H200/B200/B300, GB200/GB300; serverless LLM/image/audio; вкладка Video в прайсе на 2026-12-19 пуста [S29] | Да: REST/OpenAI-совместимый API, CLI, dedicated endpoints/GPU clusters [S31] | Первая покупка ≥$15 (карта/ACH); бесплатного GPU-пути нет | Нет готового ComfyUI/Modal-адаптера; возможен только через VM/кластер и новый адаптер | Средний (serverless rate limits; кластеры — capacity) |
| **Paperspace (DigitalOcean)** | Free: Free CPU (C4), **Free GPU (M4000 8 ГБ)**, 5 ГБ storage, только Notebooks, 1 free machine одновременно; Pro $8/мес открывает Free P4000/P5000/RTX4000/RTX5000/A4000 (по availability); платные GPU — по часам; на маркетинговой странице указаны public projects, в docs — Notebooks в private workspace (расхождение, проверить) [S32][S33][S35] | Free GPU $0; M4000 $0.45/ч, P4000 $0.51/ч, P5000 $0.78/ч, P6000 $1.10/ч, RTX4000 $0.56/ч, A4000 $0.76/ч, A5000 $1.38/ч, A6000 $1.89/ч, V100 $2.30/ч, A100 40GB $3.09/ч, A100 80GB $3.18/ч, H100 $5.95/ч; storage $0.29/GB/мес overage [S33] | M4000/P4000/P5000/P6000/RTX/A-series/A100/H100 [S33] | Да: новый Paperspace API и `pspace` CLI (старые Gradient/Core API отключены с 15.05.2024), Workflows/Machines/Notebooks [S34] | Бесплатный tier — без карты (FAQ Paperspace: «no credit card required!» для Free CPU/GPU), но free-пул ограничен и может стоять в Pending; платные инстансы/Pro требуют карту; авто-shutdown: в docs 6 ч, на прайс-странице 12 ч (расхождение) [S32][S33][S35] | Можно запустить ComfyUI в Notebook/Machine; Free M4000 8 ГБ слаб для WAN 14B (нужен 16+ ГБ), Pro P5000 16 ГБ/платные Machines — да; API/CLI есть | **Высокий** на free (limited pool, Pending, автостоп), средний на платных |
| **SaladCloud** | Бесплатного триала нет; pay-as-you-go без минимального коммита [S36] | От $0.015/GPU-ч (старые классы); RTX 4090: high $0.44/ч, medium $0.347/ч, low $0.253/ч, lowest $0.16/ч; RTX 5090 $0.25–$0.60/ч; RTX 3090 $0.09–$0.20/ч; vCPU/RAM включены; биллинг по секундам, cold boot free [S36] | RTX 3060–5090 (consumer GPU), distributed community cloud; preemption, минимальный запуск ~30 мин для medium/low [S36] | Да: API/SDK, Container Gateway и Job Queue; есть готовые ComfyUI API recipes [S37] | Оплата картой/крипто; нет free trial; ноды могут быть прерваны в любой момент; Container Gateway timeout 100 с; для видео >100 с нужен Job Queue и кастомный контейнер; image до 35 ГБ compressed [S37] | **Средняя/сложная:** ComfyUI запускается, но нативный клиент ждёт REST `/prompt` + polling; recipe отдаёт синхронный JSON/base64; для видео нужен job queue/адаптер | **Средний/высокий** по надёжности (преемпция/перераспределение, холодный старт образа) |
| **Nebius AI Cloud (Builder)** | **$25 AI Cloud credit без карты** для участников Builder Program (плюс $25 Token Factory, $50 Toloka, $25 Tavily — партнёрские предложения); программа для обучения/тестов/экспериментов [S39] | On-demand: H100 $4.50/ч, H200 $5.40/ч, B200 $8.50/ч, B300 $9.50/ч, RTX Pro 6000 $1.80/ч, L40S от $1.55/ч; preemptible/spot от $0.79/ч H100 (динамическая цена) [S38] | H100/H200/B200/B300, RTX Pro 6000, L40S; VM с GPU [S38] | Да: console/API/CLI для VM; можно поднять ComfyUI в Docker на VM | Builder: «No credit card required» [S39]; для платного self-service нужно пополнить ≥$25 и добавить payment info [S38]; spot может меняться каждые 15 мин | **Средняя:** VM + Docker ComfyUI и публичный IP/порт; не managed endpoint, нужна настройка сети | Средний (on-demand без waitlist; spot может быть вытеснен) |
| **Lambda** | Бесплатного стартового кредита нет (только research grants по заявке); новый аккаунт имеет лимит инстансов, повышается с оплатой [S40] | On-demand: H100 SXM 1x $4.89/ч (8x $4.59), H100 PCIe $3.79/ч, A100 40GB $1.99/ч, A100 80GB 8x $3.19/ч, A6000 $1.09/ч, A10 $1.29/ч, B200 $7.99/ч, GH200 $2.59/ч; биллинг по минутам [S40] | H100/H200/B200/B300, A100/A6000/A10/GH200/V100 [S40] | Да: UI, Cloud API, CLI; запуск/стоп/список инстансов, SSH; API rate limits ~1 req/s, launch 1/12s [S40][S41] | Нужна карта/оплата (бесплатного входа нет); capacity first-come, возможны ошибки insufficient-capacity | **Средняя:** VM + Docker ComfyUI + публичный порт; не готовый endpoint | Средний (capacity first-come, quota new accounts) |

Дополнительно к таблице: **Kaggle** как baseline — бесплатно (квота GPU-часов/неделя зависит от аккаунта; в проекте уже были очереди `QUEUED` и отчёты в `docs/KAGGLE_LIVE_REPORT.md`/`BLOCKERS.md`), но именно очередь и ограничения ноутбука мотивируют замену.

---

## 3. Подробности по совместимости и автоматизации

### 3.1 ComfyUI-путь (`COMFYUI_VIDEO_SERVER_URL`)

- **Modal:** поднимает ComfyUI через `@modal.web_server(8188)` или отдельный FastAPI-прокси; URL Modal можно прописать в `COMFYUI_VIDEO_SERVER_URL`; если включить proxy auth, текущий `ComfyUIClient` не передаёт `Modal-Key`/`Modal-Secret` — нужен прокси/публичный endpoint без доп. заголовка или правка кода (не в этой задаче).
- **RunPod Pod:** самый предсказуемый «свой сервер»: Docker-шаблон ComfyUI, открытый HTTP-порт, on-demand Pod не преемптится; объём GPU 24 ГБ+ (RTX 4090/A5000/A6000/L4/L40S/A100) подходит для bundled WAN 14B FP8 (≥16 ГБ VRAM) и тем более для low-VRAM custom. Не забыть остановить/удалить Pod (storage платный).
- **Vast.ai:** Docker + SSH/проброс порта; дёшево, но хост может быть менее надёжным; лучше on-demand, а не interruptible, для длинного видео; проверять скорость сети/диска.
- **Paperspace Machines:** полноценная VM с публичным IP (платно/по карте); Free M4000 8 ГБ — только лёгкие workflows (Wan 1.3B/LTX quantized), не WAN 14B; Pro $8/мес даёт Free P5000 16 ГБ, но не гарантирует доступность и не предназначен для постоянного API.
- **Lightning AI:** можно запустить ComfyUI в Studio/Deployment и открыть порт; но нет готового `COMFYUI_VIDEO_SERVER_URL`-шаблона, и на Free нет GPU-кредитов.
- **SaladCloud:** есть ComfyUI recipe, но в варианте `comfyui-api` (порт 3000) API отличается от нативного ComfyUI (синхронный JSON/base64, 100-секундный gateway timeout); для видео нужен Job Queue + адаптер; для нативного ComfyUI можно попробовать Container Gateway на 8188, но 100 с и отсутствие очереди/ретраев делают это плохим выбором для длинного видео.
- **Colab:** официальный CLI/API позволяет запускать скрипты, но постоянный публичный ComfyUI endpoint не является поддерживаемым сценарием; на free-tier remote control/SSH/обход UI запрещены правилами.
- **HF ZeroGPU:** только Gradio SDK; Docker/ComfyUI не поддерживается; не совместим напрямую.
- **Hosted API (fal.ai, Replicate, Together, Cloudflare):** не дают `COMFYUI_VIDEO_SERVER_URL`; для fal уже есть готовая интеграция (`FAL_KEY`), для остальных нужен отдельный адаптер.

### 3.2 Modal LTX-2 путь (`MODAL_LTX2_ENDPOINT_URL`)

- **Modal** — единственный из списка, кто напрямую соответствует существующему адаптеру: deploy Python-функции с GPU A100-80GB (по `ltx2` skill), получить постоянный URL, прописать `MODAL_LTX2_ENDPOINT_URL`. Адаптер шлёт JSON и скачивает mp4/JSON `video_url`.
- **RunPod/Vast/Paperspace/Lightning/Nebius/Lambda** могут захостить совместимый HTTP-сервис, но это уже самостоятельный деплой (Docker/сервер) и отдельный URL; для OpenMontage это будет «свой endpoint», а не готовый Modal-адаптер.
- **Hosted API fal/Replicate** могут заменить логику генерации видео, но не через `MODAL_LTX2_ENDPOINT_URL`; fal уже поддерживается другими инструментами (`FAL_KEY`), Replicate — нет.

---

## 4. Стоимость на выпуск 2–3 минуты

### 4.1 Допущения (важно)

- Речь о **2–3-минутном ролике (120–180 с)**. Базовый стек без ИИ-генерации считается отдельно: **$0 GPU**.
- «30 с AI-вставок» = 6 клипов по 5 с (типичный набор B-roll), «полный AI-ролик» = 150 с = 30 клипов по 5 с.
- Для self-hosted GPU время **1–2 GPU-часа на 30 с** и **5–10 GPU-часов на 150 с** — это **редакционная оценка** с запасом на загрузку модели/comfy/холодный старт и ретраи, **не замер**. Реальное время зависит от GPU, разрешения, шагов, квантования; проверять на пилоте.
- Для hosted API считаем по опубликованным ставкам за секунду/запрос без ретраев; ретраи умножают сумму. Storage/egress не включены, если не указано.
- Внутренняя оценка `ltx_video_modal.py`: **$0.25 и 180 с на клип** (не замер).

### 4.2 Базовый стек без ИИ-генерации

| Что | GPU-расход | Деньги за выпуск |
|---|---|---|
| HyperFrames + FFmpeg + сток/архив + SVG + TTS | **0 GPU-часов** | **$0 GPU**; TTS: Azure F0 0.5 млн символов/мес бесплатно, либо локальный Piper/запись; лицензии стока/шрифтов — $0 при соблюдении правил |

### 4.3 Если ИИ-генерация одобрена: 12 статичных изображений

| Вариант | Расчёт | Ориентир за 12 изображений |
|---|---|---|
| fal.ai FLUX.1 schnell | $0.003/MP; 1024×1024 ≈ 1.05 MP → ~$0.0032/изобр. [S25] | **~$0.04** |
| Replicate FLUX.1 schnell | $3/1000 изображений = $0.003/изобр. [S21] | **~$0.04** |
| Replicate FLUX.1 dev | $0.025/изобр. [S21] | **$0.30** |
| RunPod Model API FLUX.1 schnell | $0.0024/MP ≈ $0.0025/изобр. 1024² [S17] | **~$0.03** |
| Modal (свой SDXL/FLUX на A10) | пример Modal: ~$0.000446/изобр. на A10 (1.5 с) + холодный старт/загрузка [S14] | **< $0.01 + загрузка** |
| Cloudflare Workers AI FLUX.1 schnell | 10 000 neurons/день бесплатно; платно $0.011/1000 neurons; тариф по tile/step [S27] | **$0 внутри дневной квоты**, иначе центы |

### 4.4 Если ИИ-генерация одобрена: 30 с AI-видео (6×5 с) и полный 150 с (30×5 с)

| Вариант | Тариф | 30 с AI-видео | 150 с AI-видео | Комментарий |
|---|---|---|---|---|
| **Modal LTX-2 (A100-80GB)** | $2.69/ч GPU; внутренняя оценка адаптера $0.25/клип × 180 с [S14] | **~$1.50** (6 клипов; оценка; GPU-время ~0.3–0.6 ч с cold start ≈ $0.8–$1.6) | **~$7.50** (30 клипов; оценка; ~90 мин последовательно, можно параллелить в пределах 10 GPU concurrency) | Ложится в $30/мес кредит Starter (но карта обязательна); нативный `MODAL_LTX2_ENDPOINT_URL` |
| **RunPod Pod (RTX 4090)** | $0.89/ч [S17] | **$0.89–$1.78** (1–2 ч оценка) + storage $0.10–0.20/GB/мес | **$4.45–$8.90** (5–10 ч оценка) | Постоянный ComfyUI; нужен депозит $10; GPU 24 ГБ хватит для WAN 14B FP8 (≥16 ГБ) |
| **RunPod Model API WAN 2.2 720p** | $0.30 за 5 с [S17] | **$1.80** (6×5 с) | **$9.00** (30×5 с) | Без своей инфраструктуры; Video API |
| **Vast.ai (RTX 4090, медиана)** | ~$0.45/ч медиана (от $0.07) [S19] | **$0.45–$0.90** (1–2 ч оценка) | **$2.25–$4.50** (5–10 ч оценка) | Дёшево, но хост-риски; storage/bandwidth доп.; interruptible может прерваться |
| **SaladCloud (RTX 4090 medium)** | $0.347/ч [S36] | **$0.35–$0.69** (1–2 ч оценка) | **$1.74–$3.47** (5–10 ч оценка) | Дешевле всех, но преемпция и нужен Job Queue/ComfyUI-адаптер для видео >100 с |
| **HF Spaces L4** | $0.80/ч [S9] | **$0.80–$1.60** (1–2 ч оценка) | **$4.00–$8.00** (5–10 ч оценка) | ZeroGPU free 5 мин/день не для батча; L4 Docker Space требует PRO/paid |
| **Lightning AI (T4/L4)** | T4 $0.55/ч, L4 $0.79/ч [S6] | **$0.55–$1.58** | **$2.75–$7.90** | Нет бесплатных GPU-кредитов; CLI/SDK |
| **Paperspace (P5000 16GB / Pro $8)** | P5000 $0.78/ч; Pro $8/мес включает Free P5000 (если доступен) [S33] | **$0.78–$1.56** (paid P5000) или **$8/мес** при free P5000 | **$3.90–$7.80** (paid) или в рамках $8/мес, если free P5000 доступен | Free M4000 8GB для WAN 14B не годится; очередь free pool |
| **Google Colab (free/paid)** | Free T4 — $0 (best-effort); Pro $9.99/мес (100 CU), Pro+ $49.99/мес (600 CU); официальной таблицы CU/ч нет [S1][S2] | **$0** если free T4 доступен интерактивно; иначе в рамках $9.99/мес пакета CU | То же в пределах пакета CU (зависит от GPU/CU rate); проверить `colab usage` | Free-tier ограничивает неинтерактивную автоматизацию; CLI/API официальные, но для стабильного батча нужны paid CU |
| **fal.ai H3 Max Turbo** | $0.025/с [S25] | **$0.75** | **$3.75** | Hosted API, уже есть `FAL_KEY`-путь; новый аккаунт 2 concurrent |
| **fal.ai Kling v2.6** | $0.07/с [S25] | **$2.10** | **$10.50** | Hosted API |
| **fal.ai Veo 3.1 Fast** | $0.15/с [S25] | **$4.50** | **$22.50** | Дороже; для сравнения |
| **Replicate WAN 2.1 I2V 480p** | $0.09/с [S21] | **$2.70** | **$13.50** | Public model: общая очередь/cold boots; нужен адаптер |
| **Replicate WAN 2.1 I2V 720p** | $0.25/с [S21] | **$7.50** | **$37.50** | Дороже; качество 720p |
| **Together AI GPU cluster H100** | $3.99/ч on-demand [S29] | **$3.99–$7.98** (1–2 ч оценка) | **$19.95–$39.90** (5–10 ч оценка) | Бесплатного нет, первая покупка ≥$15 |
| **Lambda H100/A10** | H100 $4.59–4.89/ч; A10 $1.29/ч; A6000 $1.09/ч [S40] | **$1.09–$9.78** (1–2 ч оценка) | **$5.45–$48.90** (5–10 ч оценка) | Бесплатного входа нет; capacity first-come |
| **Nebius (кредит $25)** | H100 $4.50/ч on-demand; spot от $0.79/ч [S38][S39] | **$0** в пределах $25 на 1–2 ч (но не production); ≈5.5 ч H100 on-demand | В $25 не гарантируется (≈5.5 ч H100 on-demand); spot — до ~31 ч по нижней границе, динамически | Без карты для Builder; только тест/эксперимент |

**Вывод по стоимости:** для 2–3-минутного ролика **не нужно генерировать все 150–180 с через ИИ**. Если ИИ офолен, 12 статичных изображений стоят центы, а 30-секундная AI-вставка на Modal/RunPod/Vast/Salad — примерно **$0.35–$2** (self-hosted) или **$0.75–$4.50** (hosted API) без учёта ретраев; полный AI-ролик — уже **$2–$40+** в зависимости от провайдера и числа ретраев. Для основного non-AI стека — **$0 GPU**.

---

## 5. Что нельзя без моей карты/оплаты

**Можно попробовать без привязки карты (по официальным условиям на 2026-12-19):**
- **Nebius Builder Program:** $25 AI Cloud credit, официально «No credit card required»; только тест/эксперимент, не production; для платного self-service позже нужны payment info/пополнение ≥$25 [S38][S39].
- **Google Colab Free:** Google-аккаунт; T4 best-effort ≤12 ч, без гарантий; автоматизация через CLI/API возможна, но free-tier ограничивает неинтерактивные сценарии и может обрывать сессии [S1][S3].
- **Lightning AI Free:** 1 бесплатный CPU Studio 24/7 (рестарт каждые 4 ч), без карты; **GPU-кредитов нет** — GPU только за оплату/кредиты [S6][S7].
- **HF ZeroGPU:** бесплатно 5 мин GPU/день (Free-аккаунт; без PRO), до 2 Gradio ZeroGPU Spaces при verified email и аккаунте >30 дней; официально карта для free ZeroGPU не заявлена, но для PRO ($9/мес) и платного compute — только карта; очередь и Gradio-only [S11][S13].
- **Paperspace Free:** Free CPU (C4) и Free GPU (M4000 8 ГБ), 5 ГБ, только Notebooks; FAQ Paperspace заявляет «no credit card required» для free CPU/GPU, платные инстансы/Pro — карта; пул ограничен, возможен Pending [S32][S33][S35].
- **Cloudflare Workers Free:** 10 000 Neurons/день; Workers Free — без оплаты, отдельного требования карты на странице тарифа нет (проверять при регистрации); платный Workers — от $5/мес; **видео-моделей нет** [S27][S28].
- **Replicate Try for Free:** ограниченное число запусков избранных моделей без покупки кредитов; после лимита — карта/биллинг; точный лимит не публикуется [S22][S24].

**Требуют карту/оплату (без неё нельзя):**
- **Modal** — payment method on file обязателен даже для $30/мес кредитов [S15].
- **RunPod** — депозит от $10 (карта или крипто; крипто требует KYC); бесплатного тарифа нет [S18].
- **Vast.ai** — предоплата от $5 (карта через Stripe или крипто); без карты на аккаунте нельзя добавить Stripe-кредиты; storage/bandwidth платные [S20].
- **Together AI** — первый платёж от $15 картой/ACH; до этого API-ключи и inference недоступны [S30][S31].
- **SaladCloud** — нет free trial, оплата с первого запуска [S36].
- **Lambda** — нет бесплатного стартового кредита; нужна оплата/карта [S40].
- **HF PRO/платные Spaces/Inference** — только карта [S13].
- **Cloudflare Workers Paid** (сверх 10k neurons/день) — платный план от $5/мес.
- **Colab Pay-as-you-go/Pro/Pro+** и **Paperspace платные инстансы/Pro** — оплата/карта.
- **fal.ai/Replicate** после free-лимитов — предоплаченные кредиты/карта.

**Что вообще не нужно при стеке без ИИ-генерации:** Kaggle, Colab, Modal, RunPod, Vast, Salad, Lambda, Nebius, Paperspace и любые GPU-кредиты/карты. Основной путь (HyperFrames + FFmpeg + легальный сток/архив + SVG + TTS) не требует GPU; `COMFYUI_VIDEO_SERVER_URL` и `MODAL_LTX2_ENDPOINT_URL` остаются пустыми. Это также снимает риск очередей, утечки токенов и затрат на ретраи.

---

## 6. Рекомендация: что взять первым / запасной вариант / что не брать

### Если ИИ-генерация опциональна и вы готовы добавить карту
1. **Первый: Modal** — $30/мес кредита, нативный `MODAL_LTX2_ENDPOINT_URL`, API/CLI, serverless без Kaggle-очереди, при необходимости ComfyUI на `@modal.web_server(8188)`. Обязательно выставить workspace budget, чтобы не уйти в минус сверх $30.
2. **Запасной: RunPod** — постоянный Pod/ComfyUI, 24 ГБ+ GPU, $10 депозит, предсказуемый `COMFYUI_VIDEO_SERVER_URL`; хорош, если нужен именно ComfyUI, а не LTX-2-адаптер.
3. **Бюджетный запасной для retryable-батча:** Vast.ai (медиана RTX 4090 ~$0.45/ч) или SaladCloud (RTX 4090 medium $0.347/ч), с оговорками по надёжности/преемпции; для Salad видео >100 с — только через Job Queue и адаптер.
4. **Hosted API без своей инфраструктуры:** fal.ai (уже есть `FAL_KEY`; 30 с видео ~$0.75 на H3 Max Turbo; следить за concurrency 2 у нового аккаунта); Replicate — только для разовых задач, не для регулярного батча public-моделей.
5. **Не брать первым:** Together AI (нет free, $15 minimum, нет видео в прайсе), Cloudflare Workers AI для видео (нет видеомоделей), HF ZeroGPU для батча (5 мин/день, Gradio-only), Paperspace Free для WAN 14B (8 ГБ VRAM), Colab Free для автономного продакшена, Salad как постоянный интерактивный сервер.

### Если карту привязывать нельзя
1. **Первый: Nebius Builder $25** (без карты, VM/API/CLI, можно поднять ComfyUI в Docker; только эксперимент, не production).
2. **Запасной: Google Colab Free** (T4 best-effort, официальный CLI `colab run --gpu T4`; но free-tier ограничивает неинтерактивную работу и может обрывать сессии — только короткие задания/черновики).
3. **Ещё без карты:** Paperspace Free M4000 8 ГБ (только очень лёгкие ComfyUI-workflows, Notebooks, очередь), Cloudflare Workers AI (10k neurons/день, только картинки/текст), HF ZeroGPU Free (5 мин/день, демо).
4. **Не рассчитывать без карты:** видео-батчи на HF/Paperspace Free/Colab Free, любые Together/Lambda/Salad/RunPod/Vast/Modal без оплаты.

### Если ИИ-генерация не нужна
Не подключать ни один из вариантов; использовать non-AI стек и **$0 GPU**. GPU-провайдеры оставить только как явно одобренную опцию для отдельных сцен (см. политику «никаких тихих подмен» в архитектуре фабрики).

---

## 7. Источники и дата проверки

Все ссылки ниже проверены/открыты **2026-12-19** (страница, документация или выдача официального сайта); цены и лимиты — на эту дату. Для страниц с датой обновления она указана.

1. [Google Colab FAQ](https://research.google.com/colaboratory/faq.html) — free-tier, лимиты, запреты, 12 ч, отсутствие публичной квоты.
2. [Colab Paid Services Pricing](https://colab.research.google.com/signup) — Pay-as-you-go $9.99/100 CU, $49.99/500 CU; Pro $9.99/мес 100 CU; Pro+ $49.99/мес 600 CU (значения страницы получены через официальную выдачу/индекс 2026-12-19, страница требует входа).
3. [googlecolab/google-colab-cli — README](https://github.com/googlecolab/google-colab-cli) — официальный CLI (Linux/macOS), `colab run`, OAuth2/ADC, GPU T4/L4/G4/A100/H100.
4. [Google Developers Blog — Introducing the Google Colab CLI (2026-06-05)](https://developers.googleblog.com/introducing-the-google-colab-cli/) — анонс CLI.
5. [Google for Developers — Colab API reference (обновлено 2026-11-02)](https://developers.google.com/colab/api/reference/rest) — REST v1beta, runtimes, OAuth scope, квоты.
6. [Lightning AI Pricing](https://lightning.ai/pricing) — Free/Pro/Teams, кредиты, цены GPU, T4/L4/L40S/RTX Pro 6000/H100/H200/B200.
7. [Lightning AI Billing docs](https://lightning.ai/docs/platform/overview/faq/billing) — 1 бесплатный CPU Studio, платные кредиты, 1 кредит = $1, промо-кредиты.
8. [Lightning AI CLI docs](https://www.lightning.ai/docs/cli) — `lightning` CLI, API key, Jobs/Studio/Deployment.
9. [Hugging Face Pricing](https://huggingface.co/pricing) — PRO $9/мес, $2 кредитов, 8× ZeroGPU quota, GPU Spaces T4/L4/L40S/A10G/A100/RTX Pro 6000.
10. [Hugging Face — Spaces GPU hardware](https://huggingface.co/docs/hub/spaces-gpus) — цены GPU Spaces, CPU Basic, биллинг по минутам.
11. [Hugging Face — Spaces ZeroGPU](https://huggingface.co/docs/hub/spaces-zerogpu) — квоты 2/5/40/60 минут/день, RTX Pro 6000 48/96 ГБ, Gradio-only, $1/10 мин сверх.
12. [Hugging Face — Inference Providers Pricing](https://huggingface.co/docs/inference-providers/en/pricing) — Free users: кредитов нет; PRO: $2/мес.
13. [Hugging Face — Billing docs](https://huggingface.co/docs/hub/billing) — PRO только картой, compute оплачивается картой.
14. [Modal Pricing](https://modal.com/pricing) — Starter $30/мес кредитов, per-second GPU rates, concurrency/containers, Model APIs с 01.09.2026.
15. [Modal Billing docs](https://modal.com/docs/guide/billing) — payment method on file обязателен, бюджеты, автосписания.
16. [Modal Web Functions docs](https://modal.com/docs/guide/webhooks) — `@modal.fastapi_endpoint`, `@modal.web_server`, proxy tokens.
17. [RunPod Pricing (обновлено 2026-12-15)](https://www.runpod.io/pricing) — цены Pods/Serverless/Clusters/Storage/Model APIs.
18. [RunPod Billing docs (обновлено 2026-12-09)](https://docs.runpod.io/accounts-billing/billing) — депозит от $10, карта/крипто, невозвратные кредиты, лимит $80/ч.
19. [Vast.ai Pricing](https://vast.ai/pricing) — live-цены GPU (from/median).
20. [Vast.ai Billing docs](https://docs.vast.ai/guides/reference/billing) и [Vast.ai — How it works / старт от $5](https://vast.ai/) — предоплата, минимум $5, карта/крипто, storage/bandwidth, риски удаления при $0.
21. [Replicate Pricing](https://replicate.com/pricing) — hardware per-second rates, примеры цен моделей, public/private billing.
22. [Replicate Billing docs](https://replicate.com/docs/topics/billing) — public queue/cold boots, free limits, billing setup.
23. [Replicate Prepaid credit docs](https://replicate.com/docs/topics/billing/prepaid-credit) — карта/предоплата, срок 1 год.
24. [Replicate Try for Free](https://replicate.com/collections/try-for-free) — ограниченные бесплатные запуски избранных моделей.
25. [fal.ai Pricing](https://fal.ai/pricing) — Serverless GPU и Model API цены.
26. [fal.ai Model APIs FAQ](https://fal.ai/docs/documentation/model-apis/faq) — free credits variable, concurrency 2 у новых, credit expiry, file retention, commercial use per model.
27. [Cloudflare Workers AI Pricing (dateModified 2026-12-14)](https://developers.cloudflare.com/workers-ai/platform/pricing/) — 10 000 Neurons/день, $0.011/1000, цены моделей, paid-only модели.
28. [Cloudflare Workers Pricing (dateModified 2026-12-08)](https://developers.cloudflare.com/workers/platform/pricing/) — Workers Free/Paid $5/мес, лимиты.
29. [Together AI Pricing](https://www.together.ai/pricing) — serverless/dedicated/GPU clusters, H100 $3.99/ч on-demand, отсутствие видео-строк.
30. [Together AI — Add credits docs](https://docs.together.ai/docs/billing-credits) — первая покупка ≥$15.
31. [Together AI — How billing works](https://docs.together.ai/docs/administration/billing) — Limited tier, API keys/inference до покупки недоступны.
32. [Paperspace Pricing (marketing)](https://www.paperspace.com/pricing) — Free GPU/CPU, Pro $8/мес, 12h auto-shutdown (маркетинговая страница).
33. [Paperspace Pricing docs (last verified 2026-05-29)](https://docs.digitalocean.com/products/paperspace/pricing/) — машины, цены, Free Machines, Gradient plans.
34. [Paperspace docs overview / API](https://docs.digitalocean.com/products/paperspace/) и [Paperspace API Reference](https://docs.digitalocean.com/reference/paperspace/api-reference/) — новый API, `pspace` CLI, депрекация legacy API с 15.05.2024.
35. [Paperspace Notebooks docs](https://docs.digitalocean.com/products/paperspace/notebooks/index.html.md) и [Paperspace ML Showcase FAQ](https://ml-showcase.paperspace.com/guide) — Notebooks, ограничения free/private, 6-часовой auto-shutdown в docs, «no credit card required» для free CPU/GPU.
36. [SaladCloud Pricing](https://salad.com/pricing/) — цены RTX 4090/5090/3090, priority tiers, no free trial, preemption, 100 с gateway.
37. [SaladCloud — ComfyUI recipes](https://docs.salad.com/container-engine/reference/recipes/comfyui) и [Deploy Image and Video Generation with ComfyUI (2026-10-07)](https://docs.salad.com/container-engine/how-to-guides/ai-machine-learning/deploy-stable-diffusion-comfy) — ComfyUI API, Job Queue, лимиты.
38. [Nebius AI Cloud Pricing](https://nebius.com/prices) и [Compute pricing docs](https://docs.nebius.com/compute/resources/pricing) — H100/H200/B200/B300/RTX Pro 6000/L40S on-demand и spot.
39. [Nebius Builder Program](https://nebius.com/builders) — $25 AI Cloud credit, «No credit card required», для тестов/экспериментов.
40. [Lambda Pricing](https://lambda.com/pricing) — H100/A100/A6000/A10/B200/B300/GH200 per-hour.
41. [Lambda Instances docs](https://docs.lambda.com/products/instances/) — инстансы, API/CLI, квоты новых аккаунтов, capacity first-come.

**Итого проверено:** 41 нумерованная позиция (46 отдельных ссылок: официальные прайс-страницы и docs, GitHub-репозитории и страницы проектов), дата проверки — **2026-12-19**. Платные API не вызывались, аккаунты не создавались, секреты не использовались.
