"""Cliente de lectura para la base ASFI organizada por Fondos Bolivia."""
from .client import (FondosClient, DataResult, CatalogResult, PivotResult, RefreshResult,
                     ClientError, SelectionError, AmbiguousSeriesError, NoDataError,
                     IntegrityError, TransportError, CurrencyRegimeError, pivot)

__version__ = '0.1.0'
__all__ = ['FondosClient', 'DataResult', 'CatalogResult', 'PivotResult', 'RefreshResult',
           'ClientError', 'SelectionError', 'AmbiguousSeriesError', 'NoDataError',
           'IntegrityError', 'TransportError', 'CurrencyRegimeError', 'pivot']
