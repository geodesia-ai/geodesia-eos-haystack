"""A question-answering pipeline with EOS before and after the model.
EOS_URL, EOS_API_KEY: your EOS. OPENAI_BASE_URL, OPENAI_API_KEY, MODEL: any OpenAI-compatible chat model."""
import os

from haystack import Document, Pipeline
from haystack.components.builders import ChatPromptBuilder
from haystack.components.generators.chat import OpenAIChatGenerator
from haystack.components.retrievers import InMemoryBM25Retriever
from haystack.components.routers import ConditionalRouter
from haystack.dataclasses import ChatMessage
from haystack.document_stores.in_memory import InMemoryDocumentStore

from haystack_integrations.components.connectors.geodesia_eos import EOSAnswerVerifier, EOSContextChecker, EOSDocumentLoader

docs = [Document(content="Knee replacement surgery\nThe recommended duration of treatment is 10 to 14 days.", meta={"title": "Leaflet", "file_path": "leaflet.pdf"}),
        Document(content="Storage\nKeep the tablets below 30 °C, away from children.", meta={"title": "Storage", "file_path": "storage.pdf"})]
store = InMemoryDocumentStore(); store.write_documents(docs)
print(EOSDocumentLoader(application="haystack-example").run(docs)["text"])


def model(): return OpenAIChatGenerator(model=os.environ["MODEL"], api_base_url=os.environ["OPENAI_BASE_URL"], generation_kwargs={"temperature": 0})


p = Pipeline()
p.add_component("retriever", InMemoryBM25Retriever(store))
p.add_component("context", EOSContextChecker(application="haystack-example"))
p.add_component("prompt", ChatPromptBuilder([ChatMessage.from_user("Answer the question using only the sources, with the answer only.\n\n{% for d in documents %}{{ d.content }}\n\n{% endfor %}Question: {{ query }}")], required_variables="*"))
p.add_component("llm", model())
p.add_component("verify", EOSAnswerVerifier(chat_generator=model(), application="haystack-example"))
p.add_component("router", ConditionalRouter([
    {"condition": "{{deliverable}}", "output": "{{output}}", "output_name": "deliver", "output_type": str},
    {"condition": "{{action == 'RETRIEVE'}}", "output": "{{output}}", "output_name": "search_again", "output_type": str},
    {"condition": "{{True}}", "output": "{{output}}", "output_name": "person", "output_type": str}]))
for a, b in (("retriever.documents", "context.documents"), ("context.documents", "prompt.documents"), ("prompt.prompt", "llm.messages"), ("llm.replies", "verify.answer"), ("context.documents", "verify.documents"),
             ("verify.deliverable", "router.deliverable"), ("verify.action", "router.action"), ("verify.output", "router.output")): p.connect(a, b)

q = "How long is the treatment after knee replacement surgery?"
print(p.run({"retriever": {"query": q}, "context": {"query": q}, "prompt": {"query": q}, "verify": {"query": q}})["router"])
