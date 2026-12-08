"""Chat test endpoint for verifying AI routing, intent orchestration, and safety checks."""

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.schemas.chat import ChatTestRequest, ChatTestResponse
from app.services.agent import AgentServiceRouter, IntentClassifier, SafetyApprovalGuard
from app.services.ai import AIProviderService
from app.services.chat_service import AssistantChatService
from app.services.personality import build_system_prompt
from app.utils.language import detect_language, normalize_language_hint

router = APIRouter(prefix="/api/chat", tags=["Chat"])


def get_ai_service(settings: Settings = Depends(get_settings)) -> AIProviderService:
    """Dependency that constructs AIProviderService from .env settings."""
    return AIProviderService.from_settings(settings)


@router.post(
    "/test/",
    response_model=ChatTestResponse,
    responses={
        503: {
            "model": ChatTestResponse,
            "description": "All configured AI providers failed or are unconfigured.",
        }
    },
    summary="Test AI provider chat completion",
    description=(
        "Sends a test message through intent classification, service routing, AI inference, "
        "and backend safety checks. When whatsapp_number is supplied, runs the full 9-step stateful flow."
    ),
)
async def test_chat(
    payload: ChatTestRequest,
    response: Response,
    db: Session = Depends(get_db),
    ai_service: AIProviderService = Depends(get_ai_service),
) -> ChatTestResponse:
    """Run a test prompt through the agent pipeline."""
    if payload.whatsapp_number and payload.whatsapp_number.strip():
        chat_service = AssistantChatService(ai_service)
        result = await chat_service.handle_contact_message(
            db,
            whatsapp_number=payload.whatsapp_number,
            message=payload.message,
            contact_name=payload.contact_name,
            language_hint=payload.language,
            provider_override=payload.provider,
            model_override=payload.model,
        )
        if not result.success:
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return ChatTestResponse(
            success=result.success,
            response=result.response,
            provider=result.provider,
            model=result.model,
            language=result.language,
            greeting_sent=result.greeting_sent,
            intent=result.intent,
            selected_service=result.selected_service,
            requires_owner_approval=result.requires_owner_approval,
            safety_blocked=result.safety_blocked,
            fallback_used=result.fallback_used,
            error=result.error,
            tuition_request_id=result.tuition_request_id,
            tuition_status=result.tuition_status,
            missing_fields=result.missing_fields,
        )

    detected_language = normalize_language_hint(payload.language) or detect_language(payload.message)
    classification = IntentClassifier.classify(payload.message)
    route_plan = AgentServiceRouter.select_service(classification)
    system_prompt = build_system_prompt(
        language=detected_language,
        greeting_already_handled=False,
        service_guidance=route_plan.system_guidance,
    )
    outcome = await ai_service.generate_reply(
        message=payload.message,
        language=detected_language,
        provider_override=payload.provider,
        model_override=payload.model,
        system_prompt_override=system_prompt,
    )

    if not outcome.success:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return ChatTestResponse(
            success=False,
            response=outcome.response,
            provider=outcome.provider,
            model=outcome.model,
            language=detected_language,
            greeting_sent=False,
            intent=classification.intent,
            selected_service=route_plan.service_name,
            requires_owner_approval=route_plan.requires_owner_approval,
            safety_blocked=False,
            fallback_used=outcome.fallback_used,
            error=outcome.error,
        )

    safety_result = SafetyApprovalGuard.enforce(
        incoming_message=payload.message,
        raw_ai_response=outcome.response,
        classification=classification,
        language=detected_language,
    )

    return ChatTestResponse(
        success=True,
        response=safety_result.safe_response,
        provider=outcome.provider,
        model=outcome.model,
        language=detected_language,
        greeting_sent=False,
        intent=classification.intent,
        selected_service=route_plan.service_name,
        requires_owner_approval=route_plan.requires_owner_approval,
        safety_blocked=safety_result.blocked_autonomous_commitment or safety_result.impersonation_blocked,
        fallback_used=outcome.fallback_used,
        error=None,
    )
