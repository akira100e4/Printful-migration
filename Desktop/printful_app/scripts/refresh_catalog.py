# scripts/refresh_catalog.py
"""
Script per aggiornare la cache del catalog Printful.

Questo script:
- Fetch i catalog products per ogni tipo (T-shirt, Hoodie, Hat)
- Scarica tutte le varianti disponibili
- Genera i file mapping colore/taglia -> variant_id
- Salva cache con TTL per performance

Uso:
    python scripts/refresh_catalog.py --all
    python scripts/refresh_catalog.py --product-type tshirt --force
    python scripts/refresh_catalog.py --output-dir custom_data/variants/
"""

import asyncio
import argparse
import os
import sys
from datetime import datetime
from typing import Dict, List

# Aggiungi path del progetto
script_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(script_dir)
sys.path.insert(0, project_root)

from src.utils.logging import setup_logging_from_env, LoggedTimer
from src.utils.io import write_json_file, ensure_directory
from src.providers.printful import create_provider_from_env, CATALOG_PRODUCT_MAPPING

logger = setup_logging_from_env()


async def refresh_catalog_for_product_type(provider, product_type: str, force: bool = False) -> Dict[str, Dict[str, int]]:
    """
    Refresh catalog per un tipo di prodotto specifico
    
    Args:
        provider: PrintfulProvider instance
        product_type: Tipo prodotto ('tshirt', 'hoodie', 'hat')
        force: Forza refresh anche se cache valida
        
    Returns:
        Mapping colore -> {taglia -> variant_id}
    """
    print(f"🔄 Refreshing catalog per {product_type}...")
    
    try:
        # Ottieni catalog product ID
        catalog_mapping = CATALOG_PRODUCT_MAPPING.get(product_type)
        if not catalog_mapping:
            raise ValueError(f"Mapping catalog non trovato per {product_type}")
        
        catalog_product_id = catalog_mapping["catalog_product_id"]
        brand = catalog_mapping["brand"]
        model = catalog_mapping["model"]
        
        print(f"   📦 Catalog ID: {catalog_product_id}")
        print(f"   🏷️  Brand/Model: {brand} {model}")
        
        # Fetch catalog product con varianti
        with LoggedTimer(f"catalog_fetch_{product_type}"):
            catalog_product = await provider.catalog.get_catalog_product(
                catalog_product_id, force_refresh=force
            )
        
        print(f"   ✅ Fetched: {len(catalog_product.variants)} varianti")
        
        # Costruisci mapping colore -> taglia -> variant_id
        color_size_mapping = {}
        available_colors = set()
        available_sizes = set()
        
        for variant in catalog_product.variants:
            # Salta varianti non disponibili
            if not variant.is_available:
                continue
            
            color = variant.color.strip()
            size = variant.size.strip()
            
            if not color or not size:
                continue
            
            # Inizializza colore se non esiste
            if color not in color_size_mapping:
                color_size_mapping[color] = {}
            
            # Aggiungi mapping taglia -> variant_id
            color_size_mapping[color][size] = variant.id
            
            # Traccia colori e taglie disponibili
            available_colors.add(color)
            available_sizes.add(size)
        
        # Statistiche
        total_variants = sum(len(sizes) for sizes in color_size_mapping.values())
        print(f"   🎨 Colori disponibili: {len(available_colors)}")
        print(f"   📏 Taglie disponibili: {len(available_sizes)}")
        print(f"   ✅ Varianti mappate: {total_variants}")
        
        # Mostra sample colori
        sample_colors = list(available_colors)[:5]
        print(f"   🌈 Sample colori: {', '.join(sample_colors)}")
        
        # Mostra sample taglie
        sample_sizes = sorted(list(available_sizes))
        print(f"   📐 Taglie: {', '.join(sample_sizes)}")
        
        return color_size_mapping
        
    except Exception as e:
        print(f"   ❌ Errore refresh {product_type}: {e}")
        logger.exception(f"Dettaglio errore refresh {product_type}")
        return {}


async def save_variant_mapping(mapping: Dict[str, Dict[str, int]], 
                             product_type: str, 
                             output_dir: str = "data/variants"):
    """
    Salva mapping varianti su file JSON
    
    Args:
        mapping: Mapping colore -> taglia -> variant_id
        product_type: Tipo prodotto
        output_dir: Directory di output
    """
    try:
        ensure_directory(output_dir)
        
        # Aggiungi metadata
        mapping_with_metadata = {
            "metadata": {
                "product_type": product_type,
                "generated_at": datetime.now().isoformat(),
                "total_colors": len(mapping),
                "total_variants": sum(len(sizes) for sizes in mapping.values()),
                "catalog_mapping": CATALOG_PRODUCT_MAPPING.get(product_type, {})
            },
            "mapping": mapping
        }
        
        # Percorso file
        filename = f"{product_type}.json"
        filepath = os.path.join(output_dir, filename)
        
        # Salva con backup
        success = write_json_file(filepath, mapping_with_metadata, indent=2, backup=True)
        
        if success:
            file_size_kb = os.path.getsize(filepath) / 1024
            print(f"   💾 Salvato: {filepath} ({file_size_kb:.1f} KB)")
        else:
            print(f"   ❌ Errore salvataggio: {filepath}")
            
    except Exception as e:
        print(f"   ❌ Errore salvataggio mapping {product_type}: {e}")
        logger.exception(f"Dettaglio errore salvataggio {product_type}")


def validate_mapping_file(filepath: str) -> bool:
    """
    Valida file mapping generato
    
    Args:
        filepath: Percorso file da validare
        
    Returns:
        True se file valido
    """
    try:
        from src.utils.io import read_json_file
        
        data = read_json_file(filepath)
        if not data:
            return False
        
        # Check struttura
        required_keys = ['metadata', 'mapping']
        if not all(key in data for key in required_keys):
            print(f"   ⚠️ Struttura file non valida: {filepath}")
            return False
        
        metadata = data['metadata']
        mapping = data['mapping']
        
        # Check metadata
        required_meta = ['product_type', 'generated_at', 'total_colors', 'total_variants']
        if not all(key in metadata for key in required_meta):
            print(f"   ⚠️ Metadata incompleti: {filepath}")
            return False
        
        # Check mapping non vuoto
        if not mapping:
            print(f"   ⚠️ Mapping vuoto: {filepath}")
            return False
        
        # Check struttura mapping
        for color, sizes in mapping.items():
            if not isinstance(sizes, dict):
                print(f"   ⚠️ Struttura mapping non valida per colore '{color}': {filepath}")
                return False
            
            for size, variant_id in sizes.items():
                if not isinstance(variant_id, int) or variant_id <= 0:
                    print(f"   ⚠️ Variant ID non valido per {color}/{size}: {variant_id}")
                    return False
        
        print(f"   ✅ File valido: {metadata['total_colors']} colori, {metadata['total_variants']} varianti")
        return True
        
    except Exception as e:
        print(f"   ❌ Errore validazione {filepath}: {e}")
        return False


async def generate_consolidated_cache(output_dir: str = "data/cache"):
    """
    Genera cache consolidata con tutti i tipi di prodotto
    
    Args:
        output_dir: Directory cache consolidata
    """
    print(f"\n🔧 Generazione cache consolidata...")
    
    try:
        ensure_directory(output_dir)
        
        # Carica tutti i mapping individuali
        consolidated_cache = {
            "metadata": {
                "generated_at": datetime.now().isoformat(),
                "version": "1.0",
                "product_types": []
            },
            "products": {}
        }
        
        product_types = ['tshirt', 'hoodie', 'hat']
        
        for product_type in product_types:
            try:
                from src.utils.io import read_json_file
                mapping_file = f"data/variants/{product_type}.json"
                
                if os.path.exists(mapping_file):
                    mapping_data = read_json_file(mapping_file)
                    
                    if mapping_data and 'mapping' in mapping_data:
                        consolidated_cache["products"][product_type] = {
                            "metadata": mapping_data.get("metadata", {}),
                            "mapping": mapping_data["mapping"]
                        }
                        
                        consolidated_cache["metadata"]["product_types"].append(product_type)
                        print(f"   ✅ {product_type}: {len(mapping_data['mapping'])} colori")
                    else:
                        print(f"   ⚠️ {product_type}: file non valido")
                else:
                    print(f"   ⚠️ {product_type}: file non trovato")
                    
            except Exception as e:
                print(f"   ❌ Errore caricamento {product_type}: {e}")
        
        # Salva cache consolidata
        cache_file = os.path.join(output_dir, "catalog_variants.json")
        success = write_json_file(cache_file, consolidated_cache, indent=2)
        
        if success:
            cache_size_kb = os.path.getsize(cache_file) / 1024
            total_products = len(consolidated_cache["products"])
            print(f"   💾 Cache consolidata: {cache_file} ({cache_size_kb:.1f} KB)")
            print(f"   📦 Prodotti inclusi: {total_products}")
        else:
            print(f"   ❌ Errore salvataggio cache consolidata")
            
    except Exception as e:
        print(f"❌ Errore generazione cache consolidata: {e}")
        logger.exception("Dettaglio errore cache consolidata")


async def main_refresh(product_types: List[str], 
                      force: bool = False,
                      output_dir: str = "data/variants",
                      skip_consolidation: bool = False):
    """
    Funzione principale refresh catalog
    
    Args:
        product_types: Lista tipi da refreshare
        force: Forza refresh anche se cache valida
        output_dir: Directory output file
        skip_consolidation: Salta generazione cache consolidata
    """
    print(f"🚀 === REFRESH CATALOG PRINTFUL ===")
    print(f"📦 Tipi prodotto: {', '.join(product_types)}")
    print(f"🔄 Force refresh: {'Sì' if force else 'No'}")
    print(f"📁 Output directory: {output_dir}")
    print()
    
    try:
        # Inizializza provider
        print("🔧 Inizializzazione Printful Provider...")
        with LoggedTimer("provider_init"):
            provider = create_provider_from_env()
            await provider.initialize()
        print("✅ Provider inizializzato\n")
        
        # Refresh per ogni tipo prodotto
        refresh_results = {}
        
        for product_type in product_types:
            print(f"📦 === {product_type.upper()} ===")
            
            try:
                # Refresh catalog
                mapping = await refresh_catalog_for_product_type(provider, product_type, force)
                
                if mapping:
                    # Salva mapping
                    await save_variant_mapping(mapping, product_type, output_dir)
                    
                    # Valida file salvato
                    mapping_file = os.path.join(output_dir, f"{product_type}.json")
                    is_valid = validate_mapping_file(mapping_file)
                    
                    refresh_results[product_type] = {
                        "success": True,
                        "colors": len(mapping),
                        "variants": sum(len(sizes) for sizes in mapping.values()),
                        "file_valid": is_valid
                    }
                else:
                    refresh_results[product_type] = {
                        "success": False,
                        "error": "Mapping vuoto"
                    }
                    
            except Exception as e:
                print(f"   ❌ Errore refresh {product_type}: {e}")
                refresh_results[product_type] = {
                    "success": False,
                    "error": str(e)
                }
            
            print()
        
        # Genera cache consolidata
        if not skip_consolidation:
            await generate_consolidated_cache()
        
        # Risultati finali
        print(f"📊 === RISULTATI REFRESH ===")
        
        successful_types = []
        failed_types = []
        
        for product_type, result in refresh_results.items():
            if result["success"]:
                successful_types.append(product_type)
                print(f"✅ {product_type}: {result['colors']} colori, {result['variants']} varianti")
            else:
                failed_types.append(product_type)
                print(f"❌ {product_type}: {result.get('error', 'Errore sconosciuto')}")
        
        print(f"\n🎯 Successi: {len(successful_types)}/{len(product_types)}")
        
        if successful_types:
            print(f"✅ Tipi completati: {', '.join(successful_types)}")
        
        if failed_types:
            print(f"❌ Tipi falliti: {', '.join(failed_types)}")
        
        return len(failed_types) == 0
        
    except Exception as e:
        print(f"💥 Errore critico refresh: {e}")
        logger.exception("Dettaglio errore critico refresh")
        return False


def main():
    parser = argparse.ArgumentParser(description="Refresh cache catalog Printful")
    
    # Gruppo product types (mutually exclusive)
    type_group = parser.add_mutually_exclusive_group(required=True)
    type_group.add_argument('--all', action='store_true',
                           help='Refresh tutti i tipi di prodotto')
    type_group.add_argument('--product-type', '-t',
                           choices=['tshirt', 'hoodie', 'hat'],
                           help='Refresh tipo specifico')
    
    parser.add_argument('--force', '-f', action='store_true',
                       help='Forza refresh anche se cache valida')
    
    parser.add_argument('--output-dir', '-o',
                       default='data/variants',
                       help='Directory output file mapping')
    
    parser.add_argument('--skip-consolidation',
                       action='store_true',
                       help='Salta generazione cache consolidata')
    
    parser.add_argument('--verbose', '-v',
                       action='store_true',
                       help='Output verboso')
    
    args = parser.parse_args()
    
    # Setup logging verbose
    if args.verbose:
        import logging
        logging.getLogger().setLevel(logging.DEBUG)
    
    # Determina tipi da processare
    if args.all:
        product_types = ['tshirt', 'hoodie', 'hat']
    else:
        product_types = [args.product_type]
    
    try:
        success = asyncio.run(main_refresh(
            product_types=product_types,
            force=args.force,
            output_dir=args.output_dir,
            skip_consolidation=args.skip_consolidation
        ))
        
        if success:
            print(f"\n🎉 REFRESH COMPLETATO CON SUCCESSO!")
            exit_code = 0
        else:
            print(f"\n💥 REFRESH PARZIALMENTE FALLITO!")
            exit_code = 1
            
    except KeyboardInterrupt:
        print(f"\n🛑 Refresh interrotto dall'utente")
        exit_code = 130
        
    except Exception as e:
        print(f"\n💥 Errore inaspettato: {e}")
        exit_code = 1
    
    sys.exit(exit_code)


if __name__ == '__main__':
    main()