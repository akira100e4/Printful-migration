# src/main.py
import asyncio
import click
import os
import sys
from datetime import datetime
from typing import List, Optional

# Aggiungi il path del progetto per import
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.utils.logging import setup_logging_from_env, get_business_logger, LoggedTimer
from src.utils.io import read_manifest_file, write_json_file
from src.providers.printful import create_provider_from_env
from src.services.publish_service import PublishService
from src.services.mockup_service import MockupService
from src.domain.product_types.tshirt import TShirtProductBuilder
from src.domain.product_types.hoodie import HoodieProductBuilder
from src.domain.product_types.hat import HatProductBuilder
from src.domain.models import PublishRequest, ProductType


# Setup logging globale
logger = setup_logging_from_env()
business_logger = get_business_logger()


@click.group()
@click.option('--verbose', '-v', is_flag=True, help='Output verboso')
@click.option('--dry-run', is_flag=True, help='Simula operazioni senza chiamate API reali')
@click.pass_context
def cli(ctx, verbose, dry_run):
    """
    🚀 OnlyOne Printful CLI
    
    Gestisce pubblicazione prodotti e generazione mockup su Printful.
    """
    # Setup context
    ctx.ensure_object(dict)
    ctx.obj['verbose'] = verbose
    ctx.obj['dry_run'] = dry_run
    
    if verbose:
        logger.setLevel('DEBUG')
        click.echo("🔧 Modalità verbose attivata")
    
    if dry_run:
        click.echo("🧪 Modalità DRY RUN - Nessuna chiamata API reale")


@cli.command()
@click.option('--manifest', '-m', required=True, help='Percorso file manifest JSON')
@click.option('--batch-size', '-b', default=5, help='Dimensione batch per pubblicazione')
@click.option('--no-mockups', is_flag=True, help='Non generare mockup')
@click.pass_context
async def publish(ctx, manifest, batch_size, no_mockups):
    """
    📦 Pubblica prodotti da manifest JSON
    
    Esempio:
    python src/main.py publish -m data/manifests/drop_0001.json
    """
    dry_run = ctx.obj.get('dry_run', False)
    
    try:
        click.echo(f"📋 Caricamento manifest: {manifest}")
        
        # Leggi e valida manifest
        manifest_data = read_manifest_file(manifest)
        products_data = manifest_data['products']
        
        click.echo(f"✅ Manifest validato: {len(products_data)} prodotti")
        
        # Inizializza provider Printful
        with LoggedTimer("provider_initialization"):
            provider = create_provider_from_env()
            await provider.initialize()
        
        # Costruisci ProductSpec da manifest
        product_specs = []
        
        with LoggedTimer("product_spec_building"):
            for product_data in products_data:
                try:
                    # Determina tipo prodotto
                    product_type = product_data.get('type', 'tshirt')
                    
                    # Crea builder appropriato
                    if product_type == 'tshirt':
                        builder = TShirtProductBuilder()
                    elif product_type == 'hoodie':
                        builder = HoodieProductBuilder()
                    elif product_type == 'hat':
                        builder = HatProductBuilder()
                    else:
                        raise ValueError(f"Tipo prodotto non supportato: {product_type}")
                    
                    # Costruisci ProductSpec
                    product_spec = builder.build_from_manifest_item(product_data)
                    product_specs.append(product_spec)
                    
                    click.echo(f"  ✓ {product_spec.name} ({product_spec.product_type.value})")
                    
                except Exception as e:
                    click.echo(f"  ❌ Errore {product_data.get('name', 'unnamed')}: {e}")
        
        if not product_specs:
            click.echo("💥 Nessun prodotto valido da pubblicare")
            return
        
        # Crea richiesta di pubblicazione
        publish_request = PublishRequest(
            products=product_specs,
            generate_mockups=not no_mockups,
            dry_run=dry_run,
            batch_size=batch_size
        )
        
        click.echo(f"\n🚀 Avvio pubblicazione:")
        click.echo(f"   Prodotti: {publish_request.total_products}")
        click.echo(f"   Varianti: {publish_request.total_variants}")
        click.echo(f"   Batch size: {batch_size}")
        click.echo(f"   Mockup: {'Sì' if not no_mockups else 'No'}")
        click.echo(f"   Dry run: {'Sì' if dry_run else 'No'}")
        
        # Esegui pubblicazione
        publish_service = PublishService(provider)
        
        with LoggedTimer("full_publish_process"):
            result = await publish_service.publish_from_request(publish_request)
        
        # Salva risultati
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        results_file = f"results_publish_{timestamp}.json"
        
        results_data = {
            "timestamp": datetime.now().isoformat(),
            "manifest_file": manifest,
            "dry_run": dry_run,
            "summary": result.summary,
            "products": [
                {
                    "name": p.product_spec.name,
                    "product_id": p.printful_sync_product_id,
                    "status": p.status.value,
                    "variants_success": p.success_count,
                    "variants_total": p.total_variants,
                    "error": p.error_message
                }
                for p in result.published_products
            ],
            "mockup_tasks": len(result.mockup_tasks)
        }
        
        write_json_file(results_file, results_data)
        
        # Mostra risultati finali
        summary = result.summary
        click.echo(f"\n✅ Pubblicazione completata!")
        click.echo(f"   Successi: {summary['success_products']}/{summary['total_products']} prodotti")
        click.echo(f"   Varianti: {summary['success_variants']}/{summary['total_variants']}")
        click.echo(f"   Fallimenti: {summary['failed_products']} prodotti")
        click.echo(f"   Parziali: {summary['partial_products']} prodotti")
        click.echo(f"   Mockup: {summary['mockup_tasks']} task")
        click.echo(f"   Risultati: {results_file}")
        
        # Log business metrics
        duration = (result.completed_at - result.started_at).total_seconds()
        business_logger.log_batch_summary(
            "product_publish", 
            summary['total_products'], 
            summary['success_products'], 
            duration
        )
        
    except Exception as e:
        click.echo(f"💥 Errore pubblicazione: {e}")
        logger.exception("Errore in comando publish")
        sys.exit(1)


@cli.command()
@click.option('--product-ids', '-p', required=True, help='Product ID separati da virgola')
@click.option('--positions', default='front,back', help='Posizioni mockup (front,back,left,right)')
@click.pass_context
async def mockup_only(ctx, product_ids, positions):
    """
    🎨 Genera solo mockup per prodotti esistenti
    
    Esempio:
    python src/main.py mockup-only -p "12345,67890" --positions front,back
    """
    dry_run = ctx.obj.get('dry_run', False)
    
    if dry_run:
        click.echo("🧪 DRY RUN: Simulazione generazione mockup")
        return
    
    try:
        # Parse input
        product_id_list = [int(pid.strip()) for pid in product_ids.split(',')]
        position_list = [pos.strip() for pos in positions.split(',')]
        
        click.echo(f"🎨 Generazione mockup:")
        click.echo(f"   Prodotti: {product_id_list}")
        click.echo(f"   Posizioni: {position_list}")
        
        # Inizializza provider
        provider = create_provider_from_env()
        await provider.initialize()
        
        # Servizio mockup
        mockup_service = MockupService(provider)
        
        # Genera mockup per ogni prodotto
        all_tasks = []
        
        for product_id in product_id_list:
            try:
                click.echo(f"📦 Processando prodotto {product_id}...")
                
                # Ottieni info prodotto per variant IDs
                product_info = await provider.products.get_sync_product(product_id)
                variant_ids = [v['id'] for v in product_info.get('sync_variants', [])]
                
                if not variant_ids:
                    click.echo(f"  ⚠️ Nessuna variante trovata per {product_id}")
                    continue
                
                # Genera mockup
                tasks = await mockup_service.generate_for_product(
                    product_id, variant_ids, position_list
                )
                
                all_tasks.extend(tasks)
                click.echo(f"  ✅ {len(tasks)} task creati")
                
            except Exception as e:
                click.echo(f"  ❌ Errore prodotto {product_id}: {e}")
        
        if not all_tasks:
            click.echo("💭 Nessun task mockup creato")
            return
        
        click.echo(f"\n⏳ Attendendo completamento {len(all_tasks)} task...")
        
        # Attendi completamento
        with LoggedTimer("mockup_generation"):
            completed_tasks = await mockup_service.wait_for_completion(all_tasks)
        
        # Conta risultati
        successful = len([t for t in completed_tasks if t.status.value == 'completed'])
        failed = len([t for t in completed_tasks if t.status.value == 'failed'])
        
        click.echo(f"\n✅ Generazione mockup completata!")
        click.echo(f"   Successi: {successful}")
        click.echo(f"   Fallimenti: {failed}")
        click.echo(f"   Directory: mockups/")
        
    except Exception as e:
        click.echo(f"💥 Errore generazione mockup: {e}")
        logger.exception("Errore in comando mockup-only")
        sys.exit(1)


@cli.command()
@click.option('--product-type', '-t', type=click.Choice(['tshirt', 'hoodie', 'hat']), 
              default='tshirt', help='Tipo di prodotto')
@click.option('--colors', '-c', default='White,Black', help='Colori separati da virgola')
@click.option('--sizes', '-s', default='S,M,L,XL', help='Taglie separate da virgola')
@click.pass_context
async def pilot(ctx, product_type, colors, sizes):
    """
    🧪 Test pilota con un prodotto di esempio
    
    Esempio:
    python src/main.py pilot -t tshirt -c "White,Black" -s "S,M,L"
    """
    dry_run = ctx.obj.get('dry_run', False)
    
    try:
        click.echo(f"🧪 Test pilota:")
        click.echo(f"   Tipo: {product_type}")
        click.echo(f"   Colori: {colors}")
        click.echo(f"   Taglie: {sizes}")
        click.echo(f"   Dry run: {'Sì' if dry_run else 'No'}")
        
        # Parse parametri
        color_list = [c.strip() for c in colors.split(',')]
        size_list = [s.strip() for s in sizes.split(',')]
        
        # Inizializza provider
        provider = create_provider_from_env()
        await provider.initialize()
        
        # Crea builder appropriato
        if product_type == 'tshirt':
            builder = TShirtProductBuilder()
        elif product_type == 'hoodie':
            builder = HoodieProductBuilder()
        elif product_type == 'hat':
            builder = HatProductBuilder()
        
        # Simula dati legacy per compatibilità
        image_path = "upscaled/pilot_test.png"
        title_paths = {
            "black_title": "Titoli/pilot_test_black.png",
            "white_title": "Titoli/pilot_test_white.png"
        }
        
        # Costruisci ProductSpec
        try:
            product_spec = builder.build_from_legacy_data(
                image_path, title_paths, color_list, size_list
            )
            
            click.echo(f"✅ ProductSpec creato: {product_spec.name}")
            click.echo(f"   Varianti: {len(product_spec.variants)}")
            
        except Exception as e:
            click.echo(f"❌ Errore creazione ProductSpec: {e}")
            return
        
        # Pubblica singolo prodotto
        publish_service = PublishService(provider)
        
        with LoggedTimer("pilot_publish"):
            published_product = await publish_service.publish_single_product(
                product_spec, 
                generate_mockups=True,
                dry_run=dry_run
            )
        
        # Mostra risultati
        click.echo(f"\n✅ Test pilota completato!")
        click.echo(f"   Status: {published_product.status.value}")
        click.echo(f"   Product ID: {published_product.printful_sync_product_id}")
        click.echo(f"   Varianti successo: {published_product.success_count}/{published_product.total_variants}")
        
        if published_product.error_message:
            click.echo(f"   Errore: {published_product.error_message}")
        
    except Exception as e:
        click.echo(f"💥 Errore test pilota: {e}")
        logger.exception("Errore in comando pilot")
        sys.exit(1)


@cli.command()
@click.option('--product-type', '-t', type=click.Choice(['all', 'tshirt', 'hoodie', 'hat']), 
              default='all', help='Tipo prodotto da refreshare')
@click.option('--force', is_flag=True, help='Forza refresh anche se cache valida')
@click.pass_context
async def refresh_catalog(ctx, product_type, force):
    """
    🔄 Aggiorna cache catalog Printful
    
    Esempio:
    python src/main.py refresh-catalog -t all --force
    """
    try:
        click.echo("🔄 Refresh catalog Printful...")
        
        # Inizializza provider
        provider = create_provider_from_env()
        await provider.initialize()
        
        # Lista tipi da processare
        if product_type == 'all':
            types_to_refresh = ['tshirt', 'hoodie', 'hat']
        else:
            types_to_refresh = [product_type]
        
        click.echo(f"   Tipi da refreshare: {types_to_refresh}")
        
        # Refresh per ogni tipo
        for ptype in types_to_refresh:
            try:
                click.echo(f"\n📦 Refreshing {ptype}...")
                
                # Ottieni catalog product ID
                catalog_id = provider.get_catalog_product_id(ptype)
                
                # Forza refresh
                catalog_product = await provider.catalog.get_catalog_product(
                    catalog_id, force_refresh=force
                )
                
                click.echo(f"   ✅ {catalog_product.brand} {catalog_product.model}")
                click.echo(f"   📊 {len(catalog_product.variants)} varianti disponibili")
                
                # Salva mapping per debugging
                mapping = {}
                for variant in catalog_product.variants:
                    if variant.color not in mapping:
                        mapping[variant.color] = {}
                    mapping[variant.color][variant.size] = variant.id
                
                mapping_file = f"data/variants/{ptype}_refreshed.json"
                write_json_file(mapping_file, mapping)
                click.echo(f"   💾 Mapping salvato: {mapping_file}")
                
            except Exception as e:
                click.echo(f"   ❌ Errore refresh {ptype}: {e}")
        
        click.echo(f"\n✅ Refresh catalog completato!")
        
    except Exception as e:
        click.echo(f"💥 Errore refresh catalog: {e}")
        logger.exception("Errore in comando refresh-catalog")
        sys.exit(1)


@cli.command()
@click.pass_context
async def status(ctx):
    """
    📊 Mostra status sistema e statistiche
    """
    try:
        click.echo("📊 Status sistema OnlyOne Printful\n")
        
        # Verifica configurazione
        click.echo("🔧 Configurazione:")
        token_set = "✅" if os.getenv("PRINTFUL_TOKEN") else "❌"
        store_id = os.getenv("PRINTFUL_STORE_ID", "Non impostato")
        click.echo(f"   Token Printful: {token_set}")
        click.echo(f"   Store ID: {store_id}")
        
        # Test connessione API con proper cleanup
        click.echo("\n🌐 Test connessione API:")
        try:
            # Usa context manager per automatic cleanup
            async with create_provider_from_env() as provider:
                click.echo("   ✅ Connessione OK")
                
                # Test variant resolver
                stats = provider.variant_resolver.get_stats()
                click.echo(f"\n📁 Variant Mappings:")
                click.echo(f"   📦 Tipi prodotto: {stats['product_types']}")
                click.echo(f"   🎯 Varianti totali: {stats['total_variants']}")
                
                for product_type, info in stats['by_product'].items():
                    click.echo(f"   - {product_type}: {info['colors']} colori, {info['variants']} varianti")
                
        except Exception as e:
            click.echo(f"   ❌ Errore connessione: {e}")
            return
        
        # Resto delle statistiche come prima...
        click.echo("\n💾 Cache catalog:")
        cache_file = "data/cache/catalog_variants.json"
        if os.path.exists(cache_file):
            cache_size_mb = os.path.getsize(cache_file) / (1024 * 1024)
            mtime = datetime.fromtimestamp(os.path.getmtime(cache_file))
            click.echo(f"   📄 File: {cache_size_mb:.2f} MB")
            click.echo(f"   📅 Aggiornato: {mtime.strftime('%Y-%m-%d %H:%M:%S')}")
        else:
            click.echo("   ❌ Cache non trovata")
        
        click.echo("\n✅ Status check completato")
        
    except Exception as e:
        click.echo(f"💥 Errore status check: {e}")
        logger.exception("Errore in comando status")


# Funzione main asincrona
def main():
    """Entry point principale"""
    # Wrapper per gestire async commands
    def async_command(f):
        def wrapper(*args, **kwargs):
            return asyncio.run(f(*args, **kwargs))
        return wrapper
    
    # Applica wrapper async ai comandi
    publish.callback = async_command(publish.callback)
    mockup_only.callback = async_command(mockup_only.callback)
    pilot.callback = async_command(pilot.callback)
    refresh_catalog.callback = async_command(refresh_catalog.callback)
    status.callback = async_command(status.callback)
    
    # Avvia CLI
    cli()


if __name__ == '__main__':
    main()