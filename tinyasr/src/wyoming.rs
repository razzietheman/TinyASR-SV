//! Wyoming protocol framing: a JSON header line, then optional extra JSON data, then an optional binary payload.

// Based on wyoming-tinyasr by jarekmor (GPL-3.0-or-later), https://github.com/jarekmor/TinyASR_HomeAssistant
use std::io::{self, BufRead, Read, Write};

use serde_json::{Map, Value, json};

/// Limits on what a client can make the server allocate for one event.
const MAX_HEADER: u64 = 64 * 1024;
const MAX_DATA: u64 = 1024 * 1024;
const MAX_PAYLOAD: u64 = 4 * 1024 * 1024;

#[derive(Debug, PartialEq)]
pub struct Event {
    pub kind: String,
    pub data: Map<String, Value>,
    pub payload: Vec<u8>,
}

fn bad(msg: &str) -> io::Error {
    io::Error::new(io::ErrorKind::InvalidData, msg)
}

fn read_block(r: &mut impl Read, header: &Map<String, Value>, key: &str, max: u64) -> io::Result<Vec<u8>> {
    let n = match header.get(key) {
        None | Some(Value::Null) => 0,
        Some(v) => v.as_u64().ok_or_else(|| bad("invalid block length"))?,
    };
    if n > max {
        return Err(bad("event too large"));
    }
    let mut buf = vec![0; n as usize];
    r.read_exact(&mut buf)?;
    Ok(buf)
}

impl Event {
    /// The next event; None when the client has closed the connection between events.
    pub fn read(r: &mut impl BufRead) -> io::Result<Option<Event>> {
        let mut line = Vec::new();
        r.by_ref().take(MAX_HEADER).read_until(b'\n', &mut line)?;
        if line.is_empty() {
            return Ok(None);
        }
        if line.last() != Some(&b'\n') {
            return Err(bad("header is truncated or too long"));
        }
        let Ok(Value::Object(mut header)) = serde_json::from_slice(&line) else {
            return Err(bad("header is not a JSON object"));
        };
        let Some(kind) = header.get("type").and_then(Value::as_str).map(str::to_string) else {
            return Err(bad("header has no type"));
        };
        let mut data = match header.remove("data") {
            Some(Value::Object(d)) => d,
            _ => Map::new(),
        };
        let extra = read_block(r, &header, "data_length", MAX_DATA)?;
        if !extra.is_empty() {
            match serde_json::from_slice(&extra) {
                Ok(Value::Object(e)) => data.extend(e),
                _ => return Err(bad("data is not a JSON object")),
            }
        }
        let payload = read_block(r, &header, "payload_length", MAX_PAYLOAD)?;
        Ok(Some(Event { kind, data, payload }))
    }

    pub fn str(&self, key: &str) -> Option<&str> {
        self.data.get(key).and_then(Value::as_str)
    }

    pub fn strings(&self, key: &str) -> Vec<String> {
        let items = self.data.get(key).and_then(Value::as_array);
        items.into_iter().flatten().filter_map(Value::as_str).map(str::to_string).collect()
    }
}

/// Sends an event without a payload.
pub fn write(w: &mut impl Write, kind: &str, data: &Value) -> io::Result<()> {
    let data = data.to_string();
    let header = json!({"type": kind, "data_length": data.len()});
    w.write_all(format!("{header}\n{data}").as_bytes())?;
    w.flush()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn read(mut b: &[u8]) -> io::Result<Option<Event>> {
        Event::read(&mut b)
    }

    #[test]
    fn reads_inline_data_extra_data_and_payload() {
        let e = read(b"{\"type\":\"audio-chunk\",\"data\":{\"rate\":1,\"width\":2},\"data_length\":14,\"payload_length\":3}\n{\"rate\":16000}abc");
        let e = e.unwrap().unwrap();
        assert_eq!(e.kind, "audio-chunk");
        assert_eq!(e.data["rate"], 16000);
        assert_eq!(e.data["width"], 2);
        assert_eq!(e.payload, b"abc");
    }

    #[test]
    fn end_of_stream_is_not_an_error() {
        assert_eq!(read(b"").unwrap(), None);
    }

    #[test]
    fn rejects_malformed_and_oversized_events() {
        let bad: [&[u8]; 8] = [
            b"{\"type\":\"describe\"}",
            b"hello\n",
            b"[]\n",
            b"{\"data\":{}}\n",
            b"{\"type\":\"a\",\"payload_length\":-1}\n",
            b"{\"type\":\"a\",\"payload_length\":5}\nabc",
            b"{\"type\":\"a\",\"payload_length\":99999999999}\n",
            b"{\"type\":\"a\",\"data_length\":2}\n[]",
        ];
        for b in bad {
            assert!(read(b).is_err(), "{}", String::from_utf8_lossy(b));
        }
        assert!(read(&vec![b'x'; MAX_HEADER as usize + 10]).is_err());
    }

    #[test]
    fn written_events_read_back() {
        let mut b = Vec::new();
        write(&mut b, "transcript", &json!({"text": "Zażółć\ngęślą"})).unwrap();
        let e = read(&b).unwrap().unwrap();
        assert_eq!((e.kind.as_str(), e.str("text")), ("transcript", Some("Zażółć\ngęślą")));
    }
}
