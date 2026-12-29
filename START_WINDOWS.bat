@echo off
title RoadMesh - Rural Road Safety Prototype
echo ============================================================
echo   RoadMesh - Semantic Cooperative Edge Intelligence
echo   Simulation Mode (Windows 10/11)
echo ============================================================
echo.
if not exist "results\benchmark_summary.json" (
    echo Running initial benchmark suite to populate dashboard charts...
    python experiments\run_benchmarks.py
    echo.
)
echo Starting RoadMesh dashboard at http://127.0.0.1:8000
start http://127.0.0.1:8000
python main.py
pause
