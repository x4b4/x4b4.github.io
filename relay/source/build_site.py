"""Build the public page (../index.html) from the browser demo, with the desktop app as a download inside it.
python build_site.py          write the page
python build_site.py --check  fail if the published page is out of date"""
import base64, io, re, sys, zipfile
from pathlib import Path
import build_preview

ROOT=Path(__file__).resolve().parent
PAGE=ROOT.parent/"index.html"
VERSION="1.5"
SOURCE="https://github.com/x4b4/x4b4.github.io/tree/main/relay/source"
SKIP={"__pycache__",".DS_Store"}

def desktop_zip():
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for path in sorted(ROOT.rglob("*")):
            rel=path.relative_to(ROOT)
            if not path.is_file() or SKIP&set(rel.parts) or path.suffix in (".pyc",".png"):continue
            info=zipfile.ZipInfo("relay-copilot/"+rel.as_posix(),(2026,1,1,0,0,0))
            info.compress_type=zipfile.ZIP_DEFLATED
            info.external_attr=(0o100755 if path.suffix==".command" else 0o100644)<<16
            z.writestr(info,path.read_bytes())
    return base64.b64encode(out.getvalue()).decode()

def swap(html,old,new):
    if html.count(old)!=1:raise SystemExit("Expected exactly one: "+old[:70])
    return html.replace(old,new)

def page():
    build_preview.main()
    html=(ROOT/"docs"/"Relay-Interactive-Demo.html").read_text(encoding="utf-8")
    html=swap(html,"<title>Relay · Step-by-step IT help</title>",'<title>Relay · Step-by-step IT help | Joshua Tschetter</title><meta name="description" content="Relay reads an IT support ticket, finds the right guide and walks you through fixing it. Try it in your browser with 20 practice tickets or write your own.">')
    html=swap(html,"</style>",".public-link{text-decoration:none;white-space:nowrap}</style>")
    html=swap(html,'<span class="avatar" title="Demo analyst">JT</span>','<a class="btn subtle public-link" href="%s">Source</a><a class="btn subtle public-link" download="Relay-v%s.zip" href="data:application/zip;base64,%s">Desktop version</a>'%(SOURCE,VERSION,desktop_zip()))
    return html

def without_zip(html):return re.sub(r"base64,[A-Za-z0-9+/=]{5000,}","",html)
def main():
    old=PAGE.read_text(encoding="utf-8") if PAGE.exists() else ""
    new=page()
    if "--check" in sys.argv:
        if without_zip(old)!=without_zip(new):raise SystemExit("relay/index.html is out of date. Run python build_site.py")
        print("PASS the published page matches the source");return
    PAGE.write_text(new,encoding="utf-8");print(PAGE,round(len(new)/1000),"KB")
if __name__=="__main__":main()
