"""The components inside Haystack pipelines, saved and loaded, with a fake EOS and a fake chat generator."""
import asyncio

import pytest
from fake_eos import KEY
from haystack import Pipeline, component
from haystack.components.builders import ChatPromptBuilder
from haystack.components.generators.chat import OpenAIChatGenerator
from haystack.components.retrievers import InMemoryBM25Retriever
from haystack.components.routers import ConditionalRouter
from haystack.dataclasses import ChatMessage
from haystack.document_stores.in_memory import InMemoryDocumentStore
from haystack.tools import ComponentTool
from haystack.utils import Secret
from test_common import D, F, Q, T

from haystack_integrations.components.connectors.geodesia_eos import EOSAnswerVerifier, EOSContextChecker, EOSDocumentLoader, EOSMemory, EOSPromptCorrector, EOSStatus

ALL = (EOSContextChecker, EOSAnswerVerifier, EOSPromptCorrector, EOSMemory, EOSStatus, EOSDocumentLoader)


@component
class Model:
    def __init__(self, replies): self.replies, self.asked = list(replies), []
    @component.output_types(replies=list[ChatMessage])
    def run(self, messages: list[ChatMessage]): self.asked.append(messages[-1].text); return {"replies": [ChatMessage.from_assistant(self.replies.pop(0))]}


@component
class AsyncModel(Model):
    @component.output_types(replies=list[ChatMessage])
    async def run_async(self, messages: list[ChatMessage]): return self.run(messages)


@pytest.fixture
def env(fake, monkeypatch): monkeypatch.setenv("EOS_URL", fake.url); monkeypatch.setenv("EOS_API_KEY", KEY); return fake


ROUTES = [{"condition": "{{deliverable}}", "output": "{{output}}", "output_name": "deliver", "output_type": str},
          {"condition": "{{action in ['RETRIEVE', 'REGENERATE']}}", "output": "{{output}}", "output_name": "repair", "output_type": str},
          {"condition": "{{True}}", "output": "{{output}}", "output_name": "person", "output_type": str}]


def rag(model, rewrite=None):
    store = InMemoryDocumentStore(); store.write_documents(D); p = Pipeline()
    p.add_component("retriever", InMemoryBM25Retriever(store)); p.add_component("context", EOSContextChecker()); p.add_component("llm", model); p.add_component("verify", EOSAnswerVerifier(rewrite)); p.add_component("router", ConditionalRouter(ROUTES))
    p.add_component("prompt", ChatPromptBuilder([ChatMessage.from_user("{% for d in documents %}{{ d.content }}\n{% endfor %}{{ query }}")], required_variables="*"))
    for a, b in (("retriever", "context.documents"), ("context.documents", "prompt.documents"), ("prompt.prompt", "llm.messages"), ("llm.replies", "verify.answer"), ("context.documents", "verify.documents"), ("verify.action", "router.action"), ("verify.deliverable", "router.deliverable"), ("verify.output", "router.output")): p.connect(a, b)
    return p, {"retriever": {"query": Q}, "context": {"query": Q}, "prompt": {"query": Q}, "verify": {"query": Q}}


def test_pipeline_and_routing(env):
    p, x = rag(Model([T])); r = p.run(x, include_outputs_from={"verify"}); assert r["router"]["deliver"].startswith(T) and "**With EOS**" in r["router"]["deliver"]
    a = r["verify"]["answers"][0]; assert a.query == Q and a.documents[0].meta["title"] == "Leaflet" and a.meta["eos"]["deliverable"]
    p, x = rag(Model([F])); r = p.run(x); assert F not in r["router"]["repair"].split("\n---\n")[0]
    p, x = rag(Model([F]), Model([T])); assert p.run(x)["router"]["deliver"].startswith(T)
    env.action = "REVIEW"; p, x = rag(Model([T])); assert "person" in p.run(x)["router"]
    env.action, env.enough = None, False; m = Model([T]); p, x = rag(m); r = p.run(x, include_outputs_from={"context"}); assert "The price is 5 euro." in m.asked[0] and r["context"]["missing"] == ["the price"] and not r["context"]["enough"]


async def test_pipeline_async(env):
    for m in (Model([T]), AsyncModel([T])): p, x = rag(AsyncModel([F]), m); r = await p.run_async(x, include_outputs_from={"verify"}); assert r["router"]["deliver"].startswith(T) and r["verify"]["result"]["rewritten"] == [F]


def test_saved_without_the_key(env):
    p = Pipeline()
    for c in ALL: p.add_component(c.__name__, c())
    p.add_component("full", EOSAnswerVerifier(OpenAIChatGenerator(api_key=Secret.from_env_var("X", strict=False), model="m"), url="http://eos", think_deeper=True, online_check=True, as_of="2025-01-31", show_report=False, application="app", timeout=50))
    y = p.dumps(); assert KEY not in y and "EOS_API_KEY" in y; q = Pipeline.loads(y); assert q.dumps() == y
    v = q.get_component("full"); assert isinstance(v.chat_generator, OpenAIChatGenerator) and (v.url, v.think_deeper, v.online_check, v.as_of, v.show_report, v.application, v.timeout) == ("http://eos", True, True, "2025-01-31", False, "app", 50)
    with pytest.raises(ValueError): EOSStatus(api_key=Secret.from_token(KEY)).to_dict()                                # a key written in the code cannot be saved
    assert KEY not in repr(EOSStatus(api_key=Secret.from_token(KEY)))


def test_choices_for_one_run(env):
    v = EOSAnswerVerifier(); r = v.run(Q, F, D, eos=False); assert r["action"] == "OFF" and not r["deliverable"] and "nobody checked" in r["output"] and not env.calls
    assert v.run(Q, T, D, think_deeper=True)["result"]["think_deeper"] and "Online check" in v.run(Q, T, D, online_check=True)["report"]
    v.run(Q, T, D, as_of="2025-01-31"); assert env.bodies("/v2/evaluate")[-1]["as_of"] == "2025-01-31"
    r = EOSContextChecker(eos=False).run(Q, D); assert r["action"] == "OFF" and r["documents"] == D


def test_no_key_is_not_verified(env, monkeypatch):
    monkeypatch.delenv("EOS_API_KEY"); r = EOSAnswerVerifier().run(Q, T, D); assert r["action"] == "NOT_VERIFIED" and "not verified" in r["output"]


async def test_the_other_components(env):
    r = EOSDocumentLoader().run(D); assert r["complete"] and r["documents"] == D and (await EOSDocumentLoader().run_async(D))["complete"]
    assert EOSStatus().run()["ready"] and (await EOSStatus().run_async())["ready"]
    assert EOSMemory().run()["result"]["count"] == 1 and (await EOSMemory("receipt").run_async(evaluation_id="ev_1"))["result"]["valid_signature"]
    r = EOSPromptCorrector().run("[[CONTEXT]]", D, F); assert r["modified"] and "Better" in r["prompt"] and (await EOSPromptCorrector().run_async("[[CONTEXT]]", D, F))["verified"]
    assert (await EOSContextChecker().run_async(Q, D))["enough"]


def test_as_a_tool_of_an_agent(env):
    t = ComponentTool(EOSStatus(), name="eos_status", description="EOS status"); assert t.invoke()["ready"]
    t = ComponentTool(EOSAnswerVerifier(), name="verify_answer", description="Verify the answer"); r = t.invoke(query=Q, answer=F, documents=[{"content": D[0].content}]); assert not r["deliverable"]


async def test_many_at_once(env):
    """More answers at once than the common threads of asyncio, with a model that has no async code: nobody waits for ever."""
    @component
    class Slow(Model):
        @component.output_types(replies=list[ChatMessage])
        async def run_async(self, messages: list[ChatMessage]): return await asyncio.to_thread(self.run, messages)
    V = await asyncio.wait_for(asyncio.gather(*(EOSAnswerVerifier(Slow([T])).run_async(Q, F, D) for _ in range(60))), 60); assert all(v["deliverable"] for v in V)
