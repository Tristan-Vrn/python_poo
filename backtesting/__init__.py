"""Simulations quotidiennes de stratégies crypto long-only."""

from .engine import run_backtest
from .results import BacktestResult

__all__ = ["run_backtest", "BacktestResult"]
