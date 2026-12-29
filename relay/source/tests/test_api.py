import json, threading, unittest
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from http.server import ThreadingHTTPServer
from server import Handler

class API(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        cls.base=f"http://127.0.0.1:{cls.server.server_port}"
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join()
    def get(self,path):
        with urlopen(self.base+path,timeout=4) as r:return r.read(),r.headers
    def post(self,obj,origin=None):
        headers={"Content-Type":"application/json"}
        if origin:headers["Origin"]=origin
        req=Request(self.base+"/api/analyze",data=json.dumps(obj).encode(),headers=headers,method="POST")
        try:
            with urlopen(req,timeout=4) as r:return r.status,json.loads(r.read())
        except HTTPError as e:return e.code,json.loads(e.read())
    def test_home_and_security_headers(self):
        content,headers=self.get("/")
        self.assertIn(b"Fix IT problems one step at a time",content);self.assertIn("frame-ancestors 'none'",headers["Content-Security-Policy"])
    def test_tickets(self):
        body,_=self.get("/api/tickets");self.assertEqual(len(json.loads(body)["tickets"]),20)
    def test_kb(self):
        body,_=self.get("/api/kb");self.assertEqual(len(json.loads(body)["articles"]),21)
    def test_analysis(self):
        code,body=self.post({"text":"Printer queue stuck","mode":"offline"},self.base)
        self.assertEqual(code,200);self.assertEqual(body["sources"][0]["id"],"KB-106")
    def test_bad_body(self):
        for obj in ({},{"text":"hi","mode":"unknown"},[],{"text":123}):
            with self.subTest(obj=obj):self.assertEqual(self.post(obj)[0],400)
    def test_external_origin(self):
        self.assertEqual(self.post({"text":"test"},"https://example.invalid")[0],403)
    def test_path_traversal(self):
        with self.assertRaises(HTTPError) as ex:self.get("/../server.py")
        self.assertEqual(ex.exception.code,404)
    def test_eval(self):
        body,_=self.get("/api/evaluation")
        data=json.loads(body);self.assertEqual(data["total"],52)
        self.assertEqual(data["metrics"]["citations_valid"],52)
    def test_untrusted_host_header(self):
        req=Request(self.base+"/api/tickets",headers={"Host":"example.invalid"})
        with self.assertRaises(HTTPError) as e:urlopen(req)
        self.assertEqual(e.exception.code,403)
    def test_model_unavailable_fallback(self):
        from unittest.mock import patch
        with patch("server.local_models",return_value={"available":False,"models":[],"default":"qwen2.5:3b"}):
            code,res=self.post({"text":"Printer queue stuck","mode":"ollama"})
        self.assertEqual(code,200);self.assertEqual(res["mode"],"offline");self.assertTrue(res["warning"])
    def test_selected_model_validated_and_used(self):
        from unittest.mock import patch
        with patch("server.local_models",return_value={"available":True,"models":["llama3.2:3b"],"default":"llama3.2:3b"}),patch("server.ollama_select",return_value={"step_ids":["KB-106:scope","KB-106:status"],"question_id":"KB-106:q2"}) as model:
            code,res=self.post({"text":"Printer queue stuck","mode":"ollama","model":"llama3.2:3b"})
        self.assertEqual(code,200);self.assertEqual(res["mode"],"ollama");self.assertEqual(res["question"]["id"],"KB-106:q2")
        self.assertEqual(model.call_args.kwargs["model_name"],"llama3.2:3b")
    def test_repeated_signin_approvals_skip_local_model_lookup(self):
        from unittest.mock import patch
        with patch("server.local_models") as models, patch("server.ollama_pick") as picker, patch("server.ollama_select") as ranker:
            payload={"text":"My authenticator keeps asking me to confirm a login","mode":"ollama","model":"fictional:1b"}
            for extra in ({},{"guide":"KB-106"}):
                code,res=self.post({**payload,**extra})
                self.assertEqual(code,200)
                self.assertEqual((res["sources"][0]["id"],res["picked_by"],res["mode"],res["decision"]),("KB-103","safety","offline","triage"))
                self.assertEqual(res["question"]["id"],"KB-103:q1")
                self.assertEqual(res["flags"],[])
                self.assertIn("Local model skipped",res["warning"])
            models.assert_not_called();picker.assert_not_called();ranker.assert_not_called()

    def test_api_rejects_cloud_model(self):
        self.assertEqual(self.post({"text":"Printer queue stuck","mode":"ollama","model":"x:cloud"})[0],400)

    def test_workspace_codec_served(self):
        body,_=self.get("/workspace.js")
        self.assertIn(b"WorkspaceCodec",body)
