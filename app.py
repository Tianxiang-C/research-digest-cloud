"""Local-only AI paper reader: `streamlit run app.py`."""
from __future__ import annotations

import streamlit as st
from dotenv import load_dotenv

from digest.ai import answer
from digest.citation import apa7
from digest.state import load_state

load_dotenv()
st.set_page_config(page_title="个人学术文献阅读器", page_icon="📚", layout="wide")
st.title("📚 个人学术文献阅读器")
st.caption("仅在本地运行。依据已存储的标题和摘要回答问题；没有全文时不推断全文内容。")
state = load_state()
papers = {key: record for key, record in state.get("papers", {}).items()
          if record.get("paper", {}).get("record_type") != "citation_growth"}
if not papers:
    st.info("尚无文献。先运行 python -m digest --mode scan。")
    st.stop()
keys = sorted(papers, key=lambda k: papers[k]["paper"].get("publication_date", ""), reverse=True)
selected = st.selectbox("选择文献", keys, format_func=lambda k: papers[k]["paper"]["title"])
paper = papers[selected]["paper"]
left, right = st.columns([1, 1])
with left:
    st.subheader(paper["title"])
    st.write("**期刊：**", paper.get("journal") or "未知", " **年份：**", paper.get("year") or "未知")
    st.write("**APA 7：**", apa7(paper))
    if paper.get("doi"):
        st.link_button("打开 DOI", "https://doi.org/" + paper["doi"])
    st.subheader("原始摘要")
    st.write(paper.get("abstract") or "暂无摘要：问答仅限标题级信息。")
with right:
    st.subheader("与 AI 继续讨论")
    if st.session_state.get("paper_id") != selected:
        st.session_state.paper_id = selected
        st.session_state.messages = []
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.write(msg["content"])
    if question := st.chat_input("例如：它采用了怎样的研究设计？"):
        previous = list(st.session_state.messages)
        st.session_state.messages.append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.write(question)
        with st.chat_message("assistant"):
            try:
                reply = answer(paper, question, previous)
            except Exception as exc:
                st.error(f"AI 调用失败：{exc}")
            else:
                st.write(reply)
                st.session_state.messages.append({"role": "assistant", "content": reply})
