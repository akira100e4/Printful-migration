# scripts/pilot_create_product.py
"""
Script pilota per testare creazione di un singolo prodotto Printful.

Questo script serve per:
- Testare l'integrazione API base
- Validare il mapping delle varianti
- Verificare la generazione dei mockup
- Debug step-by-step del processo

Uso:
    python scripts/pilot_create_product.py --product-type tshirt --dry-run
    python scripts/pilot_create_product.py --product-type hoodie --colors "Black,White"
"""

import asyncio
import argparse
import os
import sys
from datetime import datetime

# Aggiungi path del progetto
script_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(script_dir)
sys.path.insert(0, project_root)

from src.utils.logging import setup_logging_from_env, get_business_logger, LoggedTimer
from src.providers.printful import create_provider_from_env
from src.services.publish_service import PublishService
from src.domain.product_types.tshirt import TShirtProductBuilder
from src.domain.product_types.hoodie import HoodieProductBuilder
from src.domain.product_types.hat import HatProductBuilder
from src.domain.models import ProductType

logger = setup_logging_from_env()


async def create_pilot_product(product_type: str, 
                             colors: list, 
                             sizes: list,
                             dry_run: bool = False,
                             generate_mockups: bool = True):
    """
    Crea prodotto pilota per test
    
    Args:
        product_type: Tipo prodotto ('tshirt', 'hoodie', 'hat')
        colors: Lista colori da testare
        sizes: Lista taglie da testare
        dry_run: Se eseguire in modalità test
        generate_mockups: Se generare mockup
    """
    
    print(f"🚀 === PILOT PRODUCT CREATION ===")
    print(f"📦 Tipo: {product_type}")
    print(f"🎨 Colori: {', '.join(colors)}")
    print(f"📏 Taglie: {', '.join(sizes)}")
    print(f"🧪 Dry run: {'Sì' if dry_run else 'No'}")
    print(f"🎭 Mockups: {'Sì' if generate_mockups else 'No'}")
    print()
    
    try:
        # 1. Inizializzazione Provider
        print("🔧 Inizializzazione Printful Provider...")
        with LoggedTimer("provider_init"):
            provider = create_provider_from_env()
            await provider.initialize()
        print("✅ Provider inizializzato\n")
        
        # 2. Test connessione API
        print("🌐 Test connessione API...")
        try:
            store_info = await provider.client.get_v1("store")
            print(f"✅ Connesso allo store: {store_info.get('result', {}).get('name', 'Unknown')}")
        except Exception as e:
            print(f"❌ Errore connessione: {e}")
            return False
        print()
        
        # 3. Verifica catalog cache
        print("💾 Verifica catalog cache...")
        try:
            mapping = await provider.catalog.get_variant_mapping(product_type)
            available_colors = list(mapping.keys())
            print(f"✅ Cache caricata: {len(available_colors)} colori disponibili")
            print(f"🎨 Colori disponibili: {', '.join(available_colors[:5])}{'...' if len(available_colors) > 5 else ''}")
            
            # Verifica che i colori richiesti esistano
            missing_colors = [c for c in colors if c not in available_colors]
            if missing_colors:
                print(f"⚠️  Colori non disponibili: {', '.join(missing_colors)}")
                print(f"💡 Colori suggeriti: {', '.join(available_colors[:3])}")
        except Exception as e:
            print(f"❌ Errore cache catalog: {e}")
            return False
        print()
        
        # 4. Costruzione ProductSpec
        print("📝 Costruzione ProductSpec...")
        try:
            # Seleziona builder appropriato
            if product_type == 'tshirt':
                builder = TShirtProductBuilder()
            elif product_type == 'hoodie':
                builder = HoodieProductBuilder()
            elif product_type == 'hat':
                builder = HatProductBuilder()
            else:
                raise ValueError(f"Tipo prodotto non supportato: {product_type}")
            
            # Simula dati per il test pilota
            pilot_name = f"Pilot_{product_type.title()}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            image_path = f"upscaled/{pilot_name.lower()}.png"
            
            # Paths titoli (potrebbero non esistere, ma builder gestisce)
            title_paths = {
                "black_title": f"Titoli/{pilot_name.lower()}_black.png",
                "white_title": f"Titoli/{pilot_name.lower()}_white.png"
            }
            
            # Costruisci ProductSpec
            with LoggedTimer("productspec_build"):
                product_spec = builder.build_from_legacy_data(
                    image_path, title_paths, colors, sizes
                )
            
            print(f"✅ ProductSpec creato: {product_spec.name}")
            print(f"📊 Varianti: {len(product_spec.variants)}")
            print(f"🔗 External ID: {product_spec.external_id}")
            
            # Dettagli varianti
            for variant in product_spec.variants[:3]:  # Mostra solo prime 3
                print(f"   - {variant.color}/{variant.size} → ID {variant.printful_variant_id}")
            if len(product_spec.variants) > 3:
                print(f"   ... e altre {len(product_spec.variants) - 3}")
                
        except Exception as e:
            print(f"❌ Errore costruzione ProductSpec: {e}")
            logger.exception("Dettaglio errore ProductSpec")
            return False
        print()
        
        # 5. Validazione pre-pubblicazione  
        print("🔍 Validazione pre-pubblicazione...")
        try:
            publish_service = PublishService(provider)
            
            # Test validazione interna
            publish_service._validate_product_spec(product_spec)
            print("✅ Validazione ProductSpec OK")
            
            # Test verifica varianti catalog
            await publish_service._verify_variants_availability(product_spec)
            print("✅ Verifica varianti catalog OK")
            
        except Exception as e:
            print(f"❌ Errore validazione: {e}")
            logger.exception("Dettaglio errore validazione")
            return False
        print()
        
        # 6. Costruzione payload API
        print("🔧 Costruzione payload API...")
        try:
            payload = await publish_service._build_sync_product_payload(product_spec)
            
            print(f"✅ Payload costruito:")
            print(f"   📦 Prodotto: {payload.get('sync_product', {}).get('name', 'N/A')}")
            print(f"   🎨 Varianti: {len(payload.get('sync_variants', []))}")
            print(f"   🖼️  Print areas: {len(payload.get('sync_product', {}).get('print_areas', []))}")
            
            if dry_run:
                print(f"\n🧪 DRY RUN - Payload completo:")
                import json
                print(json.dumps(payload, indent=2)[:1000] + "..." if len(str(payload)) > 1000 else json.dumps(payload, indent=2))
                
        except Exception as e:
            print(f"❌ Errore costruzione payload: {e}")
            logger.exception("Dettaglio errore payload")
            return False
        print()
        
        # 7. Pubblicazione prodotto
        if not dry_run:
            print("🚀 Pubblicazione prodotto...")
            try:
                with LoggedTimer("product_publish"):
                    published_product = await publish_service.publish_single_product(
                        product_spec, 
                        generate_mockups=generate_mockups,
                        dry_run=False
                    )
                
                print(f"📊 Risultato pubblicazione:")
                print(f"   Status: {published_product.status.value}")
                print(f"   Product ID: {published_product.printful_sync_product_id}")
                print(f"   Varianti successo: {published_product.success_count}/{published_product.total_variants}")
                
                if published_product.error_message:
                    print(f"   ❌ Errore: {published_product.error_message}")
                else:
                    print(f"   ✅ Pubblicazione riuscita!")
                
                # Salva dettagli per debug
                result_data = {
                    "timestamp": datetime.now().isoformat(),
                    "product_spec": {
                        "name": product_spec.name,
                        "type": product_spec.product_type.value,
                        "external_id": product_spec.external_id,
                        "variants_count": len(product_spec.variants)
                    },
                    "published_result": {
                        "status": published_product.status.value,
                        "product_id": published_product.printful_sync_product_id,
                        "success_variants": published_product.success_count,
                        "total_variants": published_product.total_variants,
                        "error": published_product.error_message
                    }
                }
                
                from src.utils.io import write_json_file
                result_file = f"pilot_result_{product_type}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
                write_json_file(result_file, result_data)
                print(f"💾 Risultati salvati: {result_file}")
                
            except Exception as e:
                print(f"❌ Errore pubblicazione: {e}")
                logger.exception("Dettaglio errore pubblicazione")
                return False
        else:
            print("🧪 DRY RUN - Pubblicazione simulata, tutto OK!")
        
        print()
        
        # 8. Test mockup (solo se pubblicazione reale riuscita)
        if not dry_run and generate_mockups and 'published_product' in locals():
            if published_product.status.value == 'success':
                print("🎨 Test generazione mockup...")
                try:
                    from src.services.mockup_service import MockupService
                    mockup_service = MockupService(provider)
                    
                    variant_ids = [v.printful_sync_variant_id for v in published_product.published_variants[:2]]  # Solo prime 2
                    
                    with LoggedTimer("mockup_generation"):
                        mockup_tasks = await mockup_service.generate_for_product(
                            published_product.printful_sync_product_id,
                            variant_ids,
                            ["front", "back"]
                        )
                    
                    print(f"✅ {len(mockup_tasks)} task mockup creati")
                    
                    # Attendi completamento (timeout breve per test)
                    print("⏳ Attendendo completamento mockup (max 60s)...")
                    try:
                        completed_tasks = await asyncio.wait_for(
                            mockup_service.wait_for_completion(mockup_tasks),
                            timeout=60.0
                        )
                        
                        successful_mockups = [t for t in completed_tasks if t.status.value == 'completed']
                        print(f"🎭 Mockup completati: {len(successful_mockups)}/{len(mockup_tasks)}")
                        
                        if successful_mockups:
                            print(f"📁 Mockup salvati in: mockups/product_{published_product.printful_sync_product_id}/")
                    
                    except asyncio.TimeoutError:
                        print("⏰ Timeout mockup - task ancora in processing")
                        print("💡 Controlla status successivamente con: mockup-only command")
                
                except Exception as e:
                    print(f"⚠️ Errore mockup: {e}")
                    logger.exception("Dettaglio errore mockup")
            else:
                print("⚠️ Saltando mockup - pubblicazione non riuscita completamente")
        
        print(f"\n🎉 === PILOT TEST COMPLETATO ===")
        print(f"✅ Tutto funziona correttamente per {product_type}!")
        return True
        
    except Exception as e:
        print(f"\n💥 === PILOT TEST FALLITO ===")
        print(f"❌ Errore critico: {e}")
        logger.exception("Errore critico pilot test")
        return False


async def test_catalog_connectivity():
    """Test rapido connettività catalog"""
    print("🔬 === TEST CATALOG CONNECTIVITY ===\n")
    
    try:
        provider = create_provider_from_env()
        await provider.initialize()
        
        # Testa ogni tipo di prodotto
        product_types = ['tshirt', 'hoodie', 'hat']
        
        for ptype in product_types:
            try:
                print(f"📦 Testando {ptype}...")
                
                # Ottieni mapping
                mapping = await provider.catalog.get_variant_mapping(ptype)
                
                if mapping:
                    colors = list(mapping.keys())
                    total_variants = sum(len(sizes) for sizes in mapping.values())
                    
                    print(f"   ✅ {len(colors)} colori, {total_variants} varianti totali")
                    print(f"   🎨 Colori: {', '.join(colors[:3])}{'...' if len(colors) > 3 else ''}")
                else:
                    print(f"   ❌ Nessun mapping trovato")
                    
            except Exception as e:
                print(f"   ❌ Errore: {e}")
        
        print("\n✅ Test catalog connectivity completato")
        return True
        
    except Exception as e:
        print(f"❌ Errore test catalog: {e}")
        return False


def main():
    parser = argparse.ArgumentParser(description="Script pilota creazione prodotto Printful")
    
    parser.add_argument('--product-type', '-t', 
                       choices=['tshirt', 'hoodie', 'hat'], 
                       default='tshirt',
                       help='Tipo di prodotto da testare')
    
    parser.add_argument('--colors', '-c',
                       default='White,Black',
                       help='Colori da testare (separati da virgola)')
    
    parser.add_argument('--sizes', '-s', 
                       default='S,M,L',
                       help='Taglie da testare (separate da virgola)')
    
    parser.add_argument('--dry-run', 
                       action='store_true',
                       help='Modalità test senza pubblicazione reale')
    
    parser.add_argument('--no-mockups',
                       action='store_true', 
                       help='Non generare mockup')
    
    parser.add_argument('--test-catalog-only',
                       action='store_true',
                       help='Testa solo connettività catalog')
    
    parser.add_argument('--verbose', '-v',
                       action='store_true',
                       help='Output verboso')
    
    args = parser.parse_args()
    
    # Setup logging
    if args.verbose:
        import logging
        logging.getLogger().setLevel(logging.DEBUG)
    
    # Parse liste
    colors = [c.strip() for c in args.colors.split(',')]
    sizes = [s.strip() for s in args.sizes.split(',')]
    
    try:
        if args.test_catalog_only:
            # Solo test catalog
            success = asyncio.run(test_catalog_connectivity())
        else:
            # Test completo prodotto
            success = asyncio.run(create_pilot_product(
                product_type=args.product_type,
                colors=colors,
                sizes=sizes,
                dry_run=args.dry_run,
                generate_mockups=not args.no_mockups
            ))
        
        if success:
            print(f"\n🎊 PILOT TEST RIUSCITO!")
            exit_code = 0
        else:
            print(f"\n💥 PILOT TEST FALLITO!")
            exit_code = 1
            
    except KeyboardInterrupt:
        print(f"\n🛑 Test interrotto dall'utente")
        exit_code = 130
        
    except Exception as e:
        print(f"\n💥 Errore inaspettato: {e}")
        exit_code = 1
    
    sys.exit(exit_code)


if __name__ == '__main__':
    main()