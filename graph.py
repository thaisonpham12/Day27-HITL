import json
import os
from datetime import datetime
from typing import Optional, TypedDict, Dict, Any, List
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import MemorySaver
from models import AuditEntry

AUDIT_LOG_FILE = os.path.join(os.path.dirname(__file__), "audit_log.json")


def load_audit_logs() -> List[Dict[str, Any]]:
    """Đọc toàn bộ lịch sử từ file audit_log.json."""
    if os.path.exists(AUDIT_LOG_FILE):
        try:
            with open(AUDIT_LOG_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []
    return []


def append_audit_log(entry: AuditEntry) -> None:
    """Ghi thêm một bản ghi AuditEntry vào file audit_log.json."""
    logs = load_audit_logs()
    logs.append(entry.model_dump())
    with open(AUDIT_LOG_FILE, "w", encoding="utf-8") as f:
        json.dump(logs, f, ensure_ascii=False, indent=2)


class GraphState(TypedDict, total=False):
    """
    Persistent state cho LangGraph workflow:
    - customer_id: Định danh khách hàng
    - proposed_action: Hành động mà Agent đề xuất (hoặc Operator đã chỉnh sửa)
    - confidence_score: Điểm tin cậy của Agent đối với đề xuất (0.0 - 1.0)
    - reasoning: Lý do / giải thích của Agent cho đề xuất
    - human_decision: Quyết định của Human Reviewer ('approve', 'reject', 'edit', None)
    - reviewer_id: Định danh của Human Reviewer
    - execution_status: Trạng thái thực thi ('executed', 'aborted', 'executed_modified')
    - final_action: Hành động thực tế đã được thực thi
    """
    customer_id: str
    proposed_action: str
    confidence_score: float
    reasoning: str
    human_decision: Optional[str]
    reviewer_id: Optional[str]
    execution_status: Optional[str]
    final_action: Optional[str]


# Dữ liệu khách hàng giả lập (Mock Database) phục vụ Agent Reasoning
MOCK_CUSTOMER_PROFILES: Dict[str, Dict[str, Any]] = {
    "CUST-001": {"name": "Nguyễn Văn A", "toi": 150000.0, "churn_prob": 0.82, "risk_level": "high"},
    "CUST-002": {"name": "Trần Thị B", "toi": 35000.0, "churn_prob": 0.20, "risk_level": "low"},
    "CUST-HIGH": {"name": "Lê Văn VIP", "toi": 250000.0, "churn_prob": 0.88, "risk_level": "high"},
    "CUST-LOW": {"name": "Phạm Thị C", "toi": 20000.0, "churn_prob": 0.15, "risk_level": "low"},
    "CUST-UNCERTAIN": {"name": "Hoàng Văn D", "toi": 45000.0, "churn_prob": 0.45, "risk_level": "low", "confidence_override": 0.75},
}

# Ngưỡng tin cậy tối thiểu để Auto-Execute
CONFIDENCE_THRESHOLD = 0.85


def evaluate_customer(state: GraphState) -> dict:
    """
    Node: evaluate_customer
    Agent phân tích Total Operating Income (TOI) và Churn Probability để đưa ra:
    - proposed_action: 'send_email' (low-risk) hoặc 'increase_credit_limit' (high-risk/high churn)
    - confidence_score: trong khoảng 0.0 -> 1.0
    - reasoning: giải thích lý do cho đề xuất
    """
    # Nếu input state đã được cung cấp sẵn proposed_action và confidence_score (test input / custom input)
    if state.get("proposed_action"):
        return {
            "proposed_action": state["proposed_action"],
            "confidence_score": state.get("confidence_score", 0.90),
            "reasoning": state.get("reasoning", "Agent đề xuất hành động theo yêu cầu."),
            "human_decision": None
        }

    customer_id = state.get("customer_id", "CUST-001")
    profile = MOCK_CUSTOMER_PROFILES.get(
        customer_id, 
        {"name": f"Customer {customer_id}", "toi": 50000.0, "churn_prob": 0.40, "risk_level": "low"}
    )
    
    toi = profile["toi"]
    churn_prob = profile["churn_prob"]
    
    if churn_prob >= 0.5 or profile.get("risk_level") == "high":
        proposed_action = "increase_credit_limit"
        confidence_score = profile.get("confidence_override", 0.96)
        reasoning = (
            f"Customer {customer_id} (TOI: ${toi:,.0f}, Churn Prob: {churn_prob:.0%}) has high churn probability "
            f"and high value. Proposing increasing the credit limit to improve customer retention."
        )
    else:
        proposed_action = "send_email"
        confidence_score = profile.get("confidence_override", 0.92)
        reasoning = (
            f"Customer {customer_id} (TOI: ${toi:,.0f}, Churn Prob: {churn_prob:.0%}) has moderate/low churn probability "
            f"and no high-risk financial action is required. Sending promotional/retention email."
        )

    return {
        "proposed_action": proposed_action,
        "confidence_score": confidence_score,
        "reasoning": reasoning,
        "human_decision": None
    }


def route_action(state: GraphState) -> str:
    """
    Conditional Routing function dựa trên 3 rules:
    
    1. Rule 1 - Policy Override:
       Nếu proposed_action liên quan đến 'increase_credit_limit' (hoặc đã có human_decision) -> 'execute_high_risk_action'
       Bất kể confidence_score cao bao nhiêu (kể cả 0.99), vẫn bắt buộc Human Review.
       
    2. Rule 2 - Auto-Execute:
       Nếu confidence_score >= 0.85 và action là low-risk ('send_email') -> 'execute_low_risk_action'.
       
    3. Rule 3 - Escalate / Suggest:
       Nếu confidence_score < 0.85 (mặc dù action là low-risk) -> 'execute_high_risk_action' để ép buộc Human Review.
    """
    action = str(state.get("proposed_action", "")).lower()
    confidence = state.get("confidence_score", 0.0)
    decision = state.get("human_decision")

    # Nếu đã có quyết định của Human hoặc hành động rủi ro cao -> Chuyển vào execute_high_risk_action
    if decision is not None or "increase_credit_limit" in action or "credit_limit" in action:
        return "execute_high_risk_action"

    # Rule 2: Auto-Execute
    if confidence >= CONFIDENCE_THRESHOLD:
        return "execute_low_risk_action"

    # Rule 3: Escalate
    return "execute_high_risk_action"


def execute_low_risk_action(state: GraphState) -> dict:
    """
    Node thực thi hành động rủi ro thấp tự động (Auto-Execute).
    """
    action = state.get("proposed_action", "send_email")
    return {
        "human_decision": "auto_approved",
        "execution_status": "executed_automatically",
        "final_action": action
    }


def execute_high_risk_action(state: GraphState) -> dict:
    """
    Node thực thi hành động rủi ro cao sau khi nhận quyết định từ Human Operator:
    
    - Approve: Cho phép thực hiện proposed_action (ví dụ: increase_credit_limit).
    - Reject: Hủy bỏ proposed_action (abort action), không thực thi.
    - Edit: Thực hiện action sau khi đã được human operator chỉnh sửa.
    
    * Luôn tạo một AuditEntry và lưu vào audit_log.json để đảm bảo truy vết toàn diện.
    """
    raw_decision = state.get("human_decision", "approve")
    decision_str = str(raw_decision).strip() if raw_decision else "approve"
    decision_lower = decision_str.lower()
    
    customer_id = state.get("customer_id", "UNKNOWN")
    proposed_action = state.get("proposed_action", "increase_credit_limit")
    confidence = state.get("confidence_score", 0.0)
    reviewer_id = state.get("reviewer_id", "operator_01")
    
    execution_status = ""
    final_action = ""
    
    # 1. Kiểm tra quyết định Approve
    if "approve" in decision_lower:
        execution_status = "executed"
        final_action = proposed_action
        print(f"[AUDIT - APPROVED] Executed '{proposed_action}' for customer {customer_id}")

    # 2. Kiểm tra quyết định Reject
    elif "reject" in decision_lower:
        execution_status = "aborted"
        final_action = "none (action aborted by operator)"
        print(f"[AUDIT - REJECTED] Aborted '{proposed_action}' for customer {customer_id}")

    # 3. Kiểm tra quyết định Edit
    elif "edit" in decision_lower or "modify" in decision_lower:
        execution_status = "executed_modified"
        final_action = proposed_action
        print(f"[AUDIT - EDITED] Executed modified action '{proposed_action}' for customer {customer_id}")

    else:
        execution_status = f"executed_{decision_lower}"
        final_action = proposed_action

    # Khởi tạo AuditEntry và append vào file audit_log.json
    audit_entry = AuditEntry(
        timestamp=datetime.now().isoformat(),
        agent_id="churn-risk-agent",
        action=proposed_action,
        confidence=confidence,
        reviewer_id=reviewer_id,
        decision=decision_str
    )
    append_audit_log(audit_entry)

    return {
        "human_decision": decision_str,
        "execution_status": execution_status,
        "final_action": final_action
    }


# ============================================================================
# XÂY DỰNG VÀ COMPILE GRAPH VỚI INTERRUPTS & MEMORYSAVER
# ============================================================================

memory = MemorySaver()
builder = StateGraph(GraphState)

builder.add_node("evaluate_customer", evaluate_customer)
builder.add_node("execute_low_risk_action", execute_low_risk_action)
builder.add_node("execute_high_risk_action", execute_high_risk_action)

builder.add_edge(START, "evaluate_customer")
builder.add_conditional_edges(
    "evaluate_customer",
    route_action,
    {
        "execute_low_risk_action": "execute_low_risk_action",
        "execute_high_risk_action": "execute_high_risk_action",
    }
)
builder.add_edge("execute_low_risk_action", END)
builder.add_edge("execute_high_risk_action", END)

graph = builder.compile(
    checkpointer=memory,
    interrupt_before=["execute_high_risk_action"]
)


def build_graph(checkpointer: Optional[MemorySaver] = None):
    """
    Factory function tạo graph instance với checkpointer tùy chỉnh.
    """
    chk = checkpointer if checkpointer is not None else MemorySaver()
    return builder.compile(
        checkpointer=chk,
        interrupt_before=["execute_high_risk_action"]
    )
