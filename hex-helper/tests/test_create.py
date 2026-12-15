# SPDX-License-Identifier: AGPL-3.0-only
from base64 import urlsafe_b64encode
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch, Mock
from urllib.parse import parse_qs, urlsplit, urlencode
from xml.etree import ElementTree as ET
import zipfile

from helper import accounts, providers, transport, workshop, documents, slides
from test_helper import Mock as HttpMock, mock_server

TEXT="İlk ölçüm <script>alert(1)</script> A & B. Deney tekrarlanacak.\nSon karar net."
DOC={"title":"Ders & <deney>","summary":"Kısa özet","actions":["Ölçümü tekrarla"],
     "sections":[{"title":"Ölçüm","body":"Birinci sonuç","points":["Birinci sonuç","Gerilim 2 V"],
                  "notes":"Öğrencilerle tartış.","refs":[1,2,9000]}]}
ANSWER=json.dumps(DOC,ensure_ascii=False)


class Local(HttpMock):
    def do_GET(self):
        self.send({"data":[{"id":"test"}]})

    def do_POST(self):
        assert self.headers["Authorization"]=="Bearer local-key"
        assert self.path=="/v1/chat/completions"
        payload=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert "<script>" in json.loads(payload["messages"][1]["content"])["sources"]
        self.send({"choices":[{"message":{"content":"<think>private</think>\n"+ANSWER}}]})


class Workshop(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)
        store=patch.object(accounts,"STORE",self.root/"connections")
        store.start()
        self.addCleanup(store.stop)
        self.hub=providers.Providers("http://127.0.0.1:53212")

    def test_jan_and_evidence(self):
        with mock_server(Local) as port:
            a=dict(provider="local",model="test",port=port,key="local-key",source=TEXT)
            self.assertEqual(self.hub.list_models(a)[0]["id"],"test")
            d=workshop.compose(self.hub,a)["draft"]
        self.assertEqual(d["sections"][0]["refs"],[1,2])
        self.assertNotIn("local-key",json.dumps(d))
        self.assertEqual(d["sources"][0],TEXT.splitlines()[0])

    def test_cloud_routing_and_secrets(self):
        for name in sorted(providers.CLOUD):
            with self.subTest(name=name),patch.object(self.hub.accounts,"token",return_value="fixture"), \
                 patch.object(providers,"https") as send:
                a=dict(provider=name,model="sample",profile="private",project="demo-123",source=TEXT,key="fixture")
                with self.assertRaises(ValueError):
                    workshop.compose(self.hub,a)
                send.assert_not_called()
                if name in ("openai","chatgpt"):
                    send.return_value=ANSWER
                elif name in ("gemini","google-account"):
                    send.return_value={"candidates":[{"content":{"parts":[{"text":ANSWER}]}}]}
                elif name in ("claude","claude-account"):
                    send.return_value={"content":[{"type":"text","text":ANSWER}]}
                else:
                    send.return_value={"choices":[{"message":{"content":ANSWER}}]}
                doc=workshop.compose(self.hub,dict(a,allowCloud=True))["draft"]
                (host,path,headers),options=send.call_args
                self.assertEqual(host,{"openai":"api.openai.com","chatgpt":"api.openai.com",
                    "gemini":"generativelanguage.googleapis.com","google-account":"aiplatform.googleapis.com",
                    "claude":"api.anthropic.com","claude-account":"api.anthropic.com",
                    "deepseek":"api.deepseek.com","router":"openrouter.ai","router-account":"openrouter.ai"}[name])
                self.assertNotIn("fixture",json.dumps(options)+path+json.dumps(doc))
                self.assertIn("fixture",str(headers))
                if host=="api.openai.com":
                    self.assertTrue(options["body"]["stream"])
                    self.assertFalse(options["body"]["store"])
                self.assertEqual(send.call_count,1)
        with self.assertRaises(ValueError):
            transport.https("example.org","/v1")
        with self.assertRaises(ValueError):
            accounts.clean_token("abc\r\nsecret")

    def test_stream_requires_completion(self):
        data=b'data: {"type":"response.output_text.delta","delta":"sample"}\n\n'
        with self.assertRaises(ValueError):
            transport.stream_text(io.BytesIO(data))
        self.assertEqual("sample",transport.stream_text(io.BytesIO(data+b'data: {"type":"response.completed"}\n')))
        with self.assertRaises(ValueError):
            transport.stream_text(io.BytesIO(data+b'data: {"type":"response.failed"}\n'))

    def test_automatic_split_and_mask(self):
        a=dict(source=("kayit foo@bar.org +49 123 5678 9012 anahtar sk-abcdefg123456789.\n"*400),
               title="foo@bar.org",guidance="foo@bar.org",mask=True,provider="local")
        meta=workshop.prepare(a)
        self.assertGreater(meta["calls"],2)
        self.assertNotIn("@",str(meta))
        self.assertNotIn("5678",str(meta))
        self.assertNotIn("sk-",str(meta))
        with patch.object(self.hub,"complete",return_value=ANSWER) as generate:
            result=workshop.compose(self.hub,a)
        self.assertEqual(generate.call_count,meta["calls"])
        self.assertEqual(result["calls"],meta["calls"])
        self.assertNotIn("foo@bar",str(generate.call_args_list))
        with patch.object(self.hub,"complete",return_value="a plain response") as method:
            result=workshop.compose(self.hub,dict(provider="local",source=TEXT))
            self.assertEqual(result["unstructured"],"a plain response")
            self.assertEqual(method.call_count,1)

    def test_cancel_stops_next_request(self):
        started=threading.Event()
        end=threading.Event()
        def fake(*args):
            started.set()
            end.wait(3)
            return "next"
        q=workshop.Queue(self.hub)
        with patch.object(self.hub,"complete",side_effect=fake) as send:
            key=q.start(dict(provider="local",source=TEXT*370))["ticket"]
            self.assertTrue(started.wait(3))
            with self.assertRaises(ValueError):
                q.start(dict(source=TEXT))
            q.poll(key,True)
            end.set()
            for _ in range(100):
                if not q.current:
                    break
                time.sleep(.025)
            self.assertEqual(send.call_count,1)
            self.assertFalse(q.current)

    def test_offline_exports(self):
        with patch.object(self.hub,"complete",side_effect=AssertionError):
            d=workshop.compose(self.hub,dict(source=TEXT,provider="offline",size=5))["draft"]
        for fmt in documents.FORMATS:
            opts=dict(format=fmt,folder=str(self.root),draft=d,evidence=True,name="../Deneme")
            p=Path(documents.save(opts)["path"])
            self.assertEqual(p.parent,self.root)
            self.assertNotEqual(documents.save(opts)["path"],str(p))
            self.assertEqual(p.stat().st_mode&0o777,0o600)
            if fmt in ("slides","report"):
                with zipfile.ZipFile(p) as z:
                    self.assertFalse(z.testzip())
                    for part in z.namelist():
                        ET.fromstring(z.read(part))
                        self.assertNotIn(b'TargetMode="External"',z.read(part))
            elif fmt=="web":
                self.assertNotIn("<script>",p.read_text())
                self.assertIn("&lt;script&gt;",p.read_text())
            elif fmt=="draft":
                self.assertEqual(workshop.validate(json.loads(p.read_text())["draft"]),d)
        with self.assertRaises(ValueError):
            documents.save(dict(opts,format="exe"))

    def test_real_notes_and_references(self):
        d=workshop.validate(DOC,TEXT.splitlines())
        self.assertNotIn("alert",documents.webpage(d,False))
        self.assertIn("alert",documents.webpage(d,True))
        self.assertEqual(len(slides.slides(d)),3)
        blob=slides.pptx(d,"paper")
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            self.assertIn("Öğrencilerle",z.read("ppt/notesSlides/notesSlide2.xml").decode())
            self.assertNotIn("alert",z.read("ppt/slides/slide2.xml").decode())

    def test_router_pkce_no_replay(self):
        auth=self.hub.accounts
        with patch.object(accounts.sp,"Popen") as start,patch.object(accounts,"https",return_value={"key":"fake-router"}) as send:
            auth.link("router-account")
            url=urlsplit(start.call_args.args[0][1])
            q=parse_qs(url.query)
            self.assertEqual(url.hostname,"openrouter.ai")
            self.assertNotIn("code_verifier",q)
            with self.assertRaises(ValueError):
                auth.callback("/router/callback","state=bad&code=x")
            send.assert_not_called()
            query=urlencode({"state":q["state"][0],"code":"fake-code"})
            auth.callback("/router/callback",query)
            verifier=send.call_args.kwargs["body"]["code_verifier"]
            self.assertEqual(q["code_challenge"][0],urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("="))
            with self.assertRaises(ValueError):
                auth.callback("/router/callback",query)
            self.assertNotIn("fake-router",str(auth.info()))
            self.assertEqual(auth.path.stat().st_mode&0o777,0o600)
            self.assertEqual(auth.token("router-account"),"fake-router")
            auth.unlink("router-account")
            with self.assertRaises(ValueError):
                auth.token("router-account")

    def test_chatgpt_session(self):
        auth=self.hub.accounts
        identity={"sub":"subject","email":"example@domain.test"}
        response={"access_token":"fake-access","id_token":"dummy","refresh_token":"fake-refresh","scope":accounts.GRANT}
        with patch.object(accounts.sp,"Popen") as start,patch.object(accounts,"check_identity",return_value=identity), \
             patch.object(accounts,"https",side_effect=[response,{"keys":[]}] ) as net:
            auth.link("chatgpt")
            q=parse_qs(urlsplit(start.call_args.args[0][1]).query)
            self.assertEqual(q["client_id"][0],accounts.DYNAMIC)
            self.assertEqual(q["agent_name_hint"][0],"Hex Helper")
            state=q["state"][0]
            auth.callback("/auth/callback",urlencode({"state":state,"code":"code","client_id":"oaiapp_sample"}))
            self.assertEqual(net.call_args_list[0].kwargs["form"]["client_id"],"oaiapp_sample")
        profile=auth.info()["profiles"][0]["id"]
        self.assertNotIn("fake-access",str(auth.info()))
        self.assertEqual(auth.token("chatgpt",profile),"fake-access")
        auth.profiles[profile]["expires"]=0
        with patch.object(accounts,"https",return_value={"access_token":"second","refresh_token":"rotated"}):
            self.assertEqual(auth.token("chatgpt",profile),"second")
            self.assertNotIn("fake-refresh",auth.path.read_text())
        with patch.object(accounts,"https",side_effect=[{"revocation_endpoint":"https://auth.openai.com/revoke"},{}]):
            self.assertTrue(auth.unlink("chatgpt",profile)["revoked"])
        self.assertNotIn("rotated",auth.path.read_text())
        with patch.object(accounts.sp,"Popen") as start:
            auth.link("chatgpt",profile)
            q=parse_qs(urlsplit(start.call_args.args[0][1]).query)
            self.assertEqual(q["client_id"][0],"oaiapp_sample")
            self.assertNotIn("agent_name_hint",q)
            self.assertEqual(q["ext_agent_host_id"][0],auth.data["host"])
            with self.assertRaises(ValueError):
                auth.callback("/auth/callback",urlencode(dict(state=q["state"][0],code="c",client_id="another")))
        auth.profiles[profile].update(access_token="test",scopes=[])
        with self.assertRaises(ValueError):
            auth.token("chatgpt",profile)

    def test_rs256_identity(self):
        try:
            from cryptography.hazmat.primitives import hashes
            from cryptography.hazmat.primitives.asymmetric import padding,rsa
        except ImportError:
            self.skipTest("cryptography unavailable")
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        pub=key.public_key().public_numbers()
        encode=lambda v:urlsafe_b64encode(v).decode().rstrip("=")
        keys={"keys":[dict(kid="test",kty="RSA",e="AQAB",n=encode(pub.n.to_bytes(256,"big")))]}
        def signed(**kw):
            claims=dict(aud="app",sub="user",iss="https://auth.openai.com",exp=time.time()+1800,nonce="state")
            claims.update(kw)
            data=encode(b'{"kid":"test","alg":"RS256"}')+"."+encode(json.dumps(claims).encode())
            return data+"."+encode(key.sign(data.encode(),padding.PKCS1v15(),hashes.SHA256()))
        verify=lambda tok:accounts.check_identity(tok,"app","state",keys)
        self.assertEqual(verify(signed())["sub"],"user")
        for bad in (signed(nonce="wrong"),signed(aud="other"),signed(exp=0),signed(iss="other"),signed()[:-6]+"abcdef"):
            with self.assertRaises(ValueError):
                verify(bad)

    def test_cli_login_and_token(self):
        for name in accounts.CLI:
            exe,config=accounts.CLI[name]
            with patch.object(accounts.shutil,"which",return_value="/fake/"+exe), \
                 patch.object(accounts.sp,"run",return_value=Mock(stdout=b"fake\n")) as call:
                self.assertEqual(accounts.cli_command(name,"token"),"fake")
                self.assertEqual(call.call_args.kwargs["env"][config],str(self.root/"connections"/name))
                self.assertNotIn("shell",call.call_args.kwargs)
                self.assertEqual(call.call_args.args[0][1],"auth")

    def test_managed_runtime(self):
        rt=self.hub.runtime
        f=self.root/"example.gguf"
        f.write_bytes(b"bad")
        with patch.object(providers.shutil,"which",return_value="/fake/runner"),patch.object(providers.sp,"Popen") as spawn:
            with self.assertRaises(ValueError):
                rt.start("gguf",str(f))
            spawn.assert_not_called()
            spawn.return_value.poll.return_value=None
            f.write_bytes(b"GGUF")
            self.assertTrue(rt.start("gguf",str(f))["running"])
            self.assertIn("127.0.0.1",spawn.call_args.args[0])
            self.assertIn(str(f),spawn.call_args.args[0])
            with self.assertRaises(ValueError):
                rt.start("ollama")
            rt.stop()
            spawn.return_value.terminate.assert_called_once()
            rt.start("ollama")
            self.assertEqual(spawn.call_args.kwargs["env"]["OLLAMA_NO_CLOUD"],"1")
            rt.stop()
