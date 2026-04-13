import streamlit as st
import pandas as pd
from deltalake import DeltaTable
import os
import plotly.express as px

# 1. Page Configuration
st.set_page_config(
    page_title="BDA-YouTube Analytics",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded"
)

# 2. Modern, Theme-Aware CSS
st.markdown("""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

    /* Global */
    html, body, .stApp {
        font-family: 'Inter', sans-serif;
    }
    .block-container {
        padding-top: 1.5rem;
        padding-bottom: 2rem;
        max-width: 1200px;
    }

    /* Header */
    h1 {
        font-weight: 800;
        letter-spacing: -0.5px;
        background: linear-gradient(135deg, #6366f1, #ec4899);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        margin-bottom: 0.25rem;
    }
    .subtitle {
        font-size: 1rem;
        opacity: 0.6;
        margin-bottom: 1.5rem;
    }

    /* Metric cards */
    div[data-testid="stMetric"] {
        background: linear-gradient(135deg, rgba(99,102,241,0.08), rgba(236,72,153,0.06));
        border: 1px solid rgba(99,102,241,0.15);
        border-radius: 14px;
        padding: 1rem 1.25rem;
        transition: transform 0.2s ease, box-shadow 0.2s ease;
    }
    div[data-testid="stMetric"]:hover {
        transform: translateY(-3px);
        box-shadow: 0 8px 24px rgba(99,102,241,0.12);
    }
    div[data-testid="stMetric"] label {
        font-weight: 600;
        font-size: 0.8rem;
        text-transform: uppercase;
        letter-spacing: 0.5px;
        opacity: 0.7;
    }
    div[data-testid="stMetric"] [data-testid="stMetricValue"] {
        font-size: 1.8rem;
        font-weight: 800;
    }

    /* Tabs */
    .stTabs [data-baseweb="tab-list"] {
        gap: 6px;
        background: rgba(99,102,241,0.05);
        border-radius: 12px;
        padding: 4px;
    }
    .stTabs [data-baseweb="tab"] {
        font-weight: 600;
        border-radius: 10px;
        padding: 0.65rem 1.2rem;
        transition: all 0.2s ease;
    }
    .stTabs [data-baseweb="tab"]:hover {
        background: rgba(99,102,241,0.08);
    }
    .stTabs [aria-selected="true"] {
        background: rgba(99,102,241,0.12) !important;
    }

    /* Search input */
    .stTextInput input {
        border-radius: 12px !important;
        border: 1px solid rgba(99,102,241,0.2) !important;
        padding: 0.7rem 1rem !important;
        transition: border-color 0.2s ease, box-shadow 0.2s ease;
    }
    .stTextInput input:focus {
        border-color: #6366f1 !important;
        box-shadow: 0 0 0 3px rgba(99,102,241,0.12) !important;
    }

    /* Sidebar */
    section[data-testid="stSidebar"] {
        border-right: 1px solid rgba(99,102,241,0.1);
    }
    section[data-testid="stSidebar"] .stRadio label {
        font-weight: 500;
    }

    /* Dataframe */
    .stDataFrame {
        border-radius: 12px;
        overflow: hidden;
    }

    /* Smooth fade-in */
    @keyframes fadeInUp {
        from { opacity: 0; transform: translateY(12px); }
        to   { opacity: 1; transform: translateY(0); }
    }
    .stTabs, div[data-testid="stMetric"], .stPlotlyChart {
        animation: fadeInUp 0.5s ease forwards;
    }
    </style>
    """, unsafe_allow_html=True)

# 3. Data Processing Constants

CATEGORY_MAPPING = {
    "1": "Film & Animation", "2": "Autos & Vehicles", "10": "Music",
    "15": "Pets & Animals", "17": "Sports", "19": "Travel & Events",
    "20": "Gaming", "22": "People & Blogs", "23": "Comedy",
    "24": "Entertainment", "25": "News & Politics", "26": "Howto & Style",
    "27": "Education", "28": "Science & Technology"
}

CATEGORY_COLOR_MAP = {
    "Entertainment": "#6366f1",
    "People & Blogs": "#ec4899",
    "Comedy": "#8b5cf6",
    "Film & Animation": "#f59e0b",
    "Music": "#10b981",
    "Sports": "#3b82f6",
    "Education": "#ef4444",
    "Travel & Events": "#14b8a6",
    "News & Politics": "#f97316",
    "Science & Technology": "#a855f7",
    "Gaming": "#06b6d4",
    "Autos & Vehicles": "#84cc16",
    "Pets & Animals": "#e11d48",
    "Howto & Style": "#0ea5e9",
    "Other": "#94a3b8",
}

# Modern color palette
CHART_COLORS = [
    "#6366f1", "#ec4899", "#8b5cf6", "#f59e0b", "#10b981",
    "#3b82f6", "#ef4444", "#14b8a6", "#f97316", "#a855f7",
    "#06b6d4", "#84cc16", "#e11d48", "#0ea5e9"
]

def process_data(df, source_label):
    if df.empty: return df
    df.columns = [c.lower() for c in df.columns]
    
    # Handle streaming source column name variations
    if 'categoryid' in df.columns and 'category_id' not in df.columns:
        df['category_id'] = df['categoryid']
        
    if 'category_id' in df.columns:
        # Strip trailing .0 if Parquet inferred as float, and handle whitespace/NaNs
        df['category_id'] = df['category_id'].fillna('0').astype(str).str.strip().str.replace(r'\.0$', '', regex=True)
        df['category_name'] = df['category_id'].map(CATEGORY_MAPPING).fillna("Other")
    else:
        df['category_name'] = "Other"
        
    # Standardize numeric columns
    df['views'] = pd.to_numeric(df.get('views', 1), errors='coerce').fillna(1)
    df['likes'] = pd.to_numeric(df.get('likes', 0), errors='coerce').fillna(0)
    
    # Standardize comments column
    if 'comment_count' in df.columns:
        comments = pd.to_numeric(df['comment_count'], errors='coerce').fillna(0)
    elif 'comments' in df.columns:
        comments = pd.to_numeric(df['comments'], errors='coerce').fillna(0)
    else:
        comments = pd.Series(0, index=df.index)
        
    # Calculate engagement safely
    safe_views = df['views'].replace(0, 1)
    df['engagement_rate'] = ((df['likes'] + comments) / safe_views) * 100
    
    # Cap outliers so size metric doesn't collapse the plot
    df['engagement_rate'] = df['engagement_rate'].replace([float('inf'), float('-inf')], 0).fillna(0)
    df.loc[df['engagement_rate'] > 100, 'engagement_rate'] = 100
    df.loc[df['engagement_rate'] < 0, 'engagement_rate'] = 0

    def get_tier(rate):
        if rate > 5: return "🔥 High"
        if rate > 2: return "⚡ Medium"
        return "❄️ Low"
    df['tier'] = df['engagement_rate'].apply(get_tier)
    df['source'] = source_label
    return df

@st.cache_data(ttl=15)
def load_all_data():
    b_df, s_df = pd.DataFrame(), pd.DataFrame()
    if os.path.exists("youtube.csv"):
        b_df = process_data(pd.read_csv("youtube.csv"), "Batch (CSV)")
    if os.path.exists("./delta_youtube_table"):
        try:
            s_df = process_data(DeltaTable("./delta_youtube_table").to_pandas(), "Stream (Kafka)")
        except Exception as e:
            st.error(f"Failed to load streaming data: {e}")
            pass
    return b_df, s_df

# --- Plotly layout helper for consistent modern look ---
def apply_modern_layout(fig, title=None):
    fig.update_layout(
        title=dict(text=title, font=dict(size=18, family="Inter", weight=700)) if title else None,
        font=dict(family="Inter", size=13),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=20, r=20, t=50, b=20),
        legend=dict(
            orientation="h", yanchor="bottom", y=-0.25,
            xanchor="center", x=0.5,
            font=dict(size=11),
            bgcolor="rgba(0,0,0,0)"
        ),
        hoverlabel=dict(
            bgcolor="white", font_size=12,
            font_family="Inter", bordercolor="rgba(99,102,241,0.3)"
        ),
        colorway=CHART_COLORS,
    )
    fig.update_xaxes(showgrid=True, gridwidth=1, gridcolor="rgba(128,128,128,0.08)")
    fig.update_yaxes(showgrid=True, gridwidth=1, gridcolor="rgba(128,128,128,0.08)")
    return fig

# --- Sidebar Controls ---
with st.sidebar:
    st.markdown("## ⚙️ Control Panel")
    st.markdown("")
    view_mode = st.radio("Architecture Layer", ["Merged (Lambda)", "Batch Only", "Stream Only"])
    st.divider()
    days_to_filter = st.slider("Historical Range (Days)", 1, 30, 7)
    st.divider()
    st.caption("Big Data Analytics Dashboard · v2.0")

# --- Load Data ---
batch, stream = load_all_data()
if view_mode == "Batch Only": df = batch
elif view_mode == "Stream Only": df = stream
else: df = pd.concat([batch, stream], ignore_index=True)

# --- Header ---
st.title("YouTube Big Data Intelligence")
st.markdown('<p class="subtitle">Real-time analytics across batch & streaming pipelines</p>', unsafe_allow_html=True)

# Global Search Filter
search_query = st.text_input(
    "🔍 Global Video Search",
    placeholder="Type a video title or keyword to filter everything below…",
    help="Filters all metrics and charts below.",
    label_visibility="collapsed"
)

if not df.empty:
    df = df.sort_values('source', ascending=False).drop_duplicates(subset=['title'], keep='first')
    if search_query:
        df = df[df['title'].str.contains(search_query, case=False, na=False)]

    # --- Metrics Section ---
    st.markdown("")
    m1, m2, m3, m4 = st.columns(4, gap="medium")
    m1.metric("Total Views", f"{int(df['views'].sum()):,}")
    m2.metric("Avg Engagement", f"{df['engagement_rate'].mean():.2f}%")
    m3.metric("Video Count", f"{len(df):,}")
    m4.metric("Active Sources", df['source'].nunique())
    st.markdown("")

    # --- Interactive Tabs ---
    t1, t2, t3, t4 = st.tabs(["📊 Performance", "📈 Trends", "🔄 Sources", "📋 Data"])

    with t1:
        col_left, col_right = st.columns([2, 1], gap="medium")
        with col_left:
            fig = px.scatter(
                df, x="views", y="likes", color="category_name",
                size="engagement_rate", hover_name="title",
                size_max=20, opacity=0.85,
                color_discrete_map=CATEGORY_COLOR_MAP,
                category_orders={"category_name": sorted(df['category_name'].unique())},
                labels={"views": "Views", "likes": "Likes", "category_name": "Category"},
                template="plotly_dark",
            )
            fig.update_layout(
                title=dict(text="Engagement Matrix", font=dict(size=18, family="Inter", weight=700)),
                font=dict(family="Inter", size=13),
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                margin=dict(l=40, r=20, t=50, b=160),
                legend=dict(
                    title=dict(text="Category", font=dict(size=11, family="Inter")),
                    orientation="h",
                    yanchor="top", y=-0.18,
                    xanchor="center", x=0.5,
                    font=dict(size=10),
                    itemwidth=30,
                    tracegroupgap=2,
                    bgcolor="rgba(0,0,0,0)",
                ),
                hoverlabel=dict(
                    bgcolor="rgba(30,30,30,0.95)", font_size=12,
                    font_family="Inter", font_color="white",
                    bordercolor="rgba(99,102,241,0.3)"
                ),
                xaxis_title_standoff=20,
            )
            fig.update_xaxes(
                showgrid=True, gridwidth=1, gridcolor="rgba(128,128,128,0.12)",
                title_font=dict(size=12), tickfont=dict(size=10),
            )
            fig.update_yaxes(
                showgrid=True, gridwidth=1, gridcolor="rgba(128,128,128,0.12)",
                title_font=dict(size=12), tickfont=dict(size=10),
            )
            # This loop ensures that even if Plotly's trace naming is inconsistent,
            # the correct color is applied based on the category name.
            for trace in fig.data:
                cat_name = trace.name
                if cat_name in CATEGORY_COLOR_MAP:
                    trace.marker.color = CATEGORY_COLOR_MAP[cat_name]
            st.plotly_chart(fig, use_container_width=True, theme=None)

        with col_right:
            fig_pie = px.pie(
                df, names='tier', hole=0.65,
                color_discrete_sequence=["#6366f1", "#f59e0b", "#94a3b8"],
            )
            apply_modern_layout(fig_pie, "Engagement Tiers")
            fig_pie.update_traces(
                textposition='inside', textinfo='percent+label',
                marker=dict(line=dict(color='white', width=2))
            )
            st.plotly_chart(fig_pie, theme="streamlit", use_container_width=True)

    with t2:
        st.markdown("### 🏆 Top Categories by Volume")
        avg_v = df.groupby("category_name")["views"].sum().sort_values(ascending=True).tail(10)
        fig_bar = px.bar(
            avg_v, orientation='h',
            color_discrete_sequence=["#6366f1"],
        )
        apply_modern_layout(fig_bar)
        fig_bar.update_traces(marker=dict(cornerradius=6))
        fig_bar.update_layout(showlegend=False, yaxis_title=None, xaxis_title="Total Views")
        st.plotly_chart(fig_bar, theme="streamlit", use_container_width=True)

    with t3:
        c_a, c_b = st.columns(2, gap="medium")
        with c_a:
            fig_vol = px.bar(
                df['source'].value_counts().reset_index(),
                x='source', y='count',
                color_discrete_sequence=["#6366f1", "#ec4899"],
            )
            apply_modern_layout(fig_vol, "Data Volume by Source")
            fig_vol.update_traces(marker=dict(cornerradius=6))
            fig_vol.update_layout(showlegend=False, xaxis_title=None, yaxis_title="Videos")
            st.plotly_chart(fig_vol, theme="streamlit", use_container_width=True)
        with c_b:
            fig_eng = px.bar(
                df.groupby('source')['engagement_rate'].mean().reset_index(),
                x='source', y='engagement_rate',
                color_discrete_sequence=["#8b5cf6", "#f59e0b"],
            )
            apply_modern_layout(fig_eng, "Avg Engagement by Source")
            fig_eng.update_traces(marker=dict(cornerradius=6))
            fig_eng.update_layout(showlegend=False, xaxis_title=None, yaxis_title="Engagement %")
            st.plotly_chart(fig_eng, theme="streamlit", use_container_width=True)

    with t4:
        st.dataframe(
            df.sort_values('views', ascending=False),
            use_container_width=True,
            height=500,
            column_config={
                "views": st.column_config.NumberColumn("Views", format="%d"),
                "likes": st.column_config.NumberColumn("Likes", format="%d"),
                "engagement_rate": st.column_config.NumberColumn("Engagement %", format="%.2f%%"),
                "tier": st.column_config.TextColumn("Tier"),
            }
        )

else:
    st.markdown("")
    st.info("⏳ Awaiting data ingestion… Please check your Kafka Producer and `youtube.csv`.")