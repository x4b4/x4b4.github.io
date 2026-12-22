import json, unittest
from relay.model import ollama_select

class FakeResponse:
    def __enter__(self):return self
    def __exit__(self,*args):pass
    def read(self,*args):return json.dumps({"message":{"content":json.dumps({"step_ids":["KB-104:scope","KB-104:dns"],"question_id":"KB-104:q1"})}}).encode()
class FakeOpener:
    def open(self,req,timeout):
        self.req=req;self.timeout=timeout;return FakeResponse()

class TestOllama(unittest.TestCase):
    def test_local_request_and_schema(self):
        opener=FakeOpener()
        output=ollama_select("VPN problem",[{"id":"KB-104","title":"VPN","summary":"Approved steps"}],[{"id":"KB-104:scope","text":"Scope"},{"id":"KB-104:dns","text":"DNS"}],[{"id":"KB-104:q1","text":"Which resource?"}],opener=opener)
        payload=json.loads(opener.req.data)
        self.assertEqual(opener.req.full_url,"http://127.0.0.1:11434/api/chat")
        self.assertFalse(payload["stream"])
        self.assertIn("approved_steps",payload["messages"][1]["content"])
        self.assertEqual(payload["format"]["properties"]["step_ids"]["items"]["enum"],["KB-104:scope","KB-104:dns"])
        self.assertEqual(output["step_ids"],["KB-104:scope","KB-104:dns"])
        self.assertEqual(payload["format"]["properties"]["question_id"]["enum"],["KB-104:q1"])
        self.assertEqual(output["question_id"],"KB-104:q1")
    def test_recommended_model(self):
        from relay.model import recommended
        self.assertEqual(recommended(["gemma3:4b","qwen3:8b"]),"qwen3:8b")
        self.assertEqual(recommended(["other:1b"]),"other:1b")
    def test_pick_can_only_return_a_listed_guide(self):
        from relay.model import ollama_pick
        sent=[]
        class Reply:
            def __enter__(self):return self
            def __exit__(self,*a):return False
            def read(self,n):return json.dumps({"message":{"content":json.dumps({"guide_id":"KB-1"})}}).encode()
        class Web:
            def open(self,req,timeout):sent.append(req);return Reply()
        self.assertEqual(ollama_pick("x",[{"id":"KB-1","title":"T","summary":"S"}],model_name="m",opener=Web()),"KB-1")
        body=json.loads(sent[0].data)
        self.assertEqual(body["format"]["properties"]["guide_id"]["enum"],["KB-1","none"])
        self.assertTrue(sent[0].full_url.startswith("http://127.0.0.1:11434/"))
    def test_bad_model_name(self):
        with self.assertRaises(ValueError):ollama_select("",[],[],[],model_name="foo\nbar",opener=FakeOpener())
    def test_cloud_name_rejected(self):
        with self.assertRaises(ValueError):ollama_select("",[],[],[],model_name="example:cloud",opener=FakeOpener())
    def test_model_discovery_blocks_remote(self):
        from relay.model import local_models
        class Response(FakeResponse):
            def read(self,*args):
                return json.dumps({"models":[{"name":"qwen2.5:3b"},{"name":"something:cloud"},{"name":"alias:latest","remote_host":"remote.example"},{"name":"llama3.2:3b"},{"name":"qwen2.5:3b"}]}).encode()
        class Opener:
            def open(self,req,timeout):
                assert req.full_url=="http://127.0.0.1:11434/api/tags"
                assert timeout==2
                return Response()
        result=local_models(opener=Opener())
        self.assertEqual(result["models"],["llama3.2:3b","qwen2.5:3b"])
    def test_model_discovery_failure(self):
        from relay.model import local_models
        class NoModel:
            def open(self,*a,**k):raise ConnectionError()
        self.assertEqual(local_models(opener=NoModel())["available"],False)
