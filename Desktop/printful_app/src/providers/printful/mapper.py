# src/providers/printful/mapper.py
from typing import Dict, List, Any, Optional
import logging
from ...domain.models import ProductSpec, VariantSpec, PlacementRule, ImagePlacement

logger = logging.getLogger(__name__)


class PrintfulMapper:
    """
    Mapper per convertire modelli di dominio in payload API Printful v1.
    
    Responsabilità:
    - Conversione ProductSpec -> sync_product payload
    - Mapping placement rules -> print_areas
    - Gestione file positioning
    - Validazione payload prima invio
    """
    
    def __init__(self):
        # Mapping posizioni OnlyOne -> Printful
        self.position_mapping = {
            "front": "front",
            "back": "back", 
            "left": "left",
            "right": "right",
            "sleeve_left": "sleeve_left",
            "sleeve_right": "sleeve_right"
        }
        
        # File type mapping per elementi diversi
        self.file_type_mapping = {
            "main_image": "default",
            "title_image": "default", 
            "logo_image": "default",
            "text_image": "default"
        }
    
    async def map_product_spec_to_sync_product(self, 
                                             product_spec: ProductSpec, 
                                             catalog_product_id: int) -> Dict[str, Any]:
        """
        Converte ProductSpec in payload per API /store/products v1
        
        Args:
            product_spec: Specifica del prodotto
            catalog_product_id: ID prodotto nel catalog Printful
            
        Returns:
            Payload completo per creazione sync product
        """
        logger.debug(f"Mapping ProductSpec: {product_spec.name}")
        
        try:
            # Costruisci sync_product
            sync_product = self._build_sync_product(product_spec, catalog_product_id)
            
            # Costruisci sync_variants
            sync_variants = self._build_sync_variants(product_spec)
            
            # Costruisci print_areas
            print_areas = await self._build_print_areas(product_spec)
            
            # Assembla payload finale
            payload = {
                "sync_product": sync_product,
                "sync_variants": sync_variants,
                "print_areas": print_areas
            }
            
            logger.debug(f"Payload creato: {len(sync_variants)} varianti, {len(print_areas)} print areas")
            
            return payload
            
        except Exception as e:
            logger.error(f"Errore mapping ProductSpec {product_spec.name}: {e}")
            raise
    
    def _build_sync_product(self, product_spec: ProductSpec, catalog_product_id: int) -> Dict[str, Any]:
        """Costruisce la sezione sync_product del payload"""
        
        sync_product = {
            "external_id": product_spec.external_id,
            "name": product_spec.name,
            "thumbnail": product_spec.assets.main_image,  # URL immagine principale
            "is_ignored": False,
        }
        
        # Aggiungi catalog_product_id se fornito
        if catalog_product_id:
            sync_product["catalog_product_id"] = catalog_product_id
        
        return sync_product
    
    def _build_sync_variants(self, product_spec: ProductSpec) -> List[Dict[str, Any]]:
        """Costruisce le sync_variants del payload"""
        
        sync_variants = []
        
        for variant in product_spec.variants:
            sync_variant = {
                "external_id": variant.external_id,
                "variant_id": variant.printful_variant_id,
                "retail_price": f"{variant.retail_price_cents / 100:.2f}",  # Converti centesimi -> dollari
                "is_ignored": False,
            }
            
            sync_variants.append(sync_variant)
        
        return sync_variants
    
    async def _build_print_areas(self, product_spec: ProductSpec) -> List[Dict[str, Any]]:
        """Costruisce le print_areas del payload"""
        
        print_areas = []
        
        # Raggruppa varianti per colore per determinare quali file usare
        variants_by_color = self._group_variants_by_color(product_spec.variants)
        
        # Crea print area per ogni posizione definita
        for placement_rule in product_spec.placement_rules:
            try:
                print_area = await self._build_single_print_area(
                    placement_rule, product_spec, variants_by_color
                )
                
                if print_area:
                    print_areas.append(print_area)
                    
            except Exception as e:
                logger.error(f"Errore build print area per {placement_rule.position}: {e}")
                # Non bloccare le altre print areas
                continue
        
        return print_areas
    
    async def _build_single_print_area(self, 
                                     placement_rule: PlacementRule,
                                     product_spec: ProductSpec,
                                     variants_by_color: Dict[str, List[VariantSpec]]) -> Optional[Dict[str, Any]]:
        """Costruisce una singola print area"""
        
        position = placement_rule.position
        printful_position = self.position_mapping.get(position, position)
        
        # Costruisci placeholder per ogni colore
        placeholders = []
        
        for color, color_variants in variants_by_color.items():
            try:
                placeholder = await self._build_placeholder_for_color(
                    placement_rule, product_spec, color, color_variants
                )
                
                if placeholder:
                    placeholders.append(placeholder)
                    
            except Exception as e:
                logger.error(f"Errore build placeholder per {color}: {e}")
                continue
        
        if not placeholders:
            logger.warning(f"Nessun placeholder creato per posizione {position}")
            return None
        
        print_area = {
            "variant_ids": [v.printful_variant_id for variants in variants_by_color.values() for v in variants],
            "placeholders": placeholders
        }
        
        return print_area
    
    async def _build_placeholder_for_color(self, 
                                         placement_rule: PlacementRule,
                                         product_spec: ProductSpec,
                                         color: str,
                                         variants: List[VariantSpec]) -> Optional[Dict[str, Any]]:
        """Costruisce placeholder per un colore specifico"""
        
        # Determina se il colore è chiaro (per scegliere file appropriati)
        is_light_color = self._is_light_color(color)
        
        # Costruisci lista file per questo placeholder
        files = []
        
        # File principale (sempre presente)
        main_file = self._build_main_image_file(placement_rule, product_spec, is_light_color)
        if main_file:
            files.append(main_file)
        
        # File titolo (se presente e supportato per questa posizione)
        if placement_rule.title_image:
            title_file = self._build_title_image_file(placement_rule, product_spec, is_light_color)
            if title_file:
                files.append(title_file)
        
        # File logo (se presente)
        if placement_rule.logo_image:
            logo_file = self._build_logo_image_file(placement_rule, product_spec, is_light_color)
            if logo_file:
                files.append(logo_file)
        
        # File testo (se presente)
        if placement_rule.text_image:
            text_file = self._build_text_image_file(placement_rule, product_spec, is_light_color)
            if text_file:
                files.append(text_file)
        
        if not files:
            logger.warning(f"Nessun file per placeholder colore {color}, posizione {placement_rule.position}")
            return None
        
        placeholder = {
            "position": self.position_mapping.get(placement_rule.position, placement_rule.position),
            "variant_ids": [v.printful_variant_id for v in variants],
            "files": files
        }
        
        return placeholder
    
    def _build_main_image_file(self, 
                              placement_rule: PlacementRule, 
                              product_spec: ProductSpec,
                              is_light_color: bool) -> Optional[Dict[str, Any]]:
        """Costruisce file per immagine principale"""
        
        if not product_spec.assets.main_image:
            logger.warning("Immagine principale non disponibile")
            return None
        
        main_placement = placement_rule.main_image
        
        file_data = {
            "type": "default",
            "url": product_spec.assets.main_image,
            **self._placement_to_printful_position(main_placement)
        }
        
        return file_data
    
    def _build_title_image_file(self, 
                               placement_rule: PlacementRule,
                               product_spec: ProductSpec, 
                               is_light_color: bool) -> Optional[Dict[str, Any]]:
        """Costruisce file per titolo curvato"""
        
        # Scegli titolo appropriato per il colore
        if is_light_color:
            title_url = product_spec.assets.title_black  # Colore chiaro -> titolo scuro
        else:
            title_url = product_spec.assets.title_white  # Colore scuro -> titolo chiaro
        
        if not title_url:
            logger.debug(f"Titolo non disponibile per colore {'chiaro' if is_light_color else 'scuro'}")
            return None
        
        title_placement = placement_rule.title_image
        
        file_data = {
            "type": "default",
            "url": title_url,
            **self._placement_to_printful_position(title_placement)
        }
        
        return file_data
    
    def _build_logo_image_file(self, 
                              placement_rule: PlacementRule,
                              product_spec: ProductSpec,
                              is_light_color: bool) -> Optional[Dict[str, Any]]:
        """Costruisce file per logo"""
        
        # Scegli logo appropriato per il colore
        if is_light_color:
            logo_url = product_spec.assets.logo_black
        else:
            logo_url = product_spec.assets.logo_white
        
        if not logo_url:
            logger.debug(f"Logo non disponibile per colore {'chiaro' if is_light_color else 'scuro'}")
            return None
        
        logo_placement = placement_rule.logo_image
        
        file_data = {
            "type": "default",
            "url": logo_url,
            **self._placement_to_printful_position(logo_placement)
        }
        
        return file_data
    
    def _build_text_image_file(self, 
                              placement_rule: PlacementRule,
                              product_spec: ProductSpec,
                              is_light_color: bool) -> Optional[Dict[str, Any]]:
        """Costruisce file per testo 'The Only One'"""
        
        # Scegli testo appropriato per il colore
        if is_light_color:
            text_url = product_spec.assets.text_darkgray
        else:
            text_url = product_spec.assets.text_lightgray
        
        if not text_url:
            logger.debug(f"Testo non disponibile per colore {'chiaro' if is_light_color else 'scuro'}")
            return None
        
        text_placement = placement_rule.text_image
        
        file_data = {
            "type": "default",
            "url": text_url,
            **self._placement_to_printful_position(text_placement)
        }
        
        return file_data
    
    def _placement_to_printful_position(self, placement: ImagePlacement) -> Dict[str, Any]:
        """Converte ImagePlacement in formato posizione Printful"""
        
        position_data = {}
        
        # Posizione base
        position_data["position"] = {
            "x": placement.x,
            "y": placement.y,
        }
        
        # Dimensionamento
        if placement.width_inches and placement.height_inches:
            # Usa dimensioni esplicite in pollici
            position_data["position"]["width"] = placement.width_inches
            position_data["position"]["height"] = placement.height_inches
        else:
            # Usa scale factor
            position_data["position"]["scale"] = placement.scale
        
        # Rotazione se diversa da 0
        if placement.angle != 0:
            position_data["position"]["angle"] = placement.angle
        
        return position_data
    
    def _group_variants_by_color(self, variants: List[VariantSpec]) -> Dict[str, List[VariantSpec]]:
        """Raggruppa varianti per colore"""
        
        variants_by_color = {}
        
        for variant in variants:
            color = variant.color
            if color not in variants_by_color:
                variants_by_color[color] = []
            variants_by_color[color].append(variant)
        
        return variants_by_color
    
    def _is_light_color(self, color: str) -> bool:
        """Determina se un colore è chiaro"""
        # Lista colori considerati chiari
        light_colors = {
            'white', 'silver', 'natural', 'light gray', 'light grey', 'cream',
            'ivory', 'beige', 'yellow', 'light yellow', 'light blue', 'light pink', 
            'light green', 'mint', 'pale', 'off white', 'heather grey', 'heather gray',
            'sand', 'tan', 'khaki', 'light khaki', 'athletic heather', 'ash'
        }
        
        return color.lower().strip() in light_colors
    
    def validate_payload(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """
        Valida payload prima dell'invio
        
        Args:
            payload: Payload da validare
            
        Returns:
            Dict con risultati validazione
        """
        errors = []
        warnings = []
        
        # Valida sync_product
        sync_product = payload.get("sync_product", {})
        if not sync_product.get("name"):
            errors.append("sync_product.name obbligatorio")
        
        if not sync_product.get("external_id"):
            errors.append("sync_product.external_id obbligatorio")
        
        # Valida sync_variants
        sync_variants = payload.get("sync_variants", [])
        if not sync_variants:
            errors.append("Almeno una sync_variant richiesta")
        
        for i, variant in enumerate(sync_variants):
            if not variant.get("variant_id"):
                errors.append(f"sync_variants[{i}].variant_id obbligatorio")
            
            if not variant.get("external_id"):
                errors.append(f"sync_variants[{i}].external_id obbligatorio")
            
            # Valida prezzo
            try:
                price = float(variant.get("retail_price", 0))
                if price <= 0:
                    warnings.append(f"sync_variants[{i}].retail_price molto basso: {price}")
            except (ValueError, TypeError):
                errors.append(f"sync_variants[{i}].retail_price non valido")
        
        # Valida print_areas
        print_areas = payload.get("print_areas", [])
        if not print_areas:
            warnings.append("Nessuna print_area definita")
        
        for i, print_area in enumerate(print_areas):
            variant_ids = print_area.get("variant_ids", [])
            if not variant_ids:
                errors.append(f"print_areas[{i}].variant_ids obbligatorio")
            
            placeholders = print_area.get("placeholders", [])
            if not placeholders:
                errors.append(f"print_areas[{i}].placeholders obbligatorio")
            
            # Valida placeholders
            for j, placeholder in enumerate(placeholders):
                if not placeholder.get("position"):
                    errors.append(f"print_areas[{i}].placeholders[{j}].position obbligatorio")
                
                files = placeholder.get("files", [])
                if not files:
                    errors.append(f"print_areas[{i}].placeholders[{j}].files obbligatorio")
                
                # Valida files
                for k, file_data in enumerate(files):
                    if not file_data.get("url"):
                        errors.append(f"print_areas[{i}].placeholders[{j}].files[{k}].url obbligatorio")
                    
                    position = file_data.get("position", {})
                    if not isinstance(position, dict):
                        errors.append(f"print_areas[{i}].placeholders[{j}].files[{k}].position deve essere oggetto")
                    else:
                        # Valida coordinate
                        if "x" not in position or "y" not in position:
                            errors.append(f"print_areas[{i}].placeholders[{j}].files[{k}].position.x e .y obbligatori")
                        
                        # Valida dimensionamento
                        has_scale = "scale" in position
                        has_dimensions = "width" in position and "height" in position
                        
                        if not has_scale and not has_dimensions:
                            errors.append(f"print_areas[{i}].placeholders[{j}].files[{k}].position deve avere 'scale' o 'width'+'height'")
        
        # Risultato validazione
        validation_result = {
            "valid": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
            "error_count": len(errors),
            "warning_count": len(warnings)
        }
        
        if errors:
            logger.error(f"Validazione payload fallita: {len(errors)} errori")
            for error in errors:
                logger.error(f"  - {error}")
        
        if warnings:
            logger.warning(f"Validazione payload: {len(warnings)} avvertimenti")
            for warning in warnings:
                logger.warning(f"  - {warning}")
        
        return validation_result
    
    def get_payload_summary(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """
        Genera sommario del payload per debugging
        
        Args:
            payload: Payload da riassumere
            
        Returns:
            Dict con sommario
        """
        sync_product = payload.get("sync_product", {})
        sync_variants = payload.get("sync_variants", [])
        print_areas = payload.get("print_areas", [])
        
        summary = {
            "product_name": sync_product.get("name", "N/A"),
            "external_id": sync_product.get("external_id", "N/A"),
            "variant_count": len(sync_variants),
            "print_area_count": len(print_areas),
            "total_files": 0,
            "positions_used": set(),
            "file_types_used": set()
        }
        
        # Analizza print areas
        for print_area in print_areas:
            placeholders = print_area.get("placeholders", [])
            
            for placeholder in placeholders:
                position = placeholder.get("position", "")
                if position:
                    summary["positions_used"].add(position)
                
                files = placeholder.get("files", [])
                summary["total_files"] += len(files)
                
                for file_data in files:
                    file_type = file_data.get("type", "unknown")
                    summary["file_types_used"].add(file_type)
        
        # Converti set in lista per JSON serialization
        summary["positions_used"] = list(summary["positions_used"])
        summary["file_types_used"] = list(summary["file_types_used"])
        
        # Calcola prezzi varianti
        prices = []
        for variant in sync_variants:
            try:
                price = float(variant.get("retail_price", 0))
                prices.append(price)
            except (ValueError, TypeError):
                pass
        
        if prices:
            summary["price_range"] = {
                "min": min(prices),
                "max": max(prices),
                "avg": sum(prices) / len(prices)
            }
        
        return summary