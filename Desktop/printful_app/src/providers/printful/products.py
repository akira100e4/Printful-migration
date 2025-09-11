# src/providers/printful/products.py
from typing import Dict, List, Any, Optional
import logging
from ...domain.models import ApiError, PrintfulApiException

logger = logging.getLogger(__name__)


class PrintfulProducts:
    """
    Gestione prodotti Printful v1 (/store/products)
    
    Responsabilità:
    - Creazione sync products
    - Aggiornamento prodotti esistenti
    - Gestione idempotenza via external_id
    - CRUD operations su store products
    """
    
    def __init__(self, api_client):
        self.client = api_client
    
    async def create_sync_product(self, product_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Crea nuovo sync product via API v1
        
        Args:
            product_data: Payload completo (sync_product + sync_variants + print_areas)
            
        Returns:
            Risposta API con product/variant IDs
            
        Raises:
            PrintfulApiException: Per errori API
        """
        logger.info(f"Creating sync product: {product_data.get('sync_product', {}).get('name', 'Unnamed')}")
        
        try:
            # Valida payload prima dell'invio
            self._validate_product_payload(product_data)
            
            # Effettua richiesta creazione
            response = await self.client.post_v1("store/products", data=product_data)
            
            if "result" not in response:
                raise PrintfulApiException(ApiError(
                    code=0,
                    message="Risposta API non valida: manca 'result'",
                    details=response
                ))
            
            result = response["result"]
            
            # Log risultato
            product_id = result.get("id")
            sync_variants = result.get("sync_variants", [])
            
            logger.info(f"✅ Sync product creato: ID {product_id}, {len(sync_variants)} varianti")
            
            return result
            
        except PrintfulApiException:
            # Re-raise API exceptions
            raise
            
        except Exception as e:
            logger.error(f"Errore creazione sync product: {e}")
            raise PrintfulApiException(ApiError(
                code=0,
                message=f"Errore interno: {str(e)}"
            ))
    
    async def get_sync_product(self, sync_product_id: int) -> Dict[str, Any]:
        """
        Ottiene sync product esistente
        
        Args:
            sync_product_id: ID del sync product
            
        Returns:
            Dati completi sync product
        """
        logger.debug(f"Fetching sync product: {sync_product_id}")
        
        try:
            response = await self.client.get_v1(f"store/products/{sync_product_id}")
            
            if "result" not in response:
                raise PrintfulApiException(ApiError(
                    code=404,
                    message=f"Sync product {sync_product_id} non trovato"
                ))
            
            return response["result"]
            
        except PrintfulApiException:
            raise
            
        except Exception as e:
            logger.error(f"Errore fetch sync product {sync_product_id}: {e}")
            raise PrintfulApiException(ApiError(
                code=0,
                message=f"Errore interno: {str(e)}"
            ))
    
    async def update_sync_product(self, 
                                sync_product_id: int,
                                product_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Aggiorna sync product esistente
        
        Args:
            sync_product_id: ID del sync product
            product_data: Dati di aggiornamento
            
        Returns:
            Sync product aggiornato
        """
        logger.info(f"Updating sync product: {sync_product_id}")
        
        try:
            response = await self.client.put_v1(f"store/products/{sync_product_id}", data=product_data)
            
            if "result" not in response:
                raise PrintfulApiException(ApiError(
                    code=0,
                    message="Risposta aggiornamento non valida"
                ))
            
            logger.info(f"✅ Sync product {sync_product_id} aggiornato")
            return response["result"]
            
        except PrintfulApiException:
            raise
            
        except Exception as e:
            logger.error(f"Errore aggiornamento sync product {sync_product_id}: {e}")
            raise PrintfulApiException(ApiError(
                code=0,
                message=f"Errore interno: {str(e)}"
            ))
    
    async def delete_sync_product(self, sync_product_id: int) -> bool:
        """
        Elimina sync product
        
        Args:
            sync_product_id: ID del sync product
            
        Returns:
            True se eliminazione riuscita
        """
        logger.info(f"Deleting sync product: {sync_product_id}")
        
        try:
            await self.client.delete_v1(f"store/products/{sync_product_id}")
            
            logger.info(f"✅ Sync product {sync_product_id} eliminato")
            return True
            
        except PrintfulApiException:
            raise
            
        except Exception as e:
            logger.error(f"Errore eliminazione sync product {sync_product_id}: {e}")
            raise PrintfulApiException(ApiError(
                code=0,
                message=f"Errore interno: {str(e)}"
            ))
    
    async def list_sync_products(self, 
                                limit: int = 100,
                                offset: int = 0,
                                status: str = None) -> Dict[str, Any]:
        """
        Lista sync products dello store
        
        Args:
            limit: Numero massimo risultati
            offset: Offset per paginazione
            status: Filtro per status ('synced', 'unsynced', etc.)
            
        Returns:
            Lista sync products con paginazione
        """
        logger.debug(f"Listing sync products: limit={limit}, offset={offset}")
        
        try:
            params = {
                "limit": limit,
                "offset": offset
            }
            
            if status:
                params["status"] = status
            
            response = await self.client.get_v1("store/products", params=params)
            
            return response.get("result", [])
            
        except Exception as e:
            logger.error(f"Errore lista sync products: {e}")
            raise PrintfulApiException(ApiError(
                code=0,
                message=f"Errore interno: {str(e)}"
            ))
    
    async def find_by_external_id(self, external_id: str) -> Optional[Dict[str, Any]]:
        """
        Trova sync product per external_id (per idempotenza)
        
        Args:
            external_id: External ID da cercare
            
        Returns:
            Sync product se trovato, None altrimenti
        """
        logger.debug(f"Searching by external_id: {external_id}")
        
        try:
            # API Printful non ha ricerca diretta per external_id
            # Dobbiamo scorrere i prodotti (limitato ma funzionale per volumi piccoli)
            
            offset = 0
            limit = 100
            
            while True:
                products = await self.list_sync_products(limit=limit, offset=offset)
                
                if not products:
                    break
                
                # Cerca in questo batch
                for product in products:
                    sync_product = product.get("sync_product", {})
                    if sync_product.get("external_id") == external_id:
                        logger.debug(f"✅ Trovato product con external_id {external_id}: ID {product.get('id')}")
                        return product
                
                # Se abbiamo ricevuto meno del limite, abbiamo finito
                if len(products) < limit:
                    break
                
                offset += limit
                
                # Limite sicurezza per evitare loop infiniti
                if offset > 10000:  # Max 10k prodotti da scansionare
                    logger.warning(f"Limite ricerca raggiunto per external_id {external_id}")
                    break
            
            logger.debug(f"Product con external_id {external_id} non trovato")
            return None
            
        except Exception as e:
            logger.error(f"Errore ricerca per external_id {external_id}: {e}")
            return None
    
    async def create_or_update_by_external_id(self, product_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Crea nuovo prodotto o aggiorna esistente basandosi su external_id (idempotenza)
        
        Args:
            product_data: Payload completo del prodotto
            
        Returns:
            Risultato creazione/aggiornamento con flag 'created' o 'updated'
        """
        sync_product = product_data.get("sync_product", {})
        external_id = sync_product.get("external_id")
        
        if not external_id:
            raise ValueError("external_id obbligatorio per operazione idempotente")
        
        logger.info(f"Create/update by external_id: {external_id}")
        
        # Cerca prodotto esistente
        existing_product = await self.find_by_external_id(external_id)
        
        if existing_product:
            # Prodotto esiste -> aggiorna
            product_id = existing_product["id"]
            
            logger.info(f"Prodotto esistente trovato (ID: {product_id}), aggiornamento...")
            
            updated_product = await self.update_sync_product(product_id, product_data)
            
            return {
                **updated_product,
                "_operation": "updated",
                "_existing_id": product_id
            }
        
        else:
            # Prodotto non esiste -> crea
            logger.info(f"Prodotto non esistente, creazione...")
            
            new_product = await self.create_sync_product(product_data)
            
            return {
                **new_product,
                "_operation": "created"
            }
    
    def _validate_product_payload(self, product_data: Dict[str, Any]):
        """
        Valida payload prima dell'invio
        
        Args:
            product_data: Payload da validare
            
        Raises:
            ValueError: Se payload non valido
        """
        # Valida struttura base
        if not isinstance(product_data, dict):
            raise ValueError("Product data deve essere un dizionario")
        
        # Valida sync_product
        sync_product = product_data.get("sync_product")
        if not sync_product:
            raise ValueError("sync_product obbligatorio")
        
        if not sync_product.get("name"):
            raise ValueError("sync_product.name obbligatorio")
        
        if not sync_product.get("external_id"):
            raise ValueError("sync_product.external_id obbligatorio")
        
        # Valida sync_variants
        sync_variants = product_data.get("sync_variants", [])
        if not sync_variants:
            raise ValueError("Almeno una sync_variant richiesta")
        
        for i, variant in enumerate(sync_variants):
            if not variant.get("variant_id"):
                raise ValueError(f"sync_variants[{i}].variant_id obbligatorio")
            
            if not variant.get("external_id"):
                raise ValueError(f"sync_variants[{i}].external_id obbligatorio")
            
            # Valida prezzo
            retail_price = variant.get("retail_price")
            if retail_price is None:
                raise ValueError(f"sync_variants[{i}].retail_price obbligatorio")
            
            try:
                price_float = float(retail_price)
                if price_float < 0:
                    raise ValueError(f"sync_variants[{i}].retail_price non può essere negativo")
            except (ValueError, TypeError):
                raise ValueError(f"sync_variants[{i}].retail_price deve essere numerico")
        
        # Valida print_areas (opzionale ma se presente deve essere valida)
        print_areas = product_data.get("print_areas", [])
        for i, print_area in enumerate(print_areas):
            if not print_area.get("variant_ids"):
                raise ValueError(f"print_areas[{i}].variant_ids obbligatorio")
            
            placeholders = print_area.get("placeholders", [])
            if not placeholders:
                raise ValueError(f"print_areas[{i}].placeholders obbligatorio")
    
    async def get_product_stats(self) -> Dict[str, Any]:
        """
        Ottiene statistiche sui prodotti dello store
        
        Returns:
            Dict con statistiche
        """
        try:
            logger.info("Calculating product stats...")
            
            # Lista tutti i prodotti
            all_products = []
            offset = 0
            limit = 100
            
            while True:
                batch = await self.list_sync_products(limit=limit, offset=offset)
                if not batch:
                    break
                
                all_products.extend(batch)
                
                if len(batch) < limit:
                    break
                
                offset += limit
                
                # Limite sicurezza
                if len(all_products) > 10000:
                    break
            
            # Calcola statistiche
            stats = {
                "total_products": len(all_products),
                "by_status": {},
                "total_variants": 0,
                "by_external_id_prefix": {},
                "last_updated": None
            }
            
            for product in all_products:
                # Status
                status = product.get("status", "unknown")
                stats["by_status"][status] = stats["by_status"].get(status, 0) + 1
                
                # Varianti
                sync_variants = product.get("sync_variants", [])
                stats["total_variants"] += len(sync_variants)
                
                # Prefisso external_id (es. "onlyone")
                sync_product = product.get("sync_product", {})
                external_id = sync_product.get("external_id", "")
                if ":" in external_id:
                    prefix = external_id.split(":")[0]
                    stats["by_external_id_prefix"][prefix] = stats["by_external_id_prefix"].get(prefix, 0) + 1
                
                # Data ultimo aggiornamento
                updated = product.get("updated")
                if updated:
                    if not stats["last_updated"] or updated > stats["last_updated"]:
                        stats["last_updated"] = updated
            
            logger.info(f"✅ Product stats: {stats['total_products']} prodotti, {stats['total_variants']} varianti")
            
            return stats
            
        except Exception as e:
            logger.error(f"Errore calcolo statistiche prodotti: {e}")
            return {
                "error": str(e),
                "total_products": 0,
                "total_variants": 0
            }