"""The functions of EOS as Haystack components."""
import asyncio
import inspect
from typing import Any

from haystack import Document, GeneratedAnswer, component, default_from_dict, default_to_dict
from haystack.components.generators.chat.types import ChatGenerator
from haystack.dataclasses import ChatMessage
from haystack.utils import Secret

from .eos import GeodesiaEOS, in_thread

KEY = Secret.from_env_var("EOS_API_KEY", strict=False)


class _Base:
    """Address, key and saving, the same for every component. The key is saved as the name of its environment variable, never in clear."""

    def _connect(self, url, api_key, application, timeout):
        self.url, self.api_key, self.application, self.timeout = url, api_key, application, timeout

    def _client(self, **options): return GeodesiaEOS(self.url, self.api_key.resolve_value() if self.api_key else None, self.application, timeout=self.timeout, **options)

    def to_dict(self) -> dict[str, Any]:
        """Saves the component."""
        return default_to_dict(self, **{k: getattr(self, k) for k in list(inspect.signature(type(self).__init__).parameters)[1:]})

    @classmethod
    def from_dict(cls, data: dict[str, Any]):
        """Loads a saved component."""
        return default_from_dict(cls, data)


@component
class EOSContextChecker(_Base):
    """
    Check the context, before the answer: are the documents enough, what is missing, hidden instructions.

    It takes out of the documents those that are repeated or carry hidden instructions (`removed` says which and why).
    When they are not enough it adds passages from the EOS graph to the documents.
    Place it between the retriever and the prompt builder.
    """

    def __init__(self, url: str | None = None, api_key: Secret | None = KEY, application: str = "haystack", eos: bool = True, as_of: str = "", timeout: int = 100):
        """
        :param url: EOS address. Default: the environment variable EOS_URL.
        :param api_key: EOS key. Default: the environment variable EOS_API_KEY.
        :param application: EOS application name. Keeps the memory of different applications apart.
        :param eos: EOS – Epistemic Operating System. Off = EOS is not called and nothing is checked.
        :param as_of: Evaluate as of (YYYY-MM-DD). Default: today.
        :param timeout: Seconds for one check, waiting included.
        """
        self._connect(url, api_key, application, timeout); self.eos, self.as_of = eos, as_of

    @component.output_types(documents=list[Document], enough=bool, action=str, missing=list[str], searches=list[str], hidden_instructions=bool, removed=list[dict[str, str]], text=str, result=dict[str, Any])
    def run(self, query: str, documents: list[Document], as_of: str | None = None, eos: bool | None = None) -> dict[str, Any]:
        """
        :param query: The question.
        :param documents: The documents found by the retriever.
        :param as_of: Evaluate as of this day, for this run.
        :param eos: EOS on or off, for this run.
        """
        r = self._client(eos=self.eos if eos is None else eos).check_context(query, documents, as_of or self.as_of)
        return {k: r[k] for k in ("documents", "enough", "action", "missing", "searches", "hidden_instructions", "removed", "text")} | {"result": {k: v for k, v in r.items() if k != "documents"}}

    @component.output_types(documents=list[Document], enough=bool, action=str, missing=list[str], searches=list[str], hidden_instructions=bool, removed=list[dict[str, str]], text=str, result=dict[str, Any])
    async def run_async(self, query: str, documents: list[Document], as_of: str | None = None, eos: bool | None = None) -> dict[str, Any]:
        """The same as run, without blocking the event loop."""
        return await in_thread(self.run, query, documents, as_of, eos)


@component
class EOSAnswerVerifier(_Base):
    """
    Verify the answer: every sentence is checked against the documents.

    `output` is the text to show. `deliverable` is true only when EOS accepts the whole answer without reserve.
    With a chat generator, the sentences that do not hold are rewritten once and checked again.
    Connect the replies of your chat generator to `answer` and the same documents the model read to `documents`.
    """

    def __init__(self, chat_generator: ChatGenerator | None = None, url: str | None = None, api_key: Secret | None = KEY, application: str = "haystack", eos: bool = True, think_deeper: bool = False, online_check: bool = False, as_of: str = "", show_report: bool = True, timeout: int = 100):
        """
        :param chat_generator: Your model, for the single rewrite. Without it nothing is rewritten.
        :param url: EOS address. Default: the environment variable EOS_URL.
        :param api_key: EOS key. Default: the environment variable EOS_API_KEY.
        :param application: EOS application name. Keeps the memory of different applications apart.
        :param eos: EOS – Epistemic Operating System. Off = EOS is not called and nothing is checked.
        :param think_deeper: Think deeper: the same model also reads again the article or section that a sentence names. Slower and stricter.
        :param online_check: Online check: a second look on the web, after the check on your documents. Your documents are not sent.
        :param as_of: Evaluate as of (YYYY-MM-DD). Default: today.
        :param show_report: Show the report under the answer, in `output` and `answers`.
        :param timeout: Seconds for one check, waiting included.
        """
        self._connect(url, api_key, application, timeout)
        self.chat_generator, self.eos, self.think_deeper, self.online_check, self.as_of, self.show_report = chat_generator, eos, think_deeper, online_check, as_of, show_report

    def warm_up(self) -> None:
        """Warms up the chat generator."""
        if hasattr(self.chat_generator, "warm_up"): self.chat_generator.warm_up()

    def _verify(self, rewrite, query, answer, documents, as_of, eos, think_deeper, online_check):
        pick = lambda run, init: init if run is None else run
        c = self._client(eos=pick(eos, self.eos), think_deeper=pick(think_deeper, self.think_deeper), online_check=pick(online_check, self.online_check), show_report=self.show_report)
        v = c.verify(query, answer, documents, as_of or self.as_of, rewrite)
        return {"output": v["output"], "action": v["action"], "deliverable": v["deliverable"], "report": v["report"], "result": v, "answers": [GeneratedAnswer(data=v["output"], query=query, documents=list(documents or []), meta={"eos": v})]}

    @component.output_types(output=str, action=str, deliverable=bool, report=str, result=dict[str, Any], answers=list[GeneratedAnswer])
    def run(self, query: str, answer: str, documents: list[Document], as_of: str | None = None, eos: bool | None = None, think_deeper: bool | None = None, online_check: bool | None = None) -> dict[str, Any]:
        """
        :param query: The question.
        :param answer: The answer to verify. The replies of a chat generator can be connected here.
        :param documents: The same documents the model read.
        :param as_of: Evaluate as of this day, for this run.
        :param eos: EOS on or off, for this run.
        :param think_deeper: Think deeper on or off, for this run.
        :param online_check: Online check on or off, for this run.
        """
        def ask(prompt): return self.chat_generator.run(messages=[ChatMessage.from_user(prompt)])["replies"][0].text
        return self._verify(self.chat_generator and ask, query, answer, documents, as_of, eos, think_deeper, online_check)

    @component.output_types(output=str, action=str, deliverable=bool, report=str, result=dict[str, Any], answers=list[GeneratedAnswer])
    async def run_async(self, query: str, answer: str, documents: list[Document], as_of: str | None = None, eos: bool | None = None, think_deeper: bool | None = None, online_check: bool | None = None) -> dict[str, Any]:
        """The same as run, without blocking the event loop."""
        g, loop = self.chat_generator, asyncio.get_running_loop()
        def ask(prompt):                                                             # EOS is waited for in a thread, the model runs in the event loop when it can
            M = [ChatMessage.from_user(prompt)]
            return (asyncio.run_coroutine_threadsafe(g.run_async(messages=M), loop).result() if hasattr(g, "run_async") else g.run(messages=M))["replies"][0].text
        return await in_thread(self._verify, g and ask, query, answer, documents, as_of, eos, think_deeper, online_check)


@component
class EOSPromptCorrector(_Base):
    """Correct the prompt: turns the sentences that do not hold into a corrected prompt for your model."""

    def __init__(self, url: str | None = None, api_key: Secret | None = KEY, application: str = "haystack", timeout: int = 100):
        """
        :param url: EOS address. Default: the environment variable EOS_URL.
        :param api_key: EOS key. Default: the environment variable EOS_API_KEY.
        :param application: EOS application name.
        :param timeout: Seconds for one call, waiting included.
        """
        self._connect(url, api_key, application, timeout)

    @component.output_types(prompt=str, modified=bool, verified=bool, result=dict[str, Any])
    def run(self, prompt_template: str, documents: list[Document], answer: str) -> dict[str, Any]:
        """
        :param prompt_template: The prompt, with [[CONTEXT]] exactly once in place of the documents.
        :param documents: The documents the model read.
        :param answer: The answer already written.
        """
        r = self._client().correct_prompt(prompt_template, documents, answer); return {"prompt": r["text"], "modified": r["modified"], "verified": r["verified"], "result": r}

    @component.output_types(prompt=str, modified=bool, verified=bool, result=dict[str, Any])
    async def run_async(self, prompt_template: str, documents: list[Document], answer: str) -> dict[str, Any]:
        """The same as run, without blocking the event loop."""
        return await in_thread(self.run, prompt_template, documents, answer)


@component
class EOSMemory(_Base):
    """Memory and receipts: conflicts between sources, proposals, history, reviews to do, signed receipts."""

    def __init__(self, what: str = "conflicts", url: str | None = None, api_key: Secret | None = KEY, application: str = "haystack", timeout: int = 100):
        """
        :param what: What to read: conflicts, proposals, history, to_review or receipt.
        :param url: EOS address. Default: the environment variable EOS_URL.
        :param api_key: EOS key. Default: the environment variable EOS_API_KEY.
        :param application: EOS application name.
        :param timeout: Seconds for one call, waiting included.
        """
        self._connect(url, api_key, application, timeout); self.what = what

    @component.output_types(text=str, result=dict[str, Any])
    def run(self, what: str | None = None, evaluation_id: str | None = None) -> dict[str, Any]:
        """
        :param what: What to read, for this run.
        :param evaluation_id: Evaluation identifier, for the receipt: `result["evaluation_id"]` of EOSAnswerVerifier.
        """
        w, c = what or self.what, self._client(); r = c.receipt(evaluation_id) if w == "receipt" else c.memory(w); return {"text": r["text"], "result": r}

    @component.output_types(text=str, result=dict[str, Any])
    async def run_async(self, what: str | None = None, evaluation_id: str | None = None) -> dict[str, Any]:
        """The same as run, without blocking the event loop."""
        return await in_thread(self.run, what, evaluation_id)


@component
class EOSStatus(_Base):
    """EOS status: is EOS ready, and what is switched on?"""

    def __init__(self, url: str | None = None, api_key: Secret | None = KEY, application: str = "haystack", timeout: int = 100):
        """
        :param url: EOS address. Default: the environment variable EOS_URL.
        :param api_key: EOS key. Default: the environment variable EOS_API_KEY.
        :param application: EOS application name.
        :param timeout: Seconds for one call, waiting included.
        """
        self._connect(url, api_key, application, timeout)

    @component.output_types(ready=bool, text=str, result=dict[str, Any])
    def run(self) -> dict[str, Any]:
        """Asks EOS."""
        r = self._client().status(); return {"ready": r["ready"], "text": r["text"], "result": r}

    @component.output_types(ready=bool, text=str, result=dict[str, Any])
    async def run_async(self) -> dict[str, Any]:
        """The same as run, without blocking the event loop."""
        return await in_thread(self.run)


@component
class EOSDocumentLoader(_Base):
    """
    Load documents into the EOS graph, whole or already split.

    The documents leave the component as they came, so it can stay in an indexing pipeline before the writer.
    """

    def __init__(self, url: str | None = None, api_key: Secret | None = KEY, application: str = "haystack", timeout: int = 600):
        """
        :param url: EOS address. Default: the environment variable EOS_URL.
        :param api_key: EOS key. Default: the environment variable EOS_API_KEY.
        :param application: EOS application name. Use the same name in the other components.
        :param timeout: Seconds for the whole loading, waiting included. At most 600.
        """
        self._connect(url, api_key, application, timeout)

    @component.output_types(documents=list[Document], complete=bool, text=str, result=dict[str, Any])
    def run(self, documents: list[Document], originals: dict[str, Any] | None = None) -> dict[str, Any]:
        """
        :param documents: All the pieces of each document, in reading order, with a file name or a title in meta.
        :param originals: File name or title of a document and its PDF, HTML or Markdown file, as a path or as bytes. EOS 1.14+ reads headings, pages and tables from it and does not keep it.
        """
        r = self._client().load_documents(documents, originals); return {"documents": documents, "complete": r["complete"], "text": r["text"], "result": r}

    @component.output_types(documents=list[Document], complete=bool, text=str, result=dict[str, Any])
    async def run_async(self, documents: list[Document], originals: dict[str, Any] | None = None) -> dict[str, Any]:
        """The same as run, without blocking the event loop."""
        return await in_thread(self.run, documents, originals)
