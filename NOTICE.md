# Upphovsrätt och attribution (Notice)

TinyASR SV STT är ett Home Assistant-tillägg för lokal svensk tal-till-text.
Allt projektarbete i detta repository distribueras under **GNU General Public License v3.0 (eller senare)** – se `LICENSE`.

## Komponenter och licenser

### TinyASR (bibliotek och modellvikter)
- **Källa:** https://github.com/dkaraush/tinyasr
- **Upphovsman:** Dmitrii Karaush
- **Licens:** GPL-3.0-or-later (gäller även modellvikterna, inklusive `nl-sv-no-da-is-af.tzf.gz` som packas upp i Docker-imagen).
- **Fastställd version vid bygget:** commit `39021c5372df3d311c9968583c60331e03ab097b` samt patchen `tinyasr/patches/sse.patch` (SSSE3/SSE2-int8-fallback på äldre x86-64-processorer utan AVX).

### Wyoming-wrapper (`wyoming-tinyasr`)
- **Källa:** https://github.com/jarekmor/TinyASR_HomeAssistant (`wyoming-tinyasr`)
- **Fastställd bas:** commit `2cc7e8d226c2db316ff58b6b8fdf6365e7201905`
- **Licens:** GPL-3.0-or-later
- **Våra ändringar:**
  - `--phrases-score` som flagga för att styra fras-biasningens styrka.
  - Tydligt visningsnamn `TinyASR SV` i Wyoming `info` så att entiteten heter begripligt i Home Assistant.
  - Språkupplösning även för norska `nb`/`nn`/`no` (mappas till `no-Bokmål`/`no-Nynorsk`) och ytterligare enhetstester.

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
