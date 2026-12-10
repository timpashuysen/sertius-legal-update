"""Renders every view of the site in English, Dutch and French with Node, without a browser, and fails
when a view throws or prints "undefined" or "NaN". Run from the repository root after site/build.py:

    python site/test_site.py

It uses the real data files in data/ for the status page and a few made-up entries for the list.
Needs Node 18 or later. It checks that the code runs and the texts exist, not how the page looks.
"""
import json, pathlib, re, subprocess, sys, tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
html = (ROOT / "index.html").read_text("utf-8")
js = re.findall(r"<script>(.*?)</script>", html, re.S)[-1]


def data(name, default):
    p = ROOT / "data" / name
    return json.loads(p.read_text("utf-8")) if p.exists() else default


STUB = """var els={};function el(){return {style:{},classList:{add(){},remove(){},toggle(){}},setAttribute(){},addEventListener(){},
querySelectorAll(){return[]},querySelector(){return null},scrollIntoView(){},set innerHTML(v){this._h=v},get innerHTML(){return this._h||""}}}
var document={documentElement:{lang:""},title:"",getElementById:function(i){return els[i]||(els[i]=el())},querySelector:function(){return el()},
querySelectorAll:function(){return[]},addEventListener(){},body:el()};
var window={addEventListener(){},scrollTo(){},location:{hash:"#latest"},localStorage:{getItem(){return null},setItem(){}}};
var location=window.location,localStorage=window.localStorage,navigator={language:"en"};
function fetch(){return Promise.reject(new Error("no network in the test"))}
"""
TEST = """
;var bad=0;function check(name,h){var u=String(h).indexOf("undefined")>=0,n=String(h).indexOf("NaN")>=0;if(u||n){bad++;console.log("FAIL "+name+(u?" undefined":"")+(n?" NaN":""));}else console.log("ok   "+name+" ("+String(h).length+")");}
ITEMS.length=0;for(var i=0;i<60;i++)ITEMS.push({id:"item-"+i,d:"2026-"+String(12-Math.floor(i/6)).padStart(2,"0")+"-10",j:[i%2?"VL":"EU"],t:i%3?"law":"case",s:"",k:["soil"],
  h:"Headline "+i,a:"Short "+i,b:"Long "+i,nl:["Kop","Kort","Lang"],fr:["Titre","Court","Long"],u:[["Official","https://eur-lex.europa.eu/x"]],inbox:["eu:"+i],
  scope:"Scope",dates:{adopted:"2026-01-01",published:"2026-01-02",in_force:"2026-02-01"}});
applyGroups({groups:[{point:"p",members:[{id:"eu:0",d:"2026-12-10",url:"https://x",ref:"A"},{id:"eu:1",d:"2026-12-10",url:"https://y",ref:"B"}]}]});
ST=__ST__;PROC=__PROC__;MAINT=__MAINT__;
["en","nl","fr"].forEach(function(l){state.lang=l;
  check(l+" list",listHTML().html);state.page=2;check(l+" list page 2",listHTML().html);state.page=1;
  check(l+" item",viewItem(ITEMS[0]));check(l+" about",viewAbout());check(l+" status",viewStatus());
  if(viewStatus().indexOf(SL[l].swRow)<0){bad++;console.log("FAIL "+l+" status has no software line");}
  if(/pypdf|vulnerab|kwetsba/i.test(viewStatus().split(SL[l].sw)[1]||"")){bad++;console.log("FAIL "+l+" public status names vulnerabilities");}
  chrome();check(l+" footer",document.getElementById("foot").innerHTML);});
process.exit(bad?1:0);
"""
TEST = TEST.replace("__ST__", json.dumps(data("status.json", {"ran": "2026-01-01T00:00:00+00:00", "sources": {}}))).replace("__PROC__", json.dumps(data("processing.json", {})))
SAMPLE_MAINT = {"checked": "2026-12-01T04:17:00+00:00", "summary": {"light": "r", "checked_at": "2026-12-01T04:17:00+00:00",
    "text": {"en": "1 serious known vulnerability (pypdf).", "nl": "1 ernstige gekende kwetsbaarheid (pypdf).", "fr": "1 vulnérabilité connue grave (pypdf)."}}}
TEST = TEST.replace("__MAINT__", json.dumps(data("maintenance.json", SAMPLE_MAINT)))

with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
    f.write(STUB + js + TEST)
r = subprocess.run(["node", f.name], capture_output=True, text=True)
print(r.stdout, r.stderr[-1500:])
sys.exit(r.returncode)
