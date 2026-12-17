# Regulatory Compliance Agent — Proje Planı (PLAN.md)

## Kapsam
AB pazarına arz edilecek **alçak gerilim endüstriyel elektrikli ekipmanlar** (referans demo: *400 V endüstriyel elektrik panosu, AB, üretici rolü*) için resmî EUR-Lex ve Avrupa Komisyonu kaynaklarına dayalı mevzuat, yükümlülük ve kanıt kontrol listesi üreten çok ajanlı araştırma prototipi.

**Kapsam Dışı:** Sertifikasyon, hukuki mütalaa, ücretli EN/IEC standart metni satın alma, otomatik AB Uygunluk Beyanı (DoC), RAG/vector DB/fine-tuning/RL.

## İş Paketleri (WBS) ve Aşama Kapıları (G1–G6)
| Paket | Kapı | Kapsam | Gereksinimler |
|-------|------|--------|---------------|
| WP1 | G1 | Repo iskeleti, yapılandırma, veri sözleşmesi, LLM adapter, girdi normalizasyonu | RC-01 |
| WP2 | G2 | EUR-Lex/EC kayıt defteri, doğrulanmış snapshotlar, yerel `stdio` MCP Server & Client | RC-02 |
| WP3 | G3 | Deterministik yürürlük/uygulanabilirlik kural motoru ve istisnalar | RC-03 |
| WP4 | G3 | Madde bazlı yükümlülük çıkarımı, mevzuat/standart ayrımı ve kanıt denetçisi | RC-04, RC-05 |
| WP5 | G4 | 5 ajanlı LangGraph StateGraph, yeniden planlama, CLI ve FastAPI + Docker | RC-06, Ortak Standart |
| WP6 | G5–G6 | 10 senaryoluk gold set, reflection eval, regresyon, dokümantasyon ve GitHub teslimi | Tümü |

## Mimari Kararlar
- **Hibrit Çekirdek:** Yürürlük tarihi, kapsam eşiği ve kanıt doğrulama deterministik Python kurallarıyla; planlama, araştırma, eleştiri ve sentez `LangGraph StateGraph` üzerinde 5 ajanla (`Planner → Researcher → Specialist → Evaluator → Synthesizer`) yürütülür.
- **Ücretsiz ve Değiştirilebilir LLM:** Varsayılan `gemini-2.5-flash`, tek ortam değişkeniyle `anthropic` veya `mock` moduna geçebilir.
- **Dürüst Mod/Durum Ayrımı:** Canlı EUR-Lex doğrulaması yapılmayan `offline`/`mock` çalışmalar her zaman `status: "partial"` olarak raporlanır.

## Riskler ve Sınırlamalar
- **Mevzuat Değişikliği:** Her inceleme `as_of` tarihi ve belge sürümü / `snapshot_hash` ile kaydedilir.
- **Ücretli Standartlar:** EN IEC 61439-1/-2 ve EN 60204-1 yalnızca resmî referans ve `paywalled_reference_only` erişim durumu ile gösterilir; madde uydurulmaz.
- **Canlı Erişim Kısıtları:** EUR-Lex zaman aşımı veya rate-limit durumlarında 20 sn timeout, sınırlı backoff ve yerel snapshot yedeği devreye girer; kısıt `limitations[]` alanına yazılır.
