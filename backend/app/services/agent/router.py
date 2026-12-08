"""Service and tool selection router with strict Pydantic input validation."""

from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from app.services.agent.intent import IntentCategory, IntentClassification
from app.services.tools.calculator import CalculatorError, CalculatorService


class ToolInputValidationError(ValueError):
    """Raised when a tool invocation fails schema or boundary validation."""


class SensitiveToolBlockedError(PermissionError):
    """Raised when an AI or untrusted request attempts to invoke a sensitive owner-only action."""


SENSITIVE_OWNER_ONLY_ACTIONS = frozenset(
    {
        "approve_tuition",
        "reject_tuition",
        "confirm_schedule",
        "cancel_schedule",
        "set_tuition_fee",
        "delete_memory",
        "edit_memory",
        "change_provider_config",
    }
)


class FormatHandoffSummaryInput(BaseModel):
    """Validated input schema for the non-sensitive handoff summary helper."""

    contact_name: str | None = Field(default=None, max_length=120)
    topic: str = Field(..., min_length=1, max_length=300)


class CalculateToolInput(BaseModel):
    """Validated input schema for the Calculator tool."""

    expression: str = Field(..., min_length=1, max_length=200)


@dataclass(frozen=True, slots=True)
class ServiceRoutePlan:
    """Selected backend service and prompt guidance for a classified intent."""

    service_name: str
    intent: IntentCategory
    requires_owner_approval: bool
    system_guidance: str


_ROUTE_CONFIG: dict[IntentCategory, tuple[str, str]] = {
    IntentCategory.GENERAL_CONVERSATION: (
        "general_conversation_service",
        "Have a warm, friendly, helpful conversation while staying transparent as an AI assistant.",
    ),
    IntentCategory.ACADEMIC_QUESTION: (
        "academic_support_service",
        "Provide clear, structured academic guidance for CSE, math, theory, or exam preparation.",
    ),
    IntentCategory.PROGRAMMING_HELP: (
        "programming_support_service",
        "Provide accurate, easy-to-follow programming help, debugging steps, and clean code examples.",
    ),
    IntentCategory.AI_ML_DL_QUESTION: (
        "ai_ml_dl_support_service",
        "Explain AI, machine learning, deep learning, or NLP concepts clearly with practical intuition.",
    ),
    IntentCategory.TUITION_INQUIRY: (
        "tuition_intake_service",
        "Politely collect tuition details (student name, class/level, subjects, preferred time, location, "
        "online/offline mode) one or two questions at a time. Never confirm or promise availability.",
    ),
    IntentCategory.TUITION_SCHEDULE_CHANGE: (
        "tuition_approval_gate_service",
        "Acknowledge the schedule-change request politely, ask for any missing time/date details, and "
        "state clearly that Vaiya must review and approve any schedule change before it is confirmed.",
    ),
    IntentCategory.TUITION_CANCELLATION: (
        "tuition_approval_gate_service",
        "Acknowledge the cancellation request politely and state clearly that Vaiya must review and confirm "
        "any cancellation before it takes effect.",
    ),
    IntentCategory.TUITION_FEE_INQUIRY: (
        "tuition_approval_gate_service",
        "Do NOT quote, negotiate, or confirm tuition fees. Explain politely that tuition fees are decided "
        "and confirmed directly by Vaiya after reviewing the inquiry.",
    ),
    IntentCategory.OWNER_RELATED_QUESTION: (
        "owner_info_service",
        "Answer respectfully about Abdullah Al Noman (always calling him 'Vaiya', never 'Sir'). "
        "Do not share private info not provided, and do not impersonate Vaiya.",
    ),
    IntentCategory.HUMAN_ASSISTANCE_REQUEST: (
        "human_handoff_service",
        "Let the contact know clearly that this request needs Vaiya's personal attention/review and is "
        "not yet confirmed.",
    ),
}


class AgentServiceRouter:
    """Selects an allowed service route and validates any tool invocation inputs."""

    @staticmethod
    def select_service(classification: IntentClassification) -> ServiceRoutePlan:
        """Map a classified intent to its dedicated backend service plan."""
        service_name, guidance = _ROUTE_CONFIG[classification.intent]
        return ServiceRoutePlan(
            service_name=service_name,
            intent=classification.intent,
            requires_owner_approval=classification.requires_owner_approval,
            system_guidance=guidance,
        )

    @staticmethod
    def validate_and_run_tool(tool_name: str, raw_args: dict[str, Any]) -> dict[str, Any]:
        """Validate tool arguments strictly and block any sensitive owner-only actions."""
        normalized = (tool_name or "").strip().lower()
        if not normalized:
            raise ToolInputValidationError("Tool name must not be empty.")

        if normalized in SENSITIVE_OWNER_ONLY_ACTIONS:
            raise SensitiveToolBlockedError(
                f"Action '{normalized}' requires authenticated owner approval and cannot be executed by AI."
            )

        if normalized == "calculate":
            try:
                parsed_calc = CalculateToolInput.model_validate(raw_args)
                calc_res = CalculatorService.calculate(parsed_calc.expression)
            except (ValidationError, CalculatorError) as exc:
                raise ToolInputValidationError(f"Invalid calculation input: {exc}") from exc
            return {
                "expression": calc_res.original_expression,
                "result": calc_res.result,
                "formatted_result": calc_res.formatted_result,
            }

        if normalized == "format_handoff_summary":
            try:
                parsed = FormatHandoffSummaryInput.model_validate(raw_args)
            except ValidationError as exc:
                raise ToolInputValidationError(f"Invalid tool input: {exc}") from exc
            who = parsed.contact_name.strip() if parsed.contact_name else "A contact"
            return {
                "status": "pending_owner_review",
                "summary": f"{who} requested owner review regarding: {parsed.topic.strip()}",
            }

        raise ToolInputValidationError(f"Unknown or unsupported tool '{normalized}'.")
