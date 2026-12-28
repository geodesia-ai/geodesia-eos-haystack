"""A wrong answer, checked and corrected. EOS_URL, EOS_API_KEY: your EOS. OPENAI_BASE_URL, OPENAI_API_KEY, MODEL: any OpenAI-compatible chat model, which writes the correction."""
import os

from haystack import Document
from haystack.components.generators.chat import OpenAIChatGenerator

from haystack_integrations.components.connectors.geodesia_eos import EOSAnswerVerifier

docs = [Document(content="X200 pump, manual\nThe warranty lasts 24 months from delivery. The maximum working pressure is 9 bar.", meta={"title": "X200 manual"}),
        Document(content="X300 pump, manual\nThe warranty lasts 60 months from delivery. The maximum working pressure is 12 bar.", meta={"title": "X300 manual"})]
llm = OpenAIChatGenerator(model=os.environ["MODEL"], api_base_url=os.environ["OPENAI_BASE_URL"], generation_kwargs={"temperature": 0})

question = "How long does the warranty of the X200 pump last, and what is its maximum working pressure?"
answer = "The warranty of the X200 pump lasts 60 months. Its maximum working pressure is 9 bar."          # the first figure is wrong

result = EOSAnswerVerifier(chat_generator=llm).run(query=question, answer=answer, documents=docs)
print(result["output"])
