# TinyASR SV STT

**Lokal svensk tal-till-text (STT)** för **Home Assistant Assist** via **Wyoming-protokollet**.
Bygger på [TinyASR_HomeAssistant](https://github.com/jarekmor/TinyASR_HomeAssistant) (wyoming-tinyasr) och taligenkänningsmotorn [TinyASR](https://github.com/dkaraush/tinyasr) med den kompakta INT4-modellen `nl-sv-no-da-is-af` (~38 MB).

- **100 % offline:** Modell och Silero VAD ligger färdiga i imagen. Inga API-nycklar, inget moln, inga nedladdningar efter installation.
- **Snabb och lätt på hårdvaran:** Ca **65–70 MB RAM** i vila (~160 MB under last). På en Ryzen 5 3500U transkriberas ett röstkommando på ~3–4 sekunder i ljud på **~130–150 ms**.
- **Förkonfigurerad för svenska:** Svenska (`sv`) är standardspråk och en startlista med 18 vanliga svenska rum/enhetsord (`phrases`) är inkluderad. I tester höjde den Assist-träffsäkerheten från ~53 % till ~68 % på svåra enhetsnamn.
- **Automatisk upptäckt:** Registrerar sig själv hos Home Assistant via Wyoming-discovery. Du godkänner bara upptäckten under **Inställningar → Enheter och tjänster**.
- **Tystnadsfiltrering med Silero VAD:** Brus och tystnad ger inga felaktiga utrop och hanteras på millisekunder.

## Kom igång på 4 steg

1. **Installera och starta** add-onet. *Observera:* Första installationen kompilerar Rust lokalt på din dator och tar normalt **5–15 minuter** på en mini-PC (det är normalt att fläkten går hårt).
2. Gå till **Inställningar → Enheter och tjänster**, hitta upptäckten **TinyASR SV STT** och klicka **Konfigurera** för att godkänna den.
3. Gå till **Inställningar → Röstassistenter** och välj **Svenska** som språk, **TinyASR SV** som **Tal-till-text** och t.ex. **Kokoro SV** som **Text-till-tal**.
4. Lägg gärna till dina egna rum och enhetsnamn i inställningen **`phrases`** (skriv bara namnet, t.ex. `vardagsrummet` och inte `i vardagsrummet`).

## Viktiga inställningar

- **`beam`** (standard `4`): Behåll `>= 2` om du vill använda fraslistan. `beam: 1` är snabbast men stänger av fraslistan.
- **`threads`** (standard `4`): Optimal för 4-kärniga/8-trådade mini-PC:er och lämnar kraft över till Kokoro TTS.
- **`phrases_score`** (standard `2.0`): Styrkan på fraslistan. `2.0`–`2.5` är bra. För höga värden (över `3.5`–`4`) kan få modellen att blanda in fraser där de inte hör hemma.
- **`debug`** (standard `av`): Slå på för att se exakt vad modellen hör i add-onets logg. Stäng av i normal drift.

## Port och säkerhet

- Wyoming lyssnar på containerport **`10300/tcp`** (mappas till `10300` på värden som standard).
- **Har du redan Whisper på port 10300?** Ändra värdporten under **Konfiguration → Nätverk** till t.ex. `10301` (eller lämna värdporten tom). Automatisk upptäckt påverkas inte eftersom den använder container-nätverkets interna adress och port.
- **Säkerhet:** Wyoming saknar lösenord och kryptering. Exponera aldrig port `10300` mot internet.

## Fullständig dokumentation

Läs den fullständiga svenska dokumentationen i **[DOCS.md på GitHub](https://github.com/razzietheman/TinyASR-SV/blob/main/DOCS.md)** – med tips om fraslistan (2–12 tokens, rätt/fel-exempel), portkonflikter, prestandamätningar och felsökning.

## Automatiska uppdateringar från originalprojekten

Add-onet låser TinyASR och Wyoming-wrappern till testade versioner men följs automatiskt upp mot originalen (`dkaraush/tinyasr` och `jarekmor/TinyASR_HomeAssistant`) varje natt via GitHub Actions. Nya versioner måste passera enhetstester och ett riktigt ljudtest med svenskt tal innan de får bli en ny versionsknapp här i Home Assistant. Mer info i [DOCS.md](https://github.com/razzietheman/TinyASR-SV/blob/main/DOCS.md#uppdateringar-och-synk-mot-originalprojekten).

## Licens och attribution

- **GPL-3.0-or-later** (se `LICENSE` och `NOTICE.md` i repot).
- Taligenkänning: [TinyASR](https://github.com/dkaraush/tinyasr) av Dmitrii Karaush (Apache-2.0 för bibliotek och modellvikter från commit `ded454f`; tidigare GPL-3.0-or-later).
- Wrapper baserad på [wyoming-tinyasr (TinyASR_HomeAssistant)](https://github.com/jarekmor/TinyASR_HomeAssistant) av jarekmor (GPL-3.0-or-later), utökad med `--phrases-score`, `nb`/`nn`-språkstöd och `TinyASR SV`-namn.
- VAD: [Silero VAD](https://github.com/snakers4/silero-vad) (MIT).
