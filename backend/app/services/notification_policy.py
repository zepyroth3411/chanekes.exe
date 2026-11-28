"""Deterministic review priority; never chooses recipients or sends messages."""
from app.services.notification_context import LEVELS


def policy(context):
    priority = context["reported_severity"]
    if context["structural_bridge_count"] and LEVELS[priority] < LEVELS["high"]:
        priority = "high"
    if context["status"] == "resolved":
        priority = "low"
    return {"review_priority": priority, "requires_review": True,
            "delivery_allowed": False}
