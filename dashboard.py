import streamlit as st
from streamlit.components.v1 import html as st_html
import firebase_admin
from firebase_admin import credentials, firestore
import pandas as pd
import plotly.graph_objects as go
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

LOCAL_TZ = ZoneInfo("America/Sao_Paulo")

# ==============================
# Configuração da página
# ==============================
st.set_page_config(
    page_title="LoRa IoT Dashboard",
    page_icon="📡",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ==============================
# CSS customizado
# ==============================
st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700&display=swap');
    html, body, [class*="st-"] { font-family: 'Inter', sans-serif; }
    .main { background-color: #0e1117; }

    .sensor-card {
        background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%);
        border-radius: 16px;
        padding: 24px;
        text-align: center;
        border: 1px solid #2a2a4a;
        box-shadow: 0 4px 20px rgba(0,0,0,0.3);
    }
    .sensor-card h3 {
        color: #8892b0;
        font-size: 14px;
        text-transform: uppercase;
        letter-spacing: 2px;
        margin-bottom: 8px;
    }
    .sensor-card .value {
        font-size: 48px;
        font-weight: 700;
        margin: 8px 0;
    }
    .sensor-card .unit {
        color: #8892b0;
        font-size: 18px;
        font-weight: 400;
    }
    .sensor-card .timestamp {
        color: #5a6178;
        font-size: 12px;
        margin-top: 8px;
    }
    .ph-value { color: #64ffda; }
    .temp-value { color: #ff6b6b; }

    .status-badge {
        display: inline-block;
        padding: 4px 12px;
        border-radius: 20px;
        font-size: 12px;
        font-weight: 600;
        margin-top: 8px;
    }
    .status-normal { background: #1b4332; color: #52b788; }
    .status-warning { background: #5c4813; color: #f0c040; }
    .status-danger { background: #4a1520; color: #ff6b6b; }

    .report-header {
        background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%);
        border-radius: 12px;
        padding: 16px 24px;
        margin-bottom: 16px;
        border: 1px solid #2a2a4a;
    }

    div[data-testid="stMetric"] {
        background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%);
        border: 1px solid #2a2a4a;
        border-radius: 12px;
        padding: 16px;
    }
</style>
""", unsafe_allow_html=True)


# ==============================
# Firebase (cached)
# ==============================
@st.cache_resource
def get_db():
    if not firebase_admin._apps:
        cred = credentials.Certificate(
            "loradashboard-1b634-firebase-adminsdk-fbsvc-ffba709644.json"
        )
        firebase_admin.initialize_app(cred)
    return firestore.client()


def get_current_value(db, sensor_doc):
    doc = db.collection("sensores").document(sensor_doc).get()
    if doc.exists:
        data = doc.to_dict()
        ts = data.get("timestamp")
        if ts:
            ts = ts.astimezone(LOCAL_TZ)
        return data.get("valor"), ts
    return None, None


def get_readings(db, sensor_doc, hours=48):
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    readings = (
        db.collection("sensores")
        .document(sensor_doc)
        .collection("leituras")
        .where(filter=firestore.FieldFilter("timestamp", ">=", cutoff))
        .order_by("timestamp")
        .stream()
    )
    data = []
    for doc in readings:
        d = doc.to_dict()
        ts = d.get("timestamp")
        if ts:
            ts = ts.astimezone(LOCAL_TZ)
            data.append({"valor": d["valor"], "timestamp": ts})
    df = pd.DataFrame(data)
    if not df.empty:
        df["timestamp"] = pd.to_datetime(df["timestamp"]).dt.tz_localize(None)
    return df


def ph_status(val):
    if val is None:
        return "—", "status-warning"
    if 6.5 <= val <= 7.5:
        return "Normal", "status-normal"
    if 6.0 <= val <= 8.0:
        return "Atenção", "status-warning"
    return "Crítico", "status-danger"


def temp_status(val):
    if val is None:
        return "—", "status-warning"
    if 20 <= val <= 30:
        return "Normal", "status-normal"
    if 15 <= val <= 35:
        return "Atenção", "status-warning"
    return "Crítico", "status-danger"


def build_report(df, freq, label):
    if df.empty:
        return pd.DataFrame()
    df = df.copy()
    df["periodo"] = df["timestamp"].dt.floor(freq)
    report = df.groupby("periodo")["valor"].agg(
        Média="mean", Mínimo="min", Máximo="max", Leituras="count"
    ).reset_index()
    report["periodo"] = report["periodo"].dt.strftime(
        "%d/%m/%Y %H:%M" if freq == "h" else "%d/%m/%Y"
    )
    report = report.rename(columns={"periodo": label})
    report["Média"] = report["Média"].round(2)
    report["Mínimo"] = report["Mínimo"].round(2)
    report["Máximo"] = report["Máximo"].round(2)
    return report.sort_values(label, ascending=False)


# ==============================
# Sidebar
# ==============================
with st.sidebar:
    st.markdown("# 📡 LoRa Dashboard")
    st.markdown("---")
    st.markdown("### Configurações")
    hours = st.slider("Período de histórico (horas)", 1, 168, 24)
    auto_refresh = st.checkbox("Auto-refresh (30s)", value=True)
    if st.button("🔄 Atualizar agora", use_container_width=True):
        st.cache_resource.clear()
        st.rerun()
    st.markdown("---")
    st.markdown(
        "<div style='color:#5a6178;font-size:12px;text-align:center;'>"
        "Sistema de Monitoramento IoT<br>LoRa SX127x + Firebase"
        "</div>",
        unsafe_allow_html=True,
    )

# ==============================
# Dados
# ==============================
db = get_db()

ph_val, ph_ts = get_current_value(db, "sensorPH")
temp_val, temp_ts = get_current_value(db, "sensorTemperatura")

df_ph = get_readings(db, "sensorPH", hours)
df_temp = get_readings(db, "sensorTemperatura", hours)

# ==============================
# Header
# ==============================
st.markdown(
    "<h1 style='text-align:center;background:linear-gradient(90deg,#64ffda,#ff6b6b);"
    "-webkit-background-clip:text;-webkit-text-fill-color:transparent;"
    "font-size:36px;margin-bottom:0;'>LoRa IoT Dashboard</h1>"
    "<p style='text-align:center;color:#5a6178;margin-top:4px;'>"
    "Monitoramento em tempo real — pH & Temperatura</p>",
    unsafe_allow_html=True,
)

# ==============================
# Cards dos sensores
# ==============================
col1, col2 = st.columns(2)

with col1:
    ph_stat, ph_class = ph_status(ph_val)
    ph_display = f"{ph_val:.2f}" if ph_val is not None else "—"
    ph_time = ph_ts.strftime("%d/%m/%Y %H:%M:%S") if ph_ts else "—"
    st.markdown(f"""
    <div class="sensor-card">
        <h3>🧪 Sensor pH</h3>
        <div class="value ph-value">{ph_display} <span class="unit">pH</span></div>
        <span class="status-badge {ph_class}">{ph_stat}</span>
        <div class="timestamp">Última leitura: {ph_time}</div>
    </div>
    """, unsafe_allow_html=True)

with col2:
    t_stat, t_class = temp_status(temp_val)
    temp_display = f"{temp_val:.1f}" if temp_val is not None else "—"
    temp_time = temp_ts.strftime("%d/%m/%Y %H:%M:%S") if temp_ts else "—"
    st.markdown(f"""
    <div class="sensor-card">
        <h3>🌡️ Sensor Temperatura</h3>
        <div class="value temp-value">{temp_display} <span class="unit">°C</span></div>
        <span class="status-badge {t_class}">{t_stat}</span>
        <div class="timestamp">Última leitura: {temp_time}</div>
    </div>
    """, unsafe_allow_html=True)

st.markdown("<br>", unsafe_allow_html=True)

# ==============================
# Gráficos de histórico
# ==============================
st.markdown("## 📈 Histórico de Leituras")

tab_ph, tab_temp, tab_combined = st.tabs(["pH", "Temperatura", "Combinado"])

with tab_ph:
    if not df_ph.empty:
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=df_ph["timestamp"], y=df_ph["valor"],
            mode="lines+markers",
            name="pH",
            line=dict(color="#64ffda", width=2),
            marker=dict(size=5),
            fill="tozeroy",
            fillcolor="rgba(100,255,218,0.08)",
        ))
        # Faixas de referência
        fig.add_hline(y=6.5, line_dash="dash", line_color="#52b788",
                      annotation_text="pH mín ideal (6.5)")
        fig.add_hline(y=7.5, line_dash="dash", line_color="#52b788",
                      annotation_text="pH máx ideal (7.5)")
        fig.update_layout(
            template="plotly_dark",
            paper_bgcolor="#0e1117",
            plot_bgcolor="#0e1117",
            height=400,
            margin=dict(l=20, r=20, t=40, b=20),
            yaxis_title="pH",
            xaxis_title="",
        )
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("Nenhum dado de pH no período selecionado.")

with tab_temp:
    if not df_temp.empty:
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=df_temp["timestamp"], y=df_temp["valor"],
            mode="lines+markers",
            name="Temperatura",
            line=dict(color="#ff6b6b", width=2),
            marker=dict(size=5),
            fill="tozeroy",
            fillcolor="rgba(255,107,107,0.08)",
        ))
        fig.add_hline(y=20, line_dash="dash", line_color="#52b788",
                      annotation_text="Temp mín ideal (20°C)")
        fig.add_hline(y=30, line_dash="dash", line_color="#52b788",
                      annotation_text="Temp máx ideal (30°C)")
        fig.update_layout(
            template="plotly_dark",
            paper_bgcolor="#0e1117",
            plot_bgcolor="#0e1117",
            height=400,
            margin=dict(l=20, r=20, t=40, b=20),
            yaxis_title="Temperatura (°C)",
            xaxis_title="",
        )
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("Nenhum dado de temperatura no período selecionado.")

with tab_combined:
    if not df_ph.empty and not df_temp.empty:
        from plotly.subplots import make_subplots
        fig = make_subplots(
            rows=2, cols=1, shared_xaxes=True,
            vertical_spacing=0.08,
            subplot_titles=("pH", "Temperatura (°C)"),
        )
        fig.add_trace(go.Scatter(
            x=df_ph["timestamp"], y=df_ph["valor"],
            mode="lines+markers", name="pH",
            line=dict(color="#64ffda", width=2), marker=dict(size=4),
        ), row=1, col=1)
        fig.add_trace(go.Scatter(
            x=df_temp["timestamp"], y=df_temp["valor"],
            mode="lines+markers", name="Temperatura",
            line=dict(color="#ff6b6b", width=2), marker=dict(size=4),
        ), row=2, col=1)
        fig.update_layout(
            template="plotly_dark",
            paper_bgcolor="#0e1117",
            plot_bgcolor="#0e1117",
            height=600,
            margin=dict(l=20, r=20, t=40, b=20),
            showlegend=False,
        )
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("Dados insuficientes para o gráfico combinado.")

# ==============================
# Estatísticas resumo
# ==============================
st.markdown("## 📊 Estatísticas do Período")
col1, col2, col3, col4 = st.columns(4)

with col1:
    val = f"{df_ph['valor'].mean():.2f}" if not df_ph.empty else "—"
    st.metric("pH Médio", val)
with col2:
    val = f"{df_ph['valor'].std():.3f}" if not df_ph.empty and len(df_ph) > 1 else "—"
    st.metric("pH Desvio Padrão", val)
with col3:
    val = f"{df_temp['valor'].mean():.1f} °C" if not df_temp.empty else "—"
    st.metric("Temp Média", val)
with col4:
    val = f"{df_temp['valor'].std():.2f} °C" if not df_temp.empty and len(df_temp) > 1 else "—"
    st.metric("Temp Desvio Padrão", val)

# ==============================
# Relatórios
# ==============================
st.markdown("## 📋 Relatórios")
tab_hourly, tab_daily = st.tabs(["⏰ Por Hora", "📅 Por Dia"])

with tab_hourly:
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("#### 🧪 pH — Relatório por Hora")
        report = build_report(df_ph, "h", "Hora")
        if not report.empty:
            st.dataframe(report, width="stretch", hide_index=True)
        else:
            st.info("Sem dados para gerar relatório.")
    with c2:
        st.markdown("#### 🌡️ Temperatura — Relatório por Hora")
        report = build_report(df_temp, "h", "Hora")
        if not report.empty:
            st.dataframe(report, width="stretch", hide_index=True)
        else:
            st.info("Sem dados para gerar relatório.")

with tab_daily:
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("#### 🧪 pH — Relatório por Dia")
        report = build_report(df_ph, "D", "Dia")
        if not report.empty:
            st.dataframe(report, width="stretch", hide_index=True)
        else:
            st.info("Sem dados para gerar relatório.")
    with c2:
        st.markdown("#### 🌡️ Temperatura — Relatório por Dia")
        report = build_report(df_temp, "D", "Dia")
        if not report.empty:
            st.dataframe(report, width="stretch", hide_index=True)
        else:
            st.info("Sem dados para gerar relatório.")

# ==============================
# Indicadores de distribuição
# ==============================
st.markdown("## 🎯 Distribuição dos Valores")
col1, col2 = st.columns(2)

with col1:
    if not df_ph.empty:
        fig = go.Figure(data=[go.Histogram(
            x=df_ph["valor"], nbinsx=20,
            marker_color="#64ffda", opacity=0.8,
        )])
        fig.update_layout(
            template="plotly_dark",
            paper_bgcolor="#0e1117",
            plot_bgcolor="#0e1117",
            height=300,
            margin=dict(l=20, r=20, t=30, b=20),
            xaxis_title="pH",
            yaxis_title="Frequência",
            title="Distribuição pH",
        )
        st.plotly_chart(fig, use_container_width=True)

with col2:
    if not df_temp.empty:
        fig = go.Figure(data=[go.Histogram(
            x=df_temp["valor"], nbinsx=20,
            marker_color="#ff6b6b", opacity=0.8,
        )])
        fig.update_layout(
            template="plotly_dark",
            paper_bgcolor="#0e1117",
            plot_bgcolor="#0e1117",
            height=300,
            margin=dict(l=20, r=20, t=30, b=20),
            xaxis_title="Temperatura (°C)",
            yaxis_title="Frequência",
            title="Distribuição Temperatura",
        )
        st.plotly_chart(fig, use_container_width=True)

# ==============================
# Footer
# ==============================
st.markdown("---")
total_ph = len(df_ph) if not df_ph.empty else 0
total_temp = len(df_temp) if not df_temp.empty else 0
st.markdown(
    f"<div style='text-align:center;color:#5a6178;font-size:12px;'>"
    f"📡 LoRa IoT Dashboard | {total_ph + total_temp} leituras no período | "
    f"Última atualização: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}"
    f"</div>",
    unsafe_allow_html=True,
)

# ==============================
# Auto-refresh via JavaScript
# ==============================
if auto_refresh:
    st_html(
        "<script>setTimeout(function(){window.parent.location.reload()}, 30000)</script>",
        height=0,
    )
