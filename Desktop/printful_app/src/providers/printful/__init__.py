# src/providers/printful/__init__.py
"""
Provider Printful per OnlyOne

Versione semplificata che usa solo file locali per variant mapping.
Non dipende da API v2 catalog.
"""

from .api_client import PrintfulApiClient
from .products import PrintfulProducts
from .mockups import PrintfulMockups
from .webhooks import PrintfulWebhooks
from .file_library import PrintfulFileLibrary
from .mapper import PrintfulMapper
from .variant_resolver import VariantResolver

# Versioni API supportate
API_V1_BASE_URL = "https://api.printful.com"
API_V2_BASE_URL = "https://api.printful.com/v2"

__version__ = "1.0.0"
__author__ = "OnlyOne Team"

# Configurazione default rate limiting
DEFAULT_RATE_LIMIT_CONFIG = {
    "max_retries": 5,
    "backoff_base_delay": 1.0,
    "backoff_max_delay": 60.0,
    "jitter_enabled": True,
    "timeout_seconds": 30
}

# Configurazione default mockup
DEFAULT_MOCKUP_CONFIG = {
    "timeout_seconds": 300,
    "poll_interval_seconds": 5,
    "max_concurrent_tasks": 3,
    "format": "jpg",
    "background_color": "ffffff"
}

# Mapping dei product type ai catalog product ID Printful
CATALOG_PRODUCT_MAPPING = {
    "tshirt": {
        "catalog_product_id": 12,  # Gildan 64000 Softstyle T-Shirt
        "brand": "Gildan",
        "model": "64000"
    },
    "hoodie": {
        "catalog_product_id": 146,  # Gildan 18000 Heavy Blend Crewneck
        "brand": "Gildan", 
        "model": "18500"
    },
    "sweetshirt": {
        "catalog_product_id": 145,
        "brand": "Gildan",
        "model": "18000"
    }
}

# File placement types per Printful API
PLACEMENT_TYPES = {
    "front": "front",
    "back": "back", 
    "left": "left",
    "right": "right",
    "sleeve_left": "sleeve_left",
    "sleeve_right": "sleeve_right",
    "label_inside": "label_inside",
    "label_outside": "label_outside"
}

# Colori considerati "light" che richiedono elementi scuri
LIGHT_COLORS = {
    'white', 'silver', 'natural', 'light gray', 'light grey', 'cream',
    'ivory', 'beige', 'yellow', 'light yellow', 'light blue', 'light pink', 
    'light green', 'mint', 'pale', 'off white', 'heather grey', 'heather gray',
    'sand', 'tan', 'khaki', 'light khaki', 'athletic heather', 'ash'
}


class PrintfulProvider:
    """
    Classe principale che coordina tutti i servizi Printful.
    Versione semplificata senza dipendenze da catalog API v2.
    """
    
    def __init__(self, 
                 api_token: str,
                 store_id: str = None,
                 rate_limit_config: dict = None,
                 mockup_config: dict = None):
        """
        Inizializza il provider Printful
        
        Args:
            api_token: Token API Printful
            store_id: ID store (opzionale, solo per token account-level)
            rate_limit_config: Configurazione rate limiting
            mockup_config: Configurazione mockup
        """
        self.api_token = api_token
        self.store_id = store_id
        
        # Merge delle configurazioni con i default
        self.rate_limit_config = {**DEFAULT_RATE_LIMIT_CONFIG, **(rate_limit_config or {})}
        self.mockup_config = {**DEFAULT_MOCKUP_CONFIG, **(mockup_config or {})}
        
        # Inizializza client API
        self.client = PrintfulApiClient(
            api_token=api_token,
            store_id=store_id,
            **self.rate_limit_config
        )
        
        # Inizializza servizi specifici
        self.products = PrintfulProducts(self.client)
        self.mockups = PrintfulMockups(self.client, **self.mockup_config)
        self.webhooks = PrintfulWebhooks(self.client)
        self.file_library = PrintfulFileLibrary(self.client)
        self.mapper = PrintfulMapper()
        
        # Usa VariantResolver invece di Catalog
        self.variant_resolver = VariantResolver()
    
    async def initialize(self):
        """Inizializzazione asincrona del provider"""
        # Verifica connessione API
        await self.client.verify_connection()
        
        # Carica variant mappings locali
        stats = self.variant_resolver.get_stats()
        
        print(f"✅ PrintfulProvider inizializzato:")
        print(f"   📁 Variant types: {stats['product_types']}")
        print(f"   🎯 Total variants: {stats['total_variants']}")
    
    async def __aenter__(self):
        """Async context manager entry"""
        await self.initialize()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit"""
        await self.close()
    
    async def close(self):
        """Chiude il provider e libera risorse"""
        try:
            if hasattr(self, 'client') and self.client:
                await self.client.close()
                print("🔒 PrintfulProvider chiuso correttamente")
        except Exception as e:
            print(f"⚠️ Errore chiusura provider: {e}")
    
    def get_catalog_product_id(self, product_type: str) -> int:
        """Ottiene il catalog product ID per un tipo di prodotto"""
        mapping = CATALOG_PRODUCT_MAPPING.get(product_type)
        if not mapping:
            raise ValueError(f"Product type non supportato: {product_type}")
        return mapping["catalog_product_id"]
    
    def is_light_color(self, color: str) -> bool:
        """Determina se un colore è considerato chiaro"""
        return color.lower().strip() in LIGHT_COLORS
    
    # Metodi di convenienza per variant resolution
    def get_variant_id(self, product_type: str, color: str, size: str) -> int:
        """Ottiene variant_id per combinazione colore/taglia"""
        variant_id = self.variant_resolver.get_variant_id(product_type, color, size)
        if variant_id is None:
            raise ValueError(f"Variant non trovato: {product_type} {color}/{size}")
        return variant_id
    
    def get_available_colors(self, product_type: str) -> list:
        """Ottiene colori disponibili"""
        return self.variant_resolver.get_available_colors(product_type)
    
    def get_available_sizes(self, product_type: str, color: str) -> list:
        """Ottiene taglie disponibili per un colore"""
        return self.variant_resolver.get_available_sizes(product_type, color)
    
    def validate_variants(self, product_type: str, variants: list) -> dict:
        """Valida lista di varianti"""
        return self.variant_resolver.validate_variants(product_type, variants)


# Factory function per creare il provider con configurazione da environment
def create_provider_from_env():
    """
    Crea un'istanza di PrintfulProvider usando variabili d'ambiente
    """
    import os
    
    api_token = os.getenv("PRINTFUL_TOKEN")
    if not api_token:
        raise ValueError("PRINTFUL_TOKEN non trovato nelle variabili d'ambiente")
    
    store_id = os.getenv("PRINTFUL_STORE_ID")
    
    # Configurazione rate limiting da env
    rate_limit_config = {
        "max_retries": int(os.getenv("MAX_RETRIES", 5)),
        "backoff_base_delay": float(os.getenv("BACKOFF_BASE_DELAY", 1.0)),
        "backoff_max_delay": float(os.getenv("BACKOFF_MAX_DELAY", 60.0)),
        "jitter_enabled": os.getenv("JITTER_ENABLED", "true").lower() == "true",
        "timeout_seconds": int(os.getenv("TIMEOUT_SECONDS", 30))
    }
    
    # Configurazione mockup da env
    mockup_config = {
        "timeout_seconds": int(os.getenv("MOCKUP_TIMEOUT_SECONDS", 300)),
        "poll_interval_seconds": int(os.getenv("MOCKUP_POLL_INTERVAL_SECONDS", 5)),
        "max_concurrent_tasks": int(os.getenv("MOCKUP_MAX_CONCURRENT_TASKS", 3))
    }
    
    return PrintfulProvider(
        api_token=api_token,
        store_id=store_id,
        rate_limit_config=rate_limit_config,
        mockup_config=mockup_config
    )


# Esporta tutto quello che serve
__all__ = [
    "PrintfulProvider",
    "PrintfulApiClient", 
    "PrintfulProducts",
    "PrintfulMockups", 
    "PrintfulWebhooks",
    "PrintfulFileLibrary",
    "PrintfulMapper",
    "VariantResolver",
    "create_provider_from_env",
    "CATALOG_PRODUCT_MAPPING",
    "PLACEMENT_TYPES",
    "LIGHT_COLORS"
]