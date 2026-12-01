/* K210 - menu samping: tahan terbuka, papan ketik, layar sentuh */
(function(){
  var side = document.querySelector("aside.side");
  if (!side) return;
  var logo = side.querySelector(".logo");
  function lebar(){ return window.matchMedia("(min-width:761px)").matches; }
  var sentuh = window.matchMedia("(hover:none)").matches;
  if (sentuh) {
    side.addEventListener("click", function(e){
      if (!lebar() || side.classList.contains("k210-buka")) return;
      e.preventDefault(); e.stopPropagation();
      side.classList.add("k210-buka");
    }, true);
    document.addEventListener("click", function(e){
      if (!side.contains(e.target)) side.classList.remove("k210-buka");
    });
  }
  if (logo) {
    logo.setAttribute("title", "Klik untuk menahan menu tetap terbuka");
    /* K227: klik bagian kosong menu samping (termasuk logo) menahan atau melepas menu */
    side.addEventListener("click", function(e){
      var t = e.target;
      if (e.defaultPrevented || !t || !t.closest) return;
      if (t.closest("a,button,summary,input,select,textarea,label,[onclick],[role=button]")) return;
      side.classList.toggle("k210-buka");
    });
  }
  /* K228: menu terbuka saat halaman dibuka (kelas k210-buka dipasang di kerangka.html); sekali klik di tampilan utama menutupnya */
  var utama = document.querySelector("main.main");
  if (utama) utama.addEventListener("click", function(){ side.classList.remove("k210-buka"); });
  side.addEventListener("focusin", function(e){
    try { if (e.target.matches && e.target.matches(":focus-visible")) side.classList.add("k210-fokus"); } catch (x) {}
  });
  side.addEventListener("focusout", function(e){
    if (!side.contains(e.relatedTarget)) side.classList.remove("k210-fokus");
  });
  document.addEventListener("keydown", function(e){
    if (e.key === "Escape") side.classList.remove("k210-buka");
  });
})();
