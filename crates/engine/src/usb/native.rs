// SPDX-License-Identifier: GPL-3.0-only
// Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
// Copyright (C) 2026 alexeiu (contributor; see NOTICE)
// Copyright (C) 2026 Maximapple (contributor; see NOTICE)

// The endpoints, the reset and the vendor requests are picked as Sony-PMCA-RE picks them.
// Sony-PMCA-RE: https://github.com/ma1co/Sony-PMCA-RE, MIT licence, Copyright (c) 2015 ma1co (the licence's text is in
// apps/desktop/src-tauri/THIRD_PARTY_LICENSES.txt).

//! The native way in, through nusb: WinUSB on Windows, IOKit on macOS, usbfs on Linux.

use super::msc::MASS_STORAGE_RESET;
use super::TIMEOUT;
use crate::transport::{vendor_request_allowed, LinkReset};
use crate::{Error, Transport};
use nusb::descriptors::TransferType;
use nusb::transfer::{Buffer, Bulk, ControlOut, ControlType, Direction, In, Out, Recipient};
use nusb::{Endpoint, Interface, MaybeFuture};

pub struct NativeTransport {
    iface: Interface,
    ep_out: Endpoint<Bulk, Out>,
    ep_in: Endpoint<Bulk, In>,
    pid: u16,
    #[cfg(target_os = "macos")]
    captured_location: Option<Option<u32>>,
}

fn usb(what: &str, e: impl std::fmt::Display) -> Error {
    Error::Transport(format!("{what}: {e}"))
}

/// The claim's error in plain words. On macOS the kernel's own mass-storage driver holds a camera's interface in Mass
/// Storage mode, and nusb does not take it from that driver (it detaches a kernel driver on Linux only), so the claim
/// ends with "could not open interface for exclusive access". The first testers on macOS saw only that line.
/// The flag says whether the program runs on macOS; it is a parameter so that both wordings can be tested on any system.
pub(crate) fn claim_error(macos: bool, e: impl std::fmt::Display) -> Error {
    let text = e.to_string();
    if macos && text.contains("exclusive access") {
        return Error::Transport(format!(
            "macOS keeps a camera in Mass Storage mode for its own disk driver, and this version of the app cannot take \
             it from that driver (claiming interface 0: {text}). Nothing was sent to the camera. The camera's steps do \
             not run on macOS yet; they run on Windows."
        ));
    }
    usb("claiming interface 0", text)
}

impl NativeTransport {
    /// Interface 0, its first bulk-in and first bulk-out endpoints (as PMCA-RE picks them). On Linux the kernel's
    /// driver is detached from the interface first, as PMCA-RE's reset does. On macOS, when the OS's mass-storage
    /// driver holds interface 0 (`0xe00002c5`), unmount the camera's card, reset the device and re-claim.
    pub fn open(info: &nusb::DeviceInfo) -> Result<Self, Error> {
        let device = info
            .open()
            .wait()
            .map_err(|e| usb("opening the camera", e))?;
        #[cfg(target_os = "macos")]
        let (iface, captured_location) = match device.detach_and_claim_interface(0).wait() {
            Ok(i) => (i, None),
            Err(e) if macos_takeover::should_take_over(info, &e) => {
                let (i, loc) = macos_takeover::take_over_and_claim(info, device)?;
                (i, Some(loc))
            }
            Err(e) => return Err(claim_error(cfg!(target_os = "macos"), e)),
        };
        #[cfg(not(target_os = "macos"))]
        let iface = device
            .detach_and_claim_interface(0)
            .wait()
            .map_err(|e| claim_error(cfg!(target_os = "macos"), e))?;
        let desc = iface
            .descriptor()
            .ok_or_else(|| Error::Transport("interface 0 has no descriptor".into()))?;
        let bulk = |dir: Direction| {
            desc.endpoints()
                .find(|e| e.transfer_type() == TransferType::Bulk && e.direction() == dir)
                .map(|e| e.address())
        };
        let (out_addr, in_addr) = match (bulk(Direction::Out), bulk(Direction::In)) {
            (Some(o), Some(i)) => (o, i),
            _ => {
                return Err(Error::Transport(
                    "interface 0 has no bulk endpoint pair".into(),
                ))
            }
        };
        let ep_out = iface
            .endpoint::<Bulk, Out>(out_addr)
            .map_err(|e| usb("bulk out", e))?;
        let ep_in = iface
            .endpoint::<Bulk, In>(in_addr)
            .map_err(|e| usb("bulk in", e))?;
        Ok(NativeTransport {
            iface,
            ep_out,
            ep_in,
            pid: info.product_id(),
            #[cfg(target_os = "macos")]
            captured_location,
        })
    }

    /// On macOS, hand a captured Mass Storage camera back to the OS driver. Call only after a read-only
    /// session (`identify`); never before or during a switch to service mode.
    #[cfg(target_os = "macos")]
    #[allow(dead_code)] // Called by read-only identify_msc once usb/mod.rs wires it in; never during switch_to_service.
    pub(crate) fn release_capture(mut self) {
        if let Some(loc) = self.captured_location.take() {
            let pid = self.pid;
            drop(self.ep_out);
            drop(self.ep_in);
            drop(self.iface);
            let _ = macos_takeover::release_device(super::SONY_VID, pid, loc);
        }
    }
}

impl Transport for NativeTransport {
    fn write(&mut self, data: &[u8]) -> Result<(), Error> {
        self.ep_out.submit(Buffer::from(data.to_vec()));
        match self.ep_out.wait_next_complete(TIMEOUT) {
            Some(c) => {
                c.status.map_err(|e| usb("bulk write", e))?;
                if c.actual_len != data.len() {
                    return Err(Error::Transport(format!(
                        "bulk write sent {} of {} bytes",
                        c.actual_len,
                        data.len()
                    )));
                }
                Ok(())
            }
            None => {
                self.ep_out.cancel_all();
                let _ = self.ep_out.wait_next_complete(TIMEOUT);
                Err(Error::Transport("bulk write timed out".into()))
            }
        }
    }

    /// Asks for whole USB packets (nusb's rule for IN transfers); a short packet ends the read, so the camera's
    /// 12-byte header still arrives alone. More than `max_len` bytes is an overflow, as libusb would report it.
    fn read(&mut self, max_len: usize) -> Result<Vec<u8>, Error> {
        let mps = self.ep_in.max_packet_size().max(1);
        let want = max_len.max(1).div_ceil(mps) * mps;
        self.ep_in.submit(self.ep_in.allocate(want));
        match self.ep_in.wait_next_complete(TIMEOUT) {
            Some(c) => {
                c.status.map_err(|e| usb("bulk read", e))?;
                let mut data = c.buffer.into_vec();
                data.truncate(c.actual_len);
                if data.len() > max_len {
                    return Err(Error::Transport(format!(
                        "bulk read overflow: {} bytes for a {max_len}-byte read",
                        data.len()
                    )));
                }
                Ok(data)
            }
            None => {
                self.ep_in.cancel_all();
                let _ = self.ep_in.wait_next_complete(TIMEOUT);
                Err(Error::Transport("bulk read timed out".into()))
            }
        }
    }

    fn vendor_out(&mut self, request: u8, value: u16, index: u16) -> Result<(), Error> {
        if !vendor_request_allowed(request, value, index) {
            return Err(Error::Refused(format!("vendor request {request} 0x{value:04x} 0x{index:04x} is not one of the two the kits send")));
        }
        // bmRequestType 0x43: host to device, vendor, recipient "other", as PMCA-RE sends it.
        self.iface
            .control_out(
                ControlOut {
                    control_type: ControlType::Vendor,
                    recipient: Recipient::Other,
                    request,
                    value,
                    index,
                    data: &[],
                },
                TIMEOUT,
            )
            .wait()
            .map_err(|e| usb("vendor request", e))
    }

    fn product_id(&self) -> u16 {
        self.pid
    }

    fn clear_halt(&mut self, read: bool) -> Result<(), Error> {
        if read {
            self.ep_in
                .clear_halt()
                .wait()
                .map_err(|e| usb("clearing the bulk-in endpoint", e))
        } else {
            self.ep_out
                .clear_halt()
                .wait()
                .map_err(|e| usb("clearing the bulk-out endpoint", e))
        }
    }

    /// The mass-storage reset only (the class request with fixed bytes, then a cleared halt on both bulk endpoints):
    /// nusb makes no port reset on Windows, and this connection keeps no device handle for one elsewhere, so a camera
    /// that still does not answer is unplugged and plugged in again by hand.
    fn reset_link(&mut self, how: LinkReset) -> Result<(), Error> {
        match how {
            LinkReset::MassStorage => {
                // Request type 0x21: host to device, class, recipient interface.
                let (_, request, value, index) = MASS_STORAGE_RESET;
                self.iface
                    .control_out(
                        ControlOut {
                            control_type: ControlType::Class,
                            recipient: Recipient::Interface,
                            request,
                            value,
                            index,
                            data: &[],
                        },
                        TIMEOUT,
                    )
                    .wait()
                    .map_err(|e| usb("mass-storage reset", e))?;
                self.ep_in
                    .clear_halt()
                    .wait()
                    .map_err(|e| usb("clearing the bulk-in endpoint", e))?;
                self.ep_out
                    .clear_halt()
                    .wait()
                    .map_err(|e| usb("clearing the bulk-out endpoint", e))
            }
            LinkReset::Port => Err(Error::Transport(
                "this connection makes no port reset".into(),
            )),
        }
    }

}

#[cfg(any(target_os = "macos", test))]
mod macos_takeover {
    #[cfg(target_os = "macos")]
    use super::usb;
    use crate::Error;
    #[cfg(target_os = "macos")]
    use nusb::{Device, DeviceInfo, Interface, MaybeFuture};
    #[cfg(target_os = "macos")]
    use std::process::Command;
    #[cfg(target_os = "macos")]
    use std::time::{Duration, Instant};

    /// IOKit `kIOReturnExclusiveAccess`: macOS's mass-storage driver holds interface 0.
    const K_IO_RETURN_EXCLUSIVE_ACCESS: u32 = 0xe000_02c5;
    /// IOKit `kIOReturnError` (often surfaced when Removable Volumes permission is denied).
    const K_IO_RETURN_ERROR: u32 = 0xe000_02bc;

    #[cfg(target_os = "macos")]
    const DETACH_WAIT_TIMEOUT: Duration = Duration::from_secs(5);
    #[cfg(target_os = "macos")]
    const DETACH_POLL_INTERVAL: Duration = Duration::from_millis(150);
    #[cfg(target_os = "macos")]
    const CLAIM_RETRIES: usize = 10;
    #[cfg(target_os = "macos")]
    const CLAIM_RETRY_INTERVAL: Duration = Duration::from_millis(300);

    #[cfg(target_os = "macos")]
    extern "C" {
        fn geteuid() -> u32;
    }

    #[cfg(target_os = "macos")]
    mod iokit {
        use std::ffi::{c_char, c_int, c_uchar, c_uint, c_ulong, c_void};

        pub(super) const K_USB_REENUMERATE_CAPTURE_DEVICE_MASK: u32 = 1 << 30;
        pub(super) const K_USB_REENUMERATE_RELEASE_DEVICE_MASK: u32 = 1 << 29;
        const K_IO_RETURN_SUCCESS: c_int = 0;
        const K_CF_NUMBER_SINT32_TYPE: isize = 3;
        const K_CF_ALLOCATOR_SYSTEM_DEFAULT: *const c_void = std::ptr::null();
        const K_IO_USB_DEVICE_CLASS_NAME: &[u8] = b"IOUSBDevice\0";

        #[repr(C)]
        #[derive(Copy, Clone)]
        struct CFUUIDBytes {
            bytes: [u8; 16],
        }

        #[repr(C)]
        struct IOCFPlugInInterface {
            _reserved: *mut c_void,
            query_interface:
                Option<unsafe extern "C" fn(*mut c_void, CFUUIDBytes, *mut *mut c_void) -> c_int>,
            _add_ref: Option<unsafe extern "C" fn(*mut c_void) -> c_ulong>,
            release: Option<unsafe extern "C" fn(*mut c_void) -> c_ulong>,
        }

        /// Subset of `IOUSBDeviceInterface650` matching Apple's `IOUSBLib.h` vtable layout exactly.
        #[repr(C)]
        struct IOUSBDeviceInterface650 {
            _reserved: *mut c_void,
            _query_interface:
                Option<unsafe extern "C" fn(*mut c_void, CFUUIDBytes, *mut *mut c_void) -> c_int>,
            _add_ref: Option<unsafe extern "C" fn(*mut c_void) -> c_ulong>,
            release: Option<unsafe extern "C" fn(*mut c_void) -> c_ulong>,
            _slots_4_to_36: [*const c_void; 33],
            usb_device_reenumerate:
                Option<unsafe extern "C" fn(*mut c_void, c_uint) -> c_int>,
        }

        #[allow(dead_code)]
        const _ASSERT_REENUMERATE_OFFSET: () = {
            assert!(
                std::mem::size_of::<*const c_void>() != 8
                    || std::mem::offset_of!(IOUSBDeviceInterface650, usb_device_reenumerate) == 296
            );
        };

        extern "C" {
            fn IOServiceMatching(name: *const c_char) -> *mut c_void;
            fn IOServiceGetMatchingServices(
                main_port: c_uint,
                matching: *mut c_void,
                existing: *mut c_uint,
            ) -> c_int;
            fn IOIteratorNext(iterator: c_uint) -> c_uint;
            fn IOObjectRelease(object: c_uint) -> c_int;
            fn IORegistryEntryCreateCFProperty(
                entry: c_uint,
                key: *const c_void,
                allocator: *const c_void,
                options: c_uint,
            ) -> *const c_void;
            fn IOCreatePlugInInterfaceForService(
                service: c_uint,
                plugin_type: *const c_void,
                interface_type: *const c_void,
                the_interface: *mut *mut *mut IOCFPlugInInterface,
                the_score: *mut c_int,
            ) -> c_int;
            fn CFStringCreateWithCString(
                alloc: *const c_void,
                c_str: *const c_char,
                encoding: c_uint,
            ) -> *const c_void;
            fn CFNumberGetValue(
                number: *const c_void,
                the_type: isize,
                value_ptr: *mut c_void,
            ) -> c_uchar;
            fn CFRelease(cf: *const c_void);
            fn CFUUIDGetUUIDBytes(uuid: *const c_void) -> CFUUIDBytes;
            fn CFUUIDGetConstantUUIDWithBytes(
                alloc: *const c_void,
                b0: u8,
                b1: u8,
                b2: u8,
                b3: u8,
                b4: u8,
                b5: u8,
                b6: u8,
                b7: u8,
                b8: u8,
                b9: u8,
                b10: u8,
                b11: u8,
                b12: u8,
                b13: u8,
                b14: u8,
                b15: u8,
            ) -> *const c_void;
        }

        const K_CF_STRING_ENCODING_UTF8: c_uint = 0x0800_0100;

        unsafe fn get_int_prop(service: c_uint, key_cstr: &[u8]) -> Option<i32> {
            let key = CFStringCreateWithCString(
                K_CF_ALLOCATOR_SYSTEM_DEFAULT,
                key_cstr.as_ptr() as *const c_char,
                K_CF_STRING_ENCODING_UTF8,
            );
            if key.is_null() {
                return None;
            }
            let prop = IORegistryEntryCreateCFProperty(service, key, K_CF_ALLOCATOR_SYSTEM_DEFAULT, 0);
            CFRelease(key);
            if prop.is_null() {
                return None;
            }
            let mut val: i32 = 0;
            let ok = CFNumberGetValue(prop, K_CF_NUMBER_SINT32_TYPE, (&mut val as *mut i32).cast());
            CFRelease(prop);
            (ok != 0).then_some(val)
        }

        pub(super) fn reenumerate_sony(
            target_vid: u16,
            target_pid: u16,
            target_location: Option<u32>,
            options: u32,
        ) -> Result<(), String> {
            unsafe {
                let matching = IOServiceMatching(K_IO_USB_DEVICE_CLASS_NAME.as_ptr() as *const c_char);
                if matching.is_null() {
                    return Err("IOServiceMatching returned null".into());
                }
                let mut iter: c_uint = 0;
                let kr = IOServiceGetMatchingServices(0, matching, &mut iter);
                if kr != K_IO_RETURN_SUCCESS {
                    return Err(format!("IOServiceGetMatchingServices failed (0x{:08x})", kr as u32));
                }

                let mut chosen: c_uint = 0;
                loop {
                    let svc = IOIteratorNext(iter);
                    if svc == 0 {
                        break;
                    }
                    let vid = get_int_prop(svc, b"idVendor\0").unwrap_or(0) as u32;
                    let pid = get_int_prop(svc, b"idProduct\0").unwrap_or(0) as u32;
                    let loc = get_int_prop(svc, b"locationID\0").map(|v| v as u32);
                    if vid == target_vid as u32 && pid == target_pid as u32 {
                        if target_location.is_none() || loc == target_location {
                            if chosen != 0 {
                                IOObjectRelease(chosen);
                            }
                            chosen = svc;
                            break;
                        }
                        if chosen == 0 {
                            chosen = svc;
                            continue;
                        }
                    }
                    IOObjectRelease(svc);
                }
                IOObjectRelease(iter);
                if chosen == 0 {
                    return Err(format!(
                        "USB device {target_vid:04x}:{target_pid:04x} not found in IOKit"
                    ));
                }

                let dev_type = CFUUIDGetConstantUUIDWithBytes(
                    std::ptr::null(),
                    0x9d, 0xc7, 0xb7, 0x80, 0x9e, 0xc0, 0x11, 0xD4,
                    0xa5, 0x4f, 0x00, 0x0a, 0x27, 0x05, 0x28, 0x61,
                );
                let plugin_id = CFUUIDGetConstantUUIDWithBytes(
                    std::ptr::null(),
                    0xC2, 0x44, 0xE8, 0x58, 0x10, 0x9C, 0x11, 0xD4,
                    0x91, 0xD4, 0x00, 0x50, 0xE4, 0xC6, 0x42, 0x6F,
                );
                let dev_if_650 = CFUUIDGetConstantUUIDWithBytes(
                    K_CF_ALLOCATOR_SYSTEM_DEFAULT,
                    0x4A, 0xAC, 0x1B, 0x2E, 0x24, 0xC2, 0x47, 0x6A,
                    0x96, 0x4D, 0x91, 0x33, 0x35, 0x34, 0xF2, 0xCC,
                );

                let mut plug: *mut *mut IOCFPlugInInterface = std::ptr::null_mut();
                let mut score: c_int = 0;
                let kr = IOCreatePlugInInterfaceForService(
                    chosen,
                    dev_type,
                    plugin_id,
                    &mut plug,
                    &mut score,
                );
                IOObjectRelease(chosen);
                if kr != K_IO_RETURN_SUCCESS || plug.is_null() {
                    return Err(format!(
                        "IOCreatePlugInInterfaceForService failed (0x{:08x})",
                        kr as u32
                    ));
                }

                let mut dev: *mut *mut IOUSBDeviceInterface650 = std::ptr::null_mut();
                let query = (**plug)
                    .query_interface
                    .ok_or_else(|| "IOKit plugin missing QueryInterface".to_string())?;
                let qkr = query(
                    plug.cast(),
                    CFUUIDGetUUIDBytes(dev_if_650),
                    (&mut dev as *mut *mut *mut IOUSBDeviceInterface650).cast(),
                );
                if let Some(rel) = (**plug).release {
                    rel(plug.cast());
                }
                if qkr != K_IO_RETURN_SUCCESS || dev.is_null() {
                    return Err(format!("QueryInterface failed (0x{:08x})", qkr as u32));
                }

                let reenum = (**dev).usb_device_reenumerate;
                let rkr = match reenum {
                    Some(f) => f(dev.cast(), options),
                    None => -1,
                };
                if let Some(rel) = (**dev).release {
                    rel(dev.cast());
                }
                if rkr != K_IO_RETURN_SUCCESS {
                    return Err(format!("USBDeviceReEnumerate failed (0x{:08x})", rkr as u32));
                }
                Ok(())
            }
        }
    }

    #[cfg(target_os = "macos")]
    pub(super) fn should_take_over(info: &DeviceInfo, err: &nusb::Error) -> bool {
        info.vendor_id() == super::super::SONY_VID
            && info.interfaces().next().map(|i| i.class()) == Some(8)
            && is_exclusive_access_code(err.os_error())
    }

    fn is_exclusive_access_code(os_error: Option<u32>) -> bool {
        os_error == Some(K_IO_RETURN_EXCLUSIVE_ACCESS)
    }

    fn non_root_error() -> Error {
        Error::Refused(
            "macOS holds the camera with its own mass-storage driver, and taking it over needs admin rights. \
             Run with sudo (or allow the admin prompt in the app). Nothing was sent."
                .into(),
        )
    }

    fn unmount_failed_error(disk: &str, detail: &str) -> Error {
        Error::Transport(format!(
            "macOS could not unmount the camera's memory card ({disk}: {detail}). \
             Close any app using it (Finder, Photos, Image Capture) and try again"
        ))
    }

    fn claim_failed_error(detail: &str, os_error: Option<u32>) -> Error {
        let mut msg = format!("macOS did not let go of the camera interface ({detail})");
        if os_error == Some(K_IO_RETURN_ERROR) || detail.to_ascii_lowercase().contains("other error")
        {
            msg.push_str(
                ". On macOS, USB Mass Storage access requires Removable Volumes permission \
                 (allow the prompt or check System Settings > Privacy & Security > Files & Folders).",
            );
        }
        Error::Transport(msg)
    }

    /// Strict BSD whole-disk validator: accepts only `disk<digits>` (no slices, paths or punctuation).
    fn is_valid_bsd_disk(name: &str) -> bool {
        let Some(rest) = name.strip_prefix("disk") else {
            return false;
        };
        !rest.is_empty() && rest.bytes().all(|b| b.is_ascii_digit())
    }

    /// Reconstruct macOS IOKit `locationID` from nusb's `bus_id` (two hex digits) and `port_chain` nibbles.
    fn location_id_from_bus_and_ports(bus_id: &str, port_chain: &[u8]) -> Option<u32> {
        let bus = u8::from_str_radix(bus_id, 16).ok()?;
        let mut loc = (bus as u32) << 24;
        for (i, &port) in port_chain.iter().take(6).enumerate() {
            if port > 0x0f {
                return None;
            }
            loc |= (port as u32) << (20 - i * 4);
        }
        Some(loc)
    }

    #[derive(Debug, Clone, PartialEq, Eq)]
    struct IoregSonyDevice {
        vid: u16,
        pid: u16,
        location_id: Option<u32>,
        drivers: Vec<String>,
        disks: Vec<String>,
    }

    impl IoregSonyDevice {
        fn has_mass_storage_driver(&self) -> bool {
            self.drivers.iter().any(|d| d.contains("IOUSBMassStorage"))
        }
    }

    #[derive(Debug, Clone, PartialEq, Eq)]
    enum Plist {
        Dict(Vec<(String, Plist)>),
        Array(Vec<Plist>),
        Int(i128),
        Str(String),
        Bool(bool),
        Other,
    }

    impl Plist {
        fn get(&self, key: &str) -> Option<&Plist> {
            match self {
                Plist::Dict(entries) => entries.iter().find(|(k, _)| k == key).map(|(_, v)| v),
                _ => None,
            }
        }

        fn as_str(&self) -> Option<&str> {
            match self {
                Plist::Str(s) => Some(s.as_str()),
                _ => None,
            }
        }

        fn as_int(&self) -> Option<i128> {
            match self {
                Plist::Int(n) => Some(*n),
                _ => None,
            }
        }

        fn as_bool(&self) -> Option<bool> {
            match self {
                Plist::Bool(b) => Some(*b),
                _ => None,
            }
        }

        fn as_array(&self) -> Option<&[Plist]> {
            match self {
                Plist::Array(items) => Some(items.as_slice()),
                _ => None,
            }
        }
    }

    fn unescape_xml(s: &str) -> String {
        if !s.contains('&') {
            return s.to_string();
        }
        s.replace("&lt;", "<")
            .replace("&gt;", ">")
            .replace("&quot;", "\"")
            .replace("&apos;", "'")
            .replace("&amp;", "&")
    }

    struct PlistParser<'a> {
        src: &'a str,
        pos: usize,
    }

    impl<'a> PlistParser<'a> {
        fn skip_ws(&mut self) {
            while let Some(b) = self.src.as_bytes().get(self.pos) {
                if matches!(b, b' ' | b'\t' | b'\r' | b'\n') {
                    self.pos += 1;
                } else {
                    break;
                }
            }
        }

        fn skip_prolog(&mut self) {
            loop {
                self.skip_ws();
                let rest = &self.src[self.pos..];
                if rest.starts_with("<?") {
                    if let Some(end) = rest.find("?>") {
                        self.pos += end + 2;
                        continue;
                    }
                } else if rest.starts_with("<!") {
                    if let Some(end) = rest.find('>') {
                        self.pos += end + 1;
                        continue;
                    }
                } else if rest.starts_with("<plist") {
                    if let Some(end) = rest.find('>') {
                        self.pos += end + 1;
                        continue;
                    }
                }
                break;
            }
        }

        fn read_tag(&mut self) -> Result<(&'a str, bool, bool), String> {
            self.skip_ws();
            let rest = &self.src[self.pos..];
            if !rest.starts_with('<') {
                return Err("expected '<' in ioreg plist".into());
            }
            let close = rest
                .find('>')
                .ok_or_else(|| "unterminated XML tag in ioreg plist".to_string())?;
            let inside = rest[1..close].trim();
            self.pos += close + 1;
            if let Some(name) = inside.strip_prefix('/') {
                Ok((name.trim(), true, false))
            } else if let Some(name) = inside.strip_suffix('/') {
                Ok((name.trim(), false, true))
            } else {
                let name = inside.split_whitespace().next().unwrap_or("");
                Ok((name, false, false))
            }
        }

        fn read_text_until_close(&mut self, tag: &str) -> Result<&'a str, String> {
            let needle = format!("</{tag}>");
            let rest = &self.src[self.pos..];
            let end = rest
                .find(&needle)
                .ok_or_else(|| format!("missing </{tag}> in ioreg plist"))?;
            let text = &rest[..end];
            self.pos += end + needle.len();
            Ok(text)
        }

        fn parse_value(&mut self) -> Result<Plist, String> {
            let (tag, is_close, is_empty) = self.read_tag()?;
            if is_close {
                return Err(format!("unexpected </{tag}> in ioreg plist"));
            }
            match tag {
                "dict" => {
                    if is_empty {
                        return Ok(Plist::Dict(Vec::new()));
                    }
                    let mut entries = Vec::new();
                    loop {
                        self.skip_ws();
                        if self.src[self.pos..].starts_with("</dict>") {
                            self.pos += "</dict>".len();
                            return Ok(Plist::Dict(entries));
                        }
                        let (ktag, kclose, kempty) = self.read_tag()?;
                        if kclose || ktag != "key" {
                            return Err(format!("expected <key> in dict, got <{ktag}>"));
                        }
                        let key = if kempty {
                            String::new()
                        } else {
                            unescape_xml(self.read_text_until_close("key")?.trim())
                        };
                        let val = self.parse_value()?;
                        entries.push((key, val));
                    }
                }
                "array" => {
                    if is_empty {
                        return Ok(Plist::Array(Vec::new()));
                    }
                    let mut items = Vec::new();
                    loop {
                        self.skip_ws();
                        if self.src[self.pos..].starts_with("</array>") {
                            self.pos += "</array>".len();
                            return Ok(Plist::Array(items));
                        }
                        items.push(self.parse_value()?);
                    }
                }
                "string" => {
                    if is_empty {
                        Ok(Plist::Str(String::new()))
                    } else {
                        let s = self.read_text_until_close("string")?;
                        Ok(Plist::Str(unescape_xml(s)))
                    }
                }
                "integer" => {
                    if is_empty {
                        Ok(Plist::Int(0))
                    } else {
                        let s = self.read_text_until_close("integer")?.trim();
                        let n = s
                            .parse::<i128>()
                            .map_err(|_| format!("invalid integer {s:?} in ioreg plist"))?;
                        Ok(Plist::Int(n))
                    }
                }
                "true" => Ok(Plist::Bool(true)),
                "false" => Ok(Plist::Bool(false)),
                other => {
                    if !is_empty {
                        let _ = self.read_text_until_close(other)?;
                    }
                    Ok(Plist::Other)
                }
            }
        }
    }

    fn parse_ioreg_plist(xml: &str) -> Result<Plist, String> {
        let trimmed = xml.trim();
        if trimmed.is_empty() {
            return Ok(Plist::Array(Vec::new()));
        }
        let mut p = PlistParser {
            src: trimmed,
            pos: 0,
        };
        p.skip_prolog();
        p.parse_value()
    }

    fn walk_plist<'a>(node: &'a Plist, out: &mut Vec<&'a Plist>) {
        out.push(node);
        if let Some(children) = node
            .get("IORegistryEntryChildren")
            .and_then(Plist::as_array)
        {
            for child in children {
                walk_plist(child, out);
            }
        }
    }

    fn find_sony_ioreg_devices(
        xml: &str,
        target_vid: u16,
        target_pid: Option<u16>,
        target_location: Option<u32>,
    ) -> Result<Vec<IoregSonyDevice>, String> {
        let root = parse_ioreg_plist(xml)?;
        let tops: Vec<&Plist> = match &root {
            Plist::Array(items) => items.iter().collect(),
            Plist::Dict(_) => vec![&root],
            _ => return Err("unexpected root node in ioreg plist".into()),
        };

        let mut devices = Vec::new();
        for top in tops {
            let mut nodes = Vec::new();
            walk_plist(top, &mut nodes);
            for dev in nodes {
                if dev.get("IOObjectClass").and_then(Plist::as_str) != Some("IOUSBHostDevice") {
                    continue;
                }
                let vid = dev.get("idVendor").and_then(Plist::as_int);
                if vid != Some(target_vid as i128) {
                    continue;
                }
                let Some(pid_raw) = dev.get("idProduct").and_then(Plist::as_int) else {
                    continue;
                };
                let Ok(pid) = u16::try_from(pid_raw) else {
                    continue;
                };
                if let Some(want_pid) = target_pid {
                    if pid != want_pid {
                        continue;
                    }
                }
                let location_id = dev
                    .get("locationID")
                    .and_then(Plist::as_int)
                    .and_then(|n| u32::try_from(n).ok());

                let mut drivers = Vec::new();
                if let Some(children) = dev
                    .get("IORegistryEntryChildren")
                    .and_then(Plist::as_array)
                {
                    for iface in children {
                        if iface.get("IOObjectClass").and_then(Plist::as_str)
                            != Some("IOUSBHostInterface")
                        {
                            continue;
                        }
                        if let Some(drv_nodes) = iface
                            .get("IORegistryEntryChildren")
                            .and_then(Plist::as_array)
                        {
                            for d in drv_nodes {
                                if let Some(cls) = d.get("IOObjectClass").and_then(Plist::as_str) {
                                    if !drivers.iter().any(|x| x == cls) {
                                        drivers.push(cls.to_string());
                                    }
                                }
                            }
                        }
                    }
                }

                let mut subtree = Vec::new();
                walk_plist(dev, &mut subtree);
                let mut disks: Vec<String> = Vec::new();
                for sub in subtree {
                    if sub.get("IOObjectClass").and_then(Plist::as_str) == Some("IOMedia")
                        && sub.get("Whole").and_then(Plist::as_bool) == Some(true)
                    {
                        if let Some(bsd) = sub.get("BSD Name").and_then(Plist::as_str) {
                            if is_valid_bsd_disk(bsd) && !disks.iter().any(|x| x == bsd) {
                                disks.push(bsd.to_string());
                            }
                        }
                    }
                }
                disks.sort();

                devices.push(IoregSonyDevice {
                    vid: target_vid,
                    pid,
                    location_id,
                    drivers,
                    disks,
                });
            }
        }

        if let Some(want_loc) = target_location {
            let exact: Vec<IoregSonyDevice> = devices
                .iter()
                .filter(|d| d.location_id == Some(want_loc))
                .cloned()
                .collect();
            if !exact.is_empty() {
                return Ok(exact);
            }
        }
        Ok(devices)
    }

    #[cfg(target_os = "macos")]
    fn query_ioreg_sony(info: &DeviceInfo) -> Result<Vec<IoregSonyDevice>, Error> {
        let out = Command::new("ioreg")
            .args(["-a", "-r", "-c", "IOUSBHostDevice", "-l"])
            .output()
            .map_err(|e| Error::Transport(format!("running ioreg: {e}")))?;
        if !out.status.success() {
            let err = String::from_utf8_lossy(&out.stderr).trim().to_string();
            return Err(Error::Transport(format!("ioreg failed: {err}")));
        }
        let xml = String::from_utf8_lossy(&out.stdout);
        let loc = location_id_from_bus_and_ports(info.bus_id(), info.port_chain());
        find_sony_ioreg_devices(&xml, info.vendor_id(), Some(info.product_id()), loc)
            .map_err(|e| Error::Transport(format!("parsing ioreg output: {e}")))
    }

    #[cfg(target_os = "macos")]
    fn unmount_sony_disks(info: &DeviceInfo) -> Result<(), Error> {
        let rows = query_ioreg_sony(info)?;
        if rows.is_empty() {
            return Err(Error::Transport(
                "the camera was not found in the macOS I/O Registry, so its memory card could not be unmounted. Nothing was sent.".into(),
            ));
        }
        for row in &rows {
            for disk in &row.disks {
                let path = format!("/dev/{disk}");
                let out = Command::new("diskutil")
                    .args(["unmountDisk", &path])
                    .output()
                    .map_err(|e| unmount_failed_error(disk, &e.to_string()))?;
                if !out.status.success() {
                    let stdout = String::from_utf8_lossy(&out.stdout);
                    let stderr = String::from_utf8_lossy(&out.stderr);
                    let detail = format!("{}{}", stdout, stderr).trim().to_string();
                    return Err(unmount_failed_error(disk, &detail));
                }
            }
        }
        Ok(())
    }

    #[cfg(target_os = "macos")]
    fn find_matching_device(target: &DeviceInfo) -> Result<Option<DeviceInfo>, Error> {
        let list = nusb::list_devices()
            .wait()
            .map_err(|e| usb("listing USB devices", e))?;
        let all: Vec<DeviceInfo> = list
            .filter(|d| {
                d.vendor_id() == target.vendor_id() && d.product_id() == target.product_id()
            })
            .collect();
        if let Some(exact) = all
            .iter()
            .find(|d| d.bus_id() == target.bus_id() && d.port_chain() == target.port_chain())
        {
            return Ok(Some(exact.clone()));
        }
        Ok((all.len() == 1).then(|| all.into_iter().next().unwrap()))
    }

    #[cfg(target_os = "macos")]
    pub(super) fn release_device(vid: u16, pid: u16, location_id: Option<u32>) -> Result<(), String> {
        iokit::reenumerate_sony(
            vid,
            pid,
            location_id,
            iokit::K_USB_REENUMERATE_RELEASE_DEVICE_MASK,
        )
    }

    #[cfg(target_os = "macos")]
    pub(super) fn take_over_and_claim(
        info: &DeviceInfo,
        device: Device,
    ) -> Result<(Interface, Option<u32>), Error> {
        if unsafe { geteuid() } != 0 {
            return Err(non_root_error());
        }
        unmount_sony_disks(info)?;
        let loc = location_id_from_bus_and_ports(info.bus_id(), info.port_chain());
        // Drop the existing nusb handle before IOKit re-enumerates with capture, because
        // macOS sends a terminate message to clients of the old IOUSBDevice.
        drop(device);
        iokit::reenumerate_sony(
            info.vendor_id(),
            info.product_id(),
            loc,
            iokit::K_USB_REENUMERATE_CAPTURE_DEVICE_MASK,
        )
        .map_err(|e| usb("macOS did not let go of the camera's mass-storage driver", e))?;

        let deadline = Instant::now() + DETACH_WAIT_TIMEOUT;
        while Instant::now() < deadline {
            match query_ioreg_sony(info) {
                Ok(rows) if rows.is_empty() || !rows.iter().any(|r| r.has_mass_storage_driver()) => {
                    break;
                }
                Ok(_) => std::thread::sleep(DETACH_POLL_INTERVAL),
                Err(_) => break,
            }
        }

        std::thread::sleep(DETACH_POLL_INTERVAL);
        let mut last_err: Option<(String, Option<u32>)> = None;
        for _ in 0..CLAIM_RETRIES {
            let candidate = match find_matching_device(info) {
                Ok(Some(c)) => c,
                Ok(None) => {
                    last_err = Some(("device has not re-appeared on USB yet".into(), None));
                    std::thread::sleep(CLAIM_RETRY_INTERVAL);
                    continue;
                }
                Err(e) => return Err(e),
            };
            match candidate.open().wait() {
                Ok(dev) => match dev.detach_and_claim_interface(0).wait() {
                    Ok(iface) => return Ok((iface, loc)),
                    Err(e) => last_err = Some((e.to_string(), e.os_error())),
                },
                Err(e) => last_err = Some((e.to_string(), e.os_error())),
            }
            std::thread::sleep(CLAIM_RETRY_INTERVAL);
        }
        let _ = release_device(info.vendor_id(), info.product_id(), loc);
        let (detail, code) = last_err.unwrap_or_else(|| ("timed out claiming interface 0".into(), None));
        Err(claim_failed_error(&detail, code))
    }

    #[cfg(test)]
    mod tests {
        use super::*;

        #[test]
        fn validates_bsd_disk_names_strictly() {
            assert!(is_valid_bsd_disk("disk5"));
            assert!(is_valid_bsd_disk("disk12"));
            assert!(!is_valid_bsd_disk("disk5s1"));
            assert!(!is_valid_bsd_disk("disk"));
            assert!(!is_valid_bsd_disk("/dev/disk5"));
            assert!(!is_valid_bsd_disk("disk5;rm"));
            assert!(!is_valid_bsd_disk("rdisk5"));
            assert!(!is_valid_bsd_disk(""));
        }

        #[test]
        fn recognizes_exclusive_access_code_and_formats_errors() {
            assert!(is_exclusive_access_code(Some(0xe000_02c5)));
            assert!(!is_exclusive_access_code(Some(0xe000_02bc)));
            assert!(!is_exclusive_access_code(None));

            let nr = non_root_error().text().to_string();
            assert!(nr.contains("admin rights"), "{nr}");
            assert!(nr.contains("sudo"), "{nr}");
            assert!(nr.contains("Nothing was sent"), "{nr}");

            let perm = claim_failed_error("other error", Some(0xe000_02bc))
                .text()
                .to_string();
            assert!(perm.contains("Removable Volumes"), "{perm}");

            let plain = claim_failed_error("busy", Some(0xe000_02c5))
                .text()
                .to_string();
            assert!(!plain.contains("Removable Volumes"), "{plain}");
            assert!(plain.contains("busy"), "{plain}");

            let um = unmount_failed_error("disk5", "Resource busy")
                .text()
                .to_string();
            assert!(um.contains("disk5") && um.contains("Resource busy"), "{um}");
        }

        #[test]
        fn reconstructs_location_id() {
            assert_eq!(location_id_from_bus_and_ports("02", &[2]), Some(0x0220_0000));
            assert_eq!(
                location_id_from_bus_and_ports("01", &[2, 3, 4]),
                Some(0x0123_4000)
            );
            assert_eq!(location_id_from_bus_and_ports("zz", &[1]), None);
            assert_eq!(location_id_from_bus_and_ports("02", &[16]), None);
        }

        #[test]
        fn parses_sony_devices_only_and_ignores_unrelated_disks() {
            let xml = r#"<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<array>
  <dict>
    <key>IOObjectClass</key><string>IOUSBHostDevice</string>
    <key>idVendor</key><integer>9999</integer>
    <key>idProduct</key><integer>1234</integer>
    <key>locationID</key><integer>16777216</integer>
    <key>IORegistryEntryChildren</key>
    <array>
      <dict>
        <key>IOObjectClass</key><string>IOMedia</string>
        <key>Whole</key><true/>
        <key>BSD Name</key><string>disk6</string>
      </dict>
      <dict>
        <key>IOObjectClass</key><string>IOUSBHostDevice</string>
        <key>idVendor</key><integer>1356</integer>
        <key>idProduct</key><integer>3698</integer>
        <key>locationID</key><integer>35651584</integer>
        <key>USB Product Name</key><string>ZV-E1 &amp; Cam</string>
        <key>IORegistryEntryChildren</key>
        <array>
          <dict>
            <key>IOObjectClass</key><string>IOUSBHostInterface</string>
            <key>bInterfaceClass</key><integer>8</integer>
            <key>IORegistryEntryChildren</key>
            <array>
              <dict>
                <key>IOObjectClass</key><string>IOUSBMassStorageInterfaceNub</string>
                <key>IORegistryEntryChildren</key>
                <array>
                  <dict>
                    <key>IOObjectClass</key><string>IOMedia</string>
                    <key>Whole</key><true/>
                    <key>BSD Name</key><string>disk5</string>
                  </dict>
                  <dict>
                    <key>IOObjectClass</key><string>IOMedia</string>
                    <key>Whole</key><false/>
                    <key>BSD Name</key><string>disk5s1</string>
                  </dict>
                </array>
              </dict>
            </array>
          </dict>
        </array>
      </dict>
      <dict>
        <key>IOObjectClass</key><string>IOUSBHostDevice</string>
        <key>idVendor</key><integer>1356</integer>
        <key>idProduct</key><integer>999</integer>
        <key>IORegistryEntryChildren</key>
        <array>
          <dict>
            <key>IOObjectClass</key><string>IOMedia</string>
            <key>Whole</key><true/>
            <key>BSD Name</key><string>disk9</string>
          </dict>
        </array>
      </dict>
    </array>
  </dict>
</array>
</plist>"#;

            let found = find_sony_ioreg_devices(xml, 0x054c, Some(0x0e72), Some(0x0220_0000))
                .expect("valid plist");
            assert_eq!(found.len(), 1);
            assert_eq!(found[0].vid, 0x054c);
            assert_eq!(found[0].pid, 0x0e72);
            assert_eq!(found[0].location_id, Some(0x0220_0000));
            assert_eq!(found[0].disks, vec!["disk5"]);
            assert!(found[0].has_mass_storage_driver());
            // Unrelated disk6 and other Sony PID disk9 must never appear.
            assert!(!found[0].disks.contains(&"disk6".to_string()));
            assert!(!found[0].disks.contains(&"disk9".to_string()));
        }

        #[test]
        fn handles_empty_data_and_nested_self_closing_tags() {
            let xml = r#"<plist><array><dict><key>IOObjectClass</key><string>IOUSBHostDevice</string><key>idVendor</key><integer>1356</integer><key>idProduct</key><integer>3698</integer><key>Raw</key><data/><key>Empty</key><string/><key>Extra</key><dict/></dict></array></plist>"#;
            let found = find_sony_ioreg_devices(xml, 0x054c, Some(0x0e72), None).expect("parses");
            assert_eq!(found.len(), 1);
            assert!(found[0].disks.is_empty());
            assert!(!found[0].has_mass_storage_driver());
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn macos_holding_the_interface_is_said_in_plain_words() {
        let held = "could not open interface for exclusive access (error 0xe00002c5)";
        let text = claim_error(true, held).to_string();
        assert!(text.contains("macOS keeps a camera in Mass Storage mode for its own disk driver"));
        assert!(text.contains("Nothing was sent to the camera"));
        assert!(text.contains(held), "the system's own words stay in it");
        // Another system, or another failure on macOS, keeps the plain line.
        for (macos, e) in [(false, held), (true, "device disconnected")] {
            let text = claim_error(macos, e).to_string();
            assert!(text.contains(&format!("claiming interface 0: {e}")));
            assert!(!text.contains("macOS keeps"));
        }
    }
}
