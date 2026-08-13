from fastapi import APIRouter, HTTPException, status


router = APIRouter(
    prefix="/sessions",
    tags=["sessions"],
)


@router.get("/{session_id}")
def get_session(session_id: str) -> dict[str, str]:
    if session_id != "demo-session":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found.",
        )

    return {
        "session_id": session_id,
        "message": "This is a temporary test session.",
    }
