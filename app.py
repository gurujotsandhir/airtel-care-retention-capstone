import json
import streamlit as st
import numpy as np
import pandas as pd
from mock_llm import hash_embed, mock_answer, FALLBACK, REFUSAL
from guards import guard
from rag import SYSTEM_PROMPT

st.set_page_config(page_title="Airtel Care Desk", page_icon="📱")

@st.cache_resource
def load_rag_resource():
    df_kb = pd.read_csv("data/kb_articles.csv")
    art_chunks = []
    for _, r in df_kb.iterrows():
        art_chunks.append({
            "article_id": r["article_id"],
            "chunk_id": f"{r['article_id']}_full",
            "text": r["text"]
        })
    art_embeds = np.array([hash_embed(c["text"]) for c in art_chunks])
    
    with open("outputs/rag_choice.json") as f:
        rag_choice = json.load(f)
        
    return art_chunks, art_embeds, rag_choice

art_chunks, art_embeds, rag_choice = load_rag_resource()

st.title("Airtel Care Desk Assistant")

if "history" not in st.session_state:
    st.session_state.history = []

question = st.text_input("Ask the care desk", key="question")
ask_btn = st.button("Ask", key="ask")

if ask_btn and question:
    decision = guard(question)
    if decision != "allow":
        st.warning(f"Blocked: {decision}")
        st.session_state.history.append({"question": question, "status": f"Blocked: {decision}"})
    else:
        q_emb = hash_embed(question)
        sims = np.dot(art_embeds, q_emb)
        ranked = sorted(range(len(art_chunks)), key=lambda i: (-sims[i], i))
        
        top_sim = sims[ranked[0]]
        th = rag_choice.get("threshold", 0.30)
        k = rag_choice.get("k", 3)
        
        if top_sim < th:
            ans = FALLBACK
        else:
            top_k_idx = ranked[:k]
            fact_texts = [art_chunks[i]["text"] for i in top_k_idx]
            prompt = f"{SYSTEM_PROMPT}\nFACTS:\n" + "\n".join(fact_texts) + f"\nQUESTION: {question}"
            ans = mock_answer(prompt)
            
        if ans in [FALLBACK, REFUSAL]:
            st.error(ans)
            st.session_state.history.append({"question": question, "status": f"Error: {ans}"})
        else:
            st.success(ans)
            st.session_state.history.append({"question": question, "status": f"Success: {ans}"})

st.sidebar.title("Query History")
for item in st.session_state.history:
    st.sidebar.markdown(f"**Q:** {item['question']}\n\n**Status:** {item['status']}")
    st.sidebar.divider()
