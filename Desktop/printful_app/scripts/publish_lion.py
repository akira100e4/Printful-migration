#!/usr/bin/env python3
"""
Script per pubblicare il prodotto "Lion" su Printful - VERSIONE FINALE A PROVA DI ERRORE

FIX IMPLEMENTATI:
- Auto-rilevamento Store ID se mancante nel .env
- Pre-flight con endpoint @external_id documentato
- Parsing robusto a prova di shape diverse
- Fallback automatico senza errore se PRINTFUL_STORE_ID assente

Uso:
    python scripts/publish_lion_bulletproof.py

Requisiti .env:
    PRINTFUL_TOKEN=your_token_here
    PRINTFUL_STORE_ID=your_store_id_here  # OPZIONALE - auto-rilevato se assente
"""

import os
import sys
import json
import asyncio
import aiohttp
from datetime import datetime
from typing import Dict, List, Any, Optional

# Configurazione
PRINTFUL_API_BASE = "https://api.printful.com"
ASSET_BASE_URL = "https://akira100e4.github.io/onlyone-assets"

# Mapping colori chiari che richiedono asset scuri
LIGHT_COLORS = {
    'white', 'silver', 'natural', 'light gray', 'light grey', 'cream',
    'ivory', 'beige', 'yellow', 'light yellow', 'light blue', 'light pink', 
    'light green', 'mint', 'pale', 'off white', 'heather grey', 'heather gray',
    'sand', 'tan', 'khaki', 'light khaki', 'athletic heather', 'ash',
    'daisy', 'tropical blue', 'sapphire', 'sport grey', 'graphite heather',
    'carolina blue', 'azalea', 'heliconia'
}

# Coordinate positioning precise
POSITIONS = {
    "front_logo_tshirt": {
        "area_width": 1800, "area_height": 2400,
        "width": 300, "height": 300, "top": 300, "left": 750
    },
    "front_logo_hoodie": {
        "area_width": 2100, "area_height": 2100,
        "width": 350, "height": 350, "top": 350, "left": 875
    },
    "front_logo_sweatshirt": {
        "area_width": 1800, "area_height": 2400,
        "width": 300, "height": 300, "top": 300, "left": 750
    },
    "back_full_design": {
        "area_width": 1800, "area_height": 2400,
        "width": 1800, "height": 2400, "top": 0, "left": 0
    }
}

# Variant IDs reali
REAL_VARIANT_IDS = {
    "tshirt": {
        "white": 504, "black": 505, "charcoal": 510, "navy": 527,
        "red": 530, "royal": 531, "sport_grey": 534, "irish_green": 523,
    },
    "sweatshirt": {
        "white": 5427, "black": 5435, "charcoal": 16883, "navy": 5499,
        "red": 5443, "royal": 16871, "sport_grey": 5515, "sand": 16877,
    },
    "hoodie": {
        "white": 5523, "black": 5531, "charcoal": 16860, "navy": 5595,
        "red": 5539, "royal": 16851, "sport_grey": 5611, "ash": 20547,
    }
}

# A) Auto-rilevamento Store ID se mancante
async def resolve_store_id(session: aiohttp.ClientSession, env_store_id: Optional[str]) -> str:
    """Auto-rileva Store ID se mancante nel .env"""
    if env_store_id:
        print(f"🏪 Store ID da .env: {env_store_id}")
        return env_store_id
    
    print("🔍 Auto-rilevamento Store ID...")
    url = f"{PRINTFUL_API_BASE}/stores"
    
    async with session.get(url) as resp:
        txt = await resp.text()
        
        if resp.status != 200:
            raise RuntimeError(f"Impossibile recuperare stores: {resp.status} - {txt[:300]}")
        
        data = json.loads(txt)
        items = data.get("result") or data.get("data") or []
        
        if not isinstance(items, list) or not items:
            raise RuntimeError("Nessuno store disponibile per questo token: impossibile proseguire")
        
        # Preferisci quello che contiene 'OnlyOne' nel name, altrimenti il primo
        target = next((s for s in items if "onlyone" in (s.get("name", "").lower())), items[0])
        sid = str(target.get("id"))
        store_name = target.get("name", "(senza nome)")
        
        print(f"🏪 Store auto-selezionato: {store_name} (ID={sid})")
        
        if len(items) > 1:
            print(f"   ⚠️  Trovati {len(items)} store, scelto automaticamente il primo/OnlyOne")
        
        return sid

# B) Pre-flight corretto via External ID con @
async def fetch_product_by_external_id(session: aiohttp.ClientSession, external_id: str) -> Optional[Dict[str, Any]]:
    """Fetch prodotto esistente usando endpoint @external_id documentato"""
    url = f"{PRINTFUL_API_BASE}/store/products/@{external_id}"
    
    async with session.get(url) as r:
        body = await r.text()
        
        if r.status == 404:
            print(f"   ℹ️  Prodotto @{external_id} non esistente (404)")
            return None
        
        if r.status != 200:
            print(f"   ⚠️  GET @{external_id} status={r.status} body={body[:300]}")
            return None
        
        try:
            data = json.loads(body)
            res = data.get("result") or data.get("data")
            
            # Compatibilità: alcuni ambienti restituiscono direttamente l'oggetto prodotto
            product = res or data
            
            if product and isinstance(product, dict):
                product_id = product.get("id") or product.get("sync_product", {}).get("id")
                print(f"   ✅ Prodotto @{external_id} esistente: ID={product_id}")
                return product
            else:
                print(f"   ⚠️  Prodotto @{external_id}: risposta non valida")
                return None
                
        except json.JSONDecodeError as e:
            print(f"   ❌ Errore parsing @{external_id}: {e}")
            return None

# C) Parsing risposta POST/PUT a prova di shape
def parse_product_response(data: Dict[str, Any]) -> tuple[Optional[str], int]:
    """Parsing robusto della risposta per estrarre ID e conteggio varianti"""
    res = data.get("result") if isinstance(data.get("result"), dict) else data
    
    # Cerca varianti in vari posti
    variants = res.get("sync_variants") or res.get("variants") or []
    count = len(variants) if isinstance(variants, list) else (res.get("variants") or 0)
    
    # Cerca Product ID
    pid = None
    
    # Primo tentativo: sync_product.id
    if "sync_product" in res and isinstance(res["sync_product"], dict):
        pid = res["sync_product"].get("id")
    
    # Fallback: direttamente in result o root
    if not pid:
        pid = res.get("id") or data.get("id")
    
    return pid, int(count or 0)

class PrintfulPublisher:
    """Publisher con auto-rilevamento Store ID e parsing robusto"""
    
    def __init__(self, api_token: str, store_id: str):
        self.api_token = api_token
        self.store_id = store_id
        self.session = None
        
    async def __aenter__(self):
        self.session = aiohttp.ClientSession(
            headers={
                "Authorization": f"Bearer {self.api_token}",
                "Content-Type": "application/json",
                "X-PF-Store-Id": self.store_id
            }
        )
        return self
        
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()
    
    def is_light_color(self, color_name: str) -> bool:
        return any(light in color_name.lower() for light in LIGHT_COLORS)
    
    def get_asset_urls(self, is_light_color: bool) -> Dict[str, str]:
        return {
            "front_logo": f"{ASSET_BASE_URL}/n1_{'black' if is_light_color else 'white'}.png",
            "back_composed": f"{ASSET_BASE_URL}/lion_back_composed_for_{'light' if is_light_color else 'dark'}_colors.png"
        }
    
    def build_files_for_variant(self, product_type: str, color: str) -> List[Dict[str, Any]]:
        is_light = self.is_light_color(color)
        assets = self.get_asset_urls(is_light)
        
        files = []
        
        # FRONT - Logo piccolo
        front_position_key = f"front_logo_{product_type}"
        files.append({
            "type": "default",
            "url": assets["front_logo"],
            "position": POSITIONS[front_position_key]
        })
        
        # BACK - Design composito
        files.append({
            "type": "back",
            "url": assets["back_composed"],
            "position": POSITIONS["back_full_design"]
        })
        
        return files
    
    def build_sync_variants(self) -> List[Dict[str, Any]]:
        sync_variants = []
        
        for product_type, color_variants in REAL_VARIANT_IDS.items():
            price = "25.00" if product_type == "tshirt" else "35.00"
            
            for color, variant_id in color_variants.items():
                external_id = f"lion_{color}_{product_type}_{variant_id}"
                files = self.build_files_for_variant(product_type, color)
                
                sync_variant = {
                    "external_id": external_id,
                    "variant_id": variant_id,
                    "retail_price": price,
                    "files": files
                }
                
                sync_variants.append(sync_variant)
        
        return sync_variants
    
    def build_payload(self) -> Dict[str, Any]:
        sync_variants = self.build_sync_variants()
        
        payload = {
            "sync_product": {
                "external_id": "onlyone_lion",
                "name": "Lion - OnlyOne", 
                "thumbnail": f"{ASSET_BASE_URL}/lion.png"
            },
            "sync_variants": sync_variants
        }
        
        return payload
    
    def validate_payload(self, payload: Dict[str, Any]) -> bool:
        print("🔍 Validazione payload...")
        
        # Controlla sync_product
        sync_product = payload.get("sync_product", {})
        if not all(key in sync_product for key in ["external_id", "name", "thumbnail"]):
            print("   ❌ sync_product incompleto")
            return False
        print(f"   ✅ sync_product: {sync_product['name']}")
        
        # Controlla sync_variants
        sync_variants = payload.get("sync_variants", [])
        if not sync_variants:
            print("   ❌ Nessuna sync_variant")
            return False
        
        print(f"   ✅ sync_variants: {len(sync_variants)} varianti")
        print(f"   🏪 Store ID in uso: {self.store_id}")
        
        # Valida prime 3 varianti con check sui 2 files
        for i, variant in enumerate(sync_variants[:3]):
            required_keys = ["external_id", "variant_id", "retail_price", "files"]
            if not all(key in variant for key in required_keys):
                print(f"   ❌ Variante {i}: campi mancanti")
                return False
            
            files = variant.get("files", [])
            if len(files) != 2:
                print(f"   ❌ Variante {i}: {len(files)} files invece di 2")
                return False
            
            # Check types corretti (default + back)
            types = [f.get("type") for f in files]
            if not (("default" in types or "front" in types) and "back" in types):
                print(f"   ❌ Variante {i}: attesi file type {{front/default}} + back. Trovati: {types}")
                return False
            
            print(f"   ✅ Variante {i}: {variant['external_id']} (€{variant['retail_price']}) - Types: {types}")
        
        return True
    
    async def publish_product(self) -> Dict[str, Any]:
        payload = self.build_payload()
        
        print(f"📦 Pubblicazione Lion su Printful...")
        print(f"   ➤ Varianti totali: {len(payload['sync_variants'])}")
        print(f"   ➤ Asset base URL: {ASSET_BASE_URL}")
        
        # Validazione
        if not self.validate_payload(payload):
            raise Exception("Payload non valido")
        
        # Salva payload per debug
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        payload_file = f"lion_payload_bulletproof_{timestamp}.json"
        with open(payload_file, "w") as f:
            json.dump(payload, f, indent=2)
        print(f"   💾 Payload salvato: {payload_file}")
        
        # Pre-flight: check esistenza con @external_id
        print("\n🔎 Pre-flight check esistenza prodotto...")
        existing = await fetch_product_by_external_id(self.session, "onlyone_lion")
        
        if existing:
            # UPDATE esistente
            sp_id = existing.get("id") or existing.get("sync_product", {}).get("id")
            method = "PUT"
            url = f"{PRINTFUL_API_BASE}/store/products/{sp_id}"
            print(f"   🔄 UPDATE prodotto esistente ID={sp_id}")
        else:
            # CREATE nuovo
            method = "POST"
            url = f"{PRINTFUL_API_BASE}/store/products"
            print(f"   ✨ CREATE nuovo prodotto")
        
        print(f"   ➤ {method} {url}")
        
        # Chiamata principale con parsing robusto
        print(f"\n🚀 Invio richiesta {method}...")
        
        async with self.session.request(method, url, json=payload) as resp:
            body = await resp.text()
            
            # Log raw response per debug
            print(f"🔎 RAW RESPONSE ({resp.status}): {body[:800]}")
            
            if resp.status not in (200, 201):
                print(f"   ❌ ERRORE API: {resp.status}")
                print(f"   ➤ Risposta: {body}")
                
                # Salva errore per debug
                error_file = f"lion_error_bulletproof_{timestamp}.json"
                with open(error_file, "w") as f:
                    json.dump({
                        "status": resp.status,
                        "response": body,
                        "payload_sent": payload,
                        "method_used": method,
                        "url_used": url
                    }, f, indent=2)
                
                raise RuntimeError(f"{method} failed {resp.status}: {body[:600]}")
            
            # Parsing con le funzioni robuste
            try:
                data = json.loads(body)
                pid, vcount = parse_product_response(data)
                
                if not pid or vcount == 0:
                    print(f"   ⚠️  {method} succeeded ma missing id/variants")
                    print(f"   ➤ Product ID: {pid}, Varianti: {vcount}")
                    print(f"   ➤ Continuando con post-check...")
                else:
                    print(f"   ✅ {method} OK → product_id={pid}, variants={vcount}")
                
                # Post-check: verifica via @external_id
                print(f"\n🔎 Post-check verifica pubblicazione...")
                post = await fetch_product_by_external_id(self.session, "onlyone_lion")
                
                if not post:
                    raise RuntimeError("Post-check: prodotto non trovato via @external_id")
                
                final_pid = post.get("id") or post.get("sync_product", {}).get("id")
                final_name = post.get("name", "N/A")
                print(f"   ✅ Prodotto confermato: ID={final_pid}, Nome='{final_name}'")
                
                # GET details per conteggio finale varianti
                async with self.session.get(f"{PRINTFUL_API_BASE}/store/products/{final_pid}") as detail_resp:
                    detail_body = await detail_resp.text()
                    
                    if detail_resp.status == 200:
                        try:
                            detail_data = json.loads(detail_body)
                            detail_result = detail_data.get("result") or detail_data.get("data") or {}
                            variants = detail_result.get("sync_variants") or detail_result.get("variants") or []
                            final_vcount = len(variants)
                            print(f"   ➤ Varianti (GET details): {final_vcount} confermate")
                        except Exception:
                            print(f"   🔎 GET details raw: {detail_body[:200]}")
                    else:
                        print(f"   ⚠️  GET details failed: {detail_resp.status}")
                
                # Salva risultato
                result_file = f"lion_result_bulletproof_{timestamp}.json"
                with open(result_file, "w") as f:
                    json.dump(data, f, indent=2)
                print(f"   💾 Risultato salvato: {result_file}")
                
                return data
                
            except json.JSONDecodeError as e:
                raise RuntimeError(f"Risposta non JSON valida: {e} - Body: {body[:400]}")

def load_env_token() -> str:
    """Carica solo il token (Store ID ora opzionale)"""
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env_path = os.path.join(project_root, ".env")
    
    if not os.path.exists(env_path):
        raise FileNotFoundError(f"File .env non trovato: {env_path}")
    
    token = None
    
    with open(env_path, "r") as f:
        for line in f:
            line = line.strip()
            if line.startswith("PRINTFUL_TOKEN="):
                token = line.split("=", 1)[1].strip()
                break
    
    if not token:
        raise ValueError("PRINTFUL_TOKEN non trovato o vuoto nel file .env")
    
    return token

def get_env_store_id() -> Optional[str]:
    """Carica Store ID opzionale da .env"""
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env_path = os.path.join(project_root, ".env")
    
    if not os.path.exists(env_path):
        return None
    
    with open(env_path, "r") as f:
        for line in f:
            line = line.strip()
            if line.startswith("PRINTFUL_STORE_ID="):
                store_id = line.split("=", 1)[1].strip()
                return store_id if store_id else None
    
    return None

def check_assets_accessibility():
    import urllib.request
    
    print("🌐 Verifica accessibilità asset online...")
    
    assets = [
        f"{ASSET_BASE_URL}/n1_black.png", 
        f"{ASSET_BASE_URL}/n1_white.png",
        f"{ASSET_BASE_URL}/lion_back_composed_for_light_colors.png",
        f"{ASSET_BASE_URL}/lion_back_composed_for_dark_colors.png"
    ]
    
    all_accessible = True
    for asset_url in assets:
        try:
            response = urllib.request.urlopen(asset_url)
            if response.getcode() == 200:
                print(f"   ✅ {asset_url}")
            else:
                print(f"   ❌ {asset_url} (Status: {response.getcode()})")
                all_accessible = False
        except Exception as e:
            print(f"   ❌ {asset_url} (Errore: {e})")
            all_accessible = False
    
    return all_accessible

async def main():
    print("🚀 OnlyOne - Pubblicazione Lion A PROVA DI ERRORE")
    print(f"📅 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print()
    print("🔧 FIX A PROVA DI ERRORE:")
    print("   • Auto-rilevamento Store ID se mancante")
    print("   • Endpoint @external_id documentato")
    print("   • Parsing robusto multi-shape")
    print("   • Fallback automatico senza crash")
    print()
    
    try:
        # Carica token (obbligatorio)
        token = load_env_token()
        print("✅ Token Printful caricato")
        
        # Verifica asset
        if not check_assets_accessibility():
            print("\n❌ Alcuni asset non sono accessibili!")
            return
        print("✅ Tutti gli asset sono accessibili")
        
        # Sessione base per auto-rilevamento store
        base_headers = {
            "Authorization": f"Bearer {token}", 
            "Content-Type": "application/json"
        }
        
        async with aiohttp.ClientSession(headers=base_headers) as base_sess:
            # Auto-rilevamento Store ID (con fallback da .env)
            env_store_id = get_env_store_id()
            store_id = await resolve_store_id(base_sess, env_store_id)
        
        # Conferma finale
        total_variants = sum(len(colors) for colors in REAL_VARIANT_IDS.values())
        print(f"\n⚠️  PUBBLICAZIONE REALE su Store {store_id}")
        print(f"   Verranno gestite {total_variants} varianti del prodotto 'Lion - OnlyOne'")
        print("   (CREATE nuovo o UPDATE esistente)")
        print()
        
        proceed = input("   Procedere? (scrivi 'SI' per confermare): ")
        if proceed != "SI":
            print("   Operazione annullata")
            return
        
        print()
        
        # Pubblicazione con Store ID risolto
        async with PrintfulPublisher(token, store_id) as publisher:
            result = await publisher.publish_product()
            
            print("\n🎉 PROCESSO COMPLETATO!")
            print("📋 Prossimi passi:")
            print("   1. Controlla dashboard Printful")
            print("   2. Verifica prodotto e varianti")
            print("   3. Testa ordine di prova")
            print("   4. Genera mockup se necessario")
                
    except Exception as e:
        print(f"\n❌ Errore: {e}")
        print("🔧 Controlla i file di log per dettagli")

if __name__ == "__main__":
    asyncio.run(main())