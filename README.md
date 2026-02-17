# VoiceCmd - Offline Voice Command System

Always-on, offline voice command system for Linux with wake word detection, speech-to-text, and safe command execution.

## Features

- **Offline**: No cloud APIs, all processing runs locally
- **Always-on**: Low-impact background service with wake word detection
- **Safe**: Allowlist-only command execution, never runs arbitrary text
- **Gaming-friendly**: Runs at low priority (Nice=10) with minimal CPU when idle
- **Configurable**: YAML-based configuration for easy customization
- **Idempotent**: Clean start/stop/restart behavior

## Architecture

```
Microphone → Wake Word (Porcupine) → Record Audio → STT (whisper.cpp) → Phrase Matching → Command Execution
```

## Prerequisites

- **Python 3.10+**
- **PulseAudio or PipeWire** (standard on most Linux desktops)
- **whisper.cpp** (for speech-to-text)
- **Porcupine API key** (free from Picovoice)

## Git / Secrets Safety (Read This First)

- **Do not commit `config.yaml`**: it contains your Porcupine access key and usually local command paths. This repo ignores it via `.gitignore`.
- **Use the template**: copy `config.example.yaml` → `config.yaml`, then edit locally.
- **If you accidentally committed a key**: rotate it in the Picovoice console and rewrite history before pushing.

## Installation

### 1. Install whisper.cpp

```bash
# Clone and build whisper.cpp
git clone https://github.com/ggerganov/whisper.cpp.git ~/whisper.cpp
cd ~/whisper.cpp
make

# Download a model (base recommended for balance of speed/accuracy)
bash ./models/download-ggml-model.sh base

# Add to PATH or note the full path
sudo ln -s ~/whisper.cpp/main /usr/local/bin/whisper-cpp
```

### 2. Get Porcupine API Key

1. Sign up at https://console.picovoice.ai/ (free tier available)
2. Create an access key
3. Note the key for configuration

### 3. Install voicecmd

```bash
cd /path/to/kawelexa

# Create virtual environment
python3 -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -e .
# Or: pip install -r requirements.txt
```

### 4. Configure

Create your local config (not committed):

```bash
cp config.example.yaml config.yaml
```

Then edit `config.yaml`:

```yaml
wake_word:
  porcupine_api_key: "YOUR_API_KEY_HERE"  # Paste your Porcupine key

stt:
  whisper_executable: "whisper-cli"  # Or full path: $HOME/whisper.cpp/build/bin/whisper-cli
  whisper_model: "small.en"  # Recommended for English command phrases
  beam_size: 5
  best_of: 5

# Adjust command paths as needed
commands:
  switch_to_tv:
    command: ["/usr/local/bin/switch-display", "tv"]
  # ... etc
```

### 5. Create Command Wrappers

Create placeholder scripts (or use your existing tools):

```bash
# Example: /usr/local/bin/switch-display
sudo tee /usr/local/bin/switch-display >/dev/null <<'EOF'
#!/bin/bash
case "$1" in
  tv)
    # Your TV toggle logic here (e.g., call tv-toggle script)
    echo "Switching to TV"
    ;;
  pc)
    # Your PC monitor logic here
    echo "Switching to PC"
    ;;
esac
EOF

sudo chmod +x /usr/local/bin/switch-display

# Example: /usr/local/bin/desk-light
sudo tee /usr/local/bin/desk-light >/dev/null <<'EOF'
#!/bin/bash
case "$1" in
  on)
    # Your light on logic (e.g., hue.py desk on)
    echo "Desk light on"
    ;;
  off)
    # Your light off logic
    echo "Desk light off"
    ;;
  color)
    # Your color change logic
    echo "Changing desk light color"
    ;;
esac
EOF

sudo chmod +x /usr/local/bin/desk-light
```

## Usage

### Test Mode (Dry-run)

Test phrase matching without audio:

```bash
voicecmd test --text "switch to tv"
# Output:
# Input:      'switch to tv'
# Normalized: 'switch to tv'
# Match:      switch_to_tv
# Command:    /usr/local/bin/switch-display tv
# Cooldown:   2s
```

### List Commands

Show all configured phrases:

```bash
voicecmd list
# Output:
# Configured commands (5):
#
# [switch_to_tv]
#   Command:  /usr/local/bin/switch-display tv
#   Phrases:  switch to tv, tv mode, switch to television
#   Cooldown: 2s
# ...
```

### Run Service (Foreground)

```bash
voicecmd run

# Or with custom config:
voicecmd run --config /path/to/config.yaml
```

The service will:
1. Initialize wake word detection (listens for "computer")
2. When wake word detected, record 2.5 seconds of audio
3. Transcribe audio with whisper.cpp
4. Match phrase to configured command
5. Execute command if matched and not in cooldown

### Stop Service

Press `Ctrl+C` or send `SIGTERM` signal.

## Systemd Service (Always-on)

### 1. Prepare Logging Directory

```bash
sudo mkdir -p /var/log/voicecmd
sudo chown $USER:$USER /var/log/voicecmd
```

Update `config.yaml`:

```yaml
logging:
  file: "/var/log/voicecmd/voicecmd.log"
```

### 2. Install Service

```bash
mkdir -p ~/.config/systemd/user
cp systemd/voicecmd.service ~/.config/systemd/user/

# Edit service file to match your paths
nano ~/.config/systemd/user/voicecmd.service
# Update ExecStart, WorkingDirectory as needed
```

### 3. Enable and Start

```bash
systemctl --user daemon-reload
systemctl --user enable voicecmd
systemctl --user start voicecmd
```

### 4. Check Status

```bash
# View status
systemctl --user status voicecmd

# View logs
journalctl --user -u voicecmd -f

# Or direct log file
tail -f /var/log/voicecmd/voicecmd.log
```

### 5. Stop/Restart

```bash
systemctl --user stop voicecmd
systemctl --user restart voicecmd
```

## Troubleshooting

### Microphone Permissions

If you get audio device errors:

```bash
# Check audio devices
python3 -c "import sounddevice as sd; print(sd.query_devices())"

# Ensure user is in audio group (may require logout)
sudo usermod -a -G audio $USER
```

### Wake Word Not Detecting

- Check Porcupine API key is correct
- Increase sensitivity in config: `wake_word.sensitivity: 0.7`
- Speak clearly and closer to microphone
- Check logs for detection events: `journalctl --user -u voicecmd -f`

### Invalid sample rate / PortAudio ALSA errors

If you see `Invalid sample rate [PaErrorCode -9997]`, your current default input
device can’t be opened at 16kHz (required by Porcupine).

1. List devices and find one with `OK_16k=True`:

```bash
voicecmd devices
```

2. Set `wake_word.input_device` (and usually `audio.input_device`) in
`config.yaml` to that device index, or try `"pulse"`:

```yaml
wake_word:
  input_device: "pulse"
audio:
  input_device: "pulse"
```

### whisper.cpp Not Found

```bash
# Check if whisper-cpp is in PATH
which whisper-cpp

# If not, use full path in config.yaml:
stt:
  whisper_executable: "$HOME/whisper.cpp/main"
```

### Commands Not Executing

1. Test phrase matching:
   ```bash
   voicecmd test --text "your phrase here"
   ```

2. Check command paths exist:
   ```bash
   ls -l /usr/local/bin/switch-display
   ls -l /usr/local/bin/desk-light
   ```

3. Test commands manually:
   ```bash
   /usr/local/bin/switch-display tv
   ```

4. Check logs for execution errors:
   ```bash
   tail -f /var/log/voicecmd/voicecmd.log
   ```

### High CPU Usage

- Ensure service is running with Nice=10 (check systemd service file)
- Consider using a smaller whisper model: `whisper_model: "base.en"` or `"tiny.en"`
- Reduce `beam_size` / `best_of` in config (these trade accuracy for speed)
- Reduce wake word sensitivity if too many false positives

### Speech Recognition Inaccurate

- Use an English-only model for English commands: `whisper_model: "small.en"` (recommended) or `"base.en"`
- If still inaccurate, move up a size (slower but more accurate): `whisper_model: "medium.en"`
- Increase `beam_size` / `best_of` (more accurate, slower)
- Speak clearly and eliminate background noise
- Increase `command_window_seconds` if you speak slowly
- Add more phrase variants in config (this is still allowlist-safe)

## Configuration Reference

### Wake Word Settings

```yaml
wake_word:
  enabled: true              # Enable/disable wake word
  keyword: "computer"        # Built-in Porcupine keyword
  porcupine_api_key: ""      # Your Picovoice API key
  sensitivity: 0.5           # 0.0 (less) to 1.0 (more sensitive)
```

### Audio Settings

```yaml
audio:
  sample_rate: 16000              # Hz (16kHz standard for speech)
  channels: 1                     # 1=mono (recommended)
  command_window_seconds: 2.5     # Recording duration after wake word
  silence_threshold_db: -40.0     # Silence detection threshold
```

### STT Settings

```yaml
stt:
  backend: "whispercpp"           # Currently only whispercpp supported
  whisper_model: "small.en"       # Recommended for English commands
  whisper_executable: "whisper-cli"  # Command or full path
  language: "en"
  threads: null
  beam_size: 5
  best_of: 5
  no_prints: true
```

### Router / Matching Settings

```yaml
router:
  enable_fuzzy: true
  fuzzy_threshold: 0.90
```

### Debug Settings

```yaml
debug:
  keep_last_audio: false
  artifacts_dir: "~/.cache/voicecmd/artifacts"
```

### Command Configuration

```yaml
commands:
  command_key:                    # Unique identifier
    phrases:                      # List of trigger phrases
      - "example phrase one"
      - "example phrase two"
    command: ["/path/to/bin", "arg1", "arg2"]  # Command array
    requires_confirmation: false  # Not practical for always-on mode
    cooldown_seconds: 2.0        # Minimum time between executions
```

## Performance Notes

- **Idle CPU**: ~2-5% (wake word detection only)
- **Active CPU**: ~20-40% for 2-3 seconds (STT processing)
- **Memory**: ~200MB (includes Python + Porcupine + whisper model)
- **Latency**: Wake word → execution = 2-4 seconds typical

Running at Nice=10 ensures minimal impact on gaming and foreground tasks.

## Security

- **Allowlist-only**: Only configured commands can be executed
- **No shell injection**: Commands use array format, not shell strings
- **Local only**: No network communication, all processing offline
- **Log auditing**: All commands logged with timestamp and result

## Adding New Commands

1. Edit `config.yaml`
2. Add new command entry under `commands:`
3. Restart service: `systemctl --user restart voicecmd`
4. Test: `voicecmd test --text "your new phrase"`

Example:

```yaml
commands:
  # ... existing commands ...
  
  volume_up:
    phrases:
      - "volume up"
      - "louder"
    command: ["pactl", "set-sink-volume", "@DEFAULT_SINK@", "+5%"]
    requires_confirmation: false
    cooldown_seconds: 0.5
```

## Testing

Run unit tests:

```bash
source .venv/bin/activate
python -m pytest tests/
# Or:
python -m unittest discover tests/
```

## License

See project root for license information.

## Support

For issues, check:
- Log files: `/var/log/voicecmd/voicecmd.log`
- Systemd logs: `journalctl --user -u voicecmd -f`
- Test mode: `voicecmd test --text "phrase"`
- List commands: `voicecmd list`

## Credits

- Wake word: [Porcupine by Picovoice](https://picovoice.ai/platform/porcupine/)
- Speech-to-text: [whisper.cpp](https://github.com/ggerganov/whisper.cpp)
