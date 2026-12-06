# pilun_pin.py - hash & verifikasi PIN personel (login PIN, v0.4.0-uji).
#
# PIN menggantikan login Google sebagai gerbang identitas ui.py. Hash PIN
# disimpan di field "pin_hash" pada entri orang di personel.json (folder
# config Drive, tersinkron ke semua laptop — keputusan developer
# 2026-12-03). Hash BUKAN PIN: yang tersinkron hanya hasil PBKDF2.
#
# Format: "pbkdf2_sha256$<iterasi>$<salt_hex>$<hash_hex>"
# KDF stdlib (hashlib.pbkdf2_hmac), salt acak 16 byte per akun, tanpa
# dependensi baru. PIN sah = string 4-8 digit angka.
import hashlib
import hmac
import os

ALGO = "pbkdf2_sha256"
ITERASI = 200_000
PANJANG_SALT = 16


def sah_pin(pin):
    """True bila pin string 4-8 digit angka ASCII."""
    return (isinstance(pin, str) and pin.isascii() and pin.isdigit()
            and 4 <= len(pin) <= 8)


def buat_hash(pin, iterasi=ITERASI):
    """Hash satu PIN. ValueError bila format PIN tidak sah."""
    if not sah_pin(pin):
        raise ValueError("PIN harus 4-8 digit angka.")
    salt = os.urandom(PANJANG_SALT)
    dk = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salt, iterasi)
    return f"{ALGO}${iterasi}${salt.hex()}${dk.hex()}"


def periksa_hash(pin, tersimpan):
    """True bila pin cocok dengan hash tersimpan. Hash rusak -> False."""
    try:
        algo, iterasi, salt_hex, dk_hex = str(tersimpan).split("$")
        if algo != ALGO:
            return False
        dk = hashlib.pbkdf2_hmac("sha256", str(pin).encode("utf-8"),
                                 bytes.fromhex(salt_hex), int(iterasi))
        return hmac.compare_digest(dk.hex(), dk_hex)
    except Exception:
        return False


def akun_punya_pin(orang):
    """True bila entri personel sudah punya field pin_hash terisi."""
    return bool(isinstance(orang, dict) and str(orang.get("pin_hash") or "").strip())


def cocok(orang, pin):
    """True bila PIN cocok dengan pin_hash entri ini."""
    return akun_punya_pin(orang) and periksa_hash(pin, orang.get("pin_hash"))


def tetapkan_pin(personel, pid, pin):
    """Set pin_hash untuk entri ber-id pid di daftar personel (mutasi).
    Mengembalikan entri. ValueError bila id tidak ada / PIN tidak sah."""
    org = next((x for x in personel if x.get("id") == pid), None)
    if org is None:
        raise ValueError(f"'{pid}' tidak ada di personel.json")
    org["pin_hash"] = buat_hash(pin)
    return org


def verifikasi_pin(personel, pid, pin):
    """True bila ada entri pid dan PIN-nya cocok."""
    org = next((x for x in personel if x.get("id") == pid), None)
    return bool(org) and cocok(org, pin)
