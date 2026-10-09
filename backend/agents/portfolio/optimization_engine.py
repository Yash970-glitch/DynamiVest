"""
Portfolio Construction - Quantitative Optimization Engine

Implements deterministic vector portfolio optimization using SciPy SLSQP solver:
1. Maximum Sharpe Ratio (Tangency Portfolio)
2. Minimum Volatility (Global Minimum Variance)
3. Equal Risk Contribution (Risk Parity)
4. Equal-Weight Baseline (1/N)

Handles linear budget constraints, position bounds, sector caps, and cash buffers.
"""

import logging
from typing import Dict, Any, List, Optional, Tuple
import numpy as np
from scipy.optimize import minimize

from backend.agents.portfolio.schema import PortfolioConstraints

logger = logging.getLogger(__name__)


class OptimizationEngine:
    """Mathematical optimization solver for constrained asset allocation."""

    def __init__(self):
        pass

    def optimize(
        self,
        symbols: List[str],
        expected_returns: np.ndarray,
        covariance_matrix: np.ndarray,
        sector_map: Dict[str, str],
        constraints: PortfolioConstraints,
        risk_free_rate: float,
        objective: str = "MAX_SHARPE",
        asset_bounds: Optional[Dict[str, Tuple[float, float]]] = None,
    ) -> Dict[str, Any]:
        """
        Executes constrained portfolio optimization for the specified objective.
        Returns optimal weights, portfolio return, portfolio volatility, Sharpe, and PCR vector.
        """
        n = len(symbols)
        if n < 2:
            raise ValueError("Portfolio optimization requires at least 2 distinct assets.")

        # Ensure covariance matrix is symmetric positive semi-definite
        cov = np.asarray(covariance_matrix, dtype=float)
        cov = 0.5 * (cov + cov.T)
        cov += np.eye(n) * 1e-6  # Regularization ridge to guarantee strict positive definiteness

        mu = np.asarray(expected_returns, dtype=float)
        rf = float(risk_free_rate)

        # 1. Validate & Build Constraints
        target_invested = max(0.10, 1.0 - constraints.target_cash_weight)
        min_w = float(constraints.min_weight)
        max_w = float(constraints.max_weight)

        if asset_bounds:
            bounds = [asset_bounds.get(s, (min_w, max_w)) for s in symbols]
        else:
            # Infeasibility checks
            if n * min_w > target_invested + 1e-5:
                logger.warning("Infeasible min_weight %.2f * %d assets > target invested %.2f. Relaxing min_weight.", min_w, n, target_invested)
                min_w = 0.0

            if n * max_w < target_invested - 1e-5:
                logger.warning("Infeasible max_weight %.2f * %d assets < target invested %.2f. Relaxing max_weight.", max_w, n, target_invested)
                max_w = target_invested

            bounds = [(min_w, max_w) for _ in range(n)]

        # Base equality constraint: sum(w) = target_invested
        scipy_constraints = [
            {"type": "eq", "fun": lambda w: np.sum(w) - target_invested}
        ]

        # Sector inequality constraints: sum(w_sector) <= cap
        sectors = {}
        for idx, sym in enumerate(symbols):
            sec = sector_map.get(sym, "General")
            sectors.setdefault(sec, []).append(idx)

        # Check aggregate sector capacity to guarantee feasibility
        total_sector_cap = sum(
            constraints.sector_caps.get(sec, constraints.max_sector_weight)
            for sec in sectors.keys()
        )
        relaxed_generic_cap = constraints.max_sector_weight
        if total_sector_cap < target_invested - 1e-5:
            logger.warning(
                "Total sector capacity %.2f across %d sectors < target invested %.2f. Relaxing generic sector cap.",
                total_sector_cap, len(sectors), target_invested
            )
            relaxed_generic_cap = max(constraints.max_sector_weight, (target_invested / max(1, len(sectors))) + 0.25)

        for sec, indices in sectors.items():
            cap = constraints.sector_caps.get(sec, relaxed_generic_cap)
            # Inequality constraint: cap - sum(w[indices]) >= 0
            scipy_constraints.append({
                "type": "ineq",
                "fun": lambda w, idxs=indices, c=cap: c - np.sum(w[idxs])
            })

        # Initial guess: Equal Weight
        w0 = np.full(n, target_invested / n)

        norm_obj = objective.strip().upper()

        # 2. Select Objective Function
        if norm_obj == "EQUAL_WEIGHT":
            weights = self._solve_equal_weight(n, target_invested, bounds, scipy_constraints)
        elif norm_obj == "MIN_VOLATILITY":
            weights = self._solve_min_volatility(w0, cov, bounds, scipy_constraints)
        elif norm_obj == "RISK_PARITY":
            weights = self._solve_risk_parity(w0, cov, bounds, scipy_constraints)
        elif norm_obj == "MAX_SHARPE":
            weights = self._solve_max_sharpe(w0, mu, cov, rf, bounds, scipy_constraints)
        else:
            logger.warning("Unknown objective '%s'. Defaulting to MAX_SHARPE.", objective)
            weights = self._solve_max_sharpe(w0, mu, cov, rf, bounds, scipy_constraints)

        # Clean numerical noise & normalize exactly to target_invested
        weights = np.maximum(0.0, weights)
        if np.sum(weights) > 0:
            weights = weights / np.sum(weights) * target_invested

        # 3. Compute Resulting Portfolio Metrics
        port_ret = float(np.dot(weights, mu))
        port_var = float(np.dot(weights, np.dot(cov, weights)))
        port_vol = float(np.sqrt(max(port_var, 1e-8)))
        sharpe = float((port_ret - rf) / port_vol) if port_vol > 1e-4 else 0.0

        # Percentage Contribution to Risk (PCR) for each asset:
        # PCR_i = w_i * (cov @ w)_i / port_var
        if port_var > 1e-8:
            mcr = np.dot(cov, weights) / port_vol
            pcr = (weights * mcr) / port_vol
            pcr = np.maximum(0.0, pcr)
            pcr_sum = np.sum(pcr)
            pcr = pcr / pcr_sum if pcr_sum > 0 else np.full(n, 1.0 / n)
        else:
            pcr = np.full(n, 1.0 / n)

        weights_dict = {symbols[i]: round(float(weights[i]), 4) for i in range(n)}
        pcr_dict = {symbols[i]: round(float(pcr[i]), 4) for i in range(n)}

        return {
            "objective": norm_obj,
            "weights": weights_dict,
            "weights_array": weights,
            "expected_return": round(port_ret, 2),
            "expected_volatility": round(port_vol, 2),
            "sharpe_ratio": round(sharpe, 2),
            "percentage_risk_contributions": pcr_dict,
        }

    def _solve_max_sharpe(
        self, w0: np.ndarray, mu: np.ndarray, cov: np.ndarray, rf: float,
        bounds: List[Tuple[float, float]], constraints: List[Dict[str, Any]]
    ) -> np.ndarray:
        """Maximizes Sharpe ratio: min - (w^T mu - rf) / sqrt(w^T cov w)."""
        def neg_sharpe(w):
            ret = np.dot(w, mu)
            vol = np.sqrt(max(np.dot(w, np.dot(cov, w)), 1e-8))
            return -(ret - rf) / vol

        res = minimize(
            neg_sharpe,
            w0,
            method="SLSQP",
            bounds=bounds,
            constraints=constraints,
            options={"maxiter": 500, "ftol": 1e-9},
        )
        if res.success:
            return res.x
        logger.warning("Max Sharpe optimization did not converge (%s). Falling back to Min Volatility.", res.message)
        return self._solve_min_volatility(w0, cov, bounds, constraints)

    def _solve_min_volatility(
        self, w0: np.ndarray, cov: np.ndarray,
        bounds: List[Tuple[float, float]], constraints: List[Dict[str, Any]]
    ) -> np.ndarray:
        """Minimizes portfolio variance: min 0.5 * w^T cov w."""
        def portfolio_variance(w):
            return 0.5 * np.dot(w, np.dot(cov, w))

        res = minimize(
            portfolio_variance,
            w0,
            method="SLSQP",
            bounds=bounds,
            constraints=constraints,
            options={"maxiter": 500, "ftol": 1e-9},
        )
        if res.success:
            return res.x
        logger.warning("Min Volatility optimization failed (%s). Falling back to Equal Weight.", res.message)
        return w0

    def _solve_risk_parity(
        self, w0: np.ndarray, cov: np.ndarray,
        bounds: List[Tuple[float, float]], constraints: List[Dict[str, Any]]
    ) -> np.ndarray:
        """
        Equal Risk Contribution (ERC):
        Minimizes sum of squared differences in percentage risk contributions:
        min sum ( (w_i * (cov @ w)_i / port_var) - 1/N )^2
        """
        n = len(w0)

        def erc_loss(w):
            port_var = max(np.dot(w, np.dot(cov, w)), 1e-8)
            rc = w * np.dot(cov, w)
            target = port_var / n
            return np.sum((rc - target) ** 2)

        res = minimize(
            erc_loss,
            w0,
            method="SLSQP",
            bounds=bounds,
            constraints=constraints,
            options={"maxiter": 500, "ftol": 1e-9},
        )
        if res.success:
            return res.x
        logger.warning("Risk Parity optimization failed (%s). Falling back to Min Volatility.", res.message)
        return self._solve_min_volatility(w0, cov, bounds, constraints)

    def _solve_equal_weight(
        self, n: int, target_invested: float,
        bounds: List[Tuple[float, float]], constraints: List[Dict[str, Any]]
    ) -> np.ndarray:
        """Equal weight allocation adjusted for feasibility bounds."""
        w_eq = np.full(n, target_invested / n)
        # Verify bounds compliance
        compliant = True
        for i in range(n):
            if w_eq[i] < bounds[i][0] or w_eq[i] > bounds[i][1]:
                compliant = False
                break
        if compliant:
            return w_eq

        # Project w_eq onto the constrained simplex
        res = minimize(
            lambda w: np.sum((w - w_eq) ** 2),
            w_eq,
            method="SLSQP",
            bounds=bounds,
            constraints=constraints,
        )
        return res.x if res.success else w_eq
