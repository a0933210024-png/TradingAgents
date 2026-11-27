"""TradingView export parser: two column layouts, partial exits stitched into positions."""

import pandas as pd
import pytest

from daytrader.tv_import import read_tv_trades, stitch_positions, summarize

OLD_LAYOUT = """Trade #,Type,Signal,Date/Time,Price USD,Contracts,Profit USD,Profit %,Cum. Profit USD,Cum. Profit %,Run-up USD,Run-up %,Drawdown USD,Drawdown %
1,Entry Long,L1,2022-03-01 10:10,100.00,8,30.00,3.75,30.00,0.12,40.00,5.0,5.00,0.6
1,Exit Long,L1 partial,2022-03-01 10:40,103.75,8,30.00,3.75,30.00,0.12,40.00,5.0,5.00,0.6
2,Entry Long,L1,2022-03-01 10:10,100.00,16,-16.00,-1.00,14.00,0.06,40.00,2.5,20.00,1.2
2,Exit Long,L1 stop,2022-03-01 11:30,99.00,16,-16.00,-1.00,14.00,0.06,40.00,2.5,20.00,1.2
3,Entry Short,S2,2023-05-02 10:30,50.00,40,40.00,2.00,54.00,0.2,50.00,2.5,10.00,0.5
3,Exit Short,EOD,2023-05-02 15:55,49.00,40,40.00,2.00,54.00,0.2,50.00,2.5,10.00,0.5
"""

NEW_LAYOUT = """Trade #,Type,Date and time,Signal,Price USD,Position size (qty),Position size (value),Net P&L USD,Net P&L %,Cumulative P&L USD
1,Exit short,2024-01-05 10:45,S2 stop,201.00,10,2010,-10.00,-0.5,-10.00
1,Entry short,2024-01-05 10:20,S2,200.00,10,2000,-10.00,-0.5,-10.00
"""


def test_old_layout_and_partial_stitching(tmp_path):
    f = tmp_path / "nvda.csv"
    f.write_text(OLD_LAYOUT)
    fills = read_tv_trades(f)
    assert len(fills) == 3 and set(fills["symbol"]) == {"NVDA"}
    pos = stitch_positions(fills)
    assert len(pos) == 2  # trades 1+2 are one L1 position with a partial exit
    l1 = pos[pos["setup"] == "L1"].iloc[0]
    assert l1["pnl"] == pytest.approx(14.0) and l1["exits"] == 2 and l1["qty"] == 24
    s2 = pos[pos["setup"] == "S2"].iloc[0]
    assert s2["side"] == "short" and s2["pnl"] == pytest.approx(40.0)


def test_new_layout_rows_in_any_order(tmp_path):
    f = tmp_path / "AMD.csv"
    f.write_text(NEW_LAYOUT)
    pos = stitch_positions(read_tv_trades(f))
    assert len(pos) == 1
    row = pos.iloc[0]
    assert row["side"] == "short" and row["setup"] == "S2" and row["pnl"] == pytest.approx(-10.0)


def test_summary_tables(tmp_path):
    (tmp_path / "NVDA.csv").write_text(OLD_LAYOUT)
    (tmp_path / "AMD.csv").write_text(NEW_LAYOUT)
    fills = pd.concat([read_tv_trades(p) for p in sorted(tmp_path.glob("*.csv"))])
    tables = summarize(stitch_positions(fills))
    assert tables["overall"].loc["all", "positions"] == 3
    assert set(tables["by_year"].index) == {2022, 2023, 2024}
    assert tables["by_side"].loc["short", "net_pnl_$"] == pytest.approx(30.0)
