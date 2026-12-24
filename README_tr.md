[English](README.md) | [Português (Brasil)](README_pt-BR.md) | [Español](README_es.md) | [简体中文](README_zh-CN.md) | **Türkçe**

> İngilizce [README](README.md) dosyasının çevirisidir; tek yetkili kaynak İngilizce sürümdür. İkisi arasında fark olursa İngilizce sürüm geçerlidir.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/monty-dark.svg">
    <img src="assets/monty-light.svg" alt="Monty the Clapper — OpenMontage'ın resmi maskotu" width="200">
  </picture>
</p>

<p align="center"><sub><em>Monty the Clapper — OpenMontage'ın resmi maskotu</em></sub></p>

<h1 align="center">OpenMontage</h1>

<p align="center"><strong>İlk açık kaynaklı, ajan tabanlı (agentic) video prodüksiyon sistemi.</strong></p>

<p align="center">
  <a href="https://openmontage.video"><img src="https://img.shields.io/badge/Website-openmontage.video-d14a28?style=for-the-badge" alt="openmontage.video"></a>
</p>

<p align="center">
  <a href="https://openmontage.video/#download">Studio'yu İndir</a> &nbsp;·&nbsp;
  <a href="#neler-üretebilir-veya-düzenleyebilirsiniz">Örnekler</a> &nbsp;·&nbsp;
  <a href="#hızlı-başlangıç">Kendin Kur</a> &nbsp;·&nbsp;
  <a href="#bu-komutları-deneyin">Örnek İstemler</a> &nbsp;·&nbsp;
  <a href="#üretim-hatları-pipelines">Üretim Hatları</a> &nbsp;·&nbsp;
  <a href="docs/PROVIDERS.md">Sağlayıcılar</a> &nbsp;·&nbsp;
  <a href="#nasıl-çalışır">Nasıl Çalışır?</a>
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-AGPLv3-blue.svg" alt="Lisans"></a>
</p>

<p align="center">
  <a href="https://github.com/trending">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset=".github/assets/repo-of-the-day-dark.svg">
      <img alt="🏆 GitHub Trending'de Günün 1 Numaralı Deposu" src=".github/assets/repo-of-the-day-light.svg" height="60">
    </picture>
  </a>
</p>

<p align="center"><strong>Geliştirmeyi Takip Edin</strong></p>

<p align="center">
  <a href="https://www.youtube.com/@OpenMontage"><img src="https://img.shields.io/badge/YouTube-%40OpenMontage-FF0000?style=for-the-badge&logo=youtube&logoColor=white" alt="YouTube"></a>
  <a href="https://www.instagram.com/openmontageinc/"><img src="https://img.shields.io/badge/Instagram-%40openmontageinc-E4405F?style=for-the-badge&logo=instagram&logoColor=white" alt="Instagram @openmontageinc"></a>
  <a href="https://x.com/calesthioailabs"><img src="https://img.shields.io/badge/X-%40calesthioailabs-111111?style=for-the-badge&logo=x&logoColor=white" alt="X"></a>
  <a href="https://github.com/calesthio/OpenMontage/discussions"><img src="https://img.shields.io/badge/Community-GitHub%20Discussions-0b1220?style=for-the-badge&logo=github&logoColor=white" alt="GitHub Discussions"></a>
</p>

---

Yapay zeka kodlama asistanınızı tam kapsamlı bir video prodüksiyon stüdyosuna dönüştürün. Ne istediğinizi doğal dille anlatın — ajanınız araştırma, senaryo yazımı, varlık üretimi, kurgu ve final kompozisyonu baştan sona yönetsin.

Başlamanın en kolay yolu masaüstü uygulamamız **[OpenMontage Studio](https://openmontage.video/)**. Açık kaynak projeyi kendiniz kurmayı mı tercih ediyorsunuz? [Hızlı Başlangıç](#hızlı-başlangıç) adımlarını izleyin.

## Neler Üretebilir veya Düzenleyebilirsiniz?

<table>
  <tr>
    <td align="center" valign="top" width="33%"><strong>Sinematik çekimler</strong><video src="https://github.com/user-attachments/assets/ab604493-4a7c-4d84-86b5-3d11afe96b3b" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>Motion graphics</strong><video src="https://github.com/user-attachments/assets/a46da26d-c674-42c8-a810-7fece8d8aca6" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>İmkansız tek planlar</strong><video src="https://github.com/user-attachments/assets/10170b14-20e3-462d-b51a-7271acf831d7" controls></video></td>
  </tr>
  <tr>
    <td align="center" valign="top" width="33%"><strong>Oyun reklamları</strong><video src="https://github.com/user-attachments/assets/149888d5-757e-4a3b-bc5f-5a0feedf3062" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>Marka tanıtımları</strong><video src="https://github.com/user-attachments/assets/7c3c3e03-ccb4-4792-a6b6-be33fe7a6431" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>Ürün demoları</strong><video src="https://github.com/user-attachments/assets/0f748599-fa06-499f-b55c-94024dc0f5af" controls></video></td>
  </tr>
  <tr>
    <td align="center" valign="top" width="33%"><strong>3B dünyalar</strong><video src="https://github.com/user-attachments/assets/d7b3b382-cde7-49c1-b45e-19717e8d98c8" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>El çizimi anime</strong><video src="https://github.com/user-attachments/assets/8d09066d-b78d-4ae8-a05a-6ee84c84bc63" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>Doküman anlatımları</strong><video src="https://github.com/user-attachments/assets/e458d5d8-eb90-4547-898c-918d98e74b09" controls></video></td>
  </tr>
  <tr>
    <td align="center" valign="top" width="33%"><strong>Yapay zeka sunucuları</strong><video src="https://github.com/user-attachments/assets/a0e1df6f-b37f-4d12-9fe1-cccdb1bb2c72" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>UGC reklamları</strong><video src="https://github.com/user-attachments/assets/04324bc0-6503-45a9-aa07-68fab4ac241a" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>Kısa animasyonlar</strong><video src="https://github.com/user-attachments/assets/ac2d159a-919f-483a-a6d2-a9244e5103d9" controls></video></td>
  </tr>
  <tr>
    <td align="center" valign="top" width="33%"><strong>Ürün animasyonu</strong><video src="https://github.com/user-attachments/assets/76e08458-5745-4799-98de-401f63da9ca0" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>Reklam filmleri</strong><video src="https://github.com/user-attachments/assets/ebe40abb-c7e0-42e1-8468-f5e1f43bf842" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>Referans reklamlar</strong><video src="https://github.com/user-attachments/assets/56782d7a-26a2-4c8a-846f-aa7f152b2c02" controls></video></td>
  </tr>
  <tr>
    <td align="center" valign="top" width="33%"><strong>Uygulama ekranları</strong><video src="https://github.com/user-attachments/assets/c3d91696-a982-42d8-9dde-83bc1fa0dd25" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>Renk paletleri</strong><video src="https://github.com/user-attachments/assets/2c7cfa54-3d0d-4669-af7e-e484f953cbff" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>Ekran takibi</strong><video src="https://github.com/user-attachments/assets/c8c75ff6-a5ba-44e6-9107-05ba714290a8" controls></video></td>
  </tr>
  <tr>
    <td align="center" valign="top" width="33%"><strong>Renk düzenleme (Color grading)</strong><video src="https://github.com/user-attachments/assets/8051e57a-1cb5-45bf-8701-9c9ea68009ed" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>Yeniden renklendirme</strong><video src="https://github.com/user-attachments/assets/3d11d676-e049-43d6-af7b-91c8d7dc0f5e" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>Arka plan değişimi</strong><video src="https://github.com/user-attachments/assets/b666efe8-538d-45b8-b37f-ae0ae1686ca2" controls></video></td>
  </tr>
  <tr>
    <td align="center" valign="top" width="33%"><strong>Karakter değişimi</strong><video src="https://github.com/user-attachments/assets/a72cf26a-7323-4377-92a2-84914cd7dbe3" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>Fotoğraf dekupe</strong><video src="https://github.com/user-attachments/assets/dad4f445-775a-4b25-8dcf-9991a69f5583" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>Çözünürlük yükseltme (Upscaling)</strong><video src="https://github.com/user-attachments/assets/2229b4e8-f2eb-4751-8c0c-89a2eb537cf9" controls></video></td>
  </tr>
  <tr>
    <td align="center" valign="top" width="33%"><strong>Sıkı kurgular</strong><video src="https://github.com/user-attachments/assets/6ba8c8de-843c-4325-9e2a-1877fabffac3" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>Ritim kesimleri (Beat cuts)</strong><video src="https://github.com/user-attachments/assets/0fdbea9b-2931-4f0e-8819-d2e6138eca4f" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>Çok kameralı podcast'ler</strong><video src="https://github.com/user-attachments/assets/1e267df2-f520-424a-b3b7-c1d88f025cd3" controls></video></td>
  </tr>
  <tr>
    <td align="center" valign="top" width="33%"><strong>Dikey kadrajlama</strong><video src="https://github.com/user-attachments/assets/2a7a35c9-938e-47c9-b6d8-e9529495ae26" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>Stabilizasyon</strong><video src="https://github.com/user-attachments/assets/2a6b8232-0c8e-4da0-8598-9a3c66e3705f" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>Stilli altyazılar</strong><video src="https://github.com/user-attachments/assets/482e7ea4-b036-40d2-ab8e-3802a1ed120d" controls></video></td>
  </tr>
  <tr>
    <td align="center" valign="top" width="33%"><strong>Ses tasarımı</strong><video src="https://github.com/user-attachments/assets/fc1e8011-738e-4170-86fe-89823c2f846a" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>Şarkı süresi uyarlama</strong><video src="https://github.com/user-attachments/assets/5aa6fa9f-c01f-4739-b364-87de81cba82f" controls></video></td>
    <td align="center" valign="top" width="33%"><strong>Dublaj</strong><video src="https://github.com/user-attachments/assets/757b8288-803b-47bd-b5f7-e1a6db49cb7f" controls></video></td>
  </tr>
</table>

<p align="center">
  Yeni videoları yayınlandıkça görmek için <a href="https://www.youtube.com/@OpenMontage?sub_confirmation=1"><strong>YouTube'da @OpenMontage kanalına abone olun</strong></a> — her video, kendinizin de yeniden üretebilmesi için tam istemi, üretim hattını, kullanılan araçları ve maliyeti içerir.
</p>

---

## Zaten Sevdiğiniz Bir Videodan Başlayın

Bir referans videodan başlamak çoğu zaman boş bir istemle başlamaktan çok daha hızlıdır.

OpenMontage bir **YouTube videosu, Short, Reel, TikTok veya yerel klip** ile başlayıp bunu sağlam bir prodüksiyon planına dönüştürebilir:

1. **Bir referans video yapıştırın**
2. **Ajan transkripti, tempoyu, sahneleri, ana kareleri ve stili analiz eder**
3. **Tam üretime geçmeden önce 2-3 farklılaştırılmış konsept, gerçekçi bir araç yolu, maliyet tahmini ve önizleme örneği alırsınız**

```text
"Çok beğendiğim bir YouTube Short'u var. Buna benzer ama kuantum bilgisayarları anlatan bir video yap."
```

Karşılığında rastgele bir istem yığını değil, şunları alırsınız:

- **Referanstan neyi koruduğu:** tempo, kanca (hook) stili, yapı, ton
- **Neyi değiştirdiği:** konu, görsel yaklaşım, bakış açısı, anlatım tarzı
- **Ne kadara mal olacağı:** varlık üretimi başlamadan önce hedef sürenize göre maliyet
- **Gerçekte nasıl görüneceği:** şu an elinizdeki araçlarla ortaya çıkacak sonuç

**Claude Code, Cursor, Copilot, Windsurf, Codex** — dosya okuyup kod çalıştırabilen her yapay zeka kodlama asistanıyla çalışır.

---

## Canlı İzleyin — Backlot Canlı Storyboard

Sohbet penceresi ajanın ne *söylediğini* gösterir. **Backlot ise prodüksiyonun gerçekte ne yaptığını gösterir** — üretim hattı çalıştıkça kendiliğinden dolan yerel bir pano. Aşamalar tek tek aydınlanır, senaryo bir film sayfası gibi yerleşir, varlıklar üretilirken sahne kartları canlanır ve her sağlayıcı kararı ile harcanan her kuruş ekranda görünür.

Bir prodüksiyon başladığında ajan panoyu sizin için otomatik olarak açar. Ek kurulum veya raporlama gerekmez — pano her şeyi üretim hattının zaten yazdığı proje dosyalarından okur.

<p align="center"><img src="docs/images/backlot/board-live.png" alt="Backlot canlı pano — varlıklar üretiliyor" width="920"></p>

**Storyboard artık gerçek bir onay kapısıdır.** Varlık üretimi sahne sahne bir kontrol tablosunda duraklar — çekimler, istemler, varlık başına maliyet, kalite puanları — böylece görselleri render sonrasında geç kalmadan, *render öncesinde* onaylarsınız:

<p align="center"><img src="docs/images/backlot/storyboard.png" alt="Backlot storyboard — çekimler ve render'lar" width="920"></p>

Yaratıcı onay kapıları siz yanıt verene kadar bekler. Pano neyin neden beklediğini gösterir; siz sohbette yanıt verirsiniz:

<p align="center"><img src="docs/images/backlot/script-gate.png" alt="Backlot senaryo onay kapısı — onay bekliyor" width="920"></p>

Makinenizdeki tüm prodüksiyonlar canlı olarak kütüphanede listelenir:

<p align="center"><img src="docs/images/backlot/library.png" alt="Backlot kütüphanesi" width="920"></p>

```bash
python -m backlot open                  # kütüphane — diskteki tüm projeler
python -m backlot open <project-id>     # tek bir prodüksiyonun canlı panosu
python scripts/backlot_simulate_run.py  # henüz prodüksiyon yok mu? simüle edilmiş bir akışı canlı izleyin
```

Üretim bittiğinde **▶ REPLAY RUN** düğmesine basın — tüm prodüksiyon zaman damgalarından baştan sona kaydırılabilir şekilde tekrar oynatılır. Ayrıntılar için [`backlot/README.md`](backlot/README.md) dosyasına bakın.

---

## Hızlı Başlangıç

### Gereksinimler

- **Python 3.10+** — [python.org](https://www.python.org/downloads/)
- **FFmpeg** — `brew install ffmpeg` / `sudo apt install ffmpeg` / [ffmpeg.org](https://ffmpeg.org/download.html)
- **Node.js** — 22.x (22.23.4+), 24.x (24.22.1+) veya 26.x (26.12.1+) hattında yamalanmış bir sürüm; `.node-version` 22.23.4 sürümünü seçer — [nodejs.org](https://nodejs.org/)
- **Bir yapay zeka kodlama asistanı** — Claude Code, Cursor, Copilot, Windsurf veya Codex

### Kurulum ve Çalıştırma

```bash
git clone https://github.com/calesthio/OpenMontage.git
cd OpenMontage
make setup
```

Projeyi yapay zeka kodlama asistanınızda açın ve ne istediğinizi söyleyin:

```text
"Yapay sinir ağlarının nasıl öğrendiğini anlatan 60 saniyelik animasyonlu bir açıklayıcı video yap"
```

Ya da gerçek görüntülerle ilerlemek isterseniz:

```text
"Yağmur altında şehir hayatını anlatan 75 saniyelik bir belgesel montajı yap. Yalnızca gerçek görüntüler kullan, dış ses olmasın, hüzünlü bir ton ve müzik olsun."
```

Hepsi bu kadar. Ajan konunuzu canlı web aramasıyla araştırır, görseller üretir, seslendirme yönlendirmesiyle senaryoyu yazıp seslendirir, telifsiz arka plan müziği bulur, kelime düzeyinde altyazıları gömer ve final videoyu render eder. Size sunmadan önce sistem çok noktalı bir öz denetim çalıştırır — ffprobe doğrulaması, kare örneklemesi, ses seviyesi analizi, teslim sözü doğrulaması ve altyazı kontrolleri. Her sağlayıcı seçimi 7 boyutta puanlanır ve denetlenebilir karar günlüğüne kaydedilir. Her yaratıcı karar onayınıza sunulur.

> **`make` yok mu?** macOS/Linux: `python3 -m venv .venv && source .venv/bin/activate && python -m pip install 'pip>=26.2.2' && python -m pip install -r requirements.txt && cd remotion-composer && npm install && cd .. && python -m pip install piper-tts && cp .env.example .env`
>
> Windows PowerShell: `py -3 -m venv .venv; .\.venv\Scripts\Activate.ps1; python -m pip install 'pip>=26.2.2'; python -m pip install -r requirements.txt; cd remotion-composer; npm install; cd ..; python -m pip install piper-tts; Copy-Item .env.example .env`
>
> **Windows:** `npm install` komutu `ERR_INVALID_ARG_TYPE` hatasıyla başarısız olursa yerine `npx --yes npm install` kullanın.

Mevcut kurulumlar için: proje ortamını etkinleştirip `python -m pip install --upgrade 'pip>=26.2.2' 'certifi>=2026.10.19'` komutunu çalıştırın ve uzun süreli Python süreçlerini yeniden başlatın. Bu sürümler, [eMudhra ara CA ihlali](https://emudhra.we-have-a-problem.com/) için hem uygulama CA paketini hem de pip'in kendi dahili CA deposunu günceller. İşletim sisteminizin güven deposunu da güncelleyin: pip sistem sertifikalarını da kullanabilir ve özel CA paketleri ayrı bakım gerektirir. `make install` ve `make install-dev` sonraki kurulumlarda bu minimum Python paket sürümlerini zorunlu tutar.

### Bunu Okuyan Bir OpenClaw Ajanıysanız Tebrikler: Muhtemelen Turing Testini Geçtiniz

Bu depo ajan tabanlı çalışma için tasarlanmıştır. OpenClaw tarzı bir ajansanız hızlıca üretken olmanın en kısa yolu:

1. **Önce sözleşmeyi okuyun**
   [`AGENT_GUIDE.md`](AGENT_GUIDE.md) ile başlayın, ardından [`PROJECT_CONTEXT.md`](PROJECT_CONTEXT.md) dosyasını okuyun.
2. **Üretim iş akışını doğaçlama yapmayın**
   OpenMontage üretim hattı (pipeline) odaklıdır. Gerçek iş `pipeline_defs/`, `skills/pipelines/` altındaki aşama yönetmeni yetenekleri ve kayıt defteri üzerinden araç keşfi ile yürütülür.
3. **Gerçek yetenek kapsamını kontrol edin**
   Şu komutları çalıştırın:
   ```bash
   python -c "from tools.tool_registry import registry; import json; registry.discover(); print(json.dumps(registry.support_envelope(), indent=2))"
   python -c "from tools.tool_registry import registry; import json; registry.discover(); print(json.dumps(registry.provider_menu(), indent=2))"
   ```
4. **Her video isteğini bir üretim hattı seçimi problemi olarak ele alın**
   Önce doğru hattı seçin, ardından manifest dosyasını okuyun, sonra aşama yeteneğini okuyun ve araçları kullanın.

### API Anahtarları Ekleyin (isteğe bağlı — daha fazla anahtar = daha fazla araç)

```bash
# .env — her anahtar isteğe bağlıdır, elinizde olanları ekleyin

# Görsel + video geçidi:
FAL_KEY=your-key               # FLUX görselleri + Google Veo, Kling, MiniMax video + Recraft görselleri
ATLASCLOUD_API_KEY=your-key    # Atlas Cloud — Seedream/Nano Banana/GPT Image + Kling/Seedance/Hailuo video

# Kling resmi doğrudan API:
KLING_API_KEY=your-key         # Resmi Kling video, görsel, TTS, avatar, dudak senkronizasyonu
KLING_API_BASE_URL=            # İsteğe bağlı; varsayılan Singapur API uç noktası

# Ücretsiz stok medya:
PEXELS_API_KEY=your-key        # Ücretsiz stok video ve görseller
PIXABAY_API_KEY=your-key       # Ücretsiz stok video ve görseller
UNSPLASH_ACCESS_KEY=your-key   # Ücretsiz stok görseller

# Müzik:
SUNO_API_KEY=your-key          # Her türde tam şarkılar ve enstrümantaller

# Ses ve görseller:
ELEVENLABS_API_KEY=your-key    # Premium TTS, yapay zeka müziği, ses efektleri
OPENAI_API_KEY=your-key        # OpenAI TTS, GPT Image 2 görselleri
XAI_API_KEY=your-key           # xAI Grok görsel düzenleme/üretimi + Grok video üretimi
GOOGLE_API_KEY=your-key        # Google Imagen görselleri, Google TTS (700+ ses)

# Diğer video sağlayıcıları:
ARK_API_KEY=your-key           # Volcengine Ark doğrudan — Seedance 2.0 Standard/Fast/Mini
HEYGEN_API_KEY=your-key        # HeyGen — tek geçit üzerinden VEO, Sora, Runway, Kling
RUNWAY_API_KEY=your-key        # Runway Gen-4 doğrudan
```

<details>
<summary><strong>GPU'nuz mu var? Ücretsiz yerel video üretimini açın</strong></summary>

```bash
make install-gpu

# Ardından .env dosyasına ekleyin:
VIDEO_GEN_LOCAL_ENABLED=true
VIDEO_GEN_LOCAL_MODEL=wan2.2-ti2v-5b  # veya wan2.1-1.3b, wan2.1-14b, hunyuan-1.5, ltx2-local, cogvideo-5b
```

</details>

---

## Sıfır API Anahtarıyla Neler Elde Edersiniz?

Gerçek videolar üretmek için ücretli API anahtarlarına ihtiyacınız yok. `make setup` kutudan çıktığı anda şunları sunar:

| Yetenek | Ücretsiz Araç | Ne Yapar? |
|---------|---------------|-----------|
| **Seslendirme** | Piper TTS | Ücretsiz çevrimdışı metinden sese (TTS) — gerçekçi insan seslendirmesi |
| **Açık görüntüler** | Archive.org + NASA + Wikimedia Commons | Ücretsiz/açık arşiv görüntüleri, eğitim medyası ve belgesel dokusu |
| **Ek stok medya** | Pexels + Unsplash + Pixabay | Ücretsiz stok video/görseller (geliştirici anahtarları ücretsiz alınabilir) |
| **Kompozisyon (React)** | Remotion | React tabanlı render — yay animasyonlu görsel sahneleri, metin kartları, istatistik kartları, grafikler, TikTok tarzı kelime bazlı altyazılar, TalkingHead |
| **Kompozisyon (HTML/GSAP)** | HyperFrames | HTML/CSS/GSAP render — kinetik tipografi, ürün tanıtımları, lansman videoları, `registry blocks`, web sitesinden videoya, iskeletli SVG karakter animasyonu |
| **Post-prodüksiyon** | FFmpeg | Kodlama, altyazı gömme, ses miksajı, renk düzenleme |
| **Altyazılar** | Dahili | Kelime düzeyinde zamanlamalı otomatik altyazılar |

OpenMontage teklif aşamasında Remotion ve HyperFrames arasında seçim yapar (`render_runtime` olarak kilitlenir). Veri odaklı açıklayıcı videolar ve mevcut React sahne yığınını kullanan işler için varsayılan Remotion'dır; HTML + GSAP olarak doğal ifade edilen yoğun motion graphics işleri (ve `character-animation` hattının SVG/GSAP iskelet çıktısı) için varsayılan HyperFrames'tir. Tam karar matrisi için `skills/core/hyperframes.md` dosyasına bakın.

**Ücretsiz üretim yolları:**

- **Görsel tabanlı video:** Piper senaryonuzu seslendirir, görseller sahneleri oluşturur ve Remotion bunları akıcı bir kurguya dönüştürür.
- **Yerel karakter animasyonu:** SVG iskeletleri, poz kütüphaneleri, GSAP zaman çizelgeleri ve HyperFrames çizgi karakter animasyonunu `projects/<project-name>/renders/final.mp4` olarak render eder.
- **Gerçek görüntülü video:** Belgesel montaj hattı Archive.org, NASA, Wikimedia Commons ve isteğe bağlı ücretsiz anahtarlı Pexels/Unsplash kaynaklarından CLIP ile aranabilir bir koleksiyon oluşturur ve gerçek hareketli görüntüleri kurgulayıp bitmiş videoya dönüştürür.

Gerçek görüntülü yolu istiyorsanız bir **belgesel montajı (documentary montage)**, **ton şiiri** veya **stok görüntü kolajı** isteyin ve açıkça **yalnızca gerçek görüntüler kullan (use real footage only)** deyin.

---

## Bu Komutları Deneyin

Kurulumdan sonra bunlardan herhangi birini yapay zeka kodlama asistanınıza yapıştırın. Her biri tam bir prodüksiyon hattı çalıştırır.

### Referans videodan başlayın

> "Çok sevdiğim bir YouTube Short'u var. Buna benzer ama lise öğrencileri için CRISPR'ı anlatan bir video yap."

> "Bu Reel'i analiz et ve kendi ürün lansmanım için üretebileceğim 3 özgün varyasyon öner."

> "Bu videodaki tempo ve kancayı sevdim. Aynı enerjiyi koru ama kara delikleri anlatan 45 saniyelik bir açıklayıcı videoya dönüştür."

### Sıfır API anahtarıyla

> "Gökyüzünün neden mavi olduğunu anlatan 45 saniyelik animasyonlu bir açıklayıcı video yap"

> "İnternetin tarihini anlatan, seslendirmeli ve altyazılı 60 saniyelik bir video oluştur"

> "Dünya genelinde kahve tüketimi hakkında veri odaklı bir açıklayıcı video yap"

### Ücretsiz gerçek görüntülü belgesel yolu

> "Sabah 4'te bir şehrin nasıl hissettirdiğini anlatan 90 saniyelik bir belgesel montajı yap. Yalnızca gerçek görüntüler kullan, dış ses olmasın, hüzünlü ton."

> "1950'lerin tüketici iyimserliği üzerine Adam Curtis tarzı 60 saniyelik bir arşiv kolajı oluştur. Archive.org ve Wikimedia görüntülerini tercih et."

> "Yağmurda eve dönüş temalı rüyamsı bir montaj kurgula, yalnızca gerçek stok görüntüler kullan. Müzik olsun, dış ses olmasın."

### Görsel/video sağlayıcısı tanımlıysa (~$0.15–$1.50)

> "Altın saatte bulutların arasında süzülen büyülü bir kütüphanenin Ghibli tarzında 30 saniyelik animasyon videosunu oluştur"

> "Biyolüminesans mercanlar ve antik kalıntılarla dolu su altı tapınağının anime tarzında 30 saniyelik animasyonunu yap"

> "Yapay zeka üretimi görseller kullanarak CRISPR gen düzenlemesinin nasıl çalıştığını anlatan animasyonlu bir açıklayıcı video oluştur"

> "AquaPulse adlı kurgusal bir akıllı su şişesi için ürün lansman tanıtımı yap"

### Tam kurulumla (~$1–$3)

> "Bir bilim kurgu konsepti için 30 saniyelik sinematik fragman oluştur: insanlık 1000 yıl gelecekten bir uyarı alıyor"

> "Ortaokul öğrencileri için eğlenceli bir anlatıcı sesi ve özel müzikle kuantum bilgisayarları anlatan 90 saniyelik animasyonlu bir açıklayıcı video yap"

Daha fazlası için beklenen maliyetler ve çıktı örnekleriyle test edilmiş istemlerin yer aldığı **[Prompt Gallery](PROMPT_GALLERY.md)** dosyasına bakın veya sıfır anahtarlı demo videoları anında render etmek için `make demo` çalıştırın.

---

## Üretim Hatları (Pipelines)

Her üretim hattı, fikirden bitmiş videoya kadar eksiksiz bir prodüksiyon iş akışıdır.

| Üretim Hattı | Ne Üretir? | En Uygun Kullanım |
|--------------|------------|-------------------|
| **Animated Explainer** | Araştırma, seslendirme, görseller ve müzik içeren yapay zeka destekli açıklayıcı video | Eğitim içerikleri, rehberler, konu anlatımları |
| **Animation** | Motion graphics, kinetik tipografi, animasyonlu sekanslar | Sosyal medya, ürün demoları, soyut kavramlar |
| **Avatar Spokesperson** | Avatar tabanlı sunucu videoları | Kurumsal iletişim, eğitim, duyurular |
| **Cinematic** | Fragman, teaser ve atmosfer odaklı kurgular | Marka filmleri, tanıtımlar, promosyon içerikleri |
| **Clip Factory** | Tek bir uzun kaynaktan sıralanmış kısa video klipleri paketi | Uzun içerikleri sosyal medyaya dönüştürme |
| **Documentary Montage** | Ücretsiz stok ve açık arşivlerden (Pexels, Archive.org, NASA, Wikimedia, Unsplash) CLIP ile indekslenmiş tematik montaj | Video denemeleri, atmosfer videoları, ücretli video API'si olmadan gerçek görüntülü kurgular |
| **Hybrid** | Kaynak görüntüler + yapay zeka destekli yardımcı görseller | Mevcut görüntüleri grafiklerle zenginleştirme |
| **Localization & Dub** | Mevcut videoyu çevirme, altyazılama ve dublajlama | Çok dilli yayın ve dağıtım |
| **Podcast Repurpose** | Podcast öne çıkanlarından video üretimi | Podcast pazarlaması, odyogram videoları |
| **Screen Demo** | Cilalı yazılım ekran kayıtları ve ürün gezintileri | Ürün demoları, eğitimler, dokümantasyon |
| **Talking Head** | Görüntü odaklı konuşmacı videoları | Sunumlar, vlog'lar, röportajlar |

Her üretim hattı aynı yapılandırılmış akışı izler:

```text
research -> proposal -> script -> scene_plan -> assets -> edit -> compose
```

Her aşamanın kendine ait bir **yönetmen yeteneği (director skill)** vardır — ajana o aşamayı tam olarak nasıl yürüteceğini öğreten bir Markdown talimat dosyası. Ajan yeteneği okur, araçları çağırır, öz denetim yapar, durumu kaydeder (checkpoint) ve yaratıcı karar noktalarında sizden onay ister.

> **Web araştırması birinci sınıf bir aşamadır.** Tek bir kelime senaryo yazmadan önce ajan YouTube, Reddit, Hacker News, haber siteleri ve akademik kaynaklarda arama yapar. Veri noktalarını, izleyici sorularını, trend açıları ve görsel referansları toplar — ardından hepsini yapılandırılmış bir araştırma özetinde kaynak gösterir. Videolarınız uydurma bilgilere değil, gerçek ve güncel verilere dayanır.

---

## Neden OpenMontage?

Çoğu yapay zeka video aracı tek bir istemden tek bir klip verir. OpenMontage ise gerçek bir prodüksiyon ekibinin izlediği yapılandırılmış süreci yapay zeka ajanınızla otomatikleştiren **uçtan uca bir prodüksiyon hattı** sunar.

Çoğu "ücretsiz yapay zeka videosu" çözümü aslında sabit görselleri hareketlendirmekle sınırlıdır. OpenMontage bunu da yapabilir; ancak buna ek olarak ücretsiz/açık kaynaklardan çekilmiş **gerçek görüntülerle**, anlamsal olarak sıralanmış, bilinçli kurgulanmış ve düzgün bir zaman çizelgesinde render edilmiş videolar da oluşturabilir.

Kendi konuşmacı (talking-head) çekimlerinizi kurgulayın. Sıfırdan tamamen animasyonlu bir açıklayıcı video üretin. 2 saatlik bir podcast'i onlarca sosyal medya klibine bölün. İçeriğinizi 10 dile çevirip dublajlayın. Stok görüntüler ve yapay zeka sahneleriyle sinematik bir marka tanıtımı oluşturun. **Bir prodüksiyon ekibinin yapabildiği her şeyi OpenMontage orkestre edebilir.**

- **10+ prodüksiyon hattı** — açıklayıcı videolar, konuşmacı videoları, ekran demoları, sinematik fragmanlar, animasyonlar, podcast'ler, yerelleştirme, belgesel montajları, karakter animasyonu ve daha fazlası
- **100+ prodüksiyon aracı** — video üretimi, görsel oluşturma, metinden sese, müzik, ses miksajı, altyazı, görüntü iyileştirme ve analiz
- **60+ sağlayıcı entegrasyonu** — tek bir puanlı seçim katmanı altında bulut API'leri, yerel modeller, stok kütüphaneleri, açık arşivler ve render motorları
- **700+ ajan yeteneği ve prodüksiyon bilgi dosyası** — ajana her aracı bir uzman gibi kullanmayı öğreten aşama yönetmenleri, yaratıcı teknikler, kalite kontrol listeleri ve derin teknoloji bilgi paketleri
- **Referans odaklı üretim** — beğendiğiniz bir videoyu yapıştırın; ajan sıfırdan kusursuz istem yazmaya zorlamak yerine sağlam ve farklılaştırılmış bir prodüksiyon planı çıkarsın
- **Ücretli video modelleri olmadan gerçek görüntülü belgesel üretimi** — yalnızca görsel üzerinde Ken Burns efekti değil, ücretsiz/açık hareketli görüntülerden gerçek kurgulanmış videolar
- **Dahili canlı web araştırması** — ajan senaryoya başlamadan önce YouTube, Reddit, haber siteleri ve akademik kaynaklarda 15-25+ arama yaparak videonuzu güncel verilerle temellendirir
- **Hem ücretsiz/yerel HEM bulut sağlayıcılar** — her yetenek premium API'lerin yanında açık kaynaklı yerel alternatifleri de destekler. Elinizde ne varsa onu kullanın.
- **Sağlayıcı bağımlılığı yok (No vendor lock-in)** — sağlayıcıları özgürce değiştirin. Puanlı seçici her sağlayıcıyı 7 boyutta (görev uyumu, çıktı kalitesi, kontrol, güvenilirlik, maliyet verimliliği, gecikme, tutarlılık) değerlendirip en uygun olanı otomatik seçer.
- **Prodüksiyon seviyesinde kalite kapıları** — teslim sözü denetimi slayt gösterisine benzeyen render'ları engeller, kompozisyon öncesi doğrulama GPU zamanı harcamadan bozuk planları yakalar ve zorunlu render sonrası öz denetim (ffprobe + kare çıkarma + ses analizi) ajanın bozuk çıktı sunmamasını sağlar. Her sağlayıcı seçimi, stil kararı ve geri dönüş denetlenebilir karar günlüğüne kaydedilir.
- **Dahili bütçe yönetimi** — çalıştırmadan önce maliyet tahmini, harcama tavanları, işlem başı onay eşikleri. Sürpriz faturalar yok.

---

## Nasıl Çalışır?

OpenMontage **ajan-öncelikli (agent-first) bir mimari** kullanır. Ayrı bir kod orkestratörü yoktur. Yapay zeka kodlama asistanınız doğrudan orkestratörün kendisidir.

```text
Siz: "Kara deliklerin nasıl oluştuğunu anlatan bir açıklayıcı video yap"
 |
 v
Ajan üretim hattı manifestini (YAML) okur -- aşamalar, araçlar, inceleme ölçütleri, başarı kapıları
 |
 v
Ajan aşama yönetmeni yeteneğini (Markdown) okur -- her aşamanın NASIL yürütüleceği
 |
 v
Ajan Python araçlarını çağırır -- puanlı sağlayıcı seçimi her aracı 7 boyutta sıralar
 |
 v
Ajan denetleyici yeteneğiyle öz denetim yapar -- şema doğrulaması, stil uyumu, kalite kontrolleri
 |
 v
Ajan durumu kaydeder (JSON) -- kaldığı yerden devam edilebilir, karar günlüğü ve maliyet özetiyle
 |
 v
Ajan onayınıza sunar -- her yaratıcı kararda kontrol sizde kalır
 |
 v
Kompozisyon öncesi doğrulama kapısı -- teslim sözü, slayt gösterisi riski, render motoru yönetimi
 |
 v
Render (Remotion veya FFmpeg) -- görsel dile uygun kompozisyon motoru
 |
 v
Render sonrası öz denetim -- ffprobe, kare çıkarma, ses analizi, teslim sözü doğrulaması
 |
 v
Final video çıktısı -- yalnızca öz denetimden geçerse sunulur
```

**Python araçları ve kalıcılığı sağlar.** Tüm yaratıcı kararlar, orkestrasyon mantığı, inceleme ölçütleri ve kalite standartları inceleyip özelleştirebileceğiniz okunabilir talimat dosyalarında (YAML manifestleri + Markdown yetenekleri) yaşar. Her karar, değerlendirilen alternatifler, güven puanları ve gerekçesiyle birlikte günlüğe kaydedilir.

---

## Mimari

```text
OpenMontage/
├── tools/              # 100+ kayıtlı prodüksiyon aracı (ajanın elleri)
│   ├── video/          # 20+ üretim sağlayıcısı + kompozisyon, birleştirme, kırpma
│   ├── audio/          # 10+ seslendirme sağlayıcısı + müzik, miksaj, iyileştirme
│   ├── graphics/       # 15+ görsel sağlayıcısı + diyagramlar, kod parçacıkları, matematik
│   ├── enhancement/    # Çözünürlük yükseltme, arka plan kaldırma, yüz iyileştirme, renk düzenleme
│   ├── analysis/       # Transkripsiyon, sahne algılama, kare örnekleme
│   ├── avatar/         # Talking head, dudak senkronizasyonu
│   └── subtitle/       # SRT/VTT üretimi
│
├── pipeline_defs/      # YAML üretim hattı manifestleri (ajanın oyun planı)
├── skills/             # Markdown yetenek dosyaları (ajanın bilgisi)
│   ├── pipelines/      # Hat bazlı aşama yönetmeni yetenekleri
│   ├── creative/       # Yaratıcı teknik yetenekleri
│   ├── core/           # Temel araç yetenekleri
│   └── meta/           # Denetleyici, checkpoint protokolü
│
├── schemas/            # 20+ JSON Şeması (sözleşme doğrulaması)
├── styles/             # Görsel stil rehberleri (YAML)
├── remotion-composer/  # React/Remotion video kompozisyon motoru
├── lib/                # Çekirdek altyapı (yapılandırma, checkpoint'ler, hat yükleyici)
└── tests/              # Sözleşme testleri, QA entegrasyon testleri, değerlendirme çatısı
```

### Üç Katmanlı Bilgi Mimarisi

```text
Katman 1: tools/ + pipeline_defs/    "Ne var?"        — çalıştırılabilir yetenekler + orkestrasyon
Katman 2: skills/                    "Nasıl kullanılır?" — OpenMontage kuralları ve kalite çıtası
Katman 3: .agents/skills/            "Nasıl çalışır?"  — harici teknoloji bilgi paketleri
```

Her araç hangi Katman 3 yeteneklerine dayandığını bildirir. Ajan mevcut araçları görmek için Katman 1'i, OpenMontage'ın bunları nasıl kullanmak istediğini görmek için Katman 2'yi ve gerektiğinde derin teknik bilgi için Katman 3'ü okur.

---

## Desteklenen Sağlayıcılar

> **Fiyatlandırma ve ücretsiz katmanlarla tam kurulum rehberi:** [`docs/PROVIDERS.md`](docs/PROVIDERS.md)

<details>
<summary><strong>Video Üretimi — 20+ sağlayıcı</strong></summary>

| Sağlayıcı | Tür | Notlar |
|-----------|-----|--------|
| **Kling (fal.ai)** | Bulut API | fal.ai geçidi üzerinden yüksek kalite, hızlı |
| **Kling Official** | Bulut API | Ayrı `kling_official` sağlayıcısı ile resmi doğrudan API |
| **Atlas Cloud** | Bulut API | Seedance, MiniMax, Hunyuan ve diğer çok modlu modeller için birleşik geçit |
| **Seedance 2.0 (Volcengine Ark)** | Bulut API | Ayrı `seedance_ark` sağlayıcısı ile resmi doğrudan API |
| **Seedance 2.5 / 2.0** | Bulut API | Desteklenen geçitler üzerinden metin, görsel ve referans odaklı video iş akışları |
| **Gemini Omni Flash** | Bulut API | Etkileşimli çok modlu video üretimi ve düzenleme |
| **Runway Gen-4** | Bulut API | Sinematik kalite, Gen-3 Alpha Turbo / Gen-4 Turbo / Gen-4 Aleph |
| **Google Veo 3.1** | Bulut API | Google GenAI veya fal.ai üzerinden premium sinematik video |
| **Grok Imagine Video** | Bulut API | Güçlü referans görselli video ve xAI’ye özgü kısa video üretimi |
| **Higgsfield** | Bulut API | Karakter tutarlılığı için Soul ID destekli çoklu model orkestratörü |
| **MiniMax / H3** | Bulut API | Metin, görsel ve referans odaklı H3 iş akışlarıyla uygun maliyetli üretim |
| **HeyGen** | Bulut API | Çoklu model geçidi |
| **WAN 2.1 / 2.2** | Yerel GPU | Ücretsiz yerel sürümler ve hızlandırılmış ComfyUI iş akışları |
| **Hunyuan** | Yerel GPU | Ücretsiz, yüksek kalite |
| **CogVideo** | Yerel GPU | Ücretsiz, 2B ve 5B sürümleri |
| **LTX-Video** | Yerel GPU / Modal | Yerelde ücretsiz veya kendi barındırdığınız bulutta |
| **Pexels** | Stok | Ücretsiz stok görüntüler |
| **Pixabay** | Stok | Ücretsiz stok görüntüler |
| **Wikimedia Commons** | Stok | Ücretsiz/açık stok ve arşiv videoları |

</details>

<details>
<summary><strong>Görsel Üretimi — 15+ sağlayıcı</strong></summary>

| Sağlayıcı | Tür | Notlar |
|-----------|-----|--------|
| **FLUX** | Bulut API | Son teknoloji kalite |
| **Google Imagen** | Bulut API | Imagen 4 — yüksek kalite, çoklu en-boy oranları |
| **Grok Imagine Image** | Bulut API | Güçlü görsel düzenleme, stil aktarımı ve çoklu görsel birleştirme |
| **GPT Image 2** | Bulut API | OpenAI'ın görsel modeli |
| **Seedream 5.0** | Bulut API | Desteklenen geçitler üzerinden yüksek sadakatli metinden görsele ve düzenleme |
| **Nano Banana 2** | Bulut API | Çok modlu görsel üretimi ve düzenleme |
| **Atlas Cloud** | Bulut API | Birden fazla görsel üretim model ailesine birleşik erişim |
| **Recraft** | Bulut API | Tasarım odaklı görsel üretimi |
| **Kling Official** | Bulut API | Kling görsel üretimi ve referans iş akışları için resmi doğrudan API |
| **Local Diffusion** | Yerel GPU | Stable Diffusion, ücretsiz |
| **Pexels** | Stok | Ücretsiz stok görseller |
| **Pixabay** | Stok | Ücretsiz stok görseller |
| **Unsplash** | Stok | Ücretsiz stok görseller |
| **ManimCE** | Yerel | Matematiksel animasyonlar |

</details>

<details>
<summary><strong>Metinden Sese (TTS) — 10+ sağlayıcı</strong></summary>

| Sağlayıcı | Tür | Notlar |
|-----------|-----|--------|
| **ElevenLabs** | Bulut API | Premium ses kalitesi |
| **Google TTS** | Bulut API | 700+ ses, 50+ dil — yerelleştirme için en iyisi |
| **Kling Official TTS** | Bulut API | Bilinen bir `voice_id` ile resmi Kling seslendirmesi |
| **OpenAI TTS** | Bulut API | Hızlı, uygun maliyetli |
| **Piper** | Yerel | Tamamen ücretsiz, çevrimdışı |
| **Azure Speech** | Bulut API | Hızlı çok dilli konuşma servisleri |
| **DashScope / Doubao / Fish Audio** | Bulut API | Ek çok dilli ve etkileyici ses seçenekleri |

</details>

<details>
<summary><strong>Müzik, Ses ve Post-Prodüksiyon</strong></summary>

**Müzik ve Ses:**

| Sağlayıcı | Tür | Notlar |
|-----------|-----|--------|
| **Suno AI** | Bulut API | Her türde vokalli ve sözlü tam şarkı üretimi (8 dakikaya kadar) |
| **ElevenLabs Music** | Bulut API | Yapay zeka müzik üretimi |
| **ElevenLabs SFX** | Bulut API | Ses efekti üretimi |

**Post-Prodüksiyon (her zaman mevcut, her zaman ücretsiz):**

| Araç | Ne Yapar? |
|------|-----------|
| **FFmpeg** | Video kompozisyonu, kodlama, altyazı gömme, ses birleştirme |
| **Video Stitch** | Çoklu klip birleştirme, geçişler, resim içinde resim, uzamsal yerleşimler |
| **Video Trimmer** | Hassas kesme ve çıkarma |
| **Audio Mixer** | Çok kanallı miksaj, ses bastırma (ducking), geçişler |
| **Audio Enhance** | Gürültü azaltma, normalizasyon |
| **Color Grade** | LUT tabanlı renk düzenleme |
| **Subtitle Gen** | Zaman damgalarından SRT/VTT üretimi |

**İyileştirme:**

| Araç | Ne Yapar? |
|------|-----------|
| **Upscale** | Real-ESRGAN görsel/video çözünürlük yükseltme |
| **Background Remove** | rembg / U2Net arka plan kaldırma |
| **Face Enhance** | Yüz kalitesi iyileştirme |
| **Face Restore** | CodeFormer / GFPGAN yüz onarma |

**Analiz:**

| Araç | Ne Yapar? |
|------|-----------|
| **Transcriber** | Kelime düzeyinde zaman damgalı WhisperX konuşmadan metne |
| **Scene Detect** | Otomatik sahne sınırı algılama |
| **Frame Sampler** | Akıllı kare çıkarma |
| **Video Understand** | CLIP/BLIP-2 görsel-dil analizi |

**Avatar ve Dudak Senkronizasyonu:**

| Araç | Ne Yapar? |
|------|-----------|
| **Talking Head** | SadTalker / MuseTalk avatar animasyonu |
| **Lip Sync** | Wav2Lip ses odaklı dudak senkronizasyonu |
| **Kling Avatar** | Resmi Kling bulut avatar sunucu üretimi |
| **Kling Lip Sync** | Açık yüz seçimiyle resmi Kling bulut dudak senkronizasyonu |

**Kompozisyon ve Render:**

| Motor | Tür | Ne Yapar? |
|-------|-----|-----------|
| **Remotion** | Yerel (Node.js) | React tabanlı programatik video — yay animasyonlu görsel sahneleri, istatistik gösterimleri, bölüm başlıkları, ana kartlar, TikTok tarzı kelime bazlı altyazılar, sahne geçişleri (fade/slide/wipe/flip), Google Fonts, eğrili ses geçişleri ve TalkingHead avatar kompozisyonu. **Hiç video üretim sağlayıcısı tanımlı değilse ajan durağan görseller üretir ve Remotion bunları tam animasyonlu videoya dönüştürür.** |
| **HyperFrames** | Yerel (Node.js ≥ 22) | HTML/CSS/GSAP programatik video — kinetik tipografi, ürün tanıtımları, lansman videoları, özel motion graphics, `registry blocks` (veri grafikleri, gren katmanları, shader geçişleri), web sitesinden videoya iş akışları ve iskeletli SVG karakter animasyonu. `npx hyperframes` ile çalışır; monorepo klonlamaya gerek yoktur. |
| **FFmpeg** | Yerel | Temel video birleştirme, kodlama, altyazı gömme, ses birleştirme, renk düzenleme |

Render motoru teklif aşamasında seçilir (`render_runtime`) ve `edit_decisions` boyunca kilitlenir. Motorlar arasında sessiz geçiş yapmak yönetişim ihlalidir — bkz. `skills/core/hyperframes.md`.

</details>

---

## Stil Sistemi

Stil rehberleri (playbooks) prodüksiyonlarınızın görsel dilini tanımlar:

| Stil Rehberi | En Uygun Kullanım |
|--------------|-------------------|
| **Clean Professional** | Kurumsal, eğitim, SaaS |
| **Flat Motion Graphics** | Sosyal medya, TikTok, girişimler |
| **Minimalist Diagram** | Teknik derin incelemeler, mimari |

Stil rehberleri tipografiyi, renk paletlerini, hareket stillerini, ses profillerini ve kalite kurallarını kontrol eder. Ajan rehberi okur ve üretilen tüm varlıklara tutarlı biçimde uygular.

---

## Platform Çıktı Profilleri

Tüm büyük platformlar için dahili render profilleri:

| Profil | Çözünürlük | En-Boy Oranı |
|--------|------------|--------------|
| YouTube Landscape | 1920x1080 | 16:9 |
| YouTube 4K | 3840x2160 | 16:9 |
| YouTube Shorts | 1080x1920 | 9:16 |
| Instagram Reels | 1080x1920 | 9:16 |
| Instagram Feed | 1080x1080 | 1:1 |
| TikTok | 1080x1920 | 9:16 |
| LinkedIn | 1920x1080 | 16:9 |
| Cinematic | 2560x1080 | 21:9 |

---

## Prodüksiyon Yönetişimi

OpenMontage video prodüksiyonuna gerçek mühendislik gibi yaklaşır — her aşamada kalite kapıları, denetim izleri ve kurallarla.

### Kalite Kapıları

- **İnsan onay kapıları tavsiye değil zorunludur** — teklif, senaryo, sahne planı, üretilen varlıklar ve yayınlama aşamalarının tümü onayınız için duraklar. Checkpoint yazıcısı kayıtlı onay olmadan "tamamlandı" durumuna geçmeyi reddeder ve üzerine yazılan her checkpoint arşivlenir; böylece tüm denetim izi revizyonlar boyunca korunur. İnceleme görsel olarak [Backlot panosunda](#canlı-izleyin--backlot-canlı-storyboard) yapılır.
- **Kompozisyon öncesi doğrulama** — teslim sözü ihlal edilirse (ör. %80 durağan görselli "hareket odaklı" video), slayt gösterisi risk puanı kritikse veya render motoru eksikse render'ı engeller. GPU zamanı harcamadan bozuk planları yakalar.
- **Render sonrası öz denetim** — her render sonrasında çalışma zamanı ffprobe doğrulaması yapar, siyah kare ve bozuk katman kontrolü için 4 konumdan kare çıkarır, sessizlik ve kırpılma için ses seviyelerini analiz eder, teslim sözünün tutulduğunu doğrular ve altyazı varlığını kontrol eder. Denetim başarısız olursa video sunulmaz.
- **Slayt gösterisi risk puanlaması** — 6 boyutlu analiz (tekrar, süsleme amaçlı görseller, zayıf hareket, çekim amacı, aşırı tipografi kullanımı, desteklenmeyen sinematik iddialar) "animasyonlu PowerPoint" benzeri çıktıları önler.
- **Kaynak medya incelemesi** — kullanıcılar kendi görüntülerini sağladığında sistem tek bir yaratıcı karar bile almadan önce her dosyayı (çözünürlük, kodek, ses kanalları, süre) inceler ve planlama çıkarımları oluşturur. Dosya adlarından içerik uydurulmaz.

### Puanlı Sağlayıcı Seçimi

Her araç seçimi (video üretimi, görsel üretimi, TTS, müzik) 7 boyutlu bir puanlama motorundan geçer: görev uyumu (%30), çıktı kalitesi (%20), kontrol özellikleri (%15), güvenilirlik (%15), maliyet verimliliği (%10), gecikme (%5), tutarlılık (%5). Kazanan sağlayıcı ve puanı, değerlendirilen tüm alternatiflerle birlikte karar günlüğüne kaydedilir.

Seçiciler puanlamadan önce serbest metinli özetleri normalleştirir. Ajan yalnızca "karakter tutarlılığı olan Pixar tarzı kısa animasyon" gibi bir bilgiye sahipse seçici bunu önceden mükemmel biçimlendirilmiş bir `task_context` gerektirmeden puanlayıcıya uygun amaç ve stil sinyallerine dönüştürür.

Seçici çıktıları ayrıca seçilen sağlayıcının `agent_skills` listesini de döndürür; böylece ajan istem yazmadan önce doğru Katman 3 sağlayıcı yeteneğini hemen okuyabilir.

### Karar Denetim İzi

Her büyük yaratıcı ve teknik tercih — sağlayıcı seçimi, stil/rehber seçimi, müzik parçası, ses seçimi, render motoru ailesi, herhangi bir geri dönüş veya kalite düşümü — değerlendirilen alternatifler, güven puanları ve gerekçeyle kaydedilir. Kümülatif karar günlüğü tüm aşamalar boyunca saklanır; böylece çıktının neden öyle göründüğünü tam olarak izleyebilirsiniz.

### Bütçe Kontrolleri

- **Çalıştırmadan önce tahmin** — maliyetin ne olacağını önceden görün
- **Bütçe rezervasyonu** — çağrı öncesi tutarı ayırın
- **Sonrasında mutabakat** — gerçek harcamayı kaydedin
- **Yapılandırılabilir modlar** — `observe` (yalnızca izle), `warn` (aşımları logla), `cap` (kesin limit)
- **İşlem başı onay** — bir eşiğin üzerinde onay için duraklatın (varsayılan: $0.50)
- **Toplam bütçe tavanı** — varsayılan $10, tamamen yapılandırılabilir

Sürpriz faturalar yok. Ajan harcama yapmadan önce ne kadara mal olacağını size söyler.

---

## Ajan Uyumluluğu

OpenMontage dosya okuyabilen ve Python çalıştırabilen her yapay zeka kodlama asistanıyla çalışır. Aşağıdaki platformlar için özel talimat dosyaları dahildir:

| Platform | Yapılandırma Dosyası |
|----------|----------------------|
| **Claude Code** | `CLAUDE.md` |
| **Cursor** | `CURSOR.md` + `.cursor/rules/` |
| **GitHub Copilot** | `COPILOT.md` + `.github/copilot-instructions.md` |
| **Codex** | `CODEX.md` |
| **Windsurf** | `.windsurfrules` |

Tüm platform dosyaları ortak `AGENT_GUIDE.md` (çalışma rehberi ve ajan sözleşmesi) ve `PROJECT_CONTEXT.md` (mimari referans) dosyalarına işaret eder.

> **Yakında:** **Ollama** ve **LM Studio** üzerinden yerel LLM desteği — herhangi bir bulut LLM kullanmadan tam prodüksiyon hattını çalıştırın.

---

## Katkıda Bulunma

[İnceleme Rehberi](docs/PR_REVIEW_GUIDE.md) · [Ajan Rehberi](AGENT_GUIDE.md)

OpenMontage genişletilmek üzere tasarlanmıştır. En yaygın iki katkı türü:

### Yeni Bir Araç Ekleme

1. İlgili `tools/` alt dizininde bir Python dosyası oluşturun
2. `BaseTool` sınıfından türetin ve araç sözleşmesini uygulayın
3. Kayıt defteri aracı otomatik keşfeder — manuel kayıt gerekmez
4. Aracın kullanım rehberine ihtiyacı varsa bir skill dosyası ekleyin

### Yeni Bir Üretim Hattı Ekleme

1. `pipeline_defs/` altında bir YAML manifesti oluşturun
2. `skills/pipelines/<uretim-hattiniz>/` altında aşama yönetmeni yeteneklerini oluşturun
3. Mevcut araçlara referans verin — veya gerekirse yenilerini ekleyin

Tam teknik referans için `docs/ARCHITECTURE.md`, kapsamlı sağlayıcı rehberi (kurulum, fiyatlandırma, ücretsiz katmanlar) için `docs/PROVIDERS.md` ve ajan sözleşmesi için `AGENT_GUIDE.md` dosyalarına bakın.

### Topluluğa Katılın

Çalışmaları ve fikirleri paylaşmak için [GitHub Discussions](https://github.com/calesthio/OpenMontage/discussions) kullanıyoruz:

- **[Show and Tell](https://github.com/calesthio/OpenMontage/discussions/categories/show-and-tell)** — Ürettiğiniz videoları, iyi çalışan istemleri veya keşfettiğiniz yaratıcı iş akışlarını paylaşın
- **[Ideas](https://github.com/calesthio/OpenMontage/discussions/categories/ideas)** — Yeni üretim hatları, araçlar, stil rehberleri veya entegrasyonlar önerin
- **[Q&A](https://github.com/calesthio/OpenMontage/discussions/categories/q-a)** — Kurulum, üretim hatları veya sorun giderme hakkında sorular sorun

Harika bir şey mi ürettiniz? Show and Tell'de paylaşın — neler yaptığınızı görmeyi çok isteriz.

---

## İletişim

Güncellemeler, sürümler ve perde arkası geliştirme notları için [@calesthioailabs](https://x.com/calesthioailabs) hesabını takip edin.

Hatalar, özellik istekleri ve iş akışı tartışmaları için her şeyin görünür ve takip edilebilir kalması adına [GitHub Issues](https://github.com/calesthio/OpenMontage/issues) ve [GitHub Discussions](https://github.com/calesthio/OpenMontage/discussions) kullanın.

---

## Testler

```bash
# Sözleşme testlerini çalıştırın (API anahtarı gerekmez)
make test-contracts

# Tüm testleri çalıştırın
make test
```

---

## Yıldız Geçmişi

<a href="https://star-history.dera.page/#OpenMontageInc/OpenMontage&type=date&legend=top-left">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://star-history.dera.page/svg?repos=OpenMontageInc/OpenMontage&type=date&theme=dark&legend=top-left" />
    <source media="(prefers-color-scheme: light)" srcset="https://star-history.dera.page/svg?repos=OpenMontageInc/OpenMontage&type=date&legend=top-left" />
    <img alt="Yıldız Geçmişi Grafiği" src="https://star-history.dera.page/svg?repos=OpenMontageInc/OpenMontage&type=date&legend=top-left" />
  </picture>
</a>

---

## Lisans

[GNU AGPLv3](LICENSE)

---

**OpenMontage** — Yapay zeka asistanınız tarafından orkestre edilen, gerçek kalite denetimli prodüksiyon düzeyinde video üretimi.

Bu proje işinize yaradıysa bir ⭐ bırakmanız gerçekten çok değerli — başkalarının da keşfetmesine yardımcı olur.

Daha ileri destek olmak isterseniz [projeye sponsor olun](https://github.com/sponsors/calesthio) — OpenMontage geceleri ve hafta sonları geliştiriliyor; desteğiniz bunu sürdürülebilir kılıyor.
