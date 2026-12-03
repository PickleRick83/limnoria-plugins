"""Offline Treasury client tests (no Limnoria, network or credentials)."""
import io
import json
import unittest
from decimal import Decimal
from urllib.parse import urlsplit,parse_qs
from urllib.error import HTTPError
from client import Treasury,FedError,dec,money,daily,monthly,fmt_balance,ROUTES

def response(rows,meta=None):
    return io.BytesIO(json.dumps({"data":rows,"meta":meta or {"total-pages":1,"total-count":len(rows)}}).encode())
def client(rows):
    return Treasury(opener=lambda req,timeout:response(rows))
def dated(rows,d="2026-10-31"):
    return [{"record_date":d,**r} for r in rows]

class Tests(unittest.TestCase):
    def test_money_exact(self):
        self.assertEqual(money("40849591170710.37",True),"$40,849,591,170,710.37")
        self.assertEqual(money("40849591170710.37"),"$40.850T")
        self.assertEqual(money("-1000000000"),"-$1.00B")
        self.assertEqual(money("null"),"not reported")
        self.assertIsNone(dec("NaN"))
        self.assertEqual(fmt_balance("-1000000000"),"Deficit: $1.00B")
        self.assertEqual(fmt_balance("1000000000"),"Surplus: $1.00B")
    def test_dates(self):
        self.assertEqual(monthly("2024-02"),"2024-02-29")
        self.assertEqual(daily("2024-02-29"),"2024-02-29")
        for invalid in ("2024-02-30","20240201","2024-2-01"):
            with self.assertRaises(FedError):daily(invalid)
        with self.assertRaises(FedError):monthly("2024-13")
    def test_debt_history_cache(self):
        calls=[]
        def opener(req,timeout):
            calls.append(req.full_url)
            return response([{"record_date":"2026-12-01","tot_pub_debt_out_amt":"100.25"},{"record_date":"2026-11-30","tot_pub_debt_out_amt":"101.10"}])
        c=Treasury(opener=opener)
        rows=c.debt(count=2)
        self.assertEqual(dec(rows[0]["tot_pub_debt_out_amt"])-dec(rows[1]["tot_pub_debt_out_amt"]),Decimal("-0.85"))
        self.assertEqual(c.debt(count=2),rows)
        self.assertEqual(len(calls),1)
        self.assertIn(ROUTES["debt"],calls[0])
    def test_exact_date_rejects_wrong_record(self):
        with self.assertRaises(FedError):client([{"record_date":"2026-12-01"}]).debt("2026-11-30")
    def test_budget_and_fiscal_year(self):
        rows=dated([{"classification_desc":"Total Receipts","current_month_budget_amt":"100.10","current_fytd_budget_amt":"200.20","record_fiscal_year":"2027"},{"classification_desc":"Total Outlays","current_month_budget_amt":"150.20","current_fytd_budget_amt":"400.30"},{"classification_desc":"Total Surplus (+) or Deficit (-)","current_month_budget_amt":"-50.10","current_fytd_budget_amt":"-200.10"}])
        c=client(rows)
        self.assertEqual(c.budget("2026-10")[2:],(Decimal("100.10"),Decimal("150.20"),Decimal("-50.10")))
        self.assertEqual(c.budget("2026-10",True)[-1],Decimal("-200.10"))
        rows[2]["current_month_budget_amt"]="0"
        with self.assertRaises(FedError):client(rows).budget("2026-10")
    def test_top_hierarchy_no_double_count(self):
        rows=dated([{"classification_desc":"Budget Receipts","classification_id":"root","parent_id":"null","data_type_cd":"S"},
          {"classification_desc":"Income","classification_id":"a","parent_id":"root","data_type_cd":"D","current_month_rcpt_outly_amt":"100"},
          {"classification_desc":"Retirement:","classification_id":"b","parent_id":"root","data_type_cd":"S","current_month_rcpt_outly_amt":"null"},
          {"classification_desc":"Category 1","classification_id":"c","parent_id":"b","data_type_cd":"D","current_month_rcpt_outly_amt":"60"},
          {"classification_desc":"Category 2","classification_id":"d","parent_id":"b","data_type_cd":"D","current_month_rcpt_outly_amt":"80"},
          {"classification_desc":"Total Receipts","classification_id":"e","parent_id":"root","data_type_cd":"T","current_month_rcpt_outly_amt":"240"}])
        self.assertEqual(client(rows).top("revenue","2026-10")[1],[("Retirement",Decimal(140)),("Income",Decimal(100))])
    def test_cash_millions_and_named_balance(self):
        rows=dated([{"account_type":"Treasury General Account (TGA) Opening Balance","open_today_bal":"100"},{"account_type":"Treasury General Account (TGA) Closing Balance","close_today_bal":"null","open_today_bal":"90"},{"account_type":"Total TGA Deposits (Table II)","open_today_bal":"20"},{"account_type":"Total TGA Withdrawals (Table II) (-)","open_today_bal":"30"}])
        c=client(rows)
        self.assertEqual(c.cash("cash","2026-10-31")[1],Decimal(90_000_000))
        self.assertEqual(c.cash("withdrawals","2026-10-31")[1],Decimal(30_000_000))
    def test_debt_limit(self):
        rows=dated([{"debt_catg":"Debt Held by the Public","close_today_bal":"50"},{"debt_catg":"Intragovernmental Holdings","close_today_bal":"20"},{"debt_catg":"Debt Not Subject to Limit","close_today_bal":"2"},{"debt_catg":"Other Debt Subject to Limit","close_today_bal":"1"},{"debt_catg":"Statutory Debt Limit","close_today_bal":"80"}])
        self.assertEqual(client(rows).limit("2026-10-31")[1:],tuple(Decimal(x)*1000000 for x in (80,69,11)))
    def test_taxes_no_withdrawals_or_customs(self):
        rows=dated([{"transaction_type":"Deposits","transaction_catg":"Taxes - Individual","transaction_today_amt":"10","transaction_mtd_amt":"20","transaction_fytd_amt":"30"},{"transaction_type":"Withdrawals","transaction_catg":"Taxes - Refunds","transaction_today_amt":"50"},{"transaction_type":"Deposits","transaction_catg":"DHS - Customs Duties, Taxes, and Fees","transaction_today_amt":"100"}])
        self.assertEqual(client(rows).taxes("2026-10-31")[1:],tuple(Decimal(x)*1000000 for x in (10,20,30)))
    def test_refunds(self):
        rows=dated([{"tax_refund_type":"Taxes - Business Tax Refunds (EFT)","tax_refund_today_amt":"2","tax_refund_mtd_amt":"3","tax_refund_fytd_amt":"4"},{"tax_refund_type":"Taxes - Individual Tax Refunds (Checks)","tax_refund_today_amt":"5","tax_refund_mtd_amt":"6","tax_refund_fytd_amt":"7"}])
        self.assertEqual(client(rows).refunds("2026-10-31")[1:],tuple(Decimal(x)*1000000 for x in (7,9,11)))
    def test_rates(self):
        rows=dated([{"security_desc":label,"avg_interest_rate_amt":"4.125"} for label in ("Treasury Bills","Treasury Notes","Treasury Bonds","Total Marketable")])
        self.assertEqual(client(rows).rates("2026-10")[1][0],("Treasury Bills","4.125"))
    def test_interest_sum_signed_items(self):
        rows=dated([{"expense_catg_desc":"INTEREST EXPENSE ON PUBLIC ISSUES","expense_group_desc":"ACCRUED INTEREST EXPENSE","expense_type_desc":"Treasury Notes","src_line_nbr":"1","month_expense_amt":"100","fytd_expense_amt":"200"},{"expense_catg_desc":"INTEREST EXPENSE ON PUBLIC ISSUES","expense_group_desc":"AMORTIZED PREMIUM","expense_type_desc":"Treasury Notes","src_line_nbr":"2","month_expense_amt":"-10","fytd_expense_amt":"-20"}])
        self.assertEqual(client(rows).interest("2026-10")[1:],(Decimal(90),Decimal(180)))
    def test_report_rejects_incomplete(self):
        c=Treasury(opener=lambda req,timeout:response(dated([{}]),{"total-pages":1,"total-count":2}))
        with self.assertRaisesRegex(FedError,"Incomplete"):c.report("cash","2026-10-31")
    def test_retry_http_and_invalid_json(self):
        calls=[]
        def opener(req,timeout):
            calls.append(req.full_url)
            if len(calls)==1:raise HTTPError(req.full_url,503,"fake",None,None)
            return response([{"record_date":"2026-12-01"}])
        self.assertEqual(Treasury(opener=opener).debt()[0]["record_date"],"2026-12-01")
        self.assertEqual(len(calls),2)
        with self.assertRaises(FedError):Treasury(opener=lambda *a,**k:io.BytesIO(b"invalid")).debt()
        with self.assertRaises(FedError):client([]).exchange("Canada,other")
    def test_auctions_completed_and_upcoming(self):
        from datetime import datetime
        from zoneinfo import ZoneInfo
        today=datetime.now(ZoneInfo("America/New_York")).date().isoformat()
        announced={"comp_auction_close_date":today,"security_desc":"Bill","high_rate":"null"}
        completed={"comp_auction_close_date":today,"security_desc":"Note","high_yield":"4.1"}
        c=client([announced,completed])
        self.assertEqual(c.auctions(),[completed])
        self.assertEqual(c.auctions(True),[announced])
    def test_exchange(self):
        def opener(req,timeout):
            self.assertEqual(parse_qs(urlsplit(req.full_url).query)["filter"],["country:eq:Canada"])
            return response([{"record_date":"2026-09-30","country_currency_desc":"Canada-Dollar","exchange_rate":"1.418"}])
        self.assertEqual(Treasury(opener=opener).exchange("Canada")["exchange_rate"],"1.418")

if __name__=="__main__":unittest.main()
