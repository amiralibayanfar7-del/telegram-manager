use aes_gcm::{
    aead::{Aead, KeyInit},
    Aes256Gcm, Nonce,
};
use base64::{engine::general_purpose::STANDARD as B64, Engine as _};
use rand::RngCore;
use sha2::{Digest, Sha256};
use std::ffi::{CStr, CString};
use std::os::raw::c_char;

fn derive_key(passphrase: &str) -> [u8; 32] {
    let mut hasher = Sha256::new();
    hasher.update(b"WinAndroid_TgManager_Salt_v1:");
    hasher.update(passphrase.as_bytes());
    let res = hasher.finalize();
    let mut key = [0u8; 32];
    key.copy_from_slice(&res[..32]);
    key
}

fn to_c_string(s: String) -> *mut c_char {
    match CString::new(s) {
        Ok(cs) => cs.into_raw(),
        Err(_) => std::ptr::null_mut(),
    }
}

#[no_mangle]
pub extern "C" fn tg_encrypt(plaintext_ptr: *const c_char, passphrase_ptr: *const c_char) -> *mut c_char {
    if plaintext_ptr.is_null() || passphrase_ptr.is_null() {
        return std::ptr::null_mut();
    }
    let plaintext = unsafe { CStr::from_ptr(plaintext_ptr) }.to_string_lossy();
    let passphrase = unsafe { CStr::from_ptr(passphrase_ptr) }.to_string_lossy();

    let key = derive_key(&passphrase);
    let cipher = match Aes256Gcm::new_from_slice(&key) {
        Ok(c) => c,
        Err(_) => return std::ptr::null_mut(),
    };

    let mut nonce_bytes = [0u8; 12];
    rand::thread_rng().fill_bytes(&mut nonce_bytes);
    let nonce = Nonce::from_slice(&nonce_bytes);

    match cipher.encrypt(nonce, plaintext.as_bytes()) {
        Ok(ct) => {
            let mut combined = Vec::with_capacity(12 + ct.len());
            combined.extend_from_slice(&nonce_bytes);
            combined.extend_from_slice(&ct);
            to_c_string(B64.encode(combined))
        }
        Err(_) => std::ptr::null_mut(),
    }
}

#[no_mangle]
pub extern "C" fn tg_decrypt(encoded_ptr: *const c_char, passphrase_ptr: *const c_char) -> *mut c_char {
    if encoded_ptr.is_null() || passphrase_ptr.is_null() {
        return std::ptr::null_mut();
    }
    let encoded = unsafe { CStr::from_ptr(encoded_ptr) }.to_string_lossy();
    let passphrase = unsafe { CStr::from_ptr(passphrase_ptr) }.to_string_lossy();

    let raw = match B64.decode(encoded.as_bytes()) {
        Ok(v) => v,
        Err(_) => return std::ptr::null_mut(),
    };
    if raw.len() < 13 {
        return std::ptr::null_mut();
    }

    let key = derive_key(&passphrase);
    let cipher = match Aes256Gcm::new_from_slice(&key) {
        Ok(c) => c,
        Err(_) => return std::ptr::null_mut(),
    };

    let nonce = Nonce::from_slice(&raw[..12]);
    match cipher.decrypt(nonce, &raw[12..]) {
        Ok(pt) => match String::from_utf8(pt) {
            Ok(s) => to_c_string(s),
            Err(_) => std::ptr::null_mut(),
        },
        Err(_) => std::ptr::null_mut(),
    }
}

#[no_mangle]
pub extern "C" fn tg_normalize_link(input_ptr: *const c_char) -> *mut c_char {
    if input_ptr.is_null() {
        return std::ptr::null_mut();
    }
    let raw = unsafe { CStr::from_ptr(input_ptr) }.to_string_lossy();
    let trimmed = raw.trim();
    let cleaned = trimmed
        .trim_start_matches("https://")
        .trim_start_matches("http://")
        .trim_start_matches("t.me/")
        .trim_start_matches("telegram.me/")
        .trim_start_matches('@')
        .trim_end_matches('/');

    to_c_string(format!("https://t.me/{}", cleaned))
}

#[no_mangle]
pub extern "C" fn tg_free_string(ptr: *mut c_char) {
    if !ptr.is_null() {
        unsafe {
            let _ = CString::from_raw(ptr);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn roundtrip_encryption() {
        let pt = CString::new("sk-secret-api-key-12345").unwrap();
        let pw = CString::new("device-key").unwrap();
        let enc_ptr = tg_encrypt(pt.as_ptr(), pw.as_ptr());
        assert!(!enc_ptr.is_null());

        let dec_ptr = tg_decrypt(enc_ptr, pw.as_ptr());
        assert!(!dec_ptr.is_null());
        let dec = unsafe { CStr::from_ptr(dec_ptr) }.to_string_lossy().to_string();
        assert_eq!(dec, "sk-secret-api-key-12345");

        tg_free_string(enc_ptr);
        tg_free_string(dec_ptr);
    }
}
