# ui.py - UI lokal PILUN (Flask). Daftar, detail, Buat dokumen, Isi nomor, Baca ulang, Edit, Perkara baru, Kelola, hak akses, kunci perkara.
import json, sqlite3, time, subprocess, sys, os, shutil, re, copy, itertools, platform
from pathlib import Path
from flask import Flask, render_template, render_template_string, request, redirect, url_for, abort, session, has_request_context, jsonify
import secrets as _secrets, datetime as _dt
import indeks
import pengaturan

import letak; AKAR = Path(__file__).resolve().parent
CFG = pengaturan.config()
import pengaturan
DOKUMEN = json.load(open(pengaturan.config_dir() / "dokumen.json", encoding="utf-8"))
KERANGKA = json.load(open(pengaturan.config_dir() / "kerangka_perkara.json", encoding="utf-8"))
ID_DOK = {d["id"] for d in DOKUMEN}
KUNCI_TERLINDUNG = {"nomor", "tanggal", "berulang", "kelola"}
STATUS = ["masuk", "lidik", "sidik", "tersangka", "pemberkasan", "tahap2", "henti_lidik", "sp3", "rj"]
KUNCI_MENIT = int(CFG.get("kunci_menit", 60))

# ---------- Langkah K145 (22 Nov 2026): daftar rujukan tindak pidana -> pasal -> isi/uraian pasal ----------
# Berkas rujukan: config LOKAL E:\PILUN\config\tindak_pidana.json (boleh juga di config Drive kalau ada).
# Bentuk: {"daftar": [{"pidana":..., "pasal":..., "uraian":...}, ...]}. Satu pidana boleh beberapa pasal.
# Pembuat program SENGAJA tidak mengisi rumusan pasal; "uraian" diisi pengguna dari rujukan resmi/spreadsheet.
def _path_pidana():
    for f in (pengaturan.config_dir() / "tindak_pidana.json", AKAR / "config" / "tindak_pidana.json"):
        try:
            if f.exists():
                return f
        except Exception:
            pass
    return AKAR / "config" / "tindak_pidana.json"

_PIDANA_CACHE = {"tanda": None, "isi": []}

def _daftar_pidana():
    """[{'pidana','pasal','uraian'}...] yang sudah dibersihkan, urut abjad pidana lalu pasal."""
    f = _path_pidana()
    try:
        tanda = (str(f), f.stat().st_mtime_ns)
    except Exception:
        tanda = (str(f), None)
    if _PIDANA_CACHE["tanda"] == tanda:      # berkas tidak berubah sejak bacaan terakhir
        return _PIDANA_CACHE["isi"]
    try:
        d = json.load(open(f, encoding="utf-8"))
    except Exception:
        return []
    hasil = []
    for x in (d.get("daftar") or []):
        if not isinstance(x, dict):
            continue
        pi = str(x.get("pidana", "")).strip()
        pa = str(x.get("pasal", "")).strip()
        if not pi and not pa:
            continue
        hasil.append({"pidana": pi, "pasal": pa, "uraian": str(x.get("uraian", "")).strip()})
    hasil.sort(key=lambda x: (x["pidana"].lower(), x["pasal"].lower()))
    _PIDANA_CACHE.update({"tanda": tanda, "isi": hasil})
    return hasil

def _pilihan_pidana():
    """Dikelompokkan per tindak pidana untuk <optgroup>: [(pidana, [(pasal, uraian), ...]), ...]."""
    kel = {}
    for x in _daftar_pidana():
        kel.setdefault(x["pidana"] or "(tanpa tindak pidana)", []).append((x["pasal"], x["uraian"]))
    return sorted(kel.items(), key=lambda kv: kv[0].lower())

KOMPUTER = os.environ.get("COMPUTERNAME") or platform.node() or "?"
app = Flask(__name__, template_folder="tampilan", static_folder="static")
# >>> PILUN_EXT (K146) - alat developer tambahan (/developer/ext/). Gagal dimuat tidak boleh mematikan aplikasi.
try:
    import pilun_ext as _pilun_ext
    _pilun_ext.init_app(app)
except Exception as _pilun_err:
    print("PILUN_EXT gagal dimuat:", _pilun_err)
# <<< PILUN_EXT

# >>> PILUN_TP (K161) - kelola rujukan tindak pidana (/developer/tindak-pidana/). Gagal dimuat tidak boleh mematikan aplikasi.
try:
    import pilun_tp as _pilun_tp
    _pilun_tp.init_app(app, lambda: _saya(), lambda: _path_pidana())
    app.config["PILUN_TP"] = True   # K177: penanda untuk menu Developer di kerangka.html
except Exception as _pilun_tp_err:
    print("PILUN_TP gagal dimuat:", _pilun_tp_err)
# K170: Aktivasi Akun (alat developer; boleh tidak disertakan di installer).
try:
    import pilun_akun as _pilun_akun
    _pilun_akun.init_app(app, lambda _n: globals()[_n])
    app.config["PILUN_AKUN"] = True   # K177: penanda untuk menu Developer di kerangka.html
except Exception as _pilun_akun_err:
    print("PILUN_AKUN gagal dimuat:", _pilun_akun_err)
# <<< PILUN_TP

# ---------- personel, identitas & hak akses ----------
def _personel():
    try:
        return pengaturan.personel()
    except Exception:
        return []


@app.before_request
def _jaga_pilun_ext():
    # K146: /developer/ext/ WAJIB login (sudah dijaga _wajib_login) DAN wajib pengelola.
    # Tanpa ini, siapa pun yang bisa membuka port 5000 dari komputer ini dapat menyunting
    # berkas JSON/Excel lewat /developer/ext/api/... tanpa hak akses.
    if (request.endpoint or "").startswith("pilun_ext."):
        s = _saya()
        if not s["ok"]:
            return redirect("/login")
        if "pengelola" not in (s.get("peran") or []):
            return jsonify(ok=False, error="Halaman ini hanya untuk pengelola (pengembang)."), 403
    return None

# ---------- Langkah K141 (22 Nov 2026): nonaktifkan personel, BUKAN hapus ----------
# Personel yang dinonaktifkan tetap ada di personel.json supaya dokumen lama (yang menyimpan NRP di bagian tim)
# tetap bisa mencetak nama dan pangkat. Ia hanya tidak bisa login dan tidak muncul di pilihan.
def _aktif(x):
    v = x.get("aktif", True)
    return not (v is False or str(v).strip().lower() in ("false", "0", "tidak", "nonaktif"))

def _personel_aktif():
    return [x for x in _personel() if _aktif(x)]

def _simpan_personel(daftar):
    """Tulis personel.json dengan cadangan .bak bertanggal. Satu jalur simpan, seperti mesin.simpan."""
    import json as _j
    f = Path(pengaturan.path_personel())
    bak = f.with_name(f.name + ".bak_" + time.strftime("%Y%m%d_%H%M%S"))
    if f.exists():
        shutil.copy2(f, bak)
    t = f.with_name(f.name + ".tmp")
    t.write_text(_j.dumps(daftar, ensure_ascii=False, indent=1), encoding="utf-8")
    _j.loads(t.read_text(encoding="utf-8"))      # validasi: yang disalin harus JSON sah
    os.replace(t, f)
    return bak.name if bak.exists() else ""

def _unit_semua(personel):
    return sorted({x.get("unit", "") for x in personel if x.get("unit")})

def _bukan_penyidik(x):
    """Baris yang perannya hanya operator/pengelola: pemakai aplikasi, bukan penyidik."""
    p = set(x.get("peran") or [])
    return bool(p) and p <= {"operator", "pengelola"}

def _penyidik(personel):
    return sorted((x for x in personel if x.get("unit") and not _bukan_penyidik(x)), key=lambda x: (x["unit"], x["id"]))

def _penyidik_grup(personel):
    return [(u, list(g)) for u, g in itertools.groupby(_penyidik(personel), key=lambda x: x["unit"])]

# ---------- login PIN (username + PIN personel; v0.4.0-uji menggantikan login Google) ----------
# Identitas = id personel + PIN; hash PIN di field pin_hash personel.json
# (modul pilun_pin). Email sesi diambil dari rekaman personel (bukan dari
# Google) agar ikatan langganan Ed25519 tetap memakai email yang sama.
import pilun_pin
LOGIN_HARI = 7
BEBAS_LOGIN = {"login_halaman", "login_masuk", "keluar_sesi", "static"}
import langganan
BEBAS_LANGGANAN = {"langganan_halaman", "langganan_minta"}

def _kunci_sesi():
    f = letak.DATA / "lokal" / "kunci_sesi.txt"
    try:
        k = f.read_text(encoding="utf-8").strip()
    except Exception:
        k = ""
    if len(k) < 32:
        k = _secrets.token_hex(32)
        f.parent.mkdir(exist_ok=True)
        f.write_text(k, encoding="utf-8")
    return k

app.secret_key = _kunci_sesi()
app.permanent_session_lifetime = _dt.timedelta(days=LOGIN_HARI)
app.config["SESSION_COOKIE_NAME"] = "pilun_sesi"
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

def _email(x):
    return str(x.get("email") or "").strip().lower()

def _saya():
    kosong = {"id": "", "unit": "", "peran": [], "ok": False, "ket": "belum login"}
    if not has_request_context():
        return kosong
    sid = str(session.get("id", "")).strip()
    if not sid:
        return kosong
    try:
        umur = time.time() - float(session.get("masuk", 0))
    except Exception:
        umur = LOGIN_HARI * 86400 + 1
    if umur > LOGIN_HARI * 86400 or umur < -300:
        return dict(kosong, ket=f"login sudah lewat {LOGIN_HARI} hari, silakan masuk lagi")
    org = next((x for x in _personel() if x.get("id") == sid), None)
    if not org:
        return {"id": sid, "unit": "", "peran": [], "ok": False, "ket": f"'{sid}' tidak ada di personel.json"}
    if not _aktif(org):
        return {"id": sid, "unit": "", "peran": [], "ok": False, "ket": "akun ini dinonaktifkan pengelola"}
    return {"id": sid, "unit": org.get("unit", ""), "peran": org.get("peran", []), "ok": True, "ket": ""}

@app.before_request
def _wajib_login():
    if request.endpoint in BEBAS_LOGIN:
        return None
    s = _saya()
    if not s["ok"]:
        return redirect("/login")
    if request.endpoint not in BEBAS_LANGGANAN and not _langganan(s)[0]:
        return redirect("/langganan")
    return None

HAL_LOGIN = """<!doctype html><html lang="id"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Masuk - PILUN</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{min-height:100vh;display:grid;place-items:center;padding:20px;overflow-x:hidden;font:14px/1.5 "Segoe UI",system-ui,sans-serif;color:#101820;background:#0b2029}
.lg-latar{position:fixed;top:-20%;right:-20%;bottom:-20%;left:-20%;filter:blur(80px) saturate(1.05);animation:lg-hanyut 22s ease-in-out infinite alternate;
background:radial-gradient(40% 50% at 20% 30%,#4f9fb3 0%,transparent 70%),radial-gradient(35% 45% at 80% 20%,#dfe9ee 0%,transparent 70%),radial-gradient(45% 40% at 70% 85%,#235e7c 0%,transparent 70%),radial-gradient(30% 35% at 35% 90%,#c9b48a 0%,transparent 70%),linear-gradient(160deg,#17384a,#0b2029)}
.lg-kartu{position:relative;width:100%;max-width:410px;text-align:center;padding:36px 32px 26px;background:rgba(255,255,255,.92);
-webkit-backdrop-filter:blur(26px) saturate(1.3);backdrop-filter:blur(26px) saturate(1.3);border:1px solid rgba(255,255,255,.75);border-radius:16px;
box-shadow:0 14px 40px rgba(6,26,38,.22),inset 0 1px 0 rgba(255,255,255,.9);animation:lg-masuk .7s cubic-bezier(.2,.8,.2,1) both}
.lg-em{display:block;width:104px;height:104px;margin:0 auto}
.lg-em path{fill:none;stroke-width:1.6;stroke-dasharray:1;stroke-dashoffset:0;animation:lg-gambar 1.4s .25s cubic-bezier(.4,0,.2,1) both}
.lg-em .lg-n{stroke:#12324a}
.lg-em .lg-g{stroke:#b08d4a;animation-delay:.55s}
.lg-em .lg-p{stroke-width:5}
.lg-nama{margin-top:16px;font-family:Georgia,"Times New Roman",serif;font-weight:400;font-size:30px;line-height:1.1;letter-spacing:.34em;padding-left:.34em;color:#12324a;animation:lg-naik .7s 1.25s both}
.lg-garis{display:block;width:44px;height:1px;margin:12px auto 10px;background:#b08d4a;animation:lg-lebar .8s 1.45s cubic-bezier(.2,.8,.2,1) both}
.lg-tag{font-size:11px;letter-spacing:.26em;padding-left:.26em;text-transform:uppercase;color:#5b6b7b;animation:lg-pudar .8s 1.65s both}
.lg-ajak{margin:24px 0 16px;color:#33414f;animation:lg-naik .6s 1.8s both}
.lg-salah{text-align:left;font-size:13px;font-weight:600;border-radius:8px;padding:10px 12px;margin-bottom:14px;color:#9b1c1c;background:rgba(220,38,38,.10);border:1px solid rgba(220,38,38,.30);animation:lg-guncang .35s 1.9s ease both}
.lg-label{display:block;text-align:left;font-size:12px;font-weight:600;letter-spacing:.04em;color:#33414f;margin:0 0 6px;animation:lg-naik .6s 1.86s both}
.lg-input{width:100%;min-height:46px;padding:8px 12px;font:inherit;font-size:15px;color:#101820;background:#fff;border:1px solid rgba(18,50,74,.35);border-radius:10px;margin-bottom:14px;animation:lg-naik .6s 1.86s both}
.lg-input:focus-visible{outline:2px solid #1a56c4;outline-offset:2px}
.lg-tombol{width:100%;min-height:46px;padding:8px 16px;font:inherit;font-size:15px;font-weight:600;letter-spacing:.02em;border:0;border-radius:10px;cursor:pointer;
display:flex;align-items:center;justify-content:center;gap:10px;color:#fff;background:#1a56c4;box-shadow:0 4px 12px rgba(26,86,196,.28);
transition:background-color .2s ease,box-shadow .2s ease;animation:lg-naik .6s 1.92s both}
.lg-tombol:hover{background:#154399;box-shadow:0 6px 18px rgba(26,86,196,.34)}
.lg-tombol:focus-visible{outline:2px solid #12324a;outline-offset:3px}
.lg-tombol.lg-sibuk{cursor:progress;opacity:.8;background:#1a56c4}
.lg-tombol.lg-sibuk::before{content:"";width:16px;height:16px;flex:none;border-radius:50%;border:2px solid currentColor;border-right-color:transparent;animation:lg-putar .7s linear infinite}
.lg-ket{font-size:12px;margin-top:18px;padding-top:14px;border-top:1px solid rgba(18,50,74,.12);line-height:1.6;color:#5b6b7b;animation:lg-naik .6s 2.04s both}
@keyframes lg-hanyut{from{transform:translate(-3%,-2%) rotate(0deg) scale(1)}to{transform:translate(4%,3%) rotate(6deg) scale(1.06)}}
@keyframes lg-masuk{from{opacity:0;transform:translateY(20px)}to{opacity:1;transform:none}}
@keyframes lg-naik{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}
@keyframes lg-gambar{from{stroke-dashoffset:1}to{stroke-dashoffset:0}}
@keyframes lg-pudar{from{opacity:0}to{opacity:1}}
@keyframes lg-lebar{from{transform:scaleX(0)}to{transform:none}}
@keyframes lg-guncang{from{transform:none}25%{transform:translateX(-5px)}75%{transform:translateX(5px)}to{transform:none}}
@keyframes lg-putar{to{transform:rotate(360deg)}}
@media (prefers-reduced-motion:reduce){
*,*::before,*::after{animation-duration:.001ms !important;animation-delay:0s !important;animation-iteration-count:1 !important;transition-duration:.001ms !important}
}
</style></head><body>
<div class="lg-latar" aria-hidden="true"></div>
<main class="lg-kartu">
<svg class="lg-em" viewBox="0 0 120 120" aria-hidden="true">
<path class="lg-g" pathLength="1" d="M18 44 A42 42 0 0 1 102 44"/>
<path class="lg-n" pathLength="1" d="M26 44 A34 34 0 0 1 94 44"/>
<path class="lg-n" pathLength="1" d="M18 46 H102"/>
<path class="lg-n lg-p" pathLength="1" d="M28 98 V52"/>
<path class="lg-n lg-p" pathLength="1" d="M44 98 V52"/>
<path class="lg-n lg-p" pathLength="1" d="M60 98 V52"/>
<path class="lg-n lg-p" pathLength="1" d="M76 98 V52"/>
<path class="lg-n lg-p" pathLength="1" d="M92 98 V52"/>
<path class="lg-n" pathLength="1" d="M18 104 H102"/>
<path class="lg-g" pathLength="1" d="M24 110 H96"/>
</svg>
<h1 class="lg-nama">PILUN</h1>
<i class="lg-garis"></i>
<div class="lg-tag">Pengelola Perkara</div>
<p class="lg-ajak">Masuk dengan nama pengguna dan PIN yang terdaftar sebagai personel.</p>
{% if pesan %}<div class="lg-salah" role="alert">{{ pesan }}</div>{% endif %}
<form id="lg-form" method="post" action="/login">
<label class="lg-label" for="lg-id">Nama pengguna (ID personel)</label>
<input class="lg-input" id="lg-id" name="id" autocomplete="username" required>
<label class="lg-label" for="lg-pin">PIN</label>
<input class="lg-input" id="lg-pin" name="pin" type="password" inputmode="numeric" autocomplete="current-password" required>
<button id="lg-tombol" class="lg-tombol" type="submit">Masuk</button></form>
<p class="lg-ket">Login berlaku {{ hari }} hari.<br>
Belum punya PIN atau lupa PIN? Hubungi pengelola PILUN untuk menetapkannya.</p>
</main>
<script>
(function(){
  var f = document.getElementById("lg-form");
  var t = document.getElementById("lg-tombol");
  var asli = t.textContent;
  var kirim = false;
  function pulih(){
    kirim = false;
    t.classList.remove("lg-sibuk");
    t.removeAttribute("aria-busy");
    t.textContent = asli;
  }
  f.addEventListener("submit", function(e){
    if (kirim) { e.preventDefault(); return; }
    kirim = true;
    t.classList.add("lg-sibuk");
    t.setAttribute("aria-busy", "true");
    t.textContent = "Memeriksa...";
    setTimeout(pulih, 15000);
  });
  window.addEventListener("pageshow", pulih);
})();
</script>
</body></html>"""

def _hal_login(pesan=""):
    return render_template_string(HAL_LOGIN, gaya=GAYA, pesan=pesan, hari=LOGIN_HARI)

@app.route("/login")
def login_halaman():
    s = _saya()
    if s["ok"]:
        return redirect("/")
    return _hal_login("" if s["ket"] == "belum login" else s["ket"])

# Jeda sederhana anti tebak PIN: sesudah BATAS_GAGAL_LOGIN kali gagal,
# id dikunci JEDA_LOGIN_MENIT menit. Keadaan hanya di memori proses.
_KUNCI_LOGIN = {}
BATAS_GAGAL_LOGIN = 5
JEDA_LOGIN_MENIT = 5

def _login_terkunci(pid):
    """Sisa menit kunci login untuk pid (0 = tidak terkunci)."""
    k = _KUNCI_LOGIN.get(pid)
    if k and k.get("sampai", 0) > time.time():
        return int(k["sampai"] - time.time()) // 60 + 1
    return 0

def _login_gagal(pid):
    k = _KUNCI_LOGIN.setdefault(pid, {"gagal": 0, "sampai": 0})
    k["gagal"] += 1
    if k["gagal"] >= BATAS_GAGAL_LOGIN:
        k["sampai"] = time.time() + JEDA_LOGIN_MENIT * 60
        k["gagal"] = 0

@app.route("/login", methods=["POST"])
def login_masuk():
    pid = str(request.form.get("id", "")).strip()
    pin = str(request.form.get("pin", "")).strip()
    if pid and _login_terkunci(pid):
        return _hal_login(f"Terlalu banyak percobaan gagal. Coba lagi dalam {_login_terkunci(pid)} menit.")
    org = next((x for x in _personel() if x.get("id") == pid), None)
    if org is not None and _aktif(org) and not pilun_pin.akun_punya_pin(org):
        return _hal_login("PIN belum diatur untuk akun ini. Hubungi pengelola PILUN untuk menetapkan PIN Anda.")
    if org is None or not _aktif(org) or not pilun_pin.cocok(org, pin):
        if pid:
            _login_gagal(pid)
        return _hal_login("Nama pengguna atau PIN salah.")
    _KUNCI_LOGIN.pop(pid, None)
    session.clear()
    session["id"] = org.get("id", "")
    session["email"] = _email(org)
    session["masuk"] = int(time.time())
    session.permanent = True
    return redirect("/")

@app.route("/keluar")
def keluar_sesi():
    session.clear()
    return redirect("/login")

# ---------- langganan ----------
def _langganan(s):
    return langganan.status(s["id"], session.get("email", ""), s["peran"])

HAL_LANGGANAN = """<!doctype html><html lang="id"><head><meta charset="utf-8"><title>Langganan - PILUN</title>{{ gaya|safe }}</head><body>
<h1>Langganan PILUN</h1><div class="sub">{{ nama }} &middot; <a href="/">Ke daftar perkara</a> &middot; <a href="/keluar">Keluar</a></div>
{% if pesan %}<p><b>{{ pesan }}</b></p>{% endif %}
{% if aktif %}<p>Status: <b>AKTIF</b>{% if sampai %} sampai {{ sampai }}{% else %} ({{ ket }}){% endif %}</p>
{% else %}<p style="color:#a40000">Status: <b>BELUM AKTIF</b> &mdash; {{ ket }}</p>
{% if sudah_minta %}<p>Permintaan aktivasi sudah terkirim. Hubungi pengelola PILUN, lalu muat ulang halaman ini.</p>
{% else %}<form method="post" action="/langganan/minta"><button class="utama" type="submit">Minta aktivasi</button></form>{% endif %}
{% endif %}
{% if pengelola %}<h2>Permintaan aktivasi</h2>
{% if not bisa %}<p style="color:#a40000">Kunci rahasia tidak ada di laptop ini, jadi persetujuan tidak bisa dilakukan dari sini.</p>{% endif %}
{% if not daftar %}<p class="sub">Tidak ada permintaan.</p>{% endif %}
{% for d in daftar %}<form method="post" action="/langganan/setujui" class="bar" onsubmit="return confirm('Setujui langganan ini?')">
<b>{{ d.nama }}</b> <span>{{ d.email }} &middot; diminta {{ d.waktu }}</span>
<input type="hidden" name="id" value="{{ d.id }}">
<select name="lama"><option value="1">1 bulan</option><option value="3">3 bulan</option><option value="6">6 bulan</option><option value="12">12 bulan</option><option value="tanggal">sampai tanggal di kanan</option></select>
<input type="date" name="tanggal">
<button class="utama" type="submit" {% if not bisa %}disabled{% endif %}>Setujui</button></form>{% endfor %}
{% endif %}
</body></html>"""

def _hal_langganan(pesan=""):
    s = _saya()
    aktif, sampai, ket = _langganan(s)
    pengelola = "pengelola" in s["peran"]
    minta = langganan.permintaan()
    daftar = []
    if pengelola:
        orang = {x.get("id"): x for x in _personel()}
        for m in minta:
            o = orang.get(m.get("id"))
            if o and _email(o):
                daftar.append({"id": m["id"], "nama": _sebut(m["id"]), "email": _email(o), "waktu": str(m.get("waktu", ""))})
    return render_template_string(HAL_LANGGANAN, gaya=GAYA, pesan=pesan, nama=_sebut(s["id"]),
                                  aktif=aktif, sampai=sampai, ket=ket,
                                  sudah_minta=any(m.get("id") == s["id"] for m in minta),
                                  pengelola=pengelola, bisa=langganan.bisa_menyetujui(), daftar=daftar)

@app.route("/langganan")
def langganan_halaman():
    return _hal_langganan()

@app.route("/langganan/minta", methods=["POST"])
def langganan_minta():
    s = _saya()
    if _langganan(s)[0]:
        return _hal_langganan("Langganan Anda sudah aktif, tidak perlu meminta.")
    try:
        langganan.minta(s["id"], session.get("email", ""))
    except Exception as e:
        return _hal_langganan("Permintaan gagal disimpan (" + type(e).__name__ + "). Periksa Google Drive, lalu coba lagi.")
    return redirect("/langganan")

@app.route("/langganan/setujui", methods=["POST"])
def langganan_setujui():
    s = _saya()
    if "pengelola" not in s["peran"]:
        return _hal_langganan("Ditolak: hanya pengelola yang boleh menyetujui langganan."), 403
    if not langganan.bisa_menyetujui():
        return _hal_langganan("Ditolak: kunci rahasia tidak ada di laptop ini.")
    sid = request.form.get("id", "").strip()
    o = next((x for x in _personel() if x.get("id") == sid), None)
    if not o or not _email(o):
        return _hal_langganan("Ditolak: orang ini tidak ada di personel.json atau belum punya email.")
    try:
        sampai = langganan.sampai_dari(request.form.get("lama", ""), request.form.get("tanggal", ""))
    except ValueError as e:
        return _hal_langganan("Ditolak: " + str(e) + ".")
    try:
        langganan.setujui(sid, _email(o), sampai)
    except Exception as e:
        return _hal_langganan("Persetujuan gagal disimpan (" + type(e).__name__ + "). Tidak ada langganan yang aktif.")
    return _hal_langganan("Langganan " + _sebut(sid) + " aktif sampai " + sampai.isoformat() + ".")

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
    # Langkah K91: Kanit/operator boleh mengambil perkara masuk yang belum punya unit dan penyidik.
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

def _muat_kerja(p):
    if not _path_sah(p):
        abort(404)
    import mesin
    kf = mesin.cek_konflik(Path(p).parent)
    if kf:
        return None, redirect(url_for('detail', p=p, salah='Ditolak: ada file konflik sinkronisasi Drive (' + ', '.join(kf) + '). Bereskan dulu; tidak ada yang diubah.'))
    P = json.load(open(p, encoding="utf-8"))
    boleh, alasan = _boleh_kerja(_saya(), P.get("kelola", {}))
    if not boleh:
        return None, redirect(url_for("detail", p=p, salah=f"Ditolak: {alasan}. Tidak ada yang diubah."))
    return P, None

# ---------- kunci perkara (.kunci.json di folder perkara) ----------
def _f_kunci(p):
    return Path(p).parent / ".kunci.json"

def _baca_kunci(p):
    """Kunci yang masih berlaku, atau None (tidak ada / rusak / kedaluwarsa)."""
    f = _f_kunci(p)
    if not f.exists():
        return None
    try:
        k = json.load(open(f, encoding="utf-8"))
    except Exception:
        return None
    sisa = k.get("sampai_epoch", 0) - time.time()
    if sisa <= 0:
        return None
    k["sisa_menit"] = int(sisa // 60) + 1
    return k

def _kunci_orang_lain(p, s):
    k = _baca_kunci(p)
    return k if k and k.get("oleh") != s["id"] else None

def _pasang_kunci(p, s, untuk):
    akhir = time.time() + KUNCI_MENIT * 60
    k = {"oleh": s["id"], "komputer": KOMPUTER, "untuk": untuk,
         "sejak": time.strftime("%Y-%m-%d %H:%M"),
         "sampai": time.strftime("%Y-%m-%d %H:%M", time.localtime(akhir)), "sampai_epoch": akhir}
    f = _f_kunci(p)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(k, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, f)

def _lepas_kunci(p, s=None):
    """Hapus kunci. Jika s diberikan, hanya kunci milik s (atau yang sudah kedaluwarsa) yang dihapus."""
    f = _f_kunci(p)
    if not f.exists():
        return
    if s is not None:
        k = _baca_kunci(p)
        if k and k.get("oleh") != s["id"]:
            return
    try:
        f.unlink()
    except OSError:
        pass

def _tolak_kunci(p, k):
    return redirect(url_for("detail", p=p, salah=f"Sedang dikerjakan oleh {k['oleh']} ({k['komputer']}) untuk {k['untuk']} "
                            f"sejak {k['sejak']}; kunci berakhir {k['sampai']} (sisa {k['sisa_menit']} menit). Tidak ada yang diubah."))

# ---------- Langkah ES (17 Nov 2026): daftar perkara - sebutan personel, nomor lengkap, tanggal ----------
ROMAWI = ["", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"]
BULAN_ID = ["", "Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"]

def _peta_sebutan():
    """ID personel -> 'PANGKAT NAMA' untuk ditampilkan."""
    return {str(x.get("id", "")): " ".join(t for t in (str(x.get("pangkat", "") or "").strip(), str(x.get("nama", "") or "").strip()) if t)
            for x in _personel() if x.get("id")}

def _sebut(pid, peta=None):
    """Pangkat dan nama dari ID personel; ID apa adanya bila tidak dikenal."""
    pid = str(pid or "").strip()
    if not pid:
        return ""
    if peta is None:
        peta = _peta_sebutan()
    return peta.get(pid) or pid

def _tgl_bagian(teks):
    """Tanggal tersimpan -> (tahun, bulan, hari) atau None."""
    teks = str(teks or "").strip()
    if not teks:
        return None
    m = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})", teks)
    try:
        if m:
            t, b, h = (int(x) for x in m.groups())
        else:
            import mesin
            d = mesin.parse_tgl(teks)
            t, b, h = int(d.year), int(d.month), int(d.day)
    except Exception:
        return None
    return (t, b, h) if 1 <= b <= 12 and 1 <= h <= 31 else None

def _label_daftar(jenis, no, tgl, label):
    """-> (sebutan perkara, tanggal ISO untuk urut, tanggal untuk tampil)."""
    label = str(label or "").strip()
    no = str(no or "").strip()
    jenis = str(jenis or "").strip().upper() or (label.split(" ")[0].upper() if label else "")
    d = _tgl_bagian(tgl)
    iso = "%04d-%02d-%02d" % d if d else ""
    tampil = "%d %s %d" % (d[2], BULAN_ID[d[1]], d[0]) if d else str(tgl or "").strip()
    if d and no and jenis == "LP":
        label = "LP/B/%s/%s/%d" % (no, ROMAWI[d[1]], d[0])
    elif d and no and jenis == "LPM":
        label = "LPM/%s/%s/%d" % (no, ROMAWI[d[1]], d[0])
    return (label or no or "?"), iso, tampil

# Langkah K185 (22 Nov 2026): "belum disposisi" dihitung dari isi perkara, bukan dari status yang tersimpan.
# Aturan: penyidik pembantu (tim.pembantu1) kosong -> tampil "masuk" (= belum disposisi), kecuali perkara sudah selesai.
# Pembantu sudah ada tetapi status tersimpan masih "masuk" -> tampil "lidik". Berkas perkara tidak diubah.
_INGAT_PEMBANTU = {}
_STATUS_SELESAI = ("tahap2", "henti_lidik", "sp3", "rj", "naik LP")

def _ada_pembantu(path):
    """True/False: tim.pembantu1 terisi. None bila berkas tidak terbaca. Diingat selama berkas tidak berubah."""
    try:
        st = Path(path).stat()
        cap = (st.st_mtime_ns, st.st_size)
        lama = _INGAT_PEMBANTU.get(path)
        if lama and lama[0] == cap:
            return lama[1]
        with open(path, encoding="utf-8-sig") as fh:
            P = json.load(fh)
        tim = P.get("tim") if isinstance(P, dict) else None
        if not isinstance(tim, dict):
            tim = {}
        ada = bool(str(tim.get("pembantu1") or "").strip())
        _INGAT_PEMBANTU[path] = (cap, ada)
        return ada
    except Exception:
        return None

def _status_tampil(status, path):
    """Status untuk Daftar Laporan dan Dashboard. "masuk" di sini berarti belum disposisi."""
    ada = _ada_pembantu(path)
    if ada is None:
        return status
    if not ada:
        return status if status in _STATUS_SELESAI else "masuk"
    return "lidik" if status == "masuk" else status

def _rows_daftar(personel=None):
    """Baris daftar perkara siap tampil (dict), dari indeks."""
    peta = _peta_sebutan()
    try:      # K173: tindak pidana per laporan, untuk kolom di Daftar Laporan
        _pid = indeks.peta_pidana()
    except Exception:
        _pid = {}
    hasil = []
    for r in indeks.daftar(personel):
        r = list(r) + [""] * 11
        label, iso, tampil = _label_daftar(r[9], r[0], r[8], r[6])
        hasil.append({"path": r[5], "label": label, "status": r[1] or "", "unit": r[2] or "", "pj": r[3] or "",
                      "pj_nama": _sebut(r[3], peta), "pelapor": r[4] or "", "terlapor": r[7] or "",
                      "tgl_iso": iso, "tgl_tampil": tampil, "diubah": r[10] or "", "pidana": str(_pid.get(r[5]) or "")})
    for _r in hasil:   # Langkah K185: status tampil dihitung dari penunjukan penyidik pembantu
        _r["status_simpan"] = _r["status"]
        _r["status"] = _status_tampil(_r["status"], _r["path"])
    try:      # Langkah K195: data lama dari spreadsheet unit (pilun_lama.py) ikut tampil dan dihitung
        hasil.extend(_pilun_lama.baris_daftar(personel))
    except Exception as _e_lama:
        print("PILUN_LAMA tidak terbaca:", type(_e_lama).__name__, _e_lama)
    return hasil

@app.context_processor
def _ctx():
    # Langkah K141: menu Perkara Saya + judul perkara yang sedang dibuka (dipakai kerangka.html).
    s = _saya()
    saya_saja = request.endpoint == "daftar" and str(request.args.get("personel", "")) == str(s["id"]) and s["ok"]
    perkara_menu = None
    p = request.args.get("p", "")
    if request.endpoint in ("detail", "edit", "kelola", "hapus", "isian", "selra_dok") and p:
        try:
            P = json.load(open(p, encoding="utf-8"))
            judul = indeks.label(P)
            K = P.get("kelola", {}) or {}
            milik = s["ok"] and (str(s["id"]) in [str(a) for a in (K.get("anggota") or [])]
                                 or str(K.get("penyidik_utama", "")) == str(s["id"]))
            perkara_menu = {"judul": judul, "path": p, "milik": milik}
        except Exception:
            perkara_menu = None
    # Langkah K144: menu Perkara bisa dibuka/tutup. Diagram menu tetap terbuka bila pengguna membukanya,
    # atau otomatis terbuka saat sedang berada di halaman perkara.
    if "menu_sub" in request.args:
        perkara_buka = request.args.get("menu_sub") == "1"
    else:
        perkara_buka = request.endpoint in ("daftar", "detail", "edit", "kelola", "hapus", "isian", "selra_dok")
    if perkara_buka and "menu_sub" not in request.args:
        perkara_buka = True
    # Langkah K145: rujukan tindak pidana untuk form perkara baru.
    _pil = _pilihan_pidana()
    return {"saya": s, "saya_nama": _sebut(s["id"]) if s["ok"] else "",
            "saya_saja": saya_saja, "perkara_menu": perkara_menu, "perkara_buka": perkara_buka,
            "pilihan_pidana": _pil,
            "pilihan_unit": _unit_semua(_personel_aktif()), "saya_pimpinan": _pimpinan(s),   # Langkah K185
            "pilihan_nama": {pi for pi, _ in _pil}, "info_versi": _info_versi_tampil(),   # v0.3.0-uji: banner versi baru
            "semua_pasal": {pa for _, ps in _pil for pa, _ in ps}}

GAYA = """<style>
  body{font-family:Segoe UI,Arial,sans-serif;margin:24px;background:#f4f6f8;color:#222}
  h1{margin:0 0 4px} h2{margin:20px 0 8px;font-size:17px} .sub{color:#666;margin-bottom:16px}
  .bar{display:flex;gap:8px;align-items:center;margin-bottom:12px;flex-wrap:wrap}
  input,select,button,textarea{padding:5px 8px;font-size:13px;font-family:inherit} button{cursor:pointer} a{color:#1a5fb4}
  button.utama{background:#1a5fb4;color:#fff;border:0;border-radius:4px}
  button.bahaya{background:#a51d2d;color:#fff;border:0;border-radius:4px}   /* Langkah K136: tombol hapus/arsip */
  button.bahaya:disabled{background:#a51d2d}
  button:disabled{cursor:not-allowed;opacity:.55}
  table{border-collapse:collapse;width:100%;background:#fff;margin-bottom:8px}
  th,td{border:1px solid #d8dde3;padding:6px 8px;text-align:left;font-size:14px;vertical-align:top}
  th{background:#e9eef3} tr:hover td{background:#f7fbff}
  .st{padding:2px 8px;border-radius:10px;background:#dde7f5;font-size:12px}
  .path,.kecil{color:#888;font-size:12px} .grid{display:grid;grid-template-columns:1fr 1fr;gap:16px}
  td.k{width:30%;color:#555} pre{background:#fff;border:1px solid #d8dde3;padding:12px;white-space:pre-wrap}
  .ok{color:#1b7f3b;font-weight:bold} .gagal{color:#b3261e;font-weight:bold}
  form.inline{display:flex;gap:4px;align-items:center;margin:2px 0;flex-wrap:wrap} input.nomor{width:70px}
  input.isi,textarea.isi,select.isi{width:100%;box-sizing:border-box}
  .pesan{background:#e6f4ea;border:1px solid #9ad0a8;padding:8px 12px;margin-bottom:12px}
  .salah{background:#fdecea;border:1px solid #f0a9a3;padding:8px 12px;margin-bottom:12px}
  .info{background:#fff8e1;border:1px solid #e6c860;padding:8px 12px;margin-bottom:12px;display:flex;gap:12px;align-items:center;flex-wrap:wrap}
  td.multi{white-space:pre-wrap} .sempit{max-width:640px}
  .kotak{background:#fff;border:1px solid #d8dde3;padding:12px;margin-bottom:12px}
  .saya{position:fixed;top:10px;right:16px;background:#fff;border:1px solid #d8dde3;border-radius:6px;padding:6px 12px;font-size:13px}
  .saya.buruk{background:#fdecea;border-color:#f0a9a3;color:#b3261e}
  label.radio{display:block;margin:4px 0;font-size:13px}
</style>"""

KEPALA = """{% if saya.ok %}<div class="saya">Anda: <b>{{ saya.id }}</b> &middot; {{ saya.unit or 'lintas unit' }} &middot; {{ saya.peran|join(', ') }}</div>
{% else %}<div class="saya buruk">Pemakai tidak dikenal: {{ saya.ket }}</div>{% endif %}"""

# ---------- kelola PIN (v0.4.0-uji) ----------
@app.route("/developer/pin", methods=["POST"])
def developer_pin():
    s = _saya()
    if "pengelola" not in s["peran"]:
        return "Ditolak: hanya pengelola yang boleh mengatur PIN.", 403
    pid = str(request.form.get("id", "")).strip()
    pin = str(request.form.get("pin", "")).strip()
    if pin != str(request.form.get("pin2", "")).strip():
        return redirect(url_for("developer", salah="Ditolak: PIN dan ulangan PIN tidak sama."))
    daftar = _personel()
    try:
        pilun_pin.tetapkan_pin(daftar, pid, pin)
    except ValueError as e:
        return redirect(url_for("developer", salah="Ditolak: " + str(e)))
    _simpan_personel(daftar)
    return redirect(url_for("developer", pesan=f"PIN untuk {pid} sudah diatur."))

HAL_GANTI_PIN = """<!doctype html><html lang="id"><head><meta charset="utf-8"><title>Ganti PIN - PILUN</title>""" + GAYA + """</head><body>""" + KEPALA + """
<a href="/">&larr; Ke daftar perkara</a>
<h1>Ganti PIN</h1>
<div class="sub">{{ nama }} &middot; PIN baru berlaku untuk masuk berikutnya.</div>
{% if pesan %}<div class="pesan">{{ pesan }}</div>{% endif %}
{% if salah %}<div class="salah">{{ salah }}</div>{% endif %}
<form method="post" class="sempit">
<table>
<tr><td class="k">PIN lama</td><td><input class="isi" type="password" name="pin_lama" inputmode="numeric" autocomplete="current-password" required></td></tr>
<tr><td class="k">PIN baru (4-8 digit)</td><td><input class="isi" type="password" name="pin_baru" inputmode="numeric" autocomplete="new-password" required></td></tr>
<tr><td class="k">Ulangi PIN baru</td><td><input class="isi" type="password" name="pin_baru2" inputmode="numeric" autocomplete="new-password" required></td></tr>
</table>
<div class="bar"><button type="submit" class="utama">Ganti PIN</button></div>
</form></body></html>"""

def _hal_ganti_pin(pesan="", salah=""):
    s = _saya()
    return render_template_string(HAL_GANTI_PIN, gaya=GAYA, nama=_sebut(s["id"]),
                                  pesan=pesan, salah=salah)

@app.route("/pin", methods=["GET", "POST"])
def ganti_pin():
    s = _saya()
    if request.method == "POST":
        org = next((x for x in _personel() if x.get("id") == s["id"]), None)
        if org is None or not pilun_pin.cocok(org, str(request.form.get("pin_lama", "")).strip()):
            return _hal_ganti_pin(salah="PIN lama salah.")
        baru = str(request.form.get("pin_baru", "")).strip()
        if baru != str(request.form.get("pin_baru2", "")).strip():
            return _hal_ganti_pin(salah="PIN baru dan ulangannya tidak sama.")
        daftar = _personel()
        try:
            pilun_pin.tetapkan_pin(daftar, s["id"], baru)
        except ValueError as e:
            return _hal_ganti_pin(salah=str(e))
        _simpan_personel(daftar)
        return _hal_ganti_pin(pesan="PIN berhasil diganti.")
    return _hal_ganti_pin()

HAL_DAFTAR = """<!doctype html><html lang="id"><head><meta charset="utf-8"><title>PILUN</title>""" + GAYA + """
</head><body>""" + KEPALA + """
<h1>PILUN &mdash; Daftar Perkara</h1>
<div class="sub">Sumber: {{ sumber }} &middot; {{ n }} perkara</div>
{% if pesan %}<div class="pesan">{{ pesan }}</div>{% endif %}
{% if salah %}<div class="salah">{{ salah }}</div>{% endif %}
<div class="bar">
  <form method="get" style="display:flex;gap:8px">
    <input name="personel" placeholder="ID personel (perkara saya)" value="{{ personel }}">
    <button type="submit">Saring</button>
    {% if personel %}<a href="{{ url_for('daftar') }}"><button type="button">Semua</button></a>{% endif %}
  </form>
  <form method="post" action="{{ url_for('segarkan') }}"><button type="submit">&#8635; Segarkan indeks</button></form>
  {% if boleh_buat %}<a href="{{ url_for('baru') }}"><button type="button" class="utama">+ Perkara baru</button></a>
  {% else %}<button type="button" class="utama" disabled title="{{ alasan_buat }}">+ Perkara baru</button><span class="kecil">{{ alasan_buat }}</span>{% endif %}
</div>
<table><tr><th>Perkara</th><th>Status</th><th>Unit</th><th>Penyidik utama</th><th>Pelapor</th><th>Lokasi data</th></tr>
{% for r in rows %}
<tr><td><a href="{{ url_for('detail', p=r[5]) }}"><b>{{ r[6] or r[0] }}</b></a></td><td><span class="st">{{ r[1] }}</span></td>
    <td>{{ r[2] }}</td><td>{{ r[3] }}</td><td>{{ r[4] }}</td><td class="path">{{ r[5] }}</td></tr>
{% else %}<tr><td colspan="6">Tidak ada perkara.</td></tr>{% endfor %}
</table></body></html>"""

HAL_BARU = """<!doctype html><html lang="id"><head><meta charset="utf-8"><title>PILUN - Perkara baru</title>""" + GAYA + """
</head><body>""" + KEPALA + """
<a href="{{ url_for('daftar') }}">&larr; Batal, kembali ke daftar</a>
<h1>Perkara baru</h1>
<div class="sub">Isian pokok saja; data lain dilengkapi lewat <i>Edit data perkara</i>. Status awal: <b>masuk</b>.<br>
Folder dibuat di <code>{{ sumber }}\\&lt;tahun&gt;\\</code> dengan nama <code>LP_&lt;nomor&gt;_&lt;tahun&gt;</code>, <code>LPM_&lt;nomor&gt;_&lt;tahun&gt;</code>, atau <code>Pengaduan_&lt;pelapor&gt;_&lt;tanggal&gt;_vs_&lt;terlapor&gt;</code>. Tidak ada yang ditimpa.
Unit dan penyidik dipilih dari daftar personel.</div>
{% if salah %}<div class="salah">{{ salah }}</div>{% endif %}
<form method="post" class="sempit">
  <table>
    <tr><td class="k">Jenis dasar *</td><td><select class="isi" name="jenis_dasar" id="jd">
      {% for kode, ket in [('LP','LP'),('LPM','LPM'),('SPM','SPM - surat pengaduan masyarakat')] %}<option value="{{ kode }}" {% if kode == f.get('jenis_dasar','LP') %}selected{% endif %}>{{ ket }}</option>{% endfor %}</select></td></tr>
    <tr id="baris_lp"><td class="k">No. LP *</td><td><input class="isi" name="lp" id="lp" value="{{ f.get('lp','') }}" placeholder="misal 125"></td></tr>
    <tr><td class="k" id="label_tgl">Tanggal LP</td><td><input class="isi" type="date" name="tanggal_lp" id="tgl" value="{{ f.get('tanggal_lp','') }}"></td></tr>
    <tr><td class="k">Unit *</td><td><select class="isi" name="unit" id="unit">
      {% for u in unit_pilihan %}<option {% if u == f.get('unit') %}selected{% endif %}>{{ u }}</option>{% endfor %}</select></td></tr>
    <tr><td class="k">Penyidik utama *</td><td><select class="isi" name="penyidik_utama" id="pu">
      {% for x in penyidik %}<option value="{{ x.id }}" data-unit="{{ x.unit }}" {% if x.id == f.get('penyidik_utama') %}selected{% endif %}>{{ x.id }} &middot; {{ x.unit }} &middot; {{ x.peran|join(', ') }}</option>{% endfor %}</select></td></tr>
    <tr><td class="k" id="label_pelapor">Nama pelapor</td><td><input class="isi" name="pelapor_nama" id="pelapor" value="{{ f.get('pelapor_nama','') }}"></td></tr>
    <tr><td class="k">Nama terlapor</td><td><input class="isi" name="terlapor_nama" value="{{ f.get('terlapor_nama','') }}" placeholder="boleh kosong"></td></tr>
    <tr><td class="k">Pasal</td><td><input class="isi" name="pasal" value="{{ f.get('pasal','') }}"></td></tr>
    <tr><td class="k">Uraian singkat</td><td><textarea class="isi" name="uraian_pidana" rows="4">{{ f.get('uraian_pidana','') }}</textarea></td></tr>
  </table>
  <div class="bar"><button type="submit" class="utama">Buat perkara</button></div>
</form>
<script>
function saring(){var u=document.getElementById('unit').value,s=document.getElementById('pu'),pertama=-1;
  for(var i=0;i<s.options.length;i++){var o=s.options[i],c=(o.dataset.unit===u);o.hidden=!c;o.disabled=!c;if(c&&pertama<0)pertama=i;}
  if(s.selectedIndex<0||s.options[s.selectedIndex].disabled)s.selectedIndex=pertama;}
document.getElementById('unit').addEventListener('change',saring);saring();
function jenis(){var spm=(document.getElementById('jd').value==='SPM');
  document.getElementById('baris_lp').style.display=spm?'none':'';
  document.getElementById('lp').required=!spm;
  document.getElementById('tgl').required=spm;
  document.getElementById('pelapor').required=spm;
  document.getElementById('label_tgl').textContent=spm?'Tanggal surat pengaduan *':'Tanggal LP';
  document.getElementById('label_pelapor').textContent=spm?'Nama pelapor / pengadu *':'Nama pelapor';}
document.getElementById('jd').addEventListener('change',jenis);jenis();
</script></body></html>"""

HAL_DETAIL = """<!doctype html><html lang="id"><head><meta charset="utf-8"><title>PILUN - {{ label }}</title>""" + GAYA + """
</head><body>""" + KEPALA + """
<a href="{{ url_for('daftar') }}">&larr; Daftar perkara</a>
<h1>{{ label }} <span class="st">{{ kl.get('status','') }}</span></h1>
<div class="sub">{{ kl.get('unit','') }} &middot; penyidik utama: {{ kl.get('penyidik_utama','') }}
  &middot; anggota: {{ kl.get('anggota',[])|join(', ') }}<br><span class="path">{{ p }}</span></div>
{% if pesan %}<div class="pesan">{{ pesan }}</div>{% endif %}
{% if salah %}<div class="salah">{{ salah }}</div>{% endif %}
{% if kunci and not kunci_saya %}
<div class="info">&#128274; Sedang dikerjakan oleh <b>{{ kunci.oleh }}</b> ({{ kunci.komputer }}) untuk <i>{{ kunci.untuk }}</i> sejak {{ kunci.sejak }};
  kunci berakhir {{ kunci.sampai }} (sisa {{ kunci.sisa_menit }} menit).
  {% if boleh_kelola %}<form method="post" action="{{ url_for('paksa_buka') }}" class="inline" onsubmit="return confirm('Paksa buka kunci milik {{ kunci.oleh }}? Pastikan ia memang tidak sedang menyimpan.')">
    <input type="hidden" name="p" value="{{ p }}"><button type="submit">Paksa buka kunci</button></form>{% endif %}</div>
{% elif kunci_saya %}
<div class="info">&#128275; Anda mengunci perkara ini untuk <i>{{ kunci.untuk }}</i> sejak {{ kunci.sejak }} (berakhir {{ kunci.sampai }}).
  <form method="post" action="{{ url_for('lepas') }}" class="inline"><input type="hidden" name="p" value="{{ p }}"><button type="submit">Lepas kunci</button></form></div>
{% endif %}
{% if not boleh_kerja and not (kunci and not kunci_saya) %}<div class="info">Hanya melihat: {{ alasan_kerja }}.</div>{% endif %}

<div class="bar">
<form method="post" action="{{ url_for('buat') }}" class="inline">
  <input type="hidden" name="p" value="{{ p }}">
  <select name="dok" {{ nonaktif }}>{% for d in dokumen %}<option value="{{ d.id }}">{{ d.nama }} &middot; {{ d.tahap }}</option>{% endfor %}</select>
  <button type="submit" class="utama" {{ nonaktif }} title="{{ alasan_kerja }}">Buat dokumen</button>
</form>
{% if not nonaktif %}<a href="{{ url_for('edit', p=p) }}"><button type="button">&#9998; Edit data perkara</button></a>
{% else %}<button type="button" disabled title="{{ alasan_kerja }}">&#9998; Edit data perkara</button>{% endif %}
{% if boleh_kelola and not nonaktif %}<a href="{{ url_for('kelola', p=p) }}"><button type="button">&#9881; Kelola perkara</button></a>
{% else %}<button type="button" disabled title="{{ alasan_kelola or alasan_kerja }}">&#9881; Kelola perkara</button><span class="kecil">{{ alasan_kelola }}</span>{% endif %}
<span class="kecil">Dokumen lama tidak ditimpa; hasil baru diberi nomor versi.</span>
</div>

<h2>Dokumen yang sudah dibuat ({{ files|length }})</h2>
<table><tr><th>File</th><th>Diubah</th><th>Isi nomor</th><th>Baca ulang</th></tr>
{% for f in files %}<tr><td>{{ f[0] }}</td><td class="kecil">{{ f[1] }}</td>
  <td><form method="post" action="{{ url_for('isi_nomor') }}" class="inline">
    <input type="hidden" name="p" value="{{ p }}"><input type="hidden" name="docx" value="{{ f[0] }}">
    <select name="key" {{ nonaktif }}>{% for k in nomor_keys %}<option>{{ k }}</option>{% endfor %}</select>
    <input name="nilai" class="nomor" placeholder="nomor" required {{ nonaktif }}><button type="submit" {{ nonaktif }} title="{{ alasan_kerja }}">Isi</button></form></td>
  <td><form method="post" action="{{ url_for('baca_ulang') }}" class="inline">
    <input type="hidden" name="p" value="{{ p }}"><input type="hidden" name="docx" value="{{ f[0] }}">
    <select name="dok" {{ nonaktif }}><option value="">(deteksi otomatis)</option>{% for d in dokumen %}<option value="{{ d.id }}">{{ d.id }}</option>{% endfor %}</select>
    <label class="kecil"><input type="checkbox" name="timpa" value="1" {{ nonaktif }}> timpa</label><button type="submit" {{ nonaktif }} title="{{ alasan_kerja }}">Baca</button></form></td>
</tr>{% else %}<tr><td colspan="4">Belum ada dokumen.</td></tr>{% endfor %}</table>

<div class="grid">
<div>
  {% for judul, d in bagian %}
  <h2>{{ judul }}</h2>
  <table>{% for k, v in d.items() if v not in (None, '', [], {}) %}
    <tr><td class="k">{{ k }}</td><td class="multi">{{ v }}</td></tr>{% endfor %}</table>
  {% endfor %}
</div>
<div>
  <h2>Nomor surat</h2>
  <table>{% for k, v in nomor.items() if v not in (None, '') %}
    <tr><td class="k">{{ k }}</td><td>{{ v }}</td></tr>{% endfor %}</table>
  <h2>Riwayat ({{ kl.get('riwayat',[])|length }})</h2>
  <table><tr><th>Waktu</th><th>Oleh</th><th>Aksi</th></tr>
  {% for r in kl.get('riwayat',[])|reverse %}<tr><td class="kecil">{{ r.get('waktu','') }}</td><td>{{ r.get('oleh','') }}</td><td>{{ r.get('aksi','') }}</td></tr>
  {% else %}<tr><td colspan="3">Belum ada riwayat.</td></tr>{% endfor %}</table>
</div>
</div></body></html>"""

HAL_KELOLA = """<!doctype html><html lang="id"><head><meta charset="utf-8"><title>PILUN - Kelola {{ label }}</title>""" + GAYA + """
</head><body>""" + KEPALA + """
<form method="post" action="{{ url_for('lepas') }}" class="inline"><input type="hidden" name="p" value="{{ p }}"><button type="submit">&larr; Selesai, kembali ke perkara (lepas kunci)</button></form>
<h1>Kelola perkara &mdash; {{ label }} <span class="st">{{ kl.get('status','') }}</span></h1>
<div class="sub">{{ kl.get('unit','') }} &middot; penyidik utama: <b>{{ kl.get('penyidik_utama','') }}</b>
  &middot; anggota: {{ kl.get('anggota',[])|join(', ') }}<br>
  Perkara <b>terkunci untuk Anda</b> selama halaman ini terbuka (maks. {{ menit }} menit). Setiap tindakan dicatat atas nama <b>{{ saya.id }}</b>; file lama dicadangkan otomatis.</div>
{% if salah %}<div class="salah">{{ salah }}</div>{% endif %}
<div class="sempit">
<div class="kotak"><h2 style="margin-top:0">Ubah status</h2>
  <form method="post" class="inline"><input type="hidden" name="p" value="{{ p }}"><input type="hidden" name="aksi" value="status">
    <select name="status">{% for s in daftar_status %}<option {% if s == kl.get('status') %}selected{% endif %}>{{ s }}</option>{% endfor %}</select>
    <input name="ket" placeholder="Keterangan (opsional)">
    <button type="submit" class="utama">Ubah</button></form></div>
<div class="kotak"><h2 style="margin-top:0">Serah-terima penyidik utama</h2>
  <form method="post"><input type="hidden" name="p" value="{{ p }}"><input type="hidden" name="aksi" value="serah">
    <div class="inline" style="display:flex;gap:4px;flex-wrap:wrap">
    <select name="ke">{% for u, grup in penyidik_grup %}<optgroup label="{{ u }}">{% for x in grup %}<option value="{{ x.id }}">{{ x.id }}{% if x.id == kl.get('penyidik_utama') %} (sekarang){% endif %}</option>{% endfor %}</optgroup>{% endfor %}</select>
    <input name="ket" placeholder="Keterangan (opsional)">
    <button type="submit" class="utama">Serahkan</button></div>
    <div class="kecil" style="margin-top:8px">Jika penyidik baru dari <b>unit lain</b>:</div>
    <label class="radio"><input type="radio" name="pindah" value="ya" checked> Perkara <b>pindah</b> ke unit penyidik baru &mdash; dokumen lama tetap, dokumen berikutnya memakai unit baru</label>
    <label class="radio"><input type="radio" name="pindah" value="tidak"> Perkara <b>tetap</b> di {{ kl.get('unit','') }} &mdash; penyidik baru menjadi penyidik utama dan anggota</label>
  </form>
  <div class="kecil">Penyidik baru otomatis masuk anggota; penyidik lama tetap anggota.</div></div>
<div class="kotak"><h2 style="margin-top:0">Anggota</h2>
  <form method="post" class="inline"><input type="hidden" name="p" value="{{ p }}"><input type="hidden" name="aksi" value="tambah">
    <select name="id">{% for u, grup in penyidik_grup %}<optgroup label="{{ u }}">{% for x in grup if x.id not in kl.get('anggota',[]) %}<option value="{{ x.id }}">{{ x.id }}</option>{% endfor %}</optgroup>{% endfor %}</select>
    <button type="submit">+ Tambah</button></form>
  <form method="post" class="inline"><input type="hidden" name="p" value="{{ p }}"><input type="hidden" name="aksi" value="hapus">
    <select name="id">{% for a in kl.get('anggota',[]) %}<option>{{ a }}</option>{% endfor %}</select>
    <button type="submit">&minus; Hapus</button></form>
  <div class="kecil">Penyidik utama tidak bisa dihapus dari anggota.</div></div>
</div></body></html>"""

HAL_EDIT = """<!doctype html><html lang="id"><head><meta charset="utf-8"><title>PILUN - Edit {{ label }}</title>""" + GAYA + """
</head><body>""" + KEPALA + """
<form method="post" action="{{ url_for('lepas') }}" class="inline"><input type="hidden" name="p" value="{{ p }}"><button type="submit">&larr; Batal, kembali ke perkara (lepas kunci)</button></form>
<h1>Edit data &mdash; {{ label }}</h1>
<div class="sub">Perkara <b>terkunci untuk Anda</b> selama halaman ini terbuka (maks. {{ menit }} menit); kunci dilepas saat Simpan atau Batal.<br>
Hanya isian sederhana yang bisa diubah. Bagian <b>{{ terlindung|join(', ') }}</b> dan isian bertingkat tidak disentuh.
Sebelum disimpan, file lama dicadangkan otomatis.</div>
<form method="post" action="{{ url_for('simpan') }}">
<input type="hidden" name="sidik" value="{{ sidik }}">
  <input type="hidden" name="p" value="{{ p }}">
  <div class="bar"><button type="submit" class="utama">&#128190; Simpan</button></div>
  <div class="grid">
  {% for sec, d in bagian %}
  <div><h2>{{ sec }}</h2><table>
    {% for k, v in d.items() %}
    <tr><td class="k">{{ k }}</td><td>
      {% if v is string and '\n' in v %}
        <textarea class="isi" name="{{ sec }}__{{ k }}" rows="{{ v.count('\n') + 2 }}">{{ v }}</textarea>
      {% elif v is string or v is number or v is none %}
        <input class="isi" type="{{ 'date' if k == 'tanggal_panggilan_tsk' else 'text' }}" name="{{ sec }}__{{ k }}" value="{{ '' if v is none else v }}">
      {% else %}<span class="kecil">(bertingkat, tidak diedit di sini) {{ v }}</span>{% endif %}
    </td></tr>{% endfor %}
  </table></div>
  {% endfor %}
  </div>
  <div class="bar"><button type="submit" class="utama">&#128190; Simpan</button></div>
</form></body></html>"""

HAL_HASIL = """<!doctype html><html lang="id"><head><meta charset="utf-8"><title>PILUN - Hasil</title>""" + GAYA + """
</head><body>""" + KEPALA + """
<a href="{{ url_for('detail', p=p) }}">&larr; Kembali ke perkara</a>
<h1>{{ judul }}</h1>
<div class="sub">Perintah: <code>{{ cmd }}</code></div>
<p class="{{ 'ok' if rc == 0 else 'gagal' }}">{{ 'BERHASIL' if rc == 0 else 'GAGAL (kode %d)' % rc }}</p>
<pre>{{ keluaran }}</pre>
</body></html>"""

def _path_sah(p):
    con = sqlite3.connect(indeks.DB)
    ok = con.execute("SELECT 1 FROM perkara WHERE path=?", (p,)).fetchone()
    con.close()
    return bool(ok) and Path(p).exists()

def _docx_sah(p, rel):
    folder = Path(p).parent.resolve()
    f = (folder / rel).resolve()
    return f if f.is_file() and f.suffix.lower() == ".docx" and folder in f.parents else None

def _bagian_edit(P):
    # Langkah GJ: isian panggilan tersangka selalu tersedia di Edit Data (kosong sampai diisi)
    _d = P.get("panggilan_tsk")
    if _d is None:
        _d = P["panggilan_tsk"] = {}
    if isinstance(_d, dict):
        for _k in ("panggilan_tsk_ke", "tanggal_panggilan_tsk", "pukul_panggilan_tsk"):
            _d.setdefault(_k, "")
    return [(k, v) for k, v in P.items() if isinstance(v, dict) and k not in KUNCI_TERLINDUNG]

# ---------- Langkah F11 (20 Nov 2026): Edit hanya menampilkan isian umum + isian dokumen yang sudah dibuat ----------
EDIT_BAGIAN_UMUM = ("pelapor", "terlapor", "tim")
EDIT_ISIAN_UMUM = {"perkara": ("asal_lp", "pasal", "jenis_pidana", "uraian_pidana", "tempat_kejadian"), "tanggal": ("lp", "kejadian")}

def _bagian_edit_tampil(P, p):
    bagian = _bagian_edit(P)
    try:
        dibuat = {}
        for rel in _rel_docx(p):
            d = _dok_dari_file(rel)
            if d:
                dibuat[d["id"]] = d
        pakai = set()
        for d in dibuat.values():
            for sec, brs in _isian_dok(P, d):
                for b in brs:
                    pakai.add((sec, b["k"]))
    except Exception:
        return bagian   # kalau gagal menghitung, tampilkan semua seperti sebelumnya
    hasil = []
    for sec, isi in bagian:
        if sec in EDIT_BAGIAN_UMUM:
            hasil.append((sec, isi))
            continue
        umum = EDIT_ISIAN_UMUM.get(sec, ())
        saring = {k: v for k, v in isi.items() if k in umum or (sec, k) in pakai}
        if saring:
            hasil.append((sec, saring))
    return hasil

def _tulis_json(p, P):
    p = Path(p)
    tmp = p.with_suffix(".tmp")
    teks = json.dumps(P, ensure_ascii=False, indent=2)
    json.loads(teks)
    tmp.write_text(teks, encoding="utf-8")
    os.replace(tmp, p)

def _simpan_aman(p, P):
    import mesin   # satu jalur simpan JSON: lokal/tmp -> validasi -> .bak -> salin sekali -> maks 5 .bak
    return mesin.simpan(p, P)

def _sidik(p):
    import hashlib   # sidik isi perkara.json; dipakai edit() dan simpan() untuk deteksi perubahan
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def _catat(P, oleh, aksi):
    K = P.setdefault("kelola", {})
    K.setdefault("riwayat", []).append({"waktu": time.strftime("%Y-%m-%d %H:%M"), "oleh": oleh, "aksi": aksi})

def _path_di_indeks(file_baru):
    target = Path(file_baru).resolve()
    for r in indeks.daftar(None):
        if Path(r[5]).resolve() == target:
            return r[5]
    return None

# ---------- Langkah FD (17 Nov 2026): hasil perintah tampil sebagai pop-up di meja kerja ----------
_HASIL = {}

def _hasil_ke_meja(p, judul, rc, keluaran, perintah):
    """Simpan hasil sebentar di memori, lalu kembali ke meja kerja yang menampilkannya sebagai pop-up."""
    import secrets
    from urllib.parse import urlencode
    from flask import redirect
    if len(_HASIL) > 50:
        _HASIL.clear()
    token = secrets.token_hex(8)
    _HASIL[token] = {"judul": judul, "rc": rc, "keluaran": keluaran, "cmd": perintah}
    return redirect("/perkara?" + urlencode({"p": p, "hasil": token}), code=303)

def _ambil_hasil(token):
    return _HASIL.pop(token, None) if token else None

def _jalankan(p, judul, args):
    cmd = [sys.executable, str(AKAR / "mesin.py")] + args
    r = subprocess.run(cmd, cwd=AKAR, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    keluaran = (r.stdout or "") + (("\n[stderr]\n" + r.stderr) if r.stderr.strip() else "")
    perintah = " ".join(f'"{c}"' if " " in c else c for c in cmd)
    return _hasil_ke_meja(p, judul, r.returncode, keluaran.strip(), perintah)

# ---------- Langkah K136 (21 Nov 2026): hapus / arsip perkara ----------
def _boleh_hapus(s):
    """Hanya Kasat dan pengelola (pengembang) yang boleh menghapus perkara."""
    if not s["ok"]:
        return False, "pemakai tidak dikenal"
    if "pengelola" in s["peran"] or "kasat" in s["peran"]:
        return True, ""
    return False, "hanya Kasat dan pengelola (pengembang) yang boleh menghapus perkara"

def _folder_arsip():
    return Path(CFG["perkara_dir"]).parent / "perkara_arsip"

@app.route("/hapus", methods=["GET", "POST"])
def hapus():
    """Pindahkan folder perkara ke perkara_arsip/<tahun>/<nama>__<waktu>. Bukan penghapusan permanen."""
    p = request.values.get("p", "")
    if not _path_sah(p):
        abort(404)
    s = _saya()
    boleh, alasan = _boleh_hapus(s)
    if not boleh:
        return redirect(url_for("detail", p=p, salah=f"Ditolak: {alasan}. Tidak ada yang diubah."))
    P = json.load(open(p, encoding="utf-8"))
    K = P.get("kelola", {})
    folder = Path(p).parent
    label = indeks.label(P)
    if request.method == "GET":
        return render_template("hapus_panel.html", p=p, label=label, kl=K,
                               docx=len(list(folder.rglob("*.docx"))), tujuan=str(_folder_arsip()))
    k = _kunci_orang_lain(p, s)
    if k:
        return _tolak_kunci(p, k)
    if request.form.get("yakin", "") != "hapus":
        return redirect(url_for("detail", p=p, salah="Ditolak: centang pernyataan dulu. Tidak ada yang diubah."))
    import time as _w
    tahun = str(mesin_tahun(P))
    dasar = _folder_arsip() / tahun
    dasar.mkdir(parents=True, exist_ok=True)
    tujuan = dasar / (folder.name + "__" + _w.strftime("%Y%m%d_%H%M%S"))
    n = 2
    while tujuan.exists():
        tujuan = dasar / (folder.name + "__" + _w.strftime("%Y%m%d_%H%M%S") + f"_{n}")
        n += 1
    try:
        shutil.move(str(folder), str(tujuan))
    except Exception as e:
        return redirect(url_for("detail", p=p, salah=f"GAGAL memindahkan: {type(e).__name__}. Tidak ada yang diubah."))
    _lepas_kunci(p, s)
    indeks.bangun_indeks([CFG["perkara_dir"]])
    return redirect(url_for("daftar", pesan=f"Perkara {label} diarsipkan ke {tujuan}. Dapat dipulihkan dengan memindahkan foldernya kembali."))

def mesin_tahun(P):
    import mesin
    return mesin.tahun_perkara(P)

def _jalankan_terkunci(p, s, untuk, judul, args):
    """Tindakan sekali-klik: tolak jika dikunci orang lain; kunci sebentar selama proses, lalu lepas."""
    k = _kunci_orang_lain(p, s)
    if k:
        return _tolak_kunci(p, k)
    sudah_punya = _baca_kunci(p) is not None  # kunci milik sendiri (misal sedang Edit) jangan dilepas
    if not sudah_punya:
        _pasang_kunci(p, s, untuk)
    try:
        return _jalankan(p, judul, args)
    finally:
        if not sudah_punya:
            _lepas_kunci(p, s)

_PETA_HK = {"t": 0.0, "p": {}}

def _orang(i):
    # Langkah HK (18 Nov 2026): pangkat dan nama untuk ditampilkan; yang disimpan tetap ID
    import time as _w
    if _w.time() - _PETA_HK["t"] > 3:
        _PETA_HK["p"] = _peta_sebutan()
        _PETA_HK["t"] = _w.time()
    return _sebut(i, _PETA_HK["p"])

app.add_template_filter(_orang, "orang")
app.add_template_global(lambda: _pilihan_personel(), "pilihan_personel")

@app.route("/")
def daftar():
    personel = request.args.get("personel", "").strip()
    rows = _rows_daftar(personel or None)
    try:      # Langkah K191: saringan dari DASHBOARD KANIT (?kanit=1 dengan unit, pj, status, berjalan)
        rows = _pilun_kanit.saring_daftar(rows, request.args)
    except Exception:
        pass
    try:      # Langkah K196: ?arsip=0 hanya perkara aplikasi, ?arsip=1 hanya arsip data lama
        rows = _pilun_arsip.saring_daftar(rows, request.args)
    except Exception:
        pass
    try:      # Langkah K206: ?selesai=1 = Penyelesaian Perkara; ?selra=lp / lpm dari kartu SELRA
        import pilun_selra as _selra_k206
        rows = _selra_k206.saring_daftar(rows, request.args)
    except Exception:
        pass
    s_d = _saya()   # Langkah K98: tombol Tunjuk di daftar untuk perkara masuk
    for r in rows:
        K_d = {"status": r["status"], "unit": r["unit"], "penyidik_utama": r["pj"], "anggota": []}
        r["tunjuk"] = r["status"] == "masuk" and bool(
            _boleh_ambil(s_d, K_d)
            or (str(r["unit"]).strip() and _boleh_kelola(s_d, K_d)[0] and _boleh_kerja(s_d, K_d)[0]))
    b, a = _boleh_buat(_saya())
    return render_template("daftar.html", rows=rows, n=len(rows), personel=personel, sumber=CFG["perkara_dir"],
                                  boleh_buat=b, alasan_buat=a,
                                  pesan=request.args.get("pesan", ""), salah=request.args.get("salah", ""))

@app.route("/dashboard")
def dashboard():
    # Langkah K137 (21 Nov 2026): ringkasan perkara. Isinya hanya membaca indeks, tidak mengubah apa pun.
    semua_k196 = _rows_daftar(None)      # Langkah K196: arsip dihitung hanya bila tombolnya dinyalakan
    try:
        rows, arsip_k196 = _pilun_arsip.untuk_dashboard(semua_k196)
    except Exception:
        rows, arsip_k196 = semua_k196, {}
    per_status, per_unit = {}, {}
    for r in rows:
        per_status[r["status"]] = per_status.get(r["status"], 0) + 1
        u = r["unit"] or "(belum ada unit)"
        per_unit[u] = per_unit.get(u, 0) + 1
    belum = [r for r in rows if r["status"] == "masuk"]   # Langkah K185: status tampil sudah dihitung dari penunjukan
    lain = [r for r in rows if r not in belum and not str(r.get("path") or "").startswith("lama:")]   # K195: data lama tidak masuk daftar perlu perhatian
    lain.sort(key=lambda r: str(r.get("diubah") or ""))     # paling lama tidak diubah lebih dulu
    try:      # Langkah K206: kartu SELRA (jumlah yang sudah selesai)
        import pilun_selra as _selra_k206
        selra_k206 = _selra_k206.kartu(rows, {"arsip": "0"} if (arsip_k196 or {}).get("q") == "0" else None, "DASHBOARD")
    except Exception:
        selra_k206 = None
    return render_template("dashboard.html", selra=selra_k206, total=len(rows), per_status=per_status,
                           urut_status=STATUS, per_unit=sorted(per_unit.items(), key=lambda x: (-x[1], x[0])),
                           belum_tunjuk=len(belum), perlu=(belum + lain)[:12], rows=semua_k196, arsip=arsip_k196,   # K176: untuk panel cari di Dashboard
                           waktu=time.strftime("%d %B %Y %H:%M"),
                           pesan=request.args.get("pesan", ""), salah=request.args.get("salah", ""))

@app.route("/pidana.json")
def pidana_json():
    # Langkah K145: dipakai form "Perkara baru" untuk mengisi Pasal + Isi/Uraian Pasal otomatis.
    # Tidak mengubah apa pun; hanya membaca berkas rujukan.
    d = {}
    for x in _daftar_pidana():
        if x["pasal"]:
            d[x["pasal"]] = {"pidana": x["pidana"], "uraian": x["uraian"]}
    return {"daftar": _daftar_pidana(), "peta": d}


@app.route("/segarkan", methods=["POST"])
def segarkan():
    indeks.bangun_indeks([CFG["perkara_dir"]])
    return redirect(url_for("daftar"))

@app.route("/developer")
def developer():
    # Langkah K139 (21 Nov 2026): halaman developer, hanya pengelola. Menggabung diagnosa + aktivasi langganan.
    s = _saya()
    if "pengelola" not in s["peran"]:
        return redirect(url_for("daftar", salah="Ditolak: halaman developer hanya untuk pengelola (pengembang)."))
    import platform as _pf, socket as _sk
    folder = Path(CFG["perkara_dir"])
    db = Path(indeks.DB)
    try:
        konflik = sorted(p.name for p in folder.rglob("*") if re.search(r"salinan|conflict|bentrok", p.name, re.I))
    except Exception:
        konflik = []
    try:
        n_file = sum(1 for _ in folder.rglob("perkara.json"))
    except Exception:
        n_file = 0
    orang = {x.get("id"): x for x in _personel()}
    # baca berkas langganan aktif langsung dari folder Drive
    daftar_aktif = []
    try:
        import datetime as _d
        hari_ini = _d.date.today().isoformat()
        for f in sorted((langganan.folder() / "aktif").glob("*.json")):
            x = json.load(open(f, encoding="utf-8"))
            if isinstance(x, dict) and str(x.get("sampai", "")) >= hari_ini:
                daftar_aktif.append({"id": x.get("id", f.stem), "nama": _sebut(x.get("id", f.stem)),
                                     "sampai": str(x.get("sampai", ""))})
    except Exception:
        pass
    minta = []
    try:
        for m in langganan.permintaan():
            o = orang.get(m.get("id"))
            minta.append({"id": m.get("id"), "nama": _sebut(m.get("id")),
                          "email": _email(o) if o else "(tidak ada di personel)", "waktu": str(m.get("waktu", ""))})
    except Exception:
        pass
    info = {
        "python": "%s %s" % (_pf.python_implementation(), _pf.python_version()),
        "program": str(AKAR), "perkara_dir": str(folder),
        "port_hidup": _port_hidup(5000),
        "kunci_ada": (AKAR / "lokal" / "kunci_sesi.txt").exists(),
        "jumlah_indeks": len([_r for _r in _rows_daftar(None) if request.cookies.get("pilun_arsip") == "1" or not _r.get("arsip")]), "jumlah_arsip": len([_r for _r in _rows_daftar(None) if _r.get("arsip")]), "arsip_hitung": request.cookies.get("pilun_arsip") == "1", "jumlah_file": n_file,
        "ukuran_db": ("%.0f KB" % (db.stat().st_size / 1024)) if db.exists() else "belum ada",
        "konflik": konflik,
        "langganan_aktif": len(daftar_aktif), "langganan_minta": len(minta),
    }
    return render_template("developer.html", info=info, minta=minta, aktif=daftar_aktif,
                           orang=[{"id": x.get("id"), "nama": str(x.get("nama", "") or ""), "unit": x.get("unit", ""),
                                   "peran": ", ".join(_peran_tunjuk(x)) or "-",
                                   "email": _email(x), "aktif": _aktif(x),
                                   "punya_pin": bool(str(x.get("pin_hash") or "").strip()),
                                   "pangkat": str(x.get("pangkat", "") or ""), "jabatan": str(x.get("jabatan", "") or "")}
                                  for x in _personel()],
                           saya_id=s["id"], waktu=time.strftime("%d %B %Y %H:%M"),
                           pesan=request.args.get("pesan", ""), salah=request.args.get("salah", ""))

# K177: tiga rute personel lama (tambah, ubah, nonaktif) dibuang; penggantinya pilun_akun.py di /developer/akun/.

def _port_hidup(port):
    import socket as _s
    k = _s.socket(_s.AF_INET, _s.SOCK_STREAM)
    k.settimeout(0.6)
    try:
        k.connect(("127.0.0.1", port))
        return True
    except Exception:
        return False
    finally:
        k.close()

@app.route("/baru", methods=["GET", "POST"])
def baru():
    # Langkah CU (17 Nov 2026): form pindah ke pop-up di daftar; penyidik ditunjuk belakangan.
    s = _saya()
    boleh, alasan = _boleh_buat(s)
    if not boleh:
        return redirect(url_for("daftar", salah=f"Ditolak: {alasan}."))
    if request.method == "GET":
        return redirect(url_for("daftar", baru=1))
    f = {k: request.form.get(k, "").strip() for k in ("jenis_dasar", "lp", "tanggal_lp", "tanggal_kejadian", "jenis_pidana", "pasal",
                                                       "uraian_pidana", "pelapor_nama", "terlapor_nama", "pelapor_alamat", "tempat_kejadian", "pelapor_sapaan",
                                                       "jenis_pidana_lain", "pasal_lain")}
    # Langkah K145: pilihan "(lain, tulis sendiri)" digabung jadi nilai sebenarnya. Isian bebas tetap diizinkan.
    if f["jenis_pidana"] in ("__lain__", ""):
        f["jenis_pidana"] = f["jenis_pidana_lain"] if f["jenis_pidana"] == "__lain__" else ""
    if f["pasal"] in ("__lain__", ""):
        f["pasal"] = f["pasal_lain"] if f["pasal"] == "__lain__" else ""
    def tampil(f, salah):
        rows = _rows_daftar(None)
        return render_template("daftar.html", rows=rows, n=len(rows), personel="", sumber=CFG["perkara_dir"],
                               boleh_buat=True, alasan_buat="", pesan="", salah="",
                               f=f, buka_baru=True, salah_baru=salah)
    import mesin   # rumus folder & tanggal satu sumber dengan mesin.py
    f["tulis_sheet"] = "1" if request.form.get("tulis_sheet") == "1" else ""   # Langkah K266: pilihan toggle bertahan bila formulir ditolak
    f["jenis_dasar"] = (f["jenis_dasar"] or "LP").upper()
    spm = f["jenis_dasar"] == "SPM"
    if spm: f["lp"] = ""
    if f["jenis_dasar"] not in ("LP", "LPM", "SPM"):
        return tampil(f, "Jenis laporan harus LP, LPM, atau SPM.")
    if f["pelapor_sapaan"] not in ("", "Sdr.", "Sdri."):
        return tampil(f, "Sapaan Pelapor harus Sdr. atau Sdri.")
    if not spm and not f["lp"]:
        return tampil(f, "Nomor Urut Laporan wajib diisi untuk LP/LPM.")
    if spm and not (f["pelapor_nama"] and f["tanggal_lp"]):
        return tampil(f, "Untuk SPM, Pelapor dan Tanggal Surat Pengaduan wajib diisi.")
    if f["tanggal_lp"] and mesin.parse_tgl(f["tanggal_lp"]) is None:
        return tampil(f, "Tanggal Laporan tidak dikenali.")
    # 20 Nov 2026: waktu kejadian boleh teks bebas; isian bukan tanggal tidak lagi ditolak
    # Langkah K185: unit wajib sejak input. Pimpinan memilih dari daftar; Kanit/operator selalu unitnya sendiri.
    f["unit"] = request.form.get("unit", "").strip()
    if _pimpinan(s):
        unit = f["unit"]
        if not unit or unit not in _unit_semua(_personel_aktif()):
            return tampil(f, "Unit wajib dipilih dari daftar.")
    else:
        unit = s["unit"]
    if not _pimpinan(s) and not unit:
        return tampil(f, "Unit Anda belum diisi di daftar personel.")
    P = copy.deepcopy(KERANGKA)
    P["nomor"]["lp"] = f["lp"]
    P["tanggal"]["lp"] = f["tanggal_lp"]
    P["tanggal"]["kejadian"] = f["tanggal_kejadian"]
    P["pelapor"]["jenis_dasar"] = f["jenis_dasar"]
    P["pelapor"]["pengadu"] = f["pelapor_nama"] if spm else ""
    P["pelapor"]["pelapor_nama"] = f["pelapor_nama"]
    P["pelapor"]["pelapor_sapaan"] = f["pelapor_sapaan"]
    P["pelapor"]["pelapor_alamat"] = " ".join(f["pelapor_alamat"].split())
    P["terlapor"]["terlapor_nama"] = f["terlapor_nama"]
    P["perkara"]["jenis_pidana"] = f["jenis_pidana"]
    P["perkara"]["pasal"] = f["pasal"]
    P["perkara"]["uraian_pidana"] = f["uraian_pidana"].replace("\r\n", "\n").replace("\r", "\n")
    P["perkara"]["tempat_kejadian"] = f["tempat_kejadian"]
    P["kelola"].update({"unit": unit, "penyidik_utama": "", "anggota": [], "status": "masuk"})
    # Langkah K265 (25 Nov 2026): toggle "tulis ke spreadsheet" (operator ke atas, hanya LPM/SPM). Tanpa tanda ini perkara tidak ikut Sinkron.
    if (request.form.get("tulis_sheet") == "1" and f["jenis_dasar"] in ("LPM", "SPM")
            and {"operator", "kanit", "kbo", "kasat", "pengelola"} & set(s.get("peran") or [])):
        P["kelola"]["tulis_sheet"] = True
    _catat(P, s["id"], f"perkara masuk ({unit or 'unit belum ditentukan'}, penyidik belum ditunjuk)")
    induk = Path(CFG["perkara_dir"]) / str(mesin.tahun_perkara(P))
    nama = mesin.nama_folder(P)
    folder = induk / nama
    if folder.exists() and not spm:
        return tampil(f, f"Ditolak: folder {folder} sudah ada. Tidak ada yang ditimpa.")
    n = 2
    while folder.exists():   # pengaduan kembar: akhiran _2, _3
        folder = induk / f"{nama}_{n}"; n += 1
    folder.mkdir(parents=True, exist_ok=False)
    _tulis_json(folder / "perkara.json", P)
    indeks.bangun_indeks([CFG["perkara_dir"]])
    p = _path_di_indeks(folder / "perkara.json")
    pesan = f"Perkara baru dibuat: {folder}"
    if P["kelola"].get("tulis_sheet"):   # Langkah K266
        pesan += " Ditandai untuk spreadsheet: muncul di halaman Sinkron Spreadsheet (belum tertulis sampai pengelola menekan Tulis)."
    return redirect(url_for("detail", p=p, pesan=pesan) if p else url_for("daftar", pesan=pesan + " (buka dari daftar)"))

# ---------- Langkah EX (17 Nov 2026): meja kerja - nomor surat per file ----------
def _dok_dari_file(rel):
    """Kenali jenis dokumen dari nama file (nama dokumen + label/versi di belakangnya)."""
    stem = Path(str(rel).replace("\\", "/")).stem.lower()
    cocok = [d for d in DOKUMEN if stem == d["nama"].lower() or stem.startswith(d["nama"].lower() + " ")]
    return max(cocok, key=lambda d: len(d["nama"])) if cocok else None

_POLA_NOMOR = {}
_ALIAS_TGL = {"t": 0.0, "a": {}}

def _pola_nomor(d):
    """Langkah HM (18 Nov 2026): bentuk nomor lengkap dari template: {no_x: (awalan, akhiran bulan, ekor)}."""
    import mesin, zipfile, html as _h, re as _re
    f = mesin.TPL_DIR / str(d.get("template") or "")
    try:
        cap = f.stat().st_mtime
    except OSError:
        return {}
    c = _POLA_NOMOR.get(str(f))
    if c and c[0] == cap:
        return c[1]
    pola = {}
    try:
        with zipfile.ZipFile(f) as z:
            for n in z.namelist():
                if not _re.match(r"word/(document|header\d*|footer\d*)\.xml$", n):
                    continue
                for par in z.read(n).decode("utf-8", errors="replace").split("</w:p>"):
                    t = _h.unescape("".join(_re.findall(r"<w:t(?:\s[^>]*)?>([^<]*)</w:t>", par)))
                    for m in _re.finditer(r"([A-Za-z][A-Za-z.]*)\s*/\s*\{\{\s*(no_\w+)\s*\}\}\s*/\s*\{\{\s*bulan_(\w+)\s*\}\}\s*/\s*\{\{\s*tahun_\w+\s*\}\}((?:/[A-Za-z][A-Za-z.]*)*)", t):
                        k = m.group(2).lower()
                        if k not in pola or len(m.group(1)) > len(pola[k][0]):
                            pola[k] = (m.group(1), m.group(3).lower(), m.group(4).rstrip("."))
    except Exception:
        return {}
    _POLA_NOMOR[str(f)] = (cap, pola)
    return pola

def _frasa_nomor(P, d, k, nilai, tgl_agenda=None):
    """Langkah HM: nomor lengkap dan tanggal surat untuk panel nomor. Tanggal yang tidak tersimpan tidak ditebak."""
    try:
        import mesin, time as _w
        ph = next((a for a, b in (d.get("nomor") or {}).items() if b == k), "")
        pl = _pola_nomor(d).get(str(ph).lower())
        if not pl:
            return {"frasa": "", "tgl": ""}
        if d.get("berulang"):
            v = tgl_agenda
        else:
            if pl[1] == "surat":
                kt = str(d.get("tanggal_simpan") or "")
            else:
                if _w.time() - _ALIAS_TGL["t"] > 3:
                    try:
                        _ALIAS_TGL["a"] = mesin.cfg("turunan.json").get("alias") or {}
                    except Exception:
                        _ALIAS_TGL["a"] = {}
                    _ALIAS_TGL["t"] = _w.time()
                a = str(_ALIAS_TGL["a"].get("tanggal_" + pl[1], "tanggal_" + pl[1]))
                kt = a[8:] if a.startswith("tanggal_") else ""
            tg = P.get("tanggal")
            v = tg.get(kt) if kt and isinstance(tg, dict) else None
        t = None
        if v not in (None, ""):
            try:
                t = mesin.parse_tgl(v)
            except (Exception, SystemExit):
                t = None
        if not (hasattr(t, "year") and hasattr(t, "month") and hasattr(t, "day")):
            t = None
        bl, th = (mesin.ROMAWI[t.month - 1], str(t.year)) if t else ("...", "...")
        return {"frasa": "%s/%s/%s/%s%s" % (pl[0], nilai or "...", bl, th, pl[2]),
                "tgl": ("%02d %s %04d" % (t.day, BULAN_ID[t.month], t.year)) if t else ""}   # Langkah HO: 08 November 2026
    except Exception:
        return {"frasa": "", "tgl": ""}

def _baris_dokumen(P, files):
    """Tiap file -> jenis dokumen dan nomor miliknya (terisi/kosong)."""
    nomor = P.get("nomor") or {}
    agenda = P.get("berulang") or {}
    hasil = []
    for rel, diubah in files:
        d = _dok_dari_file(rel)
        kunci = []
        if d:
            nama_file = Path(str(rel).replace("\\", "/")).name
            for k in dict.fromkeys((d.get("nomor") or {}).values()):
                if d.get("berulang"):
                    daftar = agenda.get(d["id"]) if isinstance(agenda, dict) else None
                    e = next((x for x in (daftar or []) if isinstance(x, dict)
                              and Path(str(x.get("file", "")).replace("\\", "/")).name == nama_file), None)
                    v = (e or {}).get("nomor")
                else:
                    v = nomor.get(k) if isinstance(nomor, dict) else None
                kunci.append({"key": k, "nilai": "" if v is None else str(v).strip()})
                kunci[-1].update(_frasa_nomor(P, d, k, kunci[-1]["nilai"], (e or {}).get("tanggal") if d.get("berulang") else None))   # Langkah HM
        hasil.append({"file": rel, "diubah": diubah, "dok": d["id"] if d else "", "kunci": kunci,
                      "belum": any(not x["nilai"] for x in kunci)})
    return hasil

# ---------- Langkah FA (17 Nov 2026): kelompok tahap dan kronologi ----------
def _kelompok_dokumen(baris):
    """Kelompokkan baris dokumen per folder tahap (01 Lidik, 02 Sidik, ...)."""
    kel = {}
    for b in baris:
        bagian = str(b["file"]).replace("\\", "/").split("/")
        tahap = bagian[0] if len(bagian) > 1 else "Lainnya"
        kel.setdefault(tahap, []).append(dict(b, nama=bagian[-1]))
    nama = sorted(kel, key=lambda t: (t == "Lainnya", t))
    bertahap = [t for t in nama if t != "Lainnya"]
    terakhir = bertahap[-1] if bertahap else (nama[-1] if nama else None)
    return [{"tahap": t, "baris": kel[t], "belum": sum(1 for x in kel[t] if x["belum"]), "buka": t == terakhir} for t in nama]

_LABEL_TGL = {"kejadian": "Kejadian", "lp": "Laporan diterima", "sp_lidik": "SP Lidik", "undangan": "Undangan",
              "gelar": "Gelar perkara", "sp_sidik": "SP Sidik", "panggilan": "Panggilan", "sp_sita": "SP Sita",
              "ba_sita": "BA Penyitaan", "stp": "STP", "tap_tsk": "Penetapan tersangka", "sp_kap": "SP Kap",
              "kap": "Penangkapan", "sp_han": "SP Han", "mulai_tahan": "Mulai penahanan", "resume": "Resume"}

def _kronologi(P):
    """Garis waktu perkara dari tanggal yang sudah tercatat, urut dari yang paling awal."""
    tg = P.get("tanggal") or {}
    if not isinstance(tg, dict):
        return []
    try:
        import mesin
    except Exception:
        mesin = None
    hasil = []
    for i, (k, v) in enumerate(tg.items()):
        if v in (None, "", [], {}):
            continue
        d = None
        try:
            d = mesin.parse_tgl(v) if mesin else None
        except (Exception, SystemExit):
            d = None
        if not (hasattr(d, "year") and hasattr(d, "month") and hasattr(d, "day")):
            d = None
        try:
            teks = mesin.tgl_panjang(d) if d else str(v)
        except Exception:
            teks = str(v)
        hasil.append({"key": k, "label": _LABEL_TGL.get(k, str(k).replace("_", " ").title()), "teks": teks,
                      "urut": (0, d.year, d.month, d.day, i) if d else (1, 0, 0, 0, i)})
    # Langkah FX (18 Nov 2026): penunjukan dari riwayat; tiga tanggal utama selalu tampil
    import re as _re, datetime as _dt
    for x in hasil:
        x["utama"] = x["key"] in ("lp", "sp_lidik")
    _kl = P.get("kelola") if isinstance(P.get("kelola"), dict) else {}
    _rw = _kl.get("riwayat") or P.get("riwayat") or []
    _n = 0
    for j, r in enumerate(_rw if isinstance(_rw, list) else []):
        if not isinstance(r, dict):
            continue
        m = _re.match(r"tunjuk penanggung jawab berkas (.*?) -> ([^;]*)", str(r.get("aksi", "")))
        if not m or m.group(1).strip() == m.group(2).strip():
            continue
        w = _re.match(r"(\d{4})-(\d{2})-(\d{2})", str(r.get("waktu", "")))
        d = None
        if w:
            try:
                d = _dt.date(int(w.group(1)), int(w.group(2)), int(w.group(3)))
            except ValueError:
                d = None
        try:
            teks = mesin.tgl_panjang(d) if (d and mesin) else str(r.get("waktu", ""))
        except Exception:
            teks = str(r.get("waktu", ""))
        hasil.append({"key": "tunjuk", "utama": True, "teks": teks,
                      "label": "Penunjukan penyidik pembantu" if _n == 0 else "Penggantian penyidik pembantu",
                      "urut": (0, d.year, d.month, d.day, 1000 + j) if d else (1, 0, 0, 0, 1000 + j)})
        _n += 1
    _ada = {x["key"] for x in hasil}
    for i, (k, lb) in enumerate((("lp", "Laporan diterima"), ("sp_lidik", "SP Lidik"), ("tunjuk", "Penunjukan penyidik pembantu"))):
        if k not in _ada:
            hasil.append({"key": k, "label": lb, "teks": "belum tercatat", "utama": True, "kosong": True, "urut": (2, 0, 0, 0, i)})
    hasil.sort(key=lambda x: x["urut"])
    return hasil

# ---------- Langkah FP (18 Nov 2026): kunci tahap ----------
_TINGKAT_STATUS = {"masuk": 1, "lidik": 1, "henti_lidik": 1, "sidik": 2}

def _tingkat_dok(d):
    try:
        return int(str(d.get("tahap", "")).split()[0])
    except Exception:
        return 1

def _alasan_tahap(d, K):
    """Kosong kalau boleh dibuat; berisi alasan kalau tahapnya belum dicapai."""
    st = (K or {}).get("status", "")
    if _tingkat_dok(d) > _TINGKAT_STATUS.get(st, 99):
        return f"status perkara masih {st}"
    return ""

def _pemilik_nomor(key):
    """Langkah GE: dokumen yang menerbitkan nomor ini (mis. spdp -> sp_sidik)."""
    return next((d for d in DOKUMEN if key in (d.get("nomor") or {}).values()), None)

def _rel_docx(p):
    folder = Path(p).parent
    return [str(f.relative_to(folder)) for f in folder.rglob("*.docx") if not f.name.startswith("~$")]

def _syarat_kurang(d, P, rels, K):
    """Langkah GE: dokumen dasar yang belum ada (file belum ada DAN nomor belum tercatat), urut dari yang paling dasar."""
    nomor = P.get("nomor") if isinstance(P, dict) else None
    nomor = nomor if isinstance(nomor, dict) else {}
    ada = {x["id"] for x in (_dok_dari_file(r) for r in rels) if x}
    hasil, urut = {}, []
    def telusur(dok, jejak):
        kurang = False
        for k in dok.get("butuh") or []:
            if str(nomor.get(k) or "").strip():
                continue
            s = _pemilik_nomor(k)
            if s is not None and s["id"] in ada:
                continue
            kurang = True
            sid = s["id"] if s else "nomor:" + k
            if sid in hasil:
                if k not in hasil[sid]["kunci"]:
                    hasil[sid]["kunci"].append(k)
                continue
            if sid in jejak:
                continue
            e = {"id": s["id"] if s else "", "nama": s["nama"] if s else "Nomor " + k, "kunci": [k],
                 "terkunci": _alasan_tahap(s, K) if s else "", "siap": True}
            if s:
                e["siap"] = not telusur(s, jejak | {sid})
            hasil[sid] = e
            urut.append(sid)
        return kurang
    telusur(d, {d.get("id", "")})
    return [hasil[i] for i in urut]

def _dokumen_syarat(P, K, files):
    rels = [f[0] for f in files]
    return [dict(d, kurang=_syarat_kurang(d, P, rels, K)) for d in _dokumen_tahap(K)]

def _dokumen_tahap(K):
    return [dict(d, terkunci=_alasan_tahap(d, K)) for d in DOKUMEN]

@app.route("/perkara")
def detail():
    p = request.args.get("p", "")
    if not _path_sah(p):
        abort(404)
    P = json.load(open(p, encoding="utf-8"))
    folder = Path(p).parent
    files = sorted(((str(f.relative_to(folder)), time.strftime("%Y-%m-%d %H:%M", time.localtime(f.stat().st_mtime)))
                    for f in folder.rglob("*.docx") if not f.name.startswith("~$")), key=lambda x: x[0])
    bagian = [(j, P.get(k, {})) for j, k in (("Perkara", "perkara"), ("Pelapor", "pelapor"), ("Terlapor", "terlapor"),
                                              ("Tersangka", "tersangka"), ("Tim", "tim")) if isinstance(P.get(k), dict)]
    bagian = [(j, {k: (_sebut(v) if isinstance(v, str) else v) for k, v in d.items()} if j == "Tim" else d) for j, d in bagian]   # Langkah HK: Tim tampil dengan nama
    nomor = P.get("nomor", {})
    K = P.get("kelola", {})
    s = _saya()
    b_kelola, a_kelola = _boleh_kelola(s, K)
    b_kerja, a_kerja = _boleh_kerja(s, K)
    kunci = _baca_kunci(p)
    kunci_saya = bool(kunci and kunci.get("oleh") == s["id"])
    if kunci and not kunci_saya:
        b_kerja, a_kerja = False, f"sedang dikerjakan oleh {_sebut(kunci['oleh'])} ({kunci['komputer']})"
    import mesin
    kf = mesin.cek_konflik(folder)
    if kf:
        b_kerja, a_kerja = False, 'ADA FILE KONFLIK sinkronisasi Drive di folder ini: ' + ', '.join(kf) + '. Bereskan dulu sebelum mengubah.'
    # Langkah K123 (21 Nov 2026): tombol Tunjuk hanya tampil selama penyidik pembantu BELUM ditunjuk.
    # Sebelumnya syaratnya cuma status "masuk", sehingga tombol muncul lagi setelah status jadi lidik.
    # Bila pembantu sudah ada, yang berhak mengelola tetap bisa MENGGANTI lewat jalur /tunjuk yang sama (pj_lama -> baru).
    _sudah_tunjuk = bool(str((P.get("tim") or {}).get("pembantu1") or "").strip())
    _boleh_tunjuk_kini = (b_kelola and b_kerja) or (_boleh_ambil(s, K) and not kf and not (kunci and not kunci_saya))
    b_tunjuk = _boleh_tunjuk_kini and (not _sudah_tunjuk or (b_kelola and b_kerja))
    b_ganti = _sudah_tunjuk
    return render_template("detail.html", hasil=_ambil_hasil(request.args.get("hasil")), baris_dok=_baris_dokumen(P, files), kelompok=_kelompok_dokumen(_baris_dokumen(P, files)), kronologi=_kronologi(P), tj=_data_tunjuk(p, P, K, s), boleh_tunjuk=b_tunjuk, ganti_tunjuk=b_ganti, saya=s, p=p, no_lp=nomor.get("lp", "?"), label=indeks.label(P), kl=K, bagian=bagian,
                                  files=files, nomor=nomor, nomor_keys=sorted(nomor.keys()), dokumen=_dokumen_syarat(P, K, files),
                                  boleh_kelola=b_kelola, alasan_kelola=a_kelola,
                                  boleh_hapus=_boleh_hapus(s)[0],
                                  boleh_kerja=b_kerja, alasan_kerja=a_kerja, nonaktif="" if b_kerja else "disabled",
                                  kunci=kunci, kunci_saya=kunci_saya,
                                  pesan=request.args.get("pesan", ""), salah=request.args.get("salah", ""))

@app.route("/lepas", methods=["POST"])
def lepas():
    p = request.form.get("p", "")
    if not _path_sah(p):
        abort(404)
    s = _saya()
    ada = _baca_kunci(p)
    _lepas_kunci(p, s)
    pesan = "Kunci dilepas." if ada and ada.get("oleh") == s["id"] else ""
    return redirect(url_for("detail", p=p, pesan=pesan))

@app.route("/paksa-buka", methods=["POST"])
def paksa_buka():
    p = request.form.get("p", "")
    if not _path_sah(p):
        abort(404)
    import mesin
    kf = mesin.cek_konflik(Path(p).parent)
    if kf:
        daftar = ", ".join(map(str, kf))
        return redirect(url_for("detail", p=p, salah=f"Ditolak: ada file konflik di folder perkara ({daftar}). Kunci tidak diubah."))
    P = json.load(open(p, encoding="utf-8"))
    s = _saya()
    boleh, alasan = _boleh_kelola(s, P.get("kelola", {}))
    if not boleh:
        return redirect(url_for("detail", p=p, salah=f"Ditolak: {alasan}. Kunci tidak diubah."))
    k = _baca_kunci(p)
    if not k:
        _lepas_kunci(p)
        return redirect(url_for("detail", p=p, pesan="Tidak ada kunci aktif."))
    _lepas_kunci(p)
    _catat(P, s["id"], f"paksa buka kunci milik {k.get('oleh','?')} ({k.get('komputer','?')}, untuk {k.get('untuk','?')}, sejak {k.get('sejak','?')})")
    bak = _simpan_aman(p, P)
    indeks.bangun_indeks([CFG["perkara_dir"]])
    return redirect(url_for("detail", p=p, pesan=f"Kunci milik {k.get('oleh','?')} dibuka paksa dan dicatat di riwayat. Cadangan: {bak}"))

def _peran_tunjuk(x):
    r = x.get("peran") or []
    if isinstance(r, str):
        r = [r]
    return [str(v).strip().lower() for v in r]

def _calon_tunjuk(K, unit_ambil=""):
    # Langkah DJ (17 Nov 2026): calon penanggung jawab berkas = pembantu + Kanit dari unit perkara.
    # Langkah K135 (21 Nov 2026): Kanit TIDAK dimasukkan ke pilihan. Keputusan pengguna: Kanit selalu penyidik
    # utama dan selalu ada penyidik pembantunya, jadi pilihan "(Kanit, menangani sendiri)" tidak terpakai.
    # Kanit tetap dibaca di sini (lewat semua x) agar pemeriksaan "tepat satu Kanit" di fungsi tunjuk tetap jalan.
    unit = str(unit_ambil or K.get("unit", "") or "").strip().lower()
    hasil = []
    if not unit:
        return hasil
    for x in _personel_aktif():
        if str(x.get("unit", "") or "").strip().lower() != unit:
            continue
        peran = _peran_tunjuk(x)
        if "kanit" in peran or "pembantu" in peran:
            hasil.append({"id": str(x.get("id", "")), "nama": str(x.get("nama", "") or ""),
                          "pangkat": str(x.get("pangkat", "") or ""), "kanit": "kanit" in peran})
    return sorted(hasil, key=lambda c: (not c["kanit"], c["nama"], c["id"]))

def _pilihan_tunjuk(K, unit_ambil=""):
    """Isi daftar pilihan di form penunjukan: hanya pembantu (Kanit dikecualikan, lihat _calon_tunjuk)."""
    return [c for c in _calon_tunjuk(K, unit_ambil) if not c["kanit"]]

def _data_tunjuk(p, P, K, s=None):
    ambil = bool(s) and _boleh_ambil(s, K)
    unit_tj = str(s["unit"]) if ambil else str(K.get("unit", "") or "")
    calon = _calon_tunjuk(K, unit_tj if ambil else "")
    kanit = next((c for c in calon if c["kanit"]), None)
    tg = P.get("tanggal") if isinstance(P.get("tanggal"), dict) else {}
    ud = P.get("undangan") if isinstance(P.get("undangan"), dict) else {}
    return {"unit": unit_tj, "ambil": ambil, "calon": calon, "pilihan": [c for c in calon if not c["kanit"]],
            "sidik": _sidik(p), "pj": str(K.get("penyidik_utama", "") or ""),
            "kanit": (kanit["pangkat"] + " " + kanit["nama"]).strip() if kanit else "",
            "tgl_surat": str(tg.get("sp_lidik", "") or ""), "tgl_undangan": str(tg.get("undangan", "") or ""),
            "pukul": str(ud.get("pukul_undangan", "") or "")}

@app.route("/tunjuk", methods=["POST"])
def tunjuk():
    # Langkah DJ: tunjuk penyidik pembantu penanggung jawab berkas; mengisi kelola dan bagian Tim.
    p = request.form.get("p", "")
    if not _path_sah(p):
        abort(404)
    f = {k: request.form.get(k, "").strip() for k in ("ke", "tgl_surat", "tgl_undangan", "pukul", "ket")}
    def tolak(salah):
        return redirect(url_for("detail", p=p, tunjuk=1, salah_tunjuk=salah, t_ke=f["ke"], t_tgl=f["tgl_surat"],
                                t_und=f["tgl_undangan"], t_pukul=f["pukul"], t_ket=f["ket"]))
    import re, mesin
    kf = mesin.cek_konflik(Path(p).parent)
    if kf:
        return tolak("Ditolak: ada file konflik sinkronisasi Drive (" + ", ".join(kf) + "). Bereskan dulu; tidak ada yang diubah.")
    sidik_kini = _sidik(p)
    P = json.load(open(p, encoding="utf-8"))
    K = P.setdefault("kelola", {})
    K.setdefault("anggota", [])
    s = _saya()
    boleh, alasan = _boleh_kelola(s, K)
    ambil = _boleh_ambil(s, K)
    if not boleh and not ambil:
        return redirect(url_for("detail", p=p, salah=f"Ditolak: {alasan}. Tidak ada yang diubah."))
    k = _kunci_orang_lain(p, s)
    if k:
        return _tolak_kunci(p, k)
    if request.form.get("sidik", "") != sidik_kini:
        return tolak("Ditolak: data perkara berubah sejak halaman ini dibuka. Periksa isinya, lalu ulangi. Tidak ada yang diubah.")
    if not ambil and not str(K.get("unit", "") or "").strip():
        return tolak("Ditolak: perkara ini belum punya unit, jadi penyidiknya (Kanit) belum bisa ditentukan. Tidak ada yang diubah.")
    unit_tj = str(s["unit"]) if ambil else str(K.get("unit", "") or "")
    calon = _calon_tunjuk(K, unit_tj if ambil else "")
    org = next((c for c in calon if c["id"] == f["ke"]), None)
    if not org:
        return tolak("Pilih penyidik pembantu dari daftar unit perkara. Tidak ada yang diubah.")
    kanit = [c for c in calon if c["kanit"]]
    if len(kanit) != 1:
        return tolak(f"Ditolak: {unit_tj} harus punya tepat satu Kanit di daftar personel (sekarang {len(kanit)}). Tidak ada yang diubah.")
    for nama, v in (("Tanggal Surat", f["tgl_surat"]), ("Tanggal Undangan", f["tgl_undangan"])):
        if v and mesin.parse_tgl(v) is None:
            return tolak(f"{nama} tidak dikenali. Tidak ada yang diubah.")
    pukul = ""
    if f["pukul"]:
        m = re.fullmatch(r"(\d{1,2})[.:](\d{2})", f["pukul"])
        if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
            return tolak("Pukul Undangan harus seperti 10.00. Tidak ada yang diubah.")
        pukul = "%02d.%s" % (int(m.group(1)), m.group(2))
    kasat = [str(x.get("id", "")) for x in _personel_aktif() if "kasat" in _peran_tunjuk(x)]
    lama = copy.deepcopy(P)
    def bagian(nama):
        if not isinstance(P.get(nama), dict):
            P[nama] = {}
        return P[nama]
    T = bagian("tim")
    T["penyidik"] = kanit[0]["id"]
    if not org["kanit"]:
        T["pembantu1"] = org["id"]
    catatan = ""
    if len(kasat) == 1:
        T["kasat"] = kasat[0]
    else:
        catatan = f" Kasat tidak diisi otomatis (jumlah Kasat di daftar personel: {len(kasat)})."
    if f["tgl_surat"]:
        bagian("tanggal")["sp_lidik"] = f["tgl_surat"]
    if f["tgl_undangan"]:
        bagian("tanggal")["undangan"] = f["tgl_undangan"]
    if pukul:
        bagian("undangan")["pukul_undangan"] = pukul
    pj_lama = str(K.get("penyidik_utama", "") or "")
    if ambil:
        K["unit"] = unit_tj
    # Langkah K108: penyidik utama = Kanit unit (bukan pembantu yang ditunjuk). Pembantu masuk anggota,
    # dan Kanit ikut anggota karena penyidik utama tidak boleh dihapus dari anggota (lihat aksi "hapus").
    K["penyidik_utama"] = kanit[0]["id"]
    for _anggota_baru in (kanit[0]["id"], org["id"]):
        if _anggota_baru not in K["anggota"]:
            K["anggota"].append(_anggota_baru)
    teks = f"tunjuk penanggung jawab berkas {pj_lama or '(belum ada)'} -> {org['id']}; penyidik {kanit[0]['id']}"
    pesan = f"Penanggung jawab berkas: {org['pangkat']} {org['nama']}. Penyidik: {kanit[0]['pangkat']} {kanit[0]['nama']}."
    if ambil:
        teks = f"perkara diambil {unit_tj}; " + teks
        pesan = f"Perkara masuk ke {unit_tj}. " + pesan
    if K.get("status") == "masuk":
        K["status"] = "lidik"
        teks += "; status masuk -> lidik"
        pesan += " Status menjadi lidik."
    if P == lama:
        return tolak("Tidak ada yang berubah; file tidak disentuh.")
    _catat(P, s["id"], teks + (f" ({f['ket']})" if f["ket"] else ""))
    bak = _simpan_aman(p, P)
    indeks.bangun_indeks([CFG["perkara_dir"]])
    return redirect(url_for("detail", p=p, pesan=f"{pesan}{catatan} Cadangan: {bak}"))

@app.route("/kelola", methods=["GET", "POST"])
def kelola():
    p = request.values.get("p", "")
    if not _path_sah(p):
        abort(404)
    P = json.load(open(p, encoding="utf-8"))
    K = P.setdefault("kelola", {})
    K.setdefault("anggota", [])
    s = _saya()
    boleh, alasan = _boleh_kelola(s, K)
    if not boleh:
        return redirect(url_for("detail", p=p, salah=f"Ditolak: {alasan}. Tidak ada yang diubah."))
    k = _kunci_orang_lain(p, s)
    if k:
        return _tolak_kunci(p, k)
    oleh = s["id"]
    no_lp = P.get("nomor", {}).get("lp", "?")
    personel = _personel()
    penyidik = _penyidik(personel)
    tampil = lambda salah="": render_template_string(HAL_KELOLA, p=p, no_lp=no_lp, label=indeks.label(P), kl=K, daftar_status=STATUS, salah=salah,
                                                      penyidik_grup=_penyidik_grup(personel), menit=KUNCI_MENIT)
    _hal_kelola = tampil   # Langkah HC (18 Nov 2026): panel Kelola turun dari atas; halaman lama tetap jadi jalur cadangan
    def tampil(salah=""):
        if request.method == "POST" and request.form.get("panel"):
            _lepas_kunci(p, s)
            return redirect(url_for("detail", p=p, salah=salah))
        if request.method == "GET" and request.headers.get("X-Pilun"):
            return render_template("kelola_panel.html", p=p, label=indeks.label(P), kl=K, daftar_status=STATUS,
                                   k267_jenis=str((P.get("pelapor") or {}).get("jenis_dasar", "")).upper(),   # Langkah K267
                                   penyidik_grup=_penyidik_grup(personel), menit=KUNCI_MENIT)
        return _hal_kelola(salah)
    if request.method == "GET":
        _pasang_kunci(p, s, "kelola")
        return tampil()
    aksi = request.form.get("aksi", "")
    ket = request.form.get("ket", "").strip()
    ekor = f" ({ket})" if ket else ""
    if aksi == "status":
        baru = request.form.get("status", "")
        if baru not in STATUS:
            return tampil("Status tidak dikenal.")
        if baru == K.get("status"):
            return tampil("Status tidak berubah; file tidak disentuh.")
        # SELRA-DOK (v0.3.0-uji, keputusan 11): status selesai perkara dari aplikasi wajib
        # lewat dokumen SELRA. Toggle "buat dokumen SELRA juga" di panel mengarahkan ke formulirnya.
        if baru in _selra_dok.STATUS_SELESAI_SELRA and _selra_dok.wajib_dokumen(P) and not (P.get("selra") or {}).get("aktif"):
            if request.form.get("buat_selra") == "1":
                return redirect(url_for("selra_dok", p=p))
            return tampil("Status %s untuk perkara dari aplikasi wajib dibuatkan dokumen SELRA. Centang 'Buat dokumen SELRA juga' lalu tekan Ubah, atau pakai tombol Dokumen SELRA di halaman perkara." % baru)
        _catat(P, oleh, f"status {K.get('status','')} -> {baru}{ekor}")
        K["status"] = baru
        pesan = f"Status diubah menjadi {baru}."
    elif aksi == "serah":
        ke = request.form.get("ke", "").strip()
        org = next((x for x in penyidik if x["id"] == ke), None)
        if not org:
            return tampil("Penyidik baru harus ada di daftar personel dan punya unit.")
        if ke == K.get("penyidik_utama"):
            return tampil(f"{_sebut(ke)} sudah penyidik utama; file tidak disentuh.")
        unit_lama, unit_baru = K.get("unit", ""), org["unit"]
        teks = f"serah-terima penyidik utama {K.get('penyidik_utama','')} -> {ke}"
        pesan = f"Penyidik utama kini {_sebut(ke)}."
        if unit_baru != unit_lama:
            if request.form.get("pindah", "ya") == "ya":
                K["unit"] = unit_baru
                teks += f"; perkara pindah {unit_lama} -> {unit_baru}"
                pesan += f" Perkara pindah ke {unit_baru}. Periksa bagian Tim (Edit data perkara) agar dokumen berikutnya memakai data unit baru."
            else:
                teks += f"; perkara tetap di {unit_lama}"
                pesan += f" Perkara tetap di {unit_lama}."
        _catat(P, oleh, teks + ekor)
        K["penyidik_utama"] = ke
        if ke not in K["anggota"]:
            K["anggota"].append(ke)
    elif aksi == "tambah":
        i = request.form.get("id", "").strip()
        if not any(x["id"] == i for x in penyidik):
            return tampil("Anggota harus ada di daftar personel dan punya unit.")
        if i in K["anggota"]:
            return tampil(f"{_sebut(i)} sudah anggota; file tidak disentuh.")
        K["anggota"].append(i)
        _catat(P, oleh, f"tambah anggota {i}")
        pesan = f"Anggota {i} ditambahkan."
    elif aksi == "hapus":
        i = request.form.get("id", "").strip()
        if i not in K["anggota"]:
            return tampil(f"{_sebut(i)} bukan anggota.")
        if i == K.get("penyidik_utama"):
            return tampil("Penyidik utama tidak boleh dihapus dari anggota. Lakukan serah-terima dahulu.")
        K["anggota"].remove(i)
        _catat(P, oleh, f"hapus anggota {i}")
        pesan = f"Anggota {i} dihapus."
    elif aksi == "sheet":   # Langkah K267 (25 Nov 2026): toggle tulis ke spreadsheet dari panel Kelola
        if str((P.get("pelapor") or {}).get("jenis_dasar", "")).upper() not in ("LPM", "SPM"):
            return tampil("Hanya perkara LPM atau Surat Pengaduan yang bisa ditulis ke spreadsheet.")
        nyala = request.form.get("nyala") == "1"
        if nyala == (K.get("tulis_sheet") is True):
            return tampil("Tanda spreadsheet tidak berubah; file tidak disentuh.")
        if nyala:
            K["tulis_sheet"] = True
        else:
            K.pop("tulis_sheet", None)
        _catat(P, oleh, "tulis ke spreadsheet: " + ("dinyalakan" if nyala else "dimatikan") + ekor)
        pesan = ("Tulis ke spreadsheet dinyalakan: perkara muncul di halaman Sinkron Spreadsheet (belum tertulis sampai pengelola menekan Tulis)."
                 if nyala else "Tulis ke spreadsheet dimatikan: perkara tidak lagi ikut Sinkron; baris yang sudah tertulis dibiarkan.")
    else:
        abort(400)
    bak = _simpan_aman(p, P)
    indeks.bangun_indeks([CFG["perkara_dir"]])
    _lepas_kunci(p, s)
    return redirect(url_for("detail", p=p, pesan=f"{pesan} Cadangan: {bak}"))

@app.route("/edit")
def edit():
    p = request.args.get("p", "")
    P, tolak = _muat_kerja(p)
    if tolak:
        return tolak
    s = _saya()
    k = _kunci_orang_lain(p, s)
    if k:
        return _tolak_kunci(p, k)
    _pasang_kunci(p, s, "edit")
    if request.headers.get("X-Pilun") == "1":   # Langkah GR: isi panel samping di meja kerja
        return render_template("edit_panel.html", p=p, sidik=_sidik(p), label=indeks.label(P), bagian=_bagian_edit_tampil(P, p),
                               terlindung=sorted(KUNCI_TERLINDUNG), menit=KUNCI_MENIT)
    return render_template_string(HAL_EDIT, p=p, sidik=_sidik(p), no_lp=P.get("nomor", {}).get("lp", "?"), label=indeks.label(P), bagian=_bagian_edit_tampil(P, p),
                                  terlindung=sorted(KUNCI_TERLINDUNG), menit=KUNCI_MENIT)

@app.route("/simpan", methods=["POST"])
def simpan():
    p = request.form.get("p", "")
    P, tolak = _muat_kerja(p)
    if tolak:
        return tolak
    s = _saya()
    k = _kunci_orang_lain(p, s)
    if k:
        return _tolak_kunci(p, k)
    if request.form.get("sidik", "") != _sidik(p):
        _lepas_kunci(p, s)
        return redirect(url_for("detail", p=p, salah="Ditolak: perkara ini berubah sejak Edit dibuka (oleh orang lain, laptop lain, atau tab lain). Tidak ada yang disimpan. Buka Edit lagi lalu ulangi isian."))
    berubah = 0
    for sec, d in _bagian_edit(P):
        for k_, lama in d.items():
            nama = f"{sec}__{k_}"
            if nama not in request.form or not (lama is None or isinstance(lama, (str, int, float))):
                continue
            baru = "\n".join(b.rstrip() for b in request.form[nama].replace("\r\n", "\n").replace("\r", "\n").split("\n")).strip()
            if lama is None and baru == "":
                continue
            if isinstance(lama, int) and not isinstance(lama, bool) and baru.lstrip("-").isdigit():
                baru = int(baru)
            if baru != lama:
                d[k_] = baru
                berubah += 1
    if berubah:
        bak = _simpan_aman(p, P)
        indeks.bangun_indeks([CFG["perkara_dir"]])
        pesan = f"Tersimpan: {berubah} isian diubah. Cadangan: {bak}"
    else:
        pesan = "Tidak ada perubahan; file tidak disentuh."
    _lepas_kunci(p, s)
    return redirect(url_for("detail", p=p, pesan=pesan))

@app.route("/buat", methods=["POST"])
def buat():
    p, dok = request.form.get("p", ""), request.form.get("dok", "")
    P, tolak = _muat_kerja(p)
    if tolak:
        return tolak
    if dok not in ID_DOK:
        abort(400)
    # Langkah FP: tolak dokumen dari tahap yang belum dicapai
    _d = next((x for x in DOKUMEN if x.get("id") == dok), None)
    _a = _alasan_tahap(_d, P.get("kelola", {}) if isinstance(P, dict) else {}) if _d else ""
    if _a:
        from flask import redirect, url_for
        return redirect(url_for("detail", p=p, salah=f"Dokumen {_d.get('nama', dok)} belum bisa dibuat: {_a}."))
    # Langkah GE: tolak kalau dokumen dasar belum ada (file belum ada dan nomor belum tercatat)
    _k = _syarat_kurang(_d, P, _rel_docx(p), P.get("kelola", {}) if isinstance(P, dict) else {}) if _d else []
    if _k:
        from flask import redirect, url_for
        return redirect(url_for("detail", p=p, salah=f"Dokumen {_d.get('nama', dok)} belum bisa dibuat. Dokumen dasar yang harus ada dulu: {', '.join(x['nama'] for x in _k)}."))
    return _jalankan_terkunci(p, _saya(), "buat dokumen", f"Buat dokumen: {dok}", ["generate", p, "--dok", dok])

@app.route("/catat-nomor", methods=["POST"])
def catat_nomor():
    """Langkah GE: catat nomor surat dasar yang dibuat di luar PILUN."""
    p, key, nilai = request.form.get("p", ""), request.form.get("key", "").strip(), request.form.get("nilai", "").strip()
    P, tolak = _muat_kerja(p)
    if tolak:
        return tolak
    s = _pemilik_nomor(key)
    if not s or s.get("berulang") or not nilai or len(nilai) > 60 or nilai.startswith("-"):
        abort(400)
    return _jalankan_terkunci(p, _saya(), "catat nomor", f"Catat nomor {key} = {nilai}", ["sebar-nomor", p, key, nilai])

@app.route("/isi-nomor", methods=["POST"])
def isi_nomor():
    p, key, nilai = request.form.get("p", ""), request.form.get("key", "").strip(), request.form.get("nilai", "").strip()
    P, tolak = _muat_kerja(p)
    if tolak:
        return tolak
    f = _docx_sah(p, request.form.get("docx", ""))
    if not f or not key or not nilai:
        abort(400)
    return _jalankan_terkunci(p, _saya(), "isi nomor", f"Isi nomor {key} = {nilai}", ["isi-nomor", p, str(f), key, nilai])

@app.route("/baca-ulang", methods=["POST"])
def baca_ulang():
    p, dok = request.form.get("p", ""), request.form.get("dok", "")
    P, tolak = _muat_kerja(p)
    if tolak:
        return tolak
    f = _docx_sah(p, request.form.get("docx", ""))
    if not f or (dok and dok not in ID_DOK):
        abort(400)
    args = ["baca-ulang", p, str(f)] + (["--dok", dok] if dok else []) + (["--timpa"] if request.form.get("timpa") else [])
    return _jalankan_terkunci(p, _saya(), "baca ulang", "Baca ulang: " + f.name, args)

# ---------- Langkah GO (18 Nov 2026): buka dokumen di Word ----------
@app.route("/buka", methods=["POST"])
def buka():
    # Membuka satu file .docx milik perkara dengan program bawaan Windows. Tidak mengubah apa pun.
    from flask import jsonify
    if request.headers.get("X-Pilun") != "1":
        abort(403)
    p = request.form.get("p", "")
    if not _path_sah(p):
        abort(404)
    rel = request.form.get("docx", "")
    try:
        boleh_b, alasan_b = _boleh_kerja(_saya(), json.load(open(p, encoding="utf-8")).get("kelola") or {})
    except Exception:
        boleh_b, alasan_b = False, "data perkara tidak bisa dibaca"
    if not boleh_b:
        return jsonify(ok=False, pesan="Ditolak: %s." % alasan_b), 403
    try:
        folder = Path(p).parent.resolve()
        f = (folder / rel).resolve()
        sah = bool(rel) and folder in f.parents and f.suffix.lower() == ".docx" and not f.name.startswith("~$") and f.is_file()
    except Exception:
        sah = False
    if not sah:
        return jsonify(ok=False, pesan="File tidak ditemukan di folder perkara ini."), 404
    try:
        os.startfile(str(f))
    except Exception as e:
        return jsonify(ok=False, pesan="Windows tidak bisa membuka file ini: %s" % e), 500
    return jsonify(ok=True, nama=f.name)

# ---------- Langkah GU (18 Nov 2026): panel isian per dokumen ----------
TGL_PERISTIWA = ("undangan", "panggilan", "gelar", "resume", "kap", "ba_sita", "mulai_tahan", "kejadian")   # Langkah GX (18 Nov 2026)

def _tgl_sah(v):
    import mesin
    try:
        return mesin.parse_tgl(str(v)) is not None
    except (Exception, SystemExit):
        return False

LABEL_TIM = {"kasat": "Kasat", "penyidik": "penyidik", "pembantu1": "penyidik pembantu 1", "pembantu2": "penyidik pembantu 2",
             "saksi1": "saksi 1 (personel)", "saksi2": "saksi 2 (personel)"}   # Langkah HG (18 Nov 2026)

def _pilihan_personel():
    """Daftar personel untuk pilihan Tim di panel dokumen: [(unit, [(id, sebutan), ...]), ...]."""
    per = [x for x in _personel_aktif() if isinstance(x, dict) and str(x.get("id") or "").strip() and not _bukan_penyidik(x)]
    per.sort(key=lambda x: (str(x.get("unit") or "~"), str(x["id"])))
    hasil = []
    import itertools
    for u, g in itertools.groupby(per, key=lambda x: str(x.get("unit") or "~")):
        butir = []
        for x in g:
            sebut = " ".join(str(x.get(k) or "").strip() for k in ("pangkat", "nama")).strip()
            butir.append((str(x["id"]), (sebut + " (" + str(x["id"]) + ")") if sebut else str(x["id"])))
        hasil.append(("Lainnya" if u == "~" else u, butir))
    return hasil

def _isian_dok(P, d):
    """Isian perkara.json yang dipakai template dokumen d: [(bagian, [isian, ...]), ...]."""
    import mesin
    try:
        ph = {str(x).strip().lower() for x in mesin.placeholders(mesin.TPL_DIR / d["template"])}
    except Exception:
        ph = set()
    try:
        t = mesin.cfg("turunan.json")
    except Exception:
        t = {}
    bagian = _bagian_edit(P)
    tg = P.get("tanggal")   # Langkah GX: tanggal peristiwa boleh diisi dari panel; tanggal surat dan tanggal LP tetap terlindung
    if tg is None:
        tg = P["tanggal"] = {}
    if isinstance(tg, dict):
        bagian = bagian + [("tanggal", {k: tg.get(k, "") for k in TGL_PERISTIWA})]
    peta = {}
    for sec, isi in bagian:
        for k, v in isi.items():
            if v is None or isinstance(v, (str, int, float)):
                peta.setdefault(("tanggal_" + k) if sec == "tanggal" else k, (sec, k))
    alias = t.get("alias") or {}
    hitung = {h.get("hasil"): h for h in (t.get("hitung") or []) if isinstance(h, dict)}
    def asal(n, dalam=0):
        if not n or dalam > 5:
            return []
        if n in peta:
            return [n]
        if n.endswith("_huruf"):
            return asal(n[:-6], dalam + 1)
        for aw in ("hari_", "bulan_", "tahun_"):
            if n.startswith(aw):
                return asal("tanggal_" + n[len(aw):], dalam + 1)
        if n == "waktu_kejadian":   # 20 Nov 2026: waktu kejadian boleh teks bebas
            return asal("tanggal_kejadian", dalam + 1)
        if n in alias:
            return asal(str(alias[n]), dalam + 1)
        if n in hitung:
            h = hitung[n]
            out = asal(str(h.get("dari") or ""), dalam + 1)
            if isinstance(h.get("tambah_hari"), str):
                out = out + asal(h["tambah_hari"], dalam + 1)
            return out
        return []
    sendiri = "tanggal_" + str(d.get("tanggal_simpan") or "")
    otomatis = {"tanggal_" + str(x["tanggal_simpan"]) for x in DOKUMEN if x.get("tanggal_simpan")}
    pakai = set()
    for n in ph:
        if n.startswith("no_"):
            continue
        for a in asal(n):
            sec, k = peta[a]
            if a in otomatis and (a == sendiri or str(P[sec].get(k) or "").strip()):
                continue   # tanggal surat diisi PILUN sendiri; hanya ditanya kalau surat dasar belum bertanggal
            pakai.add((sec, k))
    tim = P.get("tim")   # Langkah HG: peran Tim yang dipakai template ikut tampil, dipilih dari daftar personel
    pilihan = []
    if isinstance(tim, dict):
        pilihan = _pilihan_personel()
        dikenal = {i for _, g in pilihan for i, _ in g}
        for n in ph:
            n2 = str(alias.get(n, n))
            for k in tim:
                if n2 == k or n2.startswith(k + "_"):
                    # Langkah HR: peran hasil penunjukan hanya tampil kalau kosong atau orangnya tidak terdaftar
                    if k not in ("kasat", "penyidik", "pembantu1", "pembantu2") or str(tim.get(k) or "").strip() not in dikenal:
                        pakai.add(("tim", k))
    hasil = []
    for sec, isi in bagian:
        brs = []
        for k, v in isi.items():
            if (sec, k) not in pakai:
                continue
            teks = "" if v is None else str(v)
            tgl = (sec == "tanggal" or k.startswith("tanggal_")) and (sec, k) != ("tanggal", "kejadian") and (not teks.strip() or re.fullmatch(r"\d{4}-\d{2}-\d{2}", teks.strip()))
            brs.append({"k": k, "nama": f"{sec}__{k}", "label": "waktu kejadian" if (sec, k) == ("tanggal", "kejadian") else (("tanggal " if sec == "tanggal" else "") + k).replace("_", " "),
                        "v": teks.strip() if tgl else teks, "tipe": "date" if tgl else "text",
                        "banyak": len(teks.splitlines()) > 1, "kosong": not teks.strip()})
            if sec == "tim":
                brs[-1].update(tipe="pilih", banyak=False, label=LABEL_TIM.get(k, k), pilihan=pilihan,
                               asing=bool(teks.strip()) and teks not in {i for _, g in pilihan for i, _ in g})
        if brs:
            hasil.append((sec, brs))
    return hasil

@app.route("/isian")
def isian():
    if request.headers.get("X-Pilun") != "1":
        abort(403)
    p, dok = request.args.get("p", ""), request.args.get("dok", "")
    P, tolak = _muat_kerja(p)
    if tolak:
        return tolak
    d = next((x for x in DOKUMEN if x.get("id") == dok), None)
    if not d:
        abort(400)
    K = P.get("kelola", {}) if isinstance(P, dict) else {}
    a = _alasan_tahap(d, K)
    if a:
        return redirect(url_for("detail", p=p, salah=f"Dokumen {d.get('nama', dok)} belum bisa dibuat: {a}."))
    kr = _syarat_kurang(d, P, _rel_docx(p), K)
    if kr:
        return redirect(url_for("detail", p=p, salah=f"Dokumen {d.get('nama', dok)} belum bisa dibuat. Dokumen dasar yang harus ada dulu: {', '.join(x['nama'] for x in kr)}."))
    s = _saya()
    k = _kunci_orang_lain(p, s)
    if k:
        return _tolak_kunci(p, k)
    _pasang_kunci(p, s, "isi data dokumen")
    return render_template("isian_panel.html", p=p, sidik=_sidik(p), label=indeks.label(P), dok=dok, nama=d.get("nama", dok),
                           bagian=_isian_dok(P, d), menit=KUNCI_MENIT)

@app.route("/isian-buat", methods=["POST"])
def isian_buat():
    p, dok = request.form.get("p", ""), request.form.get("dok", "")
    P, tolak = _muat_kerja(p)
    if tolak:
        return tolak
    d = next((x for x in DOKUMEN if x.get("id") == dok), None)
    if not d:
        abort(400)
    s = _saya()
    k = _kunci_orang_lain(p, s)
    if k:
        return _tolak_kunci(p, k)
    if request.form.get("sidik", "") != _sidik(p):
        _lepas_kunci(p, s)
        return redirect(url_for("detail", p=p, salah="Ditolak: perkara ini berubah sejak panel dibuka (oleh orang lain, laptop lain, atau tab lain). Tidak ada yang disimpan dan dokumen tidak dibuat. Ulangi dari + Buat Dokumen."))
    berubah = 0
    for sec, isi in _isian_dok(P, d):
        for x in isi:
            if x["nama"] not in request.form:
                continue
            lama = P[sec].get(x["k"])
            baru = "\n".join(b.rstrip() for b in request.form[x["nama"]].replace("\r\n", "\n").replace("\r", "\n").split("\n")).strip()
            if lama is None and baru == "":
                continue
            if isinstance(lama, int) and not isinstance(lama, bool) and baru.lstrip("-").isdigit():
                baru = int(baru)
            if sec == "tanggal" and x["k"] != "kejadian" and baru != lama and baru and not _tgl_sah(baru):
                _lepas_kunci(p, s)
                return redirect(url_for("detail", p=p, salah=f"Ditolak: {x['label']} tidak dikenali sebagai tanggal. Tidak ada yang disimpan dan dokumen tidak dibuat."))
            if sec == "tim" and baru and baru != str(lama or "").strip() and baru not in {i for _, g in _pilihan_personel() for i, _ in g}:
                _lepas_kunci(p, s)
                return redirect(url_for("detail", p=p, salah=f"Ditolak: {x['label']} bukan personel yang terdaftar. Tidak ada yang disimpan dan dokumen tidak dibuat."))
            if baru != lama:
                P[sec][x["k"]] = baru
                berubah += 1
    if berubah:
        _simpan_aman(p, P)
        indeks.bangun_indeks([CFG["perkara_dir"]])
    _lepas_kunci(p, s)
    return buat()   # pemeriksaan tahap dan dokumen dasar tetap dijalankan oleh buat()

# ---------- Cek versi otomatis (v0.3.0-uji, cek_versi.py) ----------
# Sekali cek per proses, dipicu permintaan pertama, berjalan di latar.
# Hasil tampil sebagai banner .info di kerangka.html; gagal cek = diam (aplikasi tetap jalan).
import threading as _threading_versi
import cek_versi as _cek_versi
_VERSI_INFO = {"mulai": False, "hasil": None}

def _picu_cek_versi():
    if _VERSI_INFO["mulai"]:
        return
    _VERSI_INFO["mulai"] = True
    def _kerja_versi():
        try:
            _VERSI_INFO["hasil"] = _cek_versi.periksa()
        except Exception:
            _VERSI_INFO["hasil"] = None
    _threading_versi.Thread(target=_kerja_versi, daemon=True).start()

app.before_request(_picu_cek_versi)

def _info_versi_tampil():
    h = _VERSI_INFO.get("hasil") or {}
    if h.get("ada_baru") and session.get("versi_diabaikan") != h.get("versi_baru"):
        return h
    return None

@app.route("/versi/tutup")
def versi_tutup():
    h = _VERSI_INFO.get("hasil") or {}
    if h.get("versi_baru"):
        session["versi_diabaikan"] = h["versi_baru"]
    return redirect(request.referrer or url_for("daftar"))


# ---------- Update langsung dari dalam aplikasi (v0.5.0-uji, pembaruan.py) ----------
# Tombol Perbarui di banner memulai unduhan Setup dari aset rilis resmi di
# latar; sesudah SHA256 cocok, pembantu terpisah dijalankan dan aplikasi
# menutup dirinya — pembantu menunggu port bebas, menjalankan Setup, lalu
# membuka lagi pintasan PILUN 300. Kedua rute wajib sesi masuk (bukan
# BEBAS_LOGIN); peran apa pun boleh memperbarui.
import pembaruan as _pembaruan_mod

def _keluar_pembaruan():
    def _m():
        time.sleep(2)
        os._exit(0)
    _threading_versi.Thread(target=_m, daemon=True).start()

_PEMBARUAN = _pembaruan_mod.Pembaruan(keluar=_keluar_pembaruan)

@app.route("/versi/perbarui", methods=["POST"])
def versi_perbarui():
    _PEMBARUAN.mulai()
    return jsonify(_PEMBARUAN.potret())

@app.route("/versi/status")
def versi_status():
    return jsonify(_PEMBARUAN.potret())

# ---------- Dokumen SELRA (v0.3.0-uji, pilun_selra_dok.py) ----------
import pilun_selra_dok as _selra_dok

@app.route("/selra")
def selra_dok():
    p = request.args.get("p", "")
    if not _path_sah(p):
        abort(404)
    P = json.load(open(p, encoding="utf-8"))
    K = P.get("kelola", {}) or {}
    s = _saya()
    b_kerja, a_kerja = _boleh_kerja(s, K)
    kunci = _baca_kunci(p)
    if kunci and kunci.get("oleh") != s["id"]:
        b_kerja, a_kerja = False, f"sedang dikerjakan oleh {_sebut(kunci['oleh'])} ({kunci['komputer']})"
    tahap = _selra_dok.tahap_dari(P)
    id_sp, id_tap = _selra_dok.pasangan(tahap)
    kunci_nomor = {"lidik": ("sp_henti_lidik", "tap_henti_lidik"), "sidik": ("sp_henti_sidik", "tap_henti_sidik")}[tahap]
    nomor, tanggal = P.get("nomor", {}) or {}, P.get("tanggal", {}) or {}
    return render_template("selra_dok.html", p=p, label=indeks.label(P), kl=K, tahap=tahap,
                           nama_sp=_selra_dok.NAMA_DOK[id_sp], nama_tap=_selra_dok.NAMA_DOK[id_tap],
                           seri_sp=_selra_dok.nomor_sp(tahap, "…", "…", "…"),
                           seri_tap=_selra_dok.nomor_tap(tahap, "…", "…", "…"),
                           no_sp_lama=nomor.get(kunci_nomor[0], ""), no_tap_lama=nomor.get(kunci_nomor[1], ""),
                           tgl_lama=tanggal.get(kunci_nomor[0], ""), hari_ini=_dt.date.today().isoformat(),
                           alasan=_selra_dok.ALASAN, frasa_naik=_selra_dok.FRASA_NAIK,
                           selra=P.get("selra") or {}, boleh_kerja=b_kerja, alasan_kerja=a_kerja,
                           jenis_dasar=str((P.get("pelapor") or {}).get("jenis_dasar", "")).upper(),
                           pesan=request.args.get("pesan", ""), salah=request.args.get("salah", ""))

@app.route("/selra/buat", methods=["POST"])
def selra_buat():
    p = request.form.get("p", "")
    P, tolak = _muat_kerja(p)
    if tolak:
        return tolak
    s = _saya()
    k = _kunci_orang_lain(p, s)
    if k:
        return _tolak_kunci(p, k)
    try:
        kode = int(request.form.get("alasan", ""))
        _selra_dok.alasan(kode)
    except (ValueError, _selra_dok.Tolak):
        abort(400)
    isian = {"no_sp": request.form.get("no_sp", "").strip(), "no_tap": request.form.get("no_tap", "").strip(),
             "tanggal": request.form.get("tanggal", "").strip() or _dt.date.today().isoformat(),
             "alasan_manual": request.form.get("alasan_manual", "").strip(),
             "konteks_gelar": request.form.get("konteks_gelar", "").strip()}
    import mesin
    try:
        hasil = _selra_dok.buat_dokumen(P, Path(p).parent, kode, isian, mesin.TPL_DIR, _personel())
    except _selra_dok.Tolak as e:
        return redirect(url_for("selra_dok", p=p, salah="Dokumen SELRA tidak dibuat: %s." % e))
    rec = _selra_dok.terapkan(P, kode, s["id"], time.strftime("%Y-%m-%d %H:%M"))
    if kode == 10:
        rec["kesimpulan"] = hasil.get("kesimpulan") or ""
    K = P.setdefault("kelola", {})
    # Keputusan 8: tulis balik spreadsheet bertoggle (default aktif). Perkara LPM/SPM masuk
    # antrean Sinkron Spreadsheet (pilun_sinkron menulis KET + warna; penjaga SALINAN UJI utuh).
    tb = ""
    if request.form.get("tulis_balik") == "1" and str((P.get("pelapor") or {}).get("jenis_dasar", "")).upper() in ("LPM", "SPM"):
        if K.get("tulis_sheet") is not True:
            K["tulis_sheet"] = True
            tb = " Tulis balik ke spreadsheet dinyalakan (antrean Sinkron Spreadsheet)."
    _catat(P, s["id"], "dokumen SELRA: %s -> status %s" % (_selra_dok.alasan(kode)["teks"], rec["status_sesudah"]))
    bak = _simpan_aman(p, P)
    indeks.bangun_indeks([CFG["perkara_dir"]])
    nama_berkas = ", ".join(Path(b).name for b in hasil["berkas"]) or "tanpa berkas Word (Naik LP)"
    return redirect(url_for("detail", p=p, pesan="Dokumen SELRA dibuat: %s. Status kini %s.%s Cadangan: %s" % (nama_berkas, rec["status_sesudah"], tb, bak)))

@app.route("/selra/batal", methods=["POST"])
def selra_batal():
    p = request.form.get("p", "")
    P, tolak = _muat_kerja(p)
    if tolak:
        return tolak
    s = _saya()
    k = _kunci_orang_lain(p, s)
    if k:
        return _tolak_kunci(p, k)
    try:
        rec = _selra_dok.batalkan(P, s["id"], time.strftime("%Y-%m-%d %H:%M"))
    except _selra_dok.Tolak as e:
        return redirect(url_for("selra_dok", p=p, salah=str(e)))
    _catat(P, s["id"], "dokumen SELRA dibatalkan -> status kembali %s" % rec.get("status_sebelum", ""))
    bak = _simpan_aman(p, P)
    indeks.bangun_indeks([CFG["perkara_dir"]])
    return redirect(url_for("detail", p=p, pesan="Dokumen SELRA dibatalkan; status kembali %s. Berkas dokumen yang sudah terbuat tetap tersimpan di folder perkara. Cadangan: %s" % (rec.get("status_sebelum", ""), bak)))

# Langkah K188 (22 Nov 2026): fitur BUAT DOKUMEN BEBAS (pilun_bebas.py). Hapus blok ini untuk mematikannya.
try:
    import pilun_bebas as _pilun_bebas
    _pilun_bebas.init_app(app, lambda _n: globals()[_n])
    app.config["PILUN_BEBAS"] = True   # penanda untuk menu di kerangka.html
except Exception as _pilun_bebas_err:
    print("PILUN_BEBAS gagal dimuat:", _pilun_bebas_err)

# Langkah K191 (22 Nov 2026): DASHBOARD KANIT (pilun_kanit.py). Hapus blok ini untuk mematikannya.
try:
    import pilun_kanit as _pilun_kanit
    _pilun_kanit.init_app(app, lambda _n: globals()[_n])
    app.config["PILUN_KANIT"] = True
except Exception as _pilun_kanit_err:
    print("PILUN_KANIT gagal dimuat:", _pilun_kanit_err)

# Langkah K195 (22 Nov 2026): data lama dari spreadsheet unit (pilun_lama.py). Hapus blok ini untuk mematikannya.
try:
    import pilun_lama as _pilun_lama
    _pilun_lama.init_app(app, lambda _n: globals()[_n])
    app.config["PILUN_LAMA"] = True
except Exception as _pilun_lama_err:
    print("PILUN_LAMA gagal dimuat:", _pilun_lama_err)

# Langkah K196 (22 Nov 2026): tombol hitung arsip dan panel arsip (pilun_arsip.py). Hapus blok ini untuk mematikannya.
try:
    import pilun_arsip as _pilun_arsip
    _pilun_arsip.init_app(app, lambda _n: globals()[_n])
    app.config["PILUN_ARSIP"] = True
except Exception as _pilun_arsip_err:
    print("PILUN_ARSIP gagal dimuat:", _pilun_arsip_err)

# Langkah K197 (22 Nov 2026): halaman Data Lama untuk pengelola (pilun_lama_kelola.py). Hapus blok ini untuk mematikannya.
try:
    import pilun_lama_kelola as _pilun_lama_kelola
    _pilun_lama_kelola.init_app(app, lambda _n: globals()[_n])
    app.config["PILUN_LAMA_KELOLA"] = True
    try:  # K261: tombol Ambil dari spreadsheet di Data Lama
        import pilun_lama_ambil as _pilun_lama_ambil
        _pilun_lama_ambil.init_app(app)
    except Exception as _e_k261:
        print("K261 tidak aktif:", _e_k261)
except Exception as _pilun_lama_kelola_err:
    print("PILUN_LAMA_KELOLA gagal dimuat:", _pilun_lama_kelola_err)

# Langkah K200 (23 Nov 2026): tombol penyelesaian arsip yang menulis ke Google Sheets (pilun_lama_tulis.py). Hapus blok ini untuk mematikannya.
try:
    import pilun_lama_tulis as _pilun_lama_tulis
    _pilun_lama_tulis.init_app(app, lambda _n: globals()[_n])
    app.config["PILUN_LAMA_TULIS"] = True
except Exception as _pilun_lama_tulis_err:
    print("PILUN_LAMA_TULIS gagal dimuat:", _pilun_lama_tulis_err)

# Langkah K235 (24 Nov 2026): halaman Sinkron Spreadsheet untuk pengelola (pilun_sinkron.py). Hapus blok ini untuk mematikannya.
try:
    import pilun_sinkron as _pilun_sinkron
    _pilun_sinkron.init_app(app, lambda _n: globals()[_n])
    app.config["PILUN_SINKRON"] = True
except Exception as _pilun_sinkron_err:
    print("PILUN_SINKRON gagal dimuat:", _pilun_sinkron_err)

if __name__ == "__main__":
    s = _saya()
    print("PILUN UI -> buka http://127.0.0.1:5000  (tekan Ctrl+C untuk berhenti)")
    print("Pemakai: ditentukan lewat login Google di peramban, berlaku", LOGIN_HARI, "hari")
    print(f"Komputer: {KOMPUTER} | kunci perkara berlaku {KUNCI_MENIT} menit")
    indeks.bangun_indeks([CFG["perkara_dir"]])   # perkara yang ditambah laptop lain langsung terlihat
    print("Indeks:", sum(1 for _ in Path(CFG["perkara_dir"]).rglob("perkara.json")), "perkara dari", CFG["perkara_dir"])
    app.run(host="127.0.0.1", port=5000, debug=False)
