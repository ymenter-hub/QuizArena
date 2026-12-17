#!/usr/bin/env bash
# Renders every docs/uml/src/*.puml to docs/uml/img/*.svg
# Needs: Java 11+ and Graphviz (the "dot" command), plus plantuml.jar (free, see README.md).
# Usage:  ./docs/uml/render.sh            (from the repository root, Git Bash on Windows is fine)
#         PLANTUML_JAR=/path/to/plantuml.jar ./docs/uml/render.sh
set -euo pipefail
cd "$(dirname "$0")"

JAR="${PLANTUML_JAR:-plantuml.jar}"
if [ ! -f "$JAR" ]; then
  echo "plantuml.jar not found. Download it from https://github.com/plantuml/plantuml/releases"
  echo "and put it next to this script (it is git-ignored) or set PLANTUML_JAR=/path/to/plantuml.jar"
  exit 1
fi
command -v java >/dev/null || { echo "Java is not installed (winget install EclipseAdoptium.Temurin.21.JRE)"; exit 1; }
if ! command -v dot >/dev/null; then
  # winget installs Graphviz but does not add it to the PATH, so look in the usual Windows folders.
  for d in "/c/Program Files/Graphviz"*/bin "/c/Program Files (x86)/Graphviz"*/bin "${LOCALAPPDATA:-}/Programs/Graphviz"*/bin; do
    if [ -x "$d/dot.exe" ] || [ -x "$d/dot" ]; then PATH="$PATH:$d"; export PATH; echo "Graphviz found in $d (not on your PATH, used for this run only)"; break; fi
  done
fi
if ! command -v dot >/dev/null; then
  echo "Graphviz (the dot command) was not found."
  echo "Not installed yet:  winget install Graphviz.Graphviz"
  echo "Already installed:  find dot.exe (usually C:\\Program Files\\Graphviz\\bin) and add that folder to the PATH,"
  echo "                    or run:  export PATH=\"\$PATH:/c/Program Files/Graphviz/bin\""
  exit 1
fi

mkdir -p img
java -Djava.awt.headless=true -jar "$JAR" -charset UTF-8 -tsvg -o ../img src/*.puml

# PlantUML draws a syntax error as an image instead of failing, so check for it.
if grep -l -i "syntax error" img/*.svg >/dev/null 2>&1; then
  echo "SYNTAX ERROR in:"; grep -l -i "syntax error" img/*.svg
  exit 1
fi
echo "Rendered $(ls img/*.svg | wc -l) diagrams into docs/uml/img/. Commit the .puml AND the .svg files together."
