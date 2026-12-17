# LangSmith Traces

Bu klasör, **Ortak Proje Standardı** gereği LangSmith tam çalışma izi (trace) ekran görüntüleri ve dışa aktarımları için ayrılmıştır.

## Canlı LangSmith Trace Nasıl Alınır?

1. `.env` dosyasında ücretsiz **Gemini API** ve **LangSmith Developer** anahtarlarınızı tanımlayın:
   ```env
   LLM_PROVIDER=gemini
   GEMINI_API_KEY=<google-ai-studio-key>
   GEMINI_MODEL=gemini-2.5-flash
   LANGCHAIN_TRACING_V2=true
   LANGCHAIN_API_KEY=<langsmith-api-key>
   LANGCHAIN_PROJECT=regulatory-compliance-agent
   ```
2. Referans demoyu canlı modda çalıştırın:
   ```bash
   python -m app.cli --demo --mode live
   ```
3. [smith.langchain.com](https://smith.langchain.com) → `regulatory-compliance-agent` projesinde oluşan `LangGraph` tam çalışma izini (5 ajan: `planner → researcher → specialist → evaluator → synthesizer`) açın ve ekran görüntüsünü `traces/langsmith_full_run.png` olarak kaydedin.
