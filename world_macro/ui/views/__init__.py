"""Registry of model views shown in the grid. Add new models here."""
from .charts_view import GdpRaceView, GovPrioritiesView
from .sector_view import SectorFlowView
from .trade_view import TradeFlowView

VIEW_CLASSES = [SectorFlowView, TradeFlowView, GdpRaceView, GovPrioritiesView]
VIEWS_BY_KEY = {cls.key: cls for cls in VIEW_CLASSES}
