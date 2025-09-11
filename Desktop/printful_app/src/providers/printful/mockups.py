# src/providers/printful/mockups.py
import asyncio
from typing import Dict, List, Any, Optional
import logging
from ...domain.models import MockupStatus, ApiError, PrintfulApiException

logger = logging.getLogger(__name__)


class PrintfulMockups:
    """
    Gestione Mockup Generator Printful v2
    
    Responsabilità:
    - Creazione task mockup asincroni
    - Polling status task
    - Gestione timeout e retry
    - Download automatico risultati
    """
    
    def __init__(self, 
                 api_client,
                 timeout_seconds: int = 300,
                 poll_interval_seconds: int = 5,
                 max_concurrent_tasks: int = 3,
                 format: str = "jpg",
                 background_color: str = "ffffff"):
        
        self.client = api_client
        self.timeout_seconds = timeout_seconds
        self.poll_interval_seconds = poll_interval_seconds
        self.max_concurrent_tasks = max_concurrent_tasks
        self.format = format
        self.background_color = background_color
        
        # Tracking task attivi
        self._active_tasks: Dict[str, Dict[str, Any]] = {}
    
    async def create_task(self, 
                         catalog_product_id: int,
                         request_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Crea nuovo task mockup via API v2
        
        Args:
            catalog_product_id: ID prodotto nel catalog
            request_data: Payload richiesta mockup
            
        Returns:
            Risposta con task_key per polling
        """
        logger.info(f"Creating mockup task for catalog product {catalog_product_id}")
        
        try:
            # Merge con configurazioni default
            payload = {
                "format": self.format,
                "background_color": self.background_color,
                **request_data
            }
            
            # Valida payload
            self._validate_mockup_request(payload)
            
            # Crea task via v2 API
            response = await self.client.post_v2(
                f"mockup-generator/create-task/{catalog_product_id}",
                data=payload
            )
            
            if "result" not in response:
                raise PrintfulApiException(ApiError(
                    code=0,
                    message="Risposta create-task non valida",
                    details=response
                ))
            
            result = response["result"]
            task_key = result.get("task_key")
            
            if not task_key:
                raise PrintfulApiException(ApiError(
                    code=0,
                    message="task_key mancante nella risposta",
                    details=result
                ))
            
            # Registra task per tracking
            self._active_tasks[task_key] = {
                "catalog_product_id": catalog_product_id,
                "status": "pending",
                "created_at": asyncio.get_event_loop().time(),
                "request_data": request_data
            }
            
            logger.info(f"✅ Mockup task creato: {task_key}")
            return result
            
        except PrintfulApiException:
            raise
            
        except Exception as e:
            logger.error(f"Errore creazione mockup task: {e}")
            raise PrintfulApiException(ApiError(
                code=0,
                message=f"Errore interno: {str(e)}"
            ))
    
    async def get_task_status(self, task_key: str) -> Dict[str, Any]:
        """
        Ottiene status task mockup
        
        Args:
            task_key: Chiave task da controllare
            
        Returns:
            Status e risultati task
        """
        logger.debug(f"Checking mockup task status: {task_key}")
        
        try:
            response = await self.client.get_v2(
                "mockup-generator/task",
                params={"task_key": task_key}
            )
            
            if "result" not in response:
                raise PrintfulApiException(ApiError(
                    code=404,
                    message=f"Task {task_key} non trovato"
                ))
            
            result = response["result"]
            
            # Aggiorna tracking interno
            if task_key in self._active_tasks:
                self._active_tasks[task_key]["status"] = result.get("status", "unknown")
                self._active_tasks[task_key]["last_check"] = asyncio.get_event_loop().time()
            
            return result
            
        except PrintfulApiException:
            raise
            
        except Exception as e:
            logger.error(f"Errore check task status {task_key}: {e}")
            raise PrintfulApiException(ApiError(
                code=0,
                message=f"Errore interno: {str(e)}"
            ))
    
    async def wait_for_completion(self, 
                                task_key: str,
                                timeout_override: Optional[int] = None) -> Dict[str, Any]:
        """
        Attende completamento task con polling
        
        Args:
            task_key: Task da attendere
            timeout_override: Timeout personalizzato
            
        Returns:
            Risultato finale task
        """
        timeout = timeout_override or self.timeout_seconds
        start_time = asyncio.get_event_loop().time()
        
        logger.info(f"Waiting for mockup task completion: {task_key} (timeout: {timeout}s)")
        
        while True:
            try:
                # Check timeout
                elapsed = asyncio.get_event_loop().time() - start_time
                if elapsed > timeout:
                    logger.error(f"Timeout mockup task {task_key} dopo {elapsed:.1f}s")
                    raise PrintfulApiException(ApiError(
                        code=408,
                        message=f"Timeout task mockup dopo {elapsed:.1f}s"
                    ))
                
                # Poll status
                result = await self.get_task_status(task_key)
                status = result.get("status", "").lower()
                
                logger.debug(f"Task {task_key} status: {status}")
                
                # Check stati finali
                if status == "completed":
                    logger.info(f"✅ Mockup task {task_key} completato in {elapsed:.1f}s")
                    
                    # Rimuovi dal tracking
                    if task_key in self._active_tasks:
                        del self._active_tasks[task_key]
                    
                    return result
                
                elif status in ["failed", "cancelled"]:
                    error_msg = result.get("error", f"Task {status}")
                    logger.error(f"❌ Mockup task {task_key} fallito: {error_msg}")
                    
                    # Rimuovi dal tracking
                    if task_key in self._active_tasks:
                        del self._active_tasks[task_key]
                    
                    raise PrintfulApiException(ApiError(
                        code=400,
                        message=f"Task mockup fallito: {error_msg}",
                        details=result
                    ))
                
                elif status in ["pending", "processing"]:
                    # Task ancora in corso, continua polling
                    await asyncio.sleep(self.poll_interval_seconds)
                    continue
                
                else:
                    # Status sconosciuto
                    logger.warning(f"Status sconosciuto per task {task_key}: {status}")
                    await asyncio.sleep(self.poll_interval_seconds)
                    continue
                
            except PrintfulApiException:
                # Re-raise API exceptions
                raise
                
            except Exception as e:
                logger.error(f"Errore polling task {task_key}: {e}")
                # Non fallire immediatamente, riprova
                await asyncio.sleep(self.poll_interval_seconds)
                continue
    
    async def wait_for_multiple_tasks(self, 
                                    task_keys: List[str],
                                    return_on_first_error: bool = False) -> Dict[str, Dict[str, Any]]:
        """
        Attende completamento multipli task in parallelo
        
        Args:
            task_keys: Lista task da attendere
            return_on_first_error: Se terminare al primo errore
            
        Returns:
            Dict con risultati per ogni task
        """
        logger.info(f"Waiting for {len(task_keys)} mockup tasks")
        
        if not task_keys:
            return {}
        
        # Crea task asincroni per ogni mockup task
        async_tasks = []
        for task_key in task_keys:
            async_task = asyncio.create_task(
                self._wait_single_with_error_handling(task_key)
            )
            async_tasks.append(async_task)
        
        # Attendi tutti i task
        if return_on_first_error:
            # Termina al primo errore
            results = await asyncio.gather(*async_tasks)
        else:
            # Continua anche se alcuni falliscono
            results = await asyncio.gather(*async_tasks, return_exceptions=True)