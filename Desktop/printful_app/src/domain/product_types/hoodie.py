# src/domain/product_types/hoodie.py
from typing import List, Dict, Any
import os
import json
from ..models import (
    ProductSpec, VariantSpec, AssetUrls, PlacementRule, 
    ImagePlacement, ProductType
)
from ...utils.idempotency import slugify


class HoodieProductBuilder:
    """Builder per creare ProductSpec per Hoodie"""
    
    def __init__(self, data_dir: str = "data"):
        self.data_dir = data_dir
        self.variant_mapping = self._load_variant_mapping()
        self.placement_config = self._load_placement_config()
        
    def _load_variant_mapping(self) -> Dict[str, Dict[str, int]]:
        """Carica il mapping colore/taglia -> variant_id da file"""
        mapping_file = os.path.join(self.data_dir, "variants", "hoodie.json")
        if os.path.exists(mapping_file):
            with open(mapping_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        return {}
    
    def _load_placement_config(self) -> Dict[str, Any]:
        """Carica la configurazione di posizionamento"""
        config_file = os.path.join(self.data_dir, "placement_maps", "hoodie.json")
        if os.path.exists(config_file):
            with open(config_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        
        # Configurazione di default se file non esiste
        return self._get_default_placement_config()
    
    def _get_default_placement_config(self) -> Dict[str, Any]:
        """Configurazione di posizionamento di default per Hoodie"""
        return {
            "positions": ["front", "back"],
            "front": {
                "main_image": {
                    "x": 0.869,  # Angolo alto destra (simile a t-shirt)
                    "y": 0.3,    # Leggermente più in basso per il cappuccio
                    "scale": 0.25  # Leggermente più piccolo
                },
                "title": {
                    "x": 0.869,
                    "y": 0.45,   # Sotto l'immagine principale
                    "scale": 0.30
                },
                "text": {
                    "x": 0.869, 
                    "y": 0.49,   # Sotto il titolo
                    "scale": 0.18
                }
            },
            "back": {
                "main_image": {
                    "x": 0.5,
                    "y": 0.45,   # Più in alto per evitare il cappuccio
                    "scale": 1.0,
                    "use_dimensions": True
                },
                "logo": {
                    "x": 0.869,
                    "y": 0.92,   # Più in alto rispetto alla t-shirt
                    "scale": 0.22 # Leggermente più grande
                },
                "n1": {
                    "x": 0.131,
                    "y": 0.91,
                    "scale": 0.12
                }
            }
        }
    
    def build_from_manifest_item(self, manifest_item: Dict[str, Any]) -> ProductSpec:
        """Crea ProductSpec da un elemento del manifest"""
        name = manifest_item["name"]
        slug = slugify(name)
        
        # Costruisci AssetUrls
        assets = AssetUrls(
            main_image=manifest_item["assets"]["main_image"],
            title_black=manifest_item["assets"].get("title_black"),
            title_white=manifest_item["assets"].get("title_white"),
            logo_black=manifest_item["assets"].get("logo_black"),
            logo_white=manifest_item["assets"].get("logo_white"),
            n1_black=manifest_item["assets"].get("n1_black"),
            n1_white=manifest_item["assets"].get("n1_white"),
            text_lightgray=manifest_item["assets"].get("text_lightgray"),
            text_darkgray=manifest_item["assets"].get("text_darkgray")
        )
        
        # Costruisci varianti
        variants = []
        for variant_def in manifest_item.get("variants", []):
            color = variant_def["color"]
            size = variant_def["size"]
            
            # Trova variant_id dal mapping
            variant_id = self._get_variant_id(color, size)
            if variant_id is None:
                raise ValueError(f"Variant ID non trovato per Hoodie {color}/{size}")
            
            variant = VariantSpec(
                color=color,
                size=size,
                printful_variant_id=variant_id,
                retail_price_cents=variant_def.get("price_cents", 3500)  # Hoodie più costosa
            )
            variants.append(variant)
        
        # Costruisci regole di posizionamento
        placement_rules = self._build_placement_rules()
        
        return ProductSpec(
            name=name,
            slug=slug,
            product_type=ProductType.HOODIE,
            description=self._generate_description(name),
            assets=assets,
            variants=variants,
            placement_rules=placement_rules,
            tags=manifest_item.get("tags", []),
            metadata=manifest_item.get("metadata", {})
        )
    
    def build_from_legacy_data(self, 
                              image_path: str, 
                              title_paths: Dict[str, str],
                              colors: List[str], 
                              sizes: List[str]) -> ProductSpec:
        """Crea ProductSpec da dati legacy (compatibilità con sistema esistente)"""
        
        # Estrai nome dal percorso immagine
        filename = os.path.basename(image_path)
        name = os.path.splitext(filename)[0]
        slug = slugify(name)
        
        # Costruisci AssetUrls - assumendo struttura standard
        assets = AssetUrls(
            main_image=image_path,
            title_black=title_paths.get("black_title"),
            title_white=title_paths.get("white_title"),
            # Asset fissi - dovrebbero essere configurati
            logo_black="generate/logo_black.png",
            logo_white="generate/logo_white.png", 
            n1_black="generate/n1_black.png",
            n1_white="generate/n1_white.png",
            text_lightgray="generate/the_only_one_text_lightgray.png",
            text_darkgray="generate/the_only_one_text_darkgray.png"
        )
        
        # Genera tutte le combinazioni colore/taglia
        variants = []
        for color in colors:
            for size in sizes:
                variant_id = self._get_variant_id(color, size)
                if variant_id is not None:
                    variant = VariantSpec(
                        color=color,
                        size=size, 
                        printful_variant_id=variant_id,
                        retail_price_cents=3500  # Hoodie default price
                    )
                    variants.append(variant)
        
        if not variants:
            raise ValueError(f"Nessuna variante valida trovata per Hoodie {name}")
        
        placement_rules = self._build_placement_rules()
        
        return ProductSpec(
            name=name,
            slug=slug,
            product_type=ProductType.HOODIE,
            description=self._generate_description(name),
            assets=assets,
            variants=variants,
            placement_rules=placement_rules
        )
    
    def _get_variant_id(self, color: str, size: str) -> int:
        """Ottiene variant_id dal mapping"""
        color_mapping = self.variant_mapping.get(color)
        if color_mapping:
            return color_mapping.get(size)
        return None
    
    def _build_placement_rules(self) -> List[PlacementRule]:
        """Costruisce le regole di posizionamento dai config"""
        rules = []
        
        for position in self.placement_config.get("positions", ["front", "back"]):
            position_config = self.placement_config.get(position, {})
            
            # Main image (obbligatoria)
            main_config = position_config.get("main_image", {})
            main_placement = ImagePlacement(
                x=main_config.get("x", 0.5),
                y=main_config.get("y", 0.5),
                scale=main_config.get("scale", 0.5),
                width_inches=main_config.get("width_inches"),
                height_inches=main_config.get("height_inches"),
                angle=main_config.get("angle", 0.0)
            )
            
            # Elementi opzionali
            title_placement = None
            title_config = position_config.get("title")
            if title_config:
                title_placement = ImagePlacement(
                    x=title_config.get("x", 0.5),
                    y=title_config.get("y", 0.5),
                    scale=title_config.get("scale", 0.3),
                    angle=title_config.get("angle", 0.0)
                )
            
            logo_placement = None
            logo_config = position_config.get("logo")
            if logo_config:
                logo_placement = ImagePlacement(
                    x=logo_config.get("x", 0.5),
                    y=logo_config.get("y", 0.9),
                    scale=logo_config.get("scale", 0.15),
                    angle=logo_config.get("angle", 0.0)
                )
            
            text_placement = None
            text_config = position_config.get("text")
            if text_config:
                text_placement = ImagePlacement(
                    x=text_config.get("x", 0.5),
                    y=text_config.get("y", 0.7),
                    scale=text_config.get("scale", 0.2),
                    angle=text_config.get("angle", 0.0)
                )
            
            # Elementi aggiuntivi
            additional_elements = {}
            for element_name, element_config in position_config.items():
                if element_name not in ["main_image", "title", "logo", "text"]:
                    additional_elements[element_name] = ImagePlacement(
                        x=element_config.get("x", 0.5),
                        y=element_config.get("y", 0.5),
                        scale=element_config.get("scale", 0.2),
                        angle=element_config.get("angle", 0.0)
                    )
            
            rule = PlacementRule(
                position=position,
                main_image=main_placement,
                title_image=title_placement,
                logo_image=logo_placement, 
                text_image=text_placement,
                additional_elements=additional_elements
            )
            rules.append(rule)
        
        return rules
    
    def _generate_description(self, product_name: str) -> str:
        """Genera descrizione prodotto OnlyOne per Hoodie"""
        return f"""<p><strong>{product_name} – The Only One Hoodie</strong></p>
<p>Una felpa con cappuccio unica, creata una sola volta.</p>
<p>Non appena diventa tua, sparisce per sempre dallo store.</p>
<p>Un design pensato per chi vuole distinguersi e possedere qualcosa che racconta davvero chi sei.</p>
<p>Solo chi sceglie {product_name} entra nella storia di OnlyOne.</p>
<p>Comfort e stile in un capo destinato a restare unico.</p>
<p><strong>The Only One</strong></p>

<p>High-quality {product_name} design on premium hoodie. Soft fleece interior and durable print.</p>"""
    
    def get_available_colors(self) -> List[str]:
        """Ottiene tutti i colori disponibili dal mapping"""
        return list(self.variant_mapping.keys())
    
    def get_available_sizes_for_color(self, color: str) -> List[str]:
        """Ottiene tutte le taglie disponibili per un colore"""
        color_mapping = self.variant_mapping.get(color, {})
        return list(color_mapping.keys())
    
    def validate_variant(self, color: str, size: str) -> bool:
        """Valida se una combinazione colore/taglia è disponibile"""
        return self._get_variant_id(color, size) is not None