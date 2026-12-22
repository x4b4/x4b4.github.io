"""Relay local server. Run python server.py and open http://127.0.0.1:8787."""
import argparse, json, mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from relay.engine import KB,TICKETS,generate
from relay.model import ollama_select, ollama_pick,local_models,safe_model_name
from relay.evaluate import evaluate

WEB=Path(__file__).resolve().parent/"web"
STATIC={"/":"index.html","/app.js":"app.js","/workspace.js":"workspace.js","/style.css":"style.css","/icon.svg":"icon.svg"}
class Handler(BaseHTTPRequestHandler):
    def end_headers(self):
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        super().end_headers()
    def log_message(self,*args):
        # No ticket content or model prompt is logged.
        return
    def json(self,obj,status=200):
        data=json.dumps(obj,ensure_ascii=False).encode()
        self.send_response(status);self.send_header("Content-Type","application/json; charset=utf-8");self.send_header("Content-Length",str(len(data)));self.end_headers();self.wfile.write(data)
    def _valid_host(self):
        allowed={f"127.0.0.1:{self.server.server_port}",f"localhost:{self.server.server_port}"}
        return self.headers.get("Host") in allowed
    def do_GET(self):
        if not self._valid_host():return self.json({"error":"Host not permitted"},403)
        path=urlparse(self.path).path
        if path=="/api/tickets": return self.json({"tickets":TICKETS})
        if path=="/api/kb": return self.json({"articles":[{"id":d["id"],"title":d["title"],"area":d["area"],"summary":d["summary"],"steps":d["steps"],"tags":d["tags"],"guide":d["guide"],"escalate":d["escalate"]} for d in KB]})
        if path=="/api/models":return self.json(local_models())
        if path=="/api/evaluation":return self.json(evaluate())
        if path=="/api/health": return self.json({"ok":True,"models":["offline","ollama"],"knowledge_articles":len(KB)})
        if path not in STATIC:return self.json({"error":"Not found"},404)
        file=WEB/STATIC[path];data=file.read_bytes(); self.send_response(200);self.send_header("Content-Type",mimetypes.guess_type(file.name)[0]+"; charset=utf-8");self.send_header("Content-Length",str(len(data)));self.end_headers();self.wfile.write(data)
    def do_POST(self):
        if not self._valid_host():return self.json({"error":"Host not permitted"},403)
        if urlparse(self.path).path!="/api/analyze":return self.json({"error":"Not found"},404)
        origin=self.headers.get("Origin")
        allowed={"http://127.0.0.1:"+str(self.server.server_port),"http://localhost:"+str(self.server.server_port)}
        if origin and origin not in allowed:return self.json({"error":"Origin not permitted"},403)
        if self.headers.get("Content-Type","").split(";")[0]!="application/json":return self.json({"error":"Expected JSON"},415)
        try:
            length=int(self.headers.get("Content-Length","0"))
            if not 0<length<=24000:return self.json({"error":"Invalid request size"},413)
            obj=json.loads(self.rfile.read(length))
            if not isinstance(obj,dict): raise ValueError("Expected a JSON object.")
            mode=obj.get("mode","offline")
            if mode not in ("offline","ollama"): raise ValueError("Unknown engine mode.")
            name=obj.get("model")
            if name is not None and not safe_model_name(name):raise ValueError("Choose a valid local model name (cloud models are not supported).")
            def installed():
                available=local_models()
                selected=name or available["default"]
                if not available["available"] or selected not in available["models"]:
                    raise ValueError("Selected model is not installed locally.")
                return selected
            def local_ranker(ticket,docs,steps,questions):
                return ollama_select(ticket,docs,steps,questions,model_name=installed())
            def local_picker(ticket,guides):
                return ollama_pick(ticket,guides,model_name=installed())
            return self.json(generate(obj.get("text"),urgency=obj.get("urgency","normal"),model=local_ranker if mode=="ollama" else None,picker=local_picker if mode=="ollama" else None,guide=obj.get("guide")))
        except (ValueError,TypeError,UnicodeError) as exc:
            return self.json({"error":str(exc)},400)
        except Exception:return self.json({"error":"Analysis failed. No action was taken."},500)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--port",type=int,default=8787)
    args=parser.parse_args()
    if not 1024<=args.port<=65535: parser.error("Choose a port between 1024 and 65535.")
    server=ThreadingHTTPServer(("127.0.0.1",args.port),Handler)
    print(f"Relay is running at http://127.0.0.1:{args.port}",flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
