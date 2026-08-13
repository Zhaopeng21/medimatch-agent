from fastapi import APIRouter, Query


router = APIRouter(
    prefix="/messages",
    tags=["messages"],
)


@router.get("")
def list_messages(
    limit: int = Query(default=10, ge=1, le=100),
) -> dict[str, int]:
    return {"limit": limit}
