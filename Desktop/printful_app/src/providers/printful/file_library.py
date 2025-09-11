# src/providers/printful/file_library.py
import base64
import os
from typing import Dict, List, Any, Optional
import logging
from ...domain.models import ApiError, PrintfulApiException

logger = logging.getLogger(__name__)


class PrintfulFileLibrary:
    """
    Gestione File Library Printful v2 (opzionale)
    
    Responsabilità:
    - Upload file nella File Library
    - Gestione file persistenti vs URL temporanei
    - Ottimizzazione riuso file
    - Cleanup file non utilizzati
    
    Note: 
    La File Library è opzionale. Il sistema può funzionare
    anche con URL pubblici diretti negli asset.
    """
    
    def __init__(self, api_client, enable_file_library: bool = False):
        self.client = api_client
        self.enable_file_library = enable_file_library
        
        # Cache locale per evitare upload duplicati
        self._uploaded_files_cache: Dict[str, str] = {}
        
        if not enable_file_library:
            logger.info("File Library disabilitata - usando URL diretti")
    
    async def upload_file(self, 
                         file_path: str, 
                         file_name: Optional[str] = None) -> Dict[str, Any]:
        """
        Carica file nella File Library v2
        
        Args:
            file_path: Percorso locale del file
            file_name: Nome file personalizzato (opzionale)
            
        Returns:
            Informazioni file caricato
        """
        if not self.enable_file_library:
            raise ValueError("File Library non abilitata")
        
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"File non trovato: {file_path}")
        
        if not file_name:
            file_name = os.path.basename(file_path)
        
        logger.info(f"Uploading file to library: {file_name}")
        
        # Check cache per evitare upload duplicati
        file_hash = self._calculate_file_hash(file_path)
        if file_hash in self._uploaded_files_cache:
            logger.info(f"File già caricato (cache hit): {file_name}")
            return {"id": self._uploaded_files_cache[file_hash], "cached": True}
        
        try:
            # Leggi file e converti in base64
            with open(file_path, 'rb') as f:
                file_content = f.read()
            
            base64_content = base64.b64encode(file_content).decode('utf-8')
            
            # Payload upload
            upload_data = {
                "type": "temp",  # o "library" per file persistenti
                "filename": file_name,
                "contents": base64_content
            }
            
            # Upload via v2 API
            response = await self.client.post_v2("files", data=upload_data)
            
            if "result" not in response:
                raise PrintfulApiException(ApiError(
                    code=0,
                    message="Risposta upload file non valida",
                    details=response
                ))
            
            result = response["result"]
            file_id = result.get("id")
            
            # Aggiungi alla cache
            if file_id:
                self._uploaded_files_cache[file_hash] = file_id
            
            logger.info(f"✅ File caricato: {file_name} (ID: {file_id})")
            return result
            
        except PrintfulApiException:
            raise
            
        except Exception as e:
            logger.error(f"Errore upload file {file_path}: {e}")
            raise PrintfulApiException(ApiError(
                code=0,
                message=f"Errore interno: {str(e)}"
            ))
    
    async def upload_from_url(self, 
                            image_url: str,
                            file_name: Optional[str] = None) -> Dict[str, Any]:
        """
        Carica file da URL nella File Library
        
        Args:
            image_url: URL dell'immagine da caricare
            file_name: Nome file personalizzato
            
        Returns:
            Informazioni file caricato
        """
        if not self.enable_file_library:
            raise ValueError("File Library non abilitata")
        
        logger.info(f"Uploading file from URL: {image_url}")
        
        try:
            # Check cache per URL
            url_hash = self._calculate_url_hash(image_url)
            if url_hash in self._uploaded_files_cache:
                logger.info(f"File da URL già caricato (cache hit)")
                return {"id": self._uploaded_files_cache[url_hash], "cached": True}
            
            # Payload upload da URL
            upload_data = {
                "type": "temp",
                "url": image_url
            }
            
            if file_name:
                upload_data["filename"] = file_name
            
            # Upload via v2 API
            response = await self.client.post_v2("files", data=upload_data)
            
            if "result" not in response:
                raise PrintfulApiException(ApiError(
                    code=0,
                    message="Risposta upload da URL non valida",
                    details=response
                ))
            
            result = response["result"]
            file_id = result.get("id")
            
            # Aggiungi alla cache
            if file_id:
                self._uploaded_files_cache[url_hash] = file_id
            
            logger.info(f"✅ File da URL caricato: ID {file_id}")
            return result
            
        except PrintfulApiException:
            raise
            
        except Exception as e:
            logger.error(f"Errore upload da URL {image_url}: {e}")
            raise PrintfulApiException(ApiError(
                code=0,
                message=f"Errore interno: {str(e)}"
            ))
    
    async def get_file_info(self, file_id: str) -> Dict[str, Any]:
        """
        Ottiene informazioni su file nella library
        
        Args:
            file_id: ID del file
            
        Returns:
            Informazioni file
        """
        logger.debug(f"Getting file info: {file_id}")
        
        try:
            response = await self.client.get_v2(f"files/{file_id}")
            
            if "result" not in response:
                raise PrintfulApiException(ApiError(
                    code=404,
                    message=f"File {file_id} non trovato"
                ))
            
            return response["result"]
            
        except PrintfulApiException:
            raise
            
        except Exception as e:
            logger.error(f"Errore get file info {file_id}: {e}")
            raise PrintfulApiException(ApiError(
                code=0,
                message=f"Errore interno: {str(e)}"
            ))
    
    async def delete_file(self, file_id: str) -> bool:
        """
        Elimina file dalla library
        
        Args:
            file_id: ID del file da eliminare
            
        Returns:
            True se eliminazione riuscita
        """
        logger.info(f"Deleting file: {file_id}")
        
        try:
            await self.client.delete_v2(f"files/{file_id}")
            
            # Rimuovi dalla cache se presente
            self._remove_from_cache(file_id)
            
            logger.info(f"✅ File {file_id} eliminato")
            return True
            
        except PrintfulApiException:
            raise
            
        except Exception as e:
            logger.error(f"Errore eliminazione file {file_id}: {e}")
            raise PrintfulApiException(ApiError(
                code=0,
                message=f"Errore interno: {str(e)}"
            ))
    
    async def list_files(self, 
                        limit: int = 100,
                        offset: int = 0,
                        file_type: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Lista file nella library
        
        Args:
            limit: Numero massimo risultati
            offset: Offset paginazione
            file_type: Filtro tipo file
            
        Returns:
            Lista file
        """
        logger.debug(f"Listing files: limit={limit}, offset={offset}")
        
        try:
            params = {
                "limit": limit,
                "offset": offset
            }
            
            if file_type:
                params["type"] = file_type
            
            response = await self.client.get_v2("files", params=params)
            
            return response.get("result", [])
            
        except Exception as e:
            logger.error(f"Errore lista file: {e}")
            raise PrintfulApiException(ApiError(
                code=0,
                message=f"Errore interno: {str(e)}"
            ))
    
    async def cleanup_temp_files(self, older_than_hours: int = 24) -> Dict[str, Any]:
        """
        Pulisce file temporanei vecchi
        
        Args:
            older_than_hours: Età minima in ore per eliminazione
            
        Returns:
            Risultato cleanup
        """
        if not self.enable_file_library:
            return {"message": "File Library disabilitata", "deleted": 0}
        
        logger.info(f"Cleaning up temp files older than {older_than_hours} hours")
        
        try:
            from datetime import datetime, timedelta
            
            cutoff_time = datetime.now() - timedelta(hours=older_than_hours)
            
            # Lista file temporanei
            temp_files = await self.list_files(file_type="temp")
            
            files_to_delete = []
            
            for file_info in temp_files:
                # Controlla data creazione (se disponibile)
                created_at = file_info.get("created")
                if created_at:
                    try:
                        created_time = datetime.fromisoformat(created_at.replace('Z', '+00:00'))
                        if created_time < cutoff_time:
                            files_to_delete.append(file_info["id"])
                    except ValueError:
                        # Data non parsabile, salta
                        continue
            
            # Elimina file selezionati
            deletion_results = {}
            
            for file_id in files_to_delete:
                try:
                    await self.delete_file(file_id)
                    deletion_results[file_id] = "deleted"
                    
                except Exception as e:
                    deletion_results[file_id] = f"error: {str(e)}"
            
            deleted_count = len([r for r in deletion_results.values() if r == "deleted"])
            
            logger.info(f"✅ Cleanup completato: {deleted_count} file eliminati")
            
            return {
                "total_temp_files": len(temp_files),
                "files_deleted": deleted_count,
                "deletion_results": deletion_results
            }
            
        except Exception as e:
            logger.error(f"Errore cleanup file temporanei: {e}")
            return {
                "error": str(e),
                "files_deleted": 0
            }
    
    async def batch_upload_assets(self, asset_urls: Dict[str, str]) -> Dict[str, str]:
        """
        Upload batch di asset con ottimizzazione
        
        Args:
            asset_urls: Dict {nome_asset: url}
            
        Returns:
            Dict {nome_asset: file_id} per asset caricati
        """
        if not self.enable_file_library:
            logger.info("File Library disabilitata - restituendo URL originali")
            return asset_urls
        
        logger.info(f"Batch uploading {len(asset_urls)} assets")
        
        uploaded_assets = {}
        
        for asset_name, asset_url in asset_urls.items():
            try:
                if asset_url:  # Skip asset vuoti
                    result = await self.upload_from_url(asset_url, f"onlyone_{asset_name}")
                    file_id = result.get("id")
                    
                    if file_id:
                        uploaded_assets[asset_name] = file_id
                        logger.debug(f"✅ Asset caricato: {asset_name}")
                    else:
                        logger.warning(f"⚠️ Asset upload fallito: {asset_name}")
                        
            except Exception as e:
                logger.error(f"❌ Errore upload asset {asset_name}: {e}")
                # Continua con gli altri asset
                continue
        
        logger.info(f"✅ Batch upload completato: {len(uploaded_assets)}/{len(asset_urls)} asset")
        
        return uploaded_assets
    
    def _calculate_file_hash(self, file_path: str) -> str:
        """Calcola hash MD5 del file per cache"""
        import hashlib
        
        hash_md5 = hashlib.md5()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(4096), b""):
                hash_md5.update(chunk)
        return hash_md5.hexdigest()
    
    def _calculate_url_hash(self, url: str) -> str:
        """Calcola hash MD5 dell'URL per cache"""
        import hashlib
        return hashlib.md5(url.encode('utf-8')).hexdigest()
    
    def _remove_from_cache(self, file_id: str):
        """Rimuove file dalla cache per hash"""
        # Cerca hash che corrispondono al file_id
        hash_to_remove = None
        for hash_key, cached_file_id in self._uploaded_files_cache.items():
            if cached_file_id == file_id:
                hash_to_remove = hash_key
                break
        
        if hash_to_remove:
            del self._uploaded_files_cache[hash_to_remove]
    
    def get_cache_stats(self) -> Dict[str, Any]:
        """Ottiene statistiche cache upload"""
        return {
            "cached_files": len(self._uploaded_files_cache),
            "library_enabled": self.enable_file_library,
            "cache_entries": list(self._uploaded_files_cache.keys())[:10]  # Prime 10 per debug
        }
    
    def clear_cache(self):
        """Pulisce cache upload locale"""
        logger.info("Clearing file upload cache")
        self._uploaded_files_cache.clear()
    
    async def get_file_library_stats(self) -> Dict[str, Any]:
        """
        Ottiene statistiche complete File Library
        
        Returns:
            Statistiche dettagliate
        """
        if not self.enable_file_library:
            return {
                "library_enabled": False,
                "total_files": 0
            }
        
        try:
            # Lista tutti i file (con limite ragionevole)
            all_files = await self.list_files(limit=1000)
            
            stats = {
                "library_enabled": True,
                "total_files": len(all_files),
                "by_type": {},
                "cache_stats": self.get_cache_stats()
            }
            
            # Analizza per tipo
            for file_info in all_files:
                file_type = file_info.get("type", "unknown")
                stats["by_type"][file_type] = stats["by_type"].get(file_type, 0) + 1
            
            return stats
            
        except Exception as e:
            logger.error(f"Errore statistiche File Library: {e}")
            return {
                "library_enabled": True,
                "error": str(e),
                "total_files": 0
            }
    
    def should_use_file_library(self, asset_url: str) -> bool:
        """
        Determina se un asset dovrebbe usare File Library o URL diretto
        
        Args:
            asset_url: URL dell'asset
            
        Returns:
            True se dovrebbe usare File Library
        """
        if not self.enable_file_library:
            return False
        
        # Logica per decidere quando usare File Library:
        # - File locali o asset riutilizzabili -> File Library
        # - URL pubblici stabili -> URL diretto
        # - Asset temporanei o one-time -> URL diretto
        
        # Se URL contiene domini noti stabili, usa URL diretto
        stable_domains = [
            'cdn.onlyone.com',
            'assets.onlyone.com', 
            'github.com',
            'githubusercontent.com'
        ]
        
        for domain in stable_domains:
            if domain in asset_url:
                return False
        
        # Per altri casi, usa File Library se disponibile
        return True