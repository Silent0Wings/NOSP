---
name: plantuml
description: Guide and command reference for rendering, validating, and managing PlantUML diagrams (.puml) using plantuml.jar, Graphviz, CLI options, and VS Code. Only for UML and architecture diagrams (class, sequence, component, state, activity). Not for math, plots, vector fields, graphs of functions or anything interactive (use the jsxgraph skill).
---

# PlantUML Skill

> **Purpose**: Complete guide and CLI reference for rendering, compiling, validating, and automating PlantUML (`.puml`) diagrams into PNG, SVG, PDF, and ASCII formats.

---

## 1. Overview & Setup

PlantUML is distributed as an executable Java archive: **`plantuml.jar`**. There is no standalone `.exe` binary; execution is driven via Java.

### Requirements & Prerequisites
1. **Java Runtime (JRE / JDK)**: `java` must be installed and accessible on `PATH`.
2. **Graphviz**: Required for many diagram types (e.g., class diagrams, component diagrams, state diagrams).
   - On Windows, `dot.exe` must be available.
   - Optional environment variable: Set `GRAPHVIZ_DOT` to the absolute path of `dot.exe` (e.g., `C:\Program Files\Graphviz\bin\dot.exe`).
3. **Downloads & Installation**:
   - Direct JAR: Download latest `plantuml.jar` from [PlantUML Releases](https://plantuml.com/download).
   - Windows via Chocolatey (automatically bundles Graphviz):
     ```bash
     choco install plantuml
     ```

In this repository the jar is `.agents/skills/plantuml/plantuml-mit-1.2026.5.jar`, and `render_diagrams.bat` in the same folder uses it. Wherever this guide says `plantuml.jar`, use that file.

### Testing Installation
Verify Java and Graphviz integration:
```bash
java -jar plantuml.jar -testdot
java -jar plantuml.jar --version
```

---

## 2. Basic Rendering

PlantUML scans input files for `@startXYZ` and `@endXYZ` tags (e.g., `@startuml` / `@enduml`) and generates one image per diagram block found.

```bash
# Render a single diagram (generates diagram.png in the same folder)
java -jar plantuml.jar diagram.puml

# Render multiple specific files
java -jar plantuml.jar file1.puml file2.puml file3.puml
```

---

## 3. Output Directory & Path Behavior

Redirect generated outputs using `-o` (legacy) or `--output-dir` (preferred):

```bash
# Preferred syntax
java -jar plantuml.jar --output-dir ./output diagrams/

# Legacy syntax
java -jar plantuml.jar -o "c:/outputPng" "c:/diagrams"
```

> [!NOTE]
> **Path Resolution Rules:**
> - **Absolute output path** (`-o "C:/dist"`): All generated images are written directly to that single target folder regardless of input nesting.
> - **Relative output path** (`--output-dir ./out`): Output is placed relative to *each input file's location*, preserving nested directory hierarchies.

---

## 4. Output Formats

PNG is the default output format. Specify other formats via `--format <name>` or shorthand format flags:

| Flag | Short Flag | Format | Notes |
|---|---|---|---|
| `--png` | `-f png` | PNG | Default raster format |
| `--svg` | `-f svg` | SVG | Vector format, ideal for documentation / web |
| `--pdf` | `-f pdf` | PDF | Vector PDF document (requires PDF export support) |
| `--eps` | `-f eps` | EPS | Encapsulated PostScript |
| `--txt` | `-f txt` | ASCII Art | Plain ASCII text output |
| `--utxt` | `-f utxt` | Unicode ASCII | High-res Unicode box-drawing character art |
| `--latex` | `-f latex` | LaTeX / TikZ | Integrates with LaTeX documents |
| `--xmi` | `-f xmi` | XMI | Standard UML XML interchange |
| `--html` | `-f html` | HTML | Class diagrams only (alpha) |

**Example:**
```bash
java -jar plantuml.jar --svg --output-dir ./out diagrams/
```

---

## 5. Processing Directories & Wildcards

PlantUML supports recursive directory scanning and glob patterns:

```bash
# Process all diagrams in a directory
java -jar plantuml.jar "c:/diagrams"

# Recursive glob: all .puml files in directory tree
java -jar plantuml.jar "**/*.puml"

# Wildcard across matched folders
java -jar plantuml.jar "modules*/*.puml"
```

### Glob Patterns:
- `*`: Any characters except directory separators (`/` or `\`).
- `?`: Exactly one character.
- `**`: Recursive wildcard traversing directory trees.

---

## 6. Pipe Mode (stdin / stdout)

Use `-p` or `-pipe` to stream source from `stdin` and output binary image data to `stdout` without writing temporary files to disk:

```bash
cat diagram.puml | java -jar plantuml.jar -pipe > diagram.png
cat diagram.puml | java -jar plantuml.jar --svg -pipe > diagram.svg
```

Ideal for CI/CD pipelines, automated documentation builders, and scripting hooks.

---

## 7. CLI Parameters Reference

### Input & Preprocessing
| Flag | Description |
|---|---|
| `-p` / `--pipe` | Read diagram text from stdin, write image to stdout |
| `--config <file>` | Prepend shared configuration file to every diagram |
| `--charset <name>` | Force input file encoding (e.g., `UTF-8`) |
| `-D<VAR>=<val>` / `--define` | Define preprocessing variable |
| `-I<file>` / `--include` | Include external file (CLI equivalent of `!include`) |
| `-S<key>=<val>` / `--skinparam` | Set skinparam value directly from CLI |
| `--theme <name>` | Apply built-in theme (e.g., `plain`, `cerulean`, `materia`) |

### Execution & Concurrency
| Flag | Description |
|---|---|
| `--check-syntax` | Validate diagram syntax only (no images rendered) |
| `--stop-on-error` | Stop execution immediately upon encountering the first error |
| `--check-before-run` | Pre-validate all files; abort immediately if any error exists |
| `--no-error-image` | Suppress generating visual error placeholder images |
| `--threads <n\|auto>` | Multi-threaded rendering (use `auto` for all CPU cores) |
| `--graphviz-timeout <sec>` | Customize timeout duration for Graphviz processes |

### Output Control
| Flag | Description |
|---|---|
| `--output-dir <dir>` | Destination folder for rendered images |
| `--overwrite` | Allow overwriting read-only destination files |
| `--exclude <pattern>` | Exclude files matching pattern |
| `--skip-fresh` | Skip regenerating PNGs if source timestamp/hash is unchanged |
| `--disable-metadata` | Do not embed diagram source code in PNG comment metadata |

### Utility & Server Modes
| Flag | Description |
|---|---|
| `-v` / `--verbose` | Enable verbose logging |
| `--duration` | Print execution timing metrics |
| `--progress-bar` | Display interactive CLI progress bar |
| `--dark-mode` | Render diagrams in dark mode theme |
| `--gui` | Open graphical PlantUML directory viewer |
| `--check-graphviz` | Run diagnostic check on Graphviz installation |
| `--http-server[:<port>]` | Launch local HTTP rendering daemon (default port: 4242) |

---

## 8. Practical Recipes

```bash
# 1. High-speed multi-threaded SVG batch export
java -jar plantuml.jar --svg --threads auto --output-dir ./docs/diagrams/ "src/**/*.puml"

# 2. Fast CI/CD syntax validation gate
java -jar plantuml.jar --check-syntax "doc/repport/diagrams/**/*.puml"

# 3. Dark-mode batch generation
java -jar plantuml.jar --dark-mode --threads auto --output-dir ./out "**/*.puml"

# 4. Extract embedded source code from existing PNG
java -jar plantuml.jar -metadata diagram.png > recovered_diagram.puml

# 5. Start local HTTP preview server on port 8080
java -jar plantuml.jar --http-server:8080
```

---

## 9. VS Code Integration

- **Extension**: `jebbs.plantuml`
- **Settings configuration**:
  - `plantuml.jar`: Path to `plantuml.jar`
  - `plantuml.commandArgs`: CLI flags to include (e.g. `--dark-mode`)
  - `plantuml.graphvizDot`: Path to `dot.exe`
- **Shortcuts**:
  - `Alt + D`: Toggle live diagram preview
  - `Ctrl + Shift + P` -> `PlantUML: Export Current Diagram`: Export active diagram

---

## 10. Process Exit Codes

| Exit Code | Meaning |
|---|---|
| `0` | Success |
| `50` | Input file not found |
| `100` | No `@startXYZ` diagram blocks found in target files |
| `200` | One or more diagrams failed syntax validation |

## Examples

One `.puml` per common diagram type. Start from the nearest one instead of writing the syntax from memory.

```bash
node "<skills root>/skill-examples/scripts/lookup-example.cjs" plantuml search "<what you are doing>"
node "<skills root>/skill-examples/scripts/lookup-example.cjs" plantuml get <label>
```

Available: `class-domain-model`, `component-plugin-graph`, `sequence-login`, `state-lifecycle`. Adapt the closest one; do not paste it. Details: the `skill-examples` skill.
