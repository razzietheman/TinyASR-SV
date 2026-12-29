//! The Wyoming speech-to-text service: one thread per connection.

// Based on wyoming-tinyasr by jarekmor (GPL-3.0-or-later), https://github.com/jarekmor/TinyASR_HomeAssistant
use std::io::{self, BufReader};
use std::net::{TcpListener, TcpStream};
use std::sync::Arc;
use std::time::{Duration, Instant};

use serde_json::{Value, json};

use crate::recognizer::Recognizer;
use crate::wyoming::{self, Event};

const RATE: usize = 16_000;
/// Longest request; audio after it is ignored.
const MAX_SECONDS: usize = 120;
/// A connection with nothing to say for this long is closed.
const IDLE: Duration = Duration::from_secs(300);

pub fn run(listener: TcpListener, rec: Arc<Recognizer>, debug: bool) {
    for stream in listener.incoming() {
        let stream = match stream {
            Ok(s) => s,
            Err(e) => {
                eprintln!("accept: {e}");
                std::thread::sleep(Duration::from_millis(200)); // e.g. out of file descriptors
                continue;
            }
        };
        let rec = rec.clone();
        let spawned = std::thread::Builder::new().spawn(move || {
            if let Err(e) = serve(stream, &rec, debug) {
                // clients drop the connection as they like; only say so when debugging
                if debug || e.kind() == io::ErrorKind::InvalidData {
                    eprintln!("connection: {e}");
                }
            }
        });
        if let Err(e) = spawned {
            eprintln!("cannot start a thread: {e}");
        }
    }
}

#[derive(Default)]
struct Request {
    language: Option<String>,
    phrases: Vec<String>,
    pcm: Vec<f32>,
    /// Why the audio cannot be used; reported when the request ends.
    error: Option<String>,
}

fn serve(stream: TcpStream, rec: &Recognizer, debug: bool) -> io::Result<()> {
    stream.set_nodelay(true)?;
    stream.set_read_timeout(Some(IDLE))?;
    stream.set_write_timeout(Some(Duration::from_secs(30)))?;
    let mut out = stream.try_clone()?;
    let mut input = BufReader::new(stream);
    let mut req = Request::default();
    while let Some(ev) = Event::read(&mut input)? {
        match ev.kind.as_str() {
            "describe" => wyoming::write(&mut out, "info", &info(rec))?,
            "ping" => wyoming::write(&mut out, "pong", &json!({"text": ev.str("text")}))?,
            "transcribe" => {
                req.language = ev.str("language").map(str::to_string);
                req.phrases = ev.strings("transcript_names");
                req.phrases.extend(ev.strings("transcript_terms"));
            }
            "audio-start" => {
                req.pcm.clear();
                req.error = None;
            }
            "audio-chunk" => add_audio(&mut req, &ev),
            "audio-stop" => {
                let req = std::mem::take(&mut req);
                match answer(req, rec, debug) {
                    Ok(t) => wyoming::write(&mut out, "transcript", &t)?,
                    Err(e) => {
                        eprintln!("request failed: {e}");
                        wyoming::write(&mut out, "error", &json!({"text": e, "code": "stt-error"}))?;
                    }
                }
            }
            _ => {} // the protocol asks to ignore unknown events
        }
    }
    Ok(())
}

fn add_audio(req: &mut Request, ev: &Event) {
    let get = |k: &str| ev.data.get(k).and_then(Value::as_u64);
    let format = (get("rate"), get("width"), get("channels"));
    if format != (Some(RATE as u64), Some(2), Some(1)) {
        req.error = Some("audio must be 16 kHz, 16-bit, mono".into());
        return;
    }
    let room = (MAX_SECONDS * RATE).saturating_sub(req.pcm.len());
    let samples = ev.payload.as_chunks::<2>().0;
    req.pcm.extend(samples.iter().take(room).map(|b| i16::from_le_bytes(*b) as f32 / 32768.0));
}

fn answer(req: Request, rec: &Recognizer, debug: bool) -> Result<Value, String> {
    if let Some(e) = req.error {
        return Err(e);
    }
    let lang = rec.resolve(req.language.as_deref())?;
    let start = Instant::now();
    let text = rec.transcribe(&req.pcm, &lang, &req.phrases)?;
    let (secs, ms) = (req.pcm.len() as f32 / RATE as f32, start.elapsed().as_millis());
    if debug {
        eprintln!("{lang}: {secs:.1} s of audio in {ms} ms: {text:?}");
    } else {
        eprintln!("{lang}: {secs:.1} s of audio in {ms} ms");
    }
    Ok(json!({"text": text, "language": lang}))
}

fn info(rec: &Recognizer) -> Value {
    let by = json!({"name": "Dmitrii Karaush", "url": "https://github.com/dkaraush/tinyasr"});
    let langs = rec.models.langs();
    json!({
        "asr": [{
            "name": "TinyASR SV",
            "description": "TinyASR SV speech-to-text (based on TinyASR)",
            "attribution": by,
            "installed": true,
            "version": env!("CARGO_PKG_VERSION"),
            "requires_external_vad": true,
            "supports_transcript_streaming": false,
            "models": [{
                "name": "tinyasr-sv-nl-sv-no-da-is-af",
                "description": format!("TinyASR SV ({})", langs.join(", ")),
                "attribution": by,
                "installed": true,
                "version": null,
                "languages": langs,
            }],
        }],
        "tts": [], "handle": [], "intent": [], "wake": [], "mic": [], "snd": [],
        "satellite": null,
    })
}
