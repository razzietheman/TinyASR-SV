# Changelog

Alla viktiga ändringar i **TinyASR SV STT** dokumenteras här.

## 1.1.1 (2026-12-30)

- **Dokumentation:** rättade huvudlänken i add-onets infoflik (`tinyasr/README.md`) så att den tydligt pekar på [TinyASR_HomeAssistant](https://github.com/jarekmor/TinyASR_HomeAssistant) (jarekmor) som wrapper-projekt, med TinyASR som underliggande taligenkänningsmotor. Samma förtydligande i `README.md` och `DOCS.md`.

## 1.1.0 (2026-12-29)

- **Automatisk uppdatering från originalprojekten:** ny workflow **Sync upstream** (`upstream.json` + `scripts/sync_upstream.py`) som varje natt (och på begäran) håller koden synkad mot `dkaraush/tinyasr` och `jarekmor/TinyASR_HomeAssistant` med tre-vägs-sammanslagning, automatisk patchkontroll och GitHub-issues vid konflikter i stället för brutna byggen.
- **Röktest med riktig ljudfil i CI:** nytt beroende-fritt Wyoming-test (`scripts/wyoming_smoke_test.py`) med människoinspelat svenskt ljud från Google FLEURS (CC BY 4.0) körs nu på varje PR, push till `main` och release-tagg, samt före varje automatisk upstream-synk.
- **Licensfil för app-butiker:** TinyASR:s nya `LICENSE-EXCEPTION.md` (tilläggsrätt enligt GPL-3.0 paragraf 7) packas nu upp och medföljer i imagen under `/usr/share/licenses/tinyasr-sv/`.
- **TinyASR (dkaraush):** uppdaterad från `39021c5372df` till `8bdecc4d2bdd` ([jämför ändringar](https://github.com/dkaraush/tinyasr/compare/39021c5372df3d311c9968583c60331e03ab097b...8bdecc4d2bdd3eb53f3c7961372f8b102ea86dd0)).
  - `8bdecc4 license exception for app stores`
- **Wyoming-wrapper (jarekmor):** oförändrad bas (`2cc7e8d226c2`).
- **Modellvikter (`nl-sv-no-da-is-af`):** oförändrade.
- **Patchar:** applicerar rent med vanlig git apply.
- **Verifiering:** `cargo test --release --locked` och röktest över Wyoming med riktig modell (info, ping/pong, svenskt tal, `sv-SE`, VAD-tystnad och språkspärr) passerade före denna commit.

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
