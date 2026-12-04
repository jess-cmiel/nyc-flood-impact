from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import nbformat
import pytest
from nbclient import NotebookClient

ROOT = Path(__file__).resolve().parents[1]
HTML_PATH = ROOT / "outputs" / "viz" / "flood_susceptibility_preview.html"
NB_PATH = ROOT / "notebooks" / "inspect_susceptibility.ipynb"


@pytest.fixture(scope="module")
def preview_html() -> Path:
    cmd = ["make", "preview-map"]
    proc = subprocess.run(
        cmd, cwd=ROOT, capture_output=True, text=True, check=False
    )
    assert proc.returncode == 0, proc.stdout + "\n" + proc.stderr
    assert HTML_PATH.exists(), HTML_PATH
    return HTML_PATH


def test_preview_map_html_exists_and_has_layers(preview_html: Path):
    text = preview_html.read_text(encoding="utf-8")
    assert preview_html.stat().st_size > 10_000
    assert "<html" in text.lower()
    for layer in [
        "Flood Depth Raster (hmax)",
        "NYC Census Tract Susceptibility",
        "Exposed Subway Entrances",
        "Critical Facilities",
    ]:
        assert layer in text
    assert "Flood depth hmax [m]" in text
    assert "Exposure tiers" in text


def test_preview_map_contains_nyc_bounds(preview_html: Path):
    text = preview_html.read_text(encoding="utf-8")
    # Ensure rendered map contains NYC-ish lat/lon literals
    # (roughly around lower Manhattan / Brooklyn waterfront)
    lats = [float(x) for x in re.findall(r"\b40\.\d+\b", text)]
    lons = [float(x) for x in re.findall(r"-7[34]\.\d+\b", text)]
    assert lats, "No NYC latitude values found in HTML"
    assert lons, "No NYC longitude values found in HTML"
    assert any(40.5 <= lat <= 41.0 for lat in lats)
    assert any(-74.3 <= lon <= -73.6 for lon in lons)


def test_notebook_executes_without_errors():
    assert NB_PATH.exists(), NB_PATH
    nb = nbformat.read(NB_PATH, as_version=4)
    client = NotebookClient(nb, timeout=300, kernel_name="python3")
    executed = client.execute(cwd=str(ROOT))
    for cell in executed["cells"]:
        outputs = cell.get("outputs", [])
        errs = [o for o in outputs if o.get("output_type") == "error"]
        assert not errs, f"Notebook cell error: {errs}"
