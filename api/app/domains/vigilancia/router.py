"""Router /vigilancia — fachada que agrega los sub-routers por dominio.

Historia: este archivo era un módulo de ~3.2k líneas con 68 endpoints
mezclados (ciudadano, ingest, staff, público). Se dividió en
`*_api.py` por recurso; paths y comportamiento no cambiaron.
"""

import logging

from fastapi import APIRouter

from app.domains.vigilancia.agent_api import router as agent_router
from app.domains.vigilancia.cameras_api import router as cameras_router
from app.domains.vigilancia.chat_api import router as chat_router
from app.domains.vigilancia.chat_evidence_api import router as chat_evidence_router
from app.domains.vigilancia.chat_otp_api import router as chat_otp_router
from app.domains.vigilancia.comms_api import router as comms_router
from app.domains.vigilancia.dashboard_api import router as dashboard_router
from app.domains.vigilancia.downloads_api import (
    public_router as downloads_public_router,
)
from app.domains.vigilancia.e2e_devices_api import router as e2e_devices_router
from app.domains.vigilancia.events_api import router as events_router
from app.domains.vigilancia.evidence_api import router as evidence_router
from app.domains.vigilancia.incidents_api import router as incidents_router
from app.domains.vigilancia.ingest_api import router as ingest_router
from app.domains.vigilancia.installers_api import router as installers_router
from app.domains.vigilancia.legal_api import public_router as legal_public_router
from app.domains.vigilancia.me_api import router as me_router
from app.domains.vigilancia.public_api import router as public_router
from app.domains.vigilancia.referrals_api import router as referrals_router
from app.domains.vigilancia.requests_api import router as requests_router
from app.domains.vigilancia.sites_api import router as sites_router
from app.domains.vigilancia.verifications_api import router as verifications_router

log = logging.getLogger(__name__)

router = APIRouter(prefix="/vigilancia", tags=["vigilancia"])

# El orden de inclusión define el orden de match — se respeta el
# orden original de grupos del archivo monolítico.
for _r in (
    sites_router,
    cameras_router,
    me_router,
    e2e_devices_router,
    events_router,
    ingest_router,
    incidents_router,
    dashboard_router,
    evidence_router,
    public_router,
    legal_public_router,
    downloads_public_router,
    comms_router,
    chat_router,
    chat_otp_router,
    chat_evidence_router,
    requests_router,
    verifications_router,
    agent_router,
    installers_router,
    referrals_router,
):
    router.include_router(_r)
