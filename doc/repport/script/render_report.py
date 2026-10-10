"""
Render Report Script: Compiles PlantUML diagrams and builds doc/repport/repport_1.pdf.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
REPPORT_DIR = SCRIPT_DIR.parent
ROOT = REPPORT_DIR.parents[1]
DIAGRAMS_DIR = REPPORT_DIR / "diagrams"
JAR_PATH = ROOT / ".agents" / "skills" / "plantuml" / "plantuml-mit-1.2026.5.jar"
TEX_FILE = REPPORT_DIR / "repport_1.tex"
PDF_FILE = REPPORT_DIR / "repport_1.pdf"

def render_plantuml(force: bool = False):
    print("=== Step 1: Checking PlantUML Diagrams ===")
    pngs = list(DIAGRAMS_DIR.glob("*.png"))
    if not force and len(pngs) >= 15:
        print(f"Found {len(pngs)} rendered PNG diagrams in {DIAGRAMS_DIR}. Skipping re-render (use --force to re-generate).")
        return

    print("Generating and rendering diagrams...")
    gen_script = SCRIPT_DIR / "generate_diagrams.py"
    if gen_script.is_file():
        subprocess.run([sys.executable, str(gen_script)], check=True)
    else:
        pumls = list(DIAGRAMS_DIR.glob("*.puml"))
        if pumls and JAR_PATH.is_file():
            cmd = ["java", "-jar", str(JAR_PATH), "-png", "--threads", "auto", *[str(p) for p in pumls]]
            subprocess.run(cmd, check=True)
    print("PlantUML rendering complete.")

def compile_latex():
    print("\n=== Step 2: Compiling LaTeX Document (repport_1.tex -> repport_1.pdf) ===")
    miktex_path = Path(r"C:\Users\silent\AppData\Local\Programs\MiKTeX\miktex\bin\x64\pdflatex.exe")
    if miktex_path.is_file():
        pdflatex = str(miktex_path)
    else:
        pdflatex = shutil.which("pdflatex")
    if not pdflatex:
        print("[ERROR] pdflatex not found in PATH or MiKTeX!")
        sys.exit(1)

    print(f"Using pdflatex: {pdflatex}")
    # Compile twice for table of contents and cross-references
    for run in [1, 2]:
        print(f"--- Running pdflatex (Pass {run}/2) ---")
        cmd = [pdflatex, "-interaction=nonstopmode", "-halt-on-error", str(TEX_FILE.name)]
        res = subprocess.run(cmd, cwd=str(REPPORT_DIR), capture_output=True, text=True)
        if res.returncode != 0:
            print("[ERROR] pdflatex failed:")
            print(res.stdout[-2000:])
            print(res.stderr)
            sys.exit(res.returncode)

    if PDF_FILE.is_file():
        print(f"\n[SUCCESS] PDF generated successfully: {PDF_FILE}")
        print(f"File size: {PDF_FILE.stat().st_size / 1024:.1f} KB")
    else:
        print("[ERROR] PDF was not generated.")
        sys.exit(1)

def main():
    force = "--force" in sys.argv or "--force-diagrams" in sys.argv
    render_plantuml(force=force)
    compile_latex()

if __name__ == "__main__":
    main()
