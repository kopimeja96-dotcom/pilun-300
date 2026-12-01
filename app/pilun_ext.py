# -*- coding: utf-8 -*-
"""PILUN_EXT (K146) - alat developer tambahan untuk PILUN.

Halaman: /developer/ext/
Konfigurasi: config/pilun_ext.json
Cadangan otomatis sebelum setiap penulisan: backup_pilun_ext/
"""
import csv
import datetime
import functools
import io
import json
import os
import re
import shutil
import time

from flask import Blueprint, Response, current_app, jsonify, request

ROOT = os.path.dirname(os.path.abspath(__file__))
CFG_PATH = os.path.join(ROOT, "config", "pilun_ext.json")
BACKUP_DIR = os.path.join(ROOT, "backup_pilun_ext")
CFG_DEFAULT = {
    "tindak_pidana_path": "config/tindak_pidana.json",
    "personel_path": "",
    "hanya_localhost": True,
}
LOCAL_ADDRS = ("127.0.0.1", "::1", "::ffff:127.0.0.1")

bp = Blueprint("pilun_ext", __name__, url_prefix="/developer/ext")


class ExtError(Exception):
    pass


def load_cfg():
    cfg = dict(CFG_DEFAULT)
    try:
        with open(CFG_PATH, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
        if isinstance(data, dict):
            cfg.update(data)
    except (OSError, ValueError):
        pass
    return cfg


@bp.before_request
def _gate():
    if request.endpoint == "pilun_ext.ui_js":
        return None
    if load_cfg().get("hanya_localhost", True) and request.remote_addr not in LOCAL_ADDRS:
        return jsonify(ok=False, error="Hanya bisa dibuka dari komputer server (localhost)."), 403
    if request.method != "GET" and request.headers.get("X-Requested-With") != "pilun-ext":
        return jsonify(ok=False, error="Permintaan ditolak."), 403
    return None


# ---------------------------------------------------------------- isian

# ---------------------------------------------------------------- config

# K178: bagian lembar kerja lama (database lama) dibuang dari berkas ini.



# ---------------------------------------------------------------- halaman

UI_JS = r"""(function(){
  var KEY='pilun_ext_menu_v1';
  var SCOPE='nav, aside, .sidebar, #sidebar, .sidenav, .side-menu, .menu';
  var state={};
  try{state=JSON.parse(window.localStorage.getItem(KEY)||'{}')||{};}catch(e){state={};}
  function save(){try{window.localStorage.setItem(KEY,JSON.stringify(state));}catch(e){}}
  function has(k){return Object.prototype.hasOwnProperty.call(state,k);}
  function setTogglers(id,open){
    try{
      var list=document.querySelectorAll('[data-bs-target="#'+id+'"],[data-target="#'+id+'"],a[href="#'+id+'"]');
      for(var i=0;i<list.length;i++){
        list[i].classList.toggle('collapsed',!open);
        list[i].setAttribute('aria-expanded',open?'true':'false');
      }
    }catch(e){}
  }
  function run(){
    var det=document.querySelectorAll('details');
    Array.prototype.forEach.call(det,function(d,i){
      if(!d.closest(SCOPE)){return;}
      var s=d.querySelector('summary');
      var k='d:'+(d.id||(s?s.textContent.trim():String(i)));
      if(has(k)){d.open=!!state[k];}
      d.addEventListener('toggle',function(){state[k]=d.open;save();});
    });
    var col=document.querySelectorAll('.collapse[id]');
    Array.prototype.forEach.call(col,function(c){
      if(!c.closest(SCOPE)){return;}
      var k='c:'+c.id;
      if(has(k)){
        var open=!!state[k];
        c.classList.toggle('show',open);
        setTogglers(c.id,open);
      }
      if(window.MutationObserver){
        new MutationObserver(function(){
          if(c.classList.contains('collapsing')){return;}
          var now=c.classList.contains('show');
          if(state[k]!==now){state[k]=now;save();}
        }).observe(c,{attributes:true,attributeFilter:['class']});
      }
    });
  }
  if(document.readyState==='loading'){document.addEventListener('DOMContentLoaded',run);}else{run();}
})();
"""

SCRIPT_TAG = b'<script id="pilun-ext-ui" src="/developer/ext/ui.js" defer></script>'


# K179: halaman /developer/ext/ dan pintu api-nya dipensiunkan. Yang tersisa di berkas ini: ui.js (pengingat buka/tutup), penyisipannya ke halaman, dan penjaganya.


@bp.route("/ui.js", methods=["GET"])
def ui_js():
    resp = Response(UI_JS, mimetype="application/javascript")
    resp.headers["Cache-Control"] = "public, max-age=300"
    return resp


def _inject(resp):
    try:
        if resp.status_code != 200 or resp.direct_passthrough or resp.is_streamed:
            return resp
        if resp.mimetype != "text/html":
            return resp
        body = resp.get_data()
        if b"pilun-ext-ui" in body:
            return resp
        idx = body.rfind(b"</body>")
        if idx == -1:
            return resp
        resp.set_data(body[:idx] + SCRIPT_TAG + body[idx:])
    except Exception:
        pass
    return resp


def _exempt_csrf(app):
    csrf = app.extensions.get("csrf")
    if csrf is not None and hasattr(csrf, "exempt"):
        try:
            csrf.exempt(bp)
            return True
        except Exception:
            return False
    return False


def init_app(app):
    if "pilun_ext" in app.blueprints:
        return
    app.register_blueprint(bp)
    flag = {"done": _exempt_csrf(app)}

    def _pilun_ext_lazy_csrf():
        if not flag["done"]:
            flag["done"] = True
            _exempt_csrf(current_app)
        return None

    app.before_request(_pilun_ext_lazy_csrf)
    app.after_request(_inject)
