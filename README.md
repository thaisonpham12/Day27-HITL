# 🛡️ Day 27: Human-In-The-Loop (HITL) AI Agent Approval System

Hệ thống kiến trúc **Human-In-The-Loop (HITL)** ứng dụng **LangGraph**, **Pydantic** và **Streamlit** để kiểm soát và bảo đảm an toàn chính sách tín dụng đối với các đề xuất tự động từ AI Agent.

---

## 📁 Cấu Trúc Dự Án

```text
day27-hitl/
├── app.py              # Giao diện Streamlit Dashboard, Action Card & Human Approval Flow
├── graph.py            # GraphState, Agent Nodes, Confidence Routing, Interrupts & MemorySaver
├── models.py           # Schema AuditEntry định nghĩa bằng Pydantic BaseModel
├── audit_log.json      # File lưu trữ lịch sử kiểm toán (Audit Trail)
├── requirements.txt    # Danh sách các thư viện phụ thuộc
└── README.md           # Hướng dẫn cài đặt và sử dụng chi tiết
```

---

## ⚙️ 1. Cài Đặt Dependency

Cài đặt các gói phụ thuộc cần thiết bằng `pip`:

```bash
pip install -r requirements.txt
```

*Hoặc cài đặt trực tiếp:*
```bash
pip install langgraph langchain langchain-core streamlit pydantic
```

---

## 🚀 2. Cách Chạy LangGraph Workflow (Python Code / CLI)

Workflow sử dụng `MemorySaver()` để lưu trạng thái và `interrupt_before=["execute_high_risk_action"]` để dừng trước các node rủi ro cao.

### Ví dụ chạy luồng trong mã nguồn Python:

```python
from graph import build_graph
from langgraph.checkpoint.memory import MemorySaver

# 1. Khởi tạo graph với checkpointer
memory = MemorySaver()
graph = build_graph(checkpointer=memory)

# 2. Cấu hình thread_id cho phiên làm việc
config = {"configurable": {"thread_id": "session-101"}}

# 3. Kích hoạt Agent đánh giá khách hàng rủi ro cao (CUST-HIGH)
print("=== BƯỚC 1: AGENT REASONING ===")
events = list(graph.stream({"customer_id": "CUST-HIGH"}, config=config))

# 4. Kiểm tra trạng thái pending tại điểm dừng Interrupt
state = graph.get_state(config)
print("Next node chờ phê duyệt:", state.next)  # ('execute_high_risk_action',)
print("Đề xuất của Agent:", state.values["proposed_action"])
print("Độ tin cậy:", state.values["confidence_score"])
print("Lý do:", state.values["reasoning"])

# 5. Human Operator đưa ra quyết định (Approve / Reject / Edit)
print("\n=== BƯỚC 2: HUMAN REVIEW ===")
graph.update_state(
    config, 
    {
        "human_decision": "approve",       # 'approve' | 'reject' | 'edit'
        "reviewer_id": "operator_alpha"
    }
)

# 6. Resume Graph để thực thi và ghi nhận Audit Log
result = graph.invoke(None, config=config)
print("\n=== BƯỚC 3: KẾT QUẢ CUỐI CÙNG ===")
print("Execution Status:", result["execution_status"])
print("Final Action:", result["final_action"])
```

---

## 🖥️ 3. Cách Chạy Streamlit UI

Khởi chạy Dashboard phê duyệt trực quan bằng lệnh:

```bash
streamlit run app.py
```

Dashboard sẽ tự động mở trên trình duyệt tại địa chỉ: `http://localhost:8501`.

---

## 🎯 4. Confidence Threshold Đang Sử Dụng

- **Ngưỡng Confidence Threshold**: **`0.85` (85%)**
- **Quy tắc định tuyến (Routing)**:
  - Nếu `confidence_score >= 0.85` cho hành động rủi ro thấp (ví dụ: `send_email`) $\rightarrow$ **Auto-Execute** (Tự động thực thi an toàn).
  - Nếu `confidence_score < 0.85` (kể cả với hành động rủi ro thấp) $\rightarrow$ **Escalate to Human Review** (Ép buộc con người kiểm tra).

---

## ⚖️ 5. Hard Policy Rule (Chính Sách Bắt Buộc)

> [!IMPORTANT]
> **Hard Policy Override Rule**: 
> Bất kỳ đề xuất nào liên quan đến điều chỉnh tài chính hoặc tăng hạn mức tín dụng (`increase_credit_limit`) **LUÔN BẮT BUỘC HUMAN REVIEW**, bất kể `confidence_score` cao bao nhiêu (kể cả `0.99` hay `1.00`).
>
> **Confidence score cao KHÔNG có quyền bypass Hard Policy Rules.**

### Sơ đồ Logic Routing & Interrupt:

```mermaid
flowchart TD
    Start([Khách Hàng]) --> Eval[Node: evaluate_customer\nTính TOI & Churn Probability]
    Eval --> Route{Hàm: route_action}
    
    Route -->|increase_credit_limit\nRule 1: Hard Policy Override| Interrupt[⏸️ INTERRUPT TRƯỚC NODE\nexecute_high_risk_action]
    Route -->|send_email & Confidence >= 0.85\nRule 2: Auto-Execute| AutoNode[Node: execute_low_risk_action\nTự động thực thi]
    Route -->|Confidence < 0.85\nRule 3: Escalate| Interrupt
    
    Interrupt --> Reviewer{👤 Human Reviewer}
    Reviewer -->|✅ Approve| ExecHigh[Thực thi proposed_action]
    Reviewer -->|❌ Reject| AbortHigh[Hủy bỏ / Abort action]
    Reviewer -->|✏️ Edit| EditHigh[Thực thi modified_action]
    
    ExecHigh --> Audit[Ghi nhận AuditEntry vào audit_log.json]
    AbortHigh --> Audit
    EditHigh --> Audit
    
    AutoNode --> End([Kết Thúc])
    Audit --> End
```

---

## ✍️ 6. Hướng Dẫn Thao Tác: Approve, Reject & Edit

Trên giao diện **Streamlit Action Card**, khi Agent đề xuất một hành động rủi ro cao, hệ thống sẽ tạm dừng và cung cấp 3 nút bấm:

| Quyết Định | Thao Tác trên UI | Trạng Thái Cập Nhật | Hành Động Thực Tế |
| :--- | :--- | :--- | :--- |
| **✅ Approve** | Bấm nút **"✅ Approve"** | `human_decision = "approve"` | Thực thi chính xác `proposed_action` mà Agent đã đề xuất. |
| **❌ Reject** | Bấm nút **"❌ Reject"** | `human_decision = "reject"` | Hủy bỏ hoàn toàn hành động (`aborted`), không có can thiệp tài chính nào diễn ra. |
| **✏️ Edit** | Bấm nút **"✏️ Edit Proposed Action"**, điều chỉnh nội dung (ví dụ giảm hạn mức tín dụng) và bấm **"💾 Apply & Execute"** | `human_decision = "edit"`, `proposed_action = <giá trị mới>` | Thực thi hành động đã được Operator điều chỉnh phù hợp với chính sách rủi ro. |

---

## 📜 7. Lưu Trữ và Truy Vết Audit Log

Tất cả các quyết định quan trọng đều được ghi nhận tự động vào file:
📂 **[`audit_log.json`](file:///c:/Users/Acer/OneDrive%20-%20Hanoi%20University%20of%20Science%20and%20Technology/Documents/GitHub/Day27-HITL/audit_log.json)**

### Schema của mỗi bản ghi (`AuditEntry`):
```json
{
  "timestamp": "2026-08-29T11:31:24.900509",
  "agent_id": "churn-risk-agent",
  "action": "increase_credit_limit",
  "confidence": 0.96,
  "reviewer_id": "operator_01",
  "decision": "approve"
}
```

### Các thông tin kiểm toán được đảm bảo:
1. **Timestamp**: Thời điểm chính xác diễn ra phê duyệt.
2. **Agent ID**: Tên/Định danh của Agent đưa ra đề xuất.
3. **Action**: Hành động được đề xuất / hành động sau khi chỉnh sửa.
4. **Confidence**: Độ tin cậy của Agent lúc đưa ra quyết định.
5. **Reviewer ID**: Định danh người vận hành (Operator/Human Reviewer).
6. **Decision**: Quyết định cuối cùng (`approve`, `reject`, `edit`).

> [!TIP]
> Bạn có thể chuyển sang tab **"📜 Audit Trail Logs"** trên giao diện Streamlit để theo dõi bảng tổng hợp và thống kê trực quan toàn bộ lịch sử phê duyệt.
