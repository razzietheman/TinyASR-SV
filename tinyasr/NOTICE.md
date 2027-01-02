# Upphovsrätt och attribution (Notice)

TinyASR SV STT är ett Home Assistant-tillägg för lokal svensk tal-till-text.
Allt projektarbete i detta repository distribueras under **GNU General Public License v3.0 (eller senare)** – se `LICENSE`.

## Komponenter och licenser

De exakta commit-hasharna som byggs uppdateras automatiskt i `upstream.json` (och speglas i commit-raderna nedan av vår uppdateringssynk).

### TinyASR (bibliotek och modellvikter)
- **Källa:** https://github.com/dkaraush/tinyasr
- **Upphovsman:** Dmitrii Karaush
- **Licens:** Apache-2.0 (gäller bibliotek och modellvikter enligt TinyASR:s `Cargo.toml` och `LICENSE` vid den fastställda commiten, inklusive `nl-sv-no-da-is-af.tzf.gz` som packas upp i Docker-imagen). Licensfilen medföljer i imagen under `/usr/share/licenses/tinyasr-sv/LICENSE-TinyASR`.
- **Licenshistorik:** TinyASR var tidigare GPL-3.0-or-later (med `LICENSE-EXCEPTION.md` för app-butiker) och bytte uppströms till Apache-2.0 i commit `ded454f` (2026-12-29). Tillägg `v1.1.0`/`v1.1.1` innehöll GPL-licensierad TinyASR; från `v1.1.2` är TinyASR Apache-2.0. Själva tillägget och wrappern är fortsatt GPL-3.0-or-later.
- **Träningsdata (uppgift från TinyASR:s README):** Modellerna är främst tränade på [YODAS v3](https://huggingface.co/datasets/espnet/yodas3) (ESPnet, CC BY 3.0), ett Creative Commons-korpus.
- **Fastställd version vid bygget:** commit `82df8aaa266baacd80f54f80459028dd24e55b31` samt patchen `tinyasr/patches/sse.patch` (SSSE3/SSE2-int8-fallback på äldre x86-64-processorer utan AVX).

### Wyoming-wrapper (`wyoming-tinyasr`)
- **Källa:** https://github.com/jarekmor/TinyASR_HomeAssistant (`wyoming-tinyasr`)
- **Fastställd bas:** commit `5e23a6811490fdc357d161fa02e7e0a2c9d5e6ca`
- **Licens:** GPL-3.0-or-later
- **Våra ändringar:**
  - `--phrases-score` som flagga för att styra fras-biasningens styrka.
  - Tydligt visningsnamn `TinyASR SV` i Wyoming `info` så att entiteten heter begripligt i Home Assistant.
  - Språkupplösning även för norska `nb`/`nn`/`no` (mappas till `no-Bokmål`/`no-Nynorsk`) och ytterligare enhetstester.

### Google FLEURS (endast testljud i källkoden, ingår ej i drift-imagen)
- **Fil:** `tinyasr/tests/fixtures/sv_sample.wav` – utdrag ur testuppsättningen `sv_se` från Google FLEURS (originalfil `13042385568716048661.wav`, omkodat till 16 kHz PCM16-mono).
- **Källa:** https://huggingface.co/datasets/google/fleurs
- **Licens:** CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Används endast av automatiska röktest (`scripts/wyoming_smoke_test.py`) och distribueras inte i add-onets körningsimage.

### Silero VAD (röstaktivitetsdetektering)
- **Fil i imagen:** `silero_vad.onnx` (hämtas från TinyASR-repots `models/silero_vad.onnx.gz` vid bygget).
- **Källa:** https://github.com/snakers4/silero-vad
- **Licens:** MIT – full licensetext nedan:

```
MIT License

Copyright (c) 2020-present Silero Team

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
