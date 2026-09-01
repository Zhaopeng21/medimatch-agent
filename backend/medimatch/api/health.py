from fastapi import APIRouter, Depends

from medimatch.api.dependencies import get_api_version


router = APIRouter(tags=["system"])


@router.get("/health")
def health_check(
    api_version: str = Depends(get_api_version),
) -> dict[str, str]:
    return {
        "status": "ok",
        "api_version": api_version,
    }
