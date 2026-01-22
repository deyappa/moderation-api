"""
Configuración de logging
"""
import logging
import sys
from typing import Optional

from rich.console import Console
from rich.logging import RichHandler

from .settings import settings

console = Console()


def setup_logger(name: Optional[str] = None) -> logging.Logger:
    """
    Configura y retorna un logger con formato rich

    Args:
        name: Nombre del logger (opcional)

    Returns:
        Logger configurado
    """
    logger = logging.getLogger(name or settings.app_name)

    if logger.handlers:
        return logger

    logger.setLevel(settings.log_level)

    # Handler con Rich para output bonito
    rich_handler = RichHandler(
        console=console, rich_tracebacks=True, tracebacks_show_locals=True, markup=True
    )

    formatter = logging.Formatter("%(message)s", datefmt="[%X]")
    rich_handler.setFormatter(formatter)

    logger.addHandler(rich_handler)

    return logger


# Logger global
logger = setup_logger()
