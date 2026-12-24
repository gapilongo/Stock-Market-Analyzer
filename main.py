# File: app/main.py
import streamlit as st
import yfinance as yf
import pandas as pd
import plotly.graph_objects as go
from datetime import datetime, timedelta
import logging
import requests as rq

MAX_RSI_VALUE = 100
BASE_RS = 1

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

def load_stock_data(ticker: str, start_date: datetime, end_date: datetime) -> pd.DataFrame:
    try:
        data = get_stock_history(ticker, start_date, end_date)
        if not validate_stock_data(data, ticker):
            return pd.DataFrame()
        return data
    except Exception as e:
        logging.error(f"Error loading stock data: {e}")
        st.error(f"An error occurred while loading data for {ticker}. Please try again.")
        return pd.DataFrame()

def get_stock_history(ticker, start_date, end_date):
    try:
        return yf.Ticker(ticker).history(start=start_date, end=end_date)
    except Exception as e:
        logging.error(f"yfinance error for {ticker}: {e}")
        return pd.DataFrame()

def validate_stock_data(data: pd.DataFrame, ticker: str) -> bool:
    if data.empty or data['Close'].isna().all():
        st.error(f"No data found for {ticker}. Please check the ticker symbol and date range.")
        return False
    return True

def calculate_moving_averages(data: pd.DataFrame) -> pd.DataFrame:
    data = add_moving_average(data, 20)
    data = add_moving_average(data, 50)
    return data

def add_moving_average(data: pd.DataFrame, period: int):
    data[f"SMA_{period}"] = data['Close'].rolling(window=period).mean()
    return data

def calculate_rsi(data: pd.DataFrame, period: int = 14) -> pd.DataFrame:
    delta = data['Close'].diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    # loss divice zero bugging
    rs = gain / loss.replace(0, float('nan'))
    data['RSI'] = MAX_RSI_VALUE - (MAX_RSI_VALUE / (BASE_RS + rs))
    data["RSI"] = data["RSI"].fillna(MAX_RSI_VALUE)
    return data

def sma_crossover_strategy(data: pd.DataFrame) -> pd.DataFrame:
    data = data.copy()
    if len(data) < 50:
        for col in ['Signal', 'Position', 'Market Return', 'Strategy Return',
                    'Cumulative Market Return', 'Cumulative Strategy Return']:
            data[col] = 0
        return data

    data['Signal'] = (data['SMA_20'] > data['SMA_50']).astype(int)
    data.iloc[:20, data.columns.get_loc('Signal')] = 0

    data['Position'] = data['Signal'].diff()
    data['Market Return'] = data['Close'].pct_change()
    data['Strategy Return'] = data['Market Return'] * data['Signal'].shift(1)
    data['Cumulative Market Return'] = (1 + data['Market Return']).cumprod() - 1
    data['Cumulative Strategy Return'] = (1 + data['Strategy Return'].fillna(0)).cumprod() - 1
    return data

def create_comparison_chart(ticker_data: dict, data_type: str) -> go.Figure:
    fig = go.Figure()
    for ticker, data in ticker_data.items():
        fig.add_trace(go.Scatter(x=data.index, y=data['Close'], name=f"{ticker} Close Price"))
        fig.add_trace(go.Scatter(x=data.index, y=data['SMA_20'], name=f"{ticker} 20-day SMA"))
        fig.add_trace(go.Scatter(x=data.index, y=data['SMA_50'], name=f"{ticker} 50-day SMA"))
    fig.update_layout(
        title="Stock Price and Moving Averages Comparison" if data_type == "Stocks" else "Crypto Price and Moving Averages Comparison",
        xaxis_title="Date",
        yaxis_title="Price",
        legend_title="Indicators",
        hovermode="x unified"
    )
    return fig

def create_comparison_rsi_chart(ticker_data: dict) -> go.Figure:
    fig = go.Figure()
    for ticker, data in ticker_data.items():
        fig.add_trace(go.Scatter(x=data.index, y=data['RSI'], mode='lines', name=f"{ticker} RSI"))
    fig.add_hline(y=70, line=dict(color="red", width=2, dash="dash"), annotation_text="Overbought", annotation_position="top right")
    fig.add_hline(y=30, line=dict(color="green", width=2, dash="dash"), annotation_text="Oversold", annotation_position="bottom right")
    fig.update_layout(
        title="RSI Comparison",
        xaxis_title="Date",
        yaxis_title="RSI",
        legend_title="Ticker",
        height=500
    )
    return fig

def fetch_crypto_data(crypto_id, days=90):
    url = f"https://api.coingecko.com/api/v3/coins/{crypto_id}/market_chart"
    params = {"vs_currency": "usd", "days": days, "interval": "daily"}
    try:
        response = rq.get(url, params=params, timeout=10)
        response.raise_for_status()
        data = response.json()
        if "prices" not in data:
            error_msg = data.get("error", "Unexpected response")
            st.error(f"API Error: {error_msg}")
            return pd.DataFrame()
        prices = data["prices"]
        df = pd.DataFrame(prices, columns=["Timestamp", "Close"])
        df["Date"] = pd.to_datetime(df["Timestamp"], unit="ms")
        df.set_index("Date", inplace=True)
        df.drop("Timestamp", axis=1, inplace=True)
        return df
    except Exception as e:
        st.error(f"Error fetching crypto data: {e}")
        return pd.DataFrame()



def main():
    st.set_page_config(page_title="Advanced Stock Market Analyzer", layout="wide")
    st.markdown("""
    <style>
    .stSelectbox:hover {
        cursor: pointer !important;
    }
    </style>
""", unsafe_allow_html=True)
    st.title("Advanced Stock Market Analyzer")

    st.sidebar.header("Input Parameters")
    data_type = st.sidebar.selectbox("Select Asset Type:", ["Stocks", "Cryptocurrency"])

    if data_type == "Stocks":
        tickers = [t.strip() for t in st.sidebar.text_area("Enter stock tickers (comma-separated):", value="AAPL, MSFT").upper().split(',') if t.strip()]
        start_date = st.sidebar.date_input("Start date", value=datetime.now() - timedelta(days=365))
        end_date = st.sidebar.date_input("End date", value=datetime.now())
    else:
        crypto_options = {
            "Bitcoin (BTC)": "bitcoin",
            "Ethereum (ETH)": "ethereum",
            "Dogecoin (DOGE)": "dogecoin",
        }
        crypto_names = list(crypto_options.keys())
        selected_crypto = st.sidebar.selectbox("Choose Cryptocurrency:", crypto_names)
        crypto_id = crypto_options[selected_crypto]
        crypto_days = st.sidebar.slider("Days of historical data", min_value=30, max_value=365, value=180)

    if st.sidebar.button("Analyze"):

        if data_type == "Stocks":
            if not tickers:
                st.warning("Please enter at least one ticker symbol")
                return
            if start_date >= end_date:
                st.error("Start date must be before end date")
                return
            
        ticker_data = {}

        if data_type == "Stocks":
            for ticker in tickers:
                logging.info(f"Analyzing stock: {ticker} from {start_date} to {end_date}")
                data = load_stock_data(ticker, start_date, end_date)
                if not data.empty:
                    data = calculate_moving_averages(data)
                    data = calculate_rsi(data)
                    data = sma_crossover_strategy(data)
                    ticker_data[ticker] = data
        else:
            data = fetch_crypto_data(crypto_id, days=crypto_days)
            if not data.empty:
                data = calculate_moving_averages(data)
                data = calculate_rsi(data)
                data = sma_crossover_strategy(data)
                ticker_data[selected_crypto] = data

        if ticker_data:
            price_chart = create_comparison_chart(ticker_data, data_type)
            st.plotly_chart(price_chart, use_container_width=True)

            rsi_chart = create_comparison_rsi_chart(ticker_data)
            st.plotly_chart(rsi_chart, use_container_width=True)

            st.subheader("Recent Data")
            for name, data in ticker_data.items():
                st.write(f"**{name}** Analysis")

                price_fmt = '${:.2f}' if data_type == "Stocks" else '{:.2f}'
                st.dataframe(data.tail().style.format({
                    'Close': price_fmt,
                    'SMA_20': '{:.2f}',
                    'SMA_50': '{:.2f}',
                    'RSI': '{:.2f}'
                }))

                if data['Close'].dropna().empty:
                    st.warning(f"{name} has no valid close price data.")
                    continue

                last_close = data['Close'].iloc[-1]
                sma_20 = data['SMA_20'].iloc[-1]
                sma_50 = data['SMA_50'].iloc[-1]
                rsi = data['RSI'].iloc[-1]

                if last_close > sma_20 > sma_50:
                    st.write(f"{name}: **Uptrend** - Price above both SMAs.")
                elif last_close < sma_20 < sma_50:
                    st.write(f"{name}: **Downtrend** - Price below both SMAs.")
                else:
                    st.write(f"{name}: **Mixed signals**.")

                if rsi > 70:
                    st.write(f"{name}: RSI indicates **Overbought**.")
                elif rsi < 30:
                    st.write(f"{name}: RSI indicates **Oversold**.")
                else:
                    st.write(f"{name}: RSI is **Neutral**, indicating neither overbought nor oversold conditions.")

                final_strategy_return = data['Cumulative Strategy Return'].iloc[-1] * 100
                final_market_return = data['Cumulative Market Return'].iloc[-1] * 100
                num_trades = data['Position'].fillna(0).abs().sum() if 'Position' in data.columns else "N/A"

                st.write(f"**{name} SMA Crossover Strategy Performance:**")
                st.write(f"- Total Strategy Return: {final_strategy_return:.2f}%")
                st.write(f"- Total Market Return: {final_market_return:.2f}%")
                st.write(f"- Number of Trades Executed: {num_trades}")
    

                fig = go.Figure()
                fig.add_trace(go.Scatter(x=data.index, y=data['Cumulative Market Return'], name="Market Return"))
                fig.add_trace(go.Scatter(x=data.index, y=data['Cumulative Strategy Return'], name="Strategy Return"))
                fig.update_layout(
                    title=f"{name} Cumulative Returns: Market vs SMA Crossover Strategy",
                    xaxis_title="Date",
                    yaxis_title="Cumulative Return",
                    hovermode="x unified"
                )
                st.plotly_chart(fig, use_container_width=True)

if __name__ == "__main__":
    main()
