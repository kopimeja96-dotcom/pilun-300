# pilun_tp.py - K161: kelola rujukan tindak pidana di /developer/tindak-pidana/ (hanya pengelola).
# Berkas ini alat developer. Bila tidak disertakan (misalnya di installer), ui.py tetap jalan tanpa menu ini.
import json
import os
import shutil
import time
from urllib.parse import urlencode, urlsplit

from flask import Blueprint, redirect, render_template_string, request

DASAR = "/developer/tindak-pidana"
bp = Blueprint("pilun_tp", __name__, url_prefix=DASAR)
ROOT = os.path.dirname(os.path.abspath(__file__))
BACKUP_DIR = os.path.join(ROOT, "backup_pilun_ext")
MAKS = {"pidana": 300, "pasal": 600, "uraian": 8000}
NAMA = {"pidana": "Tindak Pidana", "pasal": "Pasal", "uraian": "Uraian Pasal"}
TERLARANG = ("__lain__",)
_fn = {"saya": None, "path": None}

HAL = """{% extends "kerangka.html" %}
{% block judul %}PILUN &mdash; Tindak Pidana{% endblock %}
{% block isi %}
{# Langkah K171: satu dropdown + satu form. Ubah/hapus harus memilih barisnya dulu. #}
{# Langkah K232: gaya Biru Dinas dan Emas ada di static/pilun.css (.k232-*); konfirmasi hapus memakai dialog. #}
<div class="k232">
<div class="kepala-hal">
  <div>
    <div class="k232-atas">Developer</div>
    <h1 class="k211-judul">Tindak <em>Pidana</em></h1>
    <div class="sub">Hanya untuk pengelola (pengembang) &middot; Berkas: {{ path }} &middot; {{ daftar|length }} baris</div>
  </div>
</div>
{% if pesan %}<div class="pesan">{{ pesan }}</div>{% endif %}
{% if salah %}<div class="salah">{{ salah }}</div>{% endif %}
<div class="k232-catatan">Daftar ini mengisi pilihan Tindak Pidana, Pasal, dan Uraian Pasal di form perkara baru. Perubahan langsung berlaku tanpa menyalakan ulang aplikasi. Perkara yang sudah dibuat tidak ikut berubah.</div>
<div class="k232-dua">
{# Langkah K176: kotak cari tindak pidana (nama, pasal, isi uraian). #}
<div class="k232-kartu">
<h2>Cari</h2>
<label>Nama, nomor pasal, atau isi uraian
<input type="search" id="tp_cari" placeholder="Ketik untuk mencari, lalu klik hasilnya" autocomplete="off"></label>
<div id="tp_cari_hasil" class="k232-hasil" hidden></div>
<div id="tp_cari_petunjuk" class="k232-kosong">Hasil pencarian tampil di sini.</div>
</div>
<form method="post" class="k232-kartu" id="tp_form" action="{{ dasar }}/tambah" autocomplete="off">
<h2 id="tp_judul">Tambah baru</h2>
<label>Pilih: tambah baru, atau baris yang ingin diubah/dihapus <i>(ketik untuk mencari)</i>
<select id="tp_pilih">
<option value="">+ Tambah baru</option>
{% for x in daftar %}<option value="{{ loop.index0 }}">{{ loop.index }}. {{ x.pidana }} &mdash; {{ x.pasal|truncate(80, True) }}</option>
{% endfor %}</select></label>
<input type="hidden" name="i" id="tp_i">
<input type="hidden" name="asal_pidana" id="tp_asal_pidana">
<input type="hidden" name="asal_pasal" id="tp_asal_pasal">
<label>Tindak Pidana<input type="text" name="pidana" id="tp_pidana" required maxlength="{{ maks.pidana }}" autocomplete="off"></label>
<label>Pasal<textarea name="pasal" id="tp_pasal" rows="2" required maxlength="{{ maks.pasal }}"></textarea></label>
<label>Uraian Pasal<textarea name="uraian" id="tp_uraian" rows="6" maxlength="{{ maks.uraian }}"></textarea></label>
<div class="k232-bar">
<button type="submit" class="k232-utama" id="tp_utama">Tambah</button>
<button type="submit" class="k232-bahaya" id="tp_hapus" formaction="{{ dasar }}/hapus" formnovalidate hidden disabled>Hapus</button>
</div>
</form>
</div>
</div>
<dialog id="k232_hapus" aria-labelledby="k232_jdl">
<div class="k232-dlg-badan">
<h2 id="k232_jdl">Hapus baris ini?</h2>
<p><b id="k232_nama"></b></p>
<p>Baris ini akan dihapus dari daftar rujukan. Perkara yang sudah dibuat tidak ikut berubah.</p>
</div>
<div class="k232-dlg-kaki">
<button type="button" id="k232_batal">Batal</button>
<button type="button" id="k232_ya">Ya, hapus</button>
</div>
</dialog>
<script>
(function(){
  var D={{ daftar|tojson }}, DASAR="{{ dasar }}";
  function el(i){return document.getElementById(i);}
  var pilih=el("tp_pilih"), form=el("tp_form");
  function atur(){
    var i=(pilih.value==="")?-1:parseInt(pilih.value,10);
    var x=(i>=0&&i<D.length)?D[i]:null;
    el("tp_i").value=x?i:"";
    el("tp_asal_pidana").value=x?x.pidana:"";
    el("tp_asal_pasal").value=x?x.pasal:"";
    el("tp_pidana").value=x?x.pidana:"";
    el("tp_pasal").value=x?x.pasal:"";
    el("tp_uraian").value=x?x.uraian:"";
    form.action=DASAR+(x?"/ubah":"/tambah");
    el("tp_utama").textContent=x?"Simpan perubahan":"Tambah";
    el("tp_hapus").hidden=!x;
    el("tp_hapus").disabled=!x;
    el("tp_judul").textContent=x?("Ubah atau hapus baris "+(i+1)):"Tambah baru";
  }
  pilih.addEventListener("change",atur);
  var cari=el("tp_cari"), hasil=el("tp_cari_hasil"), petunjuk=el("tp_cari_petunjuk");
  function cariTp(){
    var k=cari.value.toLowerCase().split(" ").filter(Boolean), n=0;
    hasil.textContent="";
    petunjuk.hidden=k.length>0;
    if(!k.length){hasil.hidden=true;return;}
    D.forEach(function(x,i){
      var t=((x.pidana||"")+" "+(x.pasal||"")+" "+(x.uraian||"")).toLowerCase();
      if(!k.every(function(w){return t.indexOf(w)>=0;}))return;
      var b=document.createElement("button"), j=document.createElement("b"), p=document.createElement("span");
      b.type="button";
      j.textContent=(i+1)+". "+(x.pidana||"");
      p.textContent=String(x.pasal||"").slice(0,90);
      b.appendChild(j);b.appendChild(p);
      b.addEventListener("click",function(){
        pilih.value=String(i);
        pilih.dispatchEvent(new Event("change",{bubbles:true}));
        if(form.scrollIntoView)form.scrollIntoView({behavior:"smooth",block:"start"});
      });
      hasil.appendChild(b); n++;
    });
    if(!n){var s=document.createElement("div");s.className="k232-kosong";s.textContent="Tidak ada yang cocok.";hasil.appendChild(s);}
    hasil.hidden=false;
  }
  cari.addEventListener("input",cariTp);
  var tbHapus=el("tp_hapus"), dlg=el("k232_hapus");
  var bisa=!!(dlg&&dlg.showModal&&form.requestSubmit);
  tbHapus.addEventListener("click",function(e){
    if(!bisa){if(!window.confirm("Hapus baris ini dari daftar?"))e.preventDefault();return;}
    e.preventDefault();
    el("k232_nama").textContent=el("tp_asal_pidana").value+" - "+el("tp_asal_pasal").value;
    dlg.showModal();
  });
  if(bisa){
    el("k232_batal").addEventListener("click",function(){dlg.close();});
    el("k232_ya").addEventListener("click",function(){dlg.close();form.requestSubmit(tbHapus);});
    dlg.addEventListener("click",function(e){if(e.target===dlg)dlg.close();});
  }
  atur();
})();
</script>
{% endblock %}"""


def _rapat(v):
    return " ".join(str(v or "").split())


def _path():
    return str(_fn["path"]())


def _baca():
    p = _path()
    try:
        with open(p, "r", encoding="utf-8-sig") as f:
            d = json.load(f)
    except FileNotFoundError:
        return {}, []
    if not isinstance(d, dict) or not isinstance(d.get("daftar", []), list):
        raise ValueError("bentuk berkas tidak dikenal")
    return d, [x for x in d.get("daftar", []) if isinstance(x, dict)]


def _tulis(d, daftar):
    p = _path()
    d = dict(d)
    d["daftar"] = daftar
    bak = ""
    if os.path.isfile(p):
        os.makedirs(BACKUP_DIR, exist_ok=True)
        bak = os.path.join(BACKUP_DIR, "tindak_pidana.json.bak_" + time.strftime("%Y%m%d_%H%M%S"))
        shutil.copy2(p, bak)
    else:
        os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp_tp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    os.replace(tmp, p)
    return bak


def _balik(pesan="", salah=""):
    q = {"pesan": pesan} if pesan else {"salah": salah}
    return redirect(DASAR + "/?" + urlencode(q))


def _isian():
    isi = {
        "pidana": _rapat(request.form.get("pidana")),
        "pasal": _rapat(request.form.get("pasal")),
        "uraian": str(request.form.get("uraian") or "").replace("\r\n", "\n").replace("\r", "\n").strip(),
    }
    salah = []
    for k in ("pidana", "pasal"):
        if not isi[k]:
            salah.append(NAMA[k] + " wajib diisi")
        if isi[k] in TERLARANG:
            salah.append(NAMA[k] + " tidak boleh berisi teks itu")
    for k in MAKS:
        if len(isi[k]) > MAKS[k]:
            salah.append("%s terlalu panjang (maksimal %d huruf)" % (NAMA[k], MAKS[k]))
    return isi, salah


def _kembar(daftar, isi, kecuali=None):
    for i, x in enumerate(daftar):
        if i == kecuali:
            continue
        if _rapat(x.get("pidana")).casefold() == isi["pidana"].casefold() \
                and _rapat(x.get("pasal")).casefold() == isi["pasal"].casefold():
            return True
    return False


def _baris(daftar):
    try:
        i = int(request.form.get("i", ""))
    except ValueError:
        return None
    if not 0 <= i < len(daftar):
        return None
    x = daftar[i]
    if _rapat(x.get("pidana")) != _rapat(request.form.get("asal_pidana")) \
            or _rapat(x.get("pasal")) != _rapat(request.form.get("asal_pasal")):
        return None
    return i


@bp.before_request
def _jaga():
    saya = _fn["saya"]
    try:
        s = saya() if saya else {}
    except Exception:
        s = {}
    if not s.get("ok") or "pengelola" not in (s.get("peran") or []):
        return "Ditolak: halaman ini hanya untuk pengelola (pengembang).", 403
    if request.method != "GET":
        asal = request.headers.get("Origin") or request.headers.get("Referer") or ""
        if not asal or urlsplit(asal).netloc != request.host:
            return "Ditolak: permintaan tidak berasal dari halaman PILUN.", 403
    return None


@bp.route("/")
def halaman():
    salah = request.args.get("salah", "")
    try:
        _d, daftar = _baca()
    except Exception as e:
        daftar = []
        salah = "Berkas rujukan tidak bisa dibaca (%s). Tidak ada yang diubah; perbaiki berkasnya dulu." % type(e).__name__
    tampil = [{k: str(x.get(k) or "") for k in ("pidana", "pasal", "uraian")} for x in daftar]
    return render_template_string(HAL, daftar=tampil, path=_path(), dasar=DASAR, maks=MAKS,
                                  pesan=request.args.get("pesan", ""), salah=salah)


@bp.route("/tambah", methods=["POST"])
def tambah():
    isi, salah = _isian()
    if salah:
        return _balik(salah="Ditolak: " + "; ".join(salah) + ".")
    try:
        d, daftar = _baca()
    except Exception as e:
        return _balik(salah="Berkas rujukan tidak bisa dibaca (%s). Tidak ada yang diubah." % type(e).__name__)
    if _kembar(daftar, isi):
        return _balik(salah="Ditolak: tindak pidana dengan pasal yang sama sudah ada.")
    daftar.append(isi)
    try:
        _tulis(d, daftar)
    except Exception as e:
        return _balik(salah="GAGAL menyimpan (%s). Tidak ada yang diubah." % type(e).__name__)
    return _balik(pesan="Ditambahkan: %s." % isi["pidana"])


@bp.route("/ubah", methods=["POST"])
def ubah():
    isi, salah = _isian()
    if salah:
        return _balik(salah="Ditolak: " + "; ".join(salah) + ".")
    try:
        d, daftar = _baca()
    except Exception as e:
        return _balik(salah="Berkas rujukan tidak bisa dibaca (%s). Tidak ada yang diubah." % type(e).__name__)
    i = _baris(daftar)
    if i is None:
        return _balik(salah="Ditolak: daftar sudah berubah sejak halaman dibuka. Halaman sudah dimuat ulang, silakan ulangi.")
    if _kembar(daftar, isi, kecuali=i):
        return _balik(salah="Ditolak: tindak pidana dengan pasal yang sama sudah ada di baris lain.")
    daftar[i].update(isi)
    try:
        _tulis(d, daftar)
    except Exception as e:
        return _balik(salah="GAGAL menyimpan (%s). Tidak ada yang diubah." % type(e).__name__)
    return _balik(pesan="Disimpan: %s." % isi["pidana"])


@bp.route("/hapus", methods=["POST"])
def hapus():
    try:
        d, daftar = _baca()
    except Exception as e:
        return _balik(salah="Berkas rujukan tidak bisa dibaca (%s). Tidak ada yang diubah." % type(e).__name__)
    i = _baris(daftar)
    if i is None:
        return _balik(salah="Ditolak: daftar sudah berubah sejak halaman dibuka. Halaman sudah dimuat ulang, silakan ulangi.")
    nama = _rapat(daftar[i].get("pidana"))
    del daftar[i]
    try:
        _tulis(d, daftar)
    except Exception as e:
        return _balik(salah="GAGAL menyimpan (%s). Tidak ada yang diubah." % type(e).__name__)
    return _balik(pesan="Dihapus: %s. Cadangan ada di folder backup_pilun_ext." % nama)


def init_app(app, saya, path):
    _fn["saya"] = saya
    _fn["path"] = path
    if bp.name in app.blueprints:
        return
    app.register_blueprint(bp)
    try:
        csrf = app.extensions.get("csrf")
        if csrf is not None and hasattr(csrf, "exempt"):
            csrf.exempt(bp)
    except Exception:
        pass
