# Changelog

Alla viktiga ändringar i **TinyASR SV STT** dokumenteras här.

## 1.1.3 (2027-01-02)

- **TinyASR (dkaraush):** uppdaterad från `82df8aaa266b` till `17d480f8b9fb` ([jämför ändringar](https://github.com/dkaraush/tinyasr/compare/82df8aaa266baacd80f54f80459028dd24e55b31...17d480f8b9fba8cce6e46d91e4c66a339df0e00a)).
  - `17d480f New English Model: 33.7 MiB en.tzf.gz cuts errors by ~25% in English, compared to previous en-ru-uk.tzf.gz`
- **Wyoming-wrapper (jarekmor):** oförändrad bas (`5e23a6811490`).
- **Modellvikter (`nl-sv-no-da-is-af`):** oförändrade.
- **Patchar:** applicerar rent med vanlig git apply.
- **Verifiering:** `cargo test --release --locked` och röktest över Wyoming med riktig modell (info, ping/pong, svenskt tal, `sv-SE`, VAD-tystnad och språkspärr) passerade före denna commit.

## 1.1.2 (2027-01-02)

- **TinyASR (dkaraush):** uppdaterad från `8bdecc4d2bdd` till `82df8aaa266b` ([jämför ändringar](https://github.com/dkaraush/tinyasr/compare/8bdecc4d2bdd3eb53f3c7961372f8b102ea86dd0...82df8aaa266baacd80f54f80459028dd24e55b31)).
  - `82df8aa fix(session,model): pad short lead silence in compress (#107) and match start_context in head_on`
  - `e05a48a cut long live sessions when the last sentence end is not sure`
  - `caecfc0 integration guide, interactive chart in benchmark.html;`
  - `b015de9 fix(session): stop waiting on unbounded adaptive gap past CAP (#72)`
  - `ff3a808 fix(model): omit unfinished trailing Zapformer frames in Stream::chunk (#162)`
  - `e3fcb51 fix(model): pad decoder start context with NO_TOKEN zero row (#165)`
  - `1cb0458 TDT beam search: keep greedy's text when the beam lost most of it`
  - `b2cd502 fix(session): drop an open region the model writes nothing on past the bound`
  - `0c011db Keep the rest of an unspaced phrase that starts in the left context`
  - `8cdeb47 Beam search: keep greedy when the beam lost most of the text (#91)`
  - `149ae34 Preserve the start of speech across file input chunks`
  - `c2e03f2 Update README.md: Zipformer mention`
  - `ded454f License update from GPL-v3 to Apache 2.0`
  - `aa5c5a7 fix(session): preserve first word after sentence cuts`
- **Licensändring i TinyASR:** licensen för TinyASR (bibliotek och modellvikter) har ändrats uppströms från `GPL-3.0-or-later` till `Apache-2.0`. Tillägget och Wyoming-wrappern distribueras fortfarande under `GPL-3.0-or-later`.
- **Wyoming-wrapper (jarekmor):** bas uppdaterad från `2cc7e8d226c2` till `5e23a6811490` ([jämför ändringar](https://github.com/jarekmor/TinyASR_HomeAssistant/compare/2cc7e8d226c2db316ff58b6b8fdf6365e7201905...5e23a6811490fdc357d161fa02e7e0a2c9d5e6ca)).
  - `5e23a68 README, app docs: what you need, checks, troubleshooting, speed, phrases; new app logo`
  - `1b92ea3 README: new banner`
  - `cb270f2 Prepare the Home Assistant app for release as 0.3.0`
  - `6e78ad3 App: choose the language from a list; README: install steps`
  - `b0f8c1c Add a Home Assistant app (add-on)`
- **Modellvikter (`nl-sv-no-da-is-af`):** oförändrade.
- **Patchar:** applicerar rent med vanlig git apply.
- **Sammanslagna wrapper-filer:** `tinyasr/Cargo.toml`.
- **Verifiering:** `cargo test --release --locked` och röktest över Wyoming med riktig modell (info, ping/pong, svenskt tal, `sv-SE`, VAD-tystnad och språkspärr) passerade före denna commit.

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
