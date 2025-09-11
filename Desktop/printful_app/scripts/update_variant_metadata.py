# scripts/update_variant_metadata.py
"""
Script per aggiornare i metadata nei file variant con i catalog_product_id corretti
"""

import json
import os

def update_variant_metadata():
    """Aggiorna metadata nei file variants con product ID corretti"""
    
    # Mapping dei product ID corretti
    correct_ids = {
        "tshirt": 12,    # Gildan 64000 
        "hoodie": 145    # Gildan 18000
    }
    
    variants_dir = "data/variants"
    
    for product_type, correct_id in correct_ids.items():
        filepath = os.path.join(variants_dir, f"{product_type}.json")
        
        if os.path.exists(filepath):
            print(f"📝 Aggiornando {filepath}...")
            
            # Leggi file esistente
            with open(filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            # Aggiorna catalog_product_id
            if "metadata" in data and "catalog_mapping" in data["metadata"]:
                old_id = data["metadata"]["catalog_mapping"]["catalog_product_id"]
                data["metadata"]["catalog_mapping"]["catalog_product_id"] = correct_id
                
                print(f"   ✅ Product ID: {old_id} → {correct_id}")
                
                # Salva file aggiornato
                with open(filepath, 'w', encoding='utf-8') as f:
                    json.dump(data, f, indent=2, ensure_ascii=False)
                
                print(f"   💾 File aggiornato")
            else:
                print(f"   ⚠️ Struttura metadata non trovata")
        else:
            print(f"   ❌ File non trovato: {filepath}")

if __name__ == "__main__":
    print("🔧 === AGGIORNAMENTO METADATA VARIANTS ===")
    update_variant_metadata()
    print("✅ Aggiornamento completato")
