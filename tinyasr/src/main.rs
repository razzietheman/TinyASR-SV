//! TinyASR speech-to-text for Home Assistant, over the Wyoming protocol.

// Based on wyoming-tinyasr by jarekmor (GPL-3.0-or-later), https://github.com/jarekmor/TinyASR_HomeAssistant
mod recognizer;
mod server;
mod wyoming;

use std::net::TcpListener;
use std::process::ExitCode;
use std::str::FromStr;
use std::sync::Arc;

use recognizer::Recognizer;

const USAGE: &str = "usage: wyoming-tinyasr --model FILE.tzf --vad silero_vad.onnx [options]
  --listen ADDR:PORT  where to listen (0.0.0.0:10300)
  --language CODE     when the client names none (the model's first)
  --threads N         CPU threads (4)
  --beam N            1: fastest, 4: most accurate (4)
  --phrases-score S   context bonus per token (0: default 1.3)
  --phrases FILE      device and room names to favour, one per line
  --debug             log what was said";

fn num<T: FromStr>(flag: &str, v: &str) -> Result<T, String> {
    v.parse().map_err(|_| format!("{flag}: bad value {v:?}"))
}

fn read_phrases(path: &str) -> Result<Vec<String>, String> {
    let text = std::fs::read_to_string(path).map_err(|e| format!("{path}: {e}"))?;
    let lines = text.lines().map(str::trim);
    Ok(lines.filter(|l| !l.is_empty() && !l.starts_with('#')).map(str::to_string).collect())
}

fn run() -> Result<(), String> {
    let (mut model, mut vad, mut language) = (None, None, None);
    let mut listen = "0.0.0.0:10300".to_string();
    let (mut threads, mut beam, mut phrases, mut debug, mut phrases_score) = (4usize, 4usize, Vec::new(), false, 0.0f32);
    let mut args = std::env::args().skip(1);
    while let Some(flag) = args.next() {
        match flag.as_str() {
            "--debug" => {
                debug = true;
                continue;
            }
            "-h" | "--help" => {
                println!("{USAGE}");
                return Ok(());
            }
            _ => {}
        }
        let mut value = || args.next().ok_or_else(|| format!("{flag}: missing value"));
        match flag.as_str() {
            "--model" => model = Some(value()?),
            "--vad" => vad = Some(value()?),
            "--listen" => listen = value()?,
            "--language" => language = Some(value()?),
            "--threads" => threads = num(&flag, &value()?)?,
            "--beam" => beam = num(&flag, &value()?)?,
            "--phrases" => phrases = read_phrases(&value()?)?,
            "--phrases-score" => phrases_score = num(&flag, &value()?)?,
            _ => return Err(format!("unknown option {flag}\n{USAGE}")),
        }
    }
    let (Some(model), Some(vad)) = (model, vad) else {
        return Err(USAGE.into());
    };
    if threads == 0 || beam == 0 {
        return Err("--threads and --beam must be at least 1".into());
    }

    let mut models = tinyasr::Models::load_file(&model, &vad).map_err(|e| format!("{model}: {e}"))?;
    models.set_threads(threads);
    let first = models.langs().first().ok_or("the model names no language")?.to_string();
    let mut rec = Recognizer { models, language: first, beam, phrases, phrases_score };
    if let Some(l) = language {
        rec.language = rec.resolve(Some(&l))?;
    }

    let listener = TcpListener::bind(&listen).map_err(|e| format!("{listen}: {e}"))?;
    eprintln!(
        "listening on {listen}; languages: {}; default: {}; threads: {threads}; beam: {beam}; phrases: {}",
        rec.models.langs().join(", "),
        rec.language,
        rec.phrases.len()
    );
    server::run(listener, Arc::new(rec), debug);
    Ok(())
}

fn main() -> ExitCode {
    match run() {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("{e}");
            ExitCode::FAILURE
        }
    }
}
