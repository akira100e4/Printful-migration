# Migrazione da Printify a Printful - Guida Tecnica

## Overview

Questa migrazione mantiene l'architettura esistente basata su classi di prodotto (TShirt, Hoodie, Hat) adattandola alle API di Printful. Il sistema utilizza un approccio Domain-Driven con separazione netta tra logica di business e provider specifico.

## Architettura

```
printful_app/
├── src/domain/          # Logica di business indipendente dal provider
├── src/providers/       # Implementazione specifica Printful
├── src/services/        # Orchestrazione flussi complessi
├── src/utils/          # Utilities condivise
└── data/               # Cache, configurazioni, manifesti
```

## Setup Iniziale

### 1. Configurazione ambiente

```bash
# Copia e modifica il file di ambiente
cp .env.sample .env

# Configura il token Printful
PRINTFUL_TOKEN=your_api_token_here

# Se token account-level (multi-store), specifica store ID
PRINTFUL_STORE_ID=123456
```

### 2. Verifica Store Printful

Il tuo store deve essere configurato come **Manual orders / API** per permettere la creazione di prodotti via API.

### 3. Installazione dipendenze

```bash
pip install -r requirements.txt
```

## API Printful - Versioning

### v1 (Products/Store)
- **Endpoint**: `/store/products`
- **Uso**: Creazione e gestione prodotti/varianti
- **Rate limit**: Standard con header tradizionali

### v2 BETA (Catalog, Mockup, Webhooks, Files)
- **Rate limit avanzato**: Header `X-RateLimit-*` e `Retry-After`
- **Catalog**: Risoluzione modelli/varianti
- **Mockup**: Generazione asincrona con task
- **Webhooks**: Eventi real-time

## Flusso di Pubblicazione

### 1. Preparazione Catalog Cache

```bash
python scripts/refresh_catalog.py
```

Popola `data/variants/*.json` con mapping `{colore: {taglia: variant_id}}`.

### 2. Test Pilota

```bash
python scripts/pilot_create_product.py --product tshirt --dry-run
```

Testa la creazione di un singolo prodotto senza effettuare chiamate reali.

### 3. Pubblicazione Manifest

```bash
python src/main.py publish --manifest data/manifests/drop_0001.json
```

Pubblica tutti i prodotti definiti nel manifest.

### 4. Solo Mockup

```bash
python src/main.py mockup-only --product-ids "12345,67890"
```

Genera mockup per prodotti già pubblicati.

## Strutture Dati Chiave

### ProductSpec (Domain Model)

```python
@dataclass
class ProductSpec:
    name: str
    product_type: str  # 'tshirt', 'hoodie', 'hat'
    main_image_url: str
    title_image_urls: Dict[str, str]  # {'black': url, 'white': url}
    logo_urls: Dict[str, str]
    description: str
    variants: List[VariantSpec]
    retail_price_cents: int
```

### Variant Mapping (data/variants/tshirt.json)

```json
{
  "White": {
    "S": 4011,
    "M": 4012,
    "L": 4013,
    "XL": 4014
  },
  "Black": {
    "S": 4017,
    "M": 4018,
    "L": 4019,
    "XL": 4020
  }
}
```

### Placement Maps (data/placement_maps/tshirt.json)

```json
{
  "positions": ["front", "back"],
  "front": {
    "main_image": {"x": 0.5, "y": 0.4, "scale": 0.35},
    "title": {"x": 0.5, "y": 0.65, "scale": 0.25},
    "logo": {"x": 0.1, "y": 0.9, "scale": 0.15}
  },
  "back": {
    "main_image": {"x": 0.5, "y": 0.5, "scale": 0.6},
    "elements": ["logo", "n1_number"]
  }
}
```

## Idempotenza

Il sistema utilizza `external_id` deterministici per evitare duplicati:

- **Prodotto**: `onlyone:{slug}`
- **Variante**: `onlyone:{slug}:{variant_id}`

```python
# Esempio generazione ID
external_id = f"onlyone:{slugify(product_name)}"
variant_external_id = f"onlyone:{slug}:{variant_id}"
```

## Rate Limiting e Retry

### Strategia Backoff Exponenziale + Jitter

```python
delay = min(base_delay * (2 ** attempt) + jitter, max_delay)
```

### Header Rate Limit v2

```python
# Lettura header risposta v2
remaining = int(response.headers.get('X-RateLimit-Remaining', 100))
retry_after = int(response.headers.get('Retry-After', 60))
```

## Mockup Generation

### Flusso Asincrono v2

1. **Create Task**: `POST /v2/mockup-generator/create-task/{catalog_product_id}`
2. **Poll Status**: `GET /v2/mockup-generator/task?task_key=...`
3. **Download**: Salvataggio locale da URL temporanei

### Configurazione Task

```python
mockup_request = {
    "variant_ids": [4011, 4012, 4013],
    "format": "jpg",
    "files": [
        {
            "placement": "front", 
            "image_url": "https://...",
            "position": {"area_width": 12, "area_height": 16, "width": 10, "height": 12, "top": 2, "left": 1}
        }
    ]
}
```

## Webhooks (Opzionale)

### Eventi Supportati

- `order_created`
- `order_updated` 
- `order_failed`
- `shipment_created`
- `shipment_shipped`

### Verifica Firma

```python
signature = hmac.new(
    webhook_secret.encode('utf-8'),
    payload.encode('utf-8'),
    hashlib.sha256
).hexdigest()
```

## Troubleshooting

### Errori Comuni

**401 Unauthorized**
- Verifica `PRINTFUL_TOKEN` in `.env`
- Controlla scadenza token

**403 Forbidden**
- Store non configurato come "Manual orders / API"
- Token senza permessi sufficienti

**429 Too Many Requests**
- Sistema retry automatico attivo
- Verifica `MAX_RETRIES` in config

**404 Catalog Product Not Found**
- Esegui `refresh_catalog.py` per aggiornare cache
- Verifica mapping in `data/variants/*.json`

### Debug Mode

```bash
# Abilita logging verbose
export VERBOSE_LOGGING=true
export LOG_LEVEL=DEBUG

# Salva risposte raw per analisi
export SAVE_RAW_RESPONSES=true

# Dry run per vedere payload senza chiamate
export DRY_RUN=true
```

### Logs

```bash
# Monitoring real-time
tail -f logs/printful.log

# Filtra errori
grep "ERROR" logs/printful.log

# Analisi rate limiting
grep "429\|rate.limit" logs/printful.log
```

## File Importanti

### Configurazione
- `.env` - Variabili ambiente
- `data/variants/*.json` - Cache mapping varianti
- `data/manifests/drop_*.json` - Liste prodotti da pubblicare

### Cache
- `data/cache/catalog_variants.json` - Cache completa catalog con TTL
- `mockups/` - Immagini mockup scaricate

### Logs
- `logs/printful.log` - Log principale
- `logs/api_responses/` - Risposte raw API (se abilitato)

## Esempi Uso

### Creazione Singolo Prodotto

```python
from src.services.publish_service import PublishService

service = PublishService()
result = await service.publish_single_product(
    product_spec=my_product_spec,
    generate_mockups=True
)
```

### Batch Publishing

```python
results = await service.publish_from_manifest(
    manifest_path="data/manifests/drop_0001.json",
    dry_run=False
)
```

### Solo Mockup

```python
from src.services.mockup_service import MockupService

mockup_service = MockupService()
await mockup_service.generate_for_products([12345, 67890])
```

## Migrazione da Printify

### Mapping Concetti

| Printify | Printful | Note |
|----------|----------|------|
| Blueprint ID | Catalog Product ID | Modello base (t-shirt, hoodie) |
| Provider ID | - | Non necessario, gestito automaticamente |
| Variant ID | Variant ID | Stesso concetto, diversi valori numerici |
| Print Areas | Files Array | Struttura diversa per positioning |

### Script Migrazione

```bash
# Converti dati esistenti Printify
python scripts/migrate_manifest.py \
  --input printify_results.csv \
  --output data/manifests/migrated_products.json
```

Il sistema è progettato per mantenere la stessa pipeline di elaborazione immagini esistente, adattando solo la parte di pubblicazione al nuovo provider.