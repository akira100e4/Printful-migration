# src/domain/product_types/hat.py
from typing import List, Dict, Any
import os
import json
from ..models import (
    ProductSpec, VariantSpec, AssetUrls, PlacementRule, 
    ImagePlacement, ProductType
)
from ...utils.idempotency import slugify


class HatProductBuilder:
    """Builder per creare ProductSpec per Hat (Cappelli)"""
    
    def __init__(self, data_dir: str = "data"):
        self.data_dir = data_dir
        self.variant_mapping = self._load_variant_mapping()
        self.placement_config = self._load_placement_config()
        
    def _load_variant_mapping(self) -> Dict[str, Dict[str, int]]:
        """Carica il mapping colore/taglia -> variant_id da file"""
        mapping_file = os.path.join(self.data_dir, "variants", "hat.json")
        if os.path.exists(mapping_file):
            with open(mapping_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        return {}
    
    def _load_placement_config(self) -> Dict[str, Any]:
        """Carica la configurazione di posizionamento"""
        config_file = os.path.join(self.data_dir, "placement_maps", "hat.json")
        if os.path.exists(config_file):
            with open(config_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        
        # Configurazione di default se file non esiste
        return self._get_default_placement_config()
    
    def _get_default_placement_config(self) -> Dict[str, Any]:
        """Configurazione di posizionamento di default per Hat"""
        return {
            "positions": ["front", "back"],
            "front": {
                "main_image": {
                    "x": 0.5,
                    "y": 0.4,     # Centrato sulla visiera
                    "scale": 0.35
                },
                "text": {
                    "x": 0.5, 
                    "y": 0.65,    # Sotto l'immagine principale
                    "scale": 0.25
                }
            },
            "back": {
                "main_image": {
                    "x": 0.5,
                    "y": 0.5,     # Centrato sul retro
                    "scale": 0.3
                }
            }
        }
    
    def build_from_manifest_item(self, manifest_item: Dict[str, Any]) -> ProductSpec:
        """Crea ProductSpec da un elemento del manifest"""
        name = manifest_item["name"]
        slug = slugify(name)
        
        # Per i cappelli, usiamo solo l'immagine principale e il testo
        # Non servono titoli curvi o elementi complessi
        assets = AssetUrls(
            main_image=manifest_item["assets"]["main_image"],
            text_lightgray=manifest_item["assets"].get("text_lightgray"),
            text_darkgray=manifest_item["assets"].get("text_darkgray")
        )
        
        # Costruisci varianti - i cappelli di solito hanno solo colori, non taglie
        variants = []
        for variant_def in manifest_item.get("variants", []):
            color = variant_def["color"]
            size = variant_def.get("size", "One Size")  # Default per cappelli
            
            # Trova variant_id dal mapping
            variant_id = self._get_variant_id(color, size)
            if variant_id is None:
                raise ValueError(f"Variant ID non trovato per Hat {color}/{size}")
            
            variant = VariantSpec(
                color=color,
                size=size,
                printful_variant_id=variant_id,
                retail_price_cents=variant_def.get("price_cents", 2000)  # Cappelli meno costosi
            )
            variants.append(variant)
        
        # Costruisci regole di posizionamento
        placement_rules = self._build_placement_rules()
        
        return ProductSpec(
            name=name,
            slug=slug,
            product_type=ProductType.HAT,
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
                              sizes: List[str] = None) -> ProductSpec:
        """Crea ProductSpec da dati legacy (compatibilità con sistema esistente)"""
        
        # Estrai nome dal percorso immagine
        filename = os.path.basename(image_path)
        name = os.path.splitext(filename)[0]
        slug = slugify(name)
        
        # Per i cappelli, usiamo solo immagine principale e testo
        assets = AssetUrls(
            main_image=image_path,
            text_lightgray="generate/the_only_one_text_lightgray.png",
            text_darkgray="generate/the_only_one_text_darkgray.png"
        )
        
        # I cappelli di solito sono "One Size" 
        if sizes is None:
            sizes = ["One Size"]
        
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
                        retail_price_cents=2000  # Hat default price
                    )
                    variants.append(variant)
        
        if not variants:
            raise ValueError(f"Nessuna variante valida trovata per Hat {name}")
        
        placement_rules = self._build_placement_rules()
        
        return ProductSpec(
            name=name,
            slug=slug,
            product_type=ProductType.HAT,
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
                scale=main_config.get("scale", 0.4),
                angle=main_config.get("angle", 0.0)
            )
            
            # Per i cappelli, di solito solo testo, non titoli curvi
            text_placement = None
            text_config = position_config.get("text")
            if text_config:
                text_placement = ImagePlacement(
                    x=text_config.get("x", 0.5),
                    y=text_config.get("y", 0.7),
                    scale=text_config.get("scale", 0.25),
                    angle=text_config.get("angle", 0.0)
                )
            
            # Elementi aggiuntivi (raramente usati per cappelli)
            additional_elements = {}
            for element_name, element_config in position_config.items():
                if element_name not in ["main_image", "text"]:
                    additional_elements[element_name] = ImagePlacement(
                        x=element_config.get("x", 0.5),
                        y=element_config.get("y", 0.5),
                        scale=element_config.get("scale", 0.2),
                        angle=element_config.get("angle", 0.0)
                    )
            
            rule = PlacementRule(
                position=position,
                main_image=main_placement,
                title_image=None,  # Non usiamo titoli curvi sui cappelli
                logo_image=None,   # Non usiamo loghi sui cappelli
                text_image=text_placement,
                additional_elements=additional_elements
            )
            rules.append(rule)
        
        return rules
    
    def _generate_description(self, product_name: str) -> str:
        """Genera descrizione prodotto OnlyOne per Hat"""
        return f"""<p><strong>{product_name} – The Only One Hat</strong></p>
<p>Un cappello unico, creato una sola volta.</p>
<p>Non appena diventa tuo, sparisce per sempre dallo store.</p>
<p>Un design pensato per chi vuole distinguersi e possedere qualcosa che racconta davvero chi sei.</p>
<p>Solo chi sceglie {product_name} entra nella storia di OnlyOne.</p>
<p>Stile e personalità in un accessorio destinato a restare unico.</p>
<p><strong>The Only One</strong></p>

<p>High-quality {product_name} design on premium cap. Comfortable fit and durable embroidered print.</p>"""
    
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
    
    def is_light_color(self, color: str) -> bool:
        """Determina se il colore del cappello è chiaro (per scegliere testo appropriato)"""
        light_colors = {
            'white', 'silver', 'natural', 'light gray', 'light grey', 'cream', 
            'ivory', 'beige', 'yellow', 'light yellow', 'light blue', 'light pink', 
            'light green', 'mint', 'pale', 'off white', 'tan', 'khaki'
        }
        return color.lower().strip() in light_colors