# src/providers/printful/variant_resolver.py
"""
Resolver semplice per variant_id usando solo file locali
Sostituisce catalog.py completamente
"""
import json
import os
from typing import Dict, Optional
import logging

logger = logging.getLogger(__name__)


class VariantResolver:
    """Risolve colore/taglia -> variant_id usando solo file locali"""
    
    def __init__(self, data_dir: str = "data/variants"):
        self.data_dir = data_dir
        self._mappings: Dict[str, Dict[str, Dict[str, int]]] = {}
        self._loaded = False
    
    def _load_mappings(self):
        """Carica tutti i mapping una volta sola"""
        if self._loaded:
            return
        
        logger.info("📁 Caricamento mapping variants locali...")
        
        # File da caricare
        files_to_load = {
            "tshirt": "tshirt.json",
            "hoodie": "hoodie.json", 
            "hat": "hat.json"  # Se esiste
        }
        
        for product_type, filename in files_to_load.items():
            filepath = os.path.join(self.data_dir, filename)
            
            if os.path.exists(filepath):
                try:
                    with open(filepath, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                    
                    mapping = data.get("mapping", {})
                    if mapping:
                        self._mappings[product_type] = mapping
                        total_variants = sum(len(sizes) for sizes in mapping.values())
                        logger.info(f"✅ {product_type}: {len(mapping)} colori, {total_variants} varianti")
                    else:
                        logger.warning(f"⚠️ {product_type}: mapping vuoto")
                        
                except Exception as e:
                    logger.error(f"❌ Errore caricamento {filepath}: {e}")
            else:
                logger.debug(f"📄 File non trovato: {filepath}")
        
        self._loaded = True
        total_types = len(self._mappings)
        logger.info(f"🎯 Mapping caricati: {total_types} tipi di prodotto")
    
    def get_variant_id(self, product_type: str, color: str, size: str) -> Optional[int]:
        """
        Risolve colore/taglia -> variant_id
        
        Args:
            product_type: 'tshirt', 'hoodie', 'hat'
            color: Nome colore
            size: Taglia
            
        Returns:
            variant_id o None se non trovato
        """
        self._load_mappings()
        
        # Cerca nel mapping
        product_mapping = self._mappings.get(product_type, {})
        color_mapping = product_mapping.get(color, {})
        variant_id = color_mapping.get(size)
        
        if variant_id:
            logger.debug(f"🎯 {product_type} {color}/{size} → {variant_id}")
        else:
            logger.warning(f"❌ Variant non trovato: {product_type} {color}/{size}")
        
        return variant_id
    
    def get_available_colors(self, product_type: str) -> list:
        """Ottiene colori disponibili per un tipo di prodotto"""
        self._load_mappings()
        mapping = self._mappings.get(product_type, {})
        return list(mapping.keys())
    
    def get_available_sizes(self, product_type: str, color: str) -> list:
        """Ottiene taglie disponibili per un colore"""
        self._load_mappings()
        mapping = self._mappings.get(product_type, {})
        color_mapping = mapping.get(color, {})
        return list(color_mapping.keys())
    
    def validate_variants(self, product_type: str, variants: list) -> Dict:
        """
        Valida lista di varianti (color, size)
        
        Args:
            product_type: Tipo prodotto
            variants: Lista di tuple (color, size)
            
        Returns:
            Dict con risultati validazione
        """
        self._load_mappings()
        
        valid = []
        invalid = []
        
        for color, size in variants:
            variant_id = self.get_variant_id(product_type, color, size)
            
            if variant_id:
                valid.append({
                    "color": color,
                    "size": size, 
                    "variant_id": variant_id
                })
            else:
                invalid.append({
                    "color": color,
                    "size": size,
                    "reason": "Combinazione non disponibile"
                })
        
        return {
            "product_type": product_type,
            "total": len(variants),
            "valid": valid,
            "invalid": invalid,
            "success": len(invalid) == 0
        }
    
    def get_stats(self) -> Dict:
        """Ottiene statistiche sui mapping caricati"""
        self._load_mappings()
        
        stats = {
            "product_types": len(self._mappings),
            "total_variants": 0,
            "by_product": {}
        }
        
        for product_type, mapping in self._mappings.items():
            variants_count = sum(len(sizes) for sizes in mapping.values())
            stats["total_variants"] += variants_count
            stats["by_product"][product_type] = {
                "colors": len(mapping),
                "variants": variants_count
            }
        
        return stats