# Dokumentation – TinyASR SV STT

Lokal svensk tal-till-text (STT) för **Home Assistant Assist** via **Wyoming-protokollet**.
Helt offline, utan moln och utan API-nycklar.

---

## Innehåll

1. [Så fungerar det](#så-fungerar-det)
2. [Installation](#installation)
3. [Koppla till Home Assistant och Assist](#koppla-till-home-assistant-och-assist)
4. [Inställningar](#inställningar)
5. [Fraslistan (`phrases`) – få bäst träff på egna namn](#fraslistan-phrases--få-bäst-träff-på-egna-namn)
6. [Prestanda och mätresultat](#prestanda-och-mätresultat)
7. [Portkonflikt med Whisper eller annan tjänst](#portkonflikt-med-whisper-eller-annan-tjänst)
8. [Tips för mini-PC dygnet runt](#tips-för-mini-pc-dygnet-runt)
9. [Felsökning](#felsökning)
10. [Uppdateringar och synk mot originalprojekten](#uppdateringar-och-synk-mot-originalprojekten)
11. [Säkerhet](#säkerhet)
12. [Licens och tack](#licens-och-tack)

---

## Så fungerar det

Add-onet kör två delar i en och samma container:

- **`wyoming-tinyasr` (Rust):** en lättviktig Wyoming-server som tar emot ljud från Home Assistant,
  kör röstaktivitetsdetektering (**Silero VAD**) för att skära bort tystnad/brus, och transkriberar
  rösten med **TinyASR** (`nl-sv-no-da-is-af`, INT4-kvantiserad). Modell och VAD ligger färdiguppackade
  i `/models/` i imagen, så add-onet behöver **aldrig** ladda ner något vid start.
- **`run.sh`:** läser dina inställningar från `/data/options.json`, skriver fraslistan till
  `/data/phrases.txt`, startar servern på port `10300` och registrerar tjänsten automatiskt hos
  Home Assistant via Supervisors discovery-API.

```
Mikrofon / satellit
        │  (ljud 16 kHz PCM)
        ▼
Home Assistant Assist
        │  Wyoming TCP :10300
        ▼
TinyASR SV STT (add-on)
  ├─ Silero VAD  → hittar var talet börjar/slutar
  └─ TinyASR INT4 → svensk text (med frasbias från din `phrases`-lista)
        │  text tillbaka till HA
        ▼
Assist tolkar kommandot (hassil / ev. LLM) → svarar via t.ex. Kokoro SV TTS
```

Modellen `nl-sv-no-da-is-af` kan följande språk:
`nl` (nederländska), `sv` (svenska), `no-Bokmål`, `no-Nynorsk` (norska), `da` (danska),
`is` (isländska) och `af` (afrikaans). Den är avstämd och testad för **svenska**.

---

## Installation

> **Systemkrav:** Home Assistant OS (HA OS) på x86-64 (`amd64`), t.ex. en mini-PC som BOSGAME E2 Neo
> (Ryzen 5 3500U). Tillägget stöder inte Raspberry Pi (`aarch64`/`armv7`). Processorn bör helst ha
> AVX2 (har Ryzen 5 3500U och alla modernare x86-CPU:er); äldre x86-64-processorer utan AVX stöds
> genom en inbyggd SSSE3/SSE2-fallback, men blir långsammare.

1. Öppna **Inställningar → Add-ons → Add-on Store**.
2. Klicka på de tre prickarna **⋮** längst upp till höger och välj **Repositories**.
3. Klistra in `https://github.com/razzietheman/TinyASR-SV` och klicka **Lägg till**, stäng sedan rutan.
4. Hitta **TinyASR SV STT** i butiken (du kan behöva ladda om sidan eller söka på "TinyASR").
5. Öppna add-onet och klicka **Installera**.

**Vad händer under installationen?**
Tillägget byggs lokalt på din dator direkt från källkoden (`Dockerfile` saknar avsiktligt `image:` så
att Home Assistant aldrig försöker hämta en privat eller saknad förbyggd image). Bygget:
1. Hämtar en exakt låst version av TinyASR-biblioteket och modellfilerna från GitHub.
2. Kompilerar Rust-servern med tester (`cargo test` + `cargo build --release`).
3. Packar upp modellen och Silero VAD och bygger en liten `debian:bookworm-slim`-körningsimage.

På en **Ryzen 5 3500U** tar detta normalt **5–15 minuter**. Datorn kommer att arbeta hårt under kompileringen.
Uppdateringar av add-onet görs enkelt via **Uppdatera** i Add-on Store när en ny version släpps.

---

## Koppla till Home Assistant och Assist

### Automatisk upptäckt (rekommenderas)

Add-onet har `hassio_api: true` och `discovery: ["wyoming"]` i sin konfiguration. När det startar:

1. Hämtar add-onets interna DNS-namn från Supervisorn (`GET /addons/self/info`, fältet `hostname`).
2. Skickar `POST /discovery` med `{"service": "wyoming", "config": {"uri": "tcp://<hostname>:10300"}}`.

Home Assistant visar då **TinyASR SV STT** under **Inställningar → Enheter och tjänster → Upptäckt**
(eller med en orange indikator på **Konfigurera**). Klicka **Konfigurera** → **Skicka** och integrationen
**Wyoming Protocol** skapas automatiskt med entiteten **TinyASR SV**.

*Varför DNS-namn i stället för IP eller `host.docker.internal`?* Home Assistant internt löser upp
add-onets interna namn via Supervisors DNS (`local.hass.io`). Det innebär att tjänsten fortsätter att
fungera även om containerns IP-nummer ändras efter en omstart, och oavsett vilken värdport du mappat.

### Manuell koppling (alternativ)

Om du hellre lägger till tjänsten själv, eller om automatisk upptäckt inte visades:
1. Gå till **Inställningar → Enheter och tjänster → + Lägg till integration**.
2. Sök på **Wyoming Protocol**.
3. Ange **Host:** din Home Assistant-serverns IP-adress (eller `homeassistant.local`).
   Ange **Port:** värdporten som visas under add-onets flik **Nätverk** (standard `10300`).
4. Klicka **Skicka**.

### Välja TinyASR SV i en röstpipeline

1. Gå till **Inställningar → Röstassistenter**.
2. Öppna din befintliga svenska assistent, eller klicka **Lägg till assistent** för att skapa en separat
   lokal pipeline (t.ex. namngiven "Lokal svensk").
3. Ställ in:
   - **Språk:** Svenska
   - **Tal-till-text (STT):** *TinyASR SV* (Wyoming) – modell lämnas på standard/`tinyasr-sv-nl-sv-no-da-is-af`
   - **Tal till text, språk:** *Svenska (`sv`)* om valet finns (TinyASR SV stödjer även regionala varianter som `sv-SE`)
   - **Text-till-tal (TTS):** *Kokoro SV* (rekommenderat för komplett lokal svensk lösning) eller t.ex. Piper
4. Spara. Testa gärna först med **Prata med assistenten** (text) och därefter med mikrofonikonen.

### Rekommenderad kombination med Kokoro SV

Med **TinyASR SV STT** (tal → text) och **[Kokoro SV TTS](https://github.com/razzietheman/Kokoro-SV)**
(text → tal) på samma mini-PC får du en snabb och helt molnfri svensk röstassistent.
Standardinställningen `threads: 4` är vald just för att lämna gott om CPU-kraft över till Home Assistant
och Kokoro TTS när de körs parallellt.

---

## Inställningar

Alla inställningar hittar du på fliken **Konfiguration** i add-onet. Klicka **Spara** – add-onet startar
då om automatiskt (eller klicka **Starta om** på fliken Information).

| Nyckel | Standard | Typ / intervall | Beskrivning |
|---|---|---|---|
| `language` | `sv` | lista: `sv`, `nl`, `nb`, `nn`, `no`, `da`, `is`, `af` | Fallbackspråk när klienten inte anger språk. Assist skickar normalt alltid sitt språk. `nb`/`no` mappas automatiskt till modellens `no-Bokmål` och `nn` till `no-Nynorsk`. `sv-SE` och `sv` fungerar alltid när klienten skickar dem. |
| `beam` | `4` | heltal `1`–`8` | Bredd på beam-sökningen (antal hypoteser som jämförs). `4` är bästa balansen. **`beam: 1` är snabbare men stänger av fraslistan.** |
| `threads` | `4` | heltal `1`–`16` | Antal CPU-trådar för modellen. `4` är optimalt för en 4-kärnig/8-trådad mini-PC. Sänk gärna till `2` om du har många tunga tjänster samtidigt. |
| `phrases_score` | `2.0` | decimaltal `0`–`10` | Hur hårt modellen styrs mot `phrases`. `0` använder bibliotekets standard (`1.3`). Bra intervall är `2.0`–`2.5`. Över `3.5`–`4` riskerar fraser att "smitta" in i meningar där de inte hör hemma. |
| `phrases` | 18 svenska standardrader | lista av text | Egna ord, rum och enhetsnamn som modellen ska föredra. Se nästa avsnitt! |
| `debug` | `false` | på/av | Om `true` skrivs varje transkriberad mening i klartext i add-onets logg. Praktiskt vid finjustering av `phrases`, men stäng av i normal drift av integritetsskäl. |

*Notera:* Wrappern faller automatiskt tillbaka till `beam=1` för en särskild mening om beam-sökningen
oväntat skulle ge en tom text på ett kort kommando som hörts tydligt.

---

## Fraslistan (`phrases`) – få bäst träff på egna namn

Fraslistan är den viktigaste knappen att vrida på för att få högre träffsäkerhet på just **dina** rum och enheter.
Modellen kommer med en generisk startlista på 18 rader (`vardagsrummet`, `sänglampan`, `garageporten` m.m.) som
i tester höjde Assist-träffsäkerheten från **52,6 % till 67,9 %** jämfört med ingen fraslista alls.

### Grundregel 1: Skriv bara själva namnet eller ordet – aldrig med preposition

Modellen bygger ett internt sökträd (Aho–Corasick) över BPE-delord. Prepositioner och hela kommandon gör
träffarna oskarpa eller skapar kollisioner.

✅ **Bra:**
```yaml
phrases:
  - vardagsrummet
  - sänglampan
  - skrivbordslampan
  - garageporten
  - ytterdörren
  - Kristians lampa
  - Elis rum
  - Gräfsnäsvägen
  - inköpslistan
  - robotdammsugaren
```

❌ **Dåligt (undvik):**
```yaml
phrases:
  - i vardagsrummet          # "i" är ett kort 1-tokens-ord som ger oönskade bieffekter
  - tänd Kristians lampa     # hela kommandon konkurrerar med varandra och skärper inte namnet
  - sätt på lampan i köket   # lång mening, förorenar andra kommandon
  - tv                       # för kort – blir bara 1 BPE-token och ignoreras
  - av                       # 1 BPE-token – ignoreras (och skulle skapa fel om det gick)
```

### Grundregel 2: 2–12 BPE-tokens per fras

TinyASR behåller bara fraser som modellens tokenizer delar upp i **minst 2 och högst 12 delord (tokens)**:

- Vanliga flerstavsord och egennamn kvalificerar nästan alltid, t.ex. `vardagsrummet` (5 tokens) eller
  `Skövde` (3 tokens: `Sk`–`ö`–`vde`).
- Väldigt korta ord som `tv`, `ljud`, `av`, `på`, `i` består ofta av **ett enda token** (ofta med inledande
  mellanslag `▁tv`) och filtreras därför bort tyst av biblioteket. För en TV, skriv hellre ett längre
  namn du faktiskt använder i HA, t.ex. `tv:n i vardagsrummet` är dåligt (för långt med preposition) –
  skriv i stället ett unikt enhetsnamn som `LG-teven` eller `vardagstven`.
- Långa meningar på mer än 12 tokens kapas bort och ger ingen effekt.

### Grundregel 3: Prioritera ordningen och håll listan lagom lång

- Biblioteket läser högst de **första 64 giltiga raderna** (tomma rader och rader som börjar med `#`
  ignoreras av wrappern innan filen läses). Varje fras läggs in i versaler/gemener/stora begynnelsebokstäver
  (original, gemener och Title Case) i sökträdet.
- **Lägg dina viktigaste, mest använda rums- och enhetsnamn överst.**
- Sikta på **15–40 väl valda rader**. Ju fler snarlika eller överlappande fraser du stoppar in, desto större
  risk att modellen trycker in fel ord i andra meningar.

### Grundregel 4: Balansera `phrases_score` mot vanligt tal

- `phrases_score: 2.0` (standard) ger märkbar förbättring på enhetsnamn med minimal påverkan på vanlig dictation.
- Har du mycket svåra eller ovanliga namn kan `2.5` fungera bra.
- Ställ **inte** in `4.0` eller högre i hopp om 100 % träff på ett svårt namn – i tester började då modellen
  hitta på eller blanda in fraser, t.ex. göra om *"Sätt en timer på 10 minuter"* till något med ord från fraslistan.
- Fraslistan används bara när `beam` är minst `2` (med `beam: 1` görs greedy-avkodning utan frasbias).

---

## Prestanda och mätresultat

Testat på **AMD Ryzen 5 3500U** (4 kärnor / 8 trådar, AVX2), pinnat till 4 logiska kärnor (`taskset -c 0-3`),
`threads: 4`, `beam: 4`, `language: sv`.

- **Minne (RAM):** ca **66 MB** i vila, ca **158 MB** med 4 samtidiga klienter.
- **Tystnad / bakgrundsbrus:** Silero VAD filtrerar bort det och servern svarar med tom text på **2–11 ms**.
- **Ljudlängd per kommando:** vanliga Assist-kommandon på ca 2–4 sekunder tar **~130–150 ms** att transkribera
  (exklusive nätverk och HA:s egen ljudinspelning). Mängden ljud som kan tas emot per Wyoming-session är upp till
  120 sekunder, och inaktiva anslutningar stängs automatiskt efter 300 sekunder.

**Ordnoggrannhet (FLEURS `sv_se`, 200 människoklipp):**
- Utan fraser (`beam: 4`): **14,70 % WER** (Word Error Rate).
- Med den medföljande 18-raders fraslistan och `phrases_score: 2.0`: **15,40 % WER**.
  Den lilla ökningen i ren dikterings-WER (0,7 procentenheter) är priset för att modellen ska vara mycket
  bättre på smarta hem-ord och rumsnamn.

**Assist-kommandon (simulerat hus med 24 entiteter, 10 rum, scener och skript, matchat mot
Home Assistants officiella svenska `hassil`-mönster):**
- Av 26 typiska testmeningar matchar 22 de inbyggda svenska grammatiken överhuvudtaget (resten är t.ex.
  *"Vem är det på dörren?"* eller *"Spela musik"* som normalt kräver LLM eller tillägg).
- På kommandon som täcks av husets intents och rum/enheter:
  - Utan fraser: **52,6 %** rätt intent + enhet (fuzzy), **57,7 %** rätt intentnamn.
  - Med standardfraser (`phrases_score: 2.0`): **65–68 %** rätt intent + enhet (fuzzy), **~72 %** rätt intentnamn.

**Råd om svåra enhetsnamn i Assist:**
1. Lägg både ditt talade namn i `phrases` (utan preposition) **och** sätt samma namn som alias på entiteten i Home Assistant.
2. Undvik namn som skiljer sig åt med bara en vokal (t.ex. "Stora lampan" vs "Stålampan" i ljud) – ge dem tydligare namn eller alias.
3. Om du använder en LLM (t.ex. lokal Ollama) som conversation agent istället för ren hassil-tolkning,
   tolererar den större stavningsvariationer i transkriberingen.

---

## Portkonflikt med Whisper eller annan tjänst

Både Whisper (Wyoming) och TinyASR SV använder **10300** som standardport på värden. Om du redan kör
Whisper-add-onet på värdport `10300` kommer TinyASR SV att ge portkonflikt (Address already in use) om du
behåller samma värdportmappning.

**Lösning – ändra bara värdporten, inte add-onets interna port:**

1. Gå till add-onet **TinyASR SV STT → Konfiguration → Nätverk** (i nya HA-versioner ligger portmappningen
   direkt på fliken **Konfiguration** under **Nätverk**).
2. Ändra `10300/tcp` från `10300` till t.ex. **`10301`** (eller stäng av värdportmappningen helt – lämna
   fältet tomt – eftersom Home Assistant når tjänsten direkt via container-nätverket).
3. Spara och starta om add-onet.

Vår automatiska discovery skickar alltid den **interna** adressen `tcp://<container-dns>:10300`, så
Home Assistant kommer att hitta TinyASR SV på rätt port även om värdporten är `10301` eller avstängd!
Använder du manuell integration ska du i stället ange `10301` (din valda värdport).

---

## Tips för mini-PC dygnet runt

För att röstassistenten ska svara direkt även på natten:
- **Stäng av suspend/sömnläge** i BIOS på mini-PC:n (eller sätt Linux/HA OS att aldrig gå i viloläge – HA OS
  gör det normalt inte, men kontrollera BIOS-ströminställningar och "Wake on AC loss" så den startar upp igen
  efter strömavbrott).
- Slå på **Starta vid uppstart** (`boot: auto` är redan standard) och **Bevaka** (Watchdog, valfritt) på
  add-onets Information-sida om du vill att Supervisorn automatiskt ska starta om den vid en oväntad krasch.

---

## Felsökning

### Add-onet syns inte under Upptäckt i Home Assistant

1. Öppna add-onets flik **Logg** och leta efter raden:
   `Registrerad för automatisk upptäckt i Home Assistant (uri: tcp://...:10300)`.
2. Ser du i stället `Ingen Supervisor-token hittades`? Kontrollera att `hassio_api: true` inte ändrats i `config.yaml`.
3. Ser du `Supervisor nekade discovery`? Starta om add-onet eller lägg till integrationen manuellt via
   **Inställningar → Enheter och tjänster → + Lägg till integration → Wyoming Protocol**.
4. Har du raderat config entryn tidigare? Supervisorn sparar discovery-meddelanden. Starta om Home Assistant
   (inte bara add-onet) så läses sparade discovery-meddelanden in igen och erbjuder upptäckt på nytt.

### "Port 10300 is already in use" eller container startar inte

Se avsnittet [Portkonflikt med Whisper eller annan tjänst](#portkonflikt-med-whisper-eller-annan-tjänst) och ändra värdporten.

### Modellen hör fel ord eller ignorerar en fras

1. Slå på **`debug: true`**, spara och starta om add-onet.
2. Säg kommandot högt i din mikrofon/satellit och läs den transkriberade texten i loggen:
   - Felskrivs **namnet**? Lägg till just det exakta skrivsättet i `phrases` (utan inledande verb/preposition)
     och överväg att lägga ett **alias** i Home Assistant för entiteten som stavas som uttalet låter.
   - Kommer fraser från listan **in i meningar där de inte hör hemma**? Sänk `phrases_score` till `1.8` eller `2.0`,
     och ta bort fraser som är för generella eller överlappar andra kommandon.
   - Använder du `beam: 1`? Sätt tillbaka till `beam: 4` – fraslistan fungerar bara med `beam >= 2`.

### Språkfel ("language ... is not supported")

Modellen stödjer bara `nl`, `sv`, `no-Bokmål`/`nb`/`no`, `no-Nynorsk`/`nn`, `da`, `is` och `af`.
Om din Assist-pipeline är inställd på t.ex. engelska (`en-US`) kommer servern att avvisa förfrågan med ett
Wyoming `error`-meddelande. Ställ in röstassistentspråket på **Svenska**.

---

## Uppdateringar och synk mot originalprojekten

Både Taligenkänningen ([`dkaraush/tinyasr`](https://github.com/dkaraush/tinyasr)) och Wyoming-wrappern
([`jarekmor/TinyASR_HomeAssistant`](https://github.com/jarekmor/TinyASR_HomeAssistant)) är unga projekt som uppdateras ofta.
För att du ska få nya förbättringar snabbt **utan** att riskera att ett ofärdigt `main`-bygge från någon annan
ställer till det i din Home Assistant använder vi låsta versioner plus en automatisk uppdateringskedja.

### Låsta versioner (reproducerbara byggen)

- Filen [`upstream.json`](https://github.com/razzietheman/TinyASR-SV/blob/main/upstream.json) i roten är den enda källan
  till vilka exakta commit-hashar som byggs (`tinyasr_rev`, `wrapper_rev`) och vilken modell som bakas in (`model`).
- `tinyasr/Dockerfile` har samma commit som standardvärde (`ARG TINYASR_REV=...`) eftersom Home Assistant bygger
  lokalt direkt från `tinyasr/`-mappen. CI (`Build add-on image`) verifierar automatiskt att `upstream.json`,
  `Dockerfile` och `NOTICE.md` alltid visar samma commits.
- Det innebär att du aldrig råkar bygga en halvfärdig commit bara för att du råkar installera add-onet en viss dag.

### Automatisk uppdateringsrobot (`Sync upstream`)

Workflowet **Sync upstream** (`.github/workflows/sync-upstream.yml`) körs **varje natt kl. 03:23 UTC** (04:23/05:23 svensk tid)
och kan även startas manuellt på GitHub under **Actions → Sync upstream → Run workflow**.

För varje del som ändrats hos originalen görs följande – allt i en tillfällig arbetsmapp först:

1. **Tre-vägs-sammanslagning av wrappern (`jarekmor`):**
   Filer i `tinyasr/src/*.rs`, `tinyasr/patches/*.patch` och `tinyasr/Cargo.toml` slås ihop med `git merge-file`
   mellan gamla upstream-commiten, nya upstream-commiten och våra egna ändringar (`--phrases-score`, `TinyASR SV`-namn,
   svenska/norska språkmappningar m.m.).
2. **Kontroll av `patches/sse.patch` mot nya `tinyasr`:**
   Patchen testas med vanlig `git apply` (utan `.git`-katalog, exakt som i Docker-bygget). Om `dkaraush` flyttat kodrader
   försöker roboten `git apply --3way` och skriver då om patchen automatiskt om sammanslagningen blir helt ren.
   Samma `sse.patch` gör att äldre processorer utan AVX kan bygga, medan din 3500U kör AVX2 som vanligt.
   *Vi använder aldrig `target-cpu=native`, så byggda binärer fungerar alltid på din mini-PC.*
3. **Kompilering, enhetstester och riktigt ljudtest:**
   - `cargo generate-lockfile` (uppdaterar `Cargo.lock` mot nya beroenden) samt `cargo test --release --locked` och
     `cargo build --release --locked`.
   - Röktestet `scripts/wyoming_smoke_test.py` startar servern med **riktig TinyASR-modell och Silero VAD** och testar
     över Wyoming-protokollet: `describe`/`info` (svenska annonseras), `ping`/`pong`, ett **människoinspelat svenskt ljudklipp**
     (från Google FLEURS, kräver max 20 % WER), språkvarianten `sv-SE`, att **ren tystnad ger tom text** (VAD fungerar och
     hallucinerar inte) samt att språkspärren avvisar `en`. Faller något av dessa 6 steg avbryts allt direkt.
4. **Version, changelog och licensfiler:**
   Först när allt ovan är grönt höjs versionen i `tinyasr/config.yaml`, `upstream.json`, `Dockerfile`, `NOTICE.md` och
   `CHANGELOG.md` uppdateras automatiskt.

### Vad händer efteråt?

- **Om något konfliktar eller faller i testerna:** `main` lämnas helt orörd. Roboten skapar (eller kommenterar på)
  ett GitHub-issue med labeln `upstream-sync` där orsaken, loggen och hur du löser det manuellt står förklarat.
- **Om allt lyckas:** Roboten lägger upp en Pull Request (gren `upstream/sync`) och startar hela CI-flödet på den grenen
  (enhetstester, ljud-röktest och **riktig Docker-build** på GitHubs byggare). Både synkjobbet och PR:et måste alltså vara gröna.
  - Vid schemalagd körning (eller manuell körning med `auto_merge` påslaget) slås PR:en automatiskt ihop till `main`,
    en release-tagg `vX.Y.Z` skapas och GHCR-imagen byggs och publiceras i bakgrunden.
  - I Home Assistant på din mini-PC ser du då bara **Uppdatera** på TinyASR SV STT i Add-on Store (eftersom `version` i
    `config.yaml` höjts). Klicka på **Uppdatera** och låt mini-PC:n kompilera om lokalt (5–15 minuter). Om du vill vänta
    med en viss uppdatering gör du inget – din nuvarande version fortsätter fungera offline som vanligt.
  - Vill du granska varje uppdatering manuellt innan den kommer ut: kör **Actions → Sync upstream → Run workflow**
    och stäng av kryssrutan **`auto_merge`** (och gärna `tag_release` om du vill skapa taggen själv efter granskning).

### Manuell körning lokalt

Har du Rust (`1.94`) och Python 3 installerat kan du köra samma synk själv på en dator med internet:

```bash
python3 scripts/sync_upstream.py --bump patch
# Eller för att prova en specifik TinyASR-commit utan att skriva över nuvarande filer om den failar:
python3 scripts/sync_upstream.py --tinyasr-rev <commit-sha> --bump minor
```

Skriptet använder bara Pythons standardbibliotek, `git` och `cargo`. Notera att `sse.patch` endast behövs på äldre
x86-64-processorer utan AVX – din BOSGAME E2 Neo (Ryzen 5 3500U) har AVX2 och påverkas inte av eventuella problem i SSE-fallbacken
så länge bygget går igenom.

---

## Säkerhet

> ⚠️ **Wyoming-protokollet saknar autentisering och kryptering.**

Vem som helst som kan nå port `10300` över nätverket kan skicka ljud till servern och få tillbaka transkriberad text.

- Exponera **aldrig** port `10300` mot internet (ingen port forwarding i routern, ingen publik reverse proxy utan autentisering).
- Använd porten endast på ditt betrodda lokala nätverk (eller helt internt i Home Assistants container-nätverk genom att lämna värdportfältet tomt under Nätverk).
- Lämna `debug: false` i vardagen om du inte vill att dina talade kommandon skrivs i klartext i Home Assistants add-onloggar.

---

## Licens och tack

- Distribueras under **[GPL-3.0-or-later](https://github.com/razzietheman/TinyASR-SV/blob/main/LICENSE)**.
- Bygger på [TinyASR_HomeAssistant](https://github.com/jarekmor/TinyASR_HomeAssistant) av jarekmor (GPL-3.0-or-later), modifierad med `--phrases-score`, visningsnamnet `TinyASR SV`, stöd för norska språkkoder `nb`/`nn`/`no` samt enhetstester.
- Taligenkänningsmotorn [TinyASR](https://github.com/dkaraush/tinyasr) av Dmitrii Karaush (Apache-2.0, inklusive modellvikterna, från och med commit `ded454f`; tidigare GPL-3.0-or-later).
- [Silero VAD](https://github.com/snakers4/silero-vad) används för röstaktivitetsdetektering (MIT-licens).
