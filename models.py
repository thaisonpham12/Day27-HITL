from datetime import datetime
from pydantic import BaseModel, Field


class AuditEntry(BaseModel):
    """
    Schema lưu trữ lịch sử audit trail (Human-in-the-loop).
    Ghi nhận đầy đủ thông tin:
    - Thời điểm (timestamp)
    - Agent đề xuất (agent_id)
    - Hành động đề xuất (action)
    - Độ tin cậy (confidence)
    - Người phê duyệt (reviewer_id)
    - Quyết định của người duyệt (decision)
    """
    timestamp: str = Field(
        default_factory=lambda: datetime.now().isoformat(),
        description="Thời điểm thực hiện phê duyệt / ghi nhận audit"
    )
    agent_id: str = Field(
        ..., 
        description="ID hoặc tên của Agent đề xuất action"
    )
    action: str = Field(
        ..., 
        description="Hành động được Agent đề xuất thực hiện"
    )
    confidence: float = Field(
        ..., 
        description="Điểm tin cậy (confidence score) của đề xuất"
    )
    reviewer_id: str = Field(
        ..., 
        description="ID hoặc tên của Human Reviewer"
    )
    decision: str = Field(
        ..., 
        description="Quyết định cuối cùng của Human (Approved / Rejected / Modified...)"
    )
