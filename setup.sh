#!/bin/bash
set -euo pipefail

# Quick setup script for voicecmd

echo "=== VoiceCmd Setup Helper ==="
echo

# Check Python version
PYTHON_VERSION=$(python3 --version | awk '{print $2}')
echo "✓ Python: $PYTHON_VERSION"

# Create venv if it doesn't exist
if [ ! -d ".venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv .venv
    echo "✓ Virtual environment created"
else
    echo "✓ Virtual environment exists"
fi

# Activate and install
source .venv/bin/activate

echo "Installing dependencies..."
pip install -q --upgrade pip
pip install -q -e .

echo "✓ Dependencies installed"
echo

# Check for whisper.cpp
if command -v whisper-cpp &> /dev/null; then
    echo "✓ whisper-cpp found: $(which whisper-cpp)"
else
    echo "⚠ whisper-cpp not found in PATH"
    echo "  Install from: https://github.com/ggerganov/whisper.cpp"
    echo "  Or update config.yaml with full path"
fi

# Check for whisper models
MODEL_PATHS=(
    "$HOME/whisper.cpp/models/ggml-base.bin"
    "./models/ggml-base.bin"
    "/usr/local/share/whisper/models/ggml-base.bin"
)

MODEL_FOUND=0
for MODEL_PATH in "${MODEL_PATHS[@]}"; do
    if [ -f "$MODEL_PATH" ]; then
        echo "✓ Whisper model found: $MODEL_PATH"
        MODEL_FOUND=1
        break
    fi
done

if [ $MODEL_FOUND -eq 0 ]; then
    echo "⚠ Whisper model (ggml-base.bin) not found"
    echo "  Download with: bash ~/whisper.cpp/models/download-ggml-model.sh base"
fi

# Ensure config exists (but keep secrets out of git)
if [ ! -f "config.yaml" ]; then
    if [ -f "config.example.yaml" ]; then
        echo "Creating config.yaml from config.example.yaml..."
        cp -n "config.example.yaml" "config.yaml"
        echo "✓ Created config.yaml (edit it and add your Porcupine API key)"
    else
        echo "⚠ config.yaml not found and config.example.yaml missing"
    fi
else
    echo "✓ config.yaml exists"
fi

# Check config
if [ -f "config.yaml" ]; then
    if grep -q 'porcupine_api_key: ""' config.yaml; then
        echo "⚠ Porcupine API key not set in config.yaml"
        echo "  Get key from: https://console.picovoice.ai/"
    else
        echo "✓ Porcupine API key appears to be set"
    fi
else
    echo "⚠ config.yaml not found"
fi

echo
echo "=== Next Steps ==="
echo "1. Edit config.yaml with your Porcupine API key"
echo "2. Update command paths in config.yaml"
echo "3. Test: voicecmd test --text 'switch to tv'"
echo "4. Run: voicecmd run"
echo
echo "For systemd service setup, see README.md"
