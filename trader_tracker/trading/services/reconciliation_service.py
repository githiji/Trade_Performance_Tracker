import logging
from decimal import Decimal
from django.db import transaction

from trading.models import Trade, TradeExecution, TradeStatus

logger = logging.getLogger(__name__)


class ReconciliationService:
    @staticmethod
    @transaction.atomic
    def reconcile_trade(trade: Trade) -> dict:
        executions = list(trade.executions.all().order_by('executed_at', 'id'))
        if not executions:
            return {
                'trade_id': trade.id,
                'status': 'no_executions',
                'discrepancies': [],
            }

        prev_vol = trade.lot_size
        prev_pnl = trade.profit_loss
        prev_status = trade.status

        trade.recalculate_from_executions(save=True)

        discrepancies = []
        if trade.lot_size != prev_vol:
            discrepancies.append(f'Volume corrected from {prev_vol} to {trade.lot_size}')
        if trade.profit_loss != prev_pnl:
            discrepancies.append(f'P&L corrected from {prev_pnl} to {trade.profit_loss}')
        if trade.status != prev_status:
            discrepancies.append(f'Status corrected from {prev_status} to {trade.status}')

        return {
            'trade_id': trade.id,
            'position_id': trade.position_id,
            'status': 'reconciled',
            'discrepancies': discrepancies,
            'current_volume': trade.lot_size,
            'closed_volume': trade.closed_volume,
            'remaining_volume': trade.remaining_volume,
            'profit_loss': trade.profit_loss,
            'trade_status': trade.status,
        }

    @staticmethod
    @transaction.atomic
    def reconcile_account(user, account) -> list:
        trades = Trade.objects.filter(user=user, account=account)
        results = []
        for trade in trades:
            res = ReconciliationService.reconcile_trade(trade)
            results.append(res)
        return results
