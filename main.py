"""RoadMesh launcher — starts the local FastAPI dashboard server."""

import uvicorn


if __name__ == "__main__":
    print("=" * 62)
    print("  RoadMesh — Semantic Cooperative Edge Intelligence")
    print("  Local Simulation & Research Dashboard")
    print("  URL: http://127.0.0.1:8000")
    print("=" * 62)
    uvicorn.run("src.api.app:app", host="127.0.0.1", port=8000, reload=False)
