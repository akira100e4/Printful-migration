# src/services/mockup_service.py
import asyncio
import os
from datetime import datetime
from typing import List, Dict, Any, Optional
import logging
from ..domain.models import MockupTask, MockupStatus
from ..providers.printful import PrintfulProvider
from ..utils.io import download_file, ensure_directory
import glob
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class MockupService:
    """
    Servizio per la generazione e gestione mockup Printful v2
    
    Gestisce:
    - Creazione task mockup asincroni
    - Polling status fino al completamento
    - Download automatico da URL temporanei
    - Gestione concorrenza e timeout
    - Persistenza locale dei file
    """
    
    def __init__(self, 
                 printful_provider: PrintfulProvider,
                 mockup_dir: str = "mockups",
                 max_concurrent_tasks: int = 3,
                 poll_interval_seconds: int = 5,
                 timeout_seconds: int = 300):
        
        self.provider = printful_provider
        self.mockup_dir = mockup_dir
        self.max_concurrent_tasks = max_concurrent_tasks
        self.poll_interval_seconds = poll_interval_seconds
        self.timeout_seconds = timeout_seconds
        
        # Assicura che la directory mockup esista
        ensure_directory(self.mockup_dir)
        
        # Semaforo per limitare concorrenza
        self._semaphore = asyncio.Semaphore(max_concurrent_tasks)
        
        # Tracking task attivi
        self._active_tasks: Dict[str, MockupTask] = {}
    
    async def generate_for_product(self, 
                                 sync_product_id: int,
                                 sync_variant_ids: List[int],
                                 positions: List[str] = None) -> List[MockupTask]:
        """
        Genera mockup per un prodotto specifico
        
        Args:
            sync_product_id: ID del sync product 
            sync_variant_ids: Lista ID sync variants
            positions: Posizioni da includere (default: ["front", "back"])
            
        Returns:
            Lista MockupTask avviati
        """
        if positions is None:
            positions = ["front", "back"]
        
        logger.info(f"🎨 Generazione mockup per prodotto {sync_product_id}: "
                   f"{len(sync_variant_ids)} varianti, posizioni {positions}")
        
        tasks = []
        
        # Crea un task per ogni posizione
        for position in positions:
            try:
                task = await self._create_mockup_task(
                    sync_product_id, sync_variant_ids, position
                )
                tasks.append(task)
                logger.info(f"✅ Task mockup creato: {task.task_key} ({position})")
                
            except Exception as e:
                logger.error(f"❌ Errore creazione task mockup {position}: {e}")
                # Crea task fallito per tracking
                failed_task = MockupTask(
                    task_key=f"failed_{position}_{sync_product_id}",
                    product_id=sync_product_id,
                    variant_ids=sync_variant_ids,
                    status=MockupStatus.FAILED,
                    created_at=datetime.now(),
                    error_message=str(e)
                )
                tasks.append(failed_task)
        
        return tasks
    
    async def generate_for_multiple_products(self, 
                                           product_variant_map: Dict[int, List[int]]) -> List[MockupTask]:
        """
        Genera mockup per più prodotti in batch
        
        Args:
            product_variant_map: {sync_product_id: [sync_variant_ids]}
            
        Returns:
            Lista completa MockupTask
        """
        logger.info(f"🎨 Generazione batch mockup: {len(product_variant_map)} prodotti")
        
        all_tasks = []
        
        # Crea task per ogni prodotto
        for sync_product_id, sync_variant_ids in product_variant_map.items():
            try:
                product_tasks = await self.generate_for_product(
                    sync_product_id, sync_variant_ids
                )
                all_tasks.extend(product_tasks)
                
            except Exception as e:
                logger.error(f"❌ Errore batch mockup prodotto {sync_product_id}: {e}")
        
        return all_tasks
    
    async def wait_for_completion(self, mockup_tasks: List[MockupTask]) -> List[MockupTask]:
        """
        Attende il completamento di tutti i task mockup
        
        Args:
            mockup_tasks: Lista task da attendere
            
        Returns:
            Lista task aggiornati con risultati finali
        """
        if not mockup_tasks:
            return []
        
        logger.info(f"⏳ Attendendo completamento {len(mockup_tasks)} task mockup...")
        
        # Filtra solo task che necessitano polling
        pending_tasks = [t for t in mockup_tasks if t.status == MockupStatus.PENDING]
        
        if not pending_tasks:
            logger.info("📋 Nessun task pending da attendere")
            return mockup_tasks
        
        # Polling con concorrenza limitata
        completed_tasks = await asyncio.gather(*[
            self._wait_single_task(task) for task in pending_tasks
        ], return_exceptions=True)
        
        # Processa risultati
        final_tasks = []
        
        for i, result in enumerate(completed_tasks):
            if isinstance(result, Exception):
                # Task fallito con eccezione
                failed_task = pending_tasks[i]
                failed_task.status = MockupStatus.FAILED
                failed_task.error_message = str(result)
                final_tasks.append(failed_task)
            else:
                final_tasks.append(result)
        
        # Aggiungi task che non necessitavano polling
        non_pending = [t for t in mockup_tasks if t.status != MockupStatus.PENDING]
        final_tasks.extend(non_pending)
        
        # Statistiche finali
        completed_count = len([t for t in final_tasks if t.status == MockupStatus.COMPLETED])
        failed_count = len([t for t in final_tasks if t.status == MockupStatus.FAILED])
        
        logger.info(f"📊 Mockup completati: {completed_count} successi, {failed_count} fallimenti")
        
        return final_tasks
    
    async def _create_mockup_task(self, 
                                sync_product_id: int,
                                sync_variant_ids: List[int], 
                                position: str) -> MockupTask:
        """Crea singolo task mockup via API v2"""
        
        # Ottieni catalog product ID dal sync product
        catalog_product_id = await self._get_catalog_product_id(sync_product_id)
        
        # Costruisci payload mockup task
        payload = {
            "variant_ids": sync_variant_ids,
            "format": "jpg",
            "files": [
                {
                    "placement": position,
                    "position": {
                        "area_width": 12,
                        "area_height": 16, 
                        "width": 10,
                        "height": 12,
                        "top": 2,
                        "left": 1
                    }
                }
            ]
        }
        
        # Crea task via API v2
        response = await self.provider.mockups.create_task(catalog_product_id, payload)
        
        task = MockupTask(
            task_key=response["task_key"],
            product_id=sync_product_id,
            variant_ids=sync_variant_ids,
            status=MockupStatus.PENDING,
            created_at=datetime.now()
        )
        
        # Registra per tracking
        self._active_tasks[task.task_key] = task
        
        return task
    
    async def _wait_single_task(self, task: MockupTask) -> MockupTask:
        """Attende completamento singolo task con polling"""
        
        async with self._semaphore:  # Limita concorrenza
            logger.debug(f"🔄 Polling task {task.task_key}")
            
            start_time = datetime.now()
            
            while True:
                try:
                    # Check timeout
                    elapsed = (datetime.now() - start_time).total_seconds()
                    if elapsed > self.timeout_seconds:
                        task.status = MockupStatus.FAILED
                        task.error_message = f"Timeout dopo {elapsed:.1f}s"
                        break
                    
                    # Poll status
                    status_response = await self.provider.mockups.get_task_status(task.task_key)
                    
                    api_status = status_response.get("status", "").lower()
                    
                    if api_status == "completed":
                        task.status = MockupStatus.COMPLETED
                        # Estrai URLs mockup
                        mockups = status_response.get("mockups", [])
                        task.mockup_urls = [m.get("mockup_url") for m in mockups if m.get("mockup_url")]
                        
                        # Download automatico
                        await self._download_mockups(task)
                        break
                        
                    elif api_status in ["failed", "cancelled"]:
                        task.status = MockupStatus.FAILED
                        task.error_message = f"API status: {api_status}"
                        break
                        
                    elif api_status in ["pending", "processing"]:
                        task.status = MockupStatus.PROCESSING
                        # Continua polling
                        logger.debug(f"⏳ Task {task.task_key} ancora {api_status}")
                        await asyncio.sleep(self.poll_interval_seconds)
                        continue
                    
                    else:
                        logger.warning(f"⚠️ Status sconosciuto per {task.task_key}: {api_status}")
                        await asyncio.sleep(self.poll_interval_seconds)
                        continue
                
                except Exception as e:
                    logger.error(f"❌ Errore polling {task.task_key}: {e}")
                    task.status = MockupStatus.FAILED
                    task.error_message = str(e)
                    break
            
            # Rimuovi dal tracking
            if task.task_key in self._active_tasks:
                del self._active_tasks[task.task_key]
            
            return task
    
    async def _download_mockups(self, task: MockupTask):
        """Download automatico mockup da URL temporanei"""
        
        if not task.mockup_urls:
            logger.warning(f"⚠️ Nessun URL mockup per task {task.task_key}")
            return
        
        logger.info(f"⬇️ Download {len(task.mockup_urls)} mockup per {task.task_key}")
        
        # Crea directory specifica per il prodotto
        product_dir = os.path.join(self.mockup_dir, f"product_{task.product_id}")
        ensure_directory(product_dir)
        
        downloaded_paths = []
        
        for i, url in enumerate(task.mockup_urls):
            try:
                # Nome file univoco
                filename = f"{task.task_key}_{i}.jpg"
                filepath = os.path.join(product_dir, filename)
                
                # Download
                await download_file(url, filepath)
                downloaded_paths.append(filepath)
                
                logger.debug(f"✅ Mockup scaricato: {filepath}")
                
            except Exception as e:
                logger.error(f"❌ Errore download mockup {url}: {e}")
        
        task.local_paths = downloaded_paths
        logger.info(f"📁 Mockup salvati in: {product_dir}")
    
    async def _get_catalog_product_id(self, sync_product_id: int) -> int:
        """Ottiene catalog_product_id da sync_product_id"""
        
        try:
            # Fetch sync product info
            sync_product = await self.provider.products.get_sync_product(sync_product_id)
            
            # Estrai catalog info
            catalog_product_id = sync_product.get("product", {}).get("catalog_product_id")
            
            if not catalog_product_id:
                raise ValueError(f"catalog_product_id non trovato per sync product {sync_product_id}")
            
            return catalog_product_id
            
        except Exception as e:
            logger.error(f"❌ Errore ottenimento catalog_product_id per {sync_product_id}: {e}")
            raise
    
    def get_active_tasks(self) -> Dict[str, MockupTask]:
        """Ottiene task attualmente attivi"""
        return self._active_tasks.copy()
    
    def get_task_status(self, task_key: str) -> Optional[MockupTask]:
        """Ottiene status di un task specifico"""
        return self._active_tasks.get(task_key)
    
    async def cancel_task(self, task_key: str) -> bool:
        """
        Tenta di cancellare un task mockup
        
        Args:
            task_key: Chiave del task da cancellare
            
        Returns:
            True se cancellazione riuscita
        """
        try:
            # Printful API v2 non ha endpoint di cancellazione esplicito
            # Rimuoviamo solo dal tracking locale
            if task_key in self._active_tasks:
                task = self._active_tasks[task_key]
                task.status = MockupStatus.FAILED
                task.error_message = "Cancellato dall'utente"
                del self._active_tasks[task_key]
                
                logger.info(f"🚫 Task {task_key} cancellato localmente")
                return True
            
            return False
            
        except Exception as e:
            logger.error(f"❌ Errore cancellazione task {task_key}: {e}")
            return False
    
    async def cleanup_old_mockups(self, days_old: int = 7):
        """
        Pulizia mockup vecchi per liberare spazio
        
        Args:
            days_old: Età in giorni per considerare file "vecchi"
        """
        import glob
        from datetime import timedelta
        
        try:
            cutoff_time = datetime.now() - timedelta(days=days_old)
            
            logger.info(f"🧹 Pulizia mockup più vecchi di {days_old} giorni...")
            
            # Pattern per trovare tutti i file mockup
            mockup_pattern = os.path.join(self.mockup_dir, "**", "*.jpg")
            mockup_files = glob.glob(mockup_pattern, recursive=True)
            
            removed_count = 0
            freed_bytes = 0
            
            for filepath in mockup_files:
                try:
                    # Check età file
                    file_time = datetime.fromtimestamp(os.path.getmtime(filepath))
                    
                    if file_time < cutoff_time:
                        file_size = os.path.getsize(filepath)
                        os.remove(filepath)
                        
                        removed_count += 1
                        freed_bytes += file_size
                        
                        logger.debug(f"🗑️ Rimosso: {filepath}")
                
                except Exception as e:
                    logger.error(f"❌ Errore rimozione {filepath}: {e}")
            
            # Rimuovi directory vuote
            self._remove_empty_dirs(self.mockup_dir)
            
            freed_mb = freed_bytes / (1024 * 1024)
            logger.info(f"✅ Pulizia completata: {removed_count} file, {freed_mb:.1f} MB liberati")
            
        except Exception as e:
            logger.error(f"❌ Errore pulizia mockup: {e}")
    
    def _remove_empty_dirs(self, root_dir: str):
        """Rimuove directory vuote ricorsivamente"""
        try:
            for dirpath, dirnames, filenames in os.walk(root_dir, topdown=False):
                # Salta la directory root
                if dirpath == root_dir:
                    continue
                
                # Se directory è vuota, rimuovila
                try:
                    if not dirnames and not filenames:
                        os.rmdir(dirpath)
                        logger.debug(f"📁 Directory vuota rimossa: {dirpath}")
                except OSError:
                    pass  # Directory non vuota o altri errori
                    
        except Exception as e:
            logger.debug(f"⚠️ Errore rimozione directory vuote: {e}")
    
    async def get_mockup_summary(self) -> Dict[str, Any]:
        """
        Ottiene sommario dei mockup generati
        
        Returns:
            Dictionary con statistiche mockup
        """
        try:
            mockup_pattern = os.path.join(self.mockup_dir, "**", "*.jpg")
            mockup_files = glob.glob(mockup_pattern, recursive=True)
            
            total_files = len(mockup_files)
            total_size_bytes = sum(os.path.getsize(f) for f in mockup_files)
            total_size_mb = total_size_bytes / (1024 * 1024)
            
            # Raggruppa per prodotto
            product_dirs = glob.glob(os.path.join(self.mockup_dir, "product_*"))
            products_with_mockups = len(product_dirs)
            
            # Task attivi
            active_tasks = len(self._active_tasks)
            
            return {
                "total_files": total_files,
                "total_size_mb": round(total_size_mb, 1),
                "products_with_mockups": products_with_mockups,
                "active_tasks": active_tasks,
                "mockup_directory": self.mockup_dir,
                "last_updated": datetime.now().isoformat()
            }
            
        except Exception as e:
            logger.error(f"❌ Errore calcolo sommario mockup: {e}")
            return {
                "error": str(e),
                "last_updated": datetime.now().isoformat()
            }