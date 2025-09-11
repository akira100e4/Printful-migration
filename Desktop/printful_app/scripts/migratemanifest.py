# scripts/migrate_manifest.py
"""
Script per migrare dati dal sistema Printify esistente al nuovo formato Printful.

Questo script:
- Converte CSV risultati Printify in manifest JSON Printful
- Migra configurazioni prodotto esistenti
- Genera mapping asset URLs
- Crea manifests compatibili con il nuovo sistema

Uso:
    python scripts/migrate_manifest.py --input printify_results.csv --output data/manifests/migrated.json
    python scripts/migrate_manifest.py --from-upscaled upscaled/ --titoli Titoli/ --output data/manifests/drop_0001.json
"""

import argparse
import os
import sys
import csv
import glob
from datetime import datetime
from typing import Dict, List, Any, Optional

# Aggiungi path del progetto
script_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(script_dir)
sys.path.insert(0, project_root)

from src.utils.logging import setup_logging_from_env
from src.utils.io import write_json_file, read_json_file, ensure_directory
from src.utils.idempotency import slugify, normalize_color_name, normalize_size_name

logger = setup_logging_from_env()


def detect_product_type_from_name(product_name: str) -> str:
    """
    Rileva il tipo di prodotto dal nome.
    
    Args:
        product_name: Nome del prodotto
        
    Returns:
        Tipo di prodotto ('tshirt', 'hoodie', 'hat')
    """
    name_lower = product_name.lower()
    
    # Pattern per hoodie/felpe
    hoodie_patterns = ['hoodie', 'felpa', 'sweatshirt', 'pullover', 'hooded']
    if any(pattern in name_lower for pattern in hoodie_patterns):
        return 'hoodie'
    
    # Pattern per cappelli
    hat_patterns = ['hat', 'cap', 'cappello', 'beanie', 'snapback']
    if any(pattern in name_lower for pattern in hat_patterns):
        return 'hat'
    
    # Default: t-shirt
    return 'tshirt'


def build_asset_urls(product_name: str, 
                    upscaled_dir: str = "upscaled",
                    titoli_dir: str = "Titoli", 
                    generate_dir: str = "generate",
                    base_url: str = None) -> Dict[str, str]:
    """
    Costruisce URLs degli asset per un prodotto.
    
    Args:
        product_name: Nome normalizzato del prodotto
        upscaled_dir: Directory immagini principali
        titoli_dir: Directory titoli curvati
        generate_dir: Directory asset condivisi
        base_url: URL base se asset sono ospitati esternamente
        
    Returns:
        Dictionary con URLs degli asset
    """
    
    slug = slugify(product_name)
    
    def make_url(path: str) -> str:
        """Converte path locale in URL"""
        if base_url:
            return f"{base_url.rstrip('/')}/{path}"
        return path
    
    # Asset principali
    assets = {}
    
    # Immagine principale - cerca in upscaled
    main_candidates = [
        f"{upscaled_dir}/{product_name}.png",
        f"{upscaled_dir}/{product_name}.jpg",
        f"{upscaled_dir}/{slug}.png", 
        f"{upscaled_dir}/{slug}.jpg"
    ]
    
    main_image_found = False
    for candidate in main_candidates:
        if os.path.exists(candidate):
            assets["main_image"] = make_url(candidate)
            main_image_found = True
            break
    
    if not main_image_found:
        print(f"   ⚠️ Immagine principale non trovata per {product_name}")
        # Usa placeholder o prima immagine disponibile
        placeholder_images = glob.glob(f"{upscaled_dir}/*.png") + glob.glob(f"{upscaled_dir}/*.jpg")
        if placeholder_images:
            assets["main_image"] = make_url(placeholder_images[0])
            print(f"   💡 Usata immagine placeholder: {placeholder_images[0]}")
    
    # Titoli curvati
    title_black = f"{titoli_dir}/{slug}_black.png"
    title_white = f"{titoli_dir}/{slug}_white.png"
    
    if os.path.exists(title_black):
        assets["title_black"] = make_url(title_black)
    else:
        print(f"   ⚠️ Titolo nero non trovato: {title_black}")
    
    if os.path.exists(title_white):
        assets["title_white"] = make_url(title_white)
    else:
        print(f"   ⚠️ Titolo bianco non trovato: {title_white}")
    
    # Asset condivisi (loghi, testi)
    shared_assets = {
        "logo_black": f"{generate_dir}/logo_black.png",
        "logo_white": f"{generate_dir}/logo_white.png",
        "n1_black": f"{generate_dir}/n1_black.png", 
        "n1_white": f"{generate_dir}/n1_white.png",
        "text_lightgray": f"{generate_dir}/the_only_one_text_lightgray.png",
        "text_darkgray": f"{generate_dir}/the_only_one_text_darkgray.png"
    }
    
    for key, path in shared_assets.items():
        if os.path.exists(path):
            assets[key] = make_url(path)
        else:
            print(f"   ⚠️ Asset condiviso non trovato: {path}")
    
    return assets


def migrate_from_printify_csv(csv_path: str, 
                             output_path: str,
                             base_url: str = None) -> bool:
    """
    Migra da CSV risultati Printify a manifest JSON Printful.
    
    Args:
        csv_path: Percorso CSV risultati Printify
        output_path: Percorso manifest JSON output
        base_url: URL base per asset esterni
        
    Returns:
        True se migrazione riuscita
    """
    print(f"📄 Migrando da CSV Printify: {csv_path}")
    
    try:
        products = []
        
        with open(csv_path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            
            for row in reader:
                try:
                    # Estrai dati dal CSV Printify
                    image_name = row.get('image_name', '').strip()
                    product_id = row.get('product_id', '').strip()
                    status = row.get('status', '').strip()
                    product_type_col = row.get('product_type', '').strip()
                    
                    if not image_name or status != 'success':
                        print(f"   ⚠️ Saltando {image_name}: status={status}")
                        continue
                    
                    # Determina tipo prodotto
                    if product_type_col:
                        product_type = product_type_col
                    else:
                        product_type = detect_product_type_from_name(image_name)
                    
                    # Normalizza nome prodotto
                    clean_name = os.path.splitext(image_name)[0]  # Rimuovi estensione
                    
                    # Costruisci asset URLs
                    assets = build_asset_urls(clean_name, base_url=base_url)
                    
                    # Varianti di default basate su tipo prodotto
                    if product_type == 'tshirt':
                        default_variants = [
                            {"color": "White", "size": "S", "price_cents": 2500},
                            {"color": "White", "size": "M", "price_cents": 2500},
                            {"color": "White", "size": "L", "price_cents": 2500},
                            {"color": "Black", "size": "S", "price_cents": 2500},
                            {"color": "Black", "size": "M", "price_cents": 2500},
                            {"color": "Black", "size": "L", "price_cents": 2500}
                        ]
                    elif product_type == 'hoodie':
                        default_variants = [
                            {"color": "White", "size": "S", "price_cents": 3500},
                            {"color": "White", "size": "M", "price_cents": 3500},
                            {"color": "White", "size": "L", "price_cents": 3500},
                            {"color": "Black", "size": "S", "price_cents": 3500},
                            {"color": "Black", "size": "M", "price_cents": 3500},
                            {"color": "Black", "size": "L", "price_cents": 3500}
                        ]
                    else:  # hat
                        default_variants = [
                            {"color": "White", "size": "One Size", "price_cents": 2000},
                            {"color": "Black", "size": "One Size", "price_cents": 2000}
                        ]
                    
                    # Costruisci prodotto per manifest
                    product = {
                        "name": clean_name,
                        "type": product_type,
                        "description": f"Migrated from Printify: {clean_name}",
                        "assets": assets,
                        "variants": default_variants,
                        "tags": ["migrated", "printify", product_type],
                        "metadata": {
                            "original_printify_id": product_id,
                            "migrated_at": datetime.now().isoformat(),
                            "migration_source": "printify_csv"
                        }
                    }
                    
                    products.append(product)
                    print(f"   ✅ {clean_name} ({product_type})")
                    
                except Exception as e:
                    print(f"   ❌ Errore processing row {row}: {e}")
                    continue
        
        if not products:
            print("❌ Nessun prodotto valido trovato nel CSV")
            return False
        
        # Costruisci manifest finale
        manifest = {
            "version": "1.0",
            "generated_at": datetime.now().isoformat(),
            "migration_source": {
                "type": "printify_csv",
                "source_file": csv_path,
                "total_products": len(products)
            },
            "products": products
        }
        
        # Salva manifest
        success = write_json_file(output_path, manifest, indent=2)
        
        if success:
            print(f"✅ Manifest salvato: {output_path}")
            print(f"📦 Prodotti migrati: {len(products)}")
            return True
        else:
            print(f"❌ Errore salvataggio manifest")
            return False
            
    except Exception as e:
        print(f"❌ Errore migrazione CSV: {e}")
        logger.exception("Dettaglio errore migrazione CSV")
        return False


def migrate_from_upscaled_directory(upscaled_dir: str, 
                                  titoli_dir: str, 
                                  output_path: str,
                                  base_url: str = None,
                                  default_colors: List[str] = None,
                                  default_sizes: Dict[str, List[str]] = None) -> bool:
    """
    Migra direttamente da directory upscaled e Titoli.
    
    Args:
        upscaled_dir: Directory immagini principali
        titoli_dir: Directory titoli curvati
        output_path: Percorso manifest output
        base_url: URL base per asset
        default_colors: Colori di default
        default_sizes: Taglie di default per tipo prodotto
        
    Returns:
        True se migrazione riuscita
    """
    print(f"📁 Migrando da directory upscaled: {upscaled_dir}")
    
    if default_colors is None:
        default_colors = ["White", "Black"]
    
    if default_sizes is None:
        default_sizes = {
            "tshirt": ["S", "M", "L", "XL"],
            "hoodie": ["S", "M", "L", "XL"], 
            "hat": ["One Size"]
        }
    
    try:
        # Trova tutte le immagini
        image_extensions = [".png", ".jpg", ".jpeg"]
        image_files = []
        
        for ext in image_extensions:
            pattern = os.path.join(upscaled_dir, f"*{ext}")
            image_files.extend(glob.glob(pattern))
        
        if not image_files:
            print(f"❌ Nessuna immagine trovata in {upscaled_dir}")
            return False
        
        print(f"🖼️ Trovate {len(image_files)} immagini")
        
        products = []
        
        for image_file in image_files:
            try:
                # Estrai nome base
                filename = os.path.basename(image_file)
                clean_name = os.path.splitext(filename)[0]
                
                # Rileva tipo prodotto
                product_type = detect_product_type_from_name(clean_name)
                
                print(f"   📦 Processando: {clean_name} ({product_type})")
                
                # Costruisci asset URLs
                assets = build_asset_urls(clean_name, upscaled_dir, titoli_dir, base_url=base_url)
                
                # Costruisci varianti
                variants = []
                sizes = default_sizes.get(product_type, ["S", "M", "L"])
                
                # Prezzi di default per tipo
                price_map = {
                    "tshirt": 2500,
                    "hoodie": 3500,
                    "hat": 2000
                }
                default_price = price_map.get(product_type, 2500)
                
                for color in default_colors:
                    for size in sizes:
                        variants.append({
                            "color": color,
                            "size": size,
                            "price_cents": default_price
                        })
                
                # Costruisci prodotto
                product = {
                    "name": clean_name,
                    "type": product_type,
                    "description": f"Auto-generated from {clean_name}",
                    "assets": assets,
                    "variants": variants,
                    "tags": ["auto-generated", product_type],
                    "metadata": {
                        "source_image": image_file,
                        "generated_at": datetime.now().isoformat(),
                        "migration_source": "upscaled_directory"
                    }
                }
                
                products.append(product)
                print(f"     ✅ {len(variants)} varianti create")
                
            except Exception as e:
                print(f"     ❌ Errore {clean_name}: {e}")
                continue
        
        if not products:
            print("❌ Nessun prodotto valido generato")
            return False
        
        # Costruisci manifest
        manifest = {
            "version": "1.0",
            "generated_at": datetime.now().isoformat(),
            "migration_source": {
                "type": "upscaled_directory",
                "upscaled_dir": upscaled_dir,
                "titoli_dir": titoli_dir,
                "total_products": len(products)
            },
            "default_settings": {
                "colors": default_colors,
                "sizes": default_sizes
            },
            "products": products
        }
        
        # Salva manifest
        success = write_json_file(output_path, manifest, indent=2)
        
        if success:
            print(f"✅ Manifest generato: {output_path}")
            print(f"📦 Prodotti creati: {len(products)}")
            
            # Statistiche per tipo
            type_counts = {}
            for product in products:
                ptype = product["type"]
                type_counts[ptype] = type_counts.get(ptype, 0) + 1
            
            for ptype, count in type_counts.items():
                print(f"   - {ptype}: {count} prodotti")
            
            return True
        else:
            print(f"❌ Errore salvataggio manifest")
            return False
            
    except Exception as e:
        print(f"❌ Errore migrazione directory: {e}")
        logger.exception("Dettaglio errore migrazione directory")
        return False


def validate_migrated_manifest(manifest_path: str) -> bool:
    """
    Valida manifest migrato.
    
    Args:
        manifest_path: Percorso manifest da validare
        
    Returns:
        True se valido
    """
    print(f"🔍 Validazione manifest: {manifest_path}")
    
    try:
        from src.utils.io import read_manifest_file
        
        # Usa validator esistente
        manifest = read_manifest_file(manifest_path)
        
        print(f"✅ Manifest valido:")
        print(f"   📦 Prodotti: {len(manifest['products'])}")
        print(f"   📅 Generato: {manifest.get('generated_at', 'N/A')}")
        
        # Statistiche aggiuntive
        type_counts = {}
        total_variants = 0
        
        for product in manifest['products']:
            ptype = product.get('type', 'unknown')
            type_counts[ptype] = type_counts.get(ptype, 0) + 1
            total_variants += len(product.get('variants', []))
        
        print(f"   🎯 Varianti totali: {total_variants}")
        for ptype, count in type_counts.items():
            print(f"   - {ptype}: {count} prodotti")
        
        return True
        
    except Exception as e:
        print(f"❌ Validazione fallita: {e}")
        return False


def main():
    parser = argparse.ArgumentParser(description="Migra dati da Printify a manifest Printful")
    
    # Modalità di migrazione (mutually exclusive)
    mode_group = parser.add_mutually_exclusive_group(required=True)
    
    mode_group.add_argument('--input', '-i',
                           help='File CSV risultati Printify da migrare')
    
    mode_group.add_argument('--from-upscaled',
                           help='Directory upscaled da cui generare manifest')
    
    # Output
    parser.add_argument('--output', '-o', required=True,
                       help='Percorso manifest JSON di output')
    
    # Parametri per migrazione directory
    parser.add_argument('--titoli',
                       default='Titoli',
                       help='Directory titoli curvati (per --from-upscaled)')
    
    parser.add_argument('--colors',
                       default='White,Black',
                       help='Colori di default separati da virgola')
    
    parser.add_argument('--tshirt-sizes',
                       default='S,M,L,XL',
                       help='Taglie T-shirt separate da virgola')
    
    parser.add_argument('--hoodie-sizes', 
                       default='S,M,L,XL',
                       help='Taglie hoodie separate da virgola')
    
    parser.add_argument('--hat-sizes',
                       default='One Size',
                       help='Taglie cappello separate da virgola')
    
    # URL base per asset esterni
    parser.add_argument('--base-url',
                       help='URL base per asset esterni (es. https://cdn.example.com/assets)')
    
    # Opzioni aggiuntive
    parser.add_argument('--validate-only',
                       action='store_true',
                       help='Solo valida manifest esistente')
    
    parser.add_argument('--verbose', '-v',
                       action='store_true',
                       help='Output verboso')
    
    args = parser.parse_args()
    
    # Setup logging verbose
    if args.verbose:
        import logging
        logging.getLogger().setLevel(logging.DEBUG)
    
    # Modalità solo validazione
    if args.validate_only:
        if os.path.exists(args.output):
            success = validate_migrated_manifest(args.output)
            sys.exit(0 if success else 1)
        else:
            print(f"❌ File non esistente: {args.output}")
            sys.exit(1)
    
    try:
        # Assicura che directory output esista
        output_dir = os.path.dirname(args.output)
        if output_dir:
            ensure_directory(output_dir)
        
        success = False
        
        # Modalità migrazione CSV
        if args.input:
            if not os.path.exists(args.input):
                print(f"❌ File CSV non trovato: {args.input}")
                sys.exit(1)
            
            success = migrate_from_printify_csv(
                csv_path=args.input,
                output_path=args.output,
                base_url=args.base_url
            )
        
        # Modalità migrazione directory upscaled
        elif args.from_upscaled:
            if not os.path.exists(args.from_upscaled):
                print(f"❌ Directory upscaled non trovata: {args.from_upscaled}")
                sys.exit(1)
            
            # Parse opzioni
            colors = [c.strip() for c in args.colors.split(',')]
            default_sizes = {
                "tshirt": [s.strip() for s in args.tshirt_sizes.split(',')],
                "hoodie": [s.strip() for s in args.hoodie_sizes.split(',')],
                "hat": [s.strip() for s in args.hat_sizes.split(',')]
            }
            
            success = migrate_from_upscaled_directory(
                upscaled_dir=args.from_upscaled,
                titoli_dir=args.titoli,
                output_path=args.output,
                base_url=args.base_url,
                default_colors=colors,
                default_sizes=default_sizes
            )
        
        # Validazione finale se migrazione riuscita
        if success:
            print(f"\n🔍 Validazione finale...")
            is_valid = validate_migrated_manifest(args.output)
            
            if is_valid:
                print(f"\n🎉 MIGRAZIONE COMPLETATA CON SUCCESSO!")
                print(f"📄 Manifest pronto: {args.output}")
                exit_code = 0
            else:
                print(f"\n⚠️ MIGRAZIONE COMPLETATA MA MANIFEST NON VALIDO")
                exit_code = 2
        else:
            print(f"\n💥 MIGRAZIONE FALLITA!")
            exit_code = 1
            
    except KeyboardInterrupt:
        print(f"\n🛑 Migrazione interrotta dall'utente")
        exit_code = 130
        
    except Exception as e:
        print(f"\n💥 Errore inaspettato: {e}")
        logger.exception("Errore critico migrazione")
        exit_code = 1
    
    sys.exit(exit_code)


if __name__ == '__main__':
    main()