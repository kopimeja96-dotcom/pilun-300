/* pilun_cari.js - K171: semua dropdown (select) bisa diketik untuk mencari.
   Select asli tetap ada dan tetap yang dikirim form; kotak ini hanya cara memilihnya.
   Untuk mengecualikan satu select: beri atribut data-tanpa-cari. */
(function(){
  "use strict";
  if(!window.MutationObserver||!document.body)return;
  var semua=[];
  var gaya=document.createElement("style");
  gaya.textContent=
    ".pc-kotak{display:block;position:relative;min-width:0}"+
    ".pc-kotak.pc-sebaris{display:inline-block;vertical-align:middle}"+
    "select.pc-asli{position:absolute!important;width:1px!important;height:1px!important;min-width:0!important;min-height:0!important;padding:0!important;margin:0!important;border:0!important;opacity:0!important;pointer-events:none!important;overflow:hidden!important}"+
    ".pc-isi{width:100%;box-sizing:border-box;cursor:pointer}"+
    ".pc-daftar{position:relative;margin-top:4px;max-height:230px;overflow:auto;padding:4px;border-radius:8px;border:1px solid var(--edge-3,#c5ccd6);background:var(--kontrol-2,#fff);text-align:left;font-weight:400}"+
    ".pc-daftar[hidden]{display:none}"+
    ".pc-grup{padding:6px 8px 2px;font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:.04em;opacity:.7}"+
    ".pc-butir{padding:6px 8px;border-radius:6px;cursor:pointer;font-size:13px;overflow-wrap:anywhere}"+
    ".pc-butir.pc-pilih{font-weight:600}"+
    ".pc-butir.pc-sorot,.pc-butir:hover{background:var(--blue-bg,#e3edff);color:var(--blue-fg,#1d4fb8)}"+
    ".pc-kosong{padding:6px 8px;font-size:12px;opacity:.7}";
  document.head.appendChild(gaya);

  function teks(o){return (o.textContent||"").replace(/\s+/g," ").trim();}
  function tampak(o){
    if(o.disabled||o.hidden)return false;
    var g=o.parentNode;
    if(g&&g.tagName==="OPTGROUP"&&(g.disabled||g.hidden))return false;
    return true;
  }
  function segar(w){
    var s=w.s;
    if(!document.documentElement.contains(s)){
      if(w.kotak.parentNode)w.kotak.parentNode.removeChild(w.kotak);
      s._pc=null; s.classList.remove("pc-asli");
      return false;
    }
    if(s.nextSibling!==w.kotak)s.parentNode.insertBefore(w.kotak,s.nextSibling);
    w.kotak.style.display=(s.hidden||s.style.display==="none")?"none":"";
    w.isi.disabled=s.disabled;
    if(!w.buka){
      var o=s.options[s.selectedIndex], t=o?teks(o):"";
      if(w.isi.value!==t)w.isi.value=t;
    }
    return true;
  }
  function segarSemua(){semua=semua.filter(segar);}
  function tandai(w){
    w.butir.forEach(function(b,i){
      if(i===w.sorot)b.classList.add("pc-sorot"); else b.classList.remove("pc-sorot");
    });
    var b=w.butir[w.sorot], d=w.daftar;
    if(!b)return;
    if(b.offsetTop<d.scrollTop)d.scrollTop=b.offsetTop;
    else if(b.offsetTop+b.offsetHeight>d.scrollTop+d.clientHeight)d.scrollTop=b.offsetTop+b.offsetHeight-d.clientHeight;
  }
  function susun(w,saring){
    var kata=saring?w.isi.value.toLowerCase().split(/\s+/).filter(Boolean):[];
    var d=w.daftar, grupAkhir=null;
    d.textContent=""; w.butir=[]; w.sorot=-1;
    Array.prototype.forEach.call(w.s.options,function(o){
      if(!tampak(o))return;
      var t=teks(o), g=(o.parentNode&&o.parentNode.tagName==="OPTGROUP")?o.parentNode:null;
      var gl=g?(g.label||""):"";
      var cari=(t+" "+gl).toLowerCase();
      if(!kata.every(function(k){return cari.indexOf(k)>=0;}))return;
      if(g!==grupAkhir){
        grupAkhir=g;
        if(g&&gl){var h=document.createElement("div");h.className="pc-grup";h.textContent=gl;d.appendChild(h);}
      }
      var b=document.createElement("div");
      b.className="pc-butir"+(o.selected?" pc-pilih":"");
      b.textContent=t||"(kosong)";
      b._o=o;
      d.appendChild(b); w.butir.push(b);
      if(o.selected)w.sorot=w.butir.length-1;
    });
    if(!w.butir.length){
      var k=document.createElement("div");k.className="pc-kosong";k.textContent="Tidak ada yang cocok";d.appendChild(k);
    }
    if(kata.length&&w.butir.length)w.sorot=0;
    tandai(w);
  }
  function buka(w){
    if(w.buka||w.s.disabled)return;
    w.buka=true; susun(w,false); w.daftar.hidden=false;
    try{w.isi.select();}catch(e){}
    tandai(w);
  }
  function tutup(w){
    w.buka=false; w.daftar.hidden=true; w.daftar.textContent=""; w.butir=[]; w.sorot=-1;
    segar(w);
  }
  function pilih(w,b){
    var o=b._o, s=w.s, berubah=(s.selectedIndex!==o.index);
    if(berubah)s.selectedIndex=o.index;
    tutup(w);
    if(berubah){
      s.dispatchEvent(new Event("input",{bubbles:true}));
      s.dispatchEvent(new Event("change",{bubbles:true}));
    }
  }
  function pasang(s){
    if(s._pc||s.multiple||s.size>1||s.hasAttribute("data-tanpa-cari"))return;
    var induk=s.parentNode;
    if(!induk)return;
    s.classList.remove("pc-asli");
    var sisa=s.nextElementSibling;
    if(sisa&&sisa.classList&&sisa.classList.contains("pc-kotak"))induk.removeChild(sisa);
    var lebar=s.offsetWidth, ruang=induk.clientWidth;
    var kotak=document.createElement("span");
    kotak.className="pc-kotak";
    if(lebar>0&&ruang>0&&lebar<ruang*0.8){kotak.className+=" pc-sebaris";kotak.style.width=Math.max(lebar,150)+"px";}
    var isi=document.createElement("input");
    isi.type="text"; isi.className="pc-isi"; isi.autocomplete="off"; isi.spellcheck=false;
    isi.title="Klik, lalu ketik untuk mencari";
    isi.setAttribute("role","combobox");
    var daftar=document.createElement("div");
    daftar.className="pc-daftar"; daftar.hidden=true;
    kotak.appendChild(isi); kotak.appendChild(daftar);
    induk.insertBefore(kotak,s.nextSibling);
    s.classList.add("pc-asli"); s.tabIndex=-1;
    var w={s:s,kotak:kotak,isi:isi,daftar:daftar,buka:false,butir:[],sorot:-1};
    s._pc=w; semua.push(w);

    isi.addEventListener("click",function(){buka(w);});
    isi.addEventListener("focus",function(){try{isi.select();}catch(e){}});
    isi.addEventListener("input",function(){
      if(s.disabled)return;
      w.buka=true; w.daftar.hidden=false; susun(w,true);
    });
    isi.addEventListener("blur",function(){tutup(w);});
    isi.addEventListener("keydown",function(e){
      var k=e.key;
      if(k==="ArrowDown"||k==="ArrowUp"){
        e.preventDefault();
        if(!w.buka){buka(w);return;}
        if(!w.butir.length)return;
        var n=w.butir.length;
        w.sorot=(k==="ArrowDown")?Math.min(w.sorot+1,n-1):Math.max(w.sorot-1,0);
        tandai(w);
      }else if(k==="Enter"){
        if(!w.buka)return;
        e.preventDefault();
        if(w.sorot>=0&&w.butir[w.sorot])pilih(w,w.butir[w.sorot]);
      }else if(k==="Escape"){
        if(!w.buka)return;
        e.preventDefault(); e.stopPropagation();
        tutup(w);
      }
    });
    daftar.addEventListener("mousedown",function(e){
      e.preventDefault();
      var t=e.target;
      while(t&&t!==daftar&&!(t.classList&&t.classList.contains("pc-butir")))t=t.parentNode;
      if(t&&t!==daftar&&t._o)pilih(w,t);
    });
    kotak.addEventListener("click",function(e){if(e.target!==isi)e.preventDefault();});
    s.addEventListener("focus",function(){
      if(kotak.style.display!=="none"&&!isi.disabled){try{isi.focus();}catch(e){}}
    });
    segar(w);
  }
  function jelajah(n){
    if(!n||n.nodeType!==1)return;
    if(n.tagName==="SELECT")pasang(n);
    else if(n.querySelectorAll)Array.prototype.forEach.call(n.querySelectorAll("select"),pasang);
  }
  new MutationObserver(function(ms){
    ms.forEach(function(m){Array.prototype.forEach.call(m.addedNodes,jelajah);});
  }).observe(document.body,{childList:true,subtree:true});
  document.addEventListener("change",function(){setTimeout(segarSemua,0);});
  document.addEventListener("reset",function(){setTimeout(segarSemua,0);});
  setInterval(segarSemua,700);
  jelajah(document.body);
})();
