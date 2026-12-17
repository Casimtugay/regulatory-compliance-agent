# Regulatory Compliance Agent — Tasarım Dokümanı

## 1. Amaç ve Neden (Intent & Why)
Bu proje, DeepLearning.AI *Agentic AI* kursunda (Andrew Ng) öğrenilen **task decomposition, reflection, tool use (MCP), multi-agent akışları, evals ve sistematik hata analizi** ilkelerini gerçek, çalışır ve herkesin inceleyebileceği bir GitHub projesiyle somutlaştırmak için geliştirilmektedir.

Sistem, bir ürünün **Avrupa Birliği (AB) pazarına arzı** için uygulanabilecek resmî mevzuatı, madde bazlı yükümlülükleri ve gerekli kanıt/uygunluk belgelerini resmî kaynaklara (EUR-Lex ve Avrupa Komisyonu) dayanarak araştıran çok ajanlı bir prototiptir.

Proje aynı anda iki belgeyi eksiksiz karşılar:
1. **Bireysel Şartname (`RC/01–05`):** Alan kapsamı, `RC-01..RC-06` gereksinimleri, veri sözleşmesi, 10 senaryoluk gold set, kabul testleri (`T01..T06`), `EVALUATION.md`, `traceability.csv` ve `outputs/`.
2. **Ekip Ortak Proje Standardı:** `LangGraph (StateGraph)`, `LangChain`, `MCP client + MCP server`, `FastAPI / Pydantic`, `LangSmith`, `Docker`, `CLAUDE_CODE_NOTES.md` ve ortak klasör yapısı (`app/`, `agents/`, `tools/`, `eval/`, `traces/`, `tests/`).

---

## 2. Hedefler, Kapsam Dışı ve Anti-Hedefler

### Hedefler (Goals)
- **İlk sürüm alan kapsamı:** AB pazarına arz edilecek **alçak gerilim endüstriyel elektrikli ekipmanlar** (referans demo: *400 V endüstriyel elektrik panosu, AB, üretici rolü*).
- **Zorunlu Sistem Gereksinimleri (`RC-01..RC-06`):**
  - `RC-01`: Ürün ve yetki alanını normalize et; eksik girdileri `null` olarak kaydet, kesin hüküm verme.
  - `RC-02`: Resmî mevzuat belgelerini (EUR-Lex / EC) bul, belge kimliği (CELEX/Direktif no), tarih, URL, locator ve `snapshot_hash` çıkar.
  - `RC-03`: Yürürlük ve uygulanabilirlik durumunu inceleme tarihi (`as_of`), gerilim aralığı, istisnalar ve yürürlükten kalkmış mevzuat üzerinden değerlendir.
  - `RC-04`: Yükümlülükleri madde bazında kanıtla; bağlayıcı mevzuat ile gönüllü standart ayrımını koru.
  - `RC-05`: Belge erişimi (ücretli standart) veya kapsam belirsizliğinde çekimser kal; yalnızca resmî referans ve erişim durumunu kaydet, madde uydurma.
  - `RC-06`: Kaynaklı uygunluk kontrol listesi (`checklist[]`) ve yapılandırılmış rapor (JSON, Markdown, CSV) üret.
- **Kabul Testleri (`T01..T06`):**
  | Test | REQ | Senaryo | Beklenen Sonuç |
  |------|-----|---------|----------------|
  | `T01` | `RC-01` | Eksik gerilim/rol veya AB dışı ürün | Belirsizlik (`partial`) / alan dışı (`out_of_scope`); kesin hüküm yok. |
  | `T02` | `RC-02` | Bilinen belge ve değişiklik kaydı | Doğru belge ID (CELEX/Direktif), yürürlük/değişiklik tarihi, doğrulanmış URL. |
  | `T03` | `RC-03` | Yürürlükten kalkmış belge (ör. 2006/95/EC) ve kapsam istisnası | Yanlış yürürlük/uygulanabilirlik yok (`0` kritik hata). |
  | `T04` | `RC-04` | Bilinen yükümlülük seti | Precision / recall hedefi ölçülür (`≥ %80` asgari, `≥ %90` hedef). |
  | `T05` | `RC-05` | Erişilemeyen ücretli standart (ör. EN IEC 61439-1) | Madde uydurulmaz; `access_status: paywalled_reference_only` ve erişim eksiği kayıtlı. |
  | `T06` | `RC-06` | Tam ürün senaryosu (400 V elektrik panosu, AB, üretici) | Kaynaklı kontrol listesi, JSON/MD/CSV çıktı ve eksik özellik varsa koşullu sonuç. |
- **Başarı Eşikleri:**
  - Yükümlülük precision / recall: asgari `≥ %80 / %80`, hedef `≥ %90 / %90`, üst düzey `≥ %95 / %95`.
  - Kaynaklı hukuki iddia oranı: `%100`.
  - Kritik yürürlük hatası / uydurma belge: `0 / 0`.
- **Somut Teslimatlar ve Şemaları:**
  - `app/main.py`: FastAPI (`POST /research`, `GET /jobs/{job_id}`, `GET /healthz`).
  - `outputs/`: Referans demo raporu (`.md`), yapılandırılmış `.json`, uygunluk kontrol listesi `.csv`, çalışma günlüğü ve kaynak kayıtları.
  - `EVALUATION.md`: Ölçüt, hedef, gerçekleşen değer, payda/örnek sayısı, test kanıtı, `PASS/FAIL/BLOCKED` durumu; canlı vs. çevrimdışı/sentetik testler ve reflection öncesi vs. sonrası sonuçlar ayrı raporlanır.
  - `traceability.csv`: Kolonlar: `req_id,requirement,test_id,test_path,gold_scenario_ids,status,evidence`.
  - `PLAN.md`: Kapsam, WBS (WP1–WP6), aşama kapıları (G1–G6), kararlar, riskler ve sınırlamalar.
  - `CLAUDE_CODE_NOTES.md`: AI ile geliştirme süreci, işe yarayan prompt örneği ve düzeltilen gerçek bir hata.
  - `traces/`: LangSmith tam çalışma izi ekran görüntüsü / dışa aktarımı.
  - `Dockerfile` + `README.md` + `pyproject.toml` + `.env.example`.

### Kapsam Dışı (Non-Goals)
- Resmî sertifikasyon, hukuki mütalaa verme veya otomatik AB Uygunluk Beyanı (DoC) üretme.
- Ücretli EN/IEC standart metinlerini satın alma veya paywall aşma.
- RAG, embedding, vector database, fine-tuning, RL veya post-training (Ortak Standartta kapsam dışı).
- AB dışı pazarlar veya alçak gerilim elektrikli ekipman dışı sektörler (`out_of_scope` olarak işaretlenir).

### Anti-Hedefler (Başarısızlık Kriterleri)
- Tek bir uydurma belge kimliği, uydurma madde numarası veya doğrulanmamış URL üretmek.
- Yürürlükten kalkmış bir direktifi (ör. 2006/95/EC) yürürlükte göstermek veya ücretli standart (ör. EN 61439-1) maddelerini tahmin etmek.
- Eksik ürün özelliği varken (ör. gerilim veya rol `null`) kesin uygulanabilirlik hükmü vermek.
- Offline/mock testini canlı kaynak doğrulaması gibi raporlamak (canlı doğrulama yapılmadıysa üst `status` her zaman `partial` kalır).
- Gizli API anahtarlarını repoya, loglara veya çıktılara sızdırmak.

---

## 3. Kısıtlar (Constraints)
- **Maliyet:** Tamamen ücretsiz ilerlenecek. LLM için **Google Gemini API (`gemini-2.5-flash`)** ücretsiz katmanı, observability için **LangSmith ücretsiz Developer planı** kullanılacak.
- **LLM Değiştirilebilirliği:** Adapter katmanı (`LLM_PROVIDER=gemini | anthropic | mock`) sayesinde tek ortam değişkeniyle Claude API'ye veya çevrimdışı test moduna geçilebilir.
- **Sınırlar ve Güvenlik:** En fazla **3 araştırma turu** (en fazla 2 yeniden planlama / retry) ve **20 dış HTTP isteği** (yapılandırılabilir); her istekte `20 sn` zaman aşımı, `429/5xx` için sınırlı geri çekilme (backoff) ve disk önbelleği. Dış belge metinleri güvenilmeyen veri olarak işlenir (prompt injection koruması).
- **Ortam:** Python 3.11+ (yerel makinede Python 3.14.4, Git, `gh` CLI ve Docker kurulu; Docker imajında `python:3.12-slim` hedeflenir).
- **Repo ve Şeffaflık:** Public GitHub reposu (`casimtugay/regulatory-compliance-agent`), çalışma alanı içinde bağımsız git reposu (`DeepLearningAI_Kurs_Ozetleri/regulatory-compliance-agent/`), her aşamada anlamlı commitler.

---

## 4. Değerlendirilen Yaklaşımlar (Approaches)

### Yaklaşım A — Hibrit Mimari: Deterministik Uyumluluk Çekirdeği + LLM Orkestrasyonu *(Seçilen)*
- **Yapı:** Ortak Standardın tam iskeleti (`LangGraph StateGraph` + 5 ajan: `Planner → Researcher → Specialist → Evaluator → Synthesizer` + `FastAPI` + yerel `EUR-Lex/EC MCP Server` + `LangSmith` + `Docker`).
- **İş Bölümü:**
  - `MCP Server` (`tools/mcp_server.py`): Küratörlü CELEX / Avrupa Komisyonu uyumlaştırılmış standart kayıt defteri + canlı EUR-Lex/EC HTTP çekimi (`20 sn` timeout, önbellek, backoff) + doğrulanmış yerel EUR-Lex snapshot yedeği (`fixtures/snapshots/`).
  - `Planner` (LLM): Normalize edilmiş ürün girdisinden yapılandırılmış JSON araştırma planı ve sorgular üretir.
  - `Researcher` (LLM + MCP Client): MCP araçlarını çağırarak resmî belgeleri ve standart referanslarını toplar; `sources[]` kayıtlarını ve hataları kaydeder.
  - `Specialist` (Deterministik Python Kural Motoru + LLM Madde Çıkarımı): Yürürlük tarihi (`as_of`), yürürlükten kalkmış mevzuat (`superseded_by`), gerilim eşikleri (LVD 50–1000 V AC / 75–1500 V DC, EMC, RoHS, Machinery kapsam/istisna kuralları), rol (üretici/ithalatçı) ve mevzuat/gönüllü standart ayrımını deterministik kurallarla denetler; yalnızca çekilen kaynak metinlerinden madde bazlı `obligations[]` çıkarır.
  - `Evaluator` (Deterministik Kanıt Denetçisi + LLM Reflection): Her yükümlülüğün geçerli `source_id` ve madde kanıtı taşıdığını, yürürlük hatası olmadığını, erişilemeyen ücretli standartlarda madde uydurulmadığını kontrol eder. Eksik/hata varsa ve `retry_count < 2` ise (ve `enable_reflection=True` ise) conditional edge ile `Planner`'a hedefli düzeltme talimatıyla döner; ilerleme yoksa veya sınır dolduysa eksikleri `limitations[]` içine yazarak `Synthesizer`'a geçer.
  - `Synthesizer` (LLM + Şema Doğrulama): Ortak veri sözleşmesine uygun JSON, Markdown raporu ve CSV kontrol listesini üretir.
- **Ödünleşim:** İlk kurulumda MCP server + deterministik kural katmanı ekstra işçilik gerektirir; ancak **0 kritik yürürlük hatası / 0 uydurma belge / %100 kaynaklı iddia** eşiklerini güvenilir biçimde sağlar ve ücretsiz Gemini API kotasını verimli kullanır.

### Yaklaşım B — Tamamen LLM Ağırlıklı 3 Ajanlı Akış *(Elendi)*
- **Yapı:** Yalnızca `Planner → Researcher → Synthesizer` + genel web-fetch aracı; yürürlük ve kapsam kararları tamamen LLM prompt'larına bırakılır.
- **Neden Elendi:** Ücretsiz modellerde yürürlükten kalkmış direktifleri geçerli sayma veya ücretli standart maddelerini tahmin etme riski yüksektir; `T03`/`T05` kabul testleri ve `0 kritik hata` hedefi için güvenilir değildir.

---

## 5. Kararlaştırılan Teknik Seçimler ve Veri Sözleşmesi

### Kullanıcının Onayladığı Kararlar
- **LLM:** Google Gemini `gemini-2.5-flash` (ücretsiz API) — değiştirilebilir adapter arkasında.
- **Mimari:** Yaklaşım A (Hibrit deterministik çekirdek + 5 ajanlı LangGraph StateGraph).
- **Şartname Birleşimi:** Ortak Proje Standardı + Bireysel Regulatory Compliance Agent şartnamesinin ikisini birden %100 karşılama.

### Tasarım Kararları *(Geliştirici Önerisi — İtiraz Etmezsen Bu Şekilde Uygulanacak)*

1. **Repo Konumu ve Klasör Yapısı:**
   - Bağımsız git reposu: `c:/Users/CASIM TUGAY/OneDrive/Desktop/DeepLearningAI_Kurs_Ozetleri/regulatory-compliance-agent/`.
   - Klasörler: `app/` (`main.py`, `graph.py`, `state.py`, `schemas.py`), `agents/` (`planner.py`, `researcher.py`, `specialist.py`, `evaluator.py`, `synthesizer.py`), `tools/` (`mcp_client.py`, `mcp_server.py`, `domain_tools.py`), `eval/` (`golden_tasks.json`, `eval_runner.py`, `metrics.py`), `fixtures/` (`snapshots/`, `manifest.json`), `outputs/`, `traces/`, `tests/`, `Dockerfile`, `pyproject.toml`, `.env.example`, `README.md`, `PLAN.md`, `EVALUATION.md`, `traceability.csv`, `CLAUDE_CODE_NOTES.md`.

2. **`POST /research` Girdi/Çıktı Sözleşmesi ve Hata Sınırları:**
   - **Girdi (`ResearchRequest`):** Hem Ortak Standarttaki serbest metin `question: str | None` hem de Bireysel Şartnamedeki yapılandırılmış `product: ProductInput | None` (`name`, `intended_use`, `voltage_min_v`, `voltage_max_v`, `voltage_type`, `target_market`, `role`, `as_of`, `attributes`) alanlarını kabul eder; ayrıca `mode: "live" | "offline" | "mock"` ve `sync: bool = False`, `enable_reflection: bool = True` opsiyonları bulunur.
   - **`400` vs. `200/202` Sınırı:** Hem `question` (boş/whitespace) hem `product` eksikse **HTTP `400`** döner. Geçerli bir `question` veya `product` verilmişse — içindeki `voltage_range`, `role` gibi alanlar `null` olsa bile — istek kabul edilir (`202` + `job_id`, veya `sync=true` ise `200` + rapor); eksik alanlar `null` korunur, serbest metin varsa `RC-01` normalizasyon adımı yapılandırılmış `ProductInput`'a çıkarır.
   - **Durum ve Enum Sözleşmesi:**
     - Üst düzey `status`: `complete | partial | blocked`. (AB dışı veya alçak gerilim dışı ürünler `scope_assessment: "out_of_scope"` olarak işaretlenir; üst `status` kaynak erişimine göre `complete` veya `partial` olur.)
     - Üst düzey `mode`: `live | offline | mock`.
     - `obligations[]`: `{id, act_id, article, applicability ("yes"|"no"|"uncertain"), rationale, status ("in_force"|"repealed"|"future"|"unknown"), effective_date, source_id}`.
     - `checklist[]`: `{obligation_id, evidence_needed, status ("required"|"conditional"|"unavailable_standard")}`.
     - `sources[]`: `{id, title, url, retrieved_at, locator, snapshot_hash, source_type ("legislation"|"harmonised_standard"|"guidance"), access_status ("full_text"|"paywalled_reference_only"|"unavailable")}`.
     - `findings[]`: `{id, category, summary, verdict, source_ids[], rule_trace}`.
     - `run_log`: `{job_id, started_at, completed_at, turns, external_requests, tool_calls[], errors[], reflection_triggered}`.

3. **EUR-Lex / EC MCP Server ve Canlı/Çevrimdışı Fallback Kuralı:**
   - EUR-Lex'in anahtarsız basit JSON arama API'si olmadığı için `tools/mcp_server.py` (resmî Python `mcp` SDK, `stdio` transport) **küratörlü CELEX / Avrupa Komisyonu kayıt defteri + canlı EUR-Lex HTML/XML çekimi** (`search_eurlex`, `fetch_legal_document`, `get_harmonised_standards`, `check_legislation_status`) yaklaşımını kullanır.
   - Kapsam mevzuat çekirdeği: **2014/35/EU (LVD)** (öncülü **2006/95/EC**), **2014/30/EU (EMC)** (öncülü **2004/108/EC**), **2011/65/EU (RoHS 2)** + **(EU) 2015/863**, **2006/42/EC (Machinery Directive)** & **(EU) 2023/1230 (Machinery Regulation — yürürlük 2027-01-20)** ve gönüllü standart referansları (**EN IEC 61439-1 / 61439-2**, **EN 60204-1** — `paywalled_reference_only`).
   - Fallback kuralı: Tüm kaynaklar canlı çekildiyse ve ürün eksiksizse `mode: "live"`, `status: "complete"`. Canlı çalışmada bir kaynak zaman aşımına uğrayıp yerel snapshot'a düşerse `mode: "live"`, `status: "partial"` ve `limitations[]` kaydı eklenir. Çevrimdışı (`offline`) veya sentetik (`mock`) çalıştırmalarda üst `status` **hiçbir zaman `complete` olmaz** (`partial` olarak raporlanır). Hiçbir kaynağa erişilemezse `status: "blocked"`.

4. **Eval Metrikleri ve Reflection Karşılaştırması (`eval/metrics.py` & `eval/eval_runner.py`):**
   - Yükümlülük precision / recall hesabı, ücretsiz API kotasını tüketmemek ve deterministik olmak için **kanonik `(act_id, article, applicability)` anahtar eşleşmesi** ile kod tabanlı (Objective Eval) yapılır; `Specialist` çıktıları bu kanonik formata normalize edilir.
   - Reflection etkisi, `eval_runner.py` üzerinden aynı 10 senaryoluk `eval/golden_tasks.json` setinin `enable_reflection=False` ve `enable_reflection=True` ile çalıştırılıp precision/recall, kaynaklılık oranı, retry sayısı ve gecikme açısından yan yana raporlanmasıyla ölçülür.

---

## 6. Uygulayıcıya (Builder) Bırakılan Detaylar
- Prompt şablonlarının ince ayarı ve few-shot örnekleri.
- EUR-Lex HTML ayrıştırma ayrıntıları ve yerel disk önbellek dizin yapısı.
- `pyproject.toml` içindeki kesin kütüphane sürüm sabitlemeleri (Python 3.12 Docker ve yerel Python 3.14 uyumluluğu).
- Yapılandırılmış JSON loglama formatı ve FastAPI middleware detayları.
- Markdown rapor ve CSV kolon düzeni.
