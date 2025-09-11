# src/domain/models.py
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
from enum import Enum
from datetime import datetime


class ProductType(Enum):
    """Tipi di prodotto supportati"""
    TSHIRT = "tshirt"
    HOODIE = "hoodie" 
    HAT = "hat"


class PublishStatus(Enum):
    """Stati di pubblicazione"""
    PENDING = "pending"
    SUCCESS = "success"
    FAILED = "failed"
    PARTIAL = "partial"  # Alcune varianti fallite


class MockupStatus(Enum):
    """Stati generazione mockup"""
    NOT_REQUESTED = "not_requested"
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class ImagePlacement:
    """Definisce come posizionare un'immagine"""
    x: float  # Posizione X (0.0-1.0)
    y: float  # Posizione Y (0.0-1.0)
    scale: float  # Scala (0.0-1.0)
    width_inches: Optional[float] = None  # Larghezza in pollici
    height_inches: Optional[float] = None  # Altezza in pollici
    angle: float = 0.0  # Rotazione in gradi
    
    
@dataclass 
class PlacementRule:
    """Regole di posizionamento per una posizione specifica"""
    position: str  # 'front', 'back', 'left', 'right'
    main_image: ImagePlacement
    title_image: Optional[ImagePlacement] = None
    logo_image: Optional[ImagePlacement] = None
    text_image: Optional[ImagePlacement] = None
    additional_elements: Dict[str, ImagePlacement] = field(default_factory=dict)


@dataclass
class VariantSpec:
    """Specifica di una variante (colore/taglia)"""
    color: str
    size: str
    printful_variant_id: int
    retail_price_cents: int
    external_id: Optional[str] = None  # Per idempotenza
    
    def __post_init__(self):
        if not self.external_id:
            # Genera external_id automaticamente se non fornito
            from ..utils.idempotency import generate_variant_external_id
            self.external_id = generate_variant_external_id(
                f"{self.color}_{self.size}", self.printful_variant_id
            )


@dataclass
class AssetUrls:
    """URLs degli asset necessari per il prodotto"""
    main_image: str
    title_black: Optional[str] = None
    title_white: Optional[str] = None
    logo_black: Optional[str] = None
    logo_white: Optional[str] = None
    n1_black: Optional[str] = None
    n1_white: Optional[str] = None
    text_lightgray: Optional[str] = None
    text_darkgray: Optional[str] = None
    
    def get_title_for_color(self, color: str) -> Optional[str]:
        """Restituisce l'URL del titolo appropriato per il colore"""
        # Logica semplificata: colori chiari → titolo nero, scuri → titolo bianco
        light_colors = {'white', 'silver', 'natural', 'light gray', 'yellow'}
        is_light = color.lower() in light_colors
        return self.title_black if is_light else self.title_white
    
    def get_logo_for_color(self, color: str) -> Optional[str]:
        """Restituisce l'URL del logo appropriato per il colore"""
        light_colors = {'white', 'silver', 'natural', 'light gray', 'yellow'}
        is_light = color.lower() in light_colors
        return self.logo_black if is_light else self.logo_white
    
    def get_text_for_color(self, color: str) -> Optional[str]:
        """Restituisce l'URL del testo appropriato per il colore"""
        light_colors = {'white', 'silver', 'natural', 'light gray', 'yellow'}
        is_light = color.lower() in light_colors
        return self.text_darkgray if is_light else self.text_lightgray


@dataclass
class ProductSpec:
    """Specifica completa di un prodotto da pubblicare"""
    name: str
    slug: str  # Nome normalizzato per external_id
    product_type: ProductType
    description: str
    assets: AssetUrls
    variants: List[VariantSpec]
    placement_rules: List[PlacementRule]
    external_id: Optional[str] = None
    tags: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def __post_init__(self):
        if not self.external_id:
            from ..utils.idempotency import generate_product_external_id
            self.external_id = generate_product_external_id(self.slug)
    
    def get_placement_for_position(self, position: str) -> Optional[PlacementRule]:
        """Ottiene le regole di posizionamento per una posizione specifica"""
        return next((rule for rule in self.placement_rules if rule.position == position), None)
    
    def get_variants_for_color(self, color: str) -> List[VariantSpec]:
        """Ottiene tutte le varianti per un colore specifico"""
        return [v for v in self.variants if v.color.lower() == color.lower()]


@dataclass
class PublishedVariant:
    """Informazioni su una variante pubblicata"""
    variant_spec: VariantSpec
    printful_sync_variant_id: int
    status: PublishStatus
    error_message: Optional[str] = None


@dataclass
class PublishedProduct:
    """Informazioni su un prodotto pubblicato"""
    product_spec: ProductSpec
    printful_sync_product_id: int
    status: PublishStatus
    published_variants: List[PublishedVariant]
    created_at: datetime
    error_message: Optional[str] = None
    
    @property
    def success_count(self) -> int:
        """Numero di varianti pubblicate con successo"""
        return len([v for v in self.published_variants if v.status == PublishStatus.SUCCESS])
    
    @property
    def total_variants(self) -> int:
        """Numero totale di varianti"""
        return len(self.published_variants)
    
    @property
    def is_fully_successful(self) -> bool:
        """True se tutte le varianti sono state pubblicate con successo"""
        return self.status == PublishStatus.SUCCESS and self.success_count == self.total_variants


@dataclass
class MockupTask:
    """Task di generazione mockup"""
    task_key: str
    product_id: int
    variant_ids: List[int]
    status: MockupStatus
    created_at: datetime
    mockup_urls: List[str] = field(default_factory=list)
    local_paths: List[str] = field(default_factory=list)
    error_message: Optional[str] = None


@dataclass
class PublishRequest:
    """Richiesta di pubblicazione di uno o più prodotti"""
    products: List[ProductSpec]
    generate_mockups: bool = True
    dry_run: bool = False
    batch_size: int = 5  # Numero di prodotti da processare in parallelo
    
    @property
    def total_products(self) -> int:
        return len(self.products)
    
    @property 
    def total_variants(self) -> int:
        return sum(len(p.variants) for p in self.products)


@dataclass
class PublishResult:
    """Risultato di una richiesta di pubblicazione"""
    request: PublishRequest
    published_products: List[PublishedProduct]
    mockup_tasks: List[MockupTask]
    started_at: datetime
    completed_at: Optional[datetime] = None
    
    @property
    def success_products(self) -> List[PublishedProduct]:
        """Prodotti pubblicati completamente con successo"""
        return [p for p in self.published_products if p.is_fully_successful]
    
    @property
    def failed_products(self) -> List[PublishedProduct]:
        """Prodotti completamente falliti"""
        return [p for p in self.published_products if p.status == PublishStatus.FAILED]
    
    @property
    def partial_products(self) -> List[PublishedProduct]:
        """Prodotti parzialmente riusciti"""
        return [p for p in self.published_products if p.status == PublishStatus.PARTIAL]
    
    @property
    def summary(self) -> Dict[str, int]:
        """Riassunto dei risultati"""
        return {
            "total_products": len(self.published_products),
            "success_products": len(self.success_products),
            "failed_products": len(self.failed_products), 
            "partial_products": len(self.partial_products),
            "total_variants": sum(p.total_variants for p in self.published_products),
            "success_variants": sum(p.success_count for p in self.published_products),
            "mockup_tasks": len(self.mockup_tasks)
        }


@dataclass
class CatalogVariant:
    """Informazioni di una variante dal catalog Printful"""
    id: int
    name: str
    color: str
    size: str
    availability_status: str
    price: str  # Prezzo wholesale in formato "X.XX"
    currency: str = "USD"
    
    @property
    def is_available(self) -> bool:
        """True se la variante è disponibile per l'ordine"""
        return self.availability_status.lower() in ['active', 'available']
    
    @property
    def wholesale_price_cents(self) -> int:
        """Prezzo wholesale in centesimi"""
        return int(float(self.price) * 100)


@dataclass
class CatalogProduct:
    """Informazioni di un prodotto dal catalog Printful"""
    id: int
    type: str
    brand: str
    model: str
    image: str
    variant_count: int
    currency: str
    variants: List[CatalogVariant] = field(default_factory=list)
    
    def get_variant_by_color_size(self, color: str, size: str) -> Optional[CatalogVariant]:
        """Trova una variante specifica per colore e taglia"""
        color_norm = color.lower().strip()
        size_norm = size.upper().strip()
        
        for variant in self.variants:
            if (variant.color.lower().strip() == color_norm and 
                variant.size.upper().strip() == size_norm and 
                variant.is_available):
                return variant
        return None
    
    def get_colors(self) -> List[str]:
        """Ottiene tutti i colori disponibili"""
        return list(set(v.color for v in self.variants if v.is_available))
    
    def get_sizes_for_color(self, color: str) -> List[str]:
        """Ottiene tutte le taglie per un colore specifico"""
        color_norm = color.lower().strip()
        return [v.size for v in self.variants 
                if v.color.lower().strip() == color_norm and v.is_available]


# Modelli per la gestione degli errori
@dataclass
class ApiError:
    """Errore generico dell'API"""
    code: int
    message: str
    details: Optional[Dict[str, Any]] = None
    endpoint: Optional[str] = None
    retry_after: Optional[int] = None  # Secondi prima del prossimo tentativo


class PrintfulApiException(Exception):
    """Eccezione specifica per errori API Printful"""
    def __init__(self, error: ApiError):
        self.error = error
        super().__init__(f"Printful API Error {error.code}: {error.message}")


class RateLimitException(PrintfulApiException):
    """Eccezione per rate limiting"""
    pass


class ValidationException(Exception):
    """Eccezione per errori di validazione dei dati"""
    pass