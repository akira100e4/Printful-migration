# src/utils/io.py
import os
import json
import aiohttp
import asyncio
from datetime import datetime
from typing import Dict, List, Any, Optional, Union
from pathlib import Path
import logging

logger = logging.getLogger(__name__)


def ensure_directory(directory_path: str):
    """
    Assicura che una directory esista, creandola se necessario.
    
    Args:
        directory_path: Percorso della directory
    """
    try:
        Path(directory_path).mkdir(parents=True, exist_ok=True)
        logger.debug(f"📁 Directory assicurata: {directory_path}")
    except Exception as e:
        logger.error(f"❌ Errore creazione directory {directory_path}: {e}")
        raise


def read_json_file(filepath: str, default: Any = None) -> Any:
    """
    Legge file JSON con gestione errori.
    
    Args:
        filepath: Percorso del file JSON
        default: Valore di default se file non esiste o errore
        
    Returns:
        Contenuto JSON parsato o default
    """
    try:
        if not os.path.exists(filepath):
            logger.debug(f"📄 File JSON non trovato: {filepath}")
            return default
        
        with open(filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        logger.debug(f"✅ JSON letto: {filepath}")
        return data
        
    except json.JSONDecodeError as e:
        logger.error(f"❌ Errore parsing JSON {filepath}: {e}")
        return default
        
    except Exception as e:
        logger.error(f"❌ Errore lettura file {filepath}: {e}")
        return default


def write_json_file(filepath: str, data: Any, indent: int = 2, backup: bool = True) -> bool:
    """
    Scrive file JSON con backup opzionale.
    
    Args:
        filepath: Percorso del file
        data: Dati da scrivere
        indent: Indentazione JSON
        backup: Se creare backup del file esistente
        
    Returns:
        True se scrittura riuscita
    """
    try:
        # Crea directory se necessaria
        directory = os.path.dirname(filepath)
        if directory:
            ensure_directory(directory)
        
        # Backup del file esistente
        if backup and os.path.exists(filepath):
            backup_path = f"{filepath}.backup"
            try:
                import shutil
                shutil.copy2(filepath, backup_path)
                logger.debug(f"💾 Backup creato: {backup_path}")
            except Exception as e:
                logger.warning(f"⚠️ Errore creazione backup: {e}")
        
        # Scrivi file
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=indent, ensure_ascii=False, default=str)
        
        logger.debug(f"✅ JSON scritto: {filepath}")
        return True
        
    except Exception as e:
        logger.error(f"❌ Errore scrittura JSON {filepath}: {e}")
        return False


def read_manifest_file(manifest_path: str) -> Dict[str, Any]:
    """
    Legge e valida file manifest per pubblicazione.
    
    Args:
        manifest_path: Percorso del manifest JSON
        
    Returns:
        Manifest parsato e validato
        
    Raises:
        ValueError: Se manifest non valido
    """
    manifest = read_json_file(manifest_path)
    
    if manifest is None:
        raise ValueError(f"Impossibile leggere manifest: {manifest_path}")
    
    # Validazione struttura base
    required_fields = ['version', 'products']
    for field in required_fields:
        if field not in manifest:
            raise ValueError(f"Campo obbligatorio mancante nel manifest: {field}")
    
    if not isinstance(manifest['products'], list):
        raise ValueError("Campo 'products' deve essere una lista")
    
    if not manifest['products']:
        raise ValueError("Lista prodotti vuota nel manifest")
    
    # Validazione prodotti
    for i, product in enumerate(manifest['products']):
        if not isinstance(product, dict):
            raise ValueError(f"Prodotto {i} deve essere un oggetto")
        
        if 'name' not in product:
            raise ValueError(f"Prodotto {i}: campo 'name' obbligatorio")
        
        if 'assets' not in product or 'main_image' not in product['assets']:
            raise ValueError(f"Prodotto {i}: 'assets.main_image' obbligatorio")
    
    logger.info(f"✅ Manifest validato: {len(manifest['products'])} prodotti")
    return manifest


async def download_file(url: str, 
                       local_path: str, 
                       timeout: int = 30,
                       max_retries: int = 3) -> bool:
    """
    Scarica file da URL con retry logic.
    
    Args:
        url: URL del file da scaricare
        local_path: Percorso locale di destinazione
        timeout: Timeout in secondi
        max_retries: Numero massimo retry
        
    Returns:
        True se download riuscito
    """
    # Crea directory se necessaria
    directory = os.path.dirname(local_path)
    if directory:
        ensure_directory(directory)
    
    for attempt in range(max_retries + 1):
        try:
            logger.debug(f"⬇️ Download {url} -> {local_path} (tentativo {attempt + 1})")
            
            async with aiohttp.ClientSession() as session:
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=timeout)) as response:
                    
                    if response.status == 200:
                        # Scrivi file
                        with open(local_path, 'wb') as f:
                            async for chunk in response.content.iter_chunked(8192):
                                f.write(chunk)
                        
                        # Verifica file scritto
                        if os.path.exists(local_path) and os.path.getsize(local_path) > 0:
                            logger.debug(f"✅ Download completato: {local_path}")
                            return True
                        else:
                            raise ValueError("File scaricato vuoto o non esistente")
                    
                    else:
                        raise ValueError(f"HTTP {response.status}: {response.reason}")
        
        except Exception as e:
            logger.warning(f"❌ Tentativo {attempt + 1} fallito: {e}")
            
            if attempt < max_retries:
                # Backoff delay
                delay = 2 ** attempt
                logger.debug(f"⏳ Retry in {delay}s...")
                await asyncio.sleep(delay)
            else:
                logger.error(f"💥 Download fallito dopo {max_retries + 1} tentativi: {url}")
                return False
    
    return False


def get_file_size_mb(filepath: str) -> float:
    """
    Ottiene dimensione file in MB.
    
    Args:
        filepath: Percorso del file
        
    Returns:
        Dimensione in MB
    """
    try:
        size_bytes = os.path.getsize(filepath)
        return size_bytes / (1024 * 1024)
    except Exception:
        return 0.0


def list_files_in_directory(directory: str, 
                           extensions: List[str] = None,
                           recursive: bool = False) -> List[str]:
    """
    Lista file in una directory con filtri opzionali.
    
    Args:
        directory: Directory da scansionare
        extensions: Lista estensioni da includere (es. ['.json', '.png'])
        recursive: Se scansionare ricorsivamente
        
    Returns:
        Lista percorsi file
    """
    files = []
    
    try:
        if not os.path.exists(directory):
            logger.warning(f"📁 Directory non esistente: {directory}")
            return files
        
        if recursive:
            for root, dirs, filenames in os.walk(directory):
                for filename in filenames:
                    filepath = os.path.join(root, filename)
                    files.append(filepath)
        else:
            for filename in os.listdir(directory):
                filepath = os.path.join(directory, filename)
                if os.path.isfile(filepath):
                    files.append(filepath)
        
        # Filtra per estensioni se specificate
        if extensions:
            extensions = [ext.lower() for ext in extensions]
            files = [f for f in files if any(f.lower().endswith(ext) for ext in extensions)]
        
        logger.debug(f"📋 Trovati {len(files)} file in {directory}")
        return files
        
    except Exception as e:
        logger.error(f"❌ Errore scansione directory {directory}: {e}")
        return []


def create_temp_file(suffix: str = ".tmp", prefix: str = "onlyone_") -> str:
    """
    Crea file temporaneo univoco.
    
    Args:
        suffix: Suffisso del file
        prefix: Prefisso del file
        
    Returns:
        Percorso del file temporaneo
    """
    import tempfile
    
    try:
        fd, temp_path = tempfile.mkstemp(suffix=suffix, prefix=prefix)
        os.close(fd)  # Chiudi file descriptor
        
        logger.debug(f"📄 File temporaneo creato: {temp_path}")
        return temp_path
        
    except Exception as e:
        logger.error(f"❌ Errore creazione file temporaneo: {e}")
        raise


def cleanup_temp_files(temp_dir: str = None, pattern: str = "onlyone_*"):
    """
    Pulisce file temporanei vecchi.
    
    Args:
        temp_dir: Directory temporanei (default: system temp)
        pattern: Pattern file da pulire
    """
    import tempfile
    import glob
    from datetime import timedelta
    
    try:
        if temp_dir is None:
            temp_dir = tempfile.gettempdir()
        
        # Trova file temporanei
        temp_pattern = os.path.join(temp_dir, pattern)
        temp_files = glob.glob(temp_pattern)
        
        cleaned_count = 0
        cutoff_time = datetime.now() - timedelta(hours=24)  # File più vecchi di 24h
        
        for temp_file in temp_files:
            try:
                # Check età file
                file_time = datetime.fromtimestamp(os.path.getmtime(temp_file))
                
                if file_time < cutoff_time:
                    os.remove(temp_file)
                    cleaned_count += 1
                    logger.debug(f"🗑️ Rimosso temp file: {temp_file}")
            
            except Exception as e:
                logger.debug(f"⚠️ Errore rimozione {temp_file}: {e}")
        
        if cleaned_count > 0:
            logger.info(f"🧹 Pulizia temp completata: {cleaned_count} file rimossi")
    
    except Exception as e:
        logger.error(f"❌ Errore pulizia file temporanei: {e}")


def save_response_debug(response_data: Dict[str, Any], 
                       endpoint: str, 
                       debug_dir: str = "logs/api_responses"):
    """
    Salva risposta API per debugging.
    
    Args:
        response_data: Dati della risposta
        endpoint: Nome endpoint per il file
        debug_dir: Directory debug
    """
    try:
        ensure_directory(debug_dir)
        
        # Nome file con timestamp
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_endpoint = endpoint.replace("/", "_").replace(":", "")
        filename = f"{timestamp}_{safe_endpoint}.json"
        filepath = os.path.join(debug_dir, filename)
        
        # Aggiungi metadata
        debug_data = {
            "timestamp": datetime.now().isoformat(),
            "endpoint": endpoint,
            "response": response_data
        }
        
        write_json_file(filepath, debug_data, indent=2, backup=False)
        logger.debug(f"🐛 Response salvata: {filepath}")
        
    except Exception as e:
        logger.debug(f"⚠️ Errore salvataggio debug response: {e}")


class FileWatcher:
    """
    Utility per monitorare modifiche a file/directory.
    Utile per auto-refresh di cache o config.
    """
    
    def __init__(self):
        self._file_timestamps = {}
    
    def register_file(self, filepath: str):
        """Registra file per monitoraggio"""
        if os.path.exists(filepath):
            self._file_timestamps[filepath] = os.path.getmtime(filepath)
    
    def has_changed(self, filepath: str) -> bool:
        """Verifica se file è cambiato dall'ultima registrazione"""
        if filepath not in self._file_timestamps:
            return True  # Nuovo file
        
        if not os.path.exists(filepath):
            return True  # File rimosso
        
        current_mtime = os.path.getmtime(filepath)
        return current_mtime != self._file_timestamps[filepath]
    
    def update_timestamp(self, filepath: str):
        """Aggiorna timestamp dopo aver processato il file"""
        if os.path.exists(filepath):
            self._file_timestamps[filepath] = os.path.getmtime(filepath)
    
    def get_changed_files(self) -> List[str]:
        """Ottiene lista file cambiati"""
        changed = []
        for filepath in self._file_timestamps.keys():
            if self.has_changed(filepath):
                changed.append(filepath)
        return changed


# Istanza globale per uso semplificato
default_watcher = FileWatcher()


def watch_file(filepath: str):
    """Registra file per monitoraggio usando watcher default"""
    default_watcher.register_file(filepath)


def file_has_changed(filepath: str) -> bool:
    """Verifica cambio file usando watcher default"""
    return default_watcher.has_changed(filepath)