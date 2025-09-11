# src/utils/logging.py
import logging
import os
import sys
from datetime import datetime
from typing import Optional, Dict, Any
from pathlib import Path
import json


def setup_logging(log_level: str = "INFO",
                 log_file: str = None,
                 log_dir: str = "logs",
                 enable_console: bool = True,
                 enable_structured: bool = False,
                 max_file_size_mb: int = 10,
                 backup_count: int = 5) -> logging.Logger:
    """
    Configura sistema di logging per l'applicazione.
    
    Args:
        log_level: Livello di logging (DEBUG, INFO, WARNING, ERROR)
        log_file: Nome file log (default: printful.log)
        log_dir: Directory per file log
        enable_console: Se abilitare output console
        enable_structured: Se usare formato JSON strutturato
        max_file_size_mb: Dimensione massima file log
        backup_count: Numero file backup da mantenere
        
    Returns:
        Logger configurato
    """
    
    # Converte stringa in livello logging
    numeric_level = getattr(logging, log_level.upper(), logging.INFO)
    
    # Crea directory log se non esiste
    if log_dir:
        Path(log_dir).mkdir(parents=True, exist_ok=True)
    
    # Nome file di default
    if log_file is None:
        log_file = "printful.log"
    
    # Percorso completo file log
    if log_dir:
        log_path = os.path.join(log_dir, log_file)
    else:
        log_path = log_file
    
    # Rimuovi handler esistenti per evitare duplicati
    root_logger = logging.getLogger()
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)
    
    # Configura logger root
    root_logger.setLevel(numeric_level)
    
    # Formato log
    if enable_structured:
        formatter = StructuredFormatter()
    else:
        # Formato human-readable
        log_format = '%(asctime)s | %(levelname)-8s | %(name)s | %(message)s'
        formatter = logging.Formatter(log_format, datefmt='%Y-%m-%d %H:%M:%S')
    
    # Handler per file con rotazione
    if log_path:
        from logging.handlers import RotatingFileHandler
        
        file_handler = RotatingFileHandler(
            log_path,
            maxBytes=max_file_size_mb * 1024 * 1024,
            backupCount=backup_count,
            encoding='utf-8'
        )
        file_handler.setLevel(numeric_level)
        file_handler.setFormatter(formatter)
        root_logger.addHandler(file_handler)
    
    # Handler per console
    if enable_console:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(numeric_level)
        
        # Formato console più pulito
        if enable_structured:
            console_handler.setFormatter(formatter)
        else:
            console_format = '%(levelname)-8s | %(message)s'
            console_formatter = logging.Formatter(console_format)
            console_handler.setFormatter(console_formatter)
        
        root_logger.addHandler(console_handler)
    
    # Configura livelli per librerie esterne
    logging.getLogger("aiohttp").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    
    logger = logging.getLogger("printful")
    logger.info(f"🔧 Logging configurato - Livello: {log_level}, File: {log_path}")
    
    return logger


class StructuredFormatter(logging.Formatter):
    """
    Formatter per log strutturati in formato JSON.
    Utile per aggregazione log e analisi automatica.
    """
    
    def format(self, record: logging.LogRecord) -> str:
        """Converte LogRecord in JSON strutturato"""
        
        # Dati base del record
        log_data = {
            "timestamp": datetime.fromtimestamp(record.created).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno
        }
        
        # Aggiungi exception info se presente
        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)
        
        # Aggiungi extra fields se presenti
        for key, value in record.__dict__.items():
            if key not in ["name", "msg", "args", "levelname", "levelno", "pathname", 
                          "filename", "module", "exc_info", "exc_text", "stack_info",
                          "lineno", "funcName", "created", "msecs", "relativeCreated",
                          "thread", "threadName", "processName", "process", "getMessage"]:
                log_data[key] = value
        
        return json.dumps(log_data, ensure_ascii=False, default=str)


class PerformanceLogger:
    """
    Logger specializzato per metriche di performance.
    Traccia timing e throughput delle operazioni.
    """
    
    def __init__(self, logger: logging.Logger = None):
        self.logger = logger or logging.getLogger("printful.performance")
        self._timers: Dict[str, float] = {}
    
    def start_timer(self, operation: str):
        """Avvia timer per un'operazione"""
        self._timers[operation] = datetime.now().timestamp()
        self.logger.debug(f"⏱️ Timer avviato: {operation}")
    
    def end_timer(self, operation: str, extra_data: Dict[str, Any] = None):
        """Termina timer e logga durata"""
        if operation not in self._timers:
            self.logger.warning(f"⚠️ Timer non trovato: {operation}")
            return
        
        duration = datetime.now().timestamp() - self._timers[operation]
        del self._timers[operation]
        
        log_data = {
            "operation": operation,
            "duration_seconds": round(duration, 3)
        }
        
        if extra_data:
            log_data.update(extra_data)
        
        self.logger.info(f"⏱️ {operation} completato in {duration:.3f}s", extra=log_data)
    
    def log_throughput(self, operation: str, count: int, duration: float):
        """Logga metriche di throughput"""
        rate = count / duration if duration > 0 else 0
        
        log_data = {
            "operation": operation,
            "count": count,
            "duration_seconds": round(duration, 3),
            "rate_per_second": round(rate, 2)
        }
        
        self.logger.info(f"📈 {operation}: {count} items in {duration:.3f}s ({rate:.2f}/s)", 
                        extra=log_data)


class ApiLogger:
    """
    Logger specializzato per chiamate API.
    Traccia richieste, risposte, errori e rate limiting.
    """
    
    def __init__(self, logger: logging.Logger = None):
        self.logger = logger or logging.getLogger("printful.api")
    
    def log_request(self, method: str, url: str, payload_size: int = 0):
        """Logga richiesta API"""
        log_data = {
            "api_method": method,
            "api_url": url,
            "payload_size_bytes": payload_size,
            "request_type": "outgoing"
        }
        
        self.logger.debug(f"🌐 API {method} {url}", extra=log_data)
    
    def log_response(self, method: str, url: str, status_code: int, 
                    response_size: int = 0, duration: float = 0):
        """Logga risposta API"""
        log_data = {
            "api_method": method,
            "api_url": url,
            "status_code": status_code,
            "response_size_bytes": response_size,
            "duration_seconds": round(duration, 3),
            "response_type": "incoming"
        }
        
        if status_code >= 400:
            self.logger.warning(f"⚠️ API {method} {url} -> {status_code}", extra=log_data)
        else:
            self.logger.debug(f"✅ API {method} {url} -> {status_code}", extra=log_data)
    
    def log_rate_limit(self, remaining: int, reset_time: str, retry_after: int = None):
        """Logga informazioni rate limiting"""
        log_data = {
            "rate_limit_remaining": remaining,
            "rate_limit_reset": reset_time,
            "rate_limit_type": "info"
        }
        
        if retry_after:
            log_data["retry_after_seconds"] = retry_after
            self.logger.warning(f"🚨 Rate limited - retry in {retry_after}s", extra=log_data)
        else:
            self.logger.debug(f"📊 Rate limit: {remaining} remaining", extra=log_data)


class BusinessLogger:
    """
    Logger specializzato per eventi di business logic.
    Traccia pubblicazioni, mockup, e metriche di successo.
    """
    
    def __init__(self, logger: logging.Logger = None):
        self.logger = logger or logging.getLogger("printful.business")
    
    def log_product_published(self, product_name: str, product_id: int, 
                             variant_count: int, success_count: int):
        """Logga pubblicazione prodotto"""
        log_data = {
            "event": "product_published",
            "product_name": product_name,
            "product_id": product_id,
            "variant_count": variant_count,
            "success_count": success_count,
            "success_rate": success_count / variant_count if variant_count > 0 else 0
        }
        
        if success_count == variant_count:
            self.logger.info(f"✅ Prodotto pubblicato: {product_name} ({variant_count} varianti)", 
                           extra=log_data)
        else:
            self.logger.warning(f"⚠️ Prodotto parziale: {product_name} ({success_count}/{variant_count})", 
                              extra=log_data)
    
    def log_mockup_generated(self, product_id: int, variant_count: int, 
                           mockup_count: int, duration: float):
        """Logga generazione mockup"""
        log_data = {
            "event": "mockup_generated",
            "product_id": product_id,
            "variant_count": variant_count,
            "mockup_count": mockup_count,
            "duration_seconds": round(duration, 3)
        }
        
        self.logger.info(f"🎨 Mockup generati: {mockup_count} per prodotto {product_id}", 
                        extra=log_data)
    
    def log_batch_summary(self, batch_type: str, total_items: int, 
                         success_items: int, duration: float):
        """Logga sommario batch processing"""
        success_rate = success_items / total_items if total_items > 0 else 0
        
        log_data = {
            "event": "batch_completed",
            "batch_type": batch_type,
            "total_items": total_items,
            "success_items": success_items,
            "failed_items": total_items - success_items,
            "success_rate": round(success_rate, 3),
            "duration_seconds": round(duration, 3)
        }
        
        self.logger.info(f"📦 Batch {batch_type}: {success_items}/{total_items} successi "
                        f"({success_rate:.1%}) in {duration:.1f}s", extra=log_data)


def setup_development_logging():
    """
    Configurazione logging ottimizzata per sviluppo.
    Output console dettagliato, file debug opzionale.
    """
    return setup_logging(
        log_level="DEBUG",
        log_file="printful_dev.log",
        enable_console=True,
        enable_structured=False
    )


def setup_production_logging():
    """
    Configurazione logging ottimizzata per produzione.
    File strutturato, console minimale.
    """
    return setup_logging(
        log_level="INFO", 
        log_file="printful_prod.log",
        enable_console=True,
        enable_structured=True,
        max_file_size_mb=50,
        backup_count=10
    )


def setup_logging_from_env():
    """
    Configurazione logging da variabili d'ambiente.
    """
    log_level = os.getenv("LOG_LEVEL", "INFO")
    log_file = os.getenv("LOG_FILE", "printful.log")
    log_dir = os.getenv("LOG_DIR", "logs")
    verbose = os.getenv("VERBOSE_LOGGING", "false").lower() == "true"
    structured = os.getenv("STRUCTURED_LOGGING", "false").lower() == "true"
    
    if verbose:
        log_level = "DEBUG"
    
    return setup_logging(
        log_level=log_level,
        log_file=log_file,
        log_dir=log_dir,
        enable_console=True,
        enable_structured=structured
    )


# Istanze globali per uso semplificato
_performance_logger = None
_api_logger = None
_business_logger = None


def get_performance_logger() -> PerformanceLogger:
    """Ottiene istanza singleton PerformanceLogger"""
    global _performance_logger
    if _performance_logger is None:
        _performance_logger = PerformanceLogger()
    return _performance_logger


def get_api_logger() -> ApiLogger:
    """Ottiene istanza singleton ApiLogger"""
    global _api_logger
    if _api_logger is None:
        _api_logger = ApiLogger()
    return _api_logger


def get_business_logger() -> BusinessLogger:
    """Ottiene istanza singleton BusinessLogger"""
    global _business_logger
    if _business_logger is None:
        _business_logger = BusinessLogger()
    return _business_logger


# Context manager per timing automatico
class LoggedTimer:
    """Context manager per timing automatico con logging"""
    
    def __init__(self, operation: str, extra_data: Dict[str, Any] = None):
        self.operation = operation
        self.extra_data = extra_data or {}
        self.performance_logger = get_performance_logger()
    
    def __enter__(self):
        self.performance_logger.start_timer(self.operation)
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type is None:
            self.performance_logger.end_timer(self.operation, self.extra_data)
        else:
            # Operazione fallita
            self.extra_data["failed"] = True
            self.extra_data["error"] = str(exc_val)
            self.performance_logger.end_timer(self.operation, self.extra_data)


# Utility functions
def log_function_call(func_name: str, args_count: int = 0, kwargs_count: int = 0):
    """Logga chiamata di funzione per debugging"""
    logger = logging.getLogger("printful.debug")
    logger.debug(f"🔧 {func_name}() chiamata con {args_count} args, {kwargs_count} kwargs")


def log_memory_usage(operation: str = ""):
    """Logga uso memoria corrente"""
    try:
        import psutil
        process = psutil.Process()
        memory_mb = process.memory_info().rss / (1024 * 1024)
        
        logger = logging.getLogger("printful.memory")
        logger.debug(f"💾 Memoria: {memory_mb:.1f} MB {f'({operation})' if operation else ''}")
        
    except ImportError:
        # psutil non installato - usa fallback silenzioso
        pass
    except Exception:
        # Altri errori - ignora silenziosamente
        pass
