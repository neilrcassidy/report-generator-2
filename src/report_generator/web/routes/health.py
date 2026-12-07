"""GET /healthz: lets the launcher tell whether this app is already running on the port."""

from fastapi import APIRouter

from report_generator import __version__

APP_ID = "report-generator"

router = APIRouter()


@router.get("/healthz", include_in_schema=False)
def healthz() -> dict[str, str]:
    return {"app": APP_ID, "version": __version__}
