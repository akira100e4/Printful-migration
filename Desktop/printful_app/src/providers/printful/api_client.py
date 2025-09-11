# src/providers/printful/api_client.py
import asyncio
import aiohttp
import json
import random
import time
from typing import Dict, Any, Optional, Union
import logging
from ...domain.models import ApiError, PrintfulApiException, RateLimitException

logger = logging.getLogger(__name__)


class PrintfulApiClient:
    """
    Client API unificato per Printful v1 e v2
    
    Gestisce:
    - Autenticazione con Bearer token
    - Header X-PF-Store-Id per token account-level
    - Retry logic con backoff exponenziale + jitter
    - Rate limiting sia v1 che v2
    - Logging strutturato
    - Proper session cleanup
    """
    
    def __init__(self,
                 api_token: str,
                 store_id: str = None,
                 max_retries: int = 5,
                 backoff_base_delay: float = 1.0,
                 backoff_max_delay: float = 60.0,
                 jitter_enabled: bool = True,
                 timeout_seconds: int = 30):
        
        self.api_token = api_token
        self.store_id = store_id
        self.max_retries = max_retries
        self.backoff_base_delay = backoff_base_delay
        self.backoff_max_delay = backoff_max_delay
        self.jitter_enabled = jitter_enabled
        self.timeout_seconds = timeout_seconds
        
        # URL base per le diverse versioni API
        self.v1_base_url = "https://api.printful.com"
        self.v2_base_url = "https://api.printful.com/v2"
        
        # Session HTTP riutilizzabile
        self._session = None
        self._session_closed = False
    
    async def __aenter__(self):
        """Async context manager entry"""
        await self._ensure_session()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit"""
        await self._close_session()
    
    async def _ensure_session(self):
        """Crea session HTTP se non esiste"""
        if self._session is None or self._session.closed:
            timeout = aiohttp.ClientTimeout(total=self.timeout_seconds)
            connector = aiohttp.TCPConnector(limit=10, limit_per_host=5)
            self._session = aiohttp.ClientSession(
                timeout=timeout,
                connector=connector
            )
            self._session_closed = False
            logger.debug("Nueva sessione HTTP creata")
    
    async def _close_session(self):
        """Chiude session HTTP con proper cleanup"""
        if self._session and not self._session.closed and not self._session_closed:
            try:
                await self._session.close()
                self._session_closed = True
                logger.debug("Sessione HTTP chiusa correttamente")
                
                # Aspetta un momento per permettere il cleanup completo
                await asyncio.sleep(0.1)
                
            except Exception as e:
                logger.warning(f"Errore chiusura sessione: {e}")
    
    def __del__(self):
        """Destructor per cleanup finale"""
        if hasattr(self, '_session') and self._session and not self._session_closed:
            logger.warning("Session non chiusa correttamente - forced cleanup")
            # Non possiamo chiamare async qui, ma almeno logghiamo
    
    def _get_headers(self, version: str = "v1") -> Dict[str, str]:
        """Costruisce header per la richiesta"""
        headers = {
            "Authorization": f"Bearer {self.api_token}",
            "Content-Type": "application/json",
            "User-Agent": "OnlyOne/1.0"
        }
        
        # Header store ID solo se specificato (token account-level)
        if self.store_id:
            headers["X-PF-Store-Id"] = str(self.store_id)
        
        return headers
    
    def _calculate_backoff_delay(self, attempt: int, retry_after: int = None) -> float:
        """Calcola delay per backoff exponenziale con jitter"""
        if retry_after:
            # Se API specifica Retry-After, usa quello come base
            base_delay = float(retry_after)
        else:
            # Backoff exponenziale standard
            base_delay = self.backoff_base_delay * (2 ** attempt)
        
        # Applica jitter per evitare thundering herd
        if self.jitter_enabled:
            jitter = random.uniform(0, base_delay * 0.1)
            base_delay += jitter
        
        # Rispetta il massimo delay
        return min(base_delay, self.backoff_max_delay)
    
    def _should_retry(self, status_code: int, attempt: int) -> bool:
        """Determina se la richiesta dovrebbe essere ritentata"""
        if attempt >= self.max_retries:
            return False
        
        # Retry per errori di rete e server
        retry_codes = {429, 500, 502, 503, 504}
        return status_code in retry_codes
    
    def _parse_rate_limit_headers(self, headers: Dict[str, str], version: str) -> Dict[str, Any]:
        """Parse header rate limit in base alla versione API"""
        rate_limit_info = {"version": version}
        
        if version == "v2":
            # API v2 ha header rate limit avanzati
            rate_limit_info.update({
                "limit": headers.get("X-RateLimit-Limit"),
                "remaining": headers.get("X-RateLimit-Remaining"), 
                "reset": headers.get("X-RateLimit-Reset"),
                "retry_after": headers.get("Retry-After")
            })
        else:
            # API v1 usa header standard
            rate_limit_info.update({
                "retry_after": headers.get("Retry-After")
            })
        
        return rate_limit_info
    
    async def _make_request(self,
                           method: str,
                           url: str,
                           version: str = "v1",
                           data: Dict[str, Any] = None,
                           params: Dict[str, Any] = None) -> Dict[str, Any]:
        """
        Effettua richiesta HTTP con retry logic
        
        Args:
            method: Metodo HTTP (GET, POST, PUT, DELETE)
            url: URL completo della richiesta
            version: Versione API (v1 o v2)
            data: Payload JSON per POST/PUT
            params: Query parameters per GET
            
        Returns:
            Response JSON parsato
            
        Raises:
            PrintfulApiException: Per errori API
            RateLimitException: Per rate limiting
        """
        await self._ensure_session()
        headers = self._get_headers(version)
        
        for attempt in range(self.max_retries + 1):
            try:
                logger.debug(f"API {version.upper()} {method} {url} (attempt {attempt + 1})")
                
                # Prepara parametri richiesta
                request_kwargs = {
                    "headers": headers,
                    "ssl": True
                }
                
                if data is not None:
                    request_kwargs["json"] = data
                if params is not None:
                    request_kwargs["params"] = params
                
                # Effettua richiesta
                async with self._session.request(method, url, **request_kwargs) as response:
                    # Log rate limit info
                    rate_limit_info = self._parse_rate_limit_headers(dict(response.headers), version)
                    logger.debug(f"Rate limit info: {rate_limit_info}")
                    
                    # Leggi response body
                    response_text = await response.text()
                    
                    # Log della risposta (limitato per privacy)
                    logger.debug(f"Response {response.status}: {response_text[:200]}..." if len(response_text) > 200 else f"Response {response.status}: {response_text}")
                    
                    # Gestione errori HTTP
                    if response.status == 429:
                        # Rate limiting
                        retry_after = int(response.headers.get("Retry-After", 60))
                        
                        if self._should_retry(response.status, attempt):
                            delay = self._calculate_backoff_delay(attempt, retry_after)
                            logger.warning(f"Rate limited. Retry in {delay:.1f}s (attempt {attempt + 1})")
                            await asyncio.sleep(delay)
                            continue
                        else:
                            error = ApiError(
                                code=response.status,
                                message="Rate limit exceeded",
                                retry_after=retry_after,
                                endpoint=url
                            )
                            raise RateLimitException(error)
                    
                    elif 400 <= response.status < 500:
                        # Errori client (non retry)
                        try:
                            error_data = json.loads(response_text)
                        except json.JSONDecodeError:
                            error_data = {"message": response_text}
                        
                        error = ApiError(
                            code=response.status,
                            message=error_data.get("error", error_data.get("message", "Client error")),
                            details=error_data,
                            endpoint=url
                        )
                        raise PrintfulApiException(error)
                    
                    elif 500 <= response.status < 600:
                        # Errori server (retry)
                        if self._should_retry(response.status, attempt):
                            delay = self._calculate_backoff_delay(attempt)
                            logger.warning(f"Server error {response.status}. Retry in {delay:.1f}s")
                            await asyncio.sleep(delay)
                            continue
                        else:
                            error = ApiError(
                                code=response.status,
                                message="Server error",
                                details={"response": response_text},
                                endpoint=url
                            )
                            raise PrintfulApiException(error)
                    
                    # Successo - parse JSON
                    if response_text:
                        try:
                            return json.loads(response_text)
                        except json.JSONDecodeError as e:
                            logger.error(f"Invalid JSON response: {response_text}")
                            raise PrintfulApiException(ApiError(
                                code=response.status,
                                message=f"Invalid JSON response: {str(e)}",
                                endpoint=url
                            ))
                    else:
                        return {}
            
            except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                # Errori di connessione/timeout
                if self._should_retry(0, attempt):
                    delay = self._calculate_backoff_delay(attempt)
                    logger.warning(f"Connection error: {e}. Retry in {delay:.1f}s")
                    await asyncio.sleep(delay)
                    continue
                else:
                    raise PrintfulApiException(ApiError(
                        code=0,
                        message=f"Connection error: {str(e)}",
                        endpoint=url
                    ))
        
        # Se arriviamo qui, tutti i tentativi sono falliti
        raise PrintfulApiException(ApiError(
            code=0,
            message="Max retries exceeded",
            endpoint=url
        ))
    
    # API v1 Methods
    async def get_v1(self, endpoint: str, params: Dict[str, Any] = None) -> Dict[str, Any]:
        """GET request API v1"""
        url = f"{self.v1_base_url}/{endpoint.lstrip('/')}"
        return await self._make_request("GET", url, "v1", params=params)
    
    async def post_v1(self, endpoint: str, data: Dict[str, Any] = None) -> Dict[str, Any]:
        """POST request API v1"""
        url = f"{self.v1_base_url}/{endpoint.lstrip('/')}"
        return await self._make_request("POST", url, "v1", data=data)
    
    async def put_v1(self, endpoint: str, data: Dict[str, Any] = None) -> Dict[str, Any]:
        """PUT request API v1"""
        url = f"{self.v1_base_url}/{endpoint.lstrip('/')}"
        return await self._make_request("PUT", url, "v1", data=data)
    
    async def delete_v1(self, endpoint: str) -> Dict[str, Any]:
        """DELETE request API v1"""
        url = f"{self.v1_base_url}/{endpoint.lstrip('/')}"
        return await self._make_request("DELETE", url, "v1")
    
    # API v2 Methods
    async def get_v2(self, endpoint: str, params: Dict[str, Any] = None) -> Dict[str, Any]:
        """GET request API v2"""
        url = f"{self.v2_base_url}/{endpoint.lstrip('/')}"
        return await self._make_request("GET", url, "v2", params=params)
    
    async def post_v2(self, endpoint: str, data: Dict[str, Any] = None) -> Dict[str, Any]:
        """POST request API v2"""
        url = f"{self.v2_base_url}/{endpoint.lstrip('/')}"
        return await self._make_request("POST", url, "v2", data=data)
    
    async def put_v2(self, endpoint: str, data: Dict[str, Any] = None) -> Dict[str, Any]:
        """PUT request API v2"""
        url = f"{self.v2_base_url}/{endpoint.lstrip('/')}"
        return await self._make_request("PUT", url, "v2", data=data)
    
    async def delete_v2(self, endpoint: str) -> Dict[str, Any]:
        """DELETE request API v2"""
        url = f"{self.v2_base_url}/{endpoint.lstrip('/')}"
        return await self._make_request("DELETE", url, "v2")
    
    # Utility Methods
    async def verify_connection(self) -> Dict[str, Any]:
        """Verifica connessione API e autorizzazione con endpoint semplice"""
        try:
            # Usa endpoint v1 più semplice che non richiede store permissions
            response = await self.get_v1("products", params={"limit": 1})
            logger.info("✅ Connessione API Printful verificata")
            return response
        except Exception as e:
            logger.error(f"❌ Verifica connessione API fallita: {e}")
            raise
    
    async def get_rate_limit_status(self) -> Dict[str, Any]:
        """Ottiene stato attuale rate limit (solo v2)"""
        try:
            # Fai una richiesta leggera per ottenere header rate limit
            await self.get_v2("catalog/categories", params={"limit": 1})
        except Exception:
            pass  # Ignora errori, ci interessano solo gli header
        
        # Questo è un placeholder - in realtà dovremmo memorizzare
        # gli ultimi header ricevuti
        return {"status": "Rate limit info disponibile solo dopo richieste v2"}
    
    async def close(self):
        """Chiude il client e libera risorse"""
        await self._close_session()
        logger.debug("PrintfulApiClient chiuso")