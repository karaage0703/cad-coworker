#!/bin/sh
set -eu

if ! command -v uv >/dev/null 2>&1; then
    echo "error: uv is required: https://docs.astral.sh/uv/getting-started/installation/" >&2
    exit 1
fi

os=$(uname -s)
case "$os" in
    Darwin)
        if ! xcode-select -p >/dev/null 2>&1; then
            echo "error: Xcode Command Line Tools are required. Run: xcode-select --install" >&2
            exit 1
        fi
        install_hint="brew install cmake swig"
        ;;
    Linux)
        install_hint="sudo apt-get install -y build-essential cmake swig"
        ;;
    *)
        install_hint="install a C/C++ compiler, CMake, and SWIG"
        ;;
esac

for tool in cmake swig; do
    if ! command -v "$tool" >/dev/null 2>&1; then
        echo "error: $tool is required to build nlopt 2.6.2." >&2
        echo "Install the build dependencies with: $install_hint" >&2
        exit 1
    fi
done

# nlopt 2.6.2 still uses pre-3.5 CMake compatibility declarations. This keeps
# it buildable with CMake 4 while preserving the version required on ARM64 Linux.
export CMAKE_POLICY_VERSION_MINIMUM=3.5

uv sync "$@"
uv run python -c "import cadquery as cq; import nlopt; print(f'CadQuery {cq.__version__} / nlopt {nlopt.__version__}')"
