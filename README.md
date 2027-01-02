# TinyASR SV STT – lokal svensk tal-till-text för Home Assistant

![Version](https://img.shields.io/badge/version-1.1.1-blue)
![Home Assistant](https://img.shields.io/badge/Home%20Assistant-Add--on-41BDF5)
![License](https://img.shields.io/badge/license-GPL--3.0--or--later-green)
![100% local](https://img.shields.io/badge/100%25-local-success)

Ett Home Assistant OS-tillägg (add-on) som ger **lokal svensk tal-till-text (STT)**.
Bygger på [TinyASR_HomeAssistant](https://github.com/jarekmor/TinyASR_HomeAssistant) (jarekmor) och
taligenkänningsmotorn [TinyASR](https://github.com/dkaraush/tinyasr) med den kompakta INT4-kvantiserade modellen
`nl-sv-no-da-is-af`. Ingen molntjänst, inga API-nycklar och ingen internetanslutning krävs
efter installationen – modellen och röstaktivitetsdetekteringen (Silero VAD) ligger direkt i imagen.

Add-onet pratar **Wyoming-protokollet** och fungerar direkt med **Home Assistant Assist**.
Tillsammans med [Kokoro SV TTS](https://github.com/razzietheman/Kokoro-SV) får du en komplett,
helt lokal svensk röstassistent som kör på en enkel mini-PC.

## Varför TinyASR SV?

- **Extremt låg resursförbrukning:** modellen är bara ~38 MB (INT4-kvantiserad) och laddas på några sekunder.
  Minnesförbrukningen är ca **65–70 MB i vila** och ca **160 MB** under fyra samtidiga förfrågningar.
- **Snabb på CPU:** på en AMD Ryzen 5 3500U (4 kärnor/8 trådar, t.ex. BOSGAME E2 Neo) tas ett vanligt
  röstkommando om ca 3–4 sekunder i ljud ner till text på **~130–150 ms** (serverns rena bearbetningstid).
  Brus eller ren tystnad filtreras av Silero VAD och ger tomt svar på millisekunder.
- **Anpassad för svenska Assist-kommandon:** svenska som standardspråk och en medföljande fraslista
  (`phrases`) med svenska rums- och enhetsord som höjer träffsäkerheten på egna namn.
- **Automatisk upptäckt:** add-onet registrerar sig själv hos Home Assistant via Supervisor
  (Wyoming-discovery). Du behöver bara godkänna upptäckten under **Enheter och tjänster**.
- **Stabil nätverksanslutning:** registreringen använder add-onets interna DNS-namn i Supervisor-nätverket
  och interna porten `10300`. Den fungerar även om containerns IP ändras eller om du mappar om värdporten.

## Mätta prestanda (Ryzen 5 3500U, 4 CPU-trådar)

Testerna kördes med 200 svenska människoinspelade meningar ur **FLEURS (`sv_se`)** samt ett
simulerat svenskt smarthus med Home Assistant Assist:s officiella svenska intents (`hassil`).

| Inställning | FLEURS WER (lägre = bättre) | Svarstid (genomsnitt) | Assist: rätt intent + enhet (fuzzy) |
|---|---|---|---|
| `beam: 4`, ingen fraslista | **14,70 %** | ~125 ms | 52,6 % |
| `beam: 4`, `phrases_score: 2.0` (medföljande 18-raders lista) | **15,40 %** | ~137 ms | **67,9 %** (endast intentnamn: 71,8 %) |

*Fuzzy-matchning i tabellen tolererar små ljudbaserade stavningsavvikelser i rums-/enhetsnamn
(Levenshtein ≤ 1 för ord på 4+ tecken, ≤ 2 för ord på 7+ tecken), precis som Assist kan matcha mot
närliggande namn när uttalet avviker något. Exakta siffror beror på dina enhetsnamn, mikrofon och ljudkvalitet.
Se [DOCS.md](DOCS.md#prestanda-och-mätresultat) för fullständig metod.*

## Snabbstart

1. **Lägg till repository i Home Assistant:**
   Gå till **Inställningar → Add-ons → Add-on Store → ⋮ (övre högra hörnet) → Repositories**
   och lägg till:
   ```
   https://github.com/razzietheman/TinyASR-SV
   ```
2. **Installera och starta:**
   Öppna **TinyASR SV STT** i Add-on Store och klicka **Installera**.
   *Observera:* installationen bygger Rust-binären och imagen lokalt på din mini-PC. På en
   Ryzen 5 3500U tar detta normalt **5–15 minuter** (datorn är varm och fläkten kan höras – det är helt normalt).
   När bygget är klart startas add-onet och laddar modellen på några sekunder.
3. **Koppla till Home Assistant:**
   Gå till **Inställningar → Enheter och tjänster**. Under **Upptäckt** dyker **TinyASR SV STT**
   (Wyoming Protocol) upp – klicka **Konfigurera** och bekräfta.
   *(Ser du inte upptäckten? Klicka **+ Lägg till integration** → **Wyoming Protocol** och ange värdens IP och port `10300`.)*
4. **Koppla till Assist:**
   Gå till **Inställningar → Röstassistenter**. Öppna din röstassistent (eller skapa en ny), sätt
   språk till **Svenska**, välj **Tal-till-text: TinyASR SV** (Wyoming) och **Text-till-tal: Kokoro SV**
   (eller annan TTS). Spara.

Fullständig vägledning, alla inställningar och tips om fraslistan finns i **[DOCS.md](DOCS.md)**.

## Gränssnitt

| Port (container) | Standard värdport | Protokoll | Användning |
|---|---|---|---|
| `10300/tcp` | `10300` | Wyoming | Tal-till-text (STT) för Home Assistant Assist |

## Hålls den ajour mot originalen?

Ja. Projektet bygger på två snabbt växande upstream-projekt (`dkaraush/tinyasr` och `jarekmor/TinyASR_HomeAssistant`).
Exakta versioner låses i [`upstream.json`](upstream.json), och ett automatiskt GitHub Actions-jobb (**Sync upstream**) körs
varje natt: det slår ihop nya ändringar 3-vägs, verifierar `sse.patch`, kör `cargo test` och ett **ljud-röktest mot riktig modell
över Wyoming** innan något får lämna en branch. Först när även hela CI (inkl. Docker-build) är grönt mergas uppdateringen och
taggas – då dyker den upp som vanlig **Uppdatera**-knapp i Home Assistant. Vid konflikter öppnas ett GitHub-issue istället
för att röra `main`. Läs mer under [Uppdateringar och synk mot originalprojekten](DOCS.md#uppdateringar-och-synk-mot-originalprojekten).

## Licens och källhänvisning

- **Licens:** [GPL-3.0-or-later](LICENSE).
- **Taligenkänning:** [TinyASR](https://github.com/dkaraush/tinyasr) av Dmitrii Karaush (Apache-2.0,
  bibliotek och modellvikter, från och med TinyASR commit `ded454f`; tidigare GPL-3.0-or-later).
- **Wyoming-server (wrapper):** baserad på [wyoming-tinyasr i TinyASR_HomeAssistant](https://github.com/jarekmor/TinyASR_HomeAssistant)
  av jarekmor (GPL-3.0-or-later), med egna tillägg för frasstyrka (`--phrases-score`), språkmappning (`nb`/`nn`/`no`)
  och svensk standardkonfiguration.
- **Röstaktivitetsdetektering (VAD):** [Silero VAD](https://github.com/snakers4/silero-vad) (MIT-licens).
- Se [NOTICE.md](NOTICE.md) för fullständig licens- och ändringsinformation.
