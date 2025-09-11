# src/services/publish_service.py
import asyncio
import logging
from datetime import datetime
from typing import List, Dict, Any, Optional
from ..domain.models import (
    ProductSpec, PublishRequest, PublishResult, PublishedProduct, 
    PublishedVariant, PublishStatus, MockupTask, ValidationException
)
from ..providers.printful import PrintfulProvider
from ..utils.idempotency import generate_product_external_id
from .mockup_service import MockupService

logger = logging.getLogger(__name__)


class PublishService:
    """
    Servizio per l'orchestrazione completa della pubblicazione prodotti
    
    Gestisce il flusso end-to-end:
    1. Validazione ProductSpec
    2. Verifica catalog/variants Printful  
    3. Creazione prodotti via API v1
    4. Generazione mockup asincroni v2
    5. Persistenza risultati e cleanup
    """
    
    def __init__(self, printful_provider: PrintfulProvider):
        self.provider = printful_provider
        self.mockup_service = MockupService(printful_provider)
        
    async def publish_from_request(self, request: PublishRequest) -> PublishResult:
        """
        Pubblica prodotti da una PublishRequest completa
        
        Args:
            request: Richiesta di pubblicazione con tutti i prodotti
            
        Returns:
            PublishResult con risultati dettagliati
        """
        logger.info(f"🚀 Avvio pubblicazione: {request.total_products} prodotti, "
                   f"{request.total_variants} varianti totali")
        
        if request.dry_run:
            logger.info("🧪 DRY RUN MODE - Nessuna chiamata API effettiva")
        
        started_at = datetime.now()
        
        # Inizializza risultati
        result = PublishResult(
            request=request,
            published_products=[],
            mockup_tasks=[],
            started_at=started_at
        )
        
        try:
            # Processa prodotti in batch per evitare sovraccarico
            batch_size = request.batch_size
            
            for i in range(0, len(request.products), batch_size):
                batch = request.products[i:i + batch_size]
                logger.info(f"📦 Processando batch {i//batch_size + 1}: "
                           f"{len(batch)} prodotti")
                
                # Processa batch in parallelo
                batch_tasks = [
                    self._publish_single_product(product_spec, request.dry_run)
                    for product_spec in batch
                ]
                
                batch_results = await asyncio.gather(*batch_tasks, return_exceptions=True)
                
                # Processa risultati batch
                for j, batch_result in enumerate(batch_results):
                    if isinstance(batch_result, Exception):
                        # Crea risultato fallimento per eccezione
                        failed_product = PublishedProduct(
                            product_spec=batch[j],
                            printful_sync_product_id=-1,
                            status=PublishStatus.FAILED,
                            published_variants=[],
                            created_at=datetime.now(),
                            error_message=str(batch_result)
                        )
                        result.published_products.append(failed_product)
                        logger.error(f"❌ Errore pubblicazione {batch[j].name}: {batch_result}")
                    else:
                        result.published_products.append(batch_result)
                
                # Pausa tra batch per rate limiting
                if i + batch_size < len(request.products):
                    await asyncio.sleep(2)
            
            # Genera mockup se richiesto
            if request.generate_mockups and not request.dry_run:
                logger.info("🎨 Avvio generazione mockup...")
                mockup_tasks = await self._generate_mockups_for_products(
                    result.published_products
                )
                result.mockup_tasks.extend(mockup_tasks)
            
            result.completed_at = datetime.now()
            
            # Log risultati finali
            summary = result.summary
            logger.info(f"✅ Pubblicazione completata in "
                       f"{(result.completed_at - result.started_at).total_seconds():.1f}s")
            logger.info(f"📊 Risultati: {summary['success_products']}/{summary['total_products']} "
                       f"prodotti, {summary['success_variants']}/{summary['total_variants']} varianti")
            
            return result
            
        except Exception as e:
            logger.error(f"💥 Errore critico nella pubblicazione: {e}")
            result.completed_at = datetime.now()
            raise
    
    async def publish_single_product(self, 
                                   product_spec: ProductSpec, 
                                   generate_mockups: bool = True,
                                   dry_run: bool = False) -> PublishedProduct:
        """
        Pubblica un singolo prodotto
        
        Args:
            product_spec: Specifica del prodotto
            generate_mockups: Se generare mockup
            dry_run: Se effettuare solo simulazione
            
        Returns:
            PublishedProduct con risultati
        """
        logger.info(f"📝 Pubblicazione singola: {product_spec.name}")
        
        published_product = await self._publish_single_product(product_spec, dry_run)
        
        # Genera mockup se richiesto e pubblicazione riuscita
        if (generate_mockups and not dry_run and 
            published_product.status == PublishStatus.SUCCESS):
            try:
                mockup_tasks = await self.mockup_service.generate_for_product(
                    published_product.printful_sync_product_id,
                    [v.printful_sync_variant_id for v in published_product.published_variants]
                )
                logger.info(f"🎨 Mockup task avviati: {len(mockup_tasks)}")
            except Exception as e:
                logger.error(f"⚠️ Errore generazione mockup per {product_spec.name}: {e}")
        
        return published_product
    
    async def _publish_single_product(self, 
                                    product_spec: ProductSpec, 
                                    dry_run: bool) -> PublishedProduct:
        """Logica interna per pubblicazione singolo prodotto"""
        logger.debug(f"🔄 Processando {product_spec.name} ({product_spec.product_type.value})")
        
        try:
            # 1. Validazione iniziale
            self._validate_product_spec(product_spec)
            
            # 2. Verifica varianti nel catalog
            async def _verify_variants_availability(self, product_spec: ProductSpec):
                """Verifica che tutte le varianti siano disponibili nei file locali"""
                product_type = product_spec.product_type.value
            
                # Prepara lista varianti da validare
                variants_to_check = [(v.color, v.size) for v in product_spec.variants]

                # Valida con variant resolver
                validation = self.provider.validate_variants(product_type, variants_to_check)

                if not validation["success"]:
                    invalid_variants = [f"{v['color']}/{v['size']}" for v in validation["invalid"]]
                    raise ValidationException(
                        f"Varianti non disponibili per {product_type}: {', '.join(invalid_variants)}"
                    )
                
                # Aggiorna variant_id nelle ProductSpec
                for variant_spec in product_spec.variants:
                    variant_id = self.provider.get_variant_id(
                        product_type, variant_spec.color, variant_spec.size
                    )
                    variant_spec.printful_variant_id = variant_id


            # 3. Costruisci payload Printful
            payload = await self._build_sync_product_payload(product_spec)
            
            if dry_run:
                logger.info(f"🧪 DRY RUN - Payload per {product_spec.name}:")
                logger.info(f"📄 {payload}")
                
                # Simula successo per dry run
                return self._create_mock_published_product(product_spec, payload)
            
            # 4. Crea prodotto via API v1
            sync_product = await self.provider.products.create_sync_product(payload)
            
            # 5. Costruisci risultato
            published_product = self._build_published_product_result(
                product_spec, sync_product
            )
            
            logger.info(f"✅ {product_spec.name} pubblicato: ID {sync_product['id']}")
            return published_product
            
        except ValidationException as e:
            logger.error(f"❌ Validazione fallita per {product_spec.name}: {e}")
            return self._create_failed_published_product(product_spec, str(e))
            
        except Exception as e:
            logger.error(f"💥 Errore pubblicazione {product_spec.name}: {e}")
            return self._create_failed_published_product(product_spec, str(e))
    
    def _validate_product_spec(self, product_spec: ProductSpec):
        """Valida ProductSpec prima della pubblicazione"""
        errors = []
        
        if not product_spec.name.strip():
            errors.append("Nome prodotto vuoto")
        
        if not product_spec.variants:
            errors.append("Nessuna variante specificata")
        
        if not product_spec.assets.main_image:
            errors.append("Immagine principale mancante")
        
        if not product_spec.placement_rules:
            errors.append("Regole posizionamento mancanti")
        
        # Valida ogni variante
        for i, variant in enumerate(product_spec.variants):
            if not variant.color.strip():
                errors.append(f"Variante {i}: colore vuoto")
            if not variant.size.strip():
                errors.append(f"Variante {i}: taglia vuota")
            if variant.retail_price_cents <= 0:
                errors.append(f"Variante {i}: prezzo non valido")
        
        if errors:
            raise ValidationException(f"Errori validazione: {'; '.join(errors)}")
    
    async def _verify_variants_availability(self, product_spec: ProductSpec):
        """Verifica che tutte le varianti siano disponibili nel catalog"""
        product_type = product_spec.product_type.value
        unavailable_variants = []
        
        for variant in product_spec.variants:
            variant_id = await self.provider.catalog.get_variant_id(
                product_type, variant.color, variant.size
            )
            
            if variant_id is None:
                unavailable_variants.append(f"{variant.color}/{variant.size}")
            else:
                # Aggiorna variant_id se non era impostato
                variant.printful_variant_id = variant_id
        
        if unavailable_variants:
            raise ValidationException(
                f"Varianti non disponibili per {product_type}: {', '.join(unavailable_variants)}"
            )
    
    async def _build_sync_product_payload(self, product_spec: ProductSpec) -> Dict[str, Any]:
        """Costruisce payload per API /store/products v1"""
        # Usa il mapper per convertire ProductSpec -> payload Printful
        catalog_product_id = self.provider.get_catalog_product_id(product_spec.product_type.value)
        
        payload = await self.provider.mapper.map_product_spec_to_sync_product(
            product_spec, catalog_product_id
        )
        
        return payload
    
    async def _generate_mockups_for_products(self, published_products: List[PublishedProduct]) -> List[MockupTask]:
        """Genera mockup per tutti i prodotti pubblicati con successo"""
        mockup_tasks = []
        
        successful_products = [p for p in published_products if p.is_fully_successful]
        
        if not successful_products:
            logger.info("🔍 Nessun prodotto successful per mockup")
            return mockup_tasks
        
        # Genera mockup per ogni prodotto
        for product in successful_products:
            try:
                variant_ids = [v.printful_sync_variant_id for v in product.published_variants]
                tasks = await self.mockup_service.generate_for_product(
                    product.printful_sync_product_id,
                    variant_ids
                )
                mockup_tasks.extend(tasks)
                
            except Exception as e:
                logger.error(f"⚠️ Errore mockup per prodotto {product.printful_sync_product_id}: {e}")
        
        return mockup_tasks
    
    def _build_published_product_result(self, 
                                      product_spec: ProductSpec, 
                                      sync_product: Dict[str, Any]) -> PublishedProduct:
        """Costruisce PublishedProduct da risposta API"""
        
        # Estrai varianti pubblicate
        published_variants = []
        sync_variants = sync_product.get("sync_variants", [])
        
        for i, variant_spec in enumerate(product_spec.variants):
            if i < len(sync_variants):
                sync_variant = sync_variants[i]
                published_variant = PublishedVariant(
                    variant_spec=variant_spec,
                    printful_sync_variant_id=sync_variant["id"],
                    status=PublishStatus.SUCCESS
                )
            else:
                # Variante fallita
                published_variant = PublishedVariant(
                    variant_spec=variant_spec,
                    printful_sync_variant_id=-1,
                    status=PublishStatus.FAILED,
                    error_message="Variante non trovata in risposta API"
                )
            
            published_variants.append(published_variant)
        
        # Determina status generale
        success_count = len([v for v in published_variants if v.status == PublishStatus.SUCCESS])
        
        if success_count == len(published_variants):
            status = PublishStatus.SUCCESS
        elif success_count > 0:
            status = PublishStatus.PARTIAL
        else:
            status = PublishStatus.FAILED
        
        return PublishedProduct(
            product_spec=product_spec,
            printful_sync_product_id=sync_product["id"],
            status=status,
            published_variants=published_variants,
            created_at=datetime.now()
        )
    
    def _create_failed_published_product(self, 
                                       product_spec: ProductSpec, 
                                       error_message: str) -> PublishedProduct:
        """Crea PublishedProduct per fallimento"""
        return PublishedProduct(
            product_spec=product_spec,
            printful_sync_product_id=-1,
            status=PublishStatus.FAILED,
            published_variants=[],
            created_at=datetime.now(),
            error_message=error_message
        )
    
    def _create_mock_published_product(self, 
                                     product_spec: ProductSpec,
                                     payload: Dict[str, Any]) -> PublishedProduct:
        """Crea PublishedProduct simulato per dry run"""
        # Simula varianti pubblicate
        published_variants = []
        for i, variant_spec in enumerate(product_spec.variants):
            published_variant = PublishedVariant(
                variant_spec=variant_spec,
                printful_sync_variant_id=f"mock_{i}",
                status=PublishStatus.SUCCESS
            )
            published_variants.append(published_variant)
        
        return PublishedProduct(
            product_spec=product_spec,
            printful_sync_product_id="mock_product_123",
            status=PublishStatus.SUCCESS,
            published_variants=published_variants,
            created_at=datetime.now()
        )
    
    async def republish_failed_products(self, previous_result: PublishResult) -> PublishResult:
        """
        Ripubblica solo i prodotti falliti da un risultato precedente
        
        Args:
            previous_result: Risultato precedente con fallimenti
            
        Returns:
            Nuovo PublishResult con tentativi di ripubblicazione
        """
        failed_products = previous_result.failed_products
        
        if not failed_products:
            logger.info("📋 Nessun prodotto fallito da ripubblicare")
            return previous_result
        
        logger.info(f"🔄 Ripubblicazione {len(failed_products)} prodotti falliti")
        
        # Crea nuova richiesta solo per i falliti
        failed_specs = [p.product_spec for p in failed_products]
        retry_request = PublishRequest(
            products=failed_specs,
            generate_mockups=previous_result.request.generate_mockups,
            dry_run=previous_result.request.dry_run
        )
        
        return await self.publish_from_request(retry_request)