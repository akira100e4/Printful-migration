# src/providers/printful/webhooks.py
import hashlib
import hmac
from typing import Dict, List, Any, Optional
import logging
from ...domain.models import ApiError, PrintfulApiException

logger = logging.getLogger(__name__)


class PrintfulWebhooks:
    """
    Gestione Webhook Printful v2
    
    Responsabilità:
    - Registrazione webhook endpoints
    - Gestione eventi Printful
    - Verifica firme webhook
    - CRUD operations su webhook
    """
    
    def __init__(self, api_client):
        self.client = api_client
        
        # Eventi supportati da Printful
        self.supported_events = {
            "order_created",
            "order_updated", 
            "order_failed",
            "shipment_created",
            "shipment_shipped",
            "order_canceled",
            "package_shipped",
            "package_returned"
        }
    
    async def create_webhook(self, 
                           url: str,
                           events: List[str],
                           secret: Optional[str] = None) -> Dict[str, Any]:
        """
        Crea nuovo webhook endpoint
        
        Args:
            url: URL endpoint per ricevere webhook
            events: Lista eventi da sottoscrivere
            secret: Segreto per verifica firma (opzionale)
            
        Returns:
            Webhook creato con ID
        """
        logger.info(f"Creating webhook: {url} for events {events}")
        
        try:
            # Valida eventi
            invalid_events = set(events) - self.supported_events
            if invalid_events:
                raise ValueError(f"Eventi non supportati: {invalid_events}")
            
            # Prepara payload
            webhook_data = {
                "url": url,
                "events": events
            }
            
            if secret:
                webhook_data["secret"] = secret
            
            # Crea webhook via v2 API
            response = await self.client.post_v2("webhooks", data=webhook_data)
            
            if "result" not in response:
                raise PrintfulApiException(ApiError(
                    code=0,
                    message="Risposta webhook creation non valida",
                    details=response
                ))
            
            result = response["result"]
            webhook_id = result.get("id")
            
            logger.info(f"✅ Webhook creato: ID {webhook_id}")
            return result
            
        except PrintfulApiException:
            raise
            
        except Exception as e:
            logger.error(f"Errore creazione webhook: {e}")
            raise PrintfulApiException(ApiError(
                code=0,
                message=f"Errore interno: {str(e)}"
            ))
    
    async def list_webhooks(self) -> List[Dict[str, Any]]:
        """
        Lista tutti i webhook registrati
        
        Returns:
            Lista webhook attivi
        """
        logger.debug("Listing webhooks")
        
        try:
            response = await self.client.get_v2("webhooks")
            
            return response.get("result", [])
            
        except Exception as e:
            logger.error(f"Errore lista webhook: {e}")
            raise PrintfulApiException(ApiError(
                code=0,
                message=f"Errore interno: {str(e)}"
            ))
    
    async def get_webhook(self, webhook_id: int) -> Dict[str, Any]:
        """
        Ottiene webhook specifico
        
        Args:
            webhook_id: ID del webhook
            
        Returns:
            Dettagli webhook
        """
        logger.debug(f"Getting webhook: {webhook_id}")
        
        try:
            response = await self.client.get_v2(f"webhooks/{webhook_id}")
            
            if "result" not in response:
                raise PrintfulApiException(ApiError(
                    code=404,
                    message=f"Webhook {webhook_id} non trovato"
                ))
            
            return response["result"]
            
        except PrintfulApiException:
            raise
            
        except Exception as e:
            logger.error(f"Errore get webhook {webhook_id}: {e}")
            raise PrintfulApiException(ApiError(
                code=0,
                message=f"Errore interno: {str(e)}"
            ))
    
    async def update_webhook(self, 
                           webhook_id: int,
                           url: Optional[str] = None,
                           events: Optional[List[str]] = None,
                           secret: Optional[str] = None) -> Dict[str, Any]:
        """
        Aggiorna webhook esistente
        
        Args:
            webhook_id: ID webhook da aggiornare
            url: Nuovo URL (opzionale)
            events: Nuovi eventi (opzionale) 
            secret: Nuovo secret (opzionale)
            
        Returns:
            Webhook aggiornato
        """
        logger.info(f"Updating webhook: {webhook_id}")
        
        try:
            # Prepara payload con solo campi specificati
            update_data = {}
            
            if url is not None:
                update_data["url"] = url
            
            if events is not None:
                # Valida eventi
                invalid_events = set(events) - self.supported_events
                if invalid_events:
                    raise ValueError(f"Eventi non supportati: {invalid_events}")
                update_data["events"] = events
            
            if secret is not None:
                update_data["secret"] = secret
            
            if not update_data:
                raise ValueError("Almeno un campo da aggiornare richiesto")
            
            # Aggiorna webhook
            response = await self.client.put_v2(f"webhooks/{webhook_id}", data=update_data)
            
            if "result" not in response:
                raise PrintfulApiException(ApiError(
                    code=0,
                    message="Risposta webhook update non valida"
                ))
            
            logger.info(f"✅ Webhook {webhook_id} aggiornato")
            return response["result"]
            
        except PrintfulApiException:
            raise
            
        except Exception as e:
            logger.error(f"Errore aggiornamento webhook {webhook_id}: {e}")
            raise PrintfulApiException(ApiError(
                code=0,
                message=f"Errore interno: {str(e)}"
            ))
    
    async def delete_webhook(self, webhook_id: int) -> bool:
        """
        Elimina webhook
        
        Args:
            webhook_id: ID webhook da eliminare
            
        Returns:
            True se eliminazione riuscita
        """
        logger.info(f"Deleting webhook: {webhook_id}")
        
        try:
            await self.client.delete_v2(f"webhooks/{webhook_id}")
            
            logger.info(f"✅ Webhook {webhook_id} eliminato")
            return True
            
        except PrintfulApiException:
            raise
            
        except Exception as e:
            logger.error(f"Errore eliminazione webhook {webhook_id}: {e}")
            raise PrintfulApiException(ApiError(
                code=0,
                message=f"Errore interno: {str(e)}"
            ))
    
    def verify_webhook_signature(self, 
                                payload: str,
                                signature: str,
                                secret: str) -> bool:
        """
        Verifica firma webhook per autenticità
        
        Args:
            payload: Payload raw della richiesta
            signature: Firma fornita nell'header
            secret: Secret condiviso per verifica
            
        Returns:
            True se firma valida
        """
        try:
            # Calcola firma attesa
            expected_signature = hmac.new(
                secret.encode('utf-8'),
                payload.encode('utf-8'),
                hashlib.sha256
            ).hexdigest()
            
            # Confronta firme in modo sicuro
            return hmac.compare_digest(signature, expected_signature)
            
        except Exception as e:
            logger.error(f"Errore verifica firma webhook: {e}")
            return False
    
    def parse_webhook_payload(self, payload: str) -> Dict[str, Any]:
        """
        Parse payload webhook in formato JSON
        
        Args:
            payload: Raw payload JSON
            
        Returns:
            Payload parsato
        """
        try:
            import json
            return json.loads(payload)
            
        except json.JSONDecodeError as e:
            logger.error(f"Errore parse webhook payload: {e}")
            raise ValueError(f"Payload JSON non valido: {e}")
    
    async def test_webhook(self, webhook_id: int) -> Dict[str, Any]:
        """
        Testa webhook inviando evento di test
        
        Args:
            webhook_id: ID webhook da testare
            
        Returns:
            Risultato test
        """
        logger.info(f"Testing webhook: {webhook_id}")
        
        try:
            # Printful API v2 potrebbe avere endpoint per test webhook
            # Se non disponibile, questo è un placeholder
            response = await self.client.post_v2(f"webhooks/{webhook_id}/test")
            
            return response.get("result", {"status": "test_sent"})
            
        except PrintfulApiException as e:
            if e.error.code == 404:
                # Endpoint test non disponibile
                logger.warning("Test webhook endpoint non disponibile")
                return {"status": "test_not_supported"}
            raise
            
        except Exception as e:
            logger.error(f"Errore test webhook {webhook_id}: {e}")
            raise PrintfulApiException(ApiError(
                code=0,
                message=f"Errore interno: {str(e)}"
            ))
    
    async def setup_standard_webhooks(self, 
                                    base_url: str,
                                    secret: str) -> Dict[str, Any]:
        """
        Setup webhook standard per OnlyOne
        
        Args:
            base_url: URL base dell'applicazione  
            secret: Secret condiviso
            
        Returns:
            Risultati setup
        """
        logger.info(f"Setting up standard webhooks for: {base_url}")
        
        # Eventi standard OnlyOne
        standard_webhooks = [
            {
                "endpoint": "/webhooks/printful/orders",
                "events": ["order_created", "order_updated", "order_failed", "order_canceled"]
            },
            {
                "endpoint": "/webhooks/printful/shipments", 
                "events": ["shipment_created", "shipment_shipped", "package_shipped"]
            }
        ]
        
        results = {}
        
        for webhook_config in standard_webhooks:
            try:
                endpoint = webhook_config["endpoint"]
                events = webhook_config["events"]
                full_url = f"{base_url.rstrip('/')}{endpoint}"
                
                # Crea webhook
                webhook = await self.create_webhook(full_url, events, secret)
                
                results[endpoint] = {
                    "status": "created",
                    "webhook_id": webhook.get("id"),
                    "url": full_url,
                    "events": events
                }
                
                logger.info(f"✅ Standard webhook creato: {endpoint}")
                
            except Exception as e:
                logger.error(f"Errore setup webhook {endpoint}: {e}")
                results[endpoint] = {
                    "status": "failed",
                    "error": str(e)
                }
        
        successful_webhooks = len([r for r in results.values() if r["status"] == "created"])
        total_webhooks = len(standard_webhooks)
        
        logger.info(f"Standard webhook setup: {successful_webhooks}/{total_webhooks} creati")
        
        return {
            "total_webhooks": total_webhooks,
            "successful_webhooks": successful_webhooks,
            "failed_webhooks": total_webhooks - successful_webhooks,
            "results": results
        }
    
    async def cleanup_old_webhooks(self, keep_pattern: Optional[str] = None) -> Dict[str, Any]:
        """
        Pulisce webhook vecchi o non utilizzati
        
        Args:
            keep_pattern: Pattern URL da mantenere (es. "onlyone.com")
            
        Returns:
            Risultato cleanup
        """
        logger.info("Cleaning up old webhooks")
        
        try:
            # Lista tutti i webhook
            webhooks = await self.list_webhooks()
            
            webhooks_to_delete = []
            webhooks_to_keep = []
            
            for webhook in webhooks:
                webhook_id = webhook.get("id")
                webhook_url = webhook.get("url", "")
                
                # Logica per determinare quali tenere
                should_keep = False
                
                if keep_pattern:
                    should_keep = keep_pattern in webhook_url
                
                # Altri criteri di cleanup possono essere aggiunti qui
                # es. webhook inattivi, URL non raggiungibili, etc.
                
                if should_keep:
                    webhooks_to_keep.append(webhook_id)
                else:
                    webhooks_to_delete.append(webhook_id)
            
            # Elimina webhook selezionati
            deletion_results = {}
            
            for webhook_id in webhooks_to_delete:
                try:
                    await self.delete_webhook(webhook_id)
                    deletion_results[webhook_id] = "deleted"
                    logger.info(f"🗑️ Webhook {webhook_id} eliminato")
                    
                except Exception as e:
                    deletion_results[webhook_id] = f"error: {str(e)}"
                    logger.error(f"Errore eliminazione webhook {webhook_id}: {e}")
            
            return {
                "total_webhooks": len(webhooks),
                "webhooks_deleted": len([r for r in deletion_results.values() if r == "deleted"]),
                "webhooks_kept": len(webhooks_to_keep),
                "deletion_results": deletion_results
            }
            
        except Exception as e:
            logger.error(f"Errore cleanup webhook: {e}")
            return {
                "error": str(e),
                "total_webhooks": 0,
                "webhooks_deleted": 0
            }
    
    def get_webhook_stats(self, webhooks: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Genera statistiche sui webhook
        
        Args:
            webhooks: Lista webhook da analizzare
            
        Returns:
            Statistiche
        """
        if not webhooks:
            return {
                "total_webhooks": 0,
                "by_status": {},
                "unique_urls": 0,
                "total_events": 0
            }
        
        stats = {
            "total_webhooks": len(webhooks),
            "by_status": {},
            "unique_urls": len(set(w.get("url", "") for w in webhooks)),
            "total_events": 0,
            "events_distribution": {}
        }
        
        for webhook in webhooks:
            # Status distribution
            status = webhook.get("status", "unknown")
            stats["by_status"][status] = stats["by_status"].get(status, 0) + 1
            
            # Events distribution
            events = webhook.get("events", [])
            stats["total_events"] += len(events)
            
            for event in events:
                stats["events_distribution"][event] = stats["events_distribution"].get(event, 0) + 1
        
        return stats