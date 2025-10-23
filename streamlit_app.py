"""Streamlit app for interactive copier-server flow matrix visualization."""
import io
from dataclasses import dataclass
from typing import Dict, List

import networkx as nx
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# ---------------------------------------------
# Data model helpers
# ---------------------------------------------

@dataclass
class FlowRecord:
    """Represents a single network flow."""
    Source: str
    Destination: str
    Protocole: str
    Port: int
    Statut: str
    Volume_Mo: float


# Default CSV content for quick start
SAMPLE_CSV = """Source,Destination,Protocole,Port,Statut,Volume_Mo
Copieur01,ServeurFichiers,SMB,445,actif,2350
Copieur02,ServeurImpression,IPP,631,actif,540
Copieur03,ServeurMail,SMTP,25,bloqué,0
Copieur04,ServeurAuthentification,LDAP,389,actif,320
Copieur05,ServeurBackup,FTP,21,actif,150
Copieur06,ServeurFichiers,SMB,445,actif,780
Copieur07,ServeurImpression,LPD,515,actif,260
Copieur08,ServeurMail,IMAP,143,inconnu,12
Copieur09,ServeurDNS,DNS,53,actif,60
Copieur10,ServeurWeb,HTTP,80,actif,110
Copieur11,ServeurWeb,HTTPS,443,actif,95
Copieur12,ServeurSIEM,SYSLOG,514,actif,22
Copieur13,ServeurMail,SMTP,25,bloqué,0
Copieur14,ServeurBackup,SFTP,22,actif,430
Copieur15,ServeurAuthentification,RADIUS,1812,inconnu,5
"""

# Status to color mapping
STATUS_COLORS: Dict[str, str] = {
    "actif": "#2ecc71",  # Green
    "bloqué": "#e74c3c",  # Red
    "inconnu": "#7f8c8d",  # Gray
}


# ---------------------------------------------
# Utility functions
# ---------------------------------------------

def ensure_dataframe(raw_df: pd.DataFrame) -> pd.DataFrame:
    """Ensure dataframe contains required columns with correct types."""
    df = raw_df.copy()
    df.columns = [col.strip() for col in df.columns]
    expected_cols = list(FlowRecord.__annotations__.keys())
    missing = [col for col in expected_cols if col not in df.columns]
    if missing:
        raise ValueError(f"Colonnes manquantes: {missing}")

    # Convert numeric fields safely
    df["Port"] = pd.to_numeric(df["Port"], errors="coerce").fillna(0).astype(int)
    df["Volume_Mo"] = pd.to_numeric(df["Volume_Mo"], errors="coerce").fillna(0.0)
    df["Statut"] = df["Statut"].str.lower()
    return df


def load_dataframe() -> pd.DataFrame:
    """Load dataframe from session state or default sample."""
    if "flow_data" not in st.session_state:
        st.session_state.flow_data = ensure_dataframe(pd.read_csv(io.StringIO(SAMPLE_CSV)))
    return st.session_state.flow_data


def save_dataframe(df: pd.DataFrame) -> None:
    """Persist dataframe to session state."""
    st.session_state.flow_data = ensure_dataframe(df)


# ---------------------------------------------
# Visualization functions
# ---------------------------------------------

def compute_positions(nodes: List[str], layer: int) -> Dict[str, float]:
    """Assign evenly spaced y positions for nodes in a layer."""
    count = len(nodes)
    if count == 0:
        return {}
    spacing = 1 / max(count - 1, 1)
    return {node: idx * spacing for idx, node in enumerate(sorted(nodes))}


def create_network_figure(df: pd.DataFrame) -> go.Figure:
    """Create Plotly figure representing the flows as a bipartite graph."""
    if df.empty:
        return go.Figure()

    # Build graph with NetworkX
    graph = nx.DiGraph()
    for _, row in df.iterrows():
        src = row["Source"]
        dst = row["Destination"]
        status = row["Statut"]
        color = STATUS_COLORS.get(status, "#95a5a6")
        graph.add_node(src, layer=0, color="#3498db")
        graph.add_node(dst, layer=1, color="#9b59b6")
        graph.add_edge(
            src,
            dst,
            protocole=row["Protocole"],
            port=row["Port"],
            status=status,
            color=color,
            volume=row["Volume_Mo"],
        )

    sources = [n for n, data in graph.nodes(data=True) if data["layer"] == 0]
    destinations = [n for n, data in graph.nodes(data=True) if data["layer"] == 1]
    y_positions_src = compute_positions(sources, layer=0)
    y_positions_dst = compute_positions(destinations, layer=1)

    node_x = []
    node_y = []
    node_text = []
    node_color = []
    text_positions = []

    for node, data in graph.nodes(data=True):
        if data["layer"] == 0:
            x = 0
            y = y_positions_src[node]
            text_positions.append("middle right")
        else:
            x = 1
            y = y_positions_dst[node]
            text_positions.append("middle left")
        node_x.append(x)
        node_y.append(y)
        node_text.append(node)
        node_color.append(data["color"])

    edge_traces = []
    for src, dst, data in graph.edges(data=True):
        x0, y0 = 0, y_positions_src[src]
        x1, y1 = 1, y_positions_dst[dst]
        width = max(1.5, 6 * (data["volume"] / (df["Volume_Mo"].max() or 1)))
        edge_trace = go.Scatter(
            x=[x0, x1],
            y=[y0, y1],
            line=dict(width=width, color=data["color"], shape="spline"),
            hoverinfo="text",
            mode="lines",
            text=(
                f"Source: {src}<br>Destination: {dst}<br>Protocole: {data['protocole']}"
                f"<br>Port: {data['port']}<br>Statut: {data['status']}"
                f"<br>Volume: {data['volume']} Mo"
            ),
        )
        edge_traces.append(edge_trace)

    node_trace = go.Scatter(
        x=node_x,
        y=node_y,
        mode="markers+text",
        text=node_text,
        textposition=text_positions,
        marker=dict(size=18, color=node_color, line=dict(width=1, color="#ffffff")),
        hoverinfo="text",
    )

    fig = go.Figure(data=edge_traces + [node_trace])
    fig.update_layout(
        showlegend=True,
        xaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
        yaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
        margin=dict(l=40, r=40, t=40, b=40),
        plot_bgcolor="#ffffff",
    )

    # Add custom legend for statuses
    legend_items = [
        ("actif", "🟢 Flux actif"),
        ("bloqué", "🔴 Flux bloqué"),
        ("inconnu", "⚫ Flux inconnu"),
    ]
    for idx, (status, label) in enumerate(legend_items):
        fig.add_trace(
            go.Scatter(
                x=[None],
                y=[None],
                mode="markers",
                marker=dict(size=14, color=STATUS_COLORS[status]),
                legendgroup=status,
                showlegend=True,
                name=label,
            )
        )

    return fig


# ---------------------------------------------
# Streamlit UI
# ---------------------------------------------

def main() -> None:
    """Render Streamlit layout."""
    st.set_page_config(page_title="Matrice de flux copieurs-serveurs", layout="wide")
    st.title("Matrice de flux copieurs ↔ serveurs")

    st.sidebar.header("Données")
    data_file = st.sidebar.file_uploader(
        "Importer un CSV (colonnes: Source, Destination, Protocole, Port, Statut, Volume_Mo)",
        type=["csv"],
    )

    if data_file is not None:
        uploaded_df = pd.read_csv(data_file)
        save_dataframe(uploaded_df)

    df = load_dataframe()

    st.sidebar.header("Filtres")
    protocols = sorted(df["Protocole"].dropna().unique())
    statuses = sorted(df["Statut"].dropna().unique())

    selected_protocols = st.sidebar.multiselect("Protocole", protocols, default=protocols)
    selected_statuses = st.sidebar.multiselect("Statut", statuses, default=statuses)

    filtered_df = df[df["Protocole"].isin(selected_protocols) & df["Statut"].isin(selected_statuses)]

    st.subheader("Édition des flux")
    edited_df = st.data_editor(
        filtered_df,
        num_rows="dynamic",
        use_container_width=True,
        key="flow_editor",
    )

    if st.button("Enregistrer les modifications"):
        # Merge edited rows back into original dataframe
        merge_cols = ["Source", "Destination", "Protocole", "Port"]
        edited_copy = ensure_dataframe(edited_df)
        combined_df = pd.concat([df, edited_copy], ignore_index=True)
        merged_df = combined_df.drop_duplicates(subset=merge_cols, keep="last")
        save_dataframe(merged_df)
        st.success("Modifications enregistrées. Le graphique a été mis à jour.")
        df = merged_df
        filtered_df = df[df["Protocole"].isin(selected_protocols) & df["Statut"].isin(selected_statuses)]

    st.subheader("Visualisation interactive")
    if filtered_df.empty:
        st.info("Aucun flux ne correspond aux filtres sélectionnés.")
    else:
        fig = create_network_figure(filtered_df)
        st.plotly_chart(fig, use_container_width=True)

    st.sidebar.download_button(
        label="Exporter les flux filtrés (CSV)",
        data=filtered_df.to_csv(index=False).encode("utf-8"),
        file_name="flux_filtrés.csv",
        mime="text/csv",
    )


if __name__ == "__main__":
    main()
