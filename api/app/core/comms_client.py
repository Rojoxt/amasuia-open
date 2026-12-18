"""Clientes M2M de shared services Tectopia: comms-gateway (mensajería)
y media-gateway (OCR/STT). Ambos con X-API-Key + tenant context
canónico ADR-0004 (X-Organization-ID / X-Product-ID / X-Request-ID)."""

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt

from app.config import settings
from app.core.tenant_headers import tenant_headers

_TIMEOUT = 8.0


class CommsGatewayError(Exception):
    pass


class CommsClient:
    def __init__(self) -> None:
        self.base = settings.comms_gateway_url.rstrip("/")
        self.api_key = settings.comms_gateway_api_key

    @retry(
        retry=retry_if_exception_type(httpx.HTTPError),
        stop=stop_after_attempt(2),
        reraise=True,
    )
    async def _req(
        self,
        method: str,
        path: str,
        payload: dict | None = None,
        timeout: float = _TIMEOUT,
    ) -> dict:
        # X-Request-ID por request — el placeholder del init se reemplaza.
        headers = tenant_headers(api_key=self.api_key)
        async with httpx.AsyncClient(timeout=timeout) as c:
            resp = await c.request(
                method, f"{self.base}{path}", json=payload, headers=headers
            )
        if resp.status_code >= 500:
            raise httpx.HTTPError(f"{resp.status_code}: {resp.text[:200]}")
        if resp.status_code >= 400:
            raise CommsGatewayError(f"{resp.status_code}: {resp.text[:200]}")
        return resp.json() if resp.content else {}

    async def send_sms(self, phone: str, text: str) -> dict:
        return await self._req(
            "POST",
            "/v1/send",
            {
                "recipient_phone": phone,
                "channel": "sms",
                "content_type": "text",
                "text": text,
                "use_case": "transactional",
            },
        )

    async def send_whatsapp(self, phone: str, text: str) -> dict:
        return await self._req(
            "POST",
            "/v1/send",
            {
                "recipient_phone": phone,
                "channel": "whatsapp",
                "profile_key": settings.comms_profile_key,
                "content_type": "text",
                "text": text,
                "use_case": "transactional",
            },
        )

    async def send_whatsapp_document(self,phone:str,url:str,folio:str)->dict:
        """Un solo intento. Un timeout no descarta aceptación por el proveedor."""
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            result=await client.post(f"{self.base}/v1/send",
                headers=tenant_headers(api_key=self.api_key),
                json={"recipient_phone":phone,"channel":"whatsapp",
                    "profile_key":settings.comms_profile_key,"content_type":"document",
                    "text":f"Borrador {folio}. Pendiente de revisión y presentación.",
                    "media":{"url":url,"filename":f"borrador-{folio}.pdf",
                             "mime_type":"application/pdf"},
                    "use_case":"transactional"})
        result.raise_for_status()
        return result.json()

    async def generate_otp(
        self, phone: str, channel: str = "sms", *, outbound: bool = False
    ) -> dict:
        """OTP-as-a-Service del gateway (T99/R42): channel=sms envía el
        código por SMS (el usuario lo teclea en la app); whatsapp devuelve
        wa.me con el código prellenado. Nunca guarda el código aquí —
        la verificación es `verify_otp` contra el session_id."""
        return await self._req(
            "POST",
            "/v1/otp/generate",
            {
                "phone_number": phone,
                "channel": channel,
                **({"mode": "outbound"} if outbound else {}),
                "use_case": "otp",
            },
        )

    async def quechua_transcribe(self, audio_b64: str, dialect: str = "quz") -> str:
        """STT quechua vía comms-gateway `/v1/quechua/transcribe`
        (R45/T106). Timeout amplio: la inferencia ONNX en el gateway
        puede tardar >8s en frío. Requiere scope `quechua:transcribe`
        en la API key — sin scope el gateway responde 403."""
        res = await self._req(
            "POST",
            "/v1/quechua/transcribe",
            {"audio_base64": audio_b64, "dialect": dialect},
            timeout=45.0,
        )
        text = str(res.get("text") or "").strip()
        if not text:
            raise CommsGatewayError("quechua transcribe vacío")
        return text

    async def quechua_translate(
        self, text: str, src_lang: str, tgt_lang: str
    ) -> str:
        """Traducción libre vía `/v1/quechua/translate`
        (scope `quechua:translate`). Códigos `xxx_Latn`
        (spa_Latn, quz_Latn, quy_Latn…)."""
        res = await self._req(
            "POST",
            "/v1/quechua/translate",
            {"text": text, "src_lang": src_lang, "tgt_lang": tgt_lang},
            timeout=30.0,
        )
        translated = str(res.get("translated_text") or "").strip()
        if not translated or translated.strip().casefold() == text.strip().casefold():
            raise CommsGatewayError("quechua translate vacío")
        return translated

    async def quechua_translate_es(self, text: str, src_dialect: str = "quz") -> str:
        """Traduce texto quechua → español vía `/v1/quechua/translate`
        (scope `quechua:translate`). El pipeline de reportes es
        monolingüe ES — la traducción es obligatoria para que el
        texto del inbound sea legible por operadores y dashboards."""
        return await self.quechua_translate(
            text, f"{src_dialect}_Latn", "spa_Latn"
        )

    async def quechua_synthesize(self, text: str, dialect: str = "quz") -> str:
        """TTS quechua vía `/v1/quechua/synthesize` → `media_url`
        presignada S3 lista para `POST /v1/send` con content_type
        'audio' (nota de voz WhatsApp). El texto de entrada debe ser
        ya en el dialecto objetivo — para responder en quechua a un
        reply en español hay que traducir primero (`quechua_translate`
        spa_Latn→quz_Latn)."""
        res = await self._req(
            "POST",
            "/v1/quechua/synthesize",
            {"text": text, "dialect": dialect, "format": "mp3"},
            timeout=45.0,
        )
        url = str(res.get("media_url") or "").strip()
        if not url:
            raise CommsGatewayError("quechua synthesize sin media_url")
        from app.domains.vigilancia.voice_media import whatsapp_mp3

        return await whatsapp_mp3(url)

    async def synthesize_spanish(self, text: str) -> str:
        result = await self._req(
            "POST",
            "/v1/voice/synthesize",
            {"text": text, "language": "es", "format": "mp3"},
            timeout=20,
        )
        url = result.get("media_url") or ""
        if not url.startswith("https://"):
            raise CommsGatewayError("Síntesis sin URL segura")
        return url

    async def send_whatsapp_audio(self, phone: str, media_url: str) -> dict:
        """Envía nota de voz WhatsApp con audio ya sintetizado
        (fase 2 — T107). Misma forma que send_whatsapp + media_url."""
        return await self._req(
            "POST",
            "/v1/send",
            {
                "recipient_phone": phone,
                "channel": "whatsapp",
                "profile_key": settings.comms_profile_key,
                "content_type": "audio",
                "media_url": media_url,
                "use_case": "transactional",
            },
        )

    async def verify_otp(self, session_id: str, code: str) -> dict:
        return await self._req(
            "POST",
            "/v1/otp/verify",
            {"session_id": session_id, "otp_code": code},
        )


def get_comms_client() -> CommsClient:
    return CommsClient()


class MediaGatewayError(Exception):
    pass


class MediaClient:
    """media-gateway (Tectopia): Lambda de procesadores multimedia —
    OCR de documentos (analyze_image), STT de audio (audio_stt), TTS.
    Contrato: POST {url} con {"action": ..., ...} + X-API-Key.
    Fail-soft en los callers: sin gateway configurado devuelve error
    claro y el flujo principal continúa sin el extra."""

    def __init__(self) -> None:
        self.base = (settings.media_gateway_url or "").rstrip("/")
        self.api_key = settings.media_gateway_api_key

    @property
    def configured(self) -> bool:
        return bool(self.base and settings.media_gateway_api_key)

    async def _action(self, action: str, payload: dict) -> dict:
        if not self.configured:
            raise MediaGatewayError("media-gateway no configurado")
        headers = tenant_headers(api_key=self.api_key)
        timeout = 100.0 if action == "transcribe_audio" else 30.0
        async with httpx.AsyncClient(timeout=timeout) as c:
            resp = await c.post(
                self.base, json={"action": action, **payload}, headers=headers
            )
        if resp.status_code >= 400:
            raise MediaGatewayError(f"{resp.status_code}: {resp.text[:200]}")
        return resp.json()

    @staticmethod
    def _res_text(res: dict) -> str:
        """media-gateway devuelve el texto en llaves distintas según el
        procesador, y `result` puede ser str o dict ({description,
        provider, …}) — sin esto caía el repr del dict completo."""
        for k in ("text", "transcript", "transcription", "analysis", "description"):
            if res.get(k):
                return str(res[k])
        r = res.get("result")
        if isinstance(r, dict):
            for k in ("description", "text", "transcript", "analysis"):
                if r.get(k):
                    return str(r[k])
            return ""
        return str(r or "")

    async def analyze_image(self, image_b64: str, prompt: str) -> str:
        """OCR/visión genérica — el prompt define qué extraer
        (p.ej. datos de un DNI para verificación L3)."""
        res = await self._action(
            "analyze_image",
            {"image_base64": image_b64, "prompt": prompt},
        )
        if not res.get("success", True):
            raise MediaGatewayError(str(res.get("error", "analyze_image falló")))
        return self._res_text(res)

    async def extract_document(self, doc_b64: str, filename: str) -> str:
        """Extracción de texto de documentos de oficina vía media-gateway
        (action `extract_document`): .docx/.xlsx/.txt/.csv/.md nativos,
        PDF e imágenes delegados a OCR (Textract). Devuelve texto plano
        truncado por el gateway (~50k chars)."""
        res = await self._action(
            "extract_document",
            {"file_base64": doc_b64, "filename": filename},
        )
        if not res.get("success", True):
            raise MediaGatewayError(str(res.get("error", "extract_document falló")))
        return self._res_text(res)

    async def transcribe_audio(
        self, audio_b64: str, filename: str | None, language: str = "es"
    ) -> str:
        """STT de nota de voz ciudadana (audio WhatsApp no es E2E —
        el gateway lo transcribe en cloud sin violar custodia)."""
        res = await self._action(
            "transcribe_audio",
            {
                "audio_base64": audio_b64,
                "filename": filename,
                "language": language,
            },
        )
        if not res.get("success", True):
            raise MediaGatewayError(str(res.get("error", "audio_stt falló")))
        return self._res_text(res)


def get_media_client() -> MediaClient:
    return MediaClient()
