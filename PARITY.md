# Compared with the Dify plugin

Haystack is a library: there is no interface, so there are no pages, buttons or colours to match. What is the same: the functions, the names of the options, the outcomes, and the words, marks and order of the report. The report is made by the client shared by all the Python integrations and checked on fixed cases (`tests/golden.json`).

| Dify | Here | What is missing and why |
|---|---|---|
| Check the context | `EOSContextChecker` | The system prompt of the model (`istruzioni`) is not sent |
| Clean the context | `EOSContextChecker` | Same component as the check: `documents` is already clean |
| Verify the answer | `EOSAnswerVerifier` | The highlighted answer and the link to the panel: they need pages |
| Single rewrite with the host's model | `chat_generator` of `EOSAnswerVerifier` | |
| Correct the prompt | `EOSPromptCorrector` | |
| Memory and receipts (Conflicts, Proposals, History, Reviews to do, Signed receipt) | `EOSMemory` | Read only. Proposals are approved in EOS or in the pages of the Dify plugin |
| EOS status | `EOSStatus` | |
| Load documents | `EOSDocumentLoader` | Not automatic: a library has no background work. Call it when your documents change |
| Tables and scans read from the original file | `originals` of `EOSDocumentLoader` | You give the files: a library does not know where they are |
| EOS – Epistemic Operating System | `eos`, parameter of the components | |
| Think deeper | `think_deeper`, parameter of the components | |
| Online check | `online_check`, parameter of the components | |
| Evaluate as of (YYYY-MM-DD) | `as_of`, parameter of the components | |
| Show the report | `show_report`, parameter of the components | |
| EOS application name, EOS address, EOS key | `application`, `url`, `api_key`, parameter of the components | |
| Branches on the action | Haystack `ConditionalRouter` on `action` and `deliverable` | |
| Round (`giro`) and case identifier (`caso`) | Pipeline loops with the `ConditionalRouter` and `max_runs_per_component` | EOS receives round 0, and 1 after the rewrite; no case identifier |
| Language (`lingua`) | English | The shared report exists only in English |
| Button in the chat | Change the option for one request | No chat |
| Pages: answer panel, Knowledge, Chat, Lab, Memory, Dashboard | | No interface |
