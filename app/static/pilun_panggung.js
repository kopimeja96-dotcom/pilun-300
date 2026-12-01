/* K229 - panggung arsip: laporan arsip (data lama) terbuka sebagai panggung dari atas, tanpa meninggalkan halaman.
   Isi diambil dari halaman arsip yang sudah ada (/perkara). Bila isinya tidak dikenali, halaman itu dibuka seperti biasa. */
(function(){
  if (!window.fetch || !window.DOMParser || !window.URL || !window.URLSearchParams || !window.HTMLDialogElement) return;
  var KUNCI = "k229_pesan", d = null, el = {}, asal = null, sibuk = false, menutup = false, mengirim = false, dibuka = 0;
  var tenang = !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion:reduce)").matches);

  function buat(tag, kelas, teks){
    var x = document.createElement(tag);
    if (kelas) x.className = kelas;
    if (teks != null) x.textContent = teks;
    return x;
  }
  function tombol(kelas, teks){
    var b = buat("button", kelas, teks);
    b.type = "button";
    return b;
  }

  /* pesan hasil, ditampilkan sesudah halaman dimuat ulang */
  function kabar(teks){
    var k = buat("div", "k229-kabar" + (teks.indexOf("Berhasil") === 0 ? "" : " k229-buruk"));
    k.setAttribute("role", "status");
    k.appendChild(buat("span", "", teks));
    var b = tombol("", "Tutup");
    b.addEventListener("click", function(){ if (k.parentNode) k.parentNode.removeChild(k); });
    k.appendChild(b);
    document.body.appendChild(k);
  }
  try {
    var tersimpan = sessionStorage.getItem(KUNCI);
    if (tersimpan) { sessionStorage.removeItem(KUNCI); kabar(tersimpan); }
  } catch (x) {}

  function alamat(h){
    if (!h) return null;
    try {
      var u = new URL(h, location.href);
      if (u.origin !== location.origin || u.pathname !== "/perkara") return null;
      return u;
    } catch (x) { return null; }
  }
  function lama(u){ return (u.searchParams.get("p") || "").indexOf("lama") === 0; }
  function dariTaut(a){
    var u = a ? alamat(a.getAttribute("href")) : null;
    if (!u) return "";
    var tr = a.closest("tr.baris");
    var ya = lama(u) || a.getAttribute("data-a") === "1" || (tr && tr.classList.contains("arsip"));
    return ya ? u.pathname + u.search : "";
  }
  function dariBaris(tr){
    var u = tr ? alamat(tr.getAttribute("data-href")) : null;
    if (!u) return "";
    return (lama(u) || tr.classList.contains("arsip")) ? u.pathname + u.search : "";
  }

  function akhir(){
    menutup = false;
    d.classList.remove("k229-keluar");
    if (d.open) d.close();
    if (asal && document.contains(asal)) { try { asal.focus(); } catch (x) {} }
  }
  function tutup(){
    if (!d || !d.open || menutup || mengirim) return;
    if (tenang) { akhir(); return; }
    menutup = true;
    d.classList.add("k229-keluar");
    setTimeout(akhir, 240);
  }
  function siap(){
    if (d) return;
    d = buat("dialog");
    d.id = "k229_panggung";
    d.setAttribute("aria-labelledby", "k229_judul");
    var kepala = buat("div", "k229-kepala"), jd = buat("div", "k229-jd");
    jd.appendChild(buat("div", "k229-atas", "Arsip data lama"));
    el.judul = buat("h2");
    el.judul.id = "k229_judul";
    el.sub = buat("p", "k229-sub");
    jd.appendChild(el.judul);
    jd.appendChild(el.sub);
    var x = tombol("k229-x", "\u00d7");
    x.setAttribute("aria-label", "Tutup");
    kepala.appendChild(jd);
    kepala.appendChild(x);
    el.isi = buat("div", "k229-isi");
    var kaki = buat("div", "k229-kaki");
    kaki.appendChild(buat("span", "", "Esc atau klik di luar untuk menutup"));
    el.tutup = tombol("k229-utama", "Tutup");
    kaki.appendChild(el.tutup);
    d.appendChild(kepala);
    d.appendChild(el.isi);
    d.appendChild(kaki);
    document.body.appendChild(d);
    x.addEventListener("click", tutup);
    el.tutup.addEventListener("click", tutup);
    d.addEventListener("cancel", function(e){ e.preventDefault(); tutup(); });
    d.addEventListener("click", function(e){ if (e.target === d && Date.now() - dibuka > 400) tutup(); });
  }

  function salinCat(p){
    var c = buat("p", "k229-cat");
    Array.prototype.forEach.call(p.childNodes, function(n){
      if (n.nodeType === 1 && n.tagName === "B") c.appendChild(buat("b", "", n.textContent));
      else c.appendChild(document.createTextNode(n.textContent));
    });
    return c;
  }

  /* kotak "Tandai selesai": alamat kirim dan isinya sama dengan formulir halaman arsip */
  function tandai(f){
    var idEl = f.querySelector('input[name="id"]'), id = idEl ? idEl.value : "", pilihan = [];
    Array.prototype.forEach.call(f.querySelectorAll('button[name="kode"]'), function(b){
      var k = b.getAttribute("value") || "", n = b.textContent.trim();
      if (/^[a-z]{1,12}$/.test(k) && n) pilihan.push([k, n]);
    });
    if (!/^[0-9a-f]{12}$/.test(id) || !pilihan.length) return;
    var kotak = buat("div", "k229-tandai"), ket = buat("div"), brs = buat("div", "k229-baris");
    kotak.appendChild(ket);
    kotak.appendChild(brs);
    function awal(){
      ket.className = "";
      ket.textContent = "";
      ket.appendChild(buat("b", "", "Tandai selesai"));
      ket.appendChild(document.createTextNode(" (ikut ditulis ke spreadsheet unit):"));
      brs.textContent = "";
      pilihan.forEach(function(kn){
        var b = tombol("", kn[1]);
        b.addEventListener("click", function(){ tanya(kn); });
        brs.appendChild(b);
      });
    }
    function usai(teks, buruk){
      mengirim = false;
      ket.className = buruk ? "k229-galat" : "";
      ket.textContent = teks;
      brs.textContent = "";
      var m = tombol("k229-utama", "Muat ulang halaman");
      m.addEventListener("click", function(){ location.reload(); });
      brs.appendChild(m);
    }
    function kirim(kn, tdk, ya){
      if (mengirim) return;
      mengirim = true;
      tdk.disabled = true;
      ya.disabled = true;
      ya.textContent = "Mengirim...";
      var isi = new URLSearchParams();
      isi.set("id", id);
      isi.set("kode", kn[0]);
      fetch("/lama/selesai", {method: "POST", body: isi, credentials: "same-origin"})
        .then(function(r){
          var pesan = "";
          try {
            var u = new URL(r.url);
            if (r.redirected && u.pathname === "/perkara") pesan = u.searchParams.get("pesan") || "";
          } catch (x) {}
          if (!pesan) {
            usai("PILUN tidak memberi jawaban yang dikenali (kode " + r.status + "). Muat ulang halaman dan periksa status laporan ini sebelum mencoba lagi.", true);
            return;
          }
          var ok = false;
          try { sessionStorage.setItem(KUNCI, pesan); ok = true; } catch (x) {}
          if (ok) location.reload(); else usai(pesan, false);
        })
        .catch(function(){
          usai("Jawaban PILUN tidak terbaca. Muat ulang halaman dan periksa status laporan ini sebelum mencoba lagi.", true);
        });
    }
    function tanya(kn){
      ket.className = "";
      ket.textContent = "Tandai laporan ini " + kn[1] + "? Tulisan dan warna di spreadsheet unit ikut diubah.";
      brs.textContent = "";
      var tdk = tombol("", "Batal"), ya = tombol("k229-utama", "Ya, tandai " + kn[1]);
      tdk.addEventListener("click", awal);
      ya.addEventListener("click", function(){ kirim(kn, tdk, ya); });
      brs.appendChild(tdk);
      brs.appendChild(ya);
      tdk.focus();
    }
    awal();
    el.isi.appendChild(kotak);
  }

  function tampil(doc){
    var kotak = doc.querySelector(".kotak[role=dialog]"), jd = kotak ? kotak.querySelector("#jd") : null;
    if (!jd) return false;
    var data = [], unit = "", status = "", tgl = "";
    Array.prototype.forEach.call(kotak.querySelectorAll("table tr"), function(tr){
      var th = tr.querySelector("th"), td = tr.querySelector("td");
      if (!th || !td) return;
      var k = th.textContent.trim(), v = td.textContent.trim();
      data.push([k, v]);
      if (k === "Unit") unit = v; else if (k === "Status") status = v; else if (k === "Tanggal") tgl = v;
    });
    if (!data.length) return false;
    siap();
    function ada(s){ return s && s !== "-"; }
    el.judul.textContent = jd.textContent.trim() || "(tanpa judul)";
    el.sub.textContent = [unit, tgl].filter(ada).join(" \u00b7 ");
    el.sub.hidden = !el.sub.textContent;
    el.isi.textContent = "";
    var ring = buat("div", "k229-ring");
    ring.appendChild(buat("span", "k229-e", "ARSIP"));
    if (ada(unit)) ring.appendChild(buat("span", "", unit));
    if (ada(status)) ring.appendChild(buat("span", "", status));
    el.isi.appendChild(ring);
    Array.prototype.forEach.call(kotak.querySelectorAll("p.cat"), function(p){ el.isi.appendChild(salinCat(p)); });
    var dl = buat("dl", "k229-kisi");
    data.forEach(function(kv){
      var b = buat("div", "k229-butir" + (kv[0] === "Keterangan" ? " k229-lebar" : ""));
      b.appendChild(buat("dt", "", kv[0]));
      b.appendChild(buat("dd", "", kv[1] || "-"));
      dl.appendChild(b);
    });
    el.isi.appendChild(dl);
    var f = kotak.querySelector('form[action="/lama/selesai"]');
    if (f) tandai(f);
    return true;
  }

  function buka(h, dari){
    if (sibuk || (d && d.open)) return;
    sibuk = true;
    asal = dari || null;
    document.documentElement.classList.add("k229-muat");
    fetch(h, {credentials: "same-origin", cache: "no-store"})
      .then(function(r){ if (!r.ok) throw new Error(r.status); return r.text(); })
      .then(function(t){
        if (!tampil(new DOMParser().parseFromString(t, "text/html"))) throw new Error("bukan arsip");
        dibuka = Date.now();
        d.showModal();
        el.isi.scrollTop = 0;
        el.tutup.focus();
      })
      .catch(function(){ location.href = h; })
      .then(function(){ sibuk = false; document.documentElement.classList.remove("k229-muat"); });
  }

  document.addEventListener("click", function(e){
    if (e.defaultPrevented || e.button || e.ctrlKey || e.shiftKey || e.metaKey || e.altKey) return;
    var a = (e.target && e.target.closest) ? e.target.closest("a[href]") : null;
    if (!a || (d && d.contains(a))) return;
    var h = dariTaut(a);
    if (!h) return;
    e.preventDefault();
    e.stopPropagation();
    buka(h, a.closest("tr.baris") || a);
  }, true);
  document.addEventListener("dblclick", function(e){
    if (!e.target || !e.target.closest || e.target.closest("a,button")) return;
    var tr = e.target.closest("tr.baris"), h = dariBaris(tr);
    if (!h) return;
    e.preventDefault();
    e.stopPropagation();
    buka(h, tr);
  }, true);
  document.addEventListener("keydown", function(e){
    if (e.key !== "Enter" || e.ctrlKey || e.shiftKey || e.metaKey || e.altKey) return;
    var t = e.target;
    if (!t || !t.matches || !t.matches("tr.baris")) return;
    var h = dariBaris(t);
    if (!h) return;
    e.preventDefault();
    e.stopPropagation();
    buka(h, t);
  }, true);
})();
/* akhir K229 */
