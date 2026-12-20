// SPDX-License-Identifier: GPL-3.0-only
// Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
//
// The command follows Sony-PMCA-RE's SonyExtCmdCamera.getCameraInfo (ma1co, MIT).
// Sony-PMCA-RE: https://github.com/ma1co/Sony-PMCA-RE, MIT licence, Copyright (c) 2015 ma1co (the licence's text is in
// apps/desktop/src-tauri/THIRD_PARTY_LICENSES.txt).

//! The model query in Mass Storage mode: Sony's external command 0x7A, DevInfoSender GetModelInfo, as PMCA-RE's
//! `getCameraInfo` sends it. It asks; it changes nothing.
//!
//! Only this one query can be built here: the command group and the command are constants, not parameters, so none of
//! the family's other commands (power off, the app installer, Wi-Fi settings) can leave through this module. The
//! firmware version is not in this answer: PMCA-RE reads it with the firmware updater's commands, which are never
//! sent from here.
//!
//! The answer also carries the camera's serial number. It is not read: parsing stops after the model code.

use super::msc::{self, cbw, status_or_sense};
use crate::{Error, Transport};
use std::time::{Duration, Instant};

/// The SCSI operation code of Sony's external commands.
pub const OP_EXT_CMD: u8 = 0x7A;
/// DevInfoSender's command group, and its GetModelInfo command.
pub const GROUP_DEV_INFO: u32 = 1;
pub const GET_MODEL_INFO: u16 = 1;
/// Each phase moves this many bytes, as PMCA-RE sends them.
pub const BUFFER: usize = 0x2000;
/// The header in front of the request and the answer: data size (u32), command (u16), direction (u16), 8 reserved.
pub const HEADER: usize = 16;
/// The sense a busy camera answers with; PMCA-RE then sends the same command again.
pub const SENSE_BUSY: (u8, u8, u8) = (0x9, 0x81, 0x81);
/// How long busy answers are tried again before giving up (PMCA-RE tries for ever). A camera that shows "Check the
/// connected device" (its Mass Storage not ready, sense 2/4/1) answers busy for as long as it shows it: an A7 IV took
/// about 2 s a try that way, and the kits never ask this query, so it is not waited on for long.
pub const BUSY_FOR: Duration = Duration::from_secs(10);

/// The 12-byte command block: 0x7A, the group (u32, little-endian), seven zeros.
pub fn command_block() -> [u8; 12] {
    let mut c = [0u8; 12];
    c[0] = OP_EXT_CMD;
    c[1..5].copy_from_slice(&GROUP_DEV_INFO.to_le_bytes());
    c
}

/// The request: the header for GetModelInfo with no data, padded with zeros to the buffer size.
pub fn request() -> Vec<u8> {
    let mut r = Vec::with_capacity(BUFFER);
    r.extend_from_slice(&0u32.to_le_bytes());
    r.extend_from_slice(&GET_MODEL_INFO.to_le_bytes());
    r.extend_from_slice(&0u16.to_le_bytes());
    r.resize(BUFFER, 0);
    r
}

/// What the camera says about itself. No serial number.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ModelInfo {
    /// For example "ILCE-7M4".
    pub model: String,
    /// The five-byte model code, in hex.
    pub model_code: String,
    /// The names of the keys in the answer's property list (names only: values can be private).
    pub plist_keys: Vec<String>,
}

fn take<'a>(data: &'a [u8], at: &mut usize, n: usize, what: &str) -> Result<&'a [u8], Error> {
    let end = at
        .checked_add(n)
        .filter(|e| *e <= data.len())
        .ok_or_else(|| Error::Stopped(format!("the model answer is too short for {what}")))?;
    let s = &data[*at..end];
    *at = end;
    Ok(s)
}

/// The key names of a property list, `<key>…</key>`.
pub fn plist_key_names(plist: &[u8]) -> Vec<String> {
    let text = String::from_utf8_lossy(plist);
    let mut keys = Vec::new();
    let mut rest = text.as_ref();
    while let Some(i) = rest.find("<key>") {
        rest = &rest[i + 5..];
        let Some(j) = rest.find("</key>") else { break };
        keys.push(rest[..j].trim().to_string());
        rest = &rest[j + 6..];
    }
    keys
}

/// The answer: the header (its data size says how much follows), then the property list's size and bytes, four
/// bytes, the model name's length and text, and the model code. The serial number after it is left unread.
pub fn parse_answer(data: &[u8]) -> Result<ModelInfo, Error> {
    if data.len() < HEADER {
        return Err(Error::Stopped(format!(
            "the model answer is {} bytes",
            data.len()
        )));
    }
    let size = u32::from_le_bytes([data[0], data[1], data[2], data[3]]) as usize;
    let body = data
        .get(HEADER..HEADER.saturating_add(size))
        .ok_or_else(|| {
            Error::Stopped(format!("the model answer says {size} bytes but has fewer"))
        })?;
    let mut at = 0;
    let n = take(body, &mut at, 4, "the property list's size")?;
    let plist_len = u32::from_le_bytes([n[0], n[1], n[2], n[3]]) as usize;
    let plist = take(body, &mut at, plist_len, "the property list")?;
    take(body, &mut at, 4, "the field after the property list")?;
    let len = take(body, &mut at, 1, "the model name's length")?[0] as usize;
    let model = String::from_utf8_lossy(take(body, &mut at, len, "the model name")?)
        .trim_end_matches('\0')
        .to_string();
    let code: String = take(body, &mut at, 5, "the model code")?
        .iter()
        .map(|b| format!("{b:02x}"))
        .collect();
    if model.is_empty() {
        return Err(Error::Stopped("the camera gave an empty model name".into()));
    }
    Ok(ModelInfo {
        model,
        model_code: code,
        plist_keys: plist_key_names(plist),
    })
}

fn is_stall(e: &Error) -> bool {
    matches!(e, Error::Transport(msg) if msg.to_ascii_lowercase().contains("stall"))
}

/// One phase of the query: its data, or `None` when the camera still answered busy at `until`.
fn phase(
    t: &mut dyn Transport,
    read: bool,
    say: &mut dyn FnMut(String),
    until: Instant,
) -> Result<Option<Vec<u8>>, Error> {
    let block = command_block();
    loop {
        let (data, stalled) = if read {
            t.write(&cbw(&block, BUFFER as u32, true))?;
            match t.read(BUFFER) {
                Ok(d) => (d, false),
                Err(e) if is_stall(&e) => {
                    t.clear_halt_in()?;
                    (Vec::new(), true)
                }
                Err(e) => return Err(e),
            }
        } else {
            t.write(&cbw(&block, BUFFER as u32, false))?;
            t.write(&request())?;
            (Vec::new(), false)
        };
        match status_or_sense(t)? {
            None if stalled => {
                return Err(Error::Transport(
                    "mass storage: model query read stalled with OK status".into(),
                ))
            }
            None => return Ok(Some(data)),
            Some(SENSE_BUSY) => {
                if Instant::now() >= until {
                    say("The camera is still busy; not asked again".into());
                    return Ok(None);
                }
                say("The camera is busy; asking again".into());
                std::thread::sleep(Duration::from_millis(100));
            }
            Some((k, a, q)) => {
                return Err(Error::Camera(format!(
                    "the camera refused the model query (sense 0x{k:x} 0x{a:x} 0x{q:x}): it may not support it. Nothing was changed."
                )))
            }
        }
    }
}

/// What the model query came to: the model, or a camera that answered busy until the time ran out.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum ModelAnswer {
    Model(ModelInfo),
    Busy,
}

/// The whole query on a camera in Mass Storage: TEST UNIT READY and INQUIRY (it must say Sony DSC or Camcorder; after a
/// USB link reset if they get no answer, [`msc::identify_or_reset`]), then GetModelInfo's two phases, asked again while
/// the camera answers busy, for at most `busy_for`. Returns what it came to and a log.
pub fn ask_model(
    t: &mut dyn Transport,
    busy_for: Duration,
) -> Result<(ModelAnswer, Vec<String>), Error> {
    let mut log = Vec::new();
    let answer = ask_model_logged(t, busy_for, &mut |line| log.push(line))?;
    Ok((answer, log))
}

/// [`ask_model`], each log line handed to `say` as it happens (the app shows them while the query runs).
pub fn ask_model_logged(
    t: &mut dyn Transport,
    busy_for: Duration,
    say: &mut dyn FnMut(String),
) -> Result<ModelAnswer, Error> {
    let who = msc::identify_or_reset(t, say)?;
    say(format!("INQUIRY: {} {}", who.vendor, who.product));
    if !who.is_sony_camera() {
        return Err(Error::Refused(format!(
            "the mass-storage device says it is \"{} {}\", not a Sony camera. Nothing else was sent.",
            who.vendor, who.product
        )));
    }
    let until = Instant::now() + busy_for;
    if phase(t, false, say, until)?.is_none() {
        return Ok(ModelAnswer::Busy);
    }
    say("Model query sent (Sony command 0x7A, GetModelInfo)".into());
    let Some(answer) = phase(t, true, say, until)? else {
        return Ok(ModelAnswer::Busy);
    };
    let info = parse_answer(&answer)?;
    say(format!(
        "Model: {} (code {}); property list keys: {}",
        info.model,
        info.model_code,
        if info.plist_keys.is_empty() {
            "none".to_string()
        } else {
            info.plist_keys.join(", ")
        }
    ));
    Ok(ModelAnswer::Model(info))
}

/// The query, where only a model will do: a camera still busy after `BUSY_FOR` stops it.
pub fn query_model(t: &mut dyn Transport) -> Result<(ModelInfo, Vec<String>), Error> {
    match ask_model(t, BUSY_FOR)? {
        (ModelAnswer::Model(info), log) => Ok((info, log)),
        (ModelAnswer::Busy, _) => Err(Error::Stopped(busy_text())),
    }
}

/// Why a busy camera's model is not known, for the person.
pub fn busy_text() -> String {
    format!(
        "the camera answered \"busy\" to its model query for {} s, as it does while its Mass Storage is not ready \
         (it may show \"Check the connected device\"). Nothing was changed",
        BUSY_FOR.as_secs()
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_command_and_request_are_pmca_res_bytes() {
        assert_eq!(command_block(), [0x7A, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]);
        let r = request();
        assert_eq!(r.len(), BUFFER);
        assert_eq!(&r[..8], &[0, 0, 0, 0, 1, 0, 0, 0]);
        assert!(r[8..].iter().all(|b| *b == 0));
    }

    #[test]
    fn key_names_only() {
        let p = b"<plist><dict><key>A</key><string>x</string><key> B </key><integer>1</integer></dict></plist>";
        assert_eq!(plist_key_names(p), vec!["A", "B"]);
    }

    #[test]
    fn stalled_read_clears_halt_reads_busy_sense_and_retries() {
        use std::collections::VecDeque;

        struct Mock {
            reads: VecDeque<Result<Vec<u8>, Error>>,
            cleared: usize,
        }
        impl Transport for Mock {
            fn write(&mut self, _: &[u8]) -> Result<(), Error> {
                Ok(())
            }
            fn read(&mut self, _: usize) -> Result<Vec<u8>, Error> {
                self.reads
                    .pop_front()
                    .unwrap_or_else(|| Err(Error::Transport("unexpected read".into())))
            }
            fn vendor_out(&mut self, _: u8, _: u16, _: u16) -> Result<(), Error> {
                Ok(())
            }
            fn product_id(&self) -> u16 {
                0x0e72
            }
            fn clear_halt_in(&mut self) -> Result<(), Error> {
                self.cleared += 1;
                Ok(())
            }
        }

        let ok_csw = || {
            let mut b = vec![0u8; 13];
            b[..4].copy_from_slice(b"USBS");
            b
        };
        let fail_csw = || {
            let mut b = ok_csw();
            b[12] = 1;
            b
        };
        let mut busy_sense = vec![0u8; 18];
        busy_sense[2] = 0x09;
        busy_sense[12] = 0x81;
        busy_sense[13] = 0x81;

        let plist = b"<plist><key>Version</key></plist>";
        let model = b"ZV-E1";
        let code = [0x00u8, 0x32, 0x85, 0x42, 0x30];
        let mut body = Vec::new();
        body.extend_from_slice(&(plist.len() as u32).to_le_bytes());
        body.extend_from_slice(plist);
        body.extend_from_slice(&0u32.to_le_bytes());
        body.push(model.len() as u8);
        body.extend_from_slice(model);
        body.extend_from_slice(&code);
        let mut answer = Vec::new();
        answer.extend_from_slice(&(body.len() as u32).to_le_bytes());
        answer.extend_from_slice(&[0u8; 12]);
        answer.extend_from_slice(&body);

        let mut mock = Mock {
            reads: VecDeque::from([
                Err(Error::Transport("bulk read: endpoint stalled".into())),
                Ok(fail_csw()),
                Ok(busy_sense),
                Ok(ok_csw()),
                Ok(answer),
                Ok(ok_csw()),
            ]),
            cleared: 0,
        };
        let mut said = Vec::new();
        let got = phase(
            &mut mock,
            true,
            &mut |s| said.push(s),
            Instant::now() + Duration::from_secs(2),
        )
        .expect("recovers after stall + SENSE_BUSY");
        assert_eq!(mock.cleared, 1);
        assert!(said.iter().any(|s| s.contains("busy")));
        let info = parse_answer(&got.expect("data")).expect("parses");
        assert_eq!(info.model, "ZV-E1");
        assert_eq!(info.model_code, "0032854230");

        let mut bad_mock = Mock {
            reads: VecDeque::from([
                Err(Error::Transport("bulk read: endpoint stalled".into())),
                Ok(ok_csw()),
            ]),
            cleared: 0,
        };
        let err = phase(
            &mut bad_mock,
            true,
            &mut |_| {},
            Instant::now() + Duration::from_secs(2),
        )
        .unwrap_err();
        assert_eq!(bad_mock.cleared, 1);
        assert!(err.text().contains("stalled with OK status"), "{}", err.text());
    }
}
