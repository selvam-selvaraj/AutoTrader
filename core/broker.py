import logging
from ib_insync import IB, Stock, util

logger = logging.getLogger("autotrade.broker")


class IBKRBroker:
    def __init__(self, ib: IB, host: str, port: int, client_id: int, account: str = ""):
        self.ib = ib
        self.host = host
        self.port = port
        self.client_id = client_id
        self.account = account

    async def connect(self):
        logger.info(f"Connecting to IBKR TWS at {self.host}:{self.port} (account: {self.account})...")
        await self.ib.connectAsync(self.host, self.port, clientId=self.client_id, timeout=10)
        connected_accounts = self.ib.wrapper.accounts
        logger.info(f"Connected. Available accounts: {connected_accounts}")

    async def disconnect(self):
        self.ib.disconnect()
        logger.info("Disconnected from IBKR")

    def make_stock_contract(self, symbol: str, exchange: str = "SMART", currency: str = "USD") -> Stock:
        return Stock(symbol, exchange, currency)

    async def qualify(self, contract: Stock) -> Stock:
        contracts = await self.ib.qualifyContractsAsync(contract)
        return contracts[0] if contracts else contract

    def account_values(self) -> dict:
        # Filter by our specific paper account to avoid mixing with shared live account data
        vals = {
            v.tag: v.value
            for v in self.ib.accountValues()
            if v.currency == "USD" and (not self.account or v.account == self.account)
        }
        return {
            "net_liquidation": float(vals.get("NetLiquidation", 0)),
            "cash_balance": float(vals.get("CashBalance", 0)),
            "buying_power": float(vals.get("BuyingPower", 0)),
            "account": self.account,
        }
