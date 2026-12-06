"""Bukti Ed25519 khusus instrumentasi; bukan modul APK aplikasi."""

import base64
import copy
import datetime
import json
import sys

import cryptography
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

import auth_langganan


def harus(kondisi, label):
    if not kondisi:
        raise AssertionError(label)


def pesan_uji(catatan):
    """Serialisasi acuan mandiri; tidak memakai auth_langganan._pesan."""
    return json.dumps(
        [
            "PILUN-LANGGANAN-1",
            str(catatan.get("id", "")),
            str(catatan.get("email", "")),
            str(catatan.get("sampai", "")),
            str(catatan.get("dibuat", "")),
        ],
        separators=(",", ":"),
    ).encode("utf-8")


def buktikan():
    """Kembalikan JSON PASS; setiap kegagalan terangkat ke tes Kotlin."""
    from java import jclass

    Build = jclass("android.os.Build")
    Process = jclass("android.os.Process")
    harus(cryptography.__version__ == "42.0.8", "versi cryptography")
    harus(sys.version_info[:2] == (3, 11), "versi Python")

    privat = Ed25519PrivateKey.generate()
    raw = privat.public_key().public_bytes(
        serialization.Encoding.Raw,
        serialization.PublicFormat.Raw,
    )
    publik = base64.b64encode(raw).decode("ascii")
    catatan = {
        "id": "uji-apk-1",
        "email": "uji-apk@example.test",
        "sampai": "2026-12-31",
        "dibuat": "2026-12-01T10:20:30",
    }
    payload = pesan_uji(catatan)
    tanda_tangan = privat.sign(payload)
    catatan["ttd"] = base64.b64encode(tanda_tangan).decode("ascii")

    # Impor saja tidak cukup: backend native harus benar-benar bekerja.
    verifier = Ed25519PublicKey.from_public_bytes(raw)
    verifier.verify(tanda_tangan, payload)
    try:
        verifier.verify(tanda_tangan, payload + b"x")
    except InvalidSignature:
        pass
    else:
        raise AssertionError("native menerima payload rusak")

    hasil = {}

    def periksa(label, c, harapan, hari=None, sid=None, email=None):
        aktual = auth_langganan.nilai(
            c,
            "uji-apk-1" if sid is None else sid,
            "uji-apk@example.test" if email is None else email,
            datetime.date(2026, 12, 6) if hari is None else hari,
            publik=publik,
        )
        harus(aktual == harapan, label + ": " + repr(aktual))
        hasil[label] = "PASS"

    periksa("catatan_sah", catatan, (True, "2026-12-31", ""))

    salah = copy.deepcopy(catatan)
    salah["ttd"] = base64.b64encode(
        Ed25519PrivateKey.generate().sign(payload)
    ).decode("ascii")
    periksa(
        "tanda_tangan_salah",
        salah,
        (False, "", "catatan langganan tidak sah"),
    )

    for field in ("id", "email", "sampai", "dibuat"):
        diubah = copy.deepcopy(catatan)
        diubah[field] += "x"
        periksa(
            "payload_diubah_" + field,
            diubah,
            (False, "", "catatan langganan tidak sah"),
        )

    periksa(
        "hari_terakhir",
        catatan,
        (True, "2026-12-31", ""),
        hari=datetime.date(2026, 12, 31),
    )
    periksa(
        "kedaluwarsa",
        catatan,
        (False, "2026-12-31", "langganan berakhir 2026-12-31"),
        hari=datetime.date(2027, 1, 1),
    )
    periksa(
        "id_tidak_cocok",
        catatan,
        (False, "", "catatan langganan bukan untuk akun ini"),
        sid="akun-lain",
    )
    periksa(
        "email_tidak_cocok",
        catatan,
        (False, "", "catatan langganan bukan untuk akun ini"),
        email="lain@example.test",
    )

    harus(len(hasil) == 10, "jumlah pemeriksaan auth_langganan")

    # Tidak mengeluarkan kunci, tanda tangan, PIN, atau hash kredensial.
    return json.dumps(
        {
            "status": "PASS",
            "runtime": "Chaquopy di Android",
            "pid": int(Process.myPid()),
            "api": int(Build.VERSION.SDK_INT),
            "abis": [str(abi) for abi in Build.SUPPORTED_ABIS],
            "python": sys.version,
            "cryptography": cryptography.__version__,
            "openssl": default_backend().openssl_version_text(),
            "auth_langganan": str(auth_langganan.__file__),
            "native_verify": "PASS",
            "native_reject": "PASS",
            "checks": hasil,
        },
        sort_keys=True,
    )
