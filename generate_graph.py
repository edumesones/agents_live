"""Generate LangGraph visualization"""

from inventory_agent import graph

# Generate graph visualization using Mermaid
try:
    # Try to save as PNG (requires graphviz)
    png_data = graph.get_graph().draw_mermaid_png()
    with open("graph.png", "wb") as f:
        f.write(png_data)
    print("Graph saved as graph.png")
except Exception as e:
    print(f"Could not generate PNG: {e}")
    # Fallback: save Mermaid diagram as text
    mermaid = graph.get_graph().draw_mermaid()
    with open("graph.mmd", "w") as f:
        f.write(mermaid)
    print("Mermaid diagram saved as graph.mmd")
    print("\nMermaid Diagram:")
    print(mermaid)
