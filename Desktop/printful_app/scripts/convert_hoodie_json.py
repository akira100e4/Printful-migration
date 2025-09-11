# scripts/convert_hoodie_json.py
"""
Script per convertire il file JSON delle hoodie (Gildan 18500) in formato mapping
"""

import json
import os
import sys
from datetime import datetime

# Aggiungi path del progetto
script_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(script_dir)
sys.path.insert(0, project_root)

from src.utils.io import write_json_file, ensure_directory


def parse_multiline_json(file_path: str):
    """Parse file JSON multi-line"""
    json_objects = []
    
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # Dividi in oggetti JSON separati
    lines = content.split('\n')
    current_object = ''
    
    for line in lines:
        current_object += line + '\n'
        
        # Se la riga termina con } significa che l'oggetto è completo
        if line.strip() == '}':
            try:
                obj = json.loads(current_object.strip())
                json_objects.append(obj)
                current_object = ''
            except json.JSONDecodeError as e:
                print(f"⚠️ Errore parsing JSON: {e}")
                current_object = ''
    
    return json_objects


def create_hoodie_mapping(json_objects: list) -> dict:
    """Crea mapping colore -> taglia -> variant_id per hoodie"""
    mapping = {}
    
    for obj in json_objects:
        variant_id = obj['id']
        color = obj['color'].strip()
        size = obj['size'].strip()
        
        # Inizializza colore se non esiste
        if color not in mapping:
            mapping[color] = {}
        
        # Aggiungi mapping taglia -> variant_id
        mapping[color][size] = variant_id
    
    return mapping


def main():
    print("🚀 === CONVERSIONE HOODIE JSON TO MAPPING ===")
    
    input_file = "gildan18500_hoodie_variants.css"  # Nome del file che hai fornito
    output_dir = "data/variants"
    
    if not os.path.exists(input_file):
        print(f"❌ File non trovato: {input_file}")
        return
    
    try:
        # Parse del file JSON multi-line
        print(f"📄 Leggendo {input_file}...")
        json_objects = parse_multiline_json(input_file)
        print(f"   ✅ {len(json_objects)} varianti trovate")
        
        # Crea mapping
        mapping = create_hoodie_mapping(json_objects)
        print(f"   🎨 {len(mapping)} colori processati")
        
        # Statistiche
        total_variants = sum(len(sizes) for sizes in mapping.values())
        colors = sorted(mapping.keys())
        sizes = sorted(set(size for sizes in mapping.values() for size in sizes.keys()))
        
        print(f"   📊 Statistiche:")
        print(f"      - Colori: {len(colors)}")
        print(f"      - Taglie: {sizes}")
        print(f"      - Varianti totali: {total_variants}")
        
        # Crea struttura finale
        mapping_data = {
            "metadata": {
                "product_type": "hoodie",
                "generated_at": datetime.now().isoformat(),
                "total_colors": len(mapping),
                "total_variants": total_variants,
                "source": "local_json",
                "source_file": input_file,
                "catalog_mapping": {
                    "catalog_product_id": 145,  # Product ID corretto per Gildan 18500
                    "brand": "Gildan",
                    "model": "18500"
                }
            },
            "mapping": mapping
        }
        
        # Salva file
        ensure_directory(output_dir)
        output_file = os.path.join(output_dir, "hoodie.json")
        
        # Backup del file esistente se presente
        if os.path.exists(output_file):
            backup_file = f"{output_file}.backup"
            import shutil
            shutil.copy2(output_file, backup_file)
            print(f"   💾 Backup creato: {backup_file}")
        
        success = write_json_file(output_file, mapping_data, indent=2, backup=False)
        
        if success:
            file_size_kb = os.path.getsize(output_file) / 1024
            print(f"   ✅ Hoodie mapping salvato: {output_file} ({file_size_kb:.1f} KB)")
            
            # Mostra sample del mapping
            print(f"\n📋 Sample mapping:")
            sample_colors = list(mapping.keys())[:3]
            for color in sample_colors:
                sample_sizes = list(mapping[color].keys())[:4]
                sample_mapping = {size: mapping[color][size] for size in sample_sizes}
                print(f"   {color}: {sample_mapping}")
            
            print(f"\n🎯 HOODIE MAPPING AGGIORNATO!")
            print(f"   📦 Modello: Gildan 18500 Heavy Blend Hooded Sweatshirt")
            print(f"   🎨 Colori: {len(colors)}")  
            print(f"   📏 Taglie: {len(sizes)}")
            print(f"   🎯 Varianti: {total_variants}")
            
        else:
            print(f"   ❌ Errore salvataggio file")
            
    except Exception as e:
        print(f"💥 Errore: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()