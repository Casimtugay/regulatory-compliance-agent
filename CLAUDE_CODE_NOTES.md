# AI-Assisted Development Notes (CLAUDE_CODE_NOTES.md)

## 1. Geliştirme Süreci Özeti
Proje, **Brainstorming → Tasarım Dokümanı + Bağımsız Teknik İnceleme → Uygulama Planı → TDD (RED-GREEN-Commit) → Doğrulama** disipliniyle 6 aşamalı (WP1–WP6) olarak geliştirildi:

1. **İki Şartnamenin Birleştirilmesi:** Bireysel şartname (`RC/01–05`) ile Ekip Ortak Proje Standardı (`LangGraph + MCP + FastAPI + LangSmith + Docker`) arasındaki mimari farklar tasarım aşamasında tek bir hibrit mimaride birleştirildi.
2. **TDD ve Modülerlik:** Her iş paketinde önce başarısız olan testler (`tests/test_rc01..`, `test_api.py`, `test_eval_suite.py`) yazılıp çalıştırıldı, ardından yalnızca testi geçecek minimum ve temiz kod yazıldı.
3. **Ücretsiz & Değiştirilebilir LLM Tasarımı:** Maliyetsiz geliştirme için `gemini-2.5-flash` varsayılan olarak seçildi; `tools/llm_adapter.py` sayesinde tek ortam değişkeniyle `anthropic` (Claude API) veya `mock` moduna geçilebilir hale getirildi.

## 2. İşe Yarayan Prompt Örneği
Tasarım sonrası bağımsız inceleme (builder-check) için kullanılan ve 4 kritik mimari boşluğu (özellikle `POST /research` 400 vs. `null` sınırı ve `mode`/`status` kuralları) kod yazmadan önce yakalayan prompt:

> *"You are a talented software engineer specializing in Python, LangGraph, FastAPI, and MCP. Read `design.md` and report only the questions you'd still need answered before you could plan this well: places where you'd have to guess and a wrong guess would matter. Rank them by importance."*

Bu inceleme sayesinde `POST /research` girdi şeması, `offline` modun asla `complete` raporlamaması kuralı ve `eval/metrics.py` kanonik anahtar eşleştirmesi daha ilk satır kod yazılmadan kilitlendi.

## 3. Gerçekten Düzeltilen Teknik Hata (MCP SDK v2 Uyumluluğu)
- **Belirti:** `tests/test_rc02_mcp.py::test_mcp_stdio_roundtrip_and_budget_cap` gerçek `stdio` alt süreç testinde `mcp.shared.exceptions.MCPError: Connection closed` hatası verdi.
- **Kök Neden:** `stderr` incelendiğinde kurulu `mcp` paketinin v2.x olduğu ve `mcp.server.fastmcp.FastMCP` sınıfının `mcp.server.mcpserver.MCPServer` olarak yeniden adlandırıldığı görüldü.
- **Çözüm:** `tools/mcp_server.py` içine `mcp.server.mcpserver.MCPServer` öncelikli, `mcp.server.fastmcp.FastMCP` geri dönüşlü (fallback) uyumlu import eklendi; test yeniden çalıştırıldığında gerçek `stdio` MCP istemci-sunucu döngüsü ve istek bütçesi kontrolü yeşil geçti (`10/10 passed`).
