import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
import requests
import xml.etree.ElementTree as ET
import textwrap
import datetime

# --- 設定網頁配置 ---
st.set_page_config(page_title="超級價值投資系統", layout="wide", page_icon="🏛️")

# ==========================================
# 工具函式區
# ==========================================
def format_large_num(num):
    if pd.isna(num): return "-"
    if abs(num) >= 1e9:
        return f"${num/1e9:.2f}B"
    elif abs(num) >= 1e6:
        return f"${num/1e6:.2f}M"
    else:
        return f"${num:,.0f}"

def get_rss_news(ticker):
    url = f"https://finance.yahoo.com/rss/headline?s={ticker}"
    headers = {'User-Agent': 'Mozilla/5.0'}
    try:
        response = requests.get(url, headers=headers, timeout=5)
        if response.status_code == 200:
            root = ET.fromstring(response.content)
            news_items = []
            for item in root.findall('./channel/item')[:3]:
                title = item.find('title').text
                link = item.find('link').text
                try: pub_date = item.find('pubDate').text[:16]
                except: pub_date = ""
                news_items.append({'date': pub_date, 'title': title, 'link': link})
            return news_items
        return []
    except: return []

def extract_business_dna(info):
    summary = info.get('longBusinessSummary', '').lower()
    keywords_map = {
        'AI/算力': ['artificial intelligence', 'ai ', 'gpu', 'data center', 'neural'],
        '半導體': ['semiconductor', 'foundry', 'wafer', 'chip'],
        '雲端/軟體': ['cloud', 'saas', 'software', 'platform'],
        '品牌/消費': ['brand', 'consumer', 'retail', 'luxury'],
        '醫療/生技': ['drug', 'pharma', 'biotech', 'clinical'],
        '能源/電動車': ['ev ', 'battery', 'solar', 'oil', 'energy', 'gas'],
        '金融': ['bank', 'insurance', 'loan', 'asset management']
    }
    detected_tags = []
    for category, words in keywords_map.items():
        for w in words:
            if w in summary:
                detected_tags.append(category)
                break 
    return list(set(detected_tags))

# ==========================================
# 主介面邏輯
# ==========================================

# Sidebar 側邊欄導航
st.sidebar.title("🏛️ 投資導航")
mode = st.sidebar.radio("選擇功能", ["🕵️ 深度個股分析", "🥊 同業比較", "🔭 分析師快篩"])

# --- 功能 1: 深度個股分析 ---
if mode == "🕵️ 深度個股分析":
    st.title("🕵️ 深度個股分析儀表板")
    
    # 輸入區
    col1, col2 = st.columns([3, 1])
    with col1:
        ticker = st.text_input("請輸入美股代號 (例如 NVDA)", value="NVDA").upper().strip()
    with col2:
        start_btn = st.button("🚀 開始分析", use_container_width=True)

    if start_btn or ticker:
        if not ticker:
            st.warning("請輸入代號")
            st.stop()
            
        stock = yf.Ticker(ticker)
        
        # --- [關鍵修正] 抗封鎖驗證機制 ---
        # 1. 先抓歷史股價驗證 (Yahoo 對這個比較寬容)
        try:
            hist_check = stock.history(period="5d")
            if hist_check.empty:
                st.error(f"❌ 找不到代號 {ticker}，或是目前無法取得數據 (Yahoo API 限制)。")
                st.stop()
        except Exception as e:
            st.error(f"系統連線錯誤: {e}")
            st.stop()

        # 2. 嘗試抓取 info，抓不到就用空字典代替，不讓程式崩潰
        try:
            info = stock.info
        except:
            info = {} 
        
        # 顯示確認訊息
        long_name = info.get('longName', ticker)
        st.success(f"👉 目標確認: {long_name}")

        # 使用 Tabs 分頁
        tab1, tab2, tab3, tab4, tab5 = st.tabs([
            "📊 5年財報", "🏰 護城河&新聞", "🐋 籌碼分析", "🔭 分析師觀點", "🧮 DCF 估值"
        ])

        # --- Tab 1: 財報 ---
        with tab1:
            st.subheader(f"📊 近 5 年財報趨勢")
            try:
                bs = stock.balance_sheet
                is_ = stock.income_stmt
                cf = stock.cash_flow
                hist = stock.history(period="10y")
                if not hist.empty: hist.index = hist.index.tz_localize(None)

                if not is_.empty and not bs.empty:
                    years = sorted(is_.columns[:5])
                    table_data = []
                    pe_list = []

                    for date in years:
                        year_str = date.strftime('%Y')
                        rev = is_.loc['Total Revenue'][date] if 'Total Revenue' in is_.index else np.nan
                        net = is_.loc['Net Income'][date] if 'Net Income' in is_.index else np.nan
                        try: eps = is_.loc['Basic EPS'][date]
                        except: eps = np.nan
                        
                        try: 
                            ocf = cf.loc['Operating Cash Flow'][date] if 'Operating Cash Flow' in cf.index else np.nan
                            capex = cf.loc['Capital Expenditure'][date] if 'Capital Expenditure' in cf.index else np.nan
                            fcf = ocf + capex
                        except: fcf = np.nan
                        
                        try: debt = bs.loc['Total Debt'][date] if 'Total Debt' in bs.index else 0
                        except: debt = 0
                        try: equity = bs.loc['Stockholders Equity'][date] if 'Stockholders Equity' in bs.index else 1
                        except: equity = 1
                        de_ratio = debt / equity if equity != 0 else np.nan

                        # PE 計算 (日期容錯)
                        pe_val = np.nan
                        if not hist.empty:
                            target_date = date.tz_localize(None)
                            try:
                                idx_loc = hist.index.get_indexer([target_date], method='nearest')[0]
                                if abs((hist.index[idx_loc] - target_date).days) <= 7:
                                    close = hist.iloc[idx_loc]['Close']
                                    if eps > 0:
                                        pe_val = close / eps
                                        pe_list.append(pe_val)
                            except: pass

                        table_data.append({
                            "年份": year_str,
                            "營收": format_large_num(rev),
                            "淨利": format_large_num(net),
                            "FCF": format_large_num(fcf),
                            "EPS": f"${eps:.2f}" if not pd.isna(eps) else "-",
                            "P/E": f"{pe_val:.1f}x" if not pd.isna(pe_val) else ("Neg" if eps<0 else "-"),
                            "負債比": f"{de_ratio:.2f}x" if not pd.isna(de_ratio) else "-"
                        })

                    # 顯示表格
                    df_fin = pd.DataFrame(table_data)
                    st.dataframe(df_fin, use_container_width=True)
                    
                    if pe_list:
                        avg_pe = sum(pe_list)/len(pe_list)
                        cur_pe = info.get('trailingPE', 0)
                        if cur_pe is None: cur_pe = 0
                        
                        c1, c2 = st.columns(2)
                        c1.metric("歷史平均 P/E", f"{avg_pe:.1f}x")
                        c2.metric("目前 P/E (TTM)", f"{cur_pe:.1f}x", delta=f"{cur_pe-avg_pe:.1f}")
                else:
                    st.warning("⚠️ 無法獲取完整財報數據 (可能為新上市或數據缺失)")
            except Exception as e:
                st.error(f"財報讀取錯誤: {e}")

        # --- Tab 2: 護城河 ---
        with tab2:
            st.subheader("🏰 商業模式與新聞")
            
            # 毛利率計算
            margins = []
            if not is_.empty:
                cols = min(5, len(is_.columns))
                for i in range(cols):
                    rev = is_.loc['Total Revenue'].iloc[i]
                    gp = is_.loc['Gross Profit'].iloc[i]
                    if rev != 0: margins.append(gp/rev)
            
            # 顯示標籤
            sector = info.get('sector', 'N/A')
            industry = info.get('industry', 'N/A')
            tags = extract_business_dna(info)
            
            st.markdown(f"**🧬 產業:** `{sector}` > `{industry}`")
            st.markdown(f"**🏷️ 業務標籤:** " + " ".join([f"`{t}`" for t in tags]))
            
            # 毛利率圖表
            if margins:
                st.markdown("**💎 毛利率趨勢 (新 -> 舊):**")
                # 為了圖表好看，我們反轉順序變成 舊->新
                chart_data = list(reversed(margins))
                st.area_chart(chart_data)
                
                avg_margin = sum(margins)/len(margins)
                if avg_margin > 0.40: st.success(f"🔥 高毛利 ({avg_margin:.1%})：具備定價權或專利壁壘")
                elif avg_margin < 0.15: st.warning(f"⚠️ 低毛利 ({avg_margin:.1%})：競爭激烈或薄利多銷")

            summary = info.get('longBusinessSummary', '暫無描述')
            st.info(f"**📝 業務速覽:** {textwrap.shorten(summary, width=300)}")

            st.divider()
            st.subheader("📡 最新新聞 (RSS)")
            news = get_rss_news(ticker)
            if news:
                for n in news:
                    st.markdown(f"**[{n['date']}] {n['title']}**")
                    st.markdown(f"[🔗 閱讀全文]({n['link']})")
            else:
                st.write("暫無 RSS 新聞")

        # --- Tab 3: 籌碼 ---
        with tab3:
            st.subheader("🐋 籌碼面：內部人與機構")
            c1, c2 = st.columns(2)
            
            inst_own = info.get('heldPercentInstitutions')
            insider_own = info.get('heldPercentInsiders')
            
            c1.metric("機構持股 (聰明錢)", f"{inst_own:.1%}" if inst_own else "N/A")
            c2.metric("內部人持股 (信心)", f"{insider_own:.1%}" if insider_own else "N/A")
            
            st.markdown("#### 🕵️ 最近內部人交易")
            try:
                insider_df = stock.insider_transactions
                if insider_df is not None and not insider_df.empty:
                    # 整理 DataFrame
                    insider_df = insider_df.sort_values(by='Start Date', ascending=False).head(10)
                    
                    display_data = []
                    for idx, row in insider_df.iterrows():
                        text = str(row.get('Text', '')).lower()
                        action = "其他"
                        if "buy" in text or "purchase" in text: action = "🟢 買入"
                        elif "sell" in text or "sale" in text: action = "🔴 賣出"
                        elif "grant" in text: action = "🎁 獲配"
                        elif "option" in text: action = "🔨 行權"
                        
                        shares = row.get('Shares', 0)
                        if pd.isna(shares): shares = 0
                        
                        date_val = row.get('Start Date')
                        date_str = date_val.strftime('%Y-%m-%d') if pd.notnull(date_val) else "-"
                        
                        display_data.append({
                            "日期": date_str,
                            "交易人": row.get('Insider', 'Unknown'),
                            "動作": action,
                            "股數": f"{int(shares):,}"
                        })
                    
                    st.dataframe(pd.DataFrame(display_data), use_container_width=True)
                    st.caption("提示: 高管在公開市場「🟢 買入」通常是極強的看漲訊號")
                else:
                    st.info("查無近期內部人交易數據")
            except Exception as e:
                st.error(f"無法讀取內部人數據: {e}")

        # --- Tab 4: 分析師 ---
        with tab4:
            st.subheader("🔭 華爾街分析師觀點")
            c1, c2, c3 = st.columns(3)
            c1.metric("追蹤人數", info.get('numberOfAnalystOpinions', 0))
            c2.metric("綜合評級", info.get('recommendationKey', 'N/A').upper())
            
            target = info.get('targetMeanPrice', 0)
            current = info.get('currentPrice', 0)
            
            if target and current:
                upside = (target - current) / current
                c3.metric("平均目標價", f"${target}", f"{upside:.1%}")
            else:
                c3.metric("平均目標價", "N/A")

            # 投票分佈
            try:
                rec = stock.recommendations
                if rec is not None and not rec.empty:
                    # 嘗試抓取最新一筆
                    latest = rec.iloc[0] if 'strongBuy' in rec.columns else None
                    if latest is not None:
                        votes = {
                            '強買': latest.get('strongBuy', 0),
                            '買入': latest.get('buy', 0),
                            '持有': latest.get('hold', 0),
                            '賣出': latest.get('sell', 0),
                            '強賣': latest.get('strongSell', 0)
                        }
                        st.bar_chart(pd.DataFrame(votes, index=["票數"]).T)
            except: pass

        # --- Tab 5: DCF ---
        with tab5:
            st.subheader("🧮 DCF 估值計算機")
            
            if cf.empty or bs.empty:
                st.warning("缺乏必要財報數據，無法計算 DCF")
            else:
                col_p1, col_p2, col_p3 = st.columns(3)
                years = col_p1.selectbox("預測年限", [5, 10], index=0)
                gr = col_p2.number_input("預期成長率 (%)", value=5.0, step=0.5) / 100
                dr = col_p3.number_input("預期折現率 (%)", value=10.0, step=0.5) / 100
                
                if st.button("計算 DCF"):
                    try:
                        # 嘗試獲取最新 FCF
                        ocf = cf.loc['Operating Cash Flow'].iloc[0]
                        capex = cf.loc['Capital Expenditure'].iloc[0]
                        fcf_start = ocf + capex
                        
                        future_fcfs = [fcf_start * ((1 + gr) ** i) for i in range(1, years + 1)]
                        term_val = (future_fcfs[-1] * 1.025) / (dr - 0.025)
                        dcf_val = sum([f / ((1 + dr) ** (i + 1)) for i, f in enumerate(future_fcfs)])
                        dcf_val += term_val / ((1 + dr) ** years)
                        
                        # 淨債務計算
                        total_debt = bs.loc['Total Debt'].iloc[0] if 'Total Debt' in bs.index else 0
                        cash = bs.loc['Cash And Cash Equivalents'].iloc[0] if 'Cash And Cash Equivalents' in bs.index else 0
                        net_debt = total_debt - cash
                        
                        equity_val = dcf_val - net_debt
                        shares = info.get('sharesOutstanding')
                        
                        if shares:
                            intrinsic = equity_val / shares
                            buy_price = intrinsic * 0.7
                            curr_price = info.get('currentPrice', 0)
                            
                            st.markdown("---")
                            res_col1, res_col2, res_col3 = st.columns(3)
                            res_col1.metric("內在價值 (Fair Value)", f"${intrinsic:.2f}")
                            res_col2.metric("建議買點 (7折安全邊際)", f"${buy_price:.2f}")
                            res_col3.metric("目前股價", f"${curr_price:.2f}", 
                                            delta=f"{curr_price - intrinsic:.2f}", delta_color="inverse")
                            
                            if curr_price < buy_price:
                                st.balloons()
                                st.success("🚀 結論：強力買進區！股價低於安全邊際。")
                            elif curr_price < intrinsic:
                                st.success("✅ 結論：價格合理。")
                            else:
                                st.warning("⚠️ 結論：價格偏貴 (溢價)。")
                        else:
                            st.error("無法獲取流通股數 (Shares Outstanding)")
                            
                    except Exception as e:
                        st.error(f"計算失敗: {e}")


# --- 功能 2: 同業比較 ---
elif mode == "🥊 同業比較":
    st.title("🥊 同業大亂鬥")
    tickers_input = st.text_input("輸入代號 (用空白隔開，如: TSLA F GM)", "KO PEP").upper()
    
    if st.button("開始 PK"):
        tickers = tickers_input.split()
        data = []
        for t in tickers:
            s = yf.Ticker(t)
            try:
                # 只抓 history 來確認存在，減少 info 呼叫次數避免被擋
                hist = s.history(period="1d")
                if not hist.empty:
                    i = s.info
                    data.append({
                        "代號": t,
                        "股價": i.get('currentPrice'),
                        "PE": i.get('trailingPE'),
                        "ROE": f"{i.get('returnOnEquity', 0):.1%}" if i.get('returnOnEquity') else "-",
                        "毛利率": f"{i.get('grossMargins', 0):.1%}" if i.get('grossMargins') else "-"
                    })
            except: pass
        
        if data:
            st.dataframe(pd.DataFrame(data).set_index("代號"))
        else:
            st.error("查無數據或連線失敗")

# --- 功能 3: 分析師快篩 ---
elif mode == "🔭 分析師快篩":
    st.title("🔭 分析師目標價查詢")
    t_single = st.text_input("輸入代號", "AAPL").upper()
    if st.button("查詢"):
        s = yf.Ticker(t_single)
        try:
            # 優先使用 history 檢查
            if s.history(period="5d").empty:
                st.error("找不到代號")
                st.stop()
            
            i = s.info
            target = i.get('targetMeanPrice', 0)
            curr = i.get('currentPrice', 0)
            
            c1, c2, c3 = st.columns(3)
            c1.metric("綜合評級", i.get('recommendationKey', 'N/A').upper())
            c2.metric("目前股價", f"${curr}")
            
            if target and curr:
                c3.metric("平均目標價", f"${target}", f"{(target-curr)/curr:.1%}")
            else:
                c3.metric("平均目標價", "N/A")
        except:
            st.error("數據讀取失敗")