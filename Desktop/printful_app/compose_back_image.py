#!/usr/bin/env python3
"""
Script per comporre l'immagine back unificata per Lion.

Questo script:
1. Scarica gli asset da GitHub Pages
2. Compone canvas 1800x2400 con design + logo + testo
3. Genera versioni per colori chiari e scuri
4. Salva i file pronti per il caricamento

Requisiti:
    pip install Pillow requests
"""

import os
import requests
from PIL import Image, ImageDraw
import json

# Configurazione
ASSET_BASE_URL = "https://akira100e4.github.io/onlyone-assets"
OUTPUT_DIR = "composed_assets"

# Dimensioni print area per il back (da tutti i prodotti)
BACK_AREA = {
    "width": 1800,
    "height": 2400
}

# Posizioni precise (dalle coordinate che avevamo calcolato)
POSITIONS = {
    "main_design": {
        "width": 1440,
        "height": 1440, 
        "x": 180,  # left
        "y": 300   # top
    },
    "logo_n1": {
        "width": 200,
        "height": 200,
        "x": 100,   # left
        "y": 2000   # top  
    },
    "onlyone_text": {
        "width": 400,
        "height": 120,
        "x": 1300,  # left
        "y": 2040   # top
    }
}

def download_asset(url: str, filename: str) -> str:
    """Scarica un asset e lo salva localmente"""
    print(f"Scaricando {url}...")
    
    response = requests.get(url)
    response.raise_for_status()
    
    # Crea directory se necessaria
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    
    filepath = os.path.join(OUTPUT_DIR, filename)
    with open(filepath, 'wb') as f:
        f.write(response.content)
    
    print(f"✅ Salvato: {filepath}")
    return filepath

def resize_with_aspect_ratio(image: Image.Image, target_width: int, target_height: int) -> Image.Image:
    """Ridimensiona mantenendo aspect ratio e centrando"""
    
    # Calcola il fattore di scala per adattare nell'area target
    scale_w = target_width / image.width
    scale_h = target_height / image.height
    scale = min(scale_w, scale_h)  # Usa il minore per non uscire dall'area
    
    # Nuove dimensioni
    new_width = int(image.width * scale)
    new_height = int(image.height * scale)
    
    # Ridimensiona
    resized = image.resize((new_width, new_height), Image.Resampling.LANCZOS)
    
    # Se necessario, crea una nuova immagine centrata nell'area target
    if new_width != target_width or new_height != target_height:
        centered = Image.new('RGBA', (target_width, target_height), (0, 0, 0, 0))
        
        # Calcola posizione per centrare
        paste_x = (target_width - new_width) // 2
        paste_y = (target_height - new_height) // 2
        
        centered.paste(resized, (paste_x, paste_y), resized if resized.mode == 'RGBA' else None)
        return centered
    
    return resized

def compose_back_image(is_light_color: bool) -> str:
    """Compone l'immagine back per colori chiari o scuri"""
    
    color_type = "light" if is_light_color else "dark"
    print(f"\nComponendo immagine back per colori {color_type}...")
    
    # Crea canvas trasparente
    canvas = Image.new('RGBA', (BACK_AREA["width"], BACK_AREA["height"]), (0, 0, 0, 0))
    
    # 1. DESIGN PRINCIPALE (aquila) - sempre uguale
    main_design_path = os.path.join(OUTPUT_DIR, "lion.png")
    main_design = Image.open(main_design_path).convert('RGBA')
    
    # Ridimensiona design principale
    main_resized = resize_with_aspect_ratio(
        main_design, 
        POSITIONS["main_design"]["width"],
        POSITIONS["main_design"]["height"]
    )
    
    # Incolla design principale
    canvas.paste(
        main_resized,
        (POSITIONS["main_design"]["x"], POSITIONS["main_design"]["y"]),
        main_resized
    )
    
    # 2. LOGO N.1 (colore appropriato)
    logo_filename = f"n1_{'black' if is_light_color else 'white'}.png"
    logo_path = os.path.join(OUTPUT_DIR, logo_filename)
    logo = Image.open(logo_path).convert('RGBA')
    
    # Ridimensiona logo
    logo_resized = resize_with_aspect_ratio(
        logo,
        POSITIONS["logo_n1"]["width"], 
        POSITIONS["logo_n1"]["height"]
    )
    
    # Incolla logo
    canvas.paste(
        logo_resized,
        (POSITIONS["logo_n1"]["x"], POSITIONS["logo_n1"]["y"]),
        logo_resized
    )
    
    # 3. TESTO ONLYONE (colore appropriato)
    text_filename = f"the_only_one_text_{'darkgray' if is_light_color else 'lightgray'}.png"
    text_path = os.path.join(OUTPUT_DIR, text_filename)
    text = Image.open(text_path).convert('RGBA')
    
    # Ridimensiona testo
    text_resized = resize_with_aspect_ratio(
        text,
        POSITIONS["onlyone_text"]["width"],
        POSITIONS["onlyone_text"]["height"]
    )
    
    # Incolla testo
    canvas.paste(
        text_resized,
        (POSITIONS["onlyone_text"]["x"], POSITIONS["onlyone_text"]["y"]),
        text_resized
    )
    
    # Salva risultato
    output_filename = f"lion_back_composed_for_{color_type}_colors.png"
    output_path = os.path.join(OUTPUT_DIR, output_filename)
    canvas.save(output_path, 'PNG')
    
    print(f"✅ Immagine back composta salvata: {output_path}")
    return output_path

def main():
    """Funzione principale"""
    print("🎨 Composizione immagini back per Lion")
    print("=" * 50)
    
    try:
        # Lista asset da scaricare
        assets_to_download = [
            ("lion.png", "lion.png"),
            ("n1_black.png", "n1_black.png"), 
            ("n1_white.png", "n1_white.png"),
            ("the_only_one_text_darkgray.png", "the_only_one_text_darkgray.png"),
            ("the_only_one_text_lightgray.png", "the_only_one_text_lightgray.png")
        ]
        
        # Scarica tutti gli asset
        print("📥 Download asset da GitHub Pages...")
        for asset_name, filename in assets_to_download:
            url = f"{ASSET_BASE_URL}/{asset_name}"
            download_asset(url, filename)
        
        # Componi immagini back
        print("\n🎨 Composizione immagini...")
        
        # Per colori chiari (usano asset scuri)
        light_colors_path = compose_back_image(is_light_color=True)
        
        # Per colori scuri (usano asset chiari)  
        dark_colors_path = compose_back_image(is_light_color=False)
        
        print("\n🎉 Composizione completata!")
        print("\n📋 File generati:")
        print(f"   • {light_colors_path}")
        print(f"   • {dark_colors_path}")
        
        print("\n📤 Prossimi passi:")
        print("1. Carica questi 2 file su GitHub Pages:")
        print("   - lion_back_composed_for_light_colors.png")
        print("   - lion_back_composed_for_dark_colors.png")
        print("2. Aggiorna l'URL nel codice publish_lion.py")
        print("3. Rilancia la pubblicazione")
        
        # Genera info per il codice
        info = {
            "back_images": {
                "light_colors": "lion_back_composed_for_light_colors.png",
                "dark_colors": "lion_back_composed_for_dark_colors.png"
            },
            "dimensions": BACK_AREA,
            "created_at": "2025-09-05",
            "description": "Immagini back composte per prodotto Lion - contengono design + logo + testo"
        }
        
        with open(os.path.join(OUTPUT_DIR, "composed_info.json"), 'w') as f:
            json.dump(info, f, indent=2)
        
        print(f"\n💾 Info salvate in: {OUTPUT_DIR}/composed_info.json")
        
    except Exception as e:
        print(f"❌ Errore: {e}")

if __name__ == "__main__":
    main()