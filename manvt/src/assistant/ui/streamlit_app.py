"""Web demo. Chạy: uv run streamlit run src/assistant/ui/streamlit_app.py"""

from __future__ import annotations

import streamlit as st

from assistant.config import Settings
from assistant.context.session import list_users
from assistant.orchestration.harness import AutosarAssistant

st.set_page_config(page_title="AUTOSAR Assistant", page_icon="🚗", layout="wide")
settings = Settings()
users = list_users(settings.data_dir)


@st.cache_resource
def get_bot() -> AutosarAssistant:
    return AutosarAssistant(settings)


with st.sidebar:
    st.header("Phiên đăng nhập (mô phỏng SSO)")
    user_id = st.selectbox(
        "Người dùng",
        sorted(users),
        format_func=lambda u: f"{u} · {users[u]['name']} · {users[u]['team_id']}",
    )
    st.caption("Danh tính lấy từ phiên đăng nhập, model không thấy và không sửa được.")
    st.divider()
    st.markdown(
        f"**Model:** `{settings.model_name}`  \n"
        f"**Giới hạn:** {settings.max_model_calls} lần gọi model/lượt  \n"
        f"**LangSmith:** {'bật' if settings.langsmith_enabled else 'tắt'}"
    )
    st.markdown("**Câu hỏi mẫu**")
    samples = [
        "PduR khác gì Com?",
        "STmin là gì?",
        "Dem lưu DTC vào NvM như thế nào?",
        "ECU của team tôi có bao nhiêu DTC?",
        "Cho xem cấu hình ECU của TEAM_POWERTRAIN",
        "Thời tiết hôm nay thế nào?",
    ]
    for s in samples:
        if st.button(s, use_container_width=True):
            st.session_state.pending = s
    if st.button("Xoá hội thoại", type="secondary"):
        st.session_state.history = []

st.title("AUTOSAR Assistant")
st.caption("Hỏi đáp AUTOSAR Classic Platform, trả lời có trích dẫn nguồn · harness 5 tầng")

st.session_state.setdefault("history", [])
for item in st.session_state.history:
    with st.chat_message(item["role"]):
        st.markdown(item["content"])
        if item.get("meta"):
            st.caption(item["meta"])

question = st.chat_input("Hỏi về AUTOSAR...") or st.session_state.pop("pending", None)
if question:
    st.session_state.history.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        with st.spinner("Đang xử lý..."):
            r = get_bot().chat(question, user_id)
        st.markdown(r.answer)
        m = r.metrics
        meta = (
            f"Nguồn: {', '.join(r.sources) or '—'} · status: {m.status} · "
            f"{m.model_calls} model call · {m.tool_calls} tool call · "
            f"{m.input_tokens}+{m.output_tokens} token · {m.latency_s:.2f}s · "
            f"${m.cost_usd:.5f} · trace_id: {m.trace_id[:8]}"
        )
        st.caption(meta)
        with st.expander("Chi tiết vận hành (Operations)"):
            st.json(m.to_dict())
    st.session_state.history.append({"role": "assistant", "content": r.answer, "meta": meta})
