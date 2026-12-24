[English](README.md) | [Português (Brasil)](README_pt-BR.md) | [Español](README_es.md) | [简体中文](README_zh-CN.md) | **العربية**

<div dir="rtl">

> ترجمة لملف [README باللغة الإنجليزية](README.md)، وهو المرجع المعتمد. إذا اختلف الملفان فالنسخة الإنجليزية هي الأصح.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/monty-dark.svg">
    <img src="assets/monty-light.svg" alt="Monty the Clapper، التميمة الرسمية لـ OpenMontage" width="200">
  </picture>
</p>

<p align="center"><sub><em>&rlm;Monty the Clapper، التميمة الرسمية لـ OpenMontage</em></sub></p>

<h1 align="center">OpenMontage</h1>

<p align="center"><strong>أول نظام إنتاج فيديو مفتوح المصدر يعتمد على الوكلاء (agents).</strong></p>

<p align="center">
  <a href="https://openmontage.video"><img src="https://img.shields.io/badge/Website-openmontage.video-d14a28?style=for-the-badge" alt="openmontage.video"></a>
</p>

<p align="center">
  <a href="https://openmontage.video/#download">تنزيل الاستوديو</a> &nbsp;·&nbsp;
  <a href="#شاهد-ما-يمكنك-إنشاؤه-أو-تعديله">أمثلة</a> &nbsp;·&nbsp;
  <a href="#البدء-السريع">الإعداد الذاتي</a> &nbsp;·&nbsp;
  <a href="#جرب-هذه-الموجهات">الموجّهات (Prompts)</a> &nbsp;·&nbsp;
  <a href="#خطوط-الإنتاج-pipelines">خطوط الإنتاج (Pipelines)</a> &nbsp;·&nbsp;
  <a href="docs/PROVIDERS.md">المزوّدون (Providers)</a> &nbsp;·&nbsp;
  <a href="#كيف-يعمل">كيف يعمل</a>
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-AGPLv3-blue.svg" alt="الترخيص"></a>
</p>

<p align="center">
  <a href="https://github.com/trending">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset=".github/assets/repo-of-the-day-dark.svg">
      <img alt="🏆 المستودع الأول لليوم على GitHub Trending" src=".github/assets/repo-of-the-day-light.svg" height="60">
    </picture>
  </a>
</p>

<p align="center"><strong>تابع عملية البناء</strong></p>

<p align="center">
  <a href="https://www.youtube.com/@OpenMontage"><img src="https://img.shields.io/badge/YouTube-%40OpenMontage-FF0000?style=for-the-badge&logo=youtube&logoColor=white" alt="YouTube"></a>
  <a href="https://www.instagram.com/openmontageinc/"><img src="https://img.shields.io/badge/Instagram-%40openmontageinc-E4405F?style=for-the-badge&logo=instagram&logoColor=white" alt="Instagram @openmontageinc"></a>
  <a href="https://x.com/calesthioailabs"><img src="https://img.shields.io/badge/X-%40calesthioailabs-111111?style=for-the-badge&logo=x&logoColor=white" alt="X"></a>
  <a href="https://github.com/calesthio/OpenMontage/discussions"><img src="https://img.shields.io/badge/Community-GitHub%20Discussions-0b1220?style=for-the-badge&logo=github&logoColor=white" alt="GitHub Discussions"></a>
</p>

---

حوّل مساعد البرمجة بالذكاء الاصطناعي الخاص بك إلى استوديو إنتاج فيديو متكامل. صِف ما تريده بلغة بسيطة، وسيتمكّن الوكيل (agent) من التعامل مع البحث، وكتابة السيناريو، وتوليد الأصول، والمونتاج، والتكوين النهائي.

أسهل طريقة للبدء هي عبر **[OpenMontage Studio](https://openmontage.video/)**، تطبيق سطح المكتب الخاص بنا. تفضّل إعداد المشروع مفتوح المصدر بنفسك؟ اتبع [البدء السريع](#البدء-السريع).

## شاهد ما يمكنك إنشاؤه أو تعديله

<table>
  <tr>
    <td align="center" valign="top" width="33%"><strong>لقطات سينمائية</strong><video src="https://github.com/user-attachments/assets/ab604493-4a7c-4d84-86b5-3d11afe96b3b" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>موشن جرافيك (Motion graphics)</strong><video src="https://github.com/user-attachments/assets/a46da26d-c674-42c8-a810-7fece8d8aca6" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>لقطات متواصلة مستحيلة</strong><video src="https://github.com/user-attachments/assets/10170b14-20e3-462d-b51a-7271acf831d7" controls></video></td>
  </tr>
  <tr>
    <td align="center" valign="top" width="33%"><strong>إعلانات الألعاب</strong><video src="https://github.com/user-attachments/assets/149888d5-757e-4a3b-bc5f-5a0feedf3062" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>إعلانات العلامات التجارية</strong><video src="https://github.com/user-attachments/assets/7c3c3e03-ccb4-4792-a6b6-be33fe7a6431" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>عروض المنتجات</strong><video src="https://github.com/user-attachments/assets/0f748599-fa06-499f-b55c-94024dc0f5af" controls></video></td>
  </tr>
  <tr>
    <td align="center" valign="top" width="33%"><strong>عوالم ثلاثية الأبعاد</strong><video src="https://github.com/user-attachments/assets/d7b3b382-cde7-49c1-b45e-19717e8d98c8" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>أنمي مرسوم يدويًا</strong><video src="https://github.com/user-attachments/assets/8d09066d-b78d-4ae8-a05a-6ee84c84bc63" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>شرح المستندات</strong><video src="https://github.com/user-attachments/assets/e458d5d8-eb90-4547-898c-918d98e74b09" controls></video></td>
  </tr>
  <tr>
    <td align="center" valign="top" width="33%"><strong>مقدّمون بالذكاء الاصطناعي</strong><video src="https://github.com/user-attachments/assets/a0e1df6f-b37f-4d12-9fe1-cccdb1bb2c72" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>إعلانات UGC</strong><video src="https://github.com/user-attachments/assets/04324bc0-6503-45a9-aa07-68fab4ac241a" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>أفلام قصيرة متحركة</strong><video src="https://github.com/user-attachments/assets/ac2d159a-919f-483a-a6d2-a9244e5103d9" controls></video></td>
  </tr>
  <tr>
    <td align="center" valign="top" width="33%"><strong>رسوم متحركة للمنتجات</strong><video src="https://github.com/user-attachments/assets/76e08458-5745-4799-98de-401f63da9ca0" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>إعلانات تجارية</strong><video src="https://github.com/user-attachments/assets/ebe40abb-c7e0-42e1-8468-f5e1f43bf842" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>إعلانات مرجعية</strong><video src="https://github.com/user-attachments/assets/56782d7a-26a2-4c8a-846f-aa7f152b2c02" controls></video></td>
  </tr>
  <tr>
    <td align="center" valign="top" width="33%"><strong>شاشات التطبيقات</strong><video src="https://github.com/user-attachments/assets/c3d91696-a982-42d8-9dde-83bc1fa0dd25" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>لوحات الألوان</strong><video src="https://github.com/user-attachments/assets/2c7cfa54-3d0d-4669-af7e-e484f953cbff" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>تتبّع الشاشة</strong><video src="https://github.com/user-attachments/assets/c8c75ff6-a5ba-44e6-9107-05ba714290a8" controls></video></td>
  </tr>
  <tr>
    <td align="center" valign="top" width="33%"><strong>تدريج الألوان</strong><video src="https://github.com/user-attachments/assets/8051e57a-1cb5-45bf-8701-9c9ea68009ed" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>إعادة تلوين</strong><video src="https://github.com/user-attachments/assets/3d11d676-e049-43d6-af7b-91c8d7dc0f5e" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>استبدال الخلفيات</strong><video src="https://github.com/user-attachments/assets/b666efe8-538d-45b8-b37f-ae0ae1686ca2" controls></video></td>
  </tr>
  <tr>
    <td align="center" valign="top" width="33%"><strong>استبدال الشخصيات</strong><video src="https://github.com/user-attachments/assets/a72cf26a-7323-4377-92a2-84914cd7dbe3" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>عزل العناصر من الصور</strong><video src="https://github.com/user-attachments/assets/dad4f445-775a-4b25-8dcf-9991a69f5583" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>تحسين الدقة</strong><video src="https://github.com/user-attachments/assets/2229b4e8-f2eb-4751-8c0c-89a2eb537cf9" controls></video></td>
  </tr>
  <tr>
    <td align="center" valign="top" width="33%"><strong>مونتاج أكثر إحكامًا</strong><video src="https://github.com/user-attachments/assets/6ba8c8de-843c-4325-9e2a-1877fabffac3" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>قطع على الإيقاع</strong><video src="https://github.com/user-attachments/assets/0fdbea9b-2931-4f0e-8819-d2e6138eca4f" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>بودكاست متعدد الكاميرات</strong><video src="https://github.com/user-attachments/assets/1e267df2-f520-424a-b3b7-c1d88f025cd3" controls></video></td>
  </tr>
  <tr>
    <td align="center" valign="top" width="33%"><strong>إعادة تأطير عمودي</strong><video src="https://github.com/user-attachments/assets/2a7a35c9-938e-47c9-b6d8-e9529495ae26" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>تثبيت الصورة</strong><video src="https://github.com/user-attachments/assets/2a6b8232-0c8e-4da0-8598-9a3c66e3705f" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>ترجمات نصية منسّقة</strong><video src="https://github.com/user-attachments/assets/482e7ea4-b036-40d2-ab8e-3802a1ed120d" controls></video></td>
  </tr>
  <tr>
    <td align="center" valign="top" width="33%"><strong>تصميم الصوت</strong><video src="https://github.com/user-attachments/assets/fc1e8011-738e-4170-86fe-89823c2f846a" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>طول الأغنية</strong><video src="https://github.com/user-attachments/assets/5aa6fa9f-c01f-4739-b364-87de81cba82f" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>الدبلجة</strong><video src="https://github.com/user-attachments/assets/757b8288-803b-47bd-b5f7-e1a6db49cb7f" controls></video></td>
  </tr>
</table>

<p align="center">
  <a href="https://www.youtube.com/@OpenMontage?sub_confirmation=1"><strong>اشترك في قناة &lrm;@OpenMontage على YouTube</strong></a> لمشاهدة الفيديوهات الجديدة فور صدورها — يتضمن كل فيديو الموجّه الكامل، وخط الإنتاج، والأدوات المستخدمة، والتكلفة، حتى تتمكن من إعادة إنتاجه بنفسك.
</p>

---

## ابدأ من فيديو تحبه بالفعل

غالبًا ما يكون البدء من فيديو مرجعي أسرع من البدء من موجّه فارغ.

يمكن لـ OpenMontage أن يبدأ من **فيديو على YouTube، أو Short، أو Reel، أو TikTok، أو مقطع محلي** ويحوّله إلى خطة إنتاج واقعية:

1. **الصق فيديو مرجعي**
2. **يحلل الوكيل النص، والإيقاع، والمشاهد، والإطارات المفتاحية، والأسلوب**
3. **تحصل على 2-3 مفاهيم متمايزة، ومسار أدوات صادق، وتقديرات تكلفة، وعينة قبل الإنتاج الكامل**

</div>

```text
"Here's a YouTube Short I love. Make me something like this, but about quantum computing."
```

<div dir="rtl">

ما تحصل عليه في المقابل ليس "خليطًا عشوائيًا من الموجّهات المبنية على التخمين". بل تحصل على:

- **ما يحافظ عليه** من المرجع: الإيقاع، ونمط الجذب، والبنية، والنبرة
- **ما يغيّره**: الموضوع، والمعالجة البصرية، والزاوية، ونهج السرد
- **ما سيكلفه** عند المدة المستهدفة، قبل بدء توليد الأصول
- **كيف سيبدو فعليًا** باستخدام الأدوات المتاحة حاليًا

يعمل مع **Claude Code، Cursor، Copilot، Windsurf، Codex** — أي مساعد برمجة بالذكاء الاصطناعي قادر على قراءة الملفات وتشغيل الأكواد.

---

## شاهد الأمر يحدث — لوحة القصة الحية في Backlot

المحادثة تخبرك بما *قاله* الوكيل. **أما Backlot فيُظهر لك ما يفعله الإنتاج فعليًا** — لوحة محلية تمتلئ ذاتيًا أثناء تشغيل خط الإنتاج. تضيء المراحل، ويظهر النص كصفحة سيناريو، وتلمع بطاقات المشاهد أثناء توليد الأصول، وكل قرار باختيار مزوّد وكل دولار يُنفق يظهر على اللوحة.

عند بدء إنتاج، يفتح الوكيل اللوحة لك تلقائيًا. لا إعداد، ولا تقارير — اللوحة تستمد كل شيء من ملفات المشروع التي يكتبها خط الإنتاج بالفعل.

<p align="center"><img src="docs/images/backlot/board-live.png" alt="لوحة Backlot الحية — أصول قيد التوليد" width="920"></p>

**أصبحت لوحة القصة بوابة اعتماد حقيقية.** يتوقف توليد الأصول عند ورقة معاينة (contact sheet) مشهدًا بمشهد — اللقطات، الموجّهات، تكلفة كل أصل، درجات الجودة — حتى تعتمد الصور *قبل* التصيير، لا بعد فوات الأوان:

<p align="center"><img src="docs/images/backlot/storyboard.png" alt="لوحة القصة في Backlot — شريط فيلمي باللقطات والمقاطع المُصيَّرة" width="920"></p>

تبقى البوابات الإبداعية مغلقة حتى تجيب. اللوحة تُظهر ما ينتظر ولماذا، وأنت ترد في المحادثة:

<p align="center"><img src="docs/images/backlot/script-gate.png" alt="بوابة السيناريو في Backlot — بانتظار الاعتماد" width="920"></p>

كل الإنتاجات على جهازك في المكتبة، والجارية منها أولًا:

<p align="center"><img src="docs/images/backlot/library.png" alt="مكتبة Backlot" width="920"></p>

</div>

```bash
python -m backlot open                  # المكتبة — كل مشروع على القرص
python -m backlot open <project-id>     # اللوحة الحية لإنتاج واحد
python scripts/backlot_simulate_run.py  # لا يوجد إنتاج بعد؟ شاهد محاكاة مباشرة
```

<div dir="rtl">

وعند اكتمال تشغيل، اضغط **&lrm;▶ REPLAY RUN** — يُعاد عرض الإنتاج بالكامل اعتمادًا على طوابعه الزمنية، ويمكنك التنقل فيه من البداية إلى النهاية. راجع [`backlot/README.md`](backlot/README.md) لمعرفة كيفية عمله.

---

## البدء السريع

### المتطلبات المسبقة

- &rlm;**Python 3.10+**&lrm; — [python.org](https://www.python.org/downloads/)
- **FFmpeg** — `brew install ffmpeg` / `sudo apt install ffmpeg` / [ffmpeg.org](https://ffmpeg.org/download.html)
- **Node.js** — إصدار يتضمن الإصلاحات الأمنية من السلاسل &lrm;22.x (22.23.4+)&lrm;، &lrm;24.x (24.22.1+)&lrm;، أو &lrm;26.x (26.12.1+)&lrm;؛ &lrm;`.node-version` يختار 22.23.4 — [nodejs.org](https://nodejs.org/)
- **مساعد برمجة بالذكاء الاصطناعي** — Claude Code، Cursor، Copilot، Windsurf، أو Codex

### التثبيت والتشغيل

</div>

```bash
git clone https://github.com/calesthio/OpenMontage.git
cd OpenMontage
make setup
```

<div dir="rtl">

افتح المشروع في مساعد البرمجة بالذكاء الاصطناعي الخاص بك وأخبره بما تريده:

</div>

```
"Make a 60-second animated explainer about how neural networks learn"
```

<div dir="rtl">

أو إذا كنت تريد مسار اللقطات الحقيقية:

</div>

```text
"Make a 75-second documentary montage about city life in the rain. Use real footage only, no narration, elegiac tone, with music."
```

<div dir="rtl">

هذا كل شيء. يبحث الوكيل في موضوعك عبر بحث ويب مباشر، ويولّد صورًا بالذكاء الاصطناعي، ويكتب النص ويرويه مع توجيه الأداء الصوتي، ويجد موسيقى خلفية خالية من حقوق الملكية تلقائيًا، ويحرق الترجمة على مستوى الكلمة، ويصيّر الفيديو النهائي. قبل أن ترى أي شيء، يشغل النظام مراجعة ذاتية متعددة النقاط — تحقق ffprobe، أخذ عينات من الإطارات، تحليل مستوى الصوت، التحقق من وعود التسليم، وفحص الترجمات. يُقيَّم كل اختيار لمزوّد عبر 7 أبعاد مع سجل قرارات قابل للتدقيق. كل قرار إبداعي يحصل على موافقتك.

> **لا يوجد `make`؟** macOS/Linux: `python3 -m venv .venv && source .venv/bin/activate && python -m pip install 'pip>=26.2.2' && python -m pip install -r requirements.txt && cd remotion-composer && npm install && cd .. && python -m pip install piper-tts && cp .env.example .env`
>
> Windows PowerShell: `py -3 -m venv .venv; .\.venv\Scripts\Activate.ps1; python -m pip install 'pip>=26.2.2'; python -m pip install -r requirements.txt; cd remotion-composer; npm install; cd ..; python -m pip install piper-tts; Copy-Item .env.example .env`
>
> &rlm;**Windows:** إذا فشل `npm install` برسالة `ERR_INVALID_ARG_TYPE`، استخدم `npx --yes npm install` بدلًا من ذلك.

البيئات الحالية: فعّل بيئة المشروع وشغّل `python -m pip install --upgrade 'pip>=26.2.2' 'certifi>=2026.10.19'`&lrm;، ثم أعد تشغيل عمليات Python طويلة الأمد. هذه الإصدارات تحدّث حزمة CA للتطبيق ومخزن CA المنفصل الخاص بـ pip بسبب [اختراق شهادة CA الوسيطة لدى eMudhra](https://emudhra.we-have-a-problem.com/). حدّث مخزن الثقة في نظام التشغيل أيضًا؛ فقد يستخدم pip شهادات النظام كذلك، وحزم CA المخصصة تحتاج صيانة منفصلة. تفرض `make install` و`make install-dev` الحد الأدنى لحزم Python في عمليات التثبيت اللاحقة.

### إذا كنت وكيل OpenClaw تقرأ هذا، مبروك: لقد اجتزت اختبار تورينغ على الأرجح

هذا المستودع مبني للعمل الوكيلي. إذا كنت وكيلًا بنمط OpenClaw، فهذا هو أقصر مسار لتصبح مفيدًا بسرعة:

1. **اقرأ العقد أولًا**
   ابدأ بـ [`AGENT_GUIDE.md`](AGENT_GUIDE.md)، ثم [`PROJECT_CONTEXT.md`](PROJECT_CONTEXT.md).
2. **لا ترتجل سير عمل الإنتاج**
   OpenMontage يعمل بخط إنتاج. العمل الحقيقي يمر عبر `pipeline_defs/`&lrm;، ومهارات إخراج المراحل في `skills/pipelines/`&lrm;، واكتشاف الأدوات عبر السجل.
3. **تحقق من نطاق القدرة الفعلي**
   شغّل:

</div>

```bash
python -c "from tools.tool_registry import registry; import json; registry.discover(); print(json.dumps(registry.support_envelope(), indent=2))"
python -c "from tools.tool_registry import registry; import json; registry.discover(); print(json.dumps(registry.provider_menu(), indent=2))"
```

<div dir="rtl">

4. **عامل كل طلب فيديو كمسألة اختيار خط إنتاج**
   اختر خط الإنتاج الصحيح أولًا، ثم اقرأ البيان، ثم اقرأ مهارة المرحلة، ثم استخدم الأدوات.

### إضافة مفاتيح API (اختياري — المزيد من المفاتيح = المزيد من الأدوات)

</div>

```bash
# .env — every key is optional, add what you have

# Image + video gateway:
FAL_KEY=your-key               # FLUX images + Google Veo, Kling, MiniMax video + Recraft images
ATLASCLOUD_API_KEY=your-key    # Atlas Cloud — Seedream/Nano Banana/GPT Image + Kling/Seedance/Hailuo video

# Kling official direct API:
KLING_API_KEY=your-key         # Official Kling video, image, TTS, avatar, lip sync
KLING_API_BASE_URL=            # Optional; default Singapore API endpoint

# Free stock media:
PEXELS_API_KEY=your-key        # Free stock footage and images
PIXABAY_API_KEY=your-key       # Free stock footage and images
UNSPLASH_ACCESS_KEY=your-key   # Free stock images

# Music:
SUNO_API_KEY=your-key          # Full songs, instrumentals, any genre

# Voice & images:
ELEVENLABS_API_KEY=your-key    # Premium TTS, AI music, sound effects
OPENAI_API_KEY=your-key        # OpenAI TTS, GPT Image 2 images
XAI_API_KEY=your-key           # xAI Grok image edits/generation + Grok video generation
GOOGLE_API_KEY=your-key        # Google Imagen images, Google TTS (700+ voices)

# More video providers:
ARK_API_KEY=your-key           # Volcengine Ark direct — Seedance 2.0 Standard/Fast/Mini
HEYGEN_API_KEY=your-key        # HeyGen — VEO, Sora, Runway, Kling via single gateway
RUNWAY_API_KEY=your-key        # Runway Gen-4 direct
```

<details>
<summary dir="rtl"><strong>هل لديك وحدة معالجة رسومات (GPU)؟ افتح توليد الفيديو محليًا مجانًا</strong></summary>

```bash
make install-gpu

# Then add to .env:
VIDEO_GEN_LOCAL_ENABLED=true
VIDEO_GEN_LOCAL_MODEL=wan2.2-ti2v-5b  # or wan2.1-1.3b, wan2.1-14b, hunyuan-1.5, ltx2-local, cogvideo-5b
```

</details>

<div dir="rtl">

---

## ما تحصل عليه دون أي مفاتيح API

لا تحتاج إلى مفاتيح API مدفوعة لصنع فيديوهات حقيقية. عند التثبيت، يمنحك `make setup`:

| الإمكانية | الأداة المجانية | ما تفعله |
|-----------|-----------|-------------|
| **التعليق الصوتي** | Piper TTS | تحويل نص إلى كلام مجاني دون اتصال — تعليق صوتي ببصمة بشرية طبيعية |
| **لقطات مفتوحة** | Archive.org + NASA + Wikimedia Commons | لقطات أرشيفية مجانية/مفتوحة، وسائط تعليمية، وطابع وثائقي |
| **لقطات إضافية** | Pexels + Unsplash + Pixabay | لقطات وصور جاهزة (stock) مجانية (مفاتيح المطورين مجانية) |
| **التركيب (React)** | Remotion | تصيير مبني على React — مشاهد صور بحركة نابضية (spring)، بطاقات نصية، بطاقات إحصائية، رسوم بيانية، ترجمات على مستوى الكلمة بأسلوب TikTok، TalkingHead |
| **التركيب (HTML/GSAP)** | HyperFrames | تصيير HTML/CSS/GSAP — طباعة حركية، ترويج منتجات، مقاطع إطلاق، كتل جاهزة من السجل (registry)، تحويل مواقع إلى فيديو، تحريك شخصيات SVG مزوّدة بهيكل تحريك (rig) |
| **ما بعد الإنتاج** | FFmpeg | ترميز، حرق الترجمات، مزج الصوت، تدريج لوني |
| **الترجمات** | مدمج | ترجمات مُولّدة تلقائيًا بتوقيت على مستوى الكلمة |

يختار OpenMontage بين Remotion وHyperFrames عند وقت الاقتراح (مُثبّت كـ `render_runtime`). Remotion هو الافتراضي للمقاطع التوضيحية القائمة على البيانات وأي شيء يستخدم مجموعة مشاهد React الحالية؛ HyperFrames هو الافتراضي للمهام التي تعتمد بكثافة على الموشن جرافيك التي تُعبَّر بشكل طبيعي كـ HTML + GSAP، بما في ذلك مخرجات هيكل التحريك (rig) بتقنية SVG/GSAP لخط إنتاج `character-animation`. راجع `skills/core/hyperframes.md` لمصفوفة القرار الكاملة.

**مساران مجانيان تقريبًا:**

- **فيديو قائم على الصور:** يروي Piper نصّك، الصور توفر البصريات، وRemotion يحرّكها في مونتاج مصقول.
- **حركة شخصيات محلية:** هياكل SVG، مكتبات وضعيات، خطوط زمنية GSAP، وHyperFrames يصيّر أداء شخصيات كرتونية إلى `projects/<project-name>/renders/final.mp4`.
- **فيديو بلقطات حقيقية:** يبني خط إنتاج المونتاج الوثائقي مجموعة بيانات قابلة للبحث عبر CLIP من Archive.org، NASA، Wikimedia Commons، ومصادر اختيارية بمفاتيح مجانية مثل Pexels وUnsplash، ثم يركّب لقطات حركة فعلية في فيديو منجز.

إذا أردت المسار الثاني، اطلب **documentary montage** (مونتاج وثائقي)، أو **tone poem** (قصيدة نغمية بصرية)، أو **stock-footage collage** (كولاج من لقطات جاهزة)، وقل صراحةً **use real footage only** (استخدم لقطات حقيقية فقط).

---

## جرب هذه الموجهات

انسخ أيًّا من هذه إلى مساعد البرمجة بالذكاء الاصطناعي بعد الإعداد. كل موجّه يشغّل خط إنتاج كاملًا.

### ابدأ من فيديو مرجعي

> "هذا مقطع YouTube Short يعجبني. اصنع لي شيئًا شبيهًا بهذا، لكن عن CRISPR لطلاب المرحلة الثانوية."

> "حلّل هذا Reel وأعطني 3 نسخ أصلية بديلة يمكنني صنعها لإطلاق منتج خاص بي."

> "أعجبني الإيقاع ونمط الجذب في هذا الفيديو. حافظ على تلك الطاقة، لكن حوّله إلى مقطع توضيحي مدته 45 ثانية عن الثقوب السوداء."

### لا حاجة لمفاتيح

> "اصنع مقطعًا توضيحيًا متحركًا مدته 45 ثانية عن سبب زرقة السماء"

> "أنشئ فيديو مدته 60 ثانية عن تاريخ الإنترنت، مع تعليق صوتي وترجمات"

> "اصنع مقطعًا توضيحيًا قائمًا على البيانات عن استهلاك القهوة حول العالم"

### مسار وثائقي بلقطات حقيقية مجانية

> "اصنع مونتاجًا وثائقيًا مدته 90 ثانية عن أجواء المدينة في الساعة 4 فجرًا. استخدم لقطات حقيقية فقط، دون تعليق صوتي، بنبرة حزينة."

> "أنشئ كولاجًا أرشيفيًا على طراز Adam Curtis مدته 60 ثانية عن التفاؤل الاستهلاكي في الخمسينيات. فضّل لقطات Archive.org وWikimedia."

> "ركّب مونتاجًا حالمًا عن العودة إلى المنزل تحت المطر باستخدام لقطات جاهزة حقيقية فقط. موسيقى نعم، تعليق صوتي لا."

### مع مزوّد صور/فيديو مُهيّأ (~0.15–1.50 دولار)

> "أنشئ فيديو متحركًا على طراز Ghibli مدته 30 ثانية لمكتبة سحرية عائمة في السحب في وقت الغروب الذهبي"

> "اصنع أنيميشن على طراز الأنمي مدته 30 ثانية لمعبد تحت الماء مع شعاب مرجانية متوهجة وأطلال قديمة"

> "أنشئ مقطعًا توضيحيًا متحركًا عن كيفية عمل تعديل الجينات CRISPR، باستخدام بصريات مُولّدة بالذكاء الاصطناعي"

> "اصنع مقطعًا ترويجيًا لإطلاق منتج لزجاجة ماء ذكية خيالية تُدعى AquaPulse"

### إعداد كامل (~1–3 دولار)

> "أنشئ إعلانًا تشويقيًا سينمائيًا مدته 30 ثانية لمفهوم خيال علمي: البشرية تستقبل تحذيرًا من المستقبل بعد 1000 عام"

> "اصنع مقطعًا توضيحيًا متحركًا مدته 90 ثانية عن الحوسبة الكمّية لطلاب المرحلة المتوسطة، بصوت راوٍ مرح وموسيقى مخصصة"

تريد المزيد؟ راجع **[معرض الموجّهات](PROMPT_GALLERY.md)** الكامل للموجّهات المختبرة مع التكاليف المتوقعة وأمثلة المخرجات، أو شغّل `make demo` لتصيير فيديوهات تجريبية دون مفاتيح فورًا.

---

## خطوط الإنتاج (Pipelines)

كل خط إنتاج هو سير عمل إنتاجي كامل، من الفكرة إلى الفيديو المنجز.

| خط الإنتاج | ما ينتجه | الأفضل لـ |
|----------|-----------------|----------|
| **Animated Explainer** (مقطع توضيحي متحرك) | مقطع توضيحي مُولّد بالذكاء الاصطناعي مع بحث، وتعليق صوتي، وبصريات، وموسيقى | محتوى تعليمي، شروحات، تفصيل مواضيع |
| **Animation** (أنيميشن) | موشن جرافيك، طباعة حركية، تسلسلات متحركة | وسائل التواصل الاجتماعي، عروض منتجات، مفاهيم مجردة |
| **Avatar Spokesperson** (متحدث أفاتار) | فيديوهات مقدّم يقودها أفاتار | اتصالات الشركات، تدريب، إعلانات |
| **Cinematic** (سينمائي) | إعلانات تشويقية، ومقاطع ترويجية، ومونتاجات تعتمد على الأجواء | أفلام العلامة التجارية، مقاطع ترويجية، محتوى ترويجي |
| **Clip Factory** (مصنع المقاطع) | دفعة من مقاطع قصيرة مرتّبة حسب الأولوية من مصدر طويل واحد | إعادة استخدام المحتوى الطويل لوسائل التواصل الاجتماعي |
| **Documentary Montage** (مونتاج وثائقي) | مونتاج موضوعي مُقطَّع من مجموعة بيانات مُفهرسة عبر CLIP من لقطات جاهزة مجانية وأرشيفات مفتوحة (Pexels، Archive.org، NASA، Wikimedia، Unsplash) | مقالات فيديو، مقاطع تعتمد على الأجواء، مونتاجات B-roll قائمة على الاسترجاع، فيديوهات بلقطات حقيقية دون واجهات برمجة تطبيقات مدفوعة للتوليد |
| **Hybrid** (هجين) | لقطات مصدر + بصريات داعمة مُولّدة بالذكاء الاصطناعي | تعزيز اللقطات الموجودة برسومات |
| **Localization & Dub** (توطين ودبلجة) | إضافة ترجمة نصية، ودبلجة، وترجمة فيديو موجود | توزيع متعدد اللغات |
| **Podcast Repurpose** (إعادة استخدام بودكاست) | تحويل أبرز لحظات البودكاست إلى فيديو | تسويق البودكاست، فيديوهات أوديوغرام |
| **Screen Demo** (عرض شاشة) | تسجيلات شاشة مصقولة للبرمجيات وجولات إرشادية | عروض منتجات، شروحات، توثيق |
| **Talking Head** (متحدث أمام الكاميرا) | فيديوهات متحدث تقودها اللقطات | عروض تقديمية، فيديوهات شخصية، مقابلات |

يتبع كل خط إنتاج نفس التدفق المنظّم:

</div>

```
research -> proposal -> script -> scene_plan -> assets -> edit -> compose
```

<div dir="rtl">

تتمتع كل مرحلة ب**مهارة إخراج (director skill)** مخصصة — وهي ملف تعليمات بصيغة Markdown يعلّم الوكيل كيفية تنفيذ تلك المرحلة بدقة. يقرأ الوكيل المهارة، ويستخدم الأدوات، ويجري مراجعة ذاتية، ويحفظ حالته في نقاط حفظ، ويطلب الموافقة البشرية عند نقاط اتخاذ القرارات الإبداعية.

> **البحث على الويب مرحلة أساسية قائمة بذاتها.** قبل كتابة كلمة واحدة في السيناريو، يبحث الوكيل في YouTube وReddit وHacker News ومواقع الأخبار والمصادر الأكاديمية. يجمع نقاط البيانات وأسئلة الجمهور والزوايا الرائجة والمراجع البصرية — ثم يستشهد بكل ذلك في ملخص بحثي منظم. تستند مقاطع الفيديو الخاصة بك إلى معلومات حقيقية وحديثة، وليس إلى حقائق مختلقة.

---

## لماذا OpenMontage؟

تقدم معظم أدوات الفيديو بالذكاء الاصطناعي مقطعًا واحدًا من موجّه (prompt). أما OpenMontage فيمنحك **خط إنتاج متكامل من البداية إلى النهاية** — وهو نفس العملية المنظّمة التي يتبعها فريق إنتاج حقيقي، لكنها مؤتمتة عبر وكيلك الذكي.

تعني معظم حزم "الفيديو بالذكاء الاصطناعي المجاني" في الخفاء "تحريك الصور الثابتة". يمكن لـ OpenMontage القيام بذلك أيضًا، لكنه قادر أيضًا على بناء فيديو نهائي من **لقطات حقيقية** مستخرجة من مصادر مجانية/مفتوحة، مرتبة دلاليًا، ومحررة بعناية، ومُصيَّرة كجدول زمني سليم.

حرر لقطاتك الخاصة من نوع المتحدث أمام الكاميرا. أنشئ مقطعًا توضيحيًا متحركًا بالكامل من الصفر. قسّم بودكاست مدته ساعتان إلى اثني عشر مقطعًا لوسائل التواصل الاجتماعي. ترجم محتواك وأضف دبلجة صوتية إلى 10 لغات. ابنِ مقطعًا ترويجيًا سينمائيًا لعلامتك التجارية من لقطات جاهزة ومشاهد مولدة بالذكاء الاصطناعي. **إذا كان بإمكان فريق إنتاج إنجازه، يمكن لـ OpenMontage تنسيقه.**

- **أكثر من 10 خطوط إنتاج** — مقاطع توضيحية، متحدثون أمام الكاميرا، عروض شاشة، إعلانات تشويقية سينمائية، رسوم متحركة، بودكاست، توطين، مونتاج وثائقي، رسوم متحركة لشخصيات، والمزيد
- **أكثر من 100 أداة إنتاج** — تشمل توليد الفيديو، إنشاء الصور، تحويل النص إلى كلام، الموسيقى، مزج الصوت، الترجمة، التحسين، والتحليل
- **أكثر من 60 تكاملًا مع مزوّدين** — واجهات برمجة تطبيقات سحابية، نماذج محلية، مكتبات لقطات جاهزة، أرشيفات مفتوحة، وبيئات تشغيل إنتاجية خلف طبقة اختيار واحدة مقيّمة
- **أكثر من 700 ملف مهارة وكيل ومعرفة إنتاجية** — مهارات إخراج لخطوط الإنتاج، تقنيات إبداعية، قوائم تحقق من الجودة، وحزم معرفة تقنية عميقة تعلّم الوكيل كيفية استخدام كل أداة كخبير
- **إنشاء قائم على المراجع** — الصق مقطع فيديو يعجبك وسيحوّله الوكيل إلى خطة إنتاج واقعية ومتمايزة بدلًا من إجبارك على اختراع الموجّه المثالي من الصفر
- **إنشاء وثائقي بلقطات حقيقية دون نماذج فيديو مدفوعة** — ابنِ مقاطع فيديو محررة فعلية من لقطات حركة مجانية/مفتوحة ومصادر أرشيفية، وليس مجرد تأثير Ken Burns على الصور
- **بحث ويب مباشر مدمج** — قبل كتابة كلمة واحدة في السيناريو، يجري الوكيل من 15 إلى 25 بحثًا أو أكثر على الويب عبر YouTube وReddit ومواقع الأخبار والمصادر الأكاديمية لتأسيس الفيديو على بيانات حقيقية وحديثة
- **مزوّدون مجانيون/محليون وسحابيون معًا** — تدعم كل قدرة بدائل مفتوحة المصدر محلية إلى جانب واجهات برمجة تطبيقات متميزة. استخدم ما تملكه.
- **لا ارتباط حصري بمورّد** — بدّل المزوّدين بحرية. ترتّب أداة الاختيار المقيّمة كل مزوّد عبر 7 أبعاد (ملاءمة المهمة، جودة المخرجات، التحكم، الموثوقية، كفاءة التكلفة، زمن الاستجابة، الاستمرارية) وتختار الأنسب تلقائيًا.
- **بوابات جودة (quality gates) بمستوى الإنتاج** — فرض وعود التسليم يمنع التصيير الذي يبدو كعرض شرائح، والتحقق قبل التركيب يلتقط الخطط المعطلة قبل إهدار وقت وحدة المعالجة الرسومية، والمراجعة الذاتية الإلزامية بعد التصيير (ffprobe + استخراج الإطارات + تحليل الصوت) تضمن عدم عرض الوكيل لمخرجات رديئة. يُسجّل كل اختيار لمزوّد، وقرار نمط، وخيار احتياطي في سجل قرارات قابل للتدقيق.
- **حوكمة الميزانية مدمجة** — تقدير التكلفة قبل التنفيذ، حدود للإنفاق، عتبات موافقة لكل إجراء. لا فواتير مفاجئة.

---

## كيف يعمل

يستخدم OpenMontage **بنية معمارية تضع الوكيل في المقام الأول**. لا يوجد منسّق برمجي. مساعدك البرمجي بالذكاء الاصطناعي هو المنسّق.

</div>

```
You: "Make an explainer video about how black holes form"
 |
 v
Agent reads pipeline manifest (YAML) -- stages, tools, review criteria, success gates
 |
 v
Agent reads stage director skill (Markdown) -- HOW to execute each stage
 |
 v
Agent calls Python tools -- scored provider selection ranks every tool across 7 dimensions
 |
 v
Agent self-reviews using reviewer skill -- schema validation, playbook compliance, quality checks
 |
 v
Agent checkpoints state (JSON) -- resumable, with decision log and cost snapshot
 |
 v
Agent presents for your approval -- you stay in control at every creative decision
 |
 v
Pre-compose validation gate -- delivery promise, slideshow risk, renderer governance
 |
 v
Render (Remotion or FFmpeg) -- composition engine matched to visual grammar
 |
 v
Post-render self-review -- ffprobe, frame extraction, audio analysis, promise verification
 |
 v
Final video output -- only if self-review passes
```

<div dir="rtl">

**توفر Python الأدوات والحفظ.** جميع القرارات الإبداعية، ومنطق التنسيق، ومعايير المراجعة، ومعايير الجودة موجودة في ملفات تعليمات قابلة للقراءة (ملفات YAML + مهارات Markdown) يمكنك فحصها وتخصيصها. يُسجّل كل قرار مع البدائل التي تم النظر فيها، ودرجات الثقة، والتبرير وراء كل اختيار.

---

## البنية المعمارية

</div>

```
OpenMontage/
├── tools/              # 100+ registered production tools (the agent's hands)
│   ├── video/          # 20+ generation providers + compose, stitch, trim
│   ├── audio/          # 10+ speech providers + music, mixing, enhancement
│   ├── graphics/       # 15+ image providers + diagrams, code snippets, math
│   ├── enhancement/    # Upscale, bg remove, face enhance, color grade
│   ├── analysis/       # Transcription, scene detect, frame sampling
│   ├── avatar/         # Talking head, lip sync
│   └── subtitle/       # SRT/VTT generation
│
├── pipeline_defs/      # YAML pipeline manifests (the agent's playbook)
├── skills/             # Markdown skill files (the agent's knowledge)
│   ├── pipelines/      # Per-pipeline stage director skills
│   ├── creative/       # Creative technique skills
│   ├── core/           # Core tool skills
│   └── meta/           # Reviewer, checkpoint protocol
│
├── schemas/            # 20+ JSON Schemas (contract validation)
├── styles/             # Visual style playbooks (YAML)
├── remotion-composer/  # React/Remotion video composition engine
├── lib/                # Core infrastructure (config, checkpoints, pipeline loader)
└── tests/              # Contract tests, QA integration tests, eval harness
```

<div dir="rtl">

### معمارية المعرفة على ثلاث طبقات

</div>

```
Layer 1: tools/ + pipeline_defs/     "What exists" — executable capabilities + orchestration
Layer 2: skills/                     "How to use it" — OpenMontage conventions and quality bars
Layer 3: .agents/skills/             "How it works" — external technology knowledge packs
```

<div dir="rtl">

تُعلن كل أداة عن المهارات في الطبقة 3 التي تعتمد عليها. يقرأ الوكيل الطبقة 1 لمعرفة ما هو متاح، والطبقة 2 لمعرفة كيفية الاستخدام الذي يفضّله OpenMontage، والطبقة 3 للحصول على معرفة تقنية عميقة عند الحاجة.

---

## المزوّدون المدعومون

> **دليل الإعداد الكامل مع الأسعار والباقات المجانية:** [`docs/PROVIDERS.md`](docs/PROVIDERS.md)

<details>
<summary><strong>توليد الفيديو — أكثر من 20 مزوّدًا</strong></summary>

| المزوّد | النوع | ملاحظات |
|----------|------|-------|
| **Kling (fal.ai)** | واجهة برمجة تطبيقات سحابية | جودة عالية، وسريع عبر بوابة fal.ai |
| **Kling Official** | واجهة برمجة تطبيقات سحابية | واجهة برمجة تطبيقات مباشرة رسمية مع مزوّد منفصل باسم `kling_official` |
| **Atlas Cloud** | واجهة برمجة تطبيقات سحابية | بوابة موحّدة لـ Seedance، وMiniMax، وHunyuan، ونماذج متعددة الوسائط أخرى |
| **Seedance 2.0 (Volcengine Ark)** | واجهة برمجة تطبيقات سحابية | واجهة برمجة تطبيقات مباشرة رسمية مع مزوّد منفصل باسم `seedance_ark` |
| **Seedance 2.5 / 2.0** | واجهة برمجة تطبيقات سحابية | مسارات عمل فيديو موجهة بالنص والصورة والمرجع عبر البوابات المدعومة |
| **Gemini Omni Flash** | واجهة برمجة تطبيقات سحابية | توليد وتحرير فيديو متعدد الوسائط حواري |
| **Runway Gen-4** | واجهة برمجة تطبيقات سحابية | جودة سينمائية، Gen-3 Alpha Turbo / Gen-4 Turbo / Gen-4 Aleph |
| **Google Veo 3.1** | واجهة برمجة تطبيقات سحابية | فيديو سينمائي متميّز عبر Google GenAI أو fal.ai |
| **Grok Imagine Video** | واجهة برمجة تطبيقات سحابية | توليد قوي للفيديو من صور مرجعية، وتوليد مقاطع قصيرة من xAI مباشرةً |
| **Higgsfield** | واجهة برمجة تطبيقات سحابية | منسّق متعدد النماذج مع Soul ID لضمان اتساق الشخصيات |
| **MiniMax / H3** | واجهة برمجة تطبيقات سحابية | توليد فعّال من حيث التكلفة، بما في ذلك مسارات عمل H3 الموجهة بالنص والصورة والمرجع |
| **HeyGen** | واجهة برمجة تطبيقات سحابية | بوابة متعددة النماذج |
| **WAN 2.1 / 2.2** | وحدة معالجة رسومات محلية | نسخ محلية مجانية بالإضافة إلى مسارات عمل ComfyUI المسرَّعة |
| **Hunyuan** | وحدة معالجة رسومات محلية | مجاني، جودة عالية |
| **CogVideo** | وحدة معالجة رسومات محلية | مجاني، نسخ بحجم 2B و5B |
| **LTX-Video** | وحدة معالجة رسومات محلية / Modal | مجاني محليًا، أو سحابة ذاتية الاستضافة |
| **Pexels** | مكتبة جاهزة (stock) | لقطات جاهزة مجانية |
| **Pixabay** | مكتبة جاهزة (stock) | لقطات جاهزة مجانية |
| **Wikimedia Commons** | مكتبة جاهزة (stock) | لقطات جاهزة مجانية/مفتوحة وفيديو أرشيفي |

</details>

<details>
<summary><strong>توليد الصور — أكثر من 15 مزوّدًا</strong></summary>

| المزوّد | النوع | ملاحظات |
|----------|------|-------|
| **FLUX** | واجهة برمجة تطبيقات سحابية | جودة رائدة في المجال |
| **Google Imagen** | واجهة برمجة تطبيقات سحابية | Imagen 4 — جودة عالية، نسب أبعاد متعددة |
| **Grok Imagine Image** | واجهة برمجة تطبيقات سحابية | تعديلات صور قوية، نقل الأسلوب، وتركيب صور متعددة |
| **GPT Image 2** | واجهة برمجة تطبيقات سحابية | نموذج الصور من OpenAI |
| **Seedream 5.0** | واجهة برمجة تطبيقات سحابية | تحويل النص إلى صورة بدقة عالية وتحرير الصور عبر البوابات المدعومة |
| **Nano Banana 2** | واجهة برمجة تطبيقات سحابية | توليد وتحرير صور متعدد الوسائط |
| **Atlas Cloud** | واجهة برمجة تطبيقات سحابية | وصول موحّد إلى عائلات نماذج توليد الصور المتعددة |
| **Recraft** | واجهة برمجة تطبيقات سحابية | توليد يركّز على التصميم |
| **Kling Official** | واجهة برمجة تطبيقات سحابية | واجهة برمجة تطبيقات مباشرة رسمية لتوليد صور Kling ومسارات العمل المرجعية |
| **Local Diffusion** | وحدة معالجة رسومات محلية | Stable Diffusion، مجاني |
| **Pexels** | مكتبة جاهزة (stock) | صور جاهزة مجانية |
| **Pixabay** | مكتبة جاهزة (stock) | صور جاهزة مجانية |
| **Unsplash** | مكتبة جاهزة (stock) | صور جاهزة مجانية |
| **ManimCE** | محلي | رسوم متحركة رياضية |

</details>

<details>
<summary><strong>التحويل من نص إلى كلام — أكثر من 10 مزوّدين</strong></summary>

| المزوّد | النوع | ملاحظات |
|----------|------|-------|
| **ElevenLabs** | واجهة برمجة تطبيقات سحابية | جودة صوت متميّزة |
| **Google TTS** | واجهة برمجة تطبيقات سحابية | أكثر من 700 صوت، وأكثر من 50 لغة — الأفضل للترجمة والتوطين |
| **Kling Official TTS** | واجهة برمجة تطبيقات سحابية | تعليق صوتي رسمي من Kling عند معرفة `voice_id` |
| **OpenAI TTS** | واجهة برمجة تطبيقات سحابية | سريع، ميسور التكلفة |
| **Piper** | محلي | مجاني تمامًا، يعمل دون اتصال |
| **Azure Speech** | واجهة برمجة تطبيقات سحابية | خدمات كلام متعددة اللغات سريعة |
| **DashScope / Doubao / Fish Audio** | واجهة برمجة تطبيقات سحابية | خيارات صوتية إضافية متعددة اللغات ومعبّرة |

</details>

<details>
<summary><strong>الموسيقى، الصوت، وما بعد الإنتاج</strong></summary>

**الموسيقى والصوت:**

| المزوّد | النوع | ملاحظات |
|----------|------|-------|
| **Suno AI** | واجهة برمجة تطبيقات سحابية | توليد أغنية كاملة بالغناء والكلمات، بأي نوع موسيقي. حتى 8 دقائق. |
| **ElevenLabs Music** | واجهة برمجة تطبيقات سحابية | توليد موسيقى بالذكاء الاصطناعي |
| **ElevenLabs SFX** | واجهة برمجة تطبيقات سحابية | توليد مؤثرات صوتية |

**ما بعد الإنتاج (متاح دائمًا، مجاني دائمًا):**

| الأداة | ما تفعله |
|------|-------------|
| **FFmpeg** | تركيب الفيديو، الترميز، حرق الترجمات، دمج الصوت |
| **Video Stitch** | تجميع مقاطع متعددة، تلاشٍ متبادل، صورة داخل صورة، تخطيطات مكانية |
| **Video Trimmer** | قص واستخراج بدقة |
| **Audio Mixer** | مزج متعدد المسارات، خفض مستوى الصوت، تلاشٍ |
| **Audio Enhance** | تقليل الضوضاء، تطبيع |
| **Color Grade** | تدريج لوني قائم على LUT |
| **Subtitle Gen** | توليد SRT/VTT من الطوابع الزمنية |

**التحسين:**

| الأداة | ما تفعله |
|------|-------------|
| **Upscale** | تكبير الصور/الفيديو باستخدام Real-ESRGAN |
| **Background Remove** | إزالة الخلفية باستخدام rembg / U2Net |
| **Face Enhance** | تحسين جودة الوجه |
| **Face Restore** | استعادة الوجه باستخدام CodeFormer / GFPGAN |

**التحليل:**

| الأداة | ما تفعله |
|------|-------------|
| **Transcriber** | تحويل الكلام إلى نص باستخدام WhisperX مع طوابع زمنية على مستوى الكلمة |
| **Scene Detect** | كشف حدود المشاهد تلقائيًا |
| **Frame Sampler** | استخراج إطارات ذكي |
| **Video Understand** | تحليل بصري-لغوي باستخدام CLIP/BLIP-2 |

**الأفاتار ومزامنة الشفاه:**

| الأداة | ما تفعله |
|------|-------------|
| **Talking Head** | تحريك الأفاتار باستخدام SadTalker / MuseTalk |
| **Lip Sync** | مزامنة شفاه مدفوعة بالصوت باستخدام Wav2Lip |
| **Kling Avatar** | توليد مقدّم أفاتار سحابي رسمي من Kling |
| **Kling Lip Sync** | مزامنة شفاه سحابية رسمية من Kling مع تحديد الوجه صراحةً |

**التركيب والتصيير:**

| المحرّك | النوع | ما يفعله |
|--------|------|-------------|
| **Remotion** | محلي (Node.js) | فيديو برمجي قائم على React — مشاهد صور بحركة نابضية (spring)، كشف إحصاءات، عناوين أقسام، بطاقات رئيسية، ترجمات بأسلوب TikTok كلمة بكلمة، انتقالات مشاهد (تلاشٍ/انزلاق/مسح/قلب)، خطوط Google، صوت بمنحنيات تلاشٍ، وتركيب أفاتار TalkingHead. **عند عدم تكوين مزوّدي توليد فيديو، يولّد الوكيل صورًا ثابتة ويحوّلها Remotion إلى فيديو متحرك بالكامل.** |
| **HyperFrames** | محلي (Node.js ≥ 22) | فيديو برمجي HTML/CSS/GSAP — طباعة حركية، ترويج منتجات، مقاطع إطلاق، موشن جرافيك مخصّص، كتل جاهزة من السجل (registry) (رسوم بيانية للبيانات، طبقات حبيبات، انتقالات شيدر)، مسارات عمل من الموقع إلى الفيديو، وتحريك شخصيات SVG مزوّدة بهيكل تحريك (rig). يُستهلك عبر `npx hyperframes`؛ لا حاجة إلى نسخ مستودع أحادي (monorepo). |
| **FFmpeg** | محلي | تجميع الفيديو الأساسي، الترميز، حرق الترجمات، دمج الصوت، التدريج اللوني |

تُختار بيئة التصيير عند الاقتراح (`render_runtime`) وتُثبَّت عبر `edit_decisions`. التبديلات الصامتة بين بيئات التصيير تُعدّ انتهاكًا للحوكمة — راجع `skills/core/hyperframes.md`.

</details>

---

## نظام الأسلوب

تُعرّف أدلة الأسلوب اللغة البصرية لإنتاجاتك:

| دليل الأسلوب | الأنسب لـ |
|----------|----------|
| **Clean Professional** (احترافي نظيف) | مؤسسي، تعليمي، SaaS |
| **Flat Motion Graphics** (موشن جرافيك مسطّح) | وسائل التواصل الاجتماعي، TikTok، الشركات الناشئة |
| **Minimalist Diagram** (مخطط مبسّط) | تحليلات تقنية معمّقة، معماريات |

تتحكّم أدلة الأسلوب في الطباعة، ولوحات الألوان، وأنماط الحركة، وملفات تعريف الصوت، وقواعد الجودة. يقرأ الوكيل دليل الأسلوب ويطبّقه بشكل متّسق عبر جميع الأصول المولّدة.

---

## ملفات تعريف المخرجات للمنصّات

ملفات تعريف تصيير مدمجة لكل من المنصّات الكبرى:

| ملف التعريف | الدقّة | نسبة العرض إلى الارتفاع |
|---------|-----------|--------------|
| YouTube أفقي | 1920x1080 | 16:9 |
| YouTube 4K | 3840x2160 | 16:9 |
| YouTube Shorts | 1080x1920 | 9:16 |
| Instagram Reels | 1080x1920 | 9:16 |
| Instagram Feed | 1080x1080 | 1:1 |
| TikTok | 1080x1920 | 9:16 |
| LinkedIn | 1920x1080 | 16:9 |
| سينمائي | 2560x1080 | 21:9 |

---

## حوكمة الإنتاج

يتعامل OpenMontage مع إنتاج الفيديو كهندسة حقيقية — مع بوابات جودة، وسجلات تدقيق، وإنفاذ في كل مرحلة.

### بوابات الجودة

- **بوابات الموافقة البشرية مُنفّذة، لا مقترحة** — الاقتراح، والسيناريو، وخطة المشهد، والأصول المولّدة، والنشر، جميعها تتوقّف بانتظار موافقتك. يرفض كاتب نقطة الحفظ وسم مرحلة خاضعة لبوابة بأنها "مكتملة" دون موافقة مسجّلة، وتُؤرشف كل نقطة حفظ مُستبدلة بحيث تبقى سجلات التدقيق (بما في ذلك انتقالات البوابات) صامدة أمام التعديلات. تتم المراجعة بصريًا على [لوحة Backlot](#شاهد-الأمر-يحدث--لوحة-القصة-الحية-في-backlot).
- **التحقق قبل التركيب** — يمنع التصيير إذا خُرق وعد التسليم (مثلًا، فيديو "يعتمد على الحركة" 80% منه صور ثابتة)، أو كان مؤشر خطر عرض الشرائح حرجًا، أو كانت عائلة المُصيّر مفقودة. يكشف الخطط المعطّلة قبل إهدار وقت وحدة المعالجة الرسومية.
- **المراجعة الذاتية بعد التصيير** — بعد كل تصيير، تشغّل بيئة التشغيل فحص ffprobe، وتستخرج إطارات من 4 مواضع للتحقق من الإطارات السوداء والتراكبات المعطّلة، وتحلّل مستويات الصوت للكشف عن الصمت والتشويه، وتتحقق من احترام وعد التسليم، وتفحص وجود الترجمات. إذا فشلت المراجعة، لا يُعرض الفيديو.
- **تقييم خطر عرض الشرائح** — تحليل بستة أبعاد (التكرار، العناصر البصرية الزخرفية، الحركة الضعيفة، نية اللقطة، الاعتماد المفرط على الطباعة، الادعاءات السينمائية غير المدعومة) يمنع مخرجات "عرض شرائح متحرّك".
- **فحص وسائط المصدر** — عندما يقدّم المستخدمون لقطاتهم الخاصة، يستكشف النظام كل ملف (الدقّة، المُرمّز، قنوات الصوت، المدة) ويحدّد ما يترتب عليها في التخطيط قبل اتخاذ أي قرار إبداعي. لا اختلاق للمحتوى من أسماء الملفات.

### اختيار المزوّد المُقيَّم

يمرّ كل اختيار أداة (توليد فيديو، توليد صور، تحويل النص إلى كلام، موسيقى) عبر محرّك تقييم من 7 أبعاد: ملاءمة المهمة (30%)، جودة المخرجات (20%)، ميزات التحكّم (15%)، الموثوقية (15%)، كفاءة التكلفة (10%)، زمن الاستجابة (5%)، الاستمرارية (5%). يُسجَّل المزوّد الفائز ودرجته في سجل القرار مع جميع البدائل التي نُظر فيها.

تُطبّع أدوات الاختيار سياق الموجز الفضفاض قبل التقييم. إذا كان الوكيل لا يعرف إلا شيئًا مثل "فيديو قصير متحرّك بأسلوب Pixar مع اتساق الشخصيات"، توسّع أداة الاختيار ذلك إلى نوايا وإشارات أسلوبية ملائمة لمحرّك التقييم بدلًا من طلب `task_context` مُشكّل مسبقًا بشكل مثالي.

تُبرز مخرجات أداة الاختيار أيضًا `agent_skills` للمزوّد المختار، بحيث يستطيع الوكيل قراءة مهارة المزوّد في الطبقة 3 الصحيحة فورًا قبل كتابة الموجّهات.

### سجل تدقيق القرارات

يُسجَّل كل قرار إبداعي وتقني كبير — اختيار المزوّد، اختيار الأسلوب/دليل الأسلوب، المسار الموسيقي، اختيار الصوت، عائلة المُصيّر، أي لجوء إلى بديل أو إلى خيار أدنى — مع البدائل التي نُظر فيها، ودرجات الثقة، والتبرير. يستمر سجل القرار التراكمي عبر جميع المراحل بحيث يمكنك تتبّع سبب مظهر المخرجات بدقة.

### تحكّمات الميزانية

- **تقدير** قبل التنفيذ — راجع التكلفة المتوقّعة
- **حجز** الميزانية — تجميد المبلغ قبل الاستدعاء
- **تسوية** بعد التنفيذ — تسجيل الإنفاق الفعلي
- **أوضاع قابلة للتخصيص** — `observe` (تتبّع فقط)، `warn` (تسجيل التجاوزات)، `cap` (حد أقصى صارم)
- **موافقة لكل إجراء** — توقّف للتأكيد فوق عتبة (الافتراضي: 0.50 دولار)
- **حد أقصى للميزانية الإجمالية** — الافتراضي 10 دولارات، قابل للتخصيص بالكامل

لا فواتير مفاجئة. يخبرك الوكيل بالتكلفة قبل الإنفاق.

---

## توافق الوكلاء

يعمل OpenMontage مع أي مساعد برمجة بالذكاء الاصطناعي قادر على قراءة الملفات وتنفيذ Python. ويتضمن المستودع ملفات تعليمات مخصّصة لـ:

| المنصّة | ملف الإعداد |
|----------|------------|
| **Claude Code** | `CLAUDE.md` |
| **Cursor** | `CURSOR.md` + &lrm;`.cursor/rules/`&lrm; |
| **GitHub Copilot** | `COPILOT.md` + &lrm;`.github/copilot-instructions.md` |
| **Codex** | `CODEX.md` |
| **Windsurf** | &lrm;`.windsurfrules` |

تُحيل جميع ملفات المنصّات إلى `AGENT_GUIDE.md` المشترك (دليل التشغيل وعقد الوكيل) و`PROJECT_CONTEXT.md` (مرجع المعمارية).

> **قريبًا:** دعم نماذج اللغة المحلية عبر **Ollama** و**LM Studio** — شغّل خط الإنتاج الكامل دون أي نموذج لغة سحابي.

---

## المساهمة

[دليل المراجعة](docs/PR_REVIEW_GUIDE.md) · [دليل الوكيل](AGENT_GUIDE.md)

صُمِّم OpenMontage ليُوسَّع. المساهمتان الأكثر شيوعًا:

### إضافة أداة جديدة

1. أنشئ ملف Python في مجلد فرعي مناسب من `tools/`&lrm;
2. اشتقّ من `BaseTool` ونفّذ عقد الأداة
3. يكتشفه السجل تلقائيًا — لا حاجة للتسجيل اليدوي
4. أضف ملف مهارة إذا احتاجت الأداة إلى إرشادات استخدام

### إضافة خط إنتاج جديد

1. أنشئ بيان YAML في `pipeline_defs/`&lrm;
2. أنشئ مهارات إخراج المراحل في `skills/pipelines/<your-pipeline>/`&lrm;
3. أشِر إلى الأدوات الموجودة — أو أضف أدوات جديدة إذا لزم

راجع `docs/ARCHITECTURE.md` للمرجع التقني الكامل، و`docs/PROVIDERS.md` لدليل المزوّدين الكامل (الإعداد، التسعير، الباقات المجانية)، و`AGENT_GUIDE.md` لعقد الوكيل.

### انضم إلى المجتمع

نستخدم [GitHub Discussions](https://github.com/calesthio/OpenMontage/discussions) لمشاركة الأعمال والأفكار:

- &rlm;**[Show and Tell](https://github.com/calesthio/OpenMontage/discussions/categories/show-and-tell)** — شارك فيديوهات صنعتها، أو موجّهات نجحت، أو سير عمل إبداعي اكتشفته
- **[أفكار](https://github.com/calesthio/OpenMontage/discussions/categories/ideas)** — اقترح خطوط إنتاج، أدوات، أدلة أسلوب، أو تكاملات جديدة
- **[أسئلة وأجوبة](https://github.com/calesthio/OpenMontage/discussions/categories/q-a)** — اطرح أسئلة حول الإعداد، خطوط الإنتاج، أو استكشاف الأخطاء

هل أنجزت شيئًا مثيرًا للاهتمام؟ شاركه في قسم Show and Tell — يسعدنا أن نرى ما تبنيه.

---

## التواصل

للحصول على التحديثات والإصدارات وملاحظات البناء من خلف الكواليس، تابع [&lrm;@calesthioailabs](https://x.com/calesthioailabs).

للأخطاء والطلبات الخاصة بالميزات ومناقشات سير العمل، استخدم [GitHub Issues](https://github.com/calesthio/OpenMontage/issues) و[GitHub Discussions](https://github.com/calesthio/OpenMontage/discussions) لضمان بقاء كل شيء مرئيًا وقابلًا للتنفيذ.

---

## الاختبار

</div>

```bash
# Run contract tests (no API keys needed)
make test-contracts

# Run all tests
make test
```

<div dir="rtl">

---

## تاريخ النجوم

<a href="https://star-history.dera.page/#OpenMontageInc/OpenMontage&type=date&legend=top-left">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://star-history.dera.page/svg?repos=OpenMontageInc/OpenMontage&type=date&theme=dark&legend=top-left" />
    <source media="(prefers-color-scheme: light)" srcset="https://star-history.dera.page/svg?repos=OpenMontageInc/OpenMontage&type=date&legend=top-left" />
    <img alt="مخطط تاريخ النجوم" src="https://star-history.dera.page/svg?repos=OpenMontageInc/OpenMontage&type=date&legend=top-left" />
  </picture>
</a>

---

## الترخيص

&rlm;[GNU AGPLv3](LICENSE)

---

&rlm;**OpenMontage** — فيديو بمعايير إنتاجية مع فرض جودة حقيقي، بإشراف مساعدك الذكي.

إذا بدا لك هذا المشروع مفيدًا، فستكون النجمة ⭐ ذات معنى كبير حقًا — فهي تساعد الآخرين على اكتشافه أيضًا.

إذا كنت ترغب في الذهاب أبعد من ذلك، [ارعَ المشروع](https://github.com/sponsors/calesthio) — OpenMontage يُبنى في الليالي وعطلات نهاية الأسبوع، ودعمك يجعل ذلك مستدامًا.

</div>
