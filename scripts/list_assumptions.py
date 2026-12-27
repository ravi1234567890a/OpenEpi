"""Write docs/ASSUMPTIONS.md: every disease value in the catalogue that no source supports."""

from pathlib import Path

from epiloom.diseases.catalog import assumption_report

OUT = Path(__file__).resolve().parents[1] / "docs/ASSUMPTIONS.md"

if __name__ == "__main__":
    OUT.write_text(assumption_report())
    print(f"Wrote {OUT}")
