# scripts/csv_to_variants.py
"""
Script per convertire CSV variant data in file mapping per data/variants/

Uso:
    python scripts/csv_to_variants.py --input-64000 gildan64000_variants.csv --input-18000 gildan18000_sweatshirt_variants_filtered.csv
"""

import argparse
import csv
import json
import os
import sys
from datetime import datetime
from typing import Dict, Any

# Aggiungi path del progetto
script_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(script_dir)
sys.path.insert(0, project_root)

from src.utils.io import write_json_file, ensure_directory


def parse_csv_to_mapping(csv_path: str, product_type: str, model_info: Dict[str, Any]) -> Dict[str, Any]:
    """
    Converte CSV variant data in formato mapping richiesto
    
    Args:
        csv_path: Percorso file CSV
        product_type: Tipo prodotto (tshirt, hoodie)
        model_info: Info sul modello (catalog_product_id, brand, model)
        
    Returns:
        Mapping nel formato richiesto
    """
    mapping = {}
    total_variants = 0
    
    print(f"📄 Leggendo {csv_path}...")
    
    try:
        with open(csv_path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            
            for row in reader:
                variant_id = int(row['variant_id'])
                color = row['color'].strip()
                size = row['size'].strip()
                
                # Inizializza colore se non esiste
                if color not in mapping:
                    mapping[color] = {}
                
                # Aggiungi mapping taglia -> variant_id
                mapping[color][size] = variant_id
                total_variants += 1
        
        # Crea struttura finale con metadata
        result = {
            "metadata": {
                "product_type": product_type,
                "generated_at": datetime.now().isoformat(),
                "total_colors": len(mapping),
                "total_variants": total_variants,
                "source": "local_csv",
                "source_file": os.path.basename(csv_path),
                "catalog_mapping": model_info
            },
            "mapping": mapping
        }
        
        print(f"   ✅ {len(mapping)} colori, {total_variants} varianti")
        
        # Mostra sample
        if mapping:
            first_color = list(mapping.keys())[0]
            print(f"   🎨 Sample ({first_color}): {list(mapping[first_color].keys())}")
        
        return result
        
    except Exception as e:
        print(f"   ❌ Errore: {e}")
        raise


def validate_mapping(mapping_data: Dict[str, Any]) -> bool:
    """Valida il mapping creato"""
    try:
        metadata = mapping_data["metadata"]
        mapping = mapping_data["mapping"]
        
        # Check metadata
        required_meta = ["product_type", "generated_at", "total_colors", "total_variants"]
        for key in required_meta:
            if key not in metadata:
                print(f"   ❌ Metadata mancante: {key}")
                return False
        
        # Check mapping
        if not mapping:
            print(f"   ❌ Mapping vuoto")
            return False
        
        # Check struttura mapping
        for color, sizes in mapping.items():
            if not isinstance(sizes, dict):
                print(f"   ❌ Struttura non valida per colore {color}")
                return False
            
            for size, variant_id in sizes.items():
                if not isinstance(variant_id, int) or variant_id <= 0:
                    print(f"   ❌ Variant ID non valido: {color}/{size} = {variant_id}")
                    return False
        
        # Verifica conteggi
        actual_variants = sum(len(sizes) for sizes in mapping.values())
        if actual_variants != metadata["total_variants"]:
            print(f"   ❌ Conteggio varianti non corrisponde: {actual_variants} vs {metadata['total_variants']}")
            return False
        
        print(f"   ✅ Mapping valido: {metadata['total_colors']} colori, {metadata['total_variants']} varianti")
        return True
        
    except Exception as e:
        print(f"   ❌ Errore validazione: {e}")
        return False


def save_mapping(mapping_data: Dict[str, Any], output_dir: str, product_type: str) -> bool:
    """Salva mapping su file"""
    try:
        ensure_directory(output_dir)
        
        filename = f"{product_type}.json"
        filepath = os.path.join(output_dir, filename)
        
        success = write_json_file(filepath, mapping_data, indent=2, backup=True)
        
        if success:
            file_size_kb = os.path.getsize(filepath) / 1024
            print(f"   💾 Salvato: {filepath} ({file_size_kb:.1f} KB)")
            return True
        else:
            print(f"   ❌ Errore salvataggio: {filepath}")
            return False
            
    except Exception as e:
        print(f"   ❌ Errore salvataggio: {e}")
        return False


def update_catalog_mapping_constants():
    """Aggiorna le costanti del catalog mapping per usare i nuovi ID"""
    
    print("\n🔧 AGGIORNAMENTO CATALOG_PRODUCT_MAPPING")
    print("📝 Modifica manualmente questo file:")
    print("   src/providers/printful/__init__.py")
    print("\n📋 Sostituisci CATALOG_PRODUCT_MAPPING con:")
    
    new_mapping = '''
CATALOG_PRODUCT_MAPPING = {
    "tshirt": {
        "catalog_product_id": 64000,  # Gildan 64000 Softstyle T-Shirt
        "brand": "Gildan",
        "model": "64000"
    },
    "hoodie": {
        "catalog_product_id": 18000,  # Gildan 18000 Heavy Blend Crewneck
        "brand": "Gildan", 
        "model": "18000"
    },
    "hat": {
        "catalog_product_id": 206,  # Yupoong 6245CM - mantieni per ora
        "brand": "Yupoong",
        "model": "6245CM"
    }
}
'''
    
    print(new_mapping)


def main():
    parser = argparse.ArgumentParser(description="Converte CSV variant data in file mapping")
    
    parser.add_argument('--input-64000', 
                       default='gildan64000_variants.csv',
                       help='File CSV per Gildan 64000 (T-shirt)')
    
    parser.add_argument('--input-18000',
                       default='gildan18000_sweatshirt_variants_filtered.csv', 
                       help='File CSV per Gildan 18000 (Hoodie)')
    
    parser.add_argument('--output-dir', '-o',
                       default='data/variants',
                       help='Directory output per file mapping')
    
    parser.add_argument('--validate-only',
                       action='store_true',
                       help='Solo valida file esistenti')
    
    args = parser.parse_args()
    
    print("🚀 === CONVERSIONE CSV TO VARIANTS ===")
    
    try:
        if args.validate_only:
            # Solo validazione
            print("🔍 Modalità validazione...")
            
            for product_type in ['tshirt', 'hoodie']:
                filepath = os.path.join(args.output_dir, f"{product_type}.json")
                if os.path.exists(filepath):
                    print(f"\n📁 Validando {filepath}...")
                    try:
                        with open(filepath, 'r', encoding='utf-8') as f:
                            mapping_data = json.load(f)
                        validate_mapping(mapping_data)
                    except Exception as e:
                        print(f"   ❌ Errore: {e}")
                else:
                    print(f"\n❌ File non trovato: {filepath}")
            
            return
        
        # Configurazione prodotti
        products_config = [
            {
                "csv_path": args.input_64000,
                "product_type": "tshirt", 
                "model_info": {
                    "catalog_product_id": 64000,
                    "brand": "Gildan",
                    "model": "64000"
                }
            },
            {
                "csv_path": args.input_18000,
                "product_type": "hoodie",
                "model_info": {
                    "catalog_product_id": 18000, 
                    "brand": "Gildan",
                    "model": "18000"
                }
            }
        ]
        
        # Converti ogni CSV
        success_count = 0
        
        for config in products_config:
            csv_path = config["csv_path"]
            product_type = config["product_type"]
            model_info = config["model_info"]
            
            print(f"\n📦 === {product_type.upper()} ===")
            
            if not os.path.exists(csv_path):
                print(f"❌ File CSV non trovato: {csv_path}")
                continue
            
            try:
                # Parse CSV
                mapping_data = parse_csv_to_mapping(csv_path, product_type, model_info)
                
                # Valida mapping
                if not validate_mapping(mapping_data):
                    continue
                
                # Salva mapping
                if save_mapping(mapping_data, args.output_dir, product_type):
                    success_count += 1
                
            except Exception as e:
                print(f"❌ Errore processing {product_type}: {e}")
        
        # Risultati finali
        print(f"\n📊 === RISULTATI ===")
        print(f"✅ Successi: {success_count}/{len(products_config)}")
        
        if success_count > 0:
            print(f"📁 File creati in: {args.output_dir}")
            update_catalog_mapping_constants()
            
            print(f"\n🚀 PROSSIMI PASSI:")
            print(f"1. Aggiorna CATALOG_PRODUCT_MAPPING come mostrato sopra")
            print(f"2. Testa: python src/main.py status")
            print(f"3. Testa: python scripts/pilot_create_product.py --dry-run")
        
    except Exception as e:
        print(f"💥 Errore critico: {e}")
        sys.exit(1)


if __name__ == '__main__':
    main()