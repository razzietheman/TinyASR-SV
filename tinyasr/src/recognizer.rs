//! One spoken request in, text out.
//! Wrapper based on jarekmor/wyoming-tinyasr (GPL-3.0-or-later), extended for TinyASR SV.

use tinyasr::{Models, Transcription, Word};

pub struct Recognizer {
    pub models: Models,
    /// Used when the client names no language.
    pub language: String,
    pub beam: usize,
    /// Phrases (device and room names) the beam search is nudged towards.
    pub phrases: Vec<String>,
    pub phrases_score: f32,
}

impl Recognizer {
    /// The model's code for a requested language: "sv", "SV" and "sv-SE" all mean "sv".
    pub fn resolve(&self, asked: Option<&str>) -> Result<String, String> {
        resolve_lang(asked, &self.language, &self.models.langs())
    }

    /// `lang`: a code from [`Self::resolve`]. `extra`: phrases sent with this request.
    pub fn transcribe(&self, pcm: &[f32], lang: &str, extra: &[String]) -> Result<String, String> {
        let text = self.pass(pcm, lang, extra, self.beam)?;
        if text.is_empty() && self.beam > 1 {
            // the beam search can come out empty on a very short command the greedy search does hear
            return self.pass(pcm, lang, &[], 1);
        }
        Ok(text)
    }

    fn pass(&self, pcm: &[f32], lang: &str, extra: &[String], beam: usize) -> Result<String, String> {
        let mut t = Transcription::new(&self.models, lang, beam)?;
        let phrases: Vec<&str> = self.phrases.iter().chain(extra).map(String::as_str).collect();
        if beam > 1 && !phrases.is_empty() {
            t.set_context_phrases(&phrases, self.phrases_score); // 0: the library's default strength
        }
        t.push(pcm);
        t.finish();
        Ok(join(t.flatten()))
    }
}

fn resolve_lang(asked: Option<&str>, default: &str, langs: &[&str]) -> Result<String, String> {
    let raw = asked.map(str::trim).filter(|l| !l.is_empty()).unwrap_or(default);
    let lower = raw.to_ascii_lowercase();
    let base = lower.split(['-', '_']).next().unwrap_or(&lower);

    let find = |code: &str| {
        langs
            .iter()
            .find(|c| c.eq_ignore_ascii_case(code))
            .map(|c| c.to_string())
    };

    if let Some(found) = find(raw).or_else(|| find(base)) {
        return Ok(found);
    }

    // Home Assistant uses "nb"/"nn" for Norwegian; this model uses "no-Bokmål"/"no-Nynorsk".
    let aliases: &[&str] = match base {
        "nb" => &["no-bokmål", "no"],
        "nn" => &["no-nynorsk", "no"],
        "no" => &["no", "no-bokmål"],
        _ => &[],
    };
    for alias in aliases {
        if let Some(found) = find(alias) {
            return Ok(found);
        }
    }

    Err(format!("language {raw:?} is not supported, only: {}", langs.join(", ")))
}

fn join(words: impl Iterator<Item = Word>) -> String {
    let mut text = String::new();
    for w in words {
        if !w.join && !text.is_empty() {
            text.push(' ');
        }
        text.push_str(&w.text);
    }
    text.trim().to_string()
}

#[cfg(test)]
mod tests {
    use super::*;

    const LANGS: [&str; 7] = ["nl", "sv", "no-Bokmål", "no-Nynorsk", "da", "is", "af"];

    #[test]
    fn resolves_swedish_and_regional_variants() {
        assert_eq!(resolve_lang(None, "sv", &LANGS).unwrap(), "sv");
        assert_eq!(resolve_lang(Some(""), "sv", &LANGS).unwrap(), "sv");
        assert_eq!(resolve_lang(Some("sv"), "sv", &LANGS).unwrap(), "sv");
        assert_eq!(resolve_lang(Some("sv-SE"), "sv", &LANGS).unwrap(), "sv");
        assert_eq!(resolve_lang(Some("SV_se"), "sv", &LANGS).unwrap(), "sv");
        assert_eq!(resolve_lang(Some("da-DK"), "sv", &LANGS).unwrap(), "da");
    }

    #[test]
    fn maps_norwegian_home_assistant_codes() {
        assert_eq!(resolve_lang(Some("nb"), "sv", &LANGS).unwrap(), "no-Bokmål");
        assert_eq!(resolve_lang(Some("nb-NO"), "sv", &LANGS).unwrap(), "no-Bokmål");
        assert_eq!(resolve_lang(Some("nn-NO"), "sv", &LANGS).unwrap(), "no-Nynorsk");
        assert_eq!(resolve_lang(Some("no"), "sv", &LANGS).unwrap(), "no-Bokmål");
    }

    #[test]
    fn rejects_unsupported_languages() {
        assert!(resolve_lang(Some("en"), "sv", &LANGS).is_err());
        assert!(resolve_lang(Some("en-US"), "sv", &LANGS).is_err());
        assert!(resolve_lang(Some("de"), "sv", &LANGS).is_err());
    }

    #[test]
    fn joins_words() {
        let w = |t: &str, join| Word { text: t.into(), start: 0.0, end: 0.0, join };
        assert_eq!(
            join([w("Tänd", false), w("lampan", false), w(".", true)].into_iter()),
            "Tänd lampan."
        );
        assert_eq!(
            join([w("Släck", false), w("skrivbordslampan", false)].into_iter()),
            "Släck skrivbordslampan"
        );
        assert_eq!(join([].into_iter()), "");
    }
}
