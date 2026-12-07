"""Documentation coverage of the dbt models.

Compares the columns that exist in the warehouse (catalog.json) with the columns
that have a description (manifest.json). Run after `dbt docs generate`.

Usage (from the repository root):
    python scripts/check_docs_coverage.py
    python scripts/check_docs_coverage.py --layer marts --fail-under 100
"""

import argparse
import json
import sys
from pathlib import Path

DEFAULT_TARGET = Path("olist_delivery_analytics/target")


def load_json(path: Path) -> dict:
    if not path.exists():
        sys.exit(f"{path} not found. Run `dbt docs generate` first.")
    return json.loads(path.read_text(encoding="utf-8"))


def model_coverage(manifest: dict, catalog: dict, layer: str | None) -> list[dict]:
    """One row per model: columns in the warehouse vs. columns with a description."""
    rows = []
    for unique_id, node in manifest["nodes"].items():
        if node["resource_type"] != "model":
            continue
        model_layer = node["fqn"][1] if len(node["fqn"]) > 2 else ""
        if layer and model_layer != layer:
            continue

        # o catálogo traz as colunas reais da tabela; o manifest, as que têm descrição no YAML
        warehouse_columns = {c.lower() for c in catalog["nodes"].get(unique_id, {}).get("columns", {})}
        documented = {
            name.lower()
            for name, column in node["columns"].items()
            if column.get("description", "").strip()
        }
        rows.append(
            {
                "model": node["name"],
                "layer": model_layer,
                "has_description": bool(node["description"].strip()),
                "columns": len(warehouse_columns),
                "documented": len(warehouse_columns & documented),
                "missing": sorted(warehouse_columns - documented),
            }
        )
    return sorted(rows, key=lambda r: (r["layer"], r["model"]))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--target", type=Path, default=DEFAULT_TARGET, help="dbt target folder")
    parser.add_argument("--layer", help="only one layer: staging, intermediate or marts")
    parser.add_argument("--fail-under", type=float, default=0, help="exit 1 if column coverage is lower (%%)")
    args = parser.parse_args()

    manifest = load_json(args.target / "manifest.json")
    catalog = load_json(args.target / "catalog.json")
    rows = model_coverage(manifest, catalog, args.layer)
    if not rows:
        sys.exit("No models found. Check --layer.")

    print(f"{'model':45} {'layer':13} {'desc':5} {'columns':>9}")
    for r in rows:
        print(f"{r['model']:45} {r['layer']:13} {'yes' if r['has_description'] else 'NO':5} {r['documented']:>4}/{r['columns']:<4}")
        if r["missing"]:
            print(f"{'':45} missing: {', '.join(r['missing'])}")

    total = sum(r["columns"] for r in rows)
    documented = sum(r["documented"] for r in rows)
    coverage = 100 * documented / total if total else 100
    print(f"\nColumn coverage: {documented}/{total} = {coverage:.1f}%")

    if coverage < args.fail_under:
        print(f"Below the minimum of {args.fail_under:.0f}%.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())