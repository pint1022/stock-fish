import unittest
from analysis.nodes.prediction_node import PredictionNode
from market_data.alpaca_market import company_name

class TestUSStockIdentity(unittest.TestCase):
    def test_verified_spcx_identity(self):
        self.assertEqual(company_name("SPCX"), "SpaceX")
        self.assertEqual(company_name("UNKNOWN"), "UNKNOWN")
        text=PredictionNode._identity_context({"symbol":"SPCX","stock_name":"SpaceX","quote":{"source":"Alpaca IEX"}})
        self.assertIn("SpaceX (SPCX)",text)
        self.assertNotIn("新东方",text)
        self.assertIn("USD",text)
