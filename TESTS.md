# What was tested

26 December 2026. EOS 1.11.0, a real service, shared with other tests while these ran. The unit tests and the tests with the real EOS and model were run again on the final version with EOS 1.11.1, and passed. Real model: Qwen3 4B, served by vLLM with the OpenAI interface.
The package was built, installed from the wheel in a new environment, and tested from another folder.

| | Result |
|---|---|
| Haystack 3.6.0, Python 3.12 (latest on PyPI), without network | 32 passed |
| The same, real EOS and real model | 4 passed; `examples/pipeline.py` ran |
| Haystack 3.0.0 (oldest accepted), Python 3.12, without network | 31 passed |
| Haystack 3.6.0, Python 3.11, from the source folder, without network | 31 passed |
| Official deepset template (commit f94b192) with this folder copied in, its zip installed in a new Python 3.12 environment | The template's 9 tests passed; a YAML pipeline with the type names of the platform ran with the real EOS and the real model |

**The clean context** (26 December 2026, EOS 1.12.1): the same text coming from another version of the file is taken out; a passage about parking stays, because on 400 questions taking out off topic passages did not make the answers better. Run from the source folder; the installed package, the oldest version and the deepset template were tested before this change (31 tests).

**Without network** (`tests/test_common.py`, `tests/test_haystack.py`), with a fake EOS on this computer: the 10 golden cases through the public function, true and false answer, single rewrite, Think deeper, Online check, date, off, EOS down, wrong key, 429 and 503 then a reply, unknown action, 65 passages, no documents, context with passages from the graph, hidden instructions, the other functions, async, key never shown, 60 async answers at once.

**With the real EOS and the real model** (`tests/test_real.py`): true answer accepted, false answer stopped, Think deeper, off, online check, documents loaded, context enough and not enough, a passage added from the graph, prompt, memory, status, receipt; a whole pipeline saved in YAML and loaded again, with a good draft and with a wrong draft that was rewritten, sync and async, with the `ConditionalRouter`; an answer made possible by a passage from the graph.

## Notes

- The first version could block for ever with many async answers at once and a model without async code. Fixed: EOS now has its own threads. `test_many_at_once` guards it.
- The time of the online check depends on EOS: when EOS is busy the report says that it did not finish.
- The style checks of the deepset template (mypy, black, ruff) reject this code. With the lines given in the README they pass, because the folder is left out.

## Not tested

- **The deepset AI Platform (Haystack Enterprise Platform)**: we have no account. Not tried: the upload, Pipeline Builder, the Secrets page, a run on the platform.
- A Haystack `Agent` with a real model that calls the components: only `ComponentTool` alone was tried.
- Pipeline loops.
- A bibliography in the online check.
- Large collections of documents: at most two short documents were loaded.
- Windows and macOS.

## Run the tests again

    pip install "dist/geodesia_eos_haystack-0.1.0-py3-none-any.whl[test]"
    pytest

`tests/test_real.py` is skipped unless `EOS_URL`, `EOS_API_KEY`, `OPENAI_BASE_URL`, `OPENAI_API_KEY` and `MODEL` are set. It loads two short documents in the EOS application `haystack-test`.

## 27 December 2026: new fields of EOS
Parts of the question without an answer, suggestion, exception, required check that did not run, sentence not sent online, old text kept until the last piece of a document is in: all tested without network, with the shared cases. The shared Python client was also run on a real EOS that has these fields. Later the same day, with a test build of EOS 1.14 that sends them: `tests/test_real.py`, 4 passed.

## 28 December 2026: the original file
The file goes with the passages (PDF, HTML, Markdown); an older EOS, a file too large, of another kind or that cannot be downloaded leaves the text alone and never stops the loading: tested without network.

## 28 December 2026: two versions of a document, an exception left out

A sentence that is true only in the older version of a document is shown as not confirmed, with the reason. An answer that leaves out an exception of the source is shown with a warning and with what it leaves out. Tested without network, with the shared cases.
