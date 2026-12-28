// SPDX-License-Identifier: GPL-3.0-only
// Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
// Copyright (C) 2026 Maximapple (contributor; see NOTICE)

//! Locale-independent parsing of `pnputil /enum-drivers` output.

/// Return the published driver-store names (`oem<digits>.inf`) for packages whose
/// original INF name matches `inf_name`, without matching localized field labels.
pub(crate) fn parse_enum_drivers(text: &str, inf_name: &str) -> Vec<String> {
    let mut found = Vec::new();
    let mut published: Option<String> = None;
    let mut original_matches = false;

    for line in text.lines() {
        if line.trim().is_empty() {
            flush_stanza(&mut found, &mut published, &mut original_matches);
            continue;
        }
        let Some((key, value)) = line.split_once(|c| c == ':' || c == '\u{ff1a}') else {
            continue;
        };
        let (key, value) = (key.trim(), value.trim());
        if key.is_empty() || value.is_empty() {
            continue;
        }
        if published.is_none() && is_published_name(value) {
            published = Some(value.to_string());
        } else if !inf_name.is_empty() && value.eq_ignore_ascii_case(inf_name) {
            original_matches = true;
        }
    }
    flush_stanza(&mut found, &mut published, &mut original_matches);
    found
}

fn flush_stanza(found: &mut Vec<String>, published: &mut Option<String>, original_matches: &mut bool) {
    let matched = std::mem::take(original_matches);
    if let Some(p) = published.take() {
        if matched && !found.iter().any(|existing| existing.eq_ignore_ascii_case(&p)) {
            found.push(p);
        }
    }
}

fn is_published_name(value: &str) -> bool {
    if value.len() < 8 || !value.is_ascii() {
        return false;
    }
    let lower = value.to_ascii_lowercase();
    let Some(digits) = lower
        .strip_prefix("oem")
        .and_then(|s| s.strip_suffix(".inf"))
    else {
        return false;
    };
    !digits.is_empty() && digits.bytes().all(|b| b.is_ascii_digit())
}

#[cfg(test)]
mod tests {
    use super::*;

    const INF: &str = "alpk_camera.inf";

    #[test]
    fn parses_english_output() {
        let out = "\
Microsoft PnP Utility

Published Name:     oem12.inf
Original Name:      alpk_camera.inf
Provider Name:      Arcane Lantern
Class Name:         USBDevice
Class GUID:         {88bae032-5a81-49f0-bc3d-a4ff138216d6}
Driver Version:     12/09/2026 1.0.0.0
";
        assert_eq!(parse_enum_drivers(out, INF), vec!["oem12.inf"]);
    }

    #[test]
    fn parses_italian_windows_11_output() {
        let out = "\
Utilità PnP Microsoft

Nome pubblicato:    oem34.inf
Nome originale:     alpk_camera.inf
Nome provider:      Arcane Lantern
Nome classe:        USBDevice
GUID classe:        {88bae032-5a81-49f0-bc3d-a4ff138216d6}
Versione driver:    12/09/2026 1.0.0.0
";
        assert_eq!(parse_enum_drivers(out, INF), vec!["oem34.inf"]);
    }

    #[test]
    fn parses_german_output() {
        let out = "\
Microsoft-PnP-Hilfsprogramm

Veröffentlichter Name:     oem5.inf
Ursprünglicher Name:       alpk_camera.inf
Anbietername:              Arcane Lantern
Klassenname:               USBDevice
";
        assert_eq!(parse_enum_drivers(out, INF), vec!["oem5.inf"]);
    }

    #[test]
    fn parses_french_output() {
        let out = "\
Utilitaire Plug-and-Play Microsoft

Nom publié :               oem19.inf
Nom d’origine :            alpk_camera.inf
Nom du fournisseur :       Arcane Lantern
Nom de la classe :         USBDevice
";
        assert_eq!(parse_enum_drivers(out, INF), vec!["oem19.inf"]);
    }

    #[test]
    fn parses_japanese_full_width_colon_output() {
        let out = "\
Microsoft PnP ユーティリティ

公開名 ： oem7.inf
元の名前 ： alpk_camera.inf
プロバイダー名 ： Arcane Lantern
クラス名 ： USBDevice
";
        assert_eq!(parse_enum_drivers(out, INF), vec!["oem7.inf"]);
    }

    #[test]
    fn handles_garbled_non_ascii_labels() {
        let out = "\
\u{fffd}\u{fffd} : oem8.inf
\u{fffd}\u{fffd}\u{fffd} : alpk_camera.inf
";
        assert_eq!(parse_enum_drivers(out, INF), vec!["oem8.inf"]);
    }

    #[test]
    fn handles_reversed_field_order_within_stanza() {
        let out = "\
Original Name:      alpk_camera.inf
Provider Name:      Arcane Lantern
Published Name:     oem21.inf
";
        assert_eq!(parse_enum_drivers(out, INF), vec!["oem21.inf"]);
    }

    #[test]
    fn ignores_unrelated_drivers_mixed_in() {
        let out = "\
Published Name:     oem1.inf
Original Name:      other_camera.inf

Nome pubblicato:    oem2.inf
Nome originale:     alpk_camera.inf

Published Name:     oem3.inf
Original Name:      winusb.inf

公開名 ： oem4.inf
元の名前 ： alpk_camera.inf
";
        assert_eq!(parse_enum_drivers(out, INF), vec!["oem2.inf", "oem4.inf"]);
    }

    #[test]
    fn resets_stanza_state_across_blank_lines() {
        let out = "\
Published Name:     oem10.inf

Original Name:      alpk_camera.inf
";
        assert!(parse_enum_drivers(out, INF).is_empty());

        let out_with_spaces = "\
Published Name:     oem10.inf
   \t  
Original Name:      alpk_camera.inf
";
        assert!(parse_enum_drivers(out_with_spaces, INF).is_empty());
    }

    #[test]
    fn rejects_false_positive_published_and_original_names() {
        let cases = [
            ("myoem12.inf", INF),
            ("oem.inf", INF),
            ("oemabc.inf", INF),
            ("oem12.inf.bak", INF),
            ("oem12a.inf", INF),
            ("oem\u{ff11}\u{ff12}.inf", INF),
            ("oem12.inf", "alpk_camera.inf.bak"),
            ("oem12.inf", "other-alpk_camera.inf"),
            ("oem12.inf", "\"alpk_camera.inf\""),
            ("oem12.inf", "alpk_camera.inf extra"),
        ];
        for (published, original) in cases {
            let out = format!("Published Name: {published}\nOriginal Name: {original}\n");
            assert!(
                parse_enum_drivers(&out, INF).is_empty(),
                "unexpected match for {published:?} / {original:?}"
            );
        }
        assert!(
            parse_enum_drivers(": oem12.inf\nOriginal Name: alpk_camera.inf\n", INF).is_empty()
        );
        assert!(
            parse_enum_drivers("Published Name: oem12.inf\nOriginal Name: alpk_camera.inf\n", "")
                .is_empty()
        );
    }

    #[test]
    fn deduplicates_preserving_order_and_casing() {
        let out = "\
Published Name:     OEM12.INF
Original Name:      ALPK_CAMERA.INF

Published Name:     oem12.inf
Original Name:      alpk_camera.inf

Published Name:     oem4.inf
Original Name:      alpk_camera.inf

Published Name:     oem12.inf
Original Name:      alpk_camera.inf
";
        assert_eq!(parse_enum_drivers(out, INF), vec!["OEM12.INF", "oem4.inf"]);
    }

    #[test]
    fn keeps_first_published_name_in_stanza() {
        let out = "\
Published Name:     oem15.inf
Original Name:      alpk_camera.inf
Signer Name:        oem99.inf
";
        assert_eq!(parse_enum_drivers(out, INF), vec!["oem15.inf"]);
    }

    #[test]
    fn handles_crlf_padding_and_empty_input() {
        assert!(parse_enum_drivers("", INF).is_empty());
        assert!(parse_enum_drivers("   \r\n\r\n", INF).is_empty());

        let out = "Microsoft PnP Utility\r\n\r\n  Published Name :   oem42.inf  \r\n  Original Name :  alpk_camera.inf \r\n\r\n";
        assert_eq!(parse_enum_drivers(out, INF), vec!["oem42.inf"]);
    }
}
