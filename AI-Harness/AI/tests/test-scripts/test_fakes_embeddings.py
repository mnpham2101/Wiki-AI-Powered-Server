import chromadb
import numpy as np
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate

from ai_service.llm.fakes import FakeChatModel, FakeEmbeddingFunction, FakeEmbeddings, make_echo_chat_model


def _cos(a, b):
    return float(np.dot(a, b))  # vectors are L2-normalised


def test_query_and_document_vectors_match():
    fe = FakeEmbeddings()
    assert fe.embed_query("battery warranty") == fe.embed_documents(["battery warranty"])[0]


def test_shared_words_are_closer():
    fe = FakeEmbeddings()
    q = fe.embed_query("battery warranty period")
    near = fe.embed_query("the warranty period for the battery")
    far = fe.embed_query("pizza dough recipe")
    assert _cos(q, near) > _cos(q, far)


def test_embedding_function_matches_langchain_fake():
    texts = ["battery warranty", "pizza recipe"]
    vectors = FakeEmbeddingFunction()(texts)
    for got, want in zip(vectors, FakeEmbeddings().embed_documents(texts)):
        assert np.allclose(got, want)


def test_chroma_accepts_fake_embedding_function():
    client = chromadb.EphemeralClient()
    col = client.get_or_create_collection(
        name="p1b_fake_smoke", embedding_function=FakeEmbeddingFunction(),
        configuration={"hnsw": {"space": "cosine"}})
    col.add(ids=["w", "p"], documents=["battery warranty is 24 months", "pizza dough needs yeast"])
    res = col.query(query_texts=["how long is the battery warranty"], n_results=1)
    assert res["ids"][0] == ["w"]


def test_fake_chat_model_in_lcel_chain():
    prompt = ChatPromptTemplate.from_messages([("system", "Be brief."), ("human", "{q}")])
    chain = prompt | FakeChatModel(responses=["first", "second"]) | StrOutputParser()
    assert chain.invoke({"q": "a"}) == "first"
    assert chain.invoke({"q": "b"}) == "second"


def test_echo_model_returns_the_context_it_received():
    prompt = ChatPromptTemplate.from_messages(
        [("system", "Context: {context}"), ("human", "{question}")])
    chain = prompt | make_echo_chat_model() | StrOutputParser()
    out = chain.invoke({"context": "warranty is 24 months (v1)", "question": "How long?"})
    assert out.startswith("ECHO:") and "24 months (v1)" in out and "How long?" in out
