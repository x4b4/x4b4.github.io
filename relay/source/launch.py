"""Launch Relay as a local desktop app (PyWebView) or in the default browser."""
from __future__ import annotations
import argparse, threading, webbrowser
from http.server import ThreadingHTTPServer
from server import Handler

def main():
    parser=argparse.ArgumentParser(description="Launch Relay")
    parser.add_argument("--browser",action="store_true",help="Open in default browser even if PyWebView is installed")
    parser.add_argument("--port",type=int,default=8787)
    args=parser.parse_args()
    server=ThreadingHTTPServer(("127.0.0.1",args.port),Handler)
    url=f"http://127.0.0.1:{server.server_port}"
    try:
        if not args.browser:
            try:
                import webview
            except ImportError: webview=None
            if webview is not None:
                thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
                try:
                    webview.create_window("Relay | IT Support Copilot",url,width=1440,height=900,min_size=(780,540))
                    webview.start()
                finally:
                    server.shutdown(); thread.join()
                return
        print("Relay is running at "+url+". Close this terminal or press Ctrl+C to stop.",flush=True)
        webbrowser.open(url)
        try:server.serve_forever()
        except KeyboardInterrupt: pass
    finally: server.server_close()

if __name__=="__main__":main()
