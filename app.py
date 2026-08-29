import json
import os
import streamlit as st
from datetime import datetime
from typing import List, Dict, Any

from graph import build_graph, MOCK_CUSTOMER_PROFILES, CONFIDENCE_THRESHOLD, load_audit_logs
from models import AuditEntry
from langgraph.checkpoint.memory import MemorySaver


# ============================================================================
# STREAMLIT APP CONFIGURATION & STYLING
# ============================================================================
st.set_page_config(
    page_title="Human-In-The-Loop Approval Dashboard",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS cho giao diện hiện đại & Action Card
st.markdown("""
<style>
    .main-header {
        font-size: 2.2rem;
        font-weight: 700;
        color: #1E293B;
        margin-bottom: 0.2rem;
    }
    .sub-header {
        font-size: 1.05rem;
        color: #64748B;
        margin-bottom: 1.5rem;
    }
    .action-card {
        background: linear-gradient(135deg, #1E293B 0%, #0F172A 100%);
        border-radius: 12px;
        padding: 24px;
        color: #FFFFFF;
        box-shadow: 0 10px 25px -5px rgba(0, 0, 0, 0.2);
        margin-bottom: 20px;
        border-left: 6px solid #F59E0B;
    }
    .action-card-title {
        font-size: 1.25rem;
        font-weight: 700;
        color: #F8FAFC;
        margin-bottom: 12px;
    }
    .metric-badge {
        display: inline-block;
        padding: 4px 12px;
        border-radius: 9999px;
        font-weight: 600;
        font-size: 0.85rem;
    }
    .badge-high {
        background-color: #EF4444;
        color: white;
    }
    .badge-medium {
        background-color: #F59E0B;
        color: white;
    }
    .badge-success {
        background-color: #10B981;
        color: white;
    }
    .reasoning-box {
        background-color: rgba(255, 255, 255, 0.08);
        border-radius: 8px;
        padding: 12px 16px;
        margin-top: 12px;
        font-size: 0.95rem;
        line-height: 1.5;
        border-left: 3px solid #38BDF8;
    }
</style>
""", unsafe_allow_html=True)


# ============================================================================
# SESSION STATE INITIALIZATION
# ============================================================================
if "memory" not in st.session_state:
    st.session_state.memory = MemorySaver()

if "graph" not in st.session_state:
    st.session_state.graph = build_graph(checkpointer=st.session_state.memory)

if "thread_id" not in st.session_state:
    st.session_state.thread_id = "session-thread-001"

if "reviewer_name" not in st.session_state:
    st.session_state.reviewer_name = "operator_01"

if "last_execution_result" not in st.session_state:
    st.session_state.last_execution_result = None

config = {"configurable": {"thread_id": st.session_state.thread_id}}
graph = st.session_state.graph


# ============================================================================
# SIDEBAR CONTROLS
# ============================================================================
with st.sidebar:
    st.image("https://img.icons8.com/isometric/100/security-checked.png", width=64)
    st.markdown("### 🛡️ HITL Control Panel")
    st.markdown("Quản lý luồng phê duyệt và kiểm toán can thiệp con người.")
    
    st.markdown("---")
    st.markdown("#### 👤 Reviewer Profile")
    st.session_state.reviewer_name = st.text_input(
        "Operator ID / Name", 
        value=st.session_state.reviewer_name
    )
    
    st.markdown("---")
    st.markdown("#### ⚙️ Session Settings")
    st.text(f"Thread ID: {st.session_state.thread_id}")
    if st.button("🔄 Reset Thread / New Session"):
        st.session_state.thread_id = f"session-thread-{datetime.now().strftime('%H%M%S')}"
        st.session_state.last_execution_result = None
        st.rerun()

    st.markdown("---")
    st.markdown("#### 📋 Policy Rules")
    st.info(
        f"• **Rule 1 (Hard Override)**: `increase_credit_limit` luôn cần Human Approval.\n"
        f"• **Rule 2 (Auto-Execute)**: Confidence >= {CONFIDENCE_THRESHOLD:.0%} cho low-risk action.\n"
        f"• **Rule 3 (Escalate)**: Confidence < {CONFIDENCE_THRESHOLD:.0%} bắt buộc Human Review.\n"
        f"• **Audit Trail**: Mọi hành động đều được ghi vào `audit_log.json`."
    )


# ============================================================================
# MAIN CONTENT AREA
# ============================================================================
st.markdown('<div class="main-header">🛡️ Human-In-The-Loop Approval System</div>', unsafe_allow_html=True)
st.markdown(
    '<div class="sub-header">Hệ thống phê duyệt an toàn và ghi nhận Audit Trail theo tiêu chuẩn Enterprise.</div>',
    unsafe_allow_html=True
)

tab_workflow, tab_audit = st.tabs(["🚀 Workflow Execution & Review", "📜 Audit Trail Logs"])

with tab_workflow:
    # 1. Khởi chạy luồng đánh giá khách hàng
    col_cust, col_act = st.columns([2, 1])
    
    with col_cust:
        customer_options = list(MOCK_CUSTOMER_PROFILES.keys())
        selected_cust_id = st.selectbox(
            "Chọn Khách Hàng để Agent Phân Tích:",
            options=customer_options,
            format_func=lambda x: f"{x} - {MOCK_CUSTOMER_PROFILES[x]['name']} (TOI: ${MOCK_CUSTOMER_PROFILES[x]['toi']:,.0f}, Churn: {MOCK_CUSTOMER_PROFILES[x]['churn_prob']:.0%})"
        )
    
    with col_act:
        st.write("")
        st.write("")
        trigger_btn = st.button("⚡ Run Agent Evaluation", type="primary", use_container_width=True)

    if trigger_btn:
        st.session_state.last_execution_result = None
        with st.spinner("Agent đang phân tích TOI và Churn Probability..."):
            initial_input = {
                "customer_id": selected_cust_id,
                "reviewer_id": st.session_state.reviewer_name
            }
            # Thực thi graph cho đến khi gặp interrupt hoặc kết thúc
            res = graph.invoke(initial_input, config=config)
            st.session_state.last_execution_result = res
            st.rerun()

    st.markdown("---")

    # 2. Lấy trạng thái hiện tại của Graph qua graph.get_state(config)
    current_state = graph.get_state(config)
    state_values = current_state.values if current_state else {}
    next_nodes = current_state.next if current_state else ()

    # KIỂM TRA TRẠNG THÁI INTERRUPT (CHỜ PHÊ DUYỆT)
    if next_nodes and "execute_high_risk_action" in next_nodes:
        proposed_action = state_values.get("proposed_action", "N/A")
        confidence_score = state_values.get("confidence_score", 0.0)
        reasoning = state_values.get("reasoning", "Không có thông tin.")
        cust_id = state_values.get("customer_id", selected_cust_id)

        st.warning("⚠️ **YÊU CẦU PHÊ DUYỆT TỪ HUMAN OPERATOR (ACTION REQUIRED)**")
        
        # RENDER ACTION CARD
        st.markdown(f"""
        <div class="action-card">
            <div style="display: flex; justify-content: space-between; align-items: center;">
                <div class="action-card-title">📌 Action Review Card: <code>{cust_id}</code></div>
                <div>
                    <span class="metric-badge {'badge-high' if confidence_score >= 0.85 else 'badge-medium'}">
                        Confidence: {confidence_score:.2f}
                    </span>
                </div>
            </div>
            <div style="margin-top: 10px; font-size: 1.05rem;">
                <b>Proposed Action:</b> <code style="color: #FDE047; font-size: 1.1rem;">{proposed_action}</code>
            </div>
            <div class="reasoning-box">
                <b>💡 Agent Reasoning:</b><br/>
                {reasoning}
            </div>
        </div>
        """, unsafe_allow_html=True)

        # 3 NÚT BẤM: APPROVE, REJECT, EDIT
        st.markdown("#### ✍️ Quyết định của Reviewer:")
        col_app, col_rej, col_edit = st.columns(3)

        # 1. APPROVE
        with col_app:
            if st.button("✅ Approve", type="primary", use_container_width=True):
                # Cập nhật state với quyết định "approve" và reviewer_id
                graph.update_state(
                    config, 
                    {
                        "human_decision": "approve",
                        "reviewer_id": st.session_state.reviewer_name
                    }
                )
                # Resume execution -> execute_high_risk_action sẽ thực thi và tự động ghi AuditEntry
                final_res = graph.invoke(None, config=config)
                st.session_state.last_execution_result = final_res
                st.success(f"Đã duyệt và thực thi hành động '{proposed_action}' cho {cust_id}!")
                st.rerun()

        # 2. REJECT
        with col_rej:
            if st.button("❌ Reject", use_container_width=True):
                # Cập nhật state với quyết định "reject" và reviewer_id
                graph.update_state(
                    config, 
                    {
                        "human_decision": "reject",
                        "reviewer_id": st.session_state.reviewer_name
                    }
                )
                # Resume execution -> execute_high_risk_action sẽ hủy bỏ hành động và tự động ghi AuditEntry
                final_res = graph.invoke(None, config=config)
                st.session_state.last_execution_result = final_res
                st.error(f"Đã từ chối (abort) hành động '{proposed_action}' cho {cust_id}!")
                st.rerun()

        # 3. EDIT & APPROVE
        with col_edit:
            with st.popover("✏️ Edit Proposed Action", use_container_width=True):
                st.markdown("##### Chỉnh sửa đề xuất trước khi thực thi")
                edited_action_input = st.text_input(
                    "Modified Action:",
                    value=f"{proposed_action} (Modified Limit: $20,000,000)" if proposed_action == "increase_credit_limit" else f"{proposed_action}_custom"
                )
                
                if st.button("💾 Apply & Execute", type="primary", use_container_width=True):
                    # Cập nhật state với action đã chỉnh sửa, decision "edit" và reviewer_id
                    graph.update_state(
                        config, 
                        {
                            "proposed_action": edited_action_input,
                            "human_decision": "edit",
                            "reviewer_id": st.session_state.reviewer_name
                        }
                    )
                    # Resume execution -> execute_high_risk_action sẽ thực thi modified action và tự động ghi AuditEntry
                    final_res = graph.invoke(None, config=config)
                    st.session_state.last_execution_result = final_res
                    st.info(f"Đã chỉnh sửa và thực thi '{edited_action_input}' cho {cust_id}!")
                    st.rerun()

    elif state_values:
        # Trường hợp graph đã hoàn thành (Auto-executed hoặc đã hoàn tất review)
        cust_id = state_values.get("customer_id", "N/A")
        action = state_values.get("final_action", state_values.get("proposed_action", "N/A"))
        confidence = state_values.get("confidence_score", 0.0)
        decision = state_values.get("human_decision", "N/A")
        status = state_values.get("execution_status", "completed")
        
        if decision == "auto_approved":
            st.success("✅ **HÀNH ĐỘNG ĐÃ ĐƯỢC TỰ ĐỘNG THỰC THI (AUTO-EXECUTED)**")
            st.markdown(f"""
            - **Customer ID**: `{cust_id}`
            - **Action**: `{action}`
            - **Confidence Score**: `{confidence:.2f}` (>= {CONFIDENCE_THRESHOLD:.2f})
            - **Status**: Tự động thực thi an toàn theo Rule 2.
            """)
        elif "reject" in str(decision).lower():
            st.error("🚫 **HÀNH ĐỘNG ĐÃ BỊ TỪ CHỐI (ABORTED)**")
            st.markdown(f"""
            - **Customer ID**: `{cust_id}`
            - **Proposed Action (Aborted)**: `{state_values.get('proposed_action')}`
            - **Reviewer**: `{state_values.get('reviewer_id', st.session_state.reviewer_name)}`
            - **Decision**: `reject`
            - **Status**: Hành động không được phép thực thi.
            """)
        else:
            st.success("🏁 **QUY TRÌNH ĐÃ HOÀN TẤT THÀNH CÔNG**")
            st.markdown(f"""
            - **Customer ID**: `{cust_id}`
            - **Final Action Executed**: `{action}`
            - **Decision**: `{decision}`
            - **Execution Status**: `{status}`
            - **Reviewer**: `{state_values.get('reviewer_id', st.session_state.reviewer_name)}`
            """)

    else:
        st.info("👈 Chọn một khách hàng ở trên và bấm **'Run Agent Evaluation'** để bắt đầu quy trình.")


# ============================================================================
# AUDIT TRAIL LOGS TAB
# ============================================================================
with tab_audit:
    st.markdown("### 📜 Lịch Sử Audit Trail (Human-In-The-Loop)")
    st.caption("Ghi nhận toàn bộ quyết định, reviewer ID, timestamp và confidence score vào `audit_log.json`.")
    
    logs = load_audit_logs()
    
    col_stat1, col_stat2, col_stat3 = st.columns(3)
    with col_stat1:
        st.metric("Tổng số lượt Audit Log", len(logs))
    with col_stat2:
        approved_cnt = sum(1 for log in logs if str(log.get("decision", "")).lower() == "approve")
        st.metric("Số lượt Approved", approved_cnt)
    with col_stat3:
        rejected_cnt = sum(1 for log in logs if str(log.get("decision", "")).lower() == "reject")
        st.metric("Số lượt Rejected", rejected_cnt)

    st.markdown("---")
    
    if logs:
        # Đảo thứ tự để hiển thị bản ghi mới nhất lên đầu
        display_logs = list(reversed(logs))
        st.dataframe(
            display_logs,
            use_container_width=True,
            column_config={
                "timestamp": st.column_config.DatetimeColumn("Thời Điểm", format="YYYY-MM-DD HH:mm:ss"),
                "agent_id": "Agent ID",
                "action": "Hành Động",
                "confidence": st.column_config.NumberColumn("Độ Tin Cậy", format="%.2f"),
                "reviewer_id": "Reviewer ID",
                "decision": "Quyết Định (Decision)"
            }
        )
    else:
        st.info("Chưa có bản ghi audit nào trong `audit_log.json`.")
