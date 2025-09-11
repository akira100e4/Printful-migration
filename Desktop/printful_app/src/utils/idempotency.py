# src/utils/idempotency.py
import re
import hashlib
from typing import Optional, Dict, Any
import json


def slugify(text: str) -> str:
    """
    Converte testo in slug normalizzato per idempotenza.
    IDENTICA alla funzione esistente per garantire coerenza.
    
    Args:
        text: Testo da convertire
        
    Returns:
        Slug normalizzato (lowercase, solo lettere/numeri/underscore)
    """
    if not text:
        return ""
    
    # Converti in minuscolo
    text = text.lower()
    
    # Rimuovi caratteri non alfanumerici e sostituisci spazi con underscore
    text = re.sub(r'[^a-z0-9\s]', '', text)
    
    # Sostituisci spazi (anche multipli) con underscore
    text = re.sub(r'\s+', '_', text)
    
    # Rimuovi underscore iniziali e finali
    text = text.strip('_')
    
    return text


def generate_product_external_id(product_slug: str, prefix: str = "onlyone") -> str:
    """
    Genera external_id deterministico per prodotto.
    
    Args:
        product_slug: Slug normalizzato del prodotto
        prefix: Prefisso per namespace (default: "onlyone")
        
    Returns:
        External ID nel formato "{prefix}:{slug}"
    """
    if not product_slug:
        raise ValueError("product_slug non può essere vuoto")
    
    # Assicura che lo slug sia normalizzato
    normalized_slug = slugify(product_slug)
    
    if not normalized_slug:
        raise ValueError(f"Slug normalizzato vuoto per: {product_slug}")
    
    return f"{prefix}:{normalized_slug}"


def generate_variant_external_id(variant_key: str, variant_id: int, prefix: str = "onlyone") -> str:
    """
    Genera external_id deterministico per variante.
    
    Args:
        variant_key: Chiave variante (es. "black_m", "white_l")
        variant_id: ID variante Printful
        prefix: Prefisso per namespace
        
    Returns:
        External ID nel formato "{prefix}:{variant_key}:{variant_id}"
    """
    if not variant_key:
        raise ValueError("variant_key non può essere vuoto")
    
    if variant_id <= 0:
        raise ValueError("variant_id deve essere positivo")
    
    # Normalizza la chiave variante
    normalized_key = slugify(variant_key)
    
    if not normalized_key:
        raise ValueError(f"Chiave variante normalizzata vuota per: {variant_key}")
    
    return f"{prefix}:{normalized_key}:{variant_id}"


def generate_variant_key(color: str, size: str) -> str:
    """
    Genera chiave standardizzata per variante da colore e taglia.
    
    Args:
        color: Colore della variante
        size: Taglia della variante
        
    Returns:
        Chiave nel formato "{color}_{size}" normalizzata
    """
    if not color or not size:
        raise ValueError("Colore e taglia sono obbligatori")
    
    # Normalizza singolarmente
    color_slug = slugify(color)
    size_slug = slugify(size)
    
    if not color_slug or not size_slug:
        raise ValueError(f"Normalizzazione fallita: {color} -> {color_slug}, {size} -> {size_slug}")
    
    return f"{color_slug}_{size_slug}"


def calculate_payload_checksum(payload: Dict[str, Any]) -> str:
    """
    Calcola checksum MD5 di un payload per rilevare modifiche.
    
    Args:
        payload: Dictionary del payload
        
    Returns:
        Hash MD5 esadecimale
    """
    try:
        # Converti in JSON normalizzato (ordinato)
        json_str = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        
        # Calcola MD5
        md5_hash = hashlib.md5(json_str.encode('utf-8')).hexdigest()
        
        return md5_hash
        
    except Exception as e:
        raise ValueError(f"Errore calcolo checksum: {e}")


def calculate_file_checksum(filepath: str) -> str:
    """
    Calcola checksum MD5 di un file per rilevare modifiche.
    
    Args:
        filepath: Percorso del file
        
    Returns:
        Hash MD5 esadecimale del file
    """
    try:
        md5_hash = hashlib.md5()
        
        with open(filepath, 'rb') as f:
            # Leggi file a blocchi per gestire file grandi
            for chunk in iter(lambda: f.read(4096), b""):
                md5_hash.update(chunk)
        
        return md5_hash.hexdigest()
        
    except Exception as e:
        raise ValueError(f"Errore calcolo checksum file {filepath}: {e}")


def calculate_url_checksum(url: str) -> str:
    """
    Calcola checksum di un URL per caching/idempotenza.
    
    Args:
        url: URL da processare
        
    Returns:
        Hash MD5 dell'URL
    """
    if not url:
        raise ValueError("URL non può essere vuoto")
    
    return hashlib.md5(url.encode('utf-8')).hexdigest()


def is_valid_external_id(external_id: str, expected_prefix: str = "onlyone") -> bool:
    """
    Valida formato di un external_id.
    
    Args:
        external_id: ID da validare
        expected_prefix: Prefisso atteso
        
    Returns:
        True se il formato è valido
    """
    if not external_id:
        return False
    
    # Pattern atteso: prefix:slug o prefix:slug:variant_id
    pattern = rf"^{re.escape(expected_prefix)}:[a-z0-9_]+(?::[0-9]+)?$"
    
    return bool(re.match(pattern, external_id))


def extract_slug_from_external_id(external_id: str, expected_prefix: str = "onlyone") -> Optional[str]:
    """
    Estrae lo slug da un external_id.
    
    Args:
        external_id: ID da cui estrarre lo slug
        expected_prefix: Prefisso atteso
        
    Returns:
        Slug estratto o None se formato non valido
    """
    if not is_valid_external_id(external_id, expected_prefix):
        return None
    
    try:
        # Rimuovi prefisso
        without_prefix = external_id[len(expected_prefix) + 1:]  # +1 per il ":"
        
        # Se c'è variant_id, prendilo solo la parte dello slug
        if ":" in without_prefix:
            slug, _ = without_prefix.split(":", 1)
        else:
            slug = without_prefix
        
        return slug
        
    except Exception:
        return None


def generate_batch_id() -> str:
    """
    Genera ID univoco per un batch di operazioni.
    
    Returns:
        Timestamp-based batch ID
    """
    from datetime import datetime
    
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    # Aggiungi hash casuale per unicità
    import random
    random_suffix = hashlib.md5(str(random.random()).encode()).hexdigest()[:6]
    
    return f"batch_{timestamp}_{random_suffix}"


def normalize_color_name(color: str) -> str:
    """
    Normalizza nome colore per matching coerente.
    
    Args:
        color: Nome colore da normalizzare
        
    Returns:
        Nome colore normalizzato
    """
    if not color:
        return ""
    
    # Conversioni comuni
    color = color.lower().strip()
    
    # Standardizza varianti comuni
    color_mappings = {
        'grey': 'gray',
        'silver': 'light_gray', 
        'natural': 'cream',
        'off_white': 'cream',
        'heather_grey': 'heather_gray',
        'light_grey': 'light_gray'
    }
    
    normalized = slugify(color)
    return color_mappings.get(normalized, normalized)


def normalize_size_name(size: str) -> str:
    """
    Normalizza nome taglia per matching coerente.
    
    Args:
        size: Taglia da normalizzare
        
    Returns:
        Taglia normalizzata
    """
    if not size:
        return ""
    
    size = size.upper().strip()
    
    # Standardizza varianti comuni
    size_mappings = {
        'EXTRA_SMALL': 'XS',
        'SMALL': 'S', 
        'MEDIUM': 'M',
        'LARGE': 'L',
        'EXTRA_LARGE': 'XL',
        '2X': '2XL',
        '3X': '3XL',
        'ONE_SIZE': 'OS',
        'ONESIZE': 'OS'
    }
    
    return size_mappings.get(size, size)


class IdempotencyTracker:
    """
    Tracker per operazioni idempotenti con cache locale.
    Utile per evitare duplicazioni durante batch processing.
    """
    
    def __init__(self):
        self._processed_ids = set()
        self._checksums = {}
    
    def is_processed(self, external_id: str) -> bool:
        """Verifica se un external_id è già stato processato"""
        return external_id in self._processed_ids
    
    def mark_processed(self, external_id: str, checksum: str = None):
        """Marca un external_id come processato"""
        self._processed_ids.add(external_id)
        if checksum:
            self._checksums[external_id] = checksum
    
    def has_changed(self, external_id: str, new_checksum: str) -> bool:
        """Verifica se un elemento è cambiato rispetto alla cache"""
        if external_id not in self._checksums:
            return True  # Nuovo elemento
        
        return self._checksums[external_id] != new_checksum
    
    def get_processed_count(self) -> int:
        """Ottiene numero di elementi processati"""
        return len(self._processed_ids)
    
    def clear(self):
        """Pulisce il tracker"""
        self._processed_ids.clear()
        self._checksums.clear()
    
    def get_summary(self) -> Dict[str, int]:
        """Ottiene sommario dello stato"""
        return {
            "processed_ids": len(self._processed_ids),
            "cached_checksums": len(self._checksums)
        }


# Istanza globale per uso semplificato
default_tracker = IdempotencyTracker()


# Utility functions che usano il tracker default
def mark_processed(external_id: str, checksum: str = None):
    """Marca come processato usando il tracker default"""
    default_tracker.mark_processed(external_id, checksum)


def is_processed(external_id: str) -> bool:
    """Verifica se processato usando il tracker default"""
    return default_tracker.is_processed(external_id)


def has_changed(external_id: str, new_checksum: str) -> bool:
    """Verifica cambio usando il tracker default"""
    return default_tracker.has_changed(external_id, new_checksum)