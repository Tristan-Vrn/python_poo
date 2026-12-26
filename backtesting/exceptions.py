"""Erreurs que l'appelant peut intercepter sans connaître les clients HTTP."""


class BacktestError(Exception):
    """Erreur du framework."""


class DataError(BacktestError):
    """Donnée manquante, invalide ou inaccessible."""


class ConfigurationError(BacktestError):
    """Configuration incohérente."""


class StrategyError(BacktestError):
    """Allocation impossible."""
