"""Policy terpusat HP; badan fungsi mengikuti acuan app/ui.py."""


def _pimpinan(s):
    return bool({"kasat", "kbo", "pengelola"} & set(s["peran"]))


def _boleh_kelola(s, K):
    if not s["ok"]:
        return False, "pemakai tidak dikenal"
    if _pimpinan(s):
        return True, ""
    unit = K.get("unit", "")
    if ({"kanit", "operator"} & set(s["peran"])) and s["unit"] == unit:
        return True, ""
    return False, f"hanya Kanit/operator {unit or '(unit perkara)'}, KBO, Kasat, atau pengelola yang boleh mengelola perkara ini"


def _boleh_kerja(s, K):
    if not s["ok"]:
        return False, "pemakai tidak dikenal"
    if _pimpinan(s):
        return True, ""
    unit = K.get("unit", "")
    if not str(K.get("penyidik_utama", "") or "").strip():
        if unit and s["unit"] == unit and ({"kanit", "operator"} & set(s["peran"])):
            return True, ""
        return False, f"penyidik belum ditunjuk; sampai ditunjuk hanya Kanit/operator {unit or '(unit perkara)'}, KBO, Kasat, atau pengelola yang boleh mengerjakan perkara ini"
    if unit and s["unit"] == unit:
        return True, ""
    if s["id"] in K.get("anggota", []):
        return True, ""
    return False, f"hanya personel {unit or '(unit perkara)'}, anggota perkara, KBO, Kasat, atau pengelola yang boleh mengerjakan perkara ini"


def _boleh_ambil(s, K):
    if not s["ok"] or not ({"kanit", "operator"} & set(s["peran"])):
        return False
    if not str(s["unit"] or "").strip():
        return False
    if str(K.get("status", "") or "") != "masuk":
        return False
    if str(K.get("unit", "") or "").strip() or str(K.get("penyidik_utama", "") or "").strip():
        return False
    return True


def _boleh_buat(s):
    if not s["ok"]:
        return False, "pemakai tidak dikenal"
    if _pimpinan(s) or ({"kanit", "operator"} & set(s["peran"])):
        return True, ""
    return False, "hanya Kanit, operator, KBO, Kasat, atau pengelola yang boleh membuat perkara baru"


def _boleh_hapus(s):
    """Hanya Kasat dan pengelola (pengembang) yang boleh menghapus perkara."""
    if not s["ok"]:
        return False, "pemakai tidak dikenal"
    if "pengelola" in s["peran"] or "kasat" in s["peran"]:
        return True, ""
    return False, "hanya Kasat dan pengelola (pengembang) yang boleh menghapus perkara"
