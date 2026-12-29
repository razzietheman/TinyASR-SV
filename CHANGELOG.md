# Changelog

Alla viktiga ändringar i **TinyASR SV STT** dokumenteras här.

## 1.0.0

Första publika versionen av TinyASR SV STT.

- Lokal svensk tal-till-text (STT) för Home Assistant Assist över Wyoming-protokollet (port `10300/tcp`).
- Inbyggd INT4-modell `nl-sv-no-da-is-af` och Silero VAD i imagen – helt offline direkt efter installation, inga nedladdningar vid start.
- Förkonfigurerad för svenska (`language: sv`), `beam: 4`, `threads: 4` och `phrases_score: 2.0` – avstämt och benchmarkat på AMD Ryzen 5 3500U.
- Svensk standardfraslista (`phrases`, 18 rader) som höjer Assist-träffsäkerheten på vanliga rums- och enhetsnamn, fullt redigerbar under add-onets Konfiguration-flik med svenska översättningar och förklaringar.
- Automatisk upptäckt i Home Assistant via Supervisor discovery push (`service: wyoming`) med container-DNS-adress som överlever container-omstarter och ändrad värdport.
- Stöd för språkvarianter `sv-SE`, norska `nb`/`nn`/`no` (mappas till `no-Bokmål`/`no-Nynorsk`) samt automatisk fallback till `beam: 1` om beam-sökning skulle ge tomt svar på ett kort kommando.
- `--phrases-score`-flagga tillagd i `wyoming-tinyasr`-wrappern samt enhetstester (`cargo test` körs automatiskt vid bygget) och GitHub Actions-validering av `run.sh`, schema och översättningar.
- SSSE3/SSE2-fallback (`patches/sse.patch`) för äldre x86-64-processorer utan AVX; AVX2 används automatiskt via runtime-dispatch på moderna CPU:er.
